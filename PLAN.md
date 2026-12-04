# Project Plan: Momentum Trading in U.S. Large-Cap Stocks

*Agreed 2026-12-03. This replaces the ideas in `Pre-Brainstorm/`. Change this file whenever a decision changes, and note why in `research_log.md`.*

---

## 1. What this project answers

**Main question:** After trading costs, do two classic momentum strategies still make money in S&P 500 stocks? And is the trend-following strategy really picking stocks, or mostly riding the market?

Sub-questions:
1. Does each strategy earn a return that is **statistically distinguishable from luck** after costs (t-stat)?
2. How much of each strategy's return comes from **market exposure (beta)** and how much from **stock selection (alpha)**?
3. How much do results depend on **costs, sectors and parameter choices**?
4. Do the results hold up on **2022–2026 data we never looked at** while building?

**Success means the process is correct, reproducible and honest, not that the strategies make money.** A clean "it doesn't work after costs" is a valid result.

---

## 2. Decisions we agreed on

| Topic | Decision | Why |
|---|---|---|
| Universe | **Historical S&P 500 membership** (free `fja05680/sp500` list on GitHub). On each date, only stocks that were in the index **on that date** can be picked. Today's list is kept only for comparison. | Today's list includes stocks that got into the index *because* they went up a lot, which flatters momentum. The historical list removes that. What's left (stocks Yahoo has no data for) is **measured**, not just mentioned. |
| Data | Free sources only: yfinance (prices, sectors), the GitHub membership list, Ken French factor data | WRDS isn't available (Rice access is grad-only) |
| Period | Download from 2008. First signals need ~1 year of history, so results start Jan 2010 and run to Nov 2026. The membership list ends **2026-08-18**. Changes after that are rebuilt from today's Wikipedia list (section 4). | Run to the latest data available |
| How often we check | **A: daily.** Trade only stocks that flip; reset sizes to equal once a month. **B: monthly** as the main version, plus a **daily version with a buffer** for comparison. | A crossover happens on one day, so act on it promptly. B's ranking barely changes day to day, so daily checking mostly adds costs. Comparing the two is a finding in itself. |
| Strategy A | 50/200-day moving-average crossover ("golden cross / death cross"). Each stock gets an equal-size long or short. **Net exposure floats.** | That's what makes it trend following and not a copy of B |
| Strategy B | 12-1 momentum. Long top 20%, short bottom 20%, equal weight. **Net exposure is 0.** Bets that winners beat losers, not that they go up. | Standard textbook cross-sectional momentum |
| Entry / exit | The signal itself is the entry and exit rule (section 3). **No stop-losses or profit targets.** | Stops would change what we're testing |
| Trade log | Every entry and exit is saved with dates, prices, days held and profit | Gives trade stats for the README and makes the backtest easy to audit |
| Position size | Both strategies use **100% gross exposure** (long size + short size = 100% of capital) | Returns and drawdowns are directly comparable |
| Parameters | Start with textbook values (50/200, 12-1, 20%). **Tune later** in a separate phase. | Get a working baseline first. The untuned baseline is kept for comparison. |
| Data split | Develop on **2010–2021**. Tuning splits that into 2010–2017 (try) and 2018–2021 (check). **2022–Nov 2026 is the final test, run once at the very end.** | The final test is only meaningful if nothing was chosen after seeing it |
| Execution | Read the signal at a day's close, trade at the **next trading day's close** | No look-ahead; conservative |
| No look-ahead | Built into the code: every decision on day t may only use information known at day t's close (an **information gate**), and tests prove it (section 5) | Look-ahead bias is the most common backtest bug. Making it structurally impossible beats checking for it afterwards. |
| Report | **README is the report** (no separate PDF) | That's what GitHub/resume readers actually read |

---

## 3. The two strategies (exact rules)

### Eligibility (checked whenever signals are checked, using only past data)
- Stock was **in the S&P 500 on that date**, according to the historical membership list.
- Has Yahoo price data. Stocks with no data at all are left out and counted (section 4).
- At least **252 trading days** of price history (covers both the 200-day average and 12-1 momentum). History from before the stock joined the index counts, because it was public at the time.
- Has a valid price on the signal date.
- Rank **after** filtering, never before.
- A stock that becomes eligible partway through a month, e.g. one just added to the index, joins at A's next monthly reset or at B's next check.
- **One share class per company** (`config/share_classes.csv`): GOOGL, FOXA, NWSA and UAA are kept, and GOOG, FOX, NWS and UA are dropped whenever the main class is a member. Otherwise equal weighting would give these companies two positions.
- **Leaving the index:** if a stock is dropped from the S&P 500, any position in it is closed at the next trading day's close.

### Timing (both strategies)
Read the signal at a day's close, then trade at the **next trading day's close**. The code never uses a price it couldn't have known at the time.

### Strategy A: Moving-average crossover (time-series momentum)

