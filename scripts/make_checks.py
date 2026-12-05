"""Phase 4: extra checks on the config's period (dev = 2010-2021).

    python scripts/make_checks.py            # ~5 minutes; random runs use 8 processes

Writes tables (suffix _dev): costs, random_benchmark, sector_exposure, sector_compare,
survivorship, frequency. Charts: costs, random_a, random_b, sector_tilt, sector_contribution.
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

from momentum import data, metrics, plots, signals
from momentum.backtest import Costs, run_backtest
from momentum.config import CONFIG_DIR, load_config, period_range
from momentum.market import MarketData, load_share_classes
from momentum.metrics import fmt_num, fmt_pct
from momentum.plots import COLORS
from momentum.portfolio import RandomMomentum, RandomTrend, make_strategy

LABELS = {"A": "A: MA crossover (daily)", "A_monthly": "A: MA crossover (monthly)", "B": "B: 12-1 momentum (monthly)",
          "B_daily": "B: daily, no buffer", "B_daily_buffer": "B: daily + buffer", "B_long_only": "Long-only momentum",
          "B_sector": "B: sector-aware"}
SCENARIOS = {"frictionless": "Free", "low": "Low (5 bps)", "base": "Base (10 bps)", "stress": "Stress (25 bps)"}

# ------------------------------------------------------------------ random runs (worker processes)
_G: dict = {}


def _init(cfg_path: str, directions: dict) -> None:
    cfg = load_config(cfg_path)
    _G.update(cfg=cfg, market=MarketData.from_processed(cfg), rf=data.load_panel("risk_free")["rf"],
              directions=directions, period=period_range(cfg))


def _random_run(task: tuple[str, int]) -> tuple[str, int, float, float]:
    kind, seed = task
    cfg = _G["cfg"]
    a, b, gross = cfg["strategy_a"], cfg["strategy_b"], cfg["portfolio"]["gross_exposure"]
    if kind == "A":
        strat = RandomTrend(a["short_window"], a["long_window"], check=a["check_frequency"], gross=gross, seed=seed,
                            directions=_G["directions"])
    else:
        strat = RandomMomentum(b["lookback_days"], b["skip_days"], b["entry_pct"], b["min_stocks_per_side"], gross, seed)
    r = run_backtest(_G["market"], strat, *_G["period"], _G["rf"], Costs(0, 0)).daily
    return kind, seed, metrics.sharpe(r["return"] - r["rf"]), metrics.annual_return(r["return"])


# ------------------------------------------------------------------ helpers
def ex(daily: pd.DataFrame) -> pd.Series:
    return daily["return"] - daily["rf"]


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=str(CONFIG_DIR / "baseline.yaml"))
    p.add_argument("--runs", type=int, default=None, help="random runs per strategy (default: config)")
    args = p.parse_args()
    cfg = load_config(args.config)
    start, end = period_range(cfg)  # period guard
    period, ev = cfg["period"], cfg["evaluation"]
    n_random = args.runs or ev["random_runs"]
    market = MarketData.from_processed(cfg)
    rf = data.load_panel("risk_free")["rf"]
    spy = data.load_panel("benchmarks")["SPY"].pct_change()
    t0 = time.time()

    # ---- 1. costs: every variant at the four cost levels
    runs: dict[tuple[str, str], object] = {}
    for key in LABELS:
        for scen in SCENARIOS:
            runs[key, scen] = run_backtest(market, make_strategy(key, cfg), start, end, rf, Costs.from_config(cfg, scen))
    print(f"  cost runs done ({time.time() - t0:.0f}s)")
    rows, disp = [], []
    for key, label in LABELS.items():
        sh = {scen: metrics.sharpe(ex(runs[key, scen].daily)) for scen in SCENARIOS}
        ret = {scen: metrics.annual_return(runs[key, scen].daily["return"]) for scen in SCENARIOS}
        rows.append({"strategy": label, **{f"sharpe_{s}": v for s, v in sh.items()}, **{f"return_{s}": v for s, v in ret.items()}})
        disp.append({"Strategy": label, **{SCENARIOS[s]: fmt_num(v) for s, v in sh.items()},
                     "Return / yr, free": fmt_pct(ret["frictionless"]), "Return / yr, stress": fmt_pct(ret["stress"])})
    metrics.write_table(pd.DataFrame(rows), f"costs_{period}", display=pd.DataFrame(disp))
    x = list(SCENARIOS.values())
    plots.line_chart(
        {LABELS[k]: pd.Series([metrics.sharpe(ex(runs[k, s].daily)) for s in SCENARIOS], index=x) for k in ("A", "B")},
        name=f"costs_{period}", colors=[COLORS["A"], COLORS["B"]],
        title="Sharpe ratio at each trading-cost level", subtitle=f"One-way cost per trade and yearly borrow fee, {start.year}–{end.year}",
        yfmt="{x:.1f}", end_fmt="{:.2f}", zero_line=True, legend_loc="lower left")

    # ---- 2. random benchmark (before costs)
    d0 = market.dates[market.dates.searchsorted(pd.Timestamp(start)) - 1]
    days = market.dates[(market.dates >= d0) & (market.dates <= pd.Timestamp(end))]
    a = cfg["strategy_a"]
    directions = {d: signals.ma_crossover(market.view(market.index_of(d)), a["short_window"], a["long_window"])[0]
                  for d in days}  # A's signal from the gated view of each day
    seed0 = ev["random_seed"]
    tasks = [("A", seed0 + k) for k in range(n_random)] + [("B", seed0 + 10_000 + k) for k in range(n_random)]
    with ProcessPoolExecutor(max_workers=8, initializer=_init, initargs=(args.config, directions)) as pool:
        out = list(pool.map(_random_run, tasks, chunksize=8))
    print(f"  {len(out)} random runs done ({time.time() - t0:.0f}s)")
    rnd = pd.DataFrame(out, columns=["kind", "seed", "sharpe", "annual_return"])
    run_dir = data.PROJECT_ROOT / "data" / "runs"
    run_dir.mkdir(parents=True, exist_ok=True)
    rnd.to_csv(run_dir / f"random_{period}.csv", index=False)
    real = {"A": metrics.sharpe(ex(runs["A", "frictionless"].daily)), "B": metrics.sharpe(ex(runs["B", "frictionless"].daily))}
    rb, rbd = [], []
    for kind, label in (("A", LABELS["A"]), ("B", LABELS["B"])):
        s = rnd.loc[rnd["kind"] == kind, "sharpe"]
        beat = float((s >= real[kind]).mean())  # share of random runs at least as good as the real one
        rb.append({"strategy": label, "real_sharpe_before_costs": real[kind], "random_mean": s.mean(), "random_std": s.std(),
                   "random_5th": s.quantile(0.05), "random_95th": s.quantile(0.95), "share_random_at_least_as_good": beat,
                   "runs": len(s)})
        rbd.append({"Strategy": label, "Real Sharpe (before costs)": fmt_num(real[kind]),
                    "Random: average": fmt_num(s.mean()), "Random: middle 90%": f"{fmt_num(s.quantile(0.05))} to {fmt_num(s.quantile(0.95))}",
                    "Random runs at least as good": f"{beat:.0%}", "Runs": f"{len(s)}"})
        plots.histogram(s.to_numpy(), real[kind], name=f"random_{kind.lower()}_{period}",
                        title=f"Strategy {kind} vs. {len(s)} random-pick versions",
                        subtitle=("Same number of longs and shorts as A every day, random stocks" if kind == "A"
                                  else "Same number of longs and shorts as B every month, random stocks") + ", Sharpe before costs",
                        color=COLORS[kind], real_label=f"Real {kind}: {real[kind]:.2f} (beats {1 - beat:.0%} of random)")
    metrics.write_table(pd.DataFrame(rb), f"random_benchmark_{period}", display=pd.DataFrame(rbd))

    # ---- 3. sectors: what B holds and where its returns come from
    sectors = pd.read_parquet(data.PROCESSED_DIR / "sectors.parquet").set_index("ticker")["sector"]
    rb_w = run_backtest(market, make_strategy("B", cfg), start, end, rf, Costs.from_config(cfg), record_weights=True)
    w = rb_w.weights
    px = pd.DataFrame(market.valuation_prices(), index=market.dates, columns=market.tickers)
    r = px.pct_change(fill_method=None).fillna(0).reindex(w.index)
    contrib = w.shift(1).fillna(0) * r  # stock gains and losses only: before trading and borrow costs
    sec = sectors.reindex(w.columns).fillna("Unknown")
    years = len(w) / 252
    by = lambda frame: frame.T.groupby(sec).sum().T  # noqa: E731  (dates x sectors)
    long_w, short_w = by(w.clip(lower=0)), by(w.clip(upper=0))
    net_w = long_w + short_w
    c_long, c_short = by(contrib.where(w.shift(1) > 0, 0)), by(contrib.where(w.shift(1) < 0, 0))
    se = pd.DataFrame({"avg_long_weight": long_w.mean(), "avg_short_weight": short_w.mean(), "avg_net_weight": net_w.mean(),
                       "long_contribution_per_year": c_long.sum() / years, "short_contribution_per_year": c_short.sum() / years})
    se["total_contribution_per_year"] = se["long_contribution_per_year"] + se["short_contribution_per_year"]
    se = se.drop(index="Unknown", errors="ignore").sort_values("total_contribution_per_year", ascending=False)
    sed = pd.DataFrame({"Sector": se.index, "Avg long": se["avg_long_weight"].map(lambda v: fmt_pct(v, False)),
                        "Avg short": se["avg_short_weight"].map(lambda v: fmt_pct(-v, False)),
                        "Avg net": se["avg_net_weight"].map(fmt_pct),
                        "From longs / yr": se["long_contribution_per_year"].map(lambda v: fmt_pct(v, digits=2)),
                        "From shorts / yr": se["short_contribution_per_year"].map(lambda v: fmt_pct(v, digits=2)),
                        "Total / yr": se["total_contribution_per_year"].map(lambda v: fmt_pct(v, digits=2))})
    metrics.write_table(se.reset_index(names="sector"), f"sector_exposure_{period}", display=sed)
    tilt = net_w.drop(columns="Unknown", errors="ignore").groupby(net_w.index.year).mean().T
    tilt = tilt.loc[tilt.abs().mean(axis=1).sort_values(ascending=False).index]
    plots.heatmap(tilt, name=f"sector_tilt_{period}", title="Strategy B's net sector bets by year",
                  subtitle="Long minus short weight in each sector, yearly average (blue = net long, red = net short)")
    plots.hbar(se["total_contribution_per_year"], name=f"sector_contribution_{period}",
               title="Where Strategy B's return came from, by sector",
               subtitle=f"Return contribution per year before costs, {start.year}–{end.year}", fmt="{:+.2%}")

    def tilt_size(daily_w: pd.DataFrame) -> float:  # average total absolute net sector weight
        return float(by(daily_w).drop(columns="Unknown", errors="ignore").abs().sum(axis=1).mean())

    rs_w = run_backtest(market, make_strategy("B_sector", cfg), start, end, rf, Costs.from_config(cfg), record_weights=True)
    mkt = spy - rf
    cmp_rows = []
    for label, res in (("B: 12-1 momentum (monthly)", rb_w), ("B: sector-aware", rs_w)):
        s = metrics.summarize(res, mkt, nw_lags=ev["newey_west_lags"], luck_t=ev["luck_t_threshold"])
        cmp_rows.append({"strategy": label, "net_sharpe": s["net_sharpe"], "t_stat": s["t_stat"], "annual_return": s["annual_return"],
                         "max_drawdown": s["max_drawdown"], "avg_sector_tilt": tilt_size(res.weights),
                         "turnover_per_year": s["turnover_per_year"]})
    sc = pd.DataFrame(cmp_rows)
    scd = pd.DataFrame({"Strategy": sc["strategy"], "Net Sharpe": sc["net_sharpe"].map(fmt_num), "t-stat": sc["t_stat"].map(fmt_num),
                        "Return / yr": sc["annual_return"].map(fmt_pct), "Max drawdown": sc["max_drawdown"].map(fmt_pct),
                        "Total sector bets": sc["avg_sector_tilt"].map(lambda v: fmt_pct(v, False)),
                        "Turnover / yr": sc["turnover_per_year"].map(lambda v: f"{v:.0%}")})
    metrics.write_table(sc, f"sector_compare_{period}", display=scd)
    print(f"  sector analysis done ({time.time() - t0:.0f}s)")

    # ---- 4. survivorship: the same strategies on today's stock list
    today = MarketData(data.load_panel("adj_close"), data.load_panel("membership_today"), cfg["universe"]["min_history_days"],
                       sectors=sectors, share_classes=load_share_classes())
    sv, svd = [], []
    for key in ("A", "B", "B_long_only"):
        hist = runs[key, "base"].daily
        tod = run_backtest(today, make_strategy(key, cfg), start, end, rf, Costs.from_config(cfg)).daily
        row = {"strategy": LABELS[key],
               "sharpe_historical": metrics.sharpe(ex(hist)), "return_historical": metrics.annual_return(hist["return"]),
               "sharpe_today_list": metrics.sharpe(ex(tod)), "return_today_list": metrics.annual_return(tod["return"])}
        row["return_difference"] = row["return_today_list"] - row["return_historical"]
        sv.append(row)
        svd.append({"Strategy": LABELS[key], "Sharpe, historical list": fmt_num(row["sharpe_historical"]),
                    "Sharpe, today's list": fmt_num(row["sharpe_today_list"]),
                    "Return / yr, historical list": fmt_pct(row["return_historical"]),
                    "Return / yr, today's list": fmt_pct(row["return_today_list"]),
                    "Difference / yr": fmt_pct(row["return_difference"])})
    metrics.write_table(pd.DataFrame(sv), f"survivorship_{period}", display=pd.DataFrame(svd))
    print(f"  survivorship check done ({time.time() - t0:.0f}s)")

    # ---- 5. daily vs monthly checking
    fq, fqd = [], []
    for key in ("A", "A_monthly", "B", "B_daily", "B_daily_buffer"):
        net, gross = runs[key, "base"], runs[key, "frictionless"]
        d, t = net.daily, net.trades[net.trades["exit_reason"] != "open at end"]
        size = float(d["gross"].mean())
        row = {"strategy": LABELS[key], "sharpe_before_costs": metrics.sharpe(ex(gross.daily)), "net_sharpe": metrics.sharpe(ex(d)),
               "trades_per_year": len(t) / years, "pct_held_5_days_or_less": float((t["days_held"] <= 5).mean()),
               "trading_cost_per_year_size_adj": float(d["trade_cost"].sum() / years / size), "avg_size": size}
        fq.append(row)
        fqd.append({"Strategy": LABELS[key], "Sharpe before costs": fmt_num(row["sharpe_before_costs"]),
                    "Sharpe after costs": fmt_num(row["net_sharpe"]), "Trades / yr": f"{row['trades_per_year']:,.0f}",
                    "Held ≤ 5 days": f"{row['pct_held_5_days_or_less']:.0%}",
                    "Trading cost / yr (size-adj)": fmt_pct(row["trading_cost_per_year_size_adj"], False, 2),
                    "Avg size": f"{size:.2f}x"})
    metrics.write_table(pd.DataFrame(fq), f"frequency_{period}", display=pd.DataFrame(fqd))

    for name in ("costs", "random_benchmark", "sector_compare", "survivorship", "frequency"):
        print(f"\n== {name}\n" + (metrics.TABLE_DIR / f"{name}_{period}.md").read_text())
    print(f"done in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
