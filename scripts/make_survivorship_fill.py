"""EXP-023: fill in delisted former members from Alpaca and rerun with and without them.

    python scripts/make_survivorship_fill.py [--refresh]

Yahoo has no prices for 179 tickers that were index members during 2010-2026 (bought out or
bankrupt). Alpaca has daily prices for every stock, delisted ones included, but only from
2016-01-04. This adds Alpaca's prices for the 100 missing tickers that were members from 2016 on
(momentum.alpaca_fill), cleaned with the same checks and repairs as the Yahoo data, and reruns
A, B, long-only and the equal-weight universe with and without them. A stock needs a year of
prices before a strategy can pick it, so the filled stocks are usable from 2016-12-30: the
2022-2026 final test is filled completely, 2010-2021 only from 2017. A filled stock that stops
trading (a buyout) is paid out in cash at its last price the day after, as a real account would be.

The first run downloads from Alpaca (keys in .env, see data.alpaca_keys) into data/raw/alpaca/;
later runs use that copy. A sensitivity check only: the published results keep using Yahoo alone.
Writes results/tables/survivorship_fill and survivorship_fill_rsp.
"""

from __future__ import annotations

import argparse

import pandas as pd

from momentum import alpaca_fill, data, metrics, universe
from momentum.backtest import Costs, run_backtest
from momentum.config import CONFIG_DIR, load_config, period_range
from momentum.market import MarketData, load_share_classes
from momentum.metrics import fmt_num, fmt_pct
from momentum.portfolio import make_strategy

STRATEGIES = {"A": "A: MA crossover (daily)", "B": "B: 12-1 momentum (monthly)", "B_long_only": "Long-only momentum",
              "EW": "Equal-weight universe"}