**Signal (checked every day):** compare each stock's 50-day and 200-day simple moving averages of adjusted close. If the 50-day is above, it's an up-bet (long). If it's below, it's a down-bet (short).

**Entry and exit:**

| Event | Action |
|---|---|
| 50-day crosses **above** 200-day ("golden cross") | Close the short, open a long |
| 50-day crosses **below** 200-day ("death cross") | Close the long, open a short |

Every eligible stock is always either long or short. A flip reverses the position at the same size.

**Sizing:**
- On the first trading day of each month, reset every position to equal size: `w = ±1 / N`, where N is the number of eligible stocks.
- Between resets, only stocks that flip are traded. All other sizes drift with prices.

Example with 500 stocks, 400 trending up and 100 down:
long 400 × 0.2% = **+80%**, short 100 × 0.2% = **−20%** → net **+60%**, gross 100%.

Its net exposure, `(N_up − N_down) / N`, moves between −100% and +100% with the market. **We report it as a chart over time.**

**Whipsaw count:** when the two averages are very close, a stock can cross back and forth. A flip that reverses again within 10 trading days counts as a whipsaw. We report how often this happens and what it costs.

### Strategy B: Cross-sectional momentum (12-1)

**Signal:** `momentum = P(t−21) / P(t−252) − 1`, i.e. the last 12 months, skipping the most recent month. Rank all eligible stocks by it.

B bets that **the top 20% will do better than the bottom 20%**, not that they go up or down. If the market crashes and winners fall 10% while losers fall 30%, B still makes money.

**Main version: checked monthly (at month-end)**

| Event | Action |
|---|---|
| Stock enters the top 20% | Buy (long) |
| Stock leaves the top 20% | Sell |
| Stock enters the bottom 20% | Short |
| Stock leaves the bottom 20% | Buy back (close the short) |

- Equal size within each side: long side **+50%**, short side **−50%** → net 0, gross 100%. Sizes are reset at every monthly check.
- If either side has fewer than 20 stocks, hold cash that month. With ~500 stocks this shouldn't happen.

**Comparison versions: checked daily.** These test whether watching momentum every day beats the monthly standard after costs. There are two:
- **Daily, no buffer:** buy on entering the top 20%, sell as soon as a stock leaves it. This keeps the size at about 50/50, but trades heavily around the cut-off line.
- **Daily, with buffer**, as below.

**Daily, with buffer**

| Event | Action |
|---|---|
| Stock enters the top 20% | Buy at standard size |
| Stock falls **out of the top 30%** | Sell |
| Stock enters the bottom 20% | Short at standard size |
| Stock rises **out of the bottom 30%** | Buy back |

