# Does momentum still work in S&P 500 stocks?

A backtest of two classic momentum strategies on the S&P 500 as it actually was on each day, 2010–2026, with realistic trading costs, look-ahead tests, and a final test on 2022–2026 data that was held back until every setting was locked.

Full write-up: [harleyzhong.com/me/projects/momentum](https://harleyzhong.com/me/projects/momentum)

**Short answer: no.** Over 17 years, neither strategy earned a measurable return above Treasury bills, while holding SPY returned +13.8% a year. Momentum came back a little in the final test (2022–2026), and my version tracked the academic momentum factor closely, but it still wasn't statistically reliable.

![Growth of $1](results/figures/growth_2010_2026.png)

| Strategy | Sharpe 2010–2021 | Sharpe 2022–2026 | Sharpe 2010–2026 | t-stat 2010–2026 | Return / yr 2010–2026 |
|---|---:|---:|---:|---:|---:|
| A: MA crossover (daily) | 0.10 | −0.36 | 0.00 | −0.05 | +1.0% |
| B: 12-1 momentum (monthly) | −0.20 | 0.22 | −0.07 | −0.38 | +0.4% |
| B: daily + buffer | −0.24 | 0.23 | −0.10 | −0.50 | +0.2% |
| Long-only momentum | 0.70 | 0.41 | 0.62 | 2.98 | +12.6% |
| Equal-weight universe | 0.83 | 0.31 | 0.69 | 3.15 | +13.1% |
| SPY (buy and hold) | 0.88 | 0.44 | 0.75 | 3.58 | +13.8% |

After trading and borrowing costs. A t-stat below 2 means a result can't be told apart from luck. All strategies use the textbook settings throughout.

## The question

Momentum is the idea that stocks that have gone up keep going up for a while. I tested two versions on S&P 500 stocks:

- **Strategy A (trend following).** Every day, each stock is long if its 50-day average price is above its 200-day average and short if it's below, with equal sizes. The portfolio leans long when most stocks are trending up. Sizes reset monthly; between resets, only stocks whose averages cross get traded.
- **Strategy B (cross-sectional momentum).** At each month-end, rank stocks by their return over the past 12 months, skipping the latest month. Buy the top 20% and short the bottom 20%, equal money on each side. B only cares whether winners beat losers.

I also ran B checked daily (with and without a buffer), B ranked within each sector, a long-only version of B, and an equal-weight portfolio of every index member as a benchmark.

## Data

- **Universe:** the S&P 500 as it was on each day, from the [fja05680/sp500](https://github.com/fja05680/sp500) membership history, extended to November 2026 from Wikipedia's current list. Using today's list would only include companies that survived and grew.
- **Prices and sectors:** Yahoo Finance, plus [Alpaca](https://alpaca.markets/data) for members that were bought out or delisted from 2016 on (Yahoo deletes their history; their sectors are set by hand). **Risk-free rate:** 3-month Treasury bills (FRED). **Academic momentum factor:** Ken French Data Library.
- **Survivorship bias, measured.** Yahoo has no prices for 244 of the 905 tickers in the index since 2008 (bought out or bankrupt). Alpaca fills in 100 of them from 2016 on; a stock that stops trading is paid out at its last price. Compared with RSP, a real equal-weight S&P 500 fund, an equal-weight portfolio of today's list overstates returns by 5.6% a year; my historical list by 0.8%, mostly before 2016.
- **Cleaning:** 44 renamed tickers mapped by hand (FB → META), 6 reused-ticker price series removed, 5 (3 Yahoo, 2 Alpaca) broken spin-off adjustments repaired, one share class per company.

![Survivorship check](results/figures/survivorship_check.png)

## Method

- **No look-ahead, by design.** On each day the strategy receives a read-only copy of the data up to that day's close (the information set F_t) and nothing else. It decides, and the trade happens at the next day's close. A test scrambles every price after a date and checks that every earlier decision and return is identical; a deliberately cheating strategy fails it.
- **Costs:** 0.10% per trade, 1% a year to borrow shares, cash earns the T-bill rate. Results at four cost levels are in `results/tables/costs_*`.
- **Split:** every decision was made on 2010–2021. A small grid of alternative settings was tested under a rule committed to git before it ran. The final test (2022–2026) was run once, after everything was locked.
- **Statistics:** Sharpe ratios on daily returns above the T-bill rate; t-stats on monthly returns, the more cautious of the plain and Newey-West versions; alpha and beta against SPY.

## Results, 2010–2021 (development period)

| Strategy | Sharpe | t-stat | Likely luck? | Alpha / yr | Beta | Avg size | Max drawdown | Cost drag / yr |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| A: MA crossover (daily) | 0.10 | 0.30 | Yes | −1.8% | 0.20 | 1.01x | −38.6% | 0.7% |
| A: MA crossover (monthly) | 0.11 | 0.32 | Yes | −3.1% | 0.29 | 1.01x | −38.8% | 0.7% |
| B: 12-1 momentum (monthly) | −0.20 | −0.83 | Yes | −1.5% | −0.02 | 1.01x | −27.4% | 1.1% |
| B: daily, no buffer | −0.36 | −1.45 | Yes | −2.9% | −0.04 | 1.01x | −38.0% | 3.1% |
| B: daily + buffer | −0.24 | −0.96 | Yes | −1.7% | −0.03 | 1.04x | −31.3% | 1.4% |
| B: sector-aware | −0.17 | −0.76 | Yes | −1.0% | −0.01 | 1.01x | −21.0% | 1.2% |
| Long-only momentum | 0.70 | 3.02 | No | −2.3% | 1.10 | 1.00x | −35.0% | 0.7% |
| Equal-weight universe | 0.83 | 3.30 | No | −0.4% | 1.06 | 1.00x | −39.7% | 0.1% |
| SPY (buy and hold) | 0.88 | 3.64 | No | 0.0% | 1.00 | 1.00x | −33.7% | – |

**The signals didn't predict returns.** Sorting stocks into five groups by signal strength, next-month returns were flat across the groups in 2010–2021 (mean IC 0.000 for B). In 2022–2026, B's groups rose from weakest to strongest (IC 0.023), but not by enough to be reliable.

| Signal | Q1 weakest | Q2 | Q3 | Q4 | Q5 strongest | Mean IC |
|---|---:|---:|---:|---:|---:|---:|
| B, 2010–2021 | +1.29% | +1.31% | +1.36% | +1.22% | +1.21% | 0.000 |
| B, 2022–2026 | +0.46% | +0.73% | +0.78% | +0.81% | +1.09% | 0.023 |
| A, 2010–2021 | +1.32% | +1.29% | +1.29% | +1.20% | +1.27% | −0.007 |
| A, 2022–2026 | +0.74% | +0.83% | +0.75% | +0.78% | +0.77% | 0.000 |

**A's gain was market timing, not stock picking.** I ran 500 versions of A with the same number of longs and shorts every day but random stocks. 93% of them did at least as well as the real A before costs (Sharpe 0.16 vs. a random average of 0.21). B sat in the middle of its own random versions (61% at least as good).

![Strategy A vs random picks](results/figures/random_a_dev.png)

**Other checks** (2010–2021):

- **Costs aren't why B fails.** B's Sharpe is −0.07 even with no costs, and −0.41 at high costs.
- **Checking daily adds trading, not signal.** B's Sharpe before costs is about the same monthly (−0.07) or daily (−0.04), but daily checking costs 2.6% a year against 0.6%.
- **Sector bets.** B's net sector bets averaged 46% of capital. Ranking within sectors cut that to 1.4% and the worst fall from −27.4% to −21.0%, with a similar Sharpe (−0.17).
- **Survivorship, on the strategies.** Running on today's list would have inflated long-only momentum by 7.4% a year, A by 1.8% and B by 0.8%.
- **Settings.** 10 alternatives (20/100 and 100/250-day averages; 6, 9 and 12-month lookbacks with 10/20/30% tails) were tested under a rule committed before running. None passed. All nine B settings lost money in both halves of the development period; A's 100/250 missed by a hair (Sharpe −0.026 in 2018–2021). No setting reached a t-stat of 2 (highest 1.47).

![Strategy B settings grid](results/figures/tuning_b_dev.png)

## Final test, 2022–2026 (run once)

| Strategy | Sharpe | t-stat | Likely luck? | Alpha / yr | Beta | Return / yr | Max drawdown |
|---|---:|---:|---:|---:|---:|---:|---:|
| A: MA crossover (daily) | −0.36 | −0.81 | Yes | −2.3% | −0.05 | +1.0% | −10.1% |
| A: MA crossover (monthly) | −0.28 | −0.63 | Yes | −1.9% | −0.02 | +1.6% | −10.9% |
| B: 12-1 momentum (monthly) | 0.22 | 0.54 | Yes | +2.3% | −0.01 | +5.9% | −15.2% |
| B: daily, no buffer | 0.17 | 0.41 | Yes | +1.9% | −0.02 | +5.4% | −15.4% |
| B: daily + buffer | 0.23 | 0.57 | Yes | +2.3% | −0.01 | +5.9% | −13.6% |
| B: sector-aware | 0.11 | 0.25 | Yes | +1.0% | −0.01 | +4.6% | −12.3% |
| Long-only momentum | 0.41 | 0.94 | Yes | +0.5% | 0.96 | +10.5% | −22.2% |
| Equal-weight universe | 0.31 | 0.70 | Yes | −1.4% | 0.84 | +8.1% | −21.2% |
| SPY (buy and hold) | 0.44 | 1.06 | Yes | 0.0% | 1.00 | +10.7% | −24.5% |

B improved: its ranking pointed the right way, it beat 78% of its random versions before costs, and after costs it returned +5.9% a year, a little above Treasury bills. A lost to Treasury bills in a choppy market. Over five years even SPY's t-stat is only 1.06, so the final test adds evidence without settling anything on its own.

## Checking the engine

Strategy B was compared with Ken French's momentum factor (UMD), built from all US stocks. At the same size and before costs, the daily correlation was 0.92 in 2010–2021 and 0.89 in 2022–2026. B earned −1.3% a year against UMD's +2.4% in the development period (UMD includes small caps, where momentum is stronger), and +10.5% against +9.7% in the final test.

## Limitations

- 76 members since 2010 have no prices, all of them gone from the index before 2016, when Alpaca's history starts; the leftover bias is about 0.8% a year in equal-weight returns, mostly before 2016.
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
