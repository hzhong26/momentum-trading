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

## Plan changes

| Date | Change | Why |
|---|---|---|
| 2026-12-03 | PLAN.md agreed | Replaces the ideas in `Pre-Brainstorm/` |
| 2026-12-03 | Data section updated with Phase 1 findings (list end date, renames, overrides, adjustment repair) | See data decisions above |
