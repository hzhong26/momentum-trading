"""Run one strategy over the config's period and print its main numbers.

    python scripts/run_backtest.py --strategy A
    python scripts/run_backtest.py --strategy B --costs stress
    python scripts/run_backtest.py --strategy B --fill open    # fill at the next open (EXP-022)

Strategies: A, A_monthly, B, B_daily (no buffer), B_daily_buffer, B_long_only.
The period comes from the config (period: dev = 2010-2021). Results after 2021 are only
possible with period: final, which is run once at the very end (Phase 6).

Each run also runs the same strategy with zero costs to measure cost drag, and saves
daily results and the trade log to data/runs/ (not committed).
"""

from __future__ import annotations

import argparse
import time

import pandas as pd

from momentum import data, metrics
from momentum.backtest import Costs, run_backtest
from momentum.config import CONFIG_DIR, PROJECT_ROOT, load_config, period_range
from momentum.market import MarketData
from momentum.portfolio import make_strategy

RUN_DIR = PROJECT_ROOT / "data" / "runs"  # git-ignored


def run_named(cfg: dict, market: MarketData, name: str, scenario: str | None = None, fill: str = "close"):
    """Run a strategy variant over the config's period (the period guard lives here)."""
    start, end = period_range(cfg)
    rf = data.load_panel("risk_free")["rf"]
    costs = Costs.from_config(cfg, scenario)
    net = run_backtest(market, make_strategy(name, cfg), start, end, rf, costs, fill=fill)
    gross = run_backtest(market, make_strategy(name, cfg), start, end, rf, Costs(0, 0), fill=fill)
    return net, gross


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--strategy", required=True)
    p.add_argument("--costs", default=None, help="cost scenario (default: the config's)")
    p.add_argument("--config", default=str(CONFIG_DIR / "baseline.yaml"))
    p.add_argument("--fill", choices=["close", "open"], default="close", help="fill orders at the next close (default) or open")
    args = p.parse_args()

    cfg = load_config(args.config)
    t0 = time.time()
    market = MarketData.from_processed(cfg)
    net, gross = run_named(cfg, market, args.strategy, args.costs, args.fill)
    spy = data.load_panel("benchmarks")["SPY"].pct_change()
    rf = data.load_panel("risk_free")["rf"]
    ev = cfg["evaluation"]
    s = metrics.summarize(net, spy - rf, gross, nw_lags=ev["newey_west_lags"], luck_t=ev["luck_t_threshold"],
                          whipsaw_days=cfg["strategy_a"]["whipsaw_days"])

    scenario = args.costs or cfg["costs"]["scenario"]
    out = RUN_DIR / f"{args.strategy}_{scenario}_{cfg['period']}{'_open' if args.fill == 'open' else ''}"
    out.mkdir(parents=True, exist_ok=True)
    net.daily.to_parquet(out / "daily.parquet")
    gross.daily.to_parquet(out / "daily_gross.parquet")
    net.trades.to_csv(out / "trades.csv", index=False)
    pd.Series(s).to_frame("value").to_csv(out / "summary.csv")

    print(f"{net.name}  |  {s['start']} to {s['end']}  |  costs: {scenario}  |  fill: next {args.fill}  |  {time.time() - t0:.1f}s")
    for k, v in s.items():
        if k not in ("strategy", "start", "end"):
            print(f"  {k:24} {v:.4f}" if isinstance(v, float) else f"  {k:24} {v}")
    print(f"saved to {out}")


if __name__ == "__main__":
    main()
