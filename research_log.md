# Research Log

Every experiment and every change to the plan goes here, **including failures**. This file is the record of how many things were tried, which matters for judging whether a result could be luck.

Rules:
- Never edit `config/baseline.yaml` to try something. Make a new config and add a row here.
- Results from the final test (2022–2026) are recorded once, in Phase 6.

## Experiments

| ID | Date | Phase | What changed / hypothesis | Config | Period | Result | Decision |
|---|---|---|---|---|---|---|---|
| EXP-000 | 2026-12-03 | 0 | Project set up; baseline parameters frozen from PLAN.md | `baseline.yaml` | – | – | Baseline locked |

## Data decisions (Phase 1)

| Date | Decision | Evidence / why |
|---|---|---|
| 2026-12-03 | Membership list (fja05680/sp500, commit `a2430f2`) ends 2026-08-18. Changes to Nov 2026 were rebuilt from today's Wikipedia list. | Wikipedia no longer has a change log. 6 additions, 6 removals and 1 rename. Removal dates for stocks that still trade are approximate (`membership_changes_after_list`). |
| 2026-12-03 | 41 renamed tickers mapped (`config/ticker_renames.csv`) | Found via Wikipedia "Date added" (a renamed company keeps its original add date), then checked by hand. Automatic same-day pairing was wrong in 2 cases (CA→LIN should be PX→LIN; XEC→TT should be IR→TT). |
| 2026-12-03 | BBT → TFC mapped even though BBT has Yahoo data | Yahoo's BBT is a different security: daily-return correlation with TFC is only 0.64, and the price ratio drifts from 1.03 to 0.64. |
| 2026-12-03 | EQR → VMRK (not AVB) | VMRK's 2008 close is $36.43, matching Equity Residential (~$36), not AvalonBay (~$94) |
| 2026-12-03 | CBS / VIAC / PARA / PSKY → SKYD | SKYD is one continuous history; its biggest moves are real events. Yahoo's PARA series is corrupt (a "close" of 101,500,000). |
| 2026-12-03 | Recycled-ticker check changed from automatic drop to flag and review | Dropping whole spells removed legitimate data (e.g. Howmet after ARNC→HWM). 7 late-start and 6 low-volume flags reviewed; 6 spells removed (CPWR, EP, GENZ, KG, SII, SUN: junk series under dead companies' tickers); FOX, FOXA and HWM kept. |
| 2026-12-03 | Broken spin-off adjustments set to 0% that day (DHR 2016-07-05, XRX 2017-01-03, EXPE 2011-12-21) | Objective rule: adjusted and split-adjusted returns differ by >10 points and the adjusted move is >25%. DHR showed +61% on the Fortive spin-off while its split-adjusted close moved +3.6%. |
| 2026-12-03 | MRNA +177% on 2026-08-19 kept as real | Both price series agree, and the price stayed high on the following days instead of reverting the way a bad tick would |
| 2026-12-03 | Yahoo "close" is split-adjusted, so price levels are never used | No truly raw price exists in the data |
| 2026-12-04 | Risk-free rate switched to FRED 3-month T-bill for all days (was Ken French, then FRED) | Ken French's daily RF takes only 3 values since 2010 (0, 0.01%, 0.02% per day), e.g. 0% in 2017 when T-bills paid 0.93%, and 5.04% in 2025 when they paid 4.07%. That would distort every Sharpe ratio that subtracts the risk-free rate. |
| 2026-12-04 | Sector for FISV set by hand (`config/sector_overrides.csv`); 6 rename targets got sectors | Yahoo returns Fiserv's name but no sector. The sector lookup had run before the extra rename targets were downloaded. |
| 2026-12-04 | Phase 1 audit | 13 data integrity tests added (`tests/test_data_integrity.py`), all passing. The last day's membership equals Wikipedia's current list exactly (503). Two rebuilds give byte-identical outputs (23 files). SPY 2010–2025 return is 13.9%/yr, in line with published figures. |

**Phase 1 result: survivorship data check** (equal-weight, monthly, vs. RSP; `survivorship_data_check`). Over 2010–2026, an equal-weight portfolio of today's S&P 500 list beats the real equal-weight index by **+5.6%/yr**. Our historical-list universe beats it by **+1.0%/yr**, so the historical list removes about 80% of the bias. The leftover gap is +1.3%/yr in 2010–2021 and +0.5%/yr in 2022–2026.

## Engine decisions (Phase 2)

| Date | Decision | Evidence / why |
|---|---|---|
| 2026-12-04 | Information gate built as `MarketView` = F_t: read-only *copies* of data up to day t; strategies are stateless functions of (view, weights) | Later data isn't reachable from the object, so a decision can only use F_t |
| 2026-12-04 | One share class per company: keep GOOGL, FOXA, NWSA, UAA | Equal weighting would otherwise double-count these companies. Kept the more-traded class; for Alphabet, the class in the index since 2006. |
| 2026-12-04 | Last day of the data is a month-end only if the business-day calendar says so | Tests caught that it had been flagged as a month-end unconditionally |
| 2026-12-04 | Scramble tests also check that trading happened before T and that the scramble changed results after T | Otherwise a strategy that does nothing, or a scramble that has no effect, would pass trivially |
| 2026-12-04 | Engine check on real 2010–2021 data: B's returns correlate **0.92 daily / 0.89 monthly** with Ken French's momentum factor (UMD) | Independent confirmation that B's signal, ranking and accounting are right |
| 2026-12-04 | Extreme exposures explained: B's gross fell to 0.66 and A reached −1.02 net, both in Mar–Apr 2020 | B: the market fell ~35% within a month and B re-balances only at month-end, so both sides shrank. A: hundreds of death-cross flips to short right as the market rebounded; the shorts then grew. Correct behaviour of the rules. |
| 2026-12-04 | B daily-with-buffer averages **1.18 gross** (monthly B: 1.01) | Holding to the 30% exit band keeps more names than the 20% tails. Reported in the tables; affects cost drag comparisons, not Sharpe. |
| 2026-12-04 | Added a third B version: **daily, no buffer** (sell as soon as a stock leaves the top 20%) | Trading only, 2010–2021: monthly 924 trades/yr and 0.65%/yr trading cost; daily no-buffer 4,083 and 2.63%/yr, with 61% of positions sold within 5 days; daily buffer 1,836 and 1.23%/yr. Shows directly what daily checking costs and what the buffer saves. |
| 2026-12-04 | Added "avg size" and **size-adjusted** return, volatility, drawdown and costs to the metrics | Return above the risk-free rate ÷ average gross exposure, so strategies of different sizes compare fairly. Sharpe and t-stat need no adjustment. Trading cost per unit of size: 0.64% / 2.60% / 1.04% a year (monthly / daily / daily buffer). |

| 2026-12-04 | **t-stats are the more conservative of plain and Newey-West** (both the return t-stat and the alpha t-stat) | In 2010–2021 monthly returns tended to alternate (SPY autocorrelation −0.12), so Newey-West *raised* t-stats (SPY 3.64 → 4.41). A correction shouldn't make a result look more convincing than the basic calculation. No "likely luck" verdict changes. |

## Preview results (Phase 2 check, 2010–2021, base costs; official tables come in Phase 3)

Looked at once, to confirm the engine produces sensible output:
- **A (daily):** Sharpe 0.12, +1.2%/yr, beta 0.21.
- **B (monthly):** Sharpe −0.18, −1.6%/yr, beta −0.02.
- **Long-only momentum:** Sharpe 0.71, +13.8%/yr, alpha −2.1%.
- **SPY:** Sharpe 0.88, +15.1%/yr.
- All strategies are "likely luck". B's mean IC is about 0.
- **B vs. Ken French's momentum factor** (same size, before costs): correlation 0.92 daily, same direction in 81% of months, but about 3.4%/yr lower (−1.0% vs +2.4%). Likely reasons: large caps only (half of UMD is small caps), more extreme 20% tails, and missing bankrupt stocks on the short side.
- **No parameters were changed** because of these numbers.

## Phase 3: official baseline results (2010–2021, base costs)

| ID | Date | What | Result |
|---|---|---|---|
| EXP-001 | 2026-12-04 | Frozen baseline, all variants (`summary_dev`) | A daily: Sharpe 0.12, t 0.35, alpha −1.8%. B monthly: Sharpe −0.18, t −0.76, beta −0.02. B daily no buffer −0.34; B daily + buffer −0.17 (1.18× size). Long-only momentum 0.71 (alpha −2.1%, beta 1.11). Equal-weight universe 0.84. SPY 0.88. Every momentum strategy is "likely luck"; none beat SPY or the equal-weight universe. |
| EXP-001 | 2026-12-04 | Signal quality (`signal_quality_dev`) | Mean IC: A −0.010 (t −0.55), B −0.001 (t −0.04). IC was positive in 48–49% of months. Top-minus-bottom quintile: −0.08% / −0.07% a month. Neither signal ranked next-month returns. |
| EXP-001 | 2026-12-04 | Trades (`trades_summary_dev`) | A: 32% of trades profitable, avg win +29.6% vs loss −13.1%, 312 whipsaws. B: 47% profitable. B daily without buffer: 61% of positions held ≤ 5 days. |
| EXP-001 | 2026-12-04 | UMD check (`umd_check_dev`) | Correlation 0.92 daily / 0.89 monthly, same direction in 81% of months. B (before costs, UMD's size) −1.0%/yr vs UMD +2.4%/yr. |

## Phase 4: extra checks (2010–2021)

| ID | Date | What | Result |
|---|---|---|---|
| EXP-002 | 2026-12-04 | Cost levels (`costs_dev`), Sharpe at free / low / base / stress | **A** 0.18 / 0.15 / 0.12 / 0.01. **B** −0.05 / −0.12 / −0.18 / −0.39. **B daily, no buffer** −0.01 / −0.17 / −0.34 / −0.85. **Long-only** 0.75 / 0.73 / 0.71 / 0.67. B is below zero even with no costs, so costs make a weak signal worse but aren't the reason it fails. |
| EXP-003 | 2026-12-04 | Random picks, 500 runs each, Sharpe before costs (`random_benchmark_dev`) | **A** 0.18 vs. a random average of 0.22 (middle 90%: 0.18 to 0.27); **94% of random versions did at least as well**. With identical market timing, A's trend-based stock picks were slightly worse than chance, so A's small return comes from market timing alone. **B** −0.05 vs. a random average of 0.01 (middle 90%: −0.42 to 0.45); 62% at least as good, so B is indistinguishable from random picks. |
| EXP-004 | 2026-12-04 | Sectors (`sector_exposure_dev`, `sector_compare_dev`) | B's total net sector bets averaged 46% of capital. Biggest drags per year: Energy −0.77%, Financials −0.41%. Biggest gains: Technology +0.54%, Industrials +0.39%. **Sector-aware B** cut the bets to 1.4% and improved B slightly: Sharpe −0.16 vs. −0.18, −0.8% vs. −1.6% a year, max drawdown −20.6% vs. −26.5%. Removing sector bets lowered risk but didn't create an edge. |
| EXP-005 | 2026-12-04 | Survivorship: same strategies on today's list (`survivorship_dev`) | Today's list inflates **long-only** by +7.1%/yr (Sharpe 0.71 → 0.99), **A** by +1.6%/yr (0.12 → 0.26) and **B** by only +0.6%/yr (−0.18 → −0.13). Long-short B is barely affected because the bias hits both sides. Our historical list removes about 80% of the bias, so what's left probably moves B by only ~0.1–0.2%/yr. Survivorship is unlikely to explain much of the 3.4%/yr gap to Ken French's UMD. |
| EXP-006 | 2026-12-04 | Daily vs. monthly checking (`frequency_dev`) | B's Sharpe before costs is about the same whichever way it's checked: monthly −0.05, daily −0.01, daily + buffer 0.01. Checking daily adds no signal, only cost. Trading cost per unit of size: 0.64% / 2.61% / 1.05% a year. A daily and A monthly both have net Sharpe 0.12. |

## Phase 5: sensitivity grid (2010–2021, base costs)

Rule fixed and committed before running (`e822f52`). Score = net Sharpe on 2010–2017 / 2018–2021.

| ID | Date | Setting | Sharpe 2010–2017 | Sharpe 2018–2021 | Rules 1 / 2 / 3 | Decision |
|---|---|---|---|---|---|---|
| EXP-007 | 2026-12-04 | A: 20/100-day averages | 0.08 | -0.29 | no / no / no | fails |
| EXP-008 | 2026-12-04 | A: 50/200-day averages | 0.34 | -0.19 | textbook | kept (baseline) |
| EXP-009 | 2026-12-04 | A: 100/250-day averages | 0.45 | -0.00 | no / yes / yes | fails |
| EXP-010 | 2026-12-04 | B: 6-month momentum, top/bottom 10% | -0.01 | -0.26 | no / yes / no | fails |
| EXP-011 | 2026-12-04 | B: 6-month momentum, top/bottom 20% | -0.30 | -0.13 | no / no / no | fails |
| EXP-012 | 2026-12-04 | B: 6-month momentum, top/bottom 30% | -0.33 | -0.12 | no / no / no | fails |
| EXP-013 | 2026-12-04 | B: 9-month momentum, top/bottom 10% | -0.06 | -0.13 | no / yes / no | fails |
| EXP-014 | 2026-12-04 | B: 9-month momentum, top/bottom 20% | -0.12 | -0.09 | no / no / no | fails |
| EXP-015 | 2026-12-04 | B: 9-month momentum, top/bottom 30% | -0.13 | -0.02 | no / no / no | fails |
| EXP-016 | 2026-12-04 | B: 12-month momentum, top/bottom 10% | -0.03 | -0.28 | no / yes / no | fails |
| EXP-017 | 2026-12-04 | B: 12-month momentum, top/bottom 20% | -0.09 | -0.29 | textbook | kept (baseline) |
| EXP-018 | 2026-12-04 | B: 12-month momentum, top/bottom 30% | -0.16 | -0.33 | no / no / no | fails |

**Decision: no setting passed, so both strategies keep their textbook settings** (`config/tuned.yaml` = baseline settings).
- **B:** all 9 settings were negative in both periods. The 30% cut-off (UMD's choice) was no better, so tail size doesn't explain the gap to Ken French's factor.
- **A:** the near-miss was **100/250**: Sharpe 0.45 in 2010–2017 and −0.004 in 2018–2021, return +0.25%/yr, t −0.09. It fails rule 1 by a hair; the rule is applied as written. Its monthly-checked version was 0.43 / 0.08.
- **Multiple testing:** 12 settings were tried. Even a passing setting would have needed the final test to confirm it.

## Phase 6: final test (run once)

Run **once** on 2026-12-04 at 13:45, with code at commit `2648e29` and `config/final.yaml` (the locked textbook settings from `tuned.yaml`, `period: final`). Period: 2022-01-03 to 2026-11-30. Nothing was changed after seeing the results.

| ID | What | Result |
|---|---|---|
| EXP-019 | Main results (`summary_final`), after costs | **A** Sharpe −0.37 (t −0.83): returned 0.9%/yr vs. a T-bill average of 4.0%. **B** 0.17 (t 0.41), +5.3%/yr. B daily + buffer 0.21, B daily 0.13, sector-aware 0.07. **Long-only** 0.39, **equal-weight** 0.32, **SPY** 0.44 (t 1.06). Every row is "likely luck"; five years with a bear market in 2022 is short. |
| EXP-019 | Signal quality (`signal_quality_final`) | **B's ranking pointed the right way this time:** next-month return rose from +0.56% (weakest fifth) to +1.17% (strongest fifth). Mean IC 0.026 (t 0.92), positive in 61% of months. A's IC was 0.005. |
| EXP-019 | Random picks (`random_benchmark_final`), before costs | A −0.26 vs. a random average of −0.29 (39% of random runs at least as good). B 0.28 vs. a random average of −0.01 (25% at least as good): better than most random picks, but not an extreme result. |
| EXP-019 | UMD check (`umd_check_final`) | Correlation 0.88 daily / 0.89 monthly, same direction in 86% of months. **B +9.5%/yr vs. UMD +9.7%/yr** (same size, before costs). The 2010–2021 gap closed. |
| EXP-019 | Costs, survivorship, daily vs. monthly (`costs_final`, `survivorship_final`, `frequency_final`) | B: Sharpe 0.28 before costs, 0.17 at base costs, −0.02 at stress costs. Today's list would inflate long-only by +9.4%/yr, A by +1.5% and B by +0.9%. Daily checking again cost far more: 2.61% vs. 0.65% per unit of size. |
| EXP-020 | Combined 2010–2026 (`dev_vs_final`) | A 0.01 (t −0.02), B −0.07 (t −0.39), long-only 0.62, equal-weight 0.70, SPY 0.75. Over 17 years neither momentum strategy beat T-bills by a measurable amount, let alone the market. |

**Reading:**
- Momentum (B) did better in 2022–2026 than in 2010–2021, and it tracked the academic factor closely while doing so. So the factor recovered in these years and our implementation captured it.
- It still wasn't statistically reliable, and after costs it only slightly beat T-bills.
- A's trend-following lost money relative to T-bills in a market without lasting trends.
- The combined 17-year verdict is unchanged: no reliable edge after costs.

Note: SPY's alpha t-stat in the full `summary` tables is meaningless (SPY regressed on itself: alpha 0, beta 1).

## Audit (2026-12-04, after Phase 7)

A full check of Phases 1–7: an independent code review plus my own re-derivations with separately written code (B's picks for all 144 months, A's 144 resets and 2,877 flip days, the accounting identity, costs, borrow, every headline metric, the IC, the tuning rule, the final-test settings, and every worded claim in the README). No look-ahead and no accounting errors were found. Strategies A and B, the random-pick tests, the settings grid and the Ken French check matched exactly.

| ID | Finding | Fix and effect |
|---|---|---|
| EXP-021 | **Bug: B daily + buffer sold in-band stocks at every monthly reset.** The reset rebuilt the portfolio from the 20% tails, selling about 34 stocks a month that were still inside the 30% exit band. The plan says a stock is only sold once it leaves the band. | Reset now keeps held stocks inside the band and resizes each side to 50%. 2010–2021: turnover 614% → 468% a year, size 1.18× → 1.04×, trading cost per unit of size 1.05% → 0.90%, Sharpe −0.17 → −0.22. 2022–2026: Sharpe 0.21 → 0.19. Conclusions unchanged: checking daily adds no signal; the buffer saves more than first reported. |
| EXP-021 | IC windows crossed the period edges: the 2010–2021 IC's last month used the 2022-01-03 price, and each period's first month was left out. | A month now counts only if its trade and the end of its forward return both fall inside the period. Mean IC for B: −0.001 (unchanged at 3 decimals) in 2010–2021; 0.026 → 0.021 in 2022–2026, quintiles still rising from weakest to strongest (+0.53% to +1.05%). A's final-test IC 0.005 → −0.001. |
| EXP-021 | Max drawdown started from the end of day 1, so a first-day loss would be missed. | Starts from $1 before day 1. No reported figure changed. |
| EXP-021 | The long-side / short-side return columns are stock P&L before costs, but sat in an "after costs" table. | Relabelled "(before costs)". |
| EXP-021 | Found later the same day, while checking the website article: the sector contribution charts (2010–2021 and 2022–2026) and their write-up caption said "after costs", but each sector's figure is weight × stock return, before trading and borrow costs. | Relabelled "before costs" in the chart code and the write-up; charts redrawn from the saved tables (no backtest rerun, since no number changed; the redraw with the old label matched the committed charts byte for byte). |

Documented, not changed (see PLAN.md "Known behaviours"): the 2010–2026 combined figures join two runs (about 0.002 Sharpe difference from one continuous run); daily B takes two days to move a stock straight from one tail to the other; the whipsaw definition; SNDK's Yahoo prices end 6 trading days before its membership does; the discount-basis T-bill rate; the 4-day Praxair → Linde gap.

Per the plan's rule for bugs found after the final test, **every period was rerun** (2010–2021, the settings grid and 2022–2026) on 2026-12-04 with the fixed code. Only the rows above changed. Strategy A, Strategy B and the settings decision were not affected, and nothing else was changed after seeing the rerun.

## Sensitivity check: filling at the next open (2026-12-05, after the final test)

Question: the engine fills a decision made at day t's close at day t+1's close, so it first earns on day t+2. Would filling at day t+1's open, which is also known only after the decision, change anything? Run after the final test as a sensitivity check only: no strategy, setting or conclusion was changed because of it.

| ID | Check | Result |
|---|---|---|
| EXP-022 | Fill at the next open instead of the next close, A and B, both periods, base costs (`fill_timing`, `scripts/make_fill_check.py`). Opens are Yahoo's, put on the dividend-adjusted basis with each day's adj_close / close factor; strategies still see closes only. | A: **−0.04%/yr** after costs in 2010–2021, **−0.18%/yr** in 2022–2026. B: **+0.01%/yr** and **+0.20%/yr** (2022–2026: +5.3% → +5.5%, Sharpe 0.17 → 0.19, t-stat 0.41 → 0.45). Turnover unchanged. Every "likely luck" verdict unchanged. |
| EXP-022 | Cautious variant: an open exactly equal to the previous close fills at the close instead, in case it is stale (55,863 of 1,819,285 member-days; about twice as common as a 1-cent gap). | Within 0.03%/yr of the plain open fill. On those days the open-to-close move looks like any other day's (standard deviation 1.42% vs. 1.37% for 1-cent gaps), so they are mostly real opening prices, not stale data. No opens are missing; one lies outside the day's high–low range. |
| EXP-022 | Engine: `run_backtest(..., fill="open")`; the default stays the next close | Default results are byte-identical to before for A and B in both periods. The rebuilt processed data is byte-identical apart from the new `adj_open` panel, and no existing results file changed. 93 tests pass (20 new): hand-calculated open fills, the fallback to the close, open = close matching the default, and the scramble test with open fills on made-up and real 2015 data, which the cheating strategy still fails. |

**Reading:** waiting for the next close costs nothing measurable. Both strategies trade slow signals (a 50/200-day crossover and 12-month momentum), so a few hours of extra delay hardly matter. The next close stays the headline assumption: it is the cautious one, and the closing auction is where a real fund could actually trade at the printed price.

## Sensitivity check: delisted members filled in from Alpaca (2026-12-05, after the final test)

Question: Yahoo has no prices for 179 tickers that were index members during 2010–2026 (bought out or failed). How much does leaving them out change the results? Alpaca's free market-data API has daily prices for delisted stocks too, but only from 2016-01-04. Run after the final test as a sensitivity check only: the published results kept using Yahoo alone, and no strategy, setting or conclusion was changed because of it. (Superseded by EXP-024 below: the fill is now part of the main data. The "Yahoo only" rows here are the results published before that.)

| ID | Check | Result |
|---|---|---|
| EXP-023 | Alpaca coverage of the 100 missing tickers that were members from 2016 on (`scripts/make_survivorship_fill.py`, `data.fetch_alpaca_prices`, symbol fixes in `config/alpaca_symbols.csv`) | All 100 have prices. Each symbol is looked up as of its last day in the index, so a later reuse of the ticker isn't picked up. Fixes: Yahoo Inc. traded as YHOO before becoming AABA; XL's 2016 move to Bermuda is two entities to Alpaca; Cabot → Coterra, Ceridian → Dayforce and Discovery → Warner Bros. Discovery joined as one company each (Discovery's class C dropped as a second share class). Each seam was checked: adjusted move = raw move. Prices start at the right levels (Cabot $17.59, Discovery $26.41, Yahoo $31.40 on 2016-01-04). Apple and 10 other stocks with splits, dividends and spin-offs match Yahoo to about 0.01% a day on average. |
| EXP-023 | **Alpaca bug: its split adjustment treats some spin-offs as splits.** WestRock's 1-for-6 Ingevity spin-off (2016-05-16) showed −84.5%, TEGNA's 1-for-3 Cars.com spin-off (2017-06-01) −78.4%; raw prices moved −6.9% and −35.3% | The download keeps raw prices, and the existing repair rule (adjusted vs. reference move differ by >10 points and the adjusted move is >25%) is applied against them: both days set to 0%, as for Yahoo's DHR, XRX and EXPE. Counting the spun-off shares, the true moves were close to 0% (about +2.5% and +0.5%). The only other moves over 50% are real: SVB −60% on 2023-03-09 and First Republic −62% on 2023-03-13. |
| EXP-023 | Coverage of index member-days with a price | 2017–2021: 88.8% → **99.0%**. 2022–2026: 96.3% → **99.8%**. 2010–2021 as a whole: 80.8% → 86.4% (a stock needs a year of prices before it can be picked, so the filled stocks count from 2016-12-30). |
| EXP-023 | **Found in the first run: positions in bought-out stocks got stuck.** The engine can't sell a stock with no price, so a holding in a filled stock that stopped trading stayed in the portfolio at its last price for good, earning nothing, while the rest was rebuilt around it. Yahoo-only runs barely meet this (they have no delisted stocks; only SNDK's known 6-day gap, 0.8% at most). With the fill, up to **11% of B's capital** (2.1% on average) sat in dead holdings by the end of 2021 (Celgene, Allergan, CA, …). | Delisting events: `MarketData(delisted=...)` gives each filled stock's last trading day, and the engine pays a held position out in cash at its last price the next day, with no trading cost, as a buyout does. The event is public by then, like an exchange notice, so it's not look-ahead; the scramble test with delistings passes. The published (Yahoo-only) runs pass no events and are byte-identical. After the fix the most capital ever stuck is 0.80% (SNDK, in both versions). The stuck positions had cost the filled runs 0.03–0.16 points a year; the numbers below are after the fix. |
| EXP-023 | Strategies with vs. without the filled stocks, base costs (`survivorship_fill`) | **2022–2026 (final test):** B +5.3% → **+5.9%** a year (Sharpe 0.17 → 0.22, t-stat 0.41 → 0.54); A +0.9% → +1.0%; long-only +0.39 points; equal-weight universe −0.18 points. **2017–2021:** everything a little worse: A −0.37 points (+0.1% → −0.3%), B −0.39 (−2.1% → −2.5%), equal-weight −0.48, long-only −0.79. **2010–2021:** A and B −0.16 points each. Every "likely luck" verdict unchanged. |
| EXP-023 | Survivorship data check again: equal-weight historical list vs. RSP (`survivorship_fill_rsp`) | Gap 2017–2021: +0.72% → **+0.15%** a year. 2022–2026: +0.51% → **+0.34%**. RSP's own fee (0.20% a year today) accounts for most of what is left, so the filled list now tracks the real equal-weight index about as closely as it can. |
| EXP-023 | Is the filled data used like Yahoo's? | Same cleaning (`build_price_panels`), same membership and share-class rules, same engine, same 252-day history rule (a filled stock is treated like a newly listed Yahoo stock from 2016-01-04). Which tickers are filled depends only on index membership, never on how a stock did. Scramble test on the real filled data (2018, future scrambled after Sep 28) passes for A and B. No systematic drift: on 30 stocks both sources have (every 15th ticker alive throughout), Alpaca's annual return minus Yahoo's is +0.000% median, +0.03% mean; the two outliers (LH +0.27%, FTI +0.68%) are spin-off days the sources adjust differently. In the filled stocks, every day where the adjusted and raw moves differ by >3 points was reviewed (8): the 2 repaired spin-offs (WRK, TGNA), 2 real spin-offs adjusted sensibly (Varian/Varex, Kellogg/WK Kellogg) and 4 dividends (Frontier twice, Pioneer, Walgreens). Known differences: Alpaca's close is built from trades, not the official closing auction, so a volatile day's close can be off and come back the next day (0.01% a day on average); no data before 2016. 100 tests pass (7 new). |
| EXP-023 | Failed banks | SVB and First Republic stopped trading 3 days before leaving the index and are paid out at their last price, but the shares became almost worthless. On those days B was short 0.19% (SVB) and 0.12% (First Republic), A 0.08% and 0.05%. Counting the collapse would add about 0.3% once to B in 2022–2026 (about 0.06 points a year): too small to change anything. |

**Reading:** the missing companies did a little worse than the survivors in 2017–2021, so leaving them out flattered every long position slightly. In 2022–2026, B gains a little because it was short some of them. The changes are a few tenths of a point a year, smaller than the noise in any of these results, and every verdict stands. 2010–2016 can't be checked this way (Alpaca's data starts in 2016). With 2017–2021 filled, the equal-weight gap to RSP over 2010–2021 falls from +1.25% to +0.95% a year, and what is left comes mostly from 2010–2016: closing it needs CRSP or another source with delisted stocks before 2016.

## Main data now includes the Alpaca fill (2026-12-05, EXP-024)

Decision (Harley, 2026-12-05, after EXP-023): use the more complete data for every result, not just the sensitivity check. Nothing about the strategies changed: same rules, same locked settings, same costs. Only the data did, so every period was rerun, as after the audit.

| ID | Change | Effect |
|---|---|---|
| EXP-024 | `build_data.py` adds the Alpaca prices for the 100 delisted members from 2016 on (`momentum.alpaca_fill`) to the processed data, with their delisting events (`alpaca_filled`; the engine pays a held stock out at its last price). The three renames and the extra share class move into `config/ticker_renames.csv` and `config/share_classes.csv`; the 100 sectors are set by hand in `config/sector_overrides.csv` (Yahoo keeps no profile for delisted stocks), using Yahoo's label for similar companies. `MarketData.from_processed(cfg, yahoo_only=True)` leaves the fill out and reproduces the earlier results byte for byte. | Coverage of index member-days: Jan 2022 92.9% → **99.4%**, last day 99.6% → 99.8% (Jan 2010 unchanged at 67.7%). Members since 2010 with no prices: 176 → **76**, all gone from the index before 2016. Survivorship data check, equal-weight historical list vs. RSP, 2010–2026: +1.0% → **+0.8%** a year. |
| EXP-024 | Settings grid rerun (`make_tuning.py`) | Same decision: no alternative passes the three rules, so A and B keep the textbook settings and `config/final.yaml` is unchanged. A's closest alternative, 100/250-day averages, again misses only rule 1 (Sharpe −0.026 in 2018–2021, was −0.004). Highest t-stat in any period 1.47 (was 1.52). |
| EXP-024 | Headline results, after costs | 2010–2021: A Sharpe 0.12 → **0.10** (+1.2% → +1.0% a year), B −0.18 → **−0.20** (−1.6% → −1.7%). 2022–2026: A −0.37 → **−0.36** (+0.9% → +1.0%), B 0.17 → **0.22** (+5.3% → +5.9%, t-stat 0.41 → 0.54). 2010–2026: A 0.01 → **0.00**, B −0.07 → **−0.07**. Every "likely luck" verdict unchanged; SPY unchanged. B's final-test IC 0.021 → 0.023, top-quintile next-month return 1.09% vs. 0.46% for the bottom (was 1.05% vs. 0.53%); B beats 78% of random picks (was 75%). |
| EXP-024 | Next-open check (`fill_timing`) rerun on the new data | Still at most ±0.21 points a year. |

**Reading:** the conclusions stand. With the bought-out and failed companies included from 2017 on, the strategies did slightly worse in 2017–2021 and B slightly better in the final test, but every change is a few hundredths of Sharpe, far inside the noise.

## Plan changes

| Date | Change | Why |
|---|---|---|
| 2026-12-03 | PLAN.md agreed | Replaces the ideas in `Pre-Brainstorm/` |
| 2026-12-03 | Data section updated with Phase 1 findings (list end date, renames, overrides, adjustment repair) | See data decisions above |
| 2026-12-04 | Phase 5 reframed as a sensitivity check with a fixed decision rule | The preview showed IC ≈ 0, and 4-year windows can't separate settings, so picking the best of 12 would mostly pick luck |
| 2026-12-04 | Phase 5 rule details fixed **before running the grid**: neighbour definitions (A uses the same setting checked monthly), tie-break (best weaker period), scope (main A and B only) | Committed separately before any tuning results exist, so the rule can't be fitted to them |
| 2026-12-04 | Phase 7: README generated from the results tables (`make_readme.py`); write-up reframed around the 2010–2026 verdict with a final-test section | Same principle as every table: no number is typed by hand |
| 2026-12-04 | Phase 7 fresh-clone check: exactly the committed files, installed from scratch, every pipeline step run on a copy of the raw downloads | 138 files, all tests pass (58 + 15 data tests skipped before the data exists, 73 after). 93 of 94 outputs plus README and tuned.yaml were byte-identical. The one difference, `sector_tilt_dev.png`, was a stale committed chart (made before the minus-sign label fix); after regenerating it, 0 differences. Not tested: re-downloading from Yahoo, whose data can be revised over time. The manifests record download dates. |
| 2026-12-04 | Audit after Phase 7: buffer reset fixed, IC window and drawdown start fixed, side-return columns relabelled; all periods rerun | See the audit section above. The plan's rule: if a bug is found, fix it, rerun all periods and record it |
| 2026-12-05 | Main data includes Alpaca prices for delisted members from 2016 on (EXP-024); all periods rerun with the locked settings | Harley's decision after EXP-023 showed the fill is sound and closes most of the 2017–2026 survivorship gap. Conclusions unchanged |
