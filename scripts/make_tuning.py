"""Phase 5: sensitivity check over a small grid of settings, on the development period only.

    python scripts/make_tuning.py

Applies the decision rule in PLAN.md (Phase 5), which was committed before this script was
first run. Writes:
  results/tables/  tuning_grid_dev (every setting, every rule), tuning_a_dev
  results/figures/ tuning_b_dev (both periods side by side)
  config/tuned.yaml (the settings the final test uses)
"""

from __future__ import annotations

import copy
from datetime import date

import numpy as np
import pandas as pd
import yaml

from momentum import data, metrics, plots
from momentum.backtest import Costs, run_backtest
from momentum.config import CONFIG_DIR, load_config, period_range
from momentum.market import MarketData
from momentum.metrics import fmt_num, fmt_pct
from momentum.portfolio import CrossSectionalMomentum, TrendFollowing

A_GRID = [(20, 100), (50, 200), (100, 250)]
A_TEXTBOOK = (50, 200)
B_LOOKBACKS = {6: 126, 9: 189, 12: 252}   # months -> trading days (skip the latest 21 days)
B_TAILS = [0.10, 0.20, 0.30]
B_TEXTBOOK = (12, 0.20)


def score(market, strategy, start, end, split, rf, costs) -> dict:
    """One continuous run; net Sharpe, t-stat and return on each side of the split."""
    d = run_backtest(market, strategy, start, end, rf, costs).daily
    ex = d["return"] - d["rf"]
    out = {"sharpe_full": metrics.sharpe(ex),
           "t_full": metrics.cautious_tstat(metrics.monthly(d["return"]) - metrics.monthly(d["rf"]), 3)}
    for tag, sl in (("1", slice(None, split)), ("2", slice(split + pd.Timedelta(days=1), None))):
        r, f = d["return"].loc[sl], d["rf"].loc[sl]
        out[f"sharpe_{tag}"] = metrics.sharpe(ex.loc[sl])
        out[f"return_{tag}"] = metrics.annual_return(r)
        out[f"t_{tag}"] = metrics.cautious_tstat(metrics.monthly(r) - metrics.monthly(f), 3)
    return out


def rules(x: dict, tb: dict) -> tuple[bool, bool]:
    """Rule 1: positive in both periods. Rule 2: beats the textbook setting in both periods."""
    return (x["sharpe_1"] > 0 and x["sharpe_2"] > 0,
            x["sharpe_1"] > tb["sharpe_1"] and x["sharpe_2"] > tb["sharpe_2"])


