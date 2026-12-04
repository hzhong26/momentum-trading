# Does momentum still work in S&P 500 stocks?

A backtest of two classic momentum strategies on the S&P 500 as it actually was on each day, 2010–2026, with realistic trading costs, look-ahead tests, and a final test on 2022–2026 data that was held back until every setting was locked.

Full write-up: [harleyzhong.com/me/projects/momentum](https://harleyzhong.com/me/projects/momentum)

**Short answer: no.** Over 17 years, neither strategy earned a measurable return above Treasury bills, while holding SPY returned +13.8% a year. Momentum came back a little in the final test (2022–2026), and my version tracked the academic momentum factor closely, but it still wasn't statistically reliable.

![Growth of $1](results/figures/growth_2010_2026.png)

| Strategy | Sharpe 2010–2021 | Sharpe 2022–2026 | Sharpe 2010–2026 | t-stat 2010–2026 | Return / yr 2010–2026 |
|---|---:|---:|---:|---:|---:|
| A: MA crossover (daily) | 0.12 | −0.37 | 0.01 | −0.02 | +1.1% |
| B: 12-1 momentum (monthly) | −0.18 | 0.17 | −0.07 | −0.39 | +0.4% |
| B: daily + buffer | −0.22 | 0.19 | −0.09 | −0.50 | +0.2% |
| Long-only momentum | 0.71 | 0.39 | 0.62 | 3.00 | +12.7% |
| Equal-weight universe | 0.84 | 0.32 | 0.70 | 3.20 | +13.3% |
| SPY (buy and hold) | 0.88 | 0.44 | 0.75 | 3.58 | +13.8% |

After trading and borrowing costs. A t-stat below 2 means a result can't be told apart from luck. All strategies use the textbook settings throughout.

## The question

Momentum is the idea that stocks that have gone up keep going up for a while. I tested two versions on S&P 500 stocks:

- **Strategy A (trend following).** Every day, each stock is long if its 50-day average price is above its 200-day average and short if it's below, with equal sizes. The portfolio leans long when most stocks are trending up. Sizes reset monthly; between resets, only stocks whose averages cross get traded.
- **Strategy B (cross-sectional momentum).** At each month-end, rank stocks by their return over the past 12 months, skipping the latest month. Buy the top 20% and short the bottom 20%, equal money on each side. B only cares whether winners beat losers.

I also ran B checked daily (with and without a buffer), B ranked within each sector, a long-only version of B, and an equal-weight portfolio of every index member as a benchmark.

## Data

- **Universe:** the S&P 500 as it was on each day, from the [fja05680/sp500](https://github.com/fja05680/sp500) membership history, extended to November 2026 from Wikipedia's current list. Using today's list would only include companies that survived and grew.
- **Prices and sectors:** Yahoo Finance. **Risk-free rate:** 3-month Treasury bills (FRED). **Academic momentum factor:** Ken French Data Library.
- **Survivorship bias, measured.** Yahoo has no prices for 244 of the 905 tickers in the index since 2008 (bought out or bankrupt). Compared with RSP, a real equal-weight S&P 500 fund, an equal-weight portfolio of today's list overstates returns by 5.6% a year; my historical list by 1.0%, mostly before 2018.
- **Cleaning:** 41 renamed tickers mapped by hand (FB → META), 6 reused-ticker price series removed, 3 broken Yahoo spin-off adjustments repaired, one share class per company.

![Survivorship check](results/figures/survivorship_check.png)

## Method

- **No look-ahead, by design.** On each day the strategy receives a read-only copy of the data up to that day's close (the information set F_t) and nothing else. It decides, and the trade happens at the next day's close. A test scrambles every price after a date and checks that every earlier decision and return is identical; a deliberately cheating strategy fails it.
- **Costs:** 0.10% per trade, 1% a year to borrow shares, cash earns the T-bill rate. Results at four cost levels are in `results/tables/costs_*`.
- **Split:** every decision was made on 2010–2021. A small grid of alternative settings was tested under a rule committed to git before it ran. The final test (2022–2026) was run once, after everything was locked.
- **Statistics:** Sharpe ratios on daily returns above the T-bill rate; t-stats on monthly returns, the more cautious of the plain and Newey-West versions; alpha and beta against SPY.

## Results, 2010–2021 (development period)

| Strategy | Sharpe | t-stat | Likely luck? | Alpha / yr | Beta | Avg size | Max drawdown | Cost drag / yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A: MA crossover (daily) | 0.12 | 0.35 | Yes | −1.8% | 0.21 | 1.01x | −38.2% | 0.7% |
| A: MA crossover (monthly) | 0.12 | 0.36 | Yes | −3.1% | 0.30 | 1.01x | −38.8% | 0.7% |
| B: 12-1 momentum (monthly) | −0.18 | −0.76 | Yes | −1.4% | −0.02 | 1.01x | −26.5% | 1.1% |
| B: daily, no buffer | −0.34 | −1.36 | Yes | −2.7% | −0.03 | 1.01x | −36.2% | 3.1% |
| B: daily + buffer | −0.22 | −0.89 | Yes | −1.6% | −0.02 | 1.04x | −29.5% | 1.4% |
| B: sector-aware | −0.16 | −0.70 | Yes | −0.9% | −0.01 | 1.01x | −20.6% | 1.2% |
| Long-only momentum | 0.71 | 3.08 | No | −2.1% | 1.11 | 1.00x | −35.7% | 0.7% |
| Equal-weight universe | 0.84 | 3.35 | No | −0.3% | 1.06 | 1.00x | −39.9% | 0.1% |
| SPY (buy and hold) | 0.88 | 3.64 | No | 0.0% | 1.00 | 1.00x | −33.7% | – |

**The signals didn't predict returns.** Sorting stocks into five groups by signal strength, next-month returns were flat across the groups in 2010–2021 (mean IC −0.001 for B). In 2022–2026, B's groups rose from weakest to strongest (IC 0.021), but not by enough to be reliable.

| Signal | Q1 weakest | Q2 | Q3 | Q4 | Q5 strongest | Mean IC |
|---|---:|---:|---:|---:|---:|---:|
| B, 2010–2021 | +1.31% | +1.31% | +1.38% | +1.23% | +1.23% | −0.001 |
| B, 2022–2026 | +0.53% | +0.74% | +0.80% | +0.82% | +1.05% | 0.021 |
| A, 2010–2021 | +1.36% | +1.30% | +1.29% | +1.19% | +1.31% | −0.008 |
| A, 2022–2026 | +0.80% | +0.82% | +0.78% | +0.79% | +0.75% | −0.001 |

**A's gain was market timing, not stock picking.** I ran 500 versions of A with the same number of longs and shorts every day but random stocks. 94% of them did at least as well as the real A before costs (Sharpe 0.18 vs. a random average of 0.22). B sat in the middle of its own random versions (62% at least as good).

![Strategy A vs random picks](results/figures/random_a_dev.png)

**Other checks** (2010–2021):

- **Costs aren't why B fails.** B's Sharpe is −0.05 even with no costs, and −0.39 at high costs.
- **Checking daily adds trading, not signal.** B's Sharpe before costs is about the same monthly (−0.05) or daily (−0.01), but daily checking costs 2.6% a year against 0.6%.
- **Sector bets.** B's net sector bets averaged 46% of capital. Ranking within sectors cut that to 1.4% and the worst fall from −26.5% to −20.6%, with a similar Sharpe (−0.16).
- **Survivorship, on the strategies.** Running on today's list would have inflated long-only momentum by 7.1% a year, A by 1.6% and B by 0.6%.
- **Settings.** 10 alternatives (20/100 and 100/250-day averages; 6, 9 and 12-month lookbacks with 10/20/30% tails) were tested under a rule committed before running. None passed. All nine B settings lost money in both halves of the development period; A's 100/250 missed by a hair (Sharpe −0.004 in 2018–2021). No setting reached a t-stat of 2 (highest 1.52).

![Strategy B settings grid](results/figures/tuning_b_dev.png)

## Final test, 2022–2026 (run once)

| Strategy | Sharpe | t-stat | Likely luck? | Alpha / yr | Beta | Return / yr | Max drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| A: MA crossover (daily) | −0.37 | −0.83 | Yes | −2.5% | −0.05 | +0.9% | −10.2% |
| A: MA crossover (monthly) | −0.29 | −0.66 | Yes | −2.1% | −0.02 | +1.4% | −11.3% |
| B: 12-1 momentum (monthly) | 0.17 | 0.41 | Yes | +1.8% | 0.00 | +5.3% | −15.2% |
| B: daily, no buffer | 0.13 | 0.30 | Yes | +1.5% | −0.01 | +4.9% | −15.5% |
| B: daily + buffer | 0.19 | 0.46 | Yes | +1.9% | −0.01 | +5.5% | −13.6% |
| B: sector-aware | 0.07 | 0.15 | Yes | +0.6% | −0.01 | +4.3% | −12.2% |
| Long-only momentum | 0.39 | 0.90 | Yes | +0.2% | 0.97 | +10.1% | −22.3% |
| Equal-weight universe | 0.32 | 0.73 | Yes | −1.2% | 0.85 | +8.3% | −21.4% |
| SPY (buy and hold) | 0.44 | 1.06 | Yes | 0.0% | 1.00 | +10.7% | −24.5% |

B improved: its ranking pointed the right way, it beat 75% of its random versions before costs, and after costs it returned +5.3% a year, a little above Treasury bills. A lost to Treasury bills in a choppy market. Over five years even SPY's t-stat is only 1.06, so the final test adds evidence without settling anything on its own.

## Checking the engine

Strategy B was compared with Ken French's momentum factor (UMD), built from all US stocks. At the same size and before costs, the daily correlation was 0.92 in 2010–2021 and 0.88 in 2022–2026. B earned −1.0% a year against UMD's +2.4% in the development period (UMD includes small caps, where momentum is stronger), and +9.5% against +9.7% in the final test.

## Limitations

- 244 former index members have no prices; the leftover bias is about 1.0% a year in equal-weight returns, mostly before 2018.
- Borrow costs are an assumption (1% a year for every stock). Sector labels are Yahoo's current labels.
- One universe, a 12-year development period and a 5-year final test. Neither window can separate strategies whose Sharpe ratios differ by a few tenths.
- Yahoo's data has errors. The ones I found are fixed and logged; others may remain.

## Reproduce

Requires Python 3.11+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .
python scripts/get_data.py        # downloads once (about 15 minutes)
python scripts/build_data.py      # cleans the data, runs the data checks
python scripts/make_results.py    # tables and charts, 2010–2021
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
