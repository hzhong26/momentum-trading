"""Phase 1, step 2: clean the raw downloads and run the data checks.

    python scripts/build_data.py

No internet needed once data/raw/alpaca/ holds the Alpaca prices for delisted members (EXP-024);
the first run downloads them (keys in .env, see data.alpaca_keys).

Writes:
  data/processed/   clean dates x tickers panels used by every backtest
  results/tables/   data_quality, coverage_by_year, data_flags, membership_changes_after_list,
                    survivorship_data_check, big_moves (all .csv + .md)
  results/figures/  coverage.png, survivorship_check.png
"""

from __future__ import annotations

import pandas as pd

from momentum import alpaca_fill, data, metrics, plots, universe
from momentum.config import CONFIG_DIR, load_config


def main() -> None:
    cfg = load_config()
    d = cfg["dates"]
    raw = data.RAW_DIR

    # ---- trading calendar = days SPY traded
    bench_long = pd.read_parquet(raw / "prices" / "benchmarks.parquet")
    bench = bench_long.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    calendar = bench.index[(bench.index >= pd.Timestamp(d["download_start"])) & (bench.index <= pd.Timestamp(d["final_end"]))]
    bench = bench.reindex(calendar)
    print(f"calendar: {calendar[0].date()} .. {calendar[-1].date()} ({len(calendar)} trading days)")

    # ---- prices
    price_files = [raw / "prices" / "stocks.parquet"]
    if (raw / "prices" / "stocks_extra.parquet").exists():
        price_files.append(raw / "prices" / "stocks_extra.parquet")
    panels, quality = data.build_price_panels(price_files, calendar)
    adj, close, volume = panels["adj_close"], panels["close"], panels["volume"]
    has_data = adj.columns[adj.notna().any()]
    last_price = adj[has_data].apply(pd.Series.last_valid_index)

    # ---- membership
    snaps = data.load_membership_snapshots()
    list_end = snaps.index[-1]
    today = data.load_today_list(sorted((raw / "wikipedia").glob("sp500_current_*.csv"))[-1])
    renames = universe.load_renames()
    snaps, after_log = universe.extend_with_current_list(snaps, today, renames, last_price, calendar)
    mat_raw = universe.membership_matrix(snaps, calendar)

    no_data = {t for t in mat_raw.columns if t not in has_data}
    candidates = universe.rename_candidates(snaps, no_data, adj, calendar)
    data.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    candidates.to_csv(data.PROCESSED_DIR / "rename_candidates.csv", index=False)

    mat_named = universe.apply_renames(mat_raw, renames)
    flags = universe.recycled_ticker_check(mat_named, adj, close, volume, since=pd.Timestamp(d["dev_start"]))
    overrides = universe.load_overrides()
    mat = universe.apply_overrides(mat_named, overrides)

    # ---- members from 2016 on with no Yahoo prices (bought out or failed): prices from Alpaca (EXP-024)
    fill = alpaca_fill.fill(mat, has_data, calendar, d["final_end"])
    for k in ("adj_close", "close", "volume", "open"):
        panels[k] = pd.concat([panels[k], fill.panels[k]], axis=1).sort_index(axis=1)
    adj, close, volume = panels["adj_close"], panels["close"], panels["volume"]
    filled = pd.DataFrame({"last_trade": fill.last_trade, "delisted": fill.last_trade.index.isin(fill.delisted.index)})
    filled.index.name = "ticker"
    print(f"Alpaca: {len(fill.missing)} delisted members filled from {data.ALPACA_FIRST_DAY}, "
          f"{int(filled['delisted'].sum())} delisting events")

    # ---- coverage: share of the real index (after renames) we have usable prices for
    true_members = mat_named.sum(axis=1)
    usable = (mat & adj.reindex(columns=mat.columns).notna()).sum(axis=1)
    cov = pd.DataFrame({"members": true_members, "with_price": usable, "pct_covered": usable / true_members})

    # ---- risk-free rate and factors
    rf = data.build_risk_free(raw / "french" / "french_daily.parquet", raw / "fred" / "DTB3.csv", calendar)

    # ---- sectors (optional until downloaded)
    sector_path = raw / "sectors.csv"
    sectors = pd.read_csv(sector_path) if sector_path.exists() else pd.DataFrame(columns=["ticker", "sector"])
    sector_fix = pd.read_csv(CONFIG_DIR / "sector_overrides.csv").set_index("ticker")["sector"]
    sectors["sector"] = sectors["ticker"].map(sector_fix).fillna(sectors["sector"])
    new = sector_fix[~sector_fix.index.isin(sectors["ticker"])]  # e.g. the Alpaca-filled tickers: no Yahoo profile
    sectors = pd.concat([sectors, pd.DataFrame({"ticker": new.index, "sector": new.to_numpy()})], ignore_index=True)

    # ---- save processed data
    adj_open = data.adjusted_open(panels["open"], adj, close)  # engine only, for the next-open fill check
    for name, df in {"adj_close": adj, "close": close, "volume": volume, "adj_open": adj_open,
                     "membership": mat, "benchmarks": bench, "risk_free": rf, "alpaca_filled": filled}.items():
        data.save_panel(df, name)
    priced = adj.columns[adj.notna().any()]
    today_mat = pd.DataFrame(True, index=calendar, columns=sorted(set(today["ticker"]) & set(priced)))
    data.save_panel(today_mat, "membership_today")
    if not sectors.empty:
        sectors.to_parquet(data.PROCESSED_DIR / "sectors.parquet", index=False)

    # ---- survivorship data check: equal-weight monthly portfolios vs RSP
    ew_hist = universe.equal_weight_monthly(mat, adj)
    ew_today = universe.equal_weight_monthly(today_mat, adj)
    rsp = bench["RSP"].pct_change()
    start = pd.Timestamp(d["dev_start"])
    rets = pd.DataFrame({"hist": ew_hist, "today": ew_today, "rsp": rsp}).loc[start:].dropna()
    labels = {"rsp": "RSP (real equal-weight S&P 500 ETF)",
              "hist": "Historical list (our universe)",
              "today": "Today's list (survivorship-biased)"}
    periods = {
        f"{rets.index[0].year}–{rets.index[-1].year} (full)": rets,
        f"{start.year}–{pd.Timestamp(d['dev_end']).year} (development)": rets.loc[: pd.Timestamp(d["dev_end"])],
        f"{pd.Timestamp(d['final_start']).year}–{rets.index[-1].year} (final test)": rets.loc[pd.Timestamp(d["final_start"]):],
    }
    rows = []
    for pname, r in periods.items():
        rsp_cagr = metrics.annual_return(r["rsp"])
        for key in ("rsp", "hist", "today"):
            cagr = metrics.annual_return(r[key])
            rows.append({"period": pname, "portfolio": labels[key], "annual_return": cagr,
                         "gap_vs_rsp_per_year": cagr - rsp_cagr,
                         "growth_of_1": float((1 + r[key]).prod())})
    surv = pd.DataFrame(rows)
    metrics.write_table(surv, "survivorship_data_check")

    growth = (1 + rets).cumprod()
    plots.line_chart(
        {labels["hist"]: growth["hist"], labels["today"]: growth["today"], labels["rsp"]: growth["rsp"]},
        name="survivorship_check",
        title="Today's S&P 500 list flatters the past; the historical list tracks the real index",
        subtitle=f"Growth of $1, equal-weight, rebalanced monthly, {rets.index[0].year}–{rets.index[-1].year} (log scale)",
        log=True, yfmt="${x:,.0f}", end_fmt="${:,.2f}",
    )

    # ---- coverage chart and table
    cov_plot = cov.loc[start:]
    plots.line_chart(
        {"Share of S&P 500 members with price data": cov_plot["pct_covered"] * 100},
        name="coverage",
        title="Share of the real S&P 500 we have price data for",
        subtitle="Yahoo Finance, plus Alpaca for members bought out or delisted from 2016 on",
        yfmt="{x:,.0f}%", end_fmt="{:,.1f}%", ylim=(50, 100), area=True,
    )
    yearly = cov.groupby(cov.index.year).first()
    yearly.index.name = "first trading day of year"
    yearly["pct_covered"] = yearly["pct_covered"] * 100
    metrics.write_table(yearly.reset_index(), "coverage_by_year", floatfmt="{:,.1f}")

    # ---- data flags, post-list changes, big moves
    removed = set(overrides["ticker"])
    flags["decision"] = [
        "no action needed" if c == universe.AFTER_SPELL
        else "removed (config/membership_overrides.csv)" if t in removed
        else "kept after review: same company, history just starts late"
        for t, c in zip(flags["ticker"], flags["check"])
    ]
    metrics.write_table(flags, "data_flags")
    after = after_log.assign(date=after_log["date"].dt.date)
    metrics.write_table(after, "membership_changes_after_list")
    fq = fill.quality
    big = pd.concat([quality["big_moves"].assign(source="Yahoo"), fq["big_moves"].assign(source="Alpaca")], ignore_index=True)
    big["member_that_day"] = [bool(mat.at[dd, t]) if t in mat.columns else False for dd, t in zip(big["date"], big["ticker"])]
    metrics.write_table(big.assign(date=big["date"].dt.date), "big_moves")
    fixes = pd.concat([quality["adjustment_fixes"].assign(source="Yahoo"),
                       fq["adjustment_fixes"].assign(source="Alpaca (vs. raw close)")], ignore_index=True)
    metrics.write_table(fixes.assign(date=fixes["date"].dt.date), "adjustment_fixes")

    # ---- data-quality summary
    ever = set(mat_raw.columns)
    since_2010 = mat.columns[mat.loc[start:].any()]
    gap_2010 = [t for t in since_2010 if t not in has_data]
    still_missing = [t for t in gap_2010 if t not in fill.missing]
    summary = [
        ("Trading days", f"{len(calendar):,} ({calendar[0].date()} to {calendar[-1].date()})"),
        ("Historical list last date (then rebuilt from Wikipedia)", str(list_end.date())),
        ("Tickers ever in the index since 2008", f"{len(ever):,}"),
        ("  with Yahoo price data", f"{len(ever - no_data):,}"),
        ("  with no Yahoo data (bought out / bankrupt / renamed)", f"{len(no_data):,}"),
        ("Members since 2010 with no Yahoo prices (after renames and removals)", f"{len(gap_2010):,}"),
        ("  filled from Alpaca, prices from 2016-01-04 (members from 2016 on)", f"{len(fill.missing):,}"),
        ("  still without prices (left the index before 2016)", f"{len(still_missing):,}"),
        ("Alpaca-filled stocks that stopped trading (paid out at their last price)", f"{len(fill.delisted):,}"),
        ("Renamed tickers mapped (config/ticker_renames.csv)", f"{len(renames):,}"),
        ("Rename candidates found (for manual review)", f"{len(candidates):,}"),
        ("Spells flagged: data starts partway through (reviewed by hand)", f"{int((flags['check'] == universe.MID_SPELL).sum()):,}"),
        ("Spells flagged: ticker reused after the company left (no effect)", f"{int((flags['check'] == universe.AFTER_SPELL).sum()):,}"),
        ("Spells flagged: tiny trading volume (reviewed by hand)", f"{int((flags['check'] == universe.TINY_VOLUME).sum()):,}"),
        ("Membership spells removed after review (config/membership_overrides.csv)", f"{len(overrides):,}"),
        ("Members per day (average)", f"{true_members.loc[start:].mean():,.1f}"),
        ("Share of members with price data, Jan 2010", f"{cov['pct_covered'].loc[start:].iloc[0]:.1%}"),
        ("Share of members with price data, Jan 2022", f"{cov['pct_covered'].loc[pd.Timestamp(d['final_start']):].iloc[0]:.1%}"),
        ("Share of members with price data, last day", f"{cov['pct_covered'].iloc[-1]:.1%}"),
        ("Duplicate price rows removed", f"{quality['duplicate_rows_removed']:,}"),
        ("Zero/negative prices blanked", f"{quality['nonpositive_prices_blanked']:,}"),
        ("Daily moves larger than ±50% (flagged, kept)", f"{quality['daily_moves_over_50pct'] + fq['daily_moves_over_50pct']:,}"),
        ("Broken spin-off/dividend adjustments repaired (set to 0% that day)",
         f"{len(fixes):,} ({len(quality['adjustment_fixes'])} Yahoo, {len(fq['adjustment_fixes'])} Alpaca)"),
        ("Risk-free rate", "FRED 3-month T-bill, all days (Ken French's daily RF is rounded to 0.01%/day)"),
        ("Risk-free rate, average 2010–2021 / 2022–2026", f"{rf['rf'].loc[start:pd.Timestamp(d['dev_end'])].mean() * 252:.2%} / {rf['rf'].loc[pd.Timestamp(d['final_start']):].mean() * 252:.2%} a year"),
        ("Momentum factor (UMD) available through", str(rf["mom"].last_valid_index().date())),
        ("Tickers with a Yahoo sector", f"{int(sectors['sector'].notna().sum()) if not sectors.empty else 0:,}"),
    ]
    metrics.write_table(pd.DataFrame(summary, columns=["item", "value"]), "data_quality")

    print(metrics.to_markdown(pd.DataFrame(summary, columns=["item", "value"])))
    print(metrics.to_markdown(surv))


if __name__ == "__main__":
    main()
