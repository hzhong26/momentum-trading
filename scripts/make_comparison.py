"""Phase 6: development period vs. final test, and the combined 2010-2026 picture.

    python scripts/make_comparison.py

Runs each strategy once per period (dev config and final config, each inside its own
period guard) and joins the two daily return series for the combined view. Writes
results/tables/dev_vs_final and results/figures/growth_2010_2026.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from momentum import data, metrics, plots
from momentum.backtest import Costs, run_backtest
from momentum.config import CONFIG_DIR, load_config, period_range
from momentum.market import MarketData
from momentum.metrics import fmt_num, fmt_pct
from momentum.plots import COLORS
from momentum.portfolio import make_strategy

ROWS = {"A": "A: MA crossover (daily)", "B": "B: 12-1 momentum (monthly)", "B_daily_buffer": "B: daily + buffer",
        "B_long_only": "Long-only momentum", "EW": "Equal-weight universe"}


def main() -> None:
    dev, final = load_config(CONFIG_DIR / "baseline.yaml"), load_config(CONFIG_DIR / "final.yaml")
    market = MarketData.from_processed(dev)
    rf = data.load_panel("risk_free")["rf"]
    spy = data.load_panel("benchmarks")["SPY"].pct_change()
    ev = dev["evaluation"]
    series = {}
    for key, label in ROWS.items():
        parts = [run_backtest(market, make_strategy(key, cfg), *period_range(cfg), rf, Costs.from_config(cfg)).daily["return"]
                 for cfg in (dev, final)]
        series[label] = pd.concat(parts)
    idx = series[ROWS["A"]].index
    series["SPY (buy and hold)"] = spy.loc[idx]
    split = pd.Timestamp(final["dates"]["final_start"])

    def stats(r: pd.Series) -> dict:
        f = rf.reindex(r.index)
        t = metrics.cautious_tstat(metrics.monthly(r) - metrics.monthly(f), ev["newey_west_lags"])
        return {"sharpe": metrics.sharpe(r - f), "t": t, "ret": metrics.annual_return(r)}

    rows = []
    for label, r in series.items():
        d, fi, al = stats(r.loc[:split - pd.Timedelta(days=1)]), stats(r.loc[split:]), stats(r)
        rows.append({"strategy": label, "sharpe_dev": d["sharpe"], "t_dev": d["t"], "sharpe_final": fi["sharpe"],
                     "t_final": fi["t"], "sharpe_all": al["sharpe"], "t_all": al["t"], "return_all": al["ret"],
                     "likely_luck_all": "Yes" if abs(al["t"]) < ev["luck_t_threshold"] else "No"})
    df = pd.DataFrame(rows)
    y0, y1 = idx[0].year, idx[-1].year
    disp = pd.DataFrame({
        "Strategy": df["strategy"],
        f"Sharpe {y0}–{split.year - 1}": df["sharpe_dev"].map(fmt_num), f"t-stat {y0}–{split.year - 1}": df["t_dev"].map(fmt_num),
        f"Sharpe {split.year}–{y1}": df["sharpe_final"].map(fmt_num), f"t-stat {split.year}–{y1}": df["t_final"].map(fmt_num),
        f"Sharpe {y0}–{y1}": df["sharpe_all"].map(fmt_num), f"t-stat {y0}–{y1}": df["t_all"].map(fmt_num),
        f"Return / yr {y0}–{y1}": df["return_all"].map(fmt_pct), "Likely luck?": df["likely_luck_all"],
    })
    metrics.write_table(df, "dev_vs_final", display=disp)

    growth = {k: (1 + series[k]).cumprod() for k in (ROWS["A"], ROWS["B"], "SPY (buy and hold)")}
    plots.line_chart(growth, name=f"growth_{y0}_{y1}", colors=[COLORS["A"], COLORS["B"], COLORS["SPY"]],
                     title="Strategies A and B vs. holding the market, development period and final test",
                     subtitle=f"Growth of $1 after costs, {y0}–{y1} (log scale)", log=True, yfmt="${x:,.2f}",
                     end_fmt="${:,.2f}", vline=(split, "Final test starts"))
    print(disp.to_string(index=False))


if __name__ == "__main__":
    main()
