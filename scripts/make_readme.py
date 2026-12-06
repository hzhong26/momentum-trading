"""Write README.md from the results files (Phase 7). Every number is read from results/tables/.

    python scripts/make_readme.py
"""

from __future__ import annotations

import json

import pandas as pd

from momentum.config import PROJECT_ROOT

TABLES = PROJECT_ROOT / "results" / "tables"


def pct(x, signed=True, digits=1):
    if round(abs(x) * 100, digits) == 0:
        x = 0.0
    s = f"{x:+.{digits}%}" if signed and x != 0 else f"{x:.{digits}%}"
    return s.replace("-", "−")


def num(x, digits=2):
    if round(abs(x), digits) == 0:
        x = 0.0
    return f"{x:.{digits}f}".replace("-", "−")


def md_table(headers, rows, numeric_from=1):
    align = ["---" if i < numeric_from else "---:" for i in range(len(headers))]
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(align) + "|"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def main() -> None:
    T = lambda name: pd.read_csv(TABLES / f"{name}.csv")  # noqa: E731
    s, sf = T("summary_dev").set_index("strategy"), T("summary_final").set_index("strategy")
    dvf = T("dev_vs_final").set_index("strategy")
    rb, rbf = T("random_benchmark_dev").set_index("strategy"), T("random_benchmark_final").set_index("strategy")
    sq, sqf = T("signal_quality_dev"), T("signal_quality_final")
    co = T("costs_dev").set_index("strategy")
    sv = T("survivorship_dev").set_index("strategy")
    fq = T("frequency_dev").set_index("strategy")
    sc = T("sector_compare_dev").set_index("strategy")
    tg = T("tuning_grid_dev")
    surv = T("survivorship_data_check")
    dq = T("data_quality").set_index("item")["value"]
    umd = T("umd_check_dev").set_index("item")["value"]
    umdf = T("umd_check_final").set_index("item")["value"]
    f, ff = (json.loads((TABLES / f"facts_{p}.json").read_text()) for p in ("dev", "final"))
    y0, y1, fy0, fy1 = f["period_start"][:4], f["period_end"][:4], ff["period_start"][:4], ff["period_end"][:4]
    years = int(fy1) - int(y0) + 1

    A, AM, B, BD, BB, BS, LO, EW, SPY = ("A: MA crossover (daily)", "A: MA crossover (monthly)", "B: 12-1 momentum (monthly)",
                                         "B: daily, no buffer", "B: daily + buffer", "B: sector-aware", "Long-only momentum",
                                         "Equal-weight universe", "SPY (buy and hold)")
    full = surv[surv["period"].str.contains("full")].set_index("portfolio")
    hist_gap = full.loc["Historical list (our universe)"].gap_vs_rsp_per_year
    today_gap = full.loc["Today's list (survivorship-biased)"].gap_vs_rsp_per_year
    near = tg[tg["setting"].str.startswith("100/250")].iloc[0]
    max_t = tg[["t_1", "t_2", "t_full"]].abs().max().max()
    um = lambda d: {k: v.replace("-", "−") for k, v in d.items()}  # noqa: E731
    umd, umdf = um(umd), um(umdf)

    headline = md_table(
        ["Strategy", f"Sharpe {y0}–{y1}", f"Sharpe {fy0}–{fy1}", f"Sharpe {y0}–{fy1}", f"t-stat {y0}–{fy1}", f"Return / yr {y0}–{fy1}"],
        [[k, num(r.sharpe_dev), num(r.sharpe_final), num(r.sharpe_all), num(r.t_all), pct(r.return_all)] for k, r in dvf.iterrows()])
    dev_rows = [[k, num(r.net_sharpe), num(r.t_stat), r.likely_luck, pct(r.alpha), num(r.beta), f"{r.avg_size:.2f}x",
                 pct(r.max_drawdown), "–" if pd.isna(r.cost_drag_per_year) else pct(r.cost_drag_per_year, False)]
                for k, r in s.iterrows()]
    fin_rows = [[k, num(r.net_sharpe), num(r.t_stat), r.likely_luck, pct(r.alpha), num(r.beta), pct(r.annual_return), pct(r.max_drawdown)]
                for k, r in sf.iterrows()]
    q_rows = [[name, *[pct(row[f"q{i}_avg_next_month"], digits=2) for i in range(1, 6)], num(row.mean_ic, 3)]
              for name, row in ((f"B, {y0}–{y1}", sq.iloc[1]), (f"B, {fy0}–{fy1}", sqf.iloc[1]),
                                (f"A, {y0}–{y1}", sq.iloc[0]), (f"A, {fy0}–{fy1}", sqf.iloc[0]))]

    text = f"""# Does momentum still work in S&P 500 stocks?

A backtest of two classic momentum strategies on the S&P 500 as it actually was on each day, {y0}–{fy1}, with realistic trading costs, look-ahead tests, and a final test on {fy0}–{fy1} data that was held back until every setting was locked.

Full write-up: [harleyzhong.com/me/projects/momentum](https://harleyzhong.com/me/projects/momentum)

**Short answer: no.** Over {years} years, neither strategy earned a measurable return above Treasury bills, while holding SPY returned {pct(dvf.loc[SPY].return_all)} a year. Momentum came back a little in the final test ({fy0}–{fy1}), and my version tracked the academic momentum factor closely, but it still wasn't statistically reliable.

![Growth of $1](results/figures/growth_{y0}_{fy1}.png)

{headline}

After trading and borrowing costs. A t-stat below 2 means a result can't be told apart from luck. All strategies use the textbook settings throughout.

## The question

Momentum is the idea that stocks that have gone up keep going up for a while. I tested two versions on S&P 500 stocks:

- **Strategy A (trend following).** Every day, each stock is long if its 50-day average price is above its 200-day average and short if it's below, with equal sizes. The portfolio leans long when most stocks are trending up. Sizes reset monthly; between resets, only stocks whose averages cross get traded.
- **Strategy B (cross-sectional momentum).** At each month-end, rank stocks by their return over the past 12 months, skipping the latest month. Buy the top 20% and short the bottom 20%, equal money on each side. B only cares whether winners beat losers.

I also ran B checked daily (with and without a buffer), B ranked within each sector, a long-only version of B, and an equal-weight portfolio of every index member as a benchmark.

## Data

- **Universe:** the S&P 500 as it was on each day, from the [fja05680/sp500](https://github.com/fja05680/sp500) membership history, extended to November {fy1} from Wikipedia's current list. Using today's list would only include companies that survived and grew.
- **Prices and sectors:** Yahoo Finance, plus [Alpaca](https://alpaca.markets/data) for members that were bought out or delisted from 2016 on (Yahoo deletes their history; their sectors are set by hand). **Risk-free rate:** 3-month Treasury bills (FRED). **Academic momentum factor:** Ken French Data Library.
- **Survivorship bias, measured.** Yahoo has no prices for {dq["  with no Yahoo data (bought out / bankrupt / renamed)"]} of the {dq["Tickers ever in the index since 2008"]} tickers in the index since 2008 (bought out or bankrupt). Alpaca fills in {dq["  filled from Alpaca, prices from 2016-01-04 (members from 2016 on)"]} of them from 2016 on; a stock that stops trading is paid out at its last price. Compared with RSP, a real equal-weight S&P 500 fund, an equal-weight portfolio of today's list overstates returns by {pct(today_gap, False)} a year; my historical list by {pct(hist_gap, False)}, mostly before 2016.
- **Cleaning:** {dq["Renamed tickers mapped (config/ticker_renames.csv)"]} renamed tickers mapped by hand (FB → META), {dq["Membership spells removed after review (config/membership_overrides.csv)"]} reused-ticker price series removed, {dq["Broken spin-off/dividend adjustments repaired (set to 0% that day)"]} broken spin-off adjustments repaired, one share class per company.

![Survivorship check](results/figures/survivorship_check.png)

## Method

- **No look-ahead, by design.** On each day the strategy receives a read-only copy of the data up to that day's close (the information set F_t) and nothing else. It decides, and the trade happens at the next day's close. A test scrambles every price after a date and checks that every earlier decision and return is identical; a deliberately cheating strategy fails it.
- **Costs:** 0.10% per trade, 1% a year to borrow shares, cash earns the T-bill rate. Results at four cost levels are in `results/tables/costs_*`.
- **Split:** every decision was made on {y0}–{y1}. A small grid of alternative settings was tested under a rule committed to git before it ran. The final test ({fy0}–{fy1}) was run once, after everything was locked.
- **Statistics:** Sharpe ratios on daily returns above the T-bill rate; t-stats on monthly returns, the more cautious of the plain and Newey-West versions; alpha and beta against SPY.

## Results, {y0}–{y1} (development period)

{md_table(["Strategy", "Sharpe", "t-stat", "Likely luck?", "Alpha / yr", "Beta", "Avg size", "Max drawdown", "Cost drag / yr"], dev_rows)}

**The signals didn't predict returns.** Sorting stocks into five groups by signal strength, next-month returns were flat across the groups in {y0}–{y1} (mean IC {num(sq.iloc[1].mean_ic, 3)} for B). In {fy0}–{fy1}, B's groups rose from weakest to strongest (IC {num(sqf.iloc[1].mean_ic, 3)}), but not by enough to be reliable.

{md_table(["Signal", "Q1 weakest", "Q2", "Q3", "Q4", "Q5 strongest", "Mean IC"], q_rows)}

**A's gain was market timing, not stock picking.** I ran 500 versions of A with the same number of longs and shorts every day but random stocks. {pct(rb.loc[A].share_random_at_least_as_good, False, 0)} of them did at least as well as the real A before costs (Sharpe {num(rb.loc[A].real_sharpe_before_costs)} vs. a random average of {num(rb.loc[A].random_mean)}). B sat in the middle of its own random versions ({pct(rb.loc[B].share_random_at_least_as_good, False, 0)} at least as good).

![Strategy A vs random picks](results/figures/random_a_dev.png)

**Other checks** ({y0}–{y1}):

- **Costs aren't why B fails.** B's Sharpe is {num(co.loc[B].sharpe_frictionless)} even with no costs, and {num(co.loc[B].sharpe_stress)} at high costs.
- **Checking daily adds trading, not signal.** B's Sharpe before costs is about the same monthly ({num(fq.loc[B].sharpe_before_costs)}) or daily ({num(fq.loc[BD].sharpe_before_costs)}), but daily checking costs {pct(fq.loc[BD].trading_cost_per_year_size_adj, False)} a year against {pct(fq.loc[B].trading_cost_per_year_size_adj, False)}.
- **Sector bets.** B's net sector bets averaged {pct(sc.loc[B].avg_sector_tilt, False, 0)} of capital. Ranking within sectors cut that to {pct(sc.loc[BS].avg_sector_tilt, False, 1)} and the worst fall from {pct(sc.loc[B].max_drawdown)} to {pct(sc.loc[BS].max_drawdown)}, with a similar Sharpe ({num(sc.loc[BS].net_sharpe)}).
- **Survivorship, on the strategies.** Running on today's list would have inflated long-only momentum by {pct(sv.loc[LO].return_difference, False)} a year, A by {pct(sv.loc[A].return_difference, False)} and B by {pct(sv.loc[B].return_difference, False)}.
- **Settings.** {len(tg) - 2} alternatives (20/100 and 100/250-day averages; 6, 9 and 12-month lookbacks with 10/20/30% tails) were tested under a rule committed before running. None passed. All nine B settings lost money in both halves of the development period; A's 100/250 missed by a hair (Sharpe {num(near.sharpe_2, 3)} in 2018–2021). No setting reached a t-stat of 2 (highest {num(max_t)}).

![Strategy B settings grid](results/figures/tuning_b_dev.png)

## Final test, {fy0}–{fy1} (run once)

{md_table(["Strategy", "Sharpe", "t-stat", "Likely luck?", "Alpha / yr", "Beta", "Return / yr", "Max drawdown"], fin_rows)}

B improved: its ranking pointed the right way, it beat {pct(1 - rbf.loc[B].share_random_at_least_as_good, False, 0)} of its random versions before costs, and after costs it returned {pct(sf.loc[B].annual_return)} a year, a little above Treasury bills. A lost to Treasury bills in a choppy market. Over five years even SPY's t-stat is only {num(sf.loc[SPY].t_stat)}, so the final test adds evidence without settling anything on its own.

## Checking the engine

Strategy B was compared with Ken French's momentum factor (UMD), built from all US stocks. At the same size and before costs, the daily correlation was {umd["Correlation, daily"]} in {y0}–{y1} and {umdf["Correlation, daily"]} in {fy0}–{fy1}. B earned {umd["B average return / yr (before costs, UMD's size)"]} a year against UMD's {umd["UMD average return / yr (before costs)"]} in the development period (UMD includes small caps, where momentum is stronger), and {umdf["B average return / yr (before costs, UMD's size)"]} against {umdf["UMD average return / yr (before costs)"]} in the final test.

## Limitations

- {dq["  still without prices (left the index before 2016)"]} members since 2010 have no prices, all of them gone from the index before 2016, when Alpaca's history starts; the leftover bias is about {pct(hist_gap, False)} a year in equal-weight returns, mostly before 2016.
- Borrow costs are an assumption (1% a year for every stock). Sector labels are Yahoo's current labels (set by hand for the delisted stocks filled in from Alpaca).
- One universe, a 12-year development period and a 5-year final test. Neither window can separate strategies whose Sharpe ratios differ by a few tenths.
- Yahoo's data has errors. The ones I found are fixed and logged; others may remain.

## Reproduce

Requires Python 3.11+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
python scripts/get_data.py        # downloads once (about 15 minutes)
python scripts/build_data.py      # cleans the data, runs the data checks
python scripts/make_results.py    # tables and charts, {y0}–{y1}
python scripts/make_checks.py     # costs, random picks, sectors, survivorship (about 4 minutes)
python scripts/make_tuning.py     # settings grid under the pre-committed rule
python scripts/make_results.py --config config/final.yaml   # final test
python scripts/make_checks.py --config config/final.yaml
python scripts/make_comparison.py # development vs. final test
python scripts/make_readme.py     # this file
pytest                            # look-ahead, engine, strategy, metric and data tests
```

Downloaded data goes to `data/` (not committed). Every table and chart in `results/` is written by the scripts, never edited by hand.

## Project layout

```
config/          settings (baseline.yaml, tuned.yaml, final.yaml) and hand-checked data fixes
src/momentum/    data, universe, market (the information gate), signals, portfolio, backtest, metrics, plots
scripts/         one script per step, in the order above
tests/           look-ahead (future-scramble), hand-calculated accounting, strategy rules, metrics, data integrity
results/         tables (.csv and .md) and figures
PLAN.md          the research plan and every design decision
research_log.md  every experiment, data decision and plan change, including failures
```
"""
    assert "—" not in text, "em dash in README"
    (PROJECT_ROOT / "README.md").write_text(text, encoding="utf-8")
    print(f"wrote README.md ({len(text.split())} words)")


if __name__ == "__main__":
    main()