def stats(daily: pd.DataFrame, gross: pd.DataFrame, nw_lags: int, luck_t: float) -> dict:
    r, f = daily["return"], daily["rf"]
    t = metrics.cautious_tstat(metrics.monthly(r) - metrics.monthly(f), nw_lags)
    return {"annual_return_before_costs": metrics.annual_return(gross["return"]), "annual_return": metrics.annual_return(r),
            "net_sharpe": metrics.sharpe(r - f), "t_stat": t, "likely_luck": "Yes" if abs(t) < luck_t else "No",
            "long_side_return": float(daily["long_contrib"].mean() * 252),
            "short_side_return": float(daily["short_contrib"].mean() * 252),
            "avg_gross": float(daily["gross"].mean())}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--refresh", action="store_true", help="download from Alpaca again instead of using data/raw/alpaca/")
    args = p.parse_args()
    dev, final = load_config(CONFIG_DIR / "baseline.yaml"), load_config(CONFIG_DIR / "final.yaml")
    ev = dev["evaluation"]
    rf = data.load_panel("risk_free")["rf"]
    adj = data.load_panel("adj_close")
    mem = data.load_panel("membership").astype(bool)

    # ---- the filled universe
    f = alpaca_fill.build(final["dates"]["final_end"], refresh=args.refresh)
    q = f.quality
    print(f"filled tickers: {len(f.missing)} ({len(f.segments)} download segments); with prices: "
          f"{int(f.adj_close[f.missing].notna().any().sum())}; delisting events: {len(f.delisted)}")
    print(f"repaired adjustments: {len(q['adjustment_fixes'])}; moves over 50%: {q['daily_moves_over_50pct']}; "
          f"non-positive prices blanked: {q['nonpositive_prices_blanked']}")
    for row in q["adjustment_fixes"].itertuples():
        print(f"  repaired {row.ticker} {row.date.date()}: adjusted {row.adj_return_removed:+.1%} vs raw {row.close_return:+.1%} -> 0%")
    for d, t, r in q["big_moves"][["date", "ticker", "return"]].itertuples(index=False):
        print(f"  move over 50%: {t} {d.date()} {r:+.1%}")
    raw_long = pd.read_parquet(data.RAW_DIR / "alpaca" / "missing_members.parquet")
    for t, g in raw_long.groupby("ticker"):
        g = g.set_index("date")
        for d in g.index[1:][g["alpaca_symbol"].to_numpy()[1:] != g["alpaca_symbol"].to_numpy()[:-1]]:
            i = g.index.get_loc(d)
            print(f"  seam {t} {d.date()} ({g['alpaca_symbol'].iat[i - 1]} -> {g['alpaca_symbol'].iat[i]}): adjusted "
                  f"{g['adj_close'].iat[i] / g['adj_close'].iat[i - 1] - 1:+.2%}, raw {g['close'].iat[i] / g['close'].iat[i - 1] - 1:+.2%}")

    def coverage(m: pd.DataFrame, px: pd.DataFrame, a: str, b: str) -> float:
        m = m.loc[a:b]
        return float((m & px.reindex(index=m.index, columns=m.columns).notna()).sum().sum() / m.sum().sum())

    sectors = pd.read_parquet(data.PROCESSED_DIR / "sectors.parquet").set_index("ticker")["sector"]
    mh = dev["universe"]["min_history_days"]
    markets = {"Yahoo only": MarketData(adj, mem, mh, sectors=sectors, share_classes=load_share_classes()),
               "Yahoo + Alpaca": alpaca_fill.market(f, mh)}
    panels = {"Yahoo only": (mem, adj), "Yahoo + Alpaca": (f.membership, f.adj_close)}

    # ---- strategies, both periods, with and without; 2017-2021 is a slice of the 2010-2021 run
    rows, runs = [], {}
    for cfg in (dev, final):
        start, end = period_range(cfg)
        for key, label in STRATEGIES.items():
            for src, market in markets.items():
                net = run_backtest(market, make_strategy(key, cfg), start, end, rf, Costs.from_config(cfg), record_weights=True)
                gross = run_backtest(market, make_strategy(key, cfg), start, end, rf, Costs(0, 0))
                runs[cfg["period"], key, src] = net
                payouts = int((net.trades["exit_reason"] == "delisted").sum())
                slices = [(f"{start.year}–{end.year}", None, None)]
                if cfg["period"] == "dev":
                    slices.append(("2017–2021", "2017-01-01", None))
                for pname, a, b in slices:
                    s = stats(net.daily.loc[a:b], gross.daily.loc[a:b], ev["newey_west_lags"], ev["luck_t_threshold"])
                    rows.append({"period": pname, "strategy": label, "data": src,
                                 "index_days_with_prices": coverage(*panels[src], a or str(start), b or str(end)),
                                 "delisting_payouts_in_run": payouts, **s})
    df = pd.DataFrame(rows)
    base = df[df["data"] == "Yahoo only"].set_index(["period", "strategy"])
    df["return_change"] = df["annual_return"] - [base.at[(p, s), "annual_return"] for p, s in zip(df["period"], df["strategy"])]
    df["sharpe_change"] = df["net_sharpe"] - [base.at[(p, s), "net_sharpe"] for p, s in zip(df["period"], df["strategy"])]
    order = {"2010–2021": 0, "2017–2021": 1, "2022–2026": 2}
    df = df.sort_values(["period", "strategy"], key=lambda c: c.map(order) if c.name == "period" else c, kind="stable")
    disp = pd.DataFrame({
        "Period": df["period"], "Strategy": df["strategy"], "Data": df["data"],
        "Index days priced": df["index_days_with_prices"].map(lambda x: fmt_pct(x, signed=False)),
        "Return / yr before costs": df["annual_return_before_costs"].map(fmt_pct),
        "Return / yr after costs": df["annual_return"].map(fmt_pct),
        "Change": df["return_change"].map(lambda x: fmt_pct(x, digits=2)),
        "Sharpe after costs": df["net_sharpe"].map(fmt_num), "t-stat": df["t_stat"].map(fmt_num),
        "Likely luck?": df["likely_luck"],
        "Long side / yr": df["long_side_return"].map(fmt_pct), "Short side / yr": df["short_side_return"].map(fmt_pct),
        "Avg size": df["avg_gross"].map(lambda x: f"{x:.2f}x"),
    })
    metrics.write_table(df, "survivorship_fill", display=disp)
    print(disp.to_string(index=False))

    # ---- the survivorship data check again: equal-weight historical list vs RSP (as in build_data.py)
    rsp = data.load_panel("benchmarks")["RSP"].pct_change()
    ew = {src: universe.equal_weight_monthly(m, px) for src, (m, px) in panels.items()}
    rrows = []
    for pname, a, b in [("2010–2021", "2010-01-01", "2021-12-31"), ("2017–2021", "2017-01-01", "2021-12-31"),
                        ("2022–2026", "2022-01-01", str(final["dates"]["final_end"]))]:
        for src, r in ew.items():
            both = pd.DataFrame({"ew": r, "rsp": rsp}).loc[a:b].dropna()
            rrows.append({"period": pname, "data": src, "ew_annual_return": metrics.annual_return(both["ew"]),
                          "rsp_annual_return": metrics.annual_return(both["rsp"]),
                          "gap_vs_rsp_per_year": metrics.annual_return(both["ew"]) - metrics.annual_return(both["rsp"]),
                          "daily_correlation": float(both["ew"].corr(both["rsp"]))})
    rdf = pd.DataFrame(rrows)
    rdisp = pd.DataFrame({"Period": rdf["period"], "Data": rdf["data"], "Equal-weight list / yr": rdf["ew_annual_return"].map(fmt_pct),
                          "RSP / yr": rdf["rsp_annual_return"].map(fmt_pct),
                          "Gap vs. RSP / yr": rdf["gap_vs_rsp_per_year"].map(lambda x: fmt_pct(x, digits=2)),
                          "Daily correlation": rdf["daily_correlation"].map(lambda x: f"{x:.3f}")})
    metrics.write_table(rdf, "survivorship_fill_rsp", display=rdisp)
    print("\n" + rdisp.to_string(index=False))

    # ---- capital stuck in stocks that stopped trading (should be ~0 with delisting payouts)
    for src, (m, px) in panels.items():
        last = px.apply(pd.Series.last_valid_index)
        worst = 0.0
        for (period, key, s), net in runs.items():
            if s != src:
                continue
            w = net.weights
            dead = w.index.to_numpy()[:, None] > last.reindex(w.columns).to_numpy()[None, :]
            worst = max(worst, float((w.abs() * dead).sum(axis=1).max()))
        print(f"{src}: most capital ever held in stocks with no further prices: {worst:.2%}")

    # ---- the two failed banks: paid out at their last price, though the shares became almost worthless
    for t in ("SIVB", "FRC"):
        d = f.adj_close[t].last_valid_index()
        j = list(markets["Yahoo + Alpaca"].tickers).index(t)
        held = {k: float(runs["final", k, "Yahoo + Alpaca"].weights.loc[d].iloc[j]) for k in ("A", "B", "B_long_only", "EW")}
        print(f"{t}: last price {d.date()} {f.adj_close.at[d, t]:.2f}; weight held then: "
              + ", ".join(f"{k} {w:+.2%}" for k, w in held.items()))


if __name__ == "__main__":
    main()
