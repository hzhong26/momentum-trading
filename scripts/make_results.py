"""Phase 3: official results tables and charts for the config's period.

    python scripts/make_results.py            # period from config (dev = 2010-2021)

Writes (suffix _dev, or _final in Phase 6):
  results/tables/  summary, summary_short, trades_summary, signal_quality, umd_check
  results/figures/ growth, long_only, drawdowns, rolling_sharpe, a_net_exposure, quintiles, umd_vs_b
"""

from __future__ import annotations

import argparse

import numpy as np
import pandas as pd

from momentum import data, metrics, plots, signals
from momentum.backtest import Costs, run_backtest
from momentum.config import CONFIG_DIR, load_config, period_range
from momentum.market import MarketData
from momentum.metrics import fmt_num, fmt_pct
from momentum.plots import COLORS
from momentum.portfolio import make_strategy

VARIANTS = {  # key -> table label
    "A": "A: MA crossover (daily)",
    "A_monthly": "A: MA crossover (monthly)",
    "B": "B: 12-1 momentum (monthly)",
    "B_daily": "B: daily, no buffer",
    "B_daily_buffer": "B: daily + buffer",
    "B_sector": "B: sector-aware",
    "B_long_only": "Long-only momentum",
    "EW": "Equal-weight universe",
}
SIGNAL_OF = {"A": "A", "A_monthly": "A", "B": "B", "B_daily": "B", "B_daily_buffer": "B", "B_sector": "B", "B_long_only": "B"}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--config", default=str(CONFIG_DIR / "baseline.yaml"))
    args = p.parse_args()
    cfg = load_config(args.config)
    start, end = period_range(cfg)  # period guard: dev can never reach past 2021
    period, ev = cfg["period"], cfg["evaluation"]
    a_cfg, b_cfg = cfg["strategy_a"], cfg["strategy_b"]

    market = MarketData.from_processed(cfg)
    rfp = data.load_panel("risk_free")
    rf = rfp["rf"]
    spy = data.load_panel("benchmarks")["SPY"].pct_change()
    mkt_excess = spy - rf

    # ---- run every variant, with costs and without (for cost drag)
    runs = {}
    for key in VARIANTS:
        net = run_backtest(market, make_strategy(key, cfg), start, end, rf, Costs.from_config(cfg))
        gross = run_backtest(market, make_strategy(key, cfg), start, end, rf, Costs(0, 0))
        runs[key] = (net, gross)
        print(f"  ran {key}")
    idx = runs["A"][0].daily.index

    # ---- signal quality (IC and quintiles), computed from the gated view at each month-end
    diag = {
        "A": metrics.signal_diagnostics(market, lambda v: signals.ma_crossover(v, a_cfg["short_window"], a_cfg["long_window"])[1], start, end),
        "B": metrics.signal_diagnostics(market, lambda v: signals.momentum(v, b_cfg["lookback_days"], b_cfg["skip_days"]), start, end),
    }
    sig = {k: metrics.signal_summary(v) for k, v in diag.items()}

    # ---- table 1: main summary
    rows = []
    for key, label in VARIANTS.items():
        net, gross = runs[key]
        s = metrics.summarize(net, mkt_excess, gross, nw_lags=ev["newey_west_lags"], luck_t=ev["luck_t_threshold"],
                              whipsaw_days=a_cfg["whipsaw_days"])
        s["strategy"] = label
        s["mean_ic"] = sig[SIGNAL_OF[key]]["mean_ic"] if key in SIGNAL_OF else np.nan
        rows.append(s)
    spy_s = metrics.summarize_returns("SPY (buy and hold)", spy.loc[idx], rf, mkt_excess,
                                      nw_lags=ev["newey_west_lags"], luck_t=ev["luck_t_threshold"])
    rows.append({**spy_s, "mean_ic": np.nan})
    summary = pd.DataFrame(rows)
    cols = ["strategy", "net_sharpe", "t_stat", "likely_luck", "alpha", "alpha_t", "beta", "avg_size", "annual_return",
            "volatility", "max_drawdown", "cost_drag_per_year", "turnover_per_year", "long_side_return",
            "short_side_return", "mean_ic", "annual_return_size_adj", "volatility_size_adj", "max_drawdown_size_adj",
            "cost_drag_per_year_size_adj", "trading_cost_per_year", "trading_cost_per_year_size_adj", "borrow_cost_per_year", "avg_net_exposure",
            "sortino", "calmar", "pct_positive_months", "dd_peak", "dd_trough", "dd_recovery", "start", "end"]
    summary = summary.reindex(columns=cols)
    disp = pd.DataFrame({
        "Strategy": summary["strategy"],
        "Net Sharpe": summary["net_sharpe"].map(fmt_num),
        "t-stat": summary["t_stat"].map(fmt_num),
        "Likely luck?": summary["likely_luck"],
        "Alpha / yr": summary["alpha"].map(fmt_pct),
        "Alpha t-stat": summary["alpha_t"].map(fmt_num),
        "Beta": summary["beta"].map(fmt_num),
        "Avg size": summary["avg_size"].map(lambda x: f"{x:.2f}x"),
        "Annual return": summary["annual_return"].map(fmt_pct),
        "Volatility": summary["volatility"].map(lambda x: fmt_pct(x, signed=False)),
        "Max drawdown": summary["max_drawdown"].map(fmt_pct),
        "Cost drag / yr": summary["cost_drag_per_year"].map(lambda x: fmt_pct(x, signed=False)),
        "Turnover / yr": summary["turnover_per_year"].map(lambda x: "–" if pd.isna(x) else f"{x:.0%}"),
        "Long side return (before costs)": summary["long_side_return"].map(fmt_pct),
        "Short side return (before costs)": summary["short_side_return"].map(fmt_pct),
        "Mean IC": summary["mean_ic"].map(lambda x: fmt_num(x, 3)),
        "Annual return (size-adj)": summary["annual_return_size_adj"].map(fmt_pct),
        "Max drawdown (size-adj)": summary["max_drawdown_size_adj"].map(fmt_pct),
        "Cost drag / yr (size-adj)": summary["cost_drag_per_year_size_adj"].map(lambda x: fmt_pct(x, signed=False)),
    })
    metrics.write_table(summary, f"summary_{period}", display=disp)
    short_cols = ["Strategy", "Net Sharpe", "t-stat", "Likely luck?", "Alpha / yr", "Beta", "Avg size", "Max drawdown", "Cost drag / yr"]
    metrics.write_table(summary[["strategy", "net_sharpe", "t_stat", "likely_luck", "alpha", "beta", "avg_size",
                                 "max_drawdown", "cost_drag_per_year"]], f"summary_short_{period}", display=disp[short_cols])

    # ---- table 3: trade stats
    tr = []
    traded = {k: v for k, v in VARIANTS.items() if k != "EW"}  # the benchmark's trade stats mean nothing
    for key, label in traded.items():
        net, _ = runs[key]
        years = len(net.daily) / 252
        t = metrics.trade_stats(net.trades, years, a_cfg["whipsaw_days"])
        closed = net.trades[net.trades["exit_reason"] != "open at end"]
        t["pct_held_5_days_or_less"] = float((closed["days_held"] <= 5).mean()) if len(closed) else np.nan
        tr.append({"strategy": label, **t})
    trades = pd.DataFrame(tr)
    tdisp = pd.DataFrame({
        "Strategy": trades["strategy"],
        "Trades / yr": trades["trades_per_year"].map(lambda x: f"{x:,.0f}"),
        "Avg days held": trades["avg_days_held"].map(lambda x: f"{x:.0f}"),
        "Held ≤ 5 days": trades["pct_held_5_days_or_less"].map(lambda x: fmt_pct(x, signed=False, digits=0)),
        "Profitable trades": trades["pct_trades_profitable"].map(lambda x: fmt_pct(x, signed=False, digits=0)),
        "Avg win": trades["avg_win"].map(fmt_pct),
        "Avg loss": trades["avg_loss"].map(fmt_pct),
        "Whipsaws": [str(w) if k.startswith("A") else "–" for k, w in zip(traded, trades["whipsaws"])],
    })
    metrics.write_table(trades, f"trades_summary_{period}", display=tdisp)

    # ---- signal quality table
    sq = pd.DataFrame([{"signal": {"A": "A: 50/200 MA strength", "B": "B: 12-1 momentum"}[k], **v} for k, v in sig.items()])
    sqdisp = pd.DataFrame({
        "Signal": sq["signal"], "Mean IC": sq["mean_ic"].map(lambda x: fmt_num(x, 3)),
        "IC t-stat": sq["ic_t_stat"].map(fmt_num), "Months IC > 0": sq["pct_months_ic_positive"].map(lambda x: f"{x:.0%}"),
        **{f"Q{i} next month": sq[f"q{i}_avg_next_month"].map(lambda x: fmt_pct(x, digits=2)) for i in range(1, 6)},
        "Top − bottom": sq["top_minus_bottom"].map(lambda x: fmt_pct(x, digits=2)),
    })
    metrics.write_table(sq, f"signal_quality_{period}", display=sqdisp)

    # ---- Ken French momentum (UMD) check: B before costs, at UMD's size (100% long + 100% short)
    gross_b = runs["B"][1].daily
    b2 = 2 * (gross_b["return"] - gross_b["rf"])
    both = pd.concat([rfp["mom"], b2], axis=1, keys=["umd", "b"]).dropna()
    mu, mb = metrics.monthly(both["umd"]), metrics.monthly(both["b"])
    beta_umd = float(np.polyfit(both["umd"], both["b"], 1)[0])
    umd = pd.DataFrame([
        ("Period compared", f"{both.index[0].date()} to {both.index[-1].date()}"),
        ("Correlation, daily", f"{both['umd'].corr(both['b']):.2f}"),
        ("Correlation, monthly", f"{mu.corr(mb):.2f}"),
        ("Months moving in the same direction", f"{(np.sign(mu) == np.sign(mb)).mean():.0%}"),
        ("B's move per 1% UMD move", f"{beta_umd:.2f}%"),
        ("UMD average return / yr (before costs)", fmt_pct(both["umd"].mean() * 252)),
        ("B average return / yr (before costs, UMD's size)", fmt_pct(both["b"].mean() * 252)),
        ("UMD Sharpe", fmt_num(metrics.sharpe(both["umd"]))),
        ("B Sharpe (before costs)", fmt_num(metrics.sharpe(both["b"]))),
    ], columns=["item", "value"])
    metrics.write_table(umd, f"umd_check_{period}")

    # ---- charts
    yrs = f"{idx[0].year}–{idx[-1].year}"
    a_net, b_net, lo_net = runs["A"][0].daily, runs["B"][0].daily, runs["B_long_only"][0].daily
    spy_r = spy.loc[idx]
    growth = lambda r: (1 + r).cumprod()  # noqa: E731
    plots.line_chart(
        {"A: MA crossover (daily)": growth(a_net["return"]), "B: 12-1 momentum (monthly)": growth(b_net["return"]),
         "SPY (buy and hold)": growth(spy_r)},
        name=f"growth_{period}", colors=[COLORS["A"], COLORS["B"], COLORS["SPY"]],
        title="Strategies A and B vs. holding the market",
        subtitle=f"Growth of $1 after costs, {yrs} (log scale)", log=True, yfmt="${x:,.2f}", end_fmt="${:,.2f}")
    plots.line_chart(
        {"Long-only momentum (top 20%)": growth(lo_net["return"]), "SPY (buy and hold)": growth(spy_r)},
        name=f"long_only_{period}", colors=[COLORS["LONG"], COLORS["SPY"]],
        title="Long-only momentum vs. holding the market",
        subtitle=f"Growth of $1 after costs, {yrs} (log scale)", log=True, yfmt="${x:,.0f}", end_fmt="${:,.2f}")
    dd = lambda r: growth(r) / growth(r).cummax() - 1  # noqa: E731
    plots.line_chart(
        {"A: MA crossover (daily)": dd(a_net["return"]), "B: 12-1 momentum (monthly)": dd(b_net["return"]),
         "SPY (buy and hold)": dd(spy_r)},
        name=f"drawdowns_{period}", colors=[COLORS["A"], COLORS["B"], COLORS["SPY"]],
        title="How far each was below its previous high", subtitle=f"Drawdown after costs, {yrs}",
        yfmt="{x:.0%}", end_labels=False, zero_line=True, legend_loc="lower left")
    ex = lambda d: d["return"] - d["rf"]  # noqa: E731
    roll = lambda x: (x.rolling(252).mean() / x.rolling(252).std() * np.sqrt(252)).dropna()  # noqa: E731
    plots.line_chart(
        {"A: MA crossover (daily)": roll(ex(a_net)), "B: 12-1 momentum (monthly)": roll(ex(b_net)),
         "SPY (buy and hold)": roll(spy_r - rf.loc[idx])},
        name=f"rolling_sharpe_{period}", colors=[COLORS["A"], COLORS["B"], COLORS["SPY"]],
        title="Risk-adjusted return over the previous 12 months", subtitle=f"Rolling 12-month Sharpe ratio after costs, {yrs}",
        yfmt="{x:.1f}", end_fmt="{:.2f}", zero_line=True)
    net_exp = a_net["net"]
    low = net_exp.idxmin()
    plots.line_chart(
        {"Strategy A net exposure": net_exp * 100}, name=f"a_net_exposure_{period}", colors=[COLORS["A"]],
        title="Strategy A's net market exposure",
        subtitle=f"Long minus short, % of capital, {yrs}", yfmt="{x:+.0f}%", end_fmt="{:+.0f}%", zero_line=True,
        area=True, notes=[(low, net_exp.loc[low] * 100, f"{low:%b %Y}: {net_exp.loc[low]:+.0%}", -14, 6)])
    qa = [sig["A"][f"q{i}_avg_next_month"] for i in range(1, 6)]
    qb = [sig["B"][f"q{i}_avg_next_month"] for i in range(1, 6)]
    plots.bar_chart(
        {"A signal (50/200 MA strength)": qa, "B signal (12-1 momentum)": qb},
        ["Q1 weakest", "Q2", "Q3", "Q4", "Q5 strongest"], name=f"quintiles_{period}",
        colors=[COLORS["A"], COLORS["B"]],
        title="Next-month return by signal strength",
        subtitle=f"Average next-month return by signal quintile, {yrs}", yfmt="{x:.1%}", value_fmt="{:.2%}")
    plots.line_chart(
        {"Ken French momentum factor (UMD)": growth(both["umd"]), "Our B, same size as UMD": growth(both["b"])},
        name=f"umd_vs_b_{period}", colors=[COLORS["UMD"], COLORS["B"]],
        title="Our Strategy B vs. the academic momentum factor (UMD)",
        subtitle=f"Growth of $1 before costs, {yrs}; B scaled to 100% long + 100% short like UMD",
        yfmt="${x:,.2f}", end_fmt="${:,.2f}")

    # ---- facts the write-up quotes that aren't in a table
    import json

    facts = {
        "period_start": str(idx[0].date()), "period_end": str(idx[-1].date()),
        "a_min_net_exposure": float(net_exp.min()), "a_min_net_exposure_date": str(net_exp.idxmin().date()),
        "a_max_net_exposure": float(net_exp.max()), "a_avg_long_count": float(a_net["n_long"].mean()),
        "a_avg_short_count": float(a_net["n_short"].mean()),
        "b_avg_long_count": float(b_net["n_long"].mean()),
    }
    (metrics.TABLE_DIR / f"facts_{period}.json").write_text(json.dumps(facts, indent=2))

    print(disp[short_cols].to_string(index=False))
    print(f"\nwrote tables and charts with suffix _{period}")


if __name__ == "__main__":
    main()
