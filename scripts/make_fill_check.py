"""EXP-022: does filling at the next open instead of the next close change the results?

    python scripts/make_fill_check.py

Runs Strategies A and B in both periods (dev config and final config, each inside its own
period guard) three ways:
  - next close: the engine's default, used for every other result in this project
  - next open:  orders decided at day t's close fill at day t+1's open
  - next open, cautious: same, but an open exactly equal to the previous close (to the cent)
    is treated as possibly stale and that order fills at the close instead. A stale open
    would let a trade fill at the very close the signal was computed from.

A sensitivity check only: the strategies, settings and conclusions are not changed by it.
Writes results/tables/fill_timing.
"""

from __future__ import annotations

import pandas as pd

from momentum import data, metrics
from momentum.backtest import Costs, run_backtest
from momentum.config import CONFIG_DIR, load_config, period_range
from momentum.market import MarketData, load_share_classes
from momentum.metrics import fmt_num, fmt_pct
from momentum.portfolio import make_strategy

STRATEGIES = {"A": "A: MA crossover (daily)", "B": "B: 12-1 momentum (monthly)"}


def make_market(cfg: dict, adj_open: pd.DataFrame) -> MarketData:
    sectors = pd.read_parquet(data.PROCESSED_DIR / "sectors.parquet").set_index("ticker")["sector"]
    return MarketData(data.load_panel("adj_close"), data.load_panel("membership"), cfg["universe"]["min_history_days"],
                      sectors=sectors, share_classes=load_share_classes(), adj_open=adj_open)


def main() -> None:
    dev, final = load_config(CONFIG_DIR / "baseline.yaml"), load_config(CONFIG_DIR / "final.yaml")
    rf = data.load_panel("risk_free")["rf"]
    spy = data.load_panel("benchmarks")["SPY"].pct_change()
    ev = dev["evaluation"]

    adj, close, adj_open = data.load_panel("adj_close"), data.load_panel("close"), data.load_panel("adj_open")
    raw_open = adj_open * close / adj
    stale = (raw_open - close.shift(1)).abs().lt(0.005)  # open equal to the previous close, to the cent
    cautious = adj_open.mask(stale)
    markets = {"next close": make_market(dev, adj_open), "next open": make_market(dev, adj_open),
               "next open, cautious": make_market(dev, cautious)}

    rows = []
    for cfg in (dev, final):
        start, end = period_range(cfg)
        period = f"{start.year}–{end.year}"
        for key, label in STRATEGIES.items():
            for how, market in markets.items():
                fill = "close" if how == "next close" else "open"
                net = run_backtest(market, make_strategy(key, cfg), start, end, rf, Costs.from_config(cfg), fill=fill)
                gross = run_backtest(market, make_strategy(key, cfg), start, end, rf, Costs(0, 0), fill=fill)
                s = metrics.summarize(net, spy - rf, gross, nw_lags=ev["newey_west_lags"], luck_t=ev["luck_t_threshold"])
                g = metrics.summarize(gross, spy - rf, nw_lags=ev["newey_west_lags"], luck_t=ev["luck_t_threshold"])
                rows.append({"period": period, "strategy": label, "fill": how,
                             "annual_return_before_costs": g["annual_return"], "sharpe_before_costs": g["net_sharpe"],
                             "annual_return": s["annual_return"], "net_sharpe": s["net_sharpe"], "t_stat": s["t_stat"],
                             "likely_luck": s["likely_luck"], "turnover_per_year": s["turnover_per_year"],
                             "trading_cost_per_year": s["trading_cost_per_year"]})
    df = pd.DataFrame(rows)
    base = df[df["fill"] == "next close"].set_index(["period", "strategy"])["annual_return"]
    df["return_vs_next_close"] = df["annual_return"] - [base[p, s] for p, s in zip(df["period"], df["strategy"])]

    disp = pd.DataFrame({
        "Period": df["period"], "Strategy": df["strategy"], "Fill": df["fill"],
        "Return / yr before costs": df["annual_return_before_costs"].map(fmt_pct),
        "Return / yr after costs": df["annual_return"].map(fmt_pct),
        "Change vs. next close": df["return_vs_next_close"].map(lambda x: fmt_pct(x, digits=2)),
        "Sharpe after costs": df["net_sharpe"].map(fmt_num), "t-stat": df["t_stat"].map(fmt_num),
        "Likely luck?": df["likely_luck"], "Turnover / yr": df["turnover_per_year"].map(lambda x: fmt_pct(x, signed=False, digits=0)),
    })
    metrics.write_table(df, "fill_timing", display=disp)
    print(disp.to_string(index=False))

    member = data.load_panel("membership").reindex(index=adj.index, columns=adj.columns, fill_value=False).astype(bool)
    days = member & adj.notna()
    days = days.loc[str(dev["dates"]["dev_start"]):]
    print(f"\nmember-days with a close: {int(days.sum().sum()):,}; missing open: {int((days & adj_open.isna()).sum().sum()):,}; "
          f"open equal to previous close: {int((days & stale).sum().sum()):,}")


if __name__ == "__main__":
    main()