def main() -> None:
    cfg = load_config()
    if cfg["period"] != "dev":
        raise SystemExit("tuning only runs on the development period")
    start, end = period_range(cfg)
    split = pd.Timestamp(cfg["dates"]["tuning_train_end"])
    p1, p2 = f"{start.year}–{split.year}", f"{split.year + 1}–{end.year}"
    market = MarketData.from_processed(cfg)
    rf = data.load_panel("risk_free")["rf"]
    costs = Costs.from_config(cfg)
    a, b, gross = cfg["strategy_a"], cfg["strategy_b"], cfg["portfolio"]["gross_exposure"]

    # ---- run the grid
    A, AM = {}, {}
    for s, l in A_GRID:
        A[s, l] = score(market, TrendFollowing(s, l, check=a["check_frequency"], gross=gross), start, end, split, rf, costs)
        AM[s, l] = score(market, TrendFollowing(s, l, check="monthly", gross=gross), start, end, split, rf, costs)
    B = {}
    for m, days in B_LOOKBACKS.items():
        for tail in B_TAILS:
            B[m, tail] = score(market, CrossSectionalMomentum(days, b["skip_days"], tail, tail, "monthly",
                                                              min_per_side=b["min_stocks_per_side"], gross=gross),
                               start, end, split, rf, costs)
    print("grid done")

    # ---- apply the rule (PLAN.md, Phase 5)
    rows = []
    for key, x in A.items():
        r1, r2 = rules(x, A[A_TEXTBOOK])
        m1, m2 = rules(AM[key], AM[A_TEXTBOOK])  # neighbour for A: same setting checked monthly
        rows.append({"strategy": "A", "setting": f"{key[0]}/{key[1]}-day averages", "key": key,
                     "textbook": key == A_TEXTBOOK, **x, "rule1": r1, "rule2": r2, "rule3": m1 and m2,
                     "neighbour_note": f"same setting checked monthly: Sharpe {AM[key]['sharpe_1']:.2f} / {AM[key]['sharpe_2']:.2f}"})
    ms, ts = list(B_LOOKBACKS), B_TAILS
    for (m, tail), x in B.items():
        r1, r2 = rules(x, B[B_TEXTBOOK])
        i, j = ms.index(m), ts.index(tail)
        nbrs = [(ms[i2], ts[j2]) for i2, j2 in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1))
                if 0 <= i2 < len(ms) and 0 <= j2 < len(ts) and (ms[i2], ts[j2]) != B_TEXTBOOK]
        passing = [n for n in nbrs if all(rules(B[n], B[B_TEXTBOOK]))]
        rows.append({"strategy": "B", "setting": f"{m}-month momentum, top/bottom {tail:.0%}", "key": (m, tail),
                     "textbook": (m, tail) == B_TEXTBOOK, **x, "rule1": r1, "rule2": r2, "rule3": bool(passing),
                     "neighbour_note": "passing neighbours: " + (", ".join(f"{n[0]}m/{n[1]:.0%}" for n in passing) or "none")})
    grid = pd.DataFrame(rows)
    grid["passes"] = ~grid["textbook"] & grid["rule1"] & grid["rule2"] & grid["rule3"]

    decision = {}
    for strat in ("A", "B"):
        cands = grid[(grid["strategy"] == strat) & grid["passes"]]
        if len(cands):
            best = cands.loc[cands[["sharpe_1", "sharpe_2"]].min(axis=1).idxmax()]
            decision[strat] = (best["key"], f"switched to {best['setting']}: passed all three rules")
        else:
            decision[strat] = (A_TEXTBOOK if strat == "A" else B_TEXTBOOK, "kept the textbook setting: no other setting passed all three rules")

    # ---- tables
    yn = lambda v: "yes" if v else "no"  # noqa: E731
    out = grid.drop(columns=["key"])
    disp = pd.DataFrame({
        "Strategy": grid["strategy"], "Setting": grid["setting"] + np.where(grid["textbook"], " (textbook)", ""),
        f"Sharpe {p1}": grid["sharpe_1"].map(fmt_num), f"Sharpe {p2}": grid["sharpe_2"].map(fmt_num),
        f"t-stat {p1}": grid["t_1"].map(fmt_num), f"t-stat {p2}": grid["t_2"].map(fmt_num),
        f"Return / yr {p1}": grid["return_1"].map(fmt_pct), f"Return / yr {p2}": grid["return_2"].map(fmt_pct),
        "1: positive both": np.where(grid["textbook"], "–", grid["rule1"].map(yn)),
        "2: beats textbook both": np.where(grid["textbook"], "–", grid["rule2"].map(yn)),
        "3: neighbour passes": np.where(grid["textbook"], "–", grid["rule3"].map(yn)),
        "Passes": np.where(grid["textbook"], "–", grid["passes"].map(yn)),
    })
    metrics.write_table(out, "tuning_grid_dev", display=disp)
    a_tab = pd.DataFrame([{"setting": f"{s}/{l}", "check": chk, **v} for (s, l) in A_GRID
                          for chk, v in (("daily", A[s, l]), ("monthly", AM[s, l]))])
    a_disp = pd.DataFrame({"Averages": a_tab["setting"] + np.where(a_tab["setting"] == "50/200", " (textbook)", ""),
                           "Checked": a_tab["check"], f"Sharpe {p1}": a_tab["sharpe_1"].map(fmt_num),
                           f"Sharpe {p2}": a_tab["sharpe_2"].map(fmt_num), "Sharpe 2010–2021": a_tab["sharpe_full"].map(fmt_num)})
    metrics.write_table(a_tab, "tuning_a_dev", display=a_disp)

    # ---- heatmaps for B: lookback x cut-off, both periods side by side, textbook outlined
    hm = {tag: pd.DataFrame([[B[m, t][f"sharpe_{tag}"] for t in ts] for m in ms],
                            index=[f"{m}-month lookback" for m in ms], columns=[f"Top/bottom {t:.0%}" for t in ts])
          for tag in ("1", "2")}
    plots.heatmap_pair(hm["1"], hm["2"], p1, p2, name="tuning_b_dev", highlight=(ms.index(12), ts.index(0.20)),
                       title="Strategy B's Sharpe ratio for 9 settings",
                       subtitle="After costs. Outlined: the textbook setting. Blue = positive, red = negative")

    # ---- config/tuned.yaml
    tuned = copy.deepcopy(cfg)
    tuned["name"] = "tuned"
    (sa, la), (mb, tb) = decision["A"][0], decision["B"][0]
    tuned["strategy_a"].update(short_window=sa, long_window=la)
    tuned["strategy_b"].update(lookback_days=B_LOOKBACKS[mb], entry_pct=tb, exit_pct=max(tb, b["exit_pct"]))
    header = (f"# Settings for the final test, chosen by the Phase 5 rule in PLAN.md on {date.today()}.\n"
              f"# Strategy A: {decision['A'][1]}.\n# Strategy B: {decision['B'][1]}.\n"
              "# Written by scripts/make_tuning.py. Do not edit by hand.\n")
    (CONFIG_DIR / "tuned.yaml").write_text(header + yaml.safe_dump(tuned, sort_keys=False))
    load_config(CONFIG_DIR / "tuned.yaml")  # must still pass the config checks

    print(disp.to_string(index=False))
    print(f"\nA: {decision['A'][1]}\nB: {decision['B'][1]}")


if __name__ == "__main__":
    main()