- Standard size = 50% ÷ (number of stocks in 20% of the universe). Example: 50% ÷ 100 stocks = 0.5% each.
- Sizes are reset to exactly +50% / −50% once a month. Between resets each side's total can drift away from 50%, and we report how much. Measured: average gross exposure is **1.04** (vs. 1.01 for monthly B). Before the 2026-12-04 audit fix it was 1.18, because the reset sold in-band stocks that then had to be bought back at standard size. Sharpe and t-stat don't depend on size; the size-adjusted columns handle the rest.
- Why the buffer: without it, a stock sitting at the 20% line gets bought one day (#99 of 500), sold the next (#102) and bought again the day after (#98). Each buy-then-sell costs money and gains nothing.
- **At the monthly reset**, held stocks still inside the 30% band are kept (not sold), and each side is resized to exactly 50%. Fixed after the 2026-12-04 audit: the first version rebuilt the portfolio from the 20% tails only, which sold in-band stocks every month.
- A stock that jumps straight from one tail to the other is sold one day and entered on the other side the next, because entries only go to stocks with no position.

### Both strategies
- **No stop-losses or profit targets.** The signal is the only exit. Stops could be tested as an optional extra.
- Between trades, positions are held and their weights **drift with prices**. The code tracks dollar positions.

---

## 4. Data

| Data | Source | Notes |
|---|---|---|
| Historical S&P 500 membership | `fja05680/sp500` on GitHub (free) | Which stocks were in the index on each date, through 2026-08-18. Record the download date and the repo's commit. |
| Today's S&P 500 list | Wikipedia "List of S&P 500 companies" | Used for the comparison in 7.1, and to rebuild changes after 2026-08-18 (see below). Save a dated snapshot. |
| Renamed tickers | Small hand-made table, `config/ticker_renames.csv` | Old ticker → current Yahoo ticker (e.g. `FB` → `META`, `GPS` → `GAP`). Committed to git. |
| Daily prices (adj. close, close, volume) | yfinance | Download for **every stock that was ever a member**, in batches. **Cache to parquet once**, so backtests never call the internet. Convert tickers for Yahoo (`BRK.B` → `BRK-B`). |
| Sectors | yfinance (`sector` field) | One source for all stocks, including ones that left the index, so labels are consistent. Gaps are filled by hand in `config/sector_overrides.csv` (1 stock: FISV). |
| SPY | yfinance | Market benchmark (alpha/beta) |
| RSP | yfinance | Real equal-weight S&P 500 ETF, used for the survivorship check |
| Risk-free rate | FRED 3-month T-bill (DTB3), all days | Ken French's *daily* risk-free rate is rounded to 0.01% per day (steps of ~2.5% a year), so it is not used |
| Momentum factor (UMD) | Ken French Data Library (daily CSV) | Sanity check for Strategy B only; available through 2026-09-30 |

**Changes after the list ends (2026-08-18 → Nov 2026).** Wikipedia no longer publishes a change log, so changes are rebuilt from today's list and its "Date added" column:
- Additions enter on their "Date added".
- Renames swap on the first day after the list ends.
- Removed stocks that stopped trading leave the day after their last Yahoo price.
- Removed stocks that still trade leave on the first addition date (the quarterly rebalance). **This date is an approximation.**

Every change and how its date was set is saved in `results/tables/membership_changes_after_list`.

**Yahoo's "close" is split-adjusted.** There is no truly raw price, so price *levels* are never used for anything. Dollar volume (close × volume) is still correct, because the split adjustment cancels out.

**Known gap: stocks with no Yahoo data**
- Yahoo deletes a stock's entire price history once it stops trading. Measured in Phase 1: of the **905 tickers** in the index at some point since 2008, **244 have no Yahoo data** (bought out or bankrupt, e.g. Activision, Silicon Valley Bank, Twitter).
- After fixing 41 renamed tickers, the share of the real index we have price data for is **67.7% in Jan 2010 → 92.9% in Jan 2022 → 99.6% today**. The final test period is almost clean.
- These stocks are left out. The effect goes both ways: missing bankruptcies make results look too good, and missing buyouts (price jumps on the offer) make them look too bad.
- Phase 1 makes a chart of **"% of the real index we have data for, over time"** for the README.

**Cleaning rules (write these into the README):**
- Sort by ticker and date. Remove duplicate dates.
- **Renamed tickers:** `config/ticker_renames.csv` maps 41 old tickers to the ticker Yahoo keeps the history under (e.g. FB → META). Each mapping is checked by hand and ends on the old ticker's last day, so a ticker reused later is never mapped. Candidates come from Wikipedia's "Date added": a renamed company keeps its original add date.
- **Recycled tickers:** a membership spell is flagged when its Yahoo data starts partway through the spell, or trades far too little for an S&P 500 stock. Flags are reviewed by hand. Confirmed wrong-company data is removed in `config/membership_overrides.csv` (6 spells, all from 2010–2012). Days before a stock's first price are never eligible anyway.
- **Broken spin-off adjustments:** if the dividend-adjusted and split-adjusted returns disagree by more than 10 points *and* the adjusted move is above 25%, Yahoo mis-applied a corporate-action adjustment. That day's return is set to 0% (3 cases: DHR, XRX, EXPE). Normal special dividends are left alone.
- **Price gaps (e.g. trading halts):** a stock with no price on a day can't be traded that day. Keep the position through the gap. Its return is 0 on the missing days, and the whole move is counted when trading resumes. **Never trade at a stale price.** Every stock in our data still trades today, so gaps are temporary.
- **Never use price levels** for anything, e.g. a "price above $5" filter. Yahoo's prices are adjusted for later splits (see section 5).
- Flag (don't silently drop) zero/negative prices and daily moves above ±50%. Report how many there are.
- Save a short data-quality summary: number of stocks over time and missing-data %.

---

## 5. Backtest mechanics

- **Returns:** daily, from adjusted close.
- **Excess returns:** all Sharpe ratios and alphas use returns **above the risk-free rate**. For Strategy B (net 0) this changes nothing. For Strategy A, long-only and SPY it matters.
- **Trading cost:** charged on every trade as `cost_rate × Σ|new weight − drifted weight|`. This covers flips, entries, exits and the monthly size resets.
- **Trade log:** every entry and exit is saved to `results/tables/trades_<strategy>.csv`: stock, side (long/short), entry date and price, exit date and price, days held, profit after costs.
- **Borrow cost:** charged daily as `(annual borrow rate / 252) × total short weight`.
- **Cost scenarios** (from the original outline):

| Scenario | One-way trading cost | Annual borrow cost |
|---|---:|---:|
| Frictionless | 0 bps | 0% |
| Low | 5 bps | 0.5% |
| **Base (headline)** | **10 bps** | **1%** |
| Stress | 25 bps | 3% |

### No look-ahead by design (the information-set rule)

In maths terms: let **F_t be everything known at the close of day t**. A strategy has no look-ahead if every decision made on day t can be computed from F_t alone, i.e. it is *F_t-measurable*. The code enforces this in three ways.

**1. Information gate** (`src/momentum/market.py`).
- The backtest engine walks forward one day at a time.
- On day t it hands the strategy `MarketData.view(t)`, a `MarketView` holding **read-only copies** of the data up to day t: the last 300 days of prices, membership on day t, each stock's price-history count, and whether t is the last trading day of its month. Later data is not just hidden; it is not in the object at all.
- Signal and strategy functions only ever receive this view plus today's portfolio weights. They never see the full dataset or any returns. Strategies keep no hidden state, so a decision is a pure function of (F_t, weights).
- "Last trading day of the month" uses the exchange calendar, which is published in advance, so it is known on day t.

**2. Timing lives in one place.**
- Only the engine applies the delay. A decision made with data up to close t is traded at the close of t+1, so it first earns the move from close t+1 to close t+2.
- Strategies can't change this.

**3. Tests that prove it** (Phase 2):
- **Future-scramble test:** replace every price after a date t with random numbers. Every decision up to t must stay exactly the same. If changing the future changes a past decision, the code is cheating.
- **Leak-detector test:** a deliberately cheating strategy, one that peeks at tomorrow's price, must fail the scramble test. This proves the test catches leaks.
- **Timing test:** a hand-made example confirms that a signal on day t earns its first return on day t+2.

**Leaks the gate can't catch** (they're baked into data downloaded today), and how each is handled:

| Leak | How it's handled |
|---|---|
| Yahoo adjusts old prices for later splits and dividends | Harmless for our signals, because they only compare prices with each other (12-1 ratio, 50-day vs. 200-day). The adjustment scales both sides equally. **Never use price levels.** Yahoo's "close" is split-adjusted too, so no clean raw price exists. |
| Sector labels are today's | Only affects the sector analysis; stated as a limitation |
| Stocks Yahoo has no data for are missing | The survivorship gap: measured and charted (section 4) |
| Choosing parameters after seeing results | Period guard below, tuning split (2010–2017 / 2018–2021), final test run once |
| Statistics over the whole sample (e.g. full-period averages) | Not used anywhere in signals. Ranks are computed within each day only. |

**Evaluation is different.** Metrics such as Sharpe and alpha are calculated after the fact, so they may use the whole period. Only *decisions* go through the gate.

### Known behaviours (documented after the 2026-12-04 audit)
- **Whipsaw** = a position closed by a flip within 10 trading days of opening, including positions opened at a monthly reset. Its cost isn't computed separately.
- **The 2010–2026 combined figures** join the development run and the final-test run. The final run starts from cash on 2022-01-03, so it pays once to build its portfolio. Against one continuous run the difference is about 0.002 Sharpe.
- **Price gaps:** a held stock with no price is carried at 0% return until trading resumes. SNDK's Yahoo prices end 2026-11-19 although it is a member to 2026-11-30, so it is carried at its last price for the final 6 trading days (weight under 1%). A stock that truly stopped trading would stay in the book; with this data SNDK is the only case.
- **Risk-free rate:** FRED's 3-month T-bill rate is quoted on a discount basis and divided by 252. This slightly understates the true yield; negligible.
- **Praxair → Linde:** the membership list has a 4-trading-day gap (2018-10-31 to 2018-11-05), so a held LIN position is sold and re-bought. It is the only gap this short since 2009.

### Other rules

- **Accounting:** holdings in dollars plus cash. Short-sale proceeds go to cash, and all cash earns the T-bill rate. So the return above the risk-free rate is sum(w × (r − rf)) minus costs; for Strategy B that is simply the stock gains minus costs.
- **No price, no trade:** an order for a stock with no price that day waits until a price is available.
- **Trade profit (trade log):** the stock's price change from entry to exit (reversed for shorts), minus the round-trip trading cost.
- **Gross returns** come from re-running the same strategy with zero costs. Cost drag = gross annual return − net annual return.
- **Long-only momentum** is its own run: the top 20% at 100% long, comparable to SPY.
- **Period guard:** config has `period: dev | final`. The code refuses to produce results after 2021-12-31 unless `final` is set, so the final test can't be run by accident.
- **Reproducibility:** every run reads a YAML config. How often to check (`daily` / `monthly`) and the buffer size are config settings. Random runs use a fixed seed.

---

## 6. Metrics

### Headline metrics (in priority order)

| # | Metric | How | Why |
|---|---|---|---|
| 1 | **Net Sharpe ratio + t-stat** | Sharpe = mean / std of daily excess returns × √252. t-stat on monthly excess returns: **the more conservative (closer to zero) of the plain and the Newey-West (3 lags) t-stat**. Newey-West raises a t-stat when months tend to alternate, which happened in 2010–2021 (SPY: plain 3.64, Newey-West 4.41). | Headline number. The t-stat says whether it could be luck (roughly: \|t\| > 2 means probably not). |
| 2 | **Alpha and beta vs. SPY** | Regress daily strategy excess return on SPY excess return. Alpha annualised. Its t-stat is the more conservative of plain and Newey-West (5 lags). | Separates stock-picking from riding the market. Key for Strategy A. |
| 3 | **Max drawdown** | Largest peak-to-trough fall in net value, with dates | Worst-case pain |
| 4 | **Cost drag + turnover** | Cost drag = annual gross return − annual net return. Turnover = ½ Σ\|Δw\| per year. | Shows how much trading costs eat |
| 5 | **Long-leg vs. short-leg returns** | Return contribution of each side | Is the money made buying winners, shorting losers, or both? |
| 6 | **Information coefficient (IC) + quintile returns** | IC = monthly Spearman correlation between signal and next-month return; report mean IC and t-stat. Quintiles = average next-month return of 5 signal-sorted groups. | Do higher-ranked stocks actually earn more? Strategy A uses the continuous version of its signal, `SMA50 / SMA200 − 1`. |

### Also reported
- **Net exposure over time** (Strategy A)
- **Trade stats** from the trade log:
  - trades per year
  - average days held
  - % of trades that made money
  - average win vs. average loss
  - whipsaw count (Strategy A)
- CAGR, annual volatility, Sortino, Calmar, % positive months
- Rolling 12-month Sharpe
- **Correlation of Strategy B with Ken French's momentum factor.** Sanity check: if it's low, suspect a bug.

### Benchmarks
- **SPY:** for long-only comparisons, and for alpha/beta.
- **Equal-weight universe:** all eligible stocks (historical list), monthly rebalanced.
- **Long-only momentum:** the long side of B on its own.
- **Random portfolios:** see 7.3.

### Results tables (made automatically by the code)
Every run writes its tables to `results/tables/`, both as `.csv` (for analysis) and `.md` (pastes straight into the README and displays nicely on GitHub). **Numbers are never typed by hand.** There is one set of tables for the development period (2010–2021) and one for the final test (2022–2026).

**1. Main summary: `summary_<period>`.** One row per strategy or benchmark. Values are after base costs unless marked gross.

| Strategy | Net Sharpe | t-stat | Likely luck? | Alpha / yr | Alpha t-stat | Beta | Avg size | Annual return | Volatility | Max drawdown | Cost drag / yr | Turnover / yr | Long side return (before costs) | Short side return (before costs) | Mean IC |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| A: MA crossover (daily) | | | | | | | | | | | | | | | |
| A: MA crossover (monthly) | | | | | | | | | | | | | | | |
| B: 12-1 momentum (monthly) | | | | | | | | | | | | | | | |
| B: 12-1 momentum (daily, no buffer) | | | | | | | | | | | | | | | |
| B: 12-1 momentum (daily + buffer) | | | | | | | | | | | | | | | |
| B: sector-aware | | | | | | | | | | | | | | |
| Long-only momentum | | | | | | | | | | | | | | |
| Equal-weight universe | | | | | | | | | | | | | | |
| SPY | | | | | | | | | | | | | | |

- **Likely luck?** is "Yes" if |t-stat| < 2, otherwise "No". It's a plain-English read of the t-stat.
- **Avg size** = average gross exposure (1.0 = 100% of capital invested, long plus short). Strategies differ a little here: B daily-with-buffer averages ~1.04×.
- **Size-adjusted figures:** annual return, volatility, max drawdown and costs are also reported rescaled to 1.0× size (return above the risk-free rate ÷ avg size). Use these, or Sharpe and t-stat (which don't depend on size), to compare strategies of different sizes.
- Tuned versions of A and B are added as extra rows after Phase 5.
- Columns that don't apply, such as IC for SPY, show "–".

**2. Cost scenarios: `costs_<period>`.** Net Sharpe for each strategy under the four cost levels (frictionless / low / base / stress), one row per strategy.

**3. Trade stats: `trades_summary_<period>`.** One row per strategy:
- trades per year
- average days held
- % of trades that made money
- average win
- average loss
- whipsaws (Strategy A)

**4. Tuning grid: `tuning_grid`** (Phase 5). Every setting tried, with its Sharpe on 2010–2017 and 2018–2021.

**5. Survivorship: `survivorship_dev`.** A and B on the historical list vs. today's list: net Sharpe, t-stat, annual return, and the difference. Shows how much survivorship bias would have flattered the results.

**README version:** a short copy of table 1 with only these columns: Strategy, Net Sharpe, t-stat, Likely luck?, Alpha, Beta, Avg size, Max drawdown, Cost drag. The full tables, including the size-adjusted figures, are linked.

---

## 7. Analyses

All run on **2010–2021 only** until the final test.

### 7.1 Survivorship check
1. **Data check** (full period, because no strategies are involved). One chart compares three equal-weight portfolios:
   - **RSP**, the real equal-weight S&P 500 ETF, which held the actual members at each point in time.
   - **Our universe:** the historical list, using stocks with Yahoo data.
   - **Today's list.**

   The gap between today's list and RSP shows how big the bias would have been. The gap between our universe and RSP shows how much is left. Allow for RSP's ~0.2% yearly fee, and note that it rebalances quarterly, not monthly.
2. **Strategy check** (2010–2021 only). Run A and B on both lists. The difference shows how much survivorship bias would have flattered the strategy results (table 5).

### 7.2 Cost sensitivity
Rerun A and B under all four cost scenarios. Chart: Sharpe at each cost level.

### 7.3 Random benchmark
Run each strategy 500 times with random stock picks, then plot the distribution of Sharpe ratios with the real strategy marked on it. **Compare returns before costs**, because random picks trade far more than the real strategies.
- **Random B:** each month, pick the same number of random longs and shorts.
- **Random A:** each day, use the **same number of longs and shorts as real A** but shuffle which stocks get them. Net exposure stays identical, so the random runs capture market timing alone. **If real A beats random A, the trend signal picks stocks. If not, A is just market timing.** This directly answers sub-question 2.

### 7.4 Sector analysis
- Chart which sectors make up B's long and short sides over time.
- Contribution of each sector to return.
- **Sector-aware variant of B:** rank stocks *within* each sector (top/bottom 20% of each sector) and compare with plain B.
- Limitation to state: sectors are Yahoo's current labels, applied to the whole history. Some companies changed sector over time. For example, Google, Meta and Netflix were moved into Communication Services in 2018.

### 7.5 Daily vs. monthly checking
- Compare three versions of B: **monthly**, **daily without buffer**, **daily with buffer**. Report trades per year, share of positions sold within 5 days, cost drag and net Sharpe, plus size-adjusted figures (the buffer version runs at ~1.04× size).
  - Monthly vs. daily-no-buffer: what checking daily costs.
  - Daily without vs. with buffer: how much the buffer saves.
- Do the same for A (daily vs. monthly). It's just a config setting, so there's no extra work.
- The question it answers: does checking more often help after costs, or does it just add trading?

### 7.6 Parameter tuning (later phase, see Phase 5)

---

## 8. Build order

### Phase 0: Setup
- `git init`, virtual environment, `requirements.txt`, folder structure, `.gitignore` (exclude `data/`).
- Write `config/baseline.yaml` and start `research_log.md`.

### Phase 1: Data
- Download:
  - the historical membership list and today's list
  - prices and sectors for every stock that was ever a member
  - SPY, RSP and Ken French data
- Build the renamed-tickers table and run the recycled-ticker check.
- Clean and save to parquet.
- Produce:
  - the data-quality summary
  - the "% of the index we have data for" chart
  - the survivorship data check (7.1, part 1)

### Phase 2: Backtest engine + tests
- Build the **information gate** (`data.as_of(t)`) first. Everything else is built on top of it.
- `signals.py` → `portfolio.py` (entry/exit rules, sizing) → `backtest.py` (day-by-day loop, timing, costs, trade log) → `metrics.py`.
- Support both daily and monthly checking from the start.
- Tests:
  - **Future-scramble test:** scramble all prices after date t; every decision up to t must be unchanged.
  - **Leak-detector test:** a deliberately cheating strategy must fail the scramble test.
  - **Timing test:** a signal on day t earns its first return on day t+2.
  - **Hand-calculated test:** 2 stocks, 3 days, known prices and costs. The engine must match the hand-calculated result exactly.

### Phase 3: Baseline results (2010–2021)
- A (daily) and B (monthly) at base cost: all headline metrics, trade stats, core charts.
- UMD correlation check.
- **Built as `scripts/make_results.py`.** It runs every variant plus the equal-weight universe and SPY over the config's period, and writes:
  - **tables:** `summary`, `summary_short`, `trades_summary`, `signal_quality`, `umd_check`
  - **charts:** `growth`, `long_only`, `drawdowns`, `rolling_sharpe`, `a_net_exposure`, `quintiles`, `umd_vs_b`

  All files get the suffix `_dev`. The same script makes the `_final` versions in Phase 6.
- **Chart rules:**
  - Titles describe what's shown, not conclusions, so the same code works for the final test.
  - At most 3 lines per chart, because 4+ colours aren't distinguishable when lines cross (palette validator).

### Phase 4: Extra analyses (2010–2021)
- Cost scenarios.
- Random benchmark.
- Sector analysis + sector-aware B.
- Daily vs. monthly checking (B daily-with-buffer, A monthly).
- Survivorship strategy check: A and B on both lists (7.1, part 2).
- **Built as `scripts/make_checks.py`** (about 4 minutes; the random runs use 8 processes). It writes:
  - **tables:** `costs`, `random_benchmark`, `sector_exposure`, `sector_compare`, `survivorship`, `frequency`
  - **charts:** `costs`, `random_a`, `random_b`, `sector_tilt`, `sector_contribution`

  All files get the suffix `_dev`. Sector-aware B also appears in the main `summary` table.
- **Random A design:**
  - Each month it gives A's exact number of up-bets and down-bets to random stocks.
  - On other days, whenever A's count of up-trending holdings changes, it flips that many random holdings at the same size.
  - Checked on real data: its net exposure correlates **1.000** with A's (average gap 0.5%), so only stock choice differs.
- **Random B:** each month, B's number of longs and shorts drawn at random from the stocks B could rank.
- **Sector-aware B:**
  - Top and bottom 20% *within each sector*, equal weight overall.
  - Stocks without a sector label are skipped. Monthly only.

### Phase 5: Parameter tuning, as a sensitivity check (later)
**Purpose (revised 2026-12-04):** check whether *any* reasonable setting works, not hunt for the best one. The Phase 2 preview showed B's signal has no predictive power in 2010–2021 (IC ≈ 0), and a 4-year check period can't separate settings that differ by less than ~±0.5 Sharpe. Picking the best of 9 settings would mostly pick luck.

**Decision rule, fixed before running the grid.** Switch away from the textbook settings (50/200, 12-1, 20%) only if a new setting:
1. has positive net Sharpe in **both** 2010–2017 **and** 2018–2021,
2. beats the textbook setting in **both** periods, and
3. has neighbouring settings in the grid that also beat the textbook setting in both periods (not an isolated lucky spot).

Otherwise keep the textbook settings for the final test. The heatmap is reported either way.

**Exact definitions (fixed 2026-12-04, before running the grid):**
- **Score:** net Sharpe ratio after base costs, computed separately on 2010–2017 and 2018–2021 from one continuous 2010–2021 run per setting.
- **Neighbours, B:** settings one step away in one direction on the lookback × cut-off grid. Rule 3 passes if **at least one neighbour other than the textbook setting** also passes rules 1 and 2.
- **Neighbours, A:** the grid is one row of three with the textbook in the middle, so the only grid neighbour of 20/100 or 100/250 is the textbook itself. For A, rule 3 instead requires **the same setting checked monthly** to pass rules 1 and 2 too (the result must hold whichever way A is traded).
- **Tie-break:** if several settings pass, take the one whose weaker period has the higher Sharpe.
- **Scope:** only the main A (daily) and B (monthly) are tuned. The variants (daily B, sector-aware B, long-only) stay on textbook settings.
- **Count:** 12 settings (3 for A, 9 for B), each logged in `research_log.md`, including failures.
- **Output:** `config/tuned.yaml`, holding the settings the final test uses. If nothing passes, it's the textbook settings with a note.

**Outcome (run 2026-12-04, `scripts/make_tuning.py`): no setting passed, so the textbook settings stay.**
- All 9 B settings lost money in both periods.
- A's 100/250 came closest: 0.45 / −0.004, failing rule 1 by a hair.
- Outputs: tables `tuning_grid_dev` and `tuning_a_dev`; chart `tuning_b_dev` (both periods side by side).

- Small grid only:

| Parameter | Values |
|---|---|
| MA windows (A) | 20/100, 50/200, 100/250 |
| Lookback (B) | 6-1, 9-1, 12-1 months |
| Tail size (B) | 10%, 20%, 30% |

- Evaluate each setting on **2010–2017**, check on **2018–2021**.
- Apply the decision rule above. Never pick the single best Sharpe.
- Show the full grid as a heatmap. That's also the parameter-sensitivity chart.
- Log every tried setting in `research_log.md`, including failures. Then freeze.

### Phase 6: Final test (once)
- Set `period: final`. Run the frozen configs (untuned baseline, tuned, sector-aware B) on 2022–Nov 2026.
- Report the results whatever they are. If a bug is found, fix it, rerun **all** periods, and record it in the log.
- **Done 2026-12-04**, once, at commit `2648e29` with `config/final.yaml`.
  - `make_results.py` and `make_checks.py` wrote every `_final` table and chart.
  - `scripts/make_comparison.py` wrote `dev_vs_final` (development vs. final vs. combined 2010–2026) and `growth_2010_2026`.
  - Results: B 0.17 Sharpe (t 0.41), A −0.37, SPY 0.44. Combined 2010–2026: A 0.01, B −0.07, SPY 0.75. Details in `research_log.md`.

### Phase 7: README + polish
- Write the README (section 10), export charts, check that a fresh clone runs end to end.
- **README is generated** by `scripts/make_readme.py` from the results tables, like the write-up, so no number in it is typed by hand.
- **Fresh-clone check:**
  - Copy exactly the committed files into an empty folder, install from scratch, and run the tests.
  - Run every pipeline step on a copy of the raw downloads.
  - Compare every output table, chart, `README.md` and `tuned.yaml` with the committed versions.

---

## 9. Folder structure

```
Momentum Trading/
├── README.md               ← the report
├── PLAN.md                 ← this file
├── research_log.md         ← every experiment: date, change, result, decision
├── requirements.txt
├── config/
│   ├── baseline.yaml
│   ├── tuned.yaml          (Phase 5) settings chosen by the pre-committed rule
│   ├── final.yaml          (Phase 6) tuned.yaml with period: final
│   ├── ticker_renames.csv  old ticker → current Yahoo ticker (hand-checked)
│   ├── membership_overrides.csv  spells removed after review (wrong-company data)
│   ├── sector_overrides.csv      sectors filled by hand where Yahoo has none
│   └── share_classes.csv         one share class per company (GOOGL, FOXA, NWSA, UAA)
├── data/                   (git-ignored)
│   ├── raw/
│   └── processed/
├── src/momentum/
│   ├── data.py             download, clean, cache
│   ├── universe.py         historical membership, renames, data checks
│   ├── market.py           the information gate: MarketView = F_t, eligibility, share classes
│   ├── signals.py          moving averages, 12-1 momentum
│   ├── portfolio.py        signals → target weights (A, B, sector-aware, random)
│   ├── backtest.py         weights → daily returns, drift, costs
│   ├── metrics.py          Sharpe, t-stat, alpha/beta, drawdown, IC, ...
│   └── plots.py
├── scripts/
│   ├── get_data.py         downloads everything once into data/raw/
│   ├── build_data.py       cleans data, runs the data checks, makes Phase 1 tables + charts
│   ├── run_backtest.py     runs one strategy, prints its numbers, saves to data/runs/
│   ├── make_results.py     official results tables + charts for the config's period (Phase 3 / 6)
│   ├── make_checks.py      costs, random picks, sectors, survivorship, daily vs monthly (Phase 4 / 6)
│   ├── make_tuning.py      settings grid under the pre-committed rule; writes tuned.yaml (Phase 5)
│   ├── make_comparison.py  development vs. final test, combined 2010–2026 (Phase 6)
│   ├── make_report.py      the online write-up, built from the results tables
│   └── make_readme.py      README.md, built from the results tables (Phase 7)
├── tests/
│   ├── test_config.py          settings load and bad settings are rejected
│   ├── test_data.py            price cleaning (adjustment repair)
│   ├── test_data_integrity.py  checks on the real built data (membership, prices, risk-free, sectors)
│   ├── test_universe.py        membership, renames, eligibility, post-list changes
│   ├── conftest.py             small made-up markets for engine tests
│   ├── test_no_lookahead.py    gate, future-scramble (5 strategies + real data), leak detector
│   ├── test_backtest_math.py   hand-calculated, timing, halts, trade log
│   ├── test_portfolio.py       strategy rules: picks, sizes, flips, buffer, exits, share classes
│   └── test_metrics.py         Sharpe, drawdown, alpha/beta, t-stat, trade stats, IC
├── notebooks/
│   └── explore.ipynb       optional, for exploring only
├── results/
│   ├── figures/
│   └── tables/
└── Pre-Brainstorm/         original idea docs
```

**Libraries:** pandas, numpy, scipy, statsmodels (Newey-West, regressions), matplotlib, yfinance, pyarrow, pyyaml, requests, lxml, pytest.

---

## 10. README outline (the final report)

1. **One-paragraph summary** with the short results table (section 6) for both the development period and the final test.
2. **Question:** the main question in plain words.
3. **Data and universe:** sources, dates, cleaning rules, historical membership, the "% of the index we have data for" chart, and survivorship check results.
4. **Strategies:** the rules from section 3, including the entry/exit tables and the 500-stock example.
5. **Method:** timing, costs, data split, why the final test was run once, and **how look-ahead is prevented**: the information gate, the scramble and leak-detector tests, and the table of leaks the gate can't catch.
6. **Results:** 4–5 key charts.
   - cumulative returns (log scale)
   - drawdowns
   - Strategy A net exposure
   - quintile returns
   - random-benchmark distribution
   - plus a trade-stats table
7. **Robustness:** cost sensitivity, daily vs. monthly checking, sector analysis, tuning heatmap, untuned vs. tuned.
8. **Final test results.**
9. **Limitations:**
   - survivorship bias: stocks with no Yahoo data are left out, with the measured share over time and the RSP comparison
   - today's sector labels (from Yahoo)
   - assumed borrow costs
   - yfinance data quality
   - short final-test period (wide uncertainty)
   - one universe only
10. **How to run:** setup and commands.

---

## 11. Optional extras (only if everything above is done)
- Volatility scaling (reduces momentum crashes)
- Fama-French factor regression (FF5 + momentum)
- Stop-loss rules, tested separately from the main signals
- Paid data that includes delisted stocks (e.g. Norgate), to close the remaining survivorship gap
