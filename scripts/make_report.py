"""Build the online write-up (one HTML page + its charts) from the results files.

    python scripts/make_results.py   # first: tables and charts
    python scripts/make_report.py    # then: data/report/index.html + data/report/figures/

Every number in the text is read from results/tables/, never typed by hand.
"""

from __future__ import annotations

import html
import json
import shutil
from datetime import date

import pandas as pd

from momentum.config import PROJECT_ROOT, load_config

TABLES = PROJECT_ROOT / "results" / "tables"
FIGS = PROJECT_ROOT / "results" / "figures"
OUT = PROJECT_ROOT / "data" / "report"


def pct(x, signed=True, digits=1):
    if round(abs(x) * 100, digits) == 0:
        x = 0.0
    s = f"{x:+.{digits}%}" if signed and x != 0 else f"{x:.{digits}%}"
    return s.replace("-", "−")


def num(x, digits=2):
    return f"{x:.{digits}f}".replace("-", "−")


def table(headers, rows, numeric_from=1, cls=""):
    th = "".join(f'<th class="{"n" if i >= numeric_from else ""}">{html.escape(h)}</th>' for i, h in enumerate(headers))
    body = "".join(
        "<tr>" + "".join(f'<td class="{"n" if i >= numeric_from else ""}">{html.escape(str(c))}</td>' for i, c in enumerate(r)) + "</tr>"
        for r in rows)
    return f'<div class="scroll"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{body}</tbody></table></div>'


def figure(name, caption, alt):
    return (f'<figure><img src="figures/{name}.png" alt="{html.escape(alt)}" loading="lazy">'
            f"<figcaption>{caption}</figcaption></figure>")


CSS = """
/* VOICE  a plain research write-up: calm, factual, easy to scan
   IDEA   a personal research blog post: one column of text, charts and tables
   PICTURE the growth-of-$1 chart right under the summary
   COLOUR white ground, #333 text, one blue for links, light grey for captions
   TYPE   Helvetica Neue light, 16px body, 36px title
   LAYOUT one 800px column; tables scroll sideways on phones */
:root{color-scheme:light}
*{box-sizing:border-box;min-width:0}
body{margin:0;background:#fff;color:#333;font:300 16px/1.6 "Helvetica Neue",Helvetica,Arial,sans-serif;overflow-x:clip;-webkit-font-smoothing:antialiased}
.site{border-top:5px solid #333;border-bottom:1px solid #e8e8e8}
.site .wrap{display:flex;justify-content:space-between;align-items:baseline;flex-wrap:wrap;gap:4px 16px;padding-block:14px}
.site b{font-weight:300;font-size:22px;color:#333}
.site span{font-size:15px;color:#828282}
.wrap{max-width:800px;margin:0 auto;padding-inline:30px}
h1{font-size:36px;font-weight:300;line-height:1.1;letter-spacing:-.01em;margin:34px 0 8px;text-wrap:balance}
h2{font-size:26px;font-weight:300;line-height:1.2;margin:48px 0 14px}
h3{font-size:19px;font-weight:400;margin:28px 0 8px}
.meta{font-size:15px;color:#818181;margin:0 0 20px}
p{margin:0 0 16px}
ul{padding-left:20px;margin:0 0 16px}
li{margin-bottom:6px}
b,strong{font-weight:500}
a{color:#2a7ae2;text-decoration:none}
a:hover{color:#000;text-decoration:underline}
.note{border-left:3px solid #e8e8e8;padding:2px 0 2px 14px;color:#666;margin:0 0 20px}
nav.toc{font-size:15px;line-height:1.9;margin:0 0 8px}
nav.toc a{margin-right:16px;white-space:nowrap}
hr{height:1px;border:0;margin:36px 0;background-image:linear-gradient(to right,rgba(0,0,0,0),rgba(0,0,0,.45),rgba(0,0,0,0))}
figure{margin:26px 0}
img{display:block;max-width:100%;height:auto}
figcaption{font-size:14px;color:#818181;margin-top:6px;line-height:1.45}
.scroll{overflow-x:auto;margin:18px 0 8px}
table{border-collapse:collapse;font-size:14px;width:100%}
th{font-weight:400;color:#818181;text-align:left;border-bottom:1px solid #ccc;padding:6px 8px;white-space:nowrap;vertical-align:bottom}
td{padding:6px 8px;border-bottom:1px solid #f0f0f0;white-space:nowrap}
.n{text-align:right;font-variant-numeric:tabular-nums}
tr:last-child td{border-bottom:1px solid #ccc}
.small{font-size:14px;color:#818181}
code{font-family:Menlo,Consolas,monospace;font-size:14px;background:#eef;padding:1px 4px}
pre{font-family:Menlo,Consolas,monospace;font-size:14px;background:#eef;padding:10px 14px;overflow-x:auto;line-height:1.5}
pre code{background:none;padding:0}
footer{border-top:1px solid #e8e8e8;margin-top:56px;padding-block:24px 40px;font-size:14px;color:#828282}
@media(max-width:600px){.wrap{padding-inline:16px}h1{font-size:30px}h2{font-size:23px}table{font-size:13px}th,td{padding:6px 5px}}
"""


def main() -> None:
    cfg = load_config()
    period = cfg["period"]
    s = pd.read_csv(TABLES / f"summary_{period}.csv").set_index("strategy")
    tr = pd.read_csv(TABLES / f"trades_summary_{period}.csv").set_index("strategy")
    sq = pd.read_csv(TABLES / f"signal_quality_{period}.csv")
    umd = pd.read_csv(TABLES / f"umd_check_{period}.csv").set_index("item")["value"]
    surv = pd.read_csv(TABLES / "survivorship_data_check.csv")
    dq = pd.read_csv(TABLES / "data_quality.csv").set_index("item")["value"]
    f = json.loads((TABLES / f"facts_{period}.json").read_text())
    rb = pd.read_csv(TABLES / f"random_benchmark_{period}.csv").set_index("strategy")
    co = pd.read_csv(TABLES / f"costs_{period}.csv").set_index("strategy")
    se = pd.read_csv(TABLES / f"sector_exposure_{period}.csv").set_index("sector")
    sc = pd.read_csv(TABLES / f"sector_compare_{period}.csv").set_index("strategy")
    sv = pd.read_csv(TABLES / f"survivorship_{period}.csv").set_index("strategy")
    fq = pd.read_csv(TABLES / f"frequency_{period}.csv").set_index("strategy")
    tg = pd.read_csv(TABLES / "tuning_grid_dev.csv")
    sf = pd.read_csv(TABLES / "summary_final.csv").set_index("strategy")
    sqf = pd.read_csv(TABLES / "signal_quality_final.csv")
    umdf = {k: v.replace("-", "−") for k, v in pd.read_csv(TABLES / "umd_check_final.csv").set_index("item")["value"].items()}
    rbf = pd.read_csv(TABLES / "random_benchmark_final.csv").set_index("strategy")
    dvf = pd.read_csv(TABLES / "dev_vs_final.csv").set_index("strategy")
    ff = json.loads((TABLES / "facts_final.json").read_text())
    fy0, fy1 = ff["period_start"][:4], ff["period_end"][:4]
    rf_final = dq["Risk-free rate, average 2010–2021 / 2022–2026"].split("/")[1].split()[0]
    y0, y1 = f["period_start"][:4], f["period_end"][:4]

    A, AM, B, BD, BB, LO, EW, SPY = ("A: MA crossover (daily)", "A: MA crossover (monthly)", "B: 12-1 momentum (monthly)",
                                     "B: daily, no buffer", "B: daily + buffer", "Long-only momentum",
                                     "Equal-weight universe", "SPY (buy and hold)")
    BS = "B: sector-aware"
    sA, sB = sq.iloc[0], sq.iloc[1]
    full = surv[surv["period"].str.contains("full")].set_index("portfolio")
    rsp, hist, today = (full.loc[k] for k in ("RSP (real equal-weight S&P 500 ETF)", "Historical list (our universe)",
                                              "Today's list (survivorship-biased)"))
    low_month = pd.Timestamp(f["a_min_net_exposure_date"]).strftime("%B %Y")
    mon = lambda d: pd.Timestamp(d).strftime("%B %Y")  # noqa: E731
    um = {k: v.replace("-", "−") for k, v in umd.items()}

    main_rows = [[k, num(r.net_sharpe), num(r.t_stat), r.likely_luck, pct(r.alpha), num(r.beta), f"{r.avg_size:.2f}x",
                  pct(r.annual_return), pct(r.max_drawdown), "–" if pd.isna(r.cost_drag_per_year) else pct(r.cost_drag_per_year, False)]
                 for k, r in s.iterrows()]
    trade_rows = [[k, f"{r.trades_per_year:,.0f}", f"{r.avg_days_held:.0f}", pct(r.pct_held_5_days_or_less, False, 0),
                   pct(r.pct_trades_profitable, False, 0), pct(r.avg_win), pct(r.avg_loss)]
                  for k, r in tr.iterrows() if k in (A, B, BD, BB, LO)]
    surv_rows = [[k.split(" (")[0] + (" (what I use)" if k.startswith("Historical") else ""), pct(r.annual_return),
                  "–" if r.gap_vs_rsp_per_year == 0 else pct(r.gap_vs_rsp_per_year), f"${r.growth_of_1:.2f}"]
                 for k, r in full.iterrows()]
    cost_rows = [[k, num(co.loc[k].sharpe_frictionless), num(co.loc[k].sharpe_low), num(co.loc[k].sharpe_base),
                  num(co.loc[k].sharpe_stress)] for k in (A, B, BD, BB, BS, LO)]
    sv_rows = [[k, num(r.sharpe_historical), num(r.sharpe_today_list), pct(r.return_historical), pct(r.return_today_list),
                pct(r.return_difference)] for k, r in sv.iterrows()]
    fq_rows = [[k, num(r.sharpe_before_costs), num(r.net_sharpe), f"{r.trades_per_year:,.0f}",
                pct(r.pct_held_5_days_or_less, False, 0), pct(r.trading_cost_per_year_size_adj, False, 2)]
               for k, r in fq.iterrows()]
    runs = int(rb.loc[A].runs)
    tgA, tgB = tg[tg["strategy"] == "A"], tg[tg["strategy"] == "B"]
    near = tgA[tgA["setting"].str.startswith("100/250")].iloc[0]
    a_rows = [[r.setting.replace("-day averages", "") + (" (textbook)" if r.textbook else ""), num(r.sharpe_1), num(r.sharpe_2),
               num(r.sharpe_full), num(r.t_full)] for r in tgA.itertuples()]
    b_all_negative = bool((tgB[["sharpe_1", "sharpe_2"]] < 0).all().all())
    max_t = tg[["t_1", "t_2", "t_full"]].abs().max().max()
    final_rows = [[k, num(r.net_sharpe), num(r.t_stat), r.likely_luck, pct(r.alpha), num(r.beta), pct(r.annual_return),
                   pct(r.max_drawdown)] for k, r in sf.iterrows() if k in (A, B, BB, LO, EW, SPY)]
    dvf_rows = [[k, num(r.sharpe_dev), num(r.sharpe_final), num(r.sharpe_all), num(r.t_all), pct(r.return_all)]
                for k, r in dvf.iterrows()]
    sBf = sqf.iloc[1]
    removed = (today.gap_vs_rsp_per_year - hist.gap_vs_rsp_per_year) / today.gap_vs_rsp_per_year
    q_rows = [[name] + [pct(row[f"q{i}_avg_next_month"], digits=2) for i in range(1, 6)] + [num(row.mean_ic, 3)]
              for name, row in (("A: 50/200 trend strength", sA), ("B: 12-1 momentum", sB))]

    body = f"""
<header class="site"><div class="wrap"><b>Momentum trading research</b><span>A backtest of S&amp;P 500 stocks</span></div></header>
<main class="wrap">
<h1>Does momentum still work in S&amp;P 500 stocks?</h1>
<p class="meta">{date.today():%B %-d, %Y}. Development period {y0}–{y1}, final test {fy0}–{fy1}. Code on <a href="https://github.com/hzhong26/momentum-trading">GitHub</a>.</p>
<nav class="toc"><a href="#strategies">Strategies</a><a href="#data">Data</a><a href="#backtest">Backtest</a><a href="#results">Results</a><a href="#why">Why it failed</a><a href="#checks">More checks</a><a href="#settings">Settings</a><a href="#final">Final test</a><a href="#check">Checking the engine</a><a href="#audit">Audit</a><a href="#limits">Limitations</a><a href="#next">Next</a><a href="#run">Reproduce</a></nav>
<hr>

<p>Momentum is one of the oldest ideas in investing: stocks that have gone up tend to keep going up for a while. I wanted to know if that still makes money in large US stocks after realistic trading costs, so I built a backtest from scratch and tested two classic versions on S&amp;P 500 stocks from {y0} to {fy1}.</p>
<p>Short answer: no. Over the full {int(fy1) - int(y0) + 1} years, neither strategy earned a measurable return above Treasury bills, while simply holding SPY returned {pct(dvf.loc[SPY].return_all)} a year. Strategy A, a moving-average trend rule, had a Sharpe ratio of {num(dvf.loc[A].sharpe_all)}. Strategy B, the textbook 12-month momentum ranking, had {num(dvf.loc[B].sharpe_all)}. SPY's was {num(dvf.loc[SPY].sharpe_all)}. A test against random stock picks shows that A's small gain in the early years came from timing the market, not from choosing stocks.</p>
<p>I built and checked everything on {y0}–{y1}, then ran the locked strategies once on {fy0}–{fy1}, data I hadn't looked at. Momentum came back a little in those years: B earned {pct(sf.loc[B].annual_return)} a year with a Sharpe of {num(sf.loc[B].net_sharpe)}, and tracked the academic momentum factor closely. It still wasn't statistically reliable (t-stat {num(sf.loc[B].t_stat)}).</p>
{figure(f"growth_{y0}_{fy1}", f"Growth of $1 after trading and borrowing costs, {y0}–{fy1}, log scale. The line marks the start of the final test.", "Growth of one dollar for Strategy A, Strategy B and SPY from 2010 to 2026")}
<p class="note">Most of this page covers the development period, {y0}–{y1}, where every decision was made. The final test, run once on {fy0}–{fy1} after everything was locked, has its own section.</p>

<h2 id="strategies">The two strategies</h2>
<p><b>Strategy A (trend following).</b> Every day, for each stock, compare its 50-day and 200-day average price. If the 50-day is above, bet the stock goes up (long). If it's below, bet it goes down (short). Every stock gets an equal-size bet, so the portfolio leans long when most stocks are trending up. With 500 stocks, 400 trending up and 100 down, that is 80% long and 20% short: 60% net long. Sizes reset to equal at the start of each month. In between, only stocks whose averages cross get traded.</p>
<p><b>Strategy B (cross-sectional momentum).</b> At the end of each month, rank every stock by its return over the past 12 months, skipping the most recent month. Buy the top 20% and short the bottom 20%, with equal money on each side. B doesn't care whether the market goes up or down, only whether last year's winners beat last year's losers.</p>
<p>I also ran a few variations: A checked monthly instead of daily, B checked daily (once selling as soon as a stock leaves the top 20%, once only when it falls out of the top 30%), and a long-only version that just buys the top 20%. All of them use the textbook settings. Later I tried {len(tg) - 2} alternative settings, and none passed a rule I fixed in advance (see below).</p>

<h2 id="data">Data</h2>
<p>The universe is the S&amp;P 500 as it actually was on each day, not today's list. Using today's list is a common mistake: today's members are the companies that survived and grew, so a backtest that starts in 2010 with today's list already knows who the winners are. Membership history comes from the <a href="https://github.com/fja05680/sp500">fja05680/sp500</a> dataset, prices from Yahoo Finance, and the risk-free rate from 3-month Treasury bills (FRED).</p>
<p>Yahoo deletes companies that were bought out or went bankrupt, so {dq["  with no Yahoo data (bought out / bankrupt / renamed)"]} of the {dq["Tickers ever in the index since 2008"]} tickers that were in the index at some point since 2008 have no prices. To measure how much that matters, I compared an equal-weight portfolio of each stock list with RSP, a real fund that has held the actual index members in equal amounts since 2003:</p>
{table(["Stock list (2010–2026, equal-weight)", "Return / yr", "vs. the real index", "$1 grew to"], surv_rows)}
<p>Today's list overstates returns by {pct(today.gap_vs_rsp_per_year, False)} a year. The historical list overstates them by {pct(hist.gap_vs_rsp_per_year, False)}, and about 0.2 points of that is RSP's fund fee. The leftover is mostly before 2018, when more of the index is missing.</p>
{figure("survivorship_check", "Growth of $1 for equal-weight portfolios of each stock list and the real equal-weight fund (RSP).", "Survivorship check chart")}
{figure("coverage", f"Share of the real index I have prices for: {dq['Share of members with price data, Jan 2010']} in January 2010, {dq['Share of members with price data, Jan 2022']} in January 2022, {dq['Share of members with price data, last day']} on the last day.", "Coverage of the real index over time")}
<p>Three more fixes went into the data. I mapped {dq["Renamed tickers mapped (config/ticker_renames.csv)"]} renamed tickers by hand (Facebook's history sits under META, not FB). I removed {dq["Membership spells removed after review (config/membership_overrides.csv)"]} price series that belong to a different company than the one in the index, because dead companies' old tickers get reused. And I repaired {dq["Broken spin-off/dividend adjustments repaired (set to 0% that day)"]} broken Yahoo adjustments: Danaher, for example, showed a fake +61% day on its 2016 spin-off, which would have made it look like a huge momentum winner for a year. Only one share class per company is kept, so Alphabet isn't counted twice.</p>

<h2 id="backtest">How the backtest avoids cheating</h2>
<p>The most common backtest bug is look-ahead: using information you wouldn't have had at the time. The engine is built around avoiding it. On each day the strategy gets a copy of the data up to that day's close, and nothing later is in the copy. It decides, and the trade happens at the next day's close, so a decision on day t earns its first return on day t+2.</p>
<p>To test this, I replace every price after some date with random numbers and rerun. Every decision and return up to that date must come out identical, and they do for every strategy, on made-up data and on real 2015 data. A strategy that deliberately peeks at tomorrow's prices fails the same test, so the test does catch leaks.</p>
<p>Costs: 0.10% per trade, 1% a year to borrow shares for short positions, and cash earns the T-bill rate.</p>

<h2 id="results">Results, {y0}–{y1}</h2>
{figure(f"growth_{period}", f"Growth of $1 after costs, {y0}–{y1}, log scale.", "Growth of one dollar for Strategy A, Strategy B and SPY, 2010 to 2021")}
{table(["Strategy", "Sharpe", "t-stat", "Likely luck?", "Alpha / yr", "Beta", "Avg size", "Return / yr", "Max drawdown", "Cost drag / yr"], main_rows)}
<p class="small">After costs, {y0}–{y1}. The t-stat is the more cautious of the plain and Newey-West versions; below 2 means the result could easily be luck. Alpha and beta are against SPY. Avg size is long plus short as a share of capital.</p>
<p>Strategy A made a little money, but its beta of {num(s.loc[A].beta)} and alpha of {pct(s.loc[A].alpha)} say it came from leaning long in a rising market, not from picking stocks (the random-picks test below confirms this). B stayed market-neutral as designed (beta {num(s.loc[B].beta)}) and lost {pct(abs(s.loc[B].annual_return), False)} a year. Buying only the winners made {pct(s.loc[LO].annual_return)} a year, which looks good until you set it next to SPY's {pct(s.loc[SPY].annual_return)}: its beta is {num(s.loc[LO].beta)} and its alpha {pct(s.loc[LO].alpha)}. Even a plain equal-weight portfolio of every index member (Sharpe {num(s.loc[EW].net_sharpe)}) beat every momentum version.</p>
{figure(f"long_only_{period}", f"Long-only momentum (top 20%) vs. SPY, after costs, {y0}–{y1}, log scale.", "Long-only momentum vs SPY")}
{figure(f"drawdowns_{period}", f"How far each was below its previous high. A's worst fall ran from {mon(s.loc[A].dd_peak)} to {mon(s.loc[A].dd_trough)}; B's from {mon(s.loc[B].dd_peak)} to {mon(s.loc[B].dd_trough)}.", "Drawdown chart")}

<h2 id="why">Why it failed</h2>
<p><b>The signals didn't predict anything.</b> Each month I sorted stocks into five groups by signal strength and measured each group's return over the next month. If momentum worked, the bars would rise from left to right. They're flat.</p>
{figure(f"quintiles_{period}", f"Average next-month return by signal group, {y0}–{y1}.", "Next-month return by signal quintile")}
{table(["Signal", "Q1 weakest", "Q2", "Q3", "Q4", "Q5 strongest", "Mean IC"], q_rows)}
<p>The rank correlation between signal and next-month return (the information coefficient, IC) averaged {num(sA.mean_ic, 3)} for A and {num(sB.mean_ic, 3)} for B, and was positive in only {pct(sA.pct_months_ic_positive, False, 0)} and {pct(sB.pct_months_ic_positive, False, 0)} of months. A useful signal usually shows an IC of a few hundredths, positive most months.</p>
<p><b>Trend following wins rarely but big, and turning points hurt.</b> Only {pct(tr.loc[A].pct_trades_profitable, False, 0)} of A's trades made money, but the average win ({pct(tr.loc[A].avg_win)}) was more than twice the average loss ({pct(tr.loc[A].avg_loss)}). After the COVID crash, hundreds of stocks crossed into downtrends just as the market rebounded, and A went {pct(f["a_min_net_exposure"], digits=0)} net short in {low_month}.</p>
{figure(f"a_net_exposure_{period}", "Strategy A's net exposure (long minus short) moves with the market's trend.", "Strategy A net exposure over time")}
{table(["Strategy", "Trades / yr", "Avg days held", "Held ≤ 5 days", "Profitable", "Avg win", "Avg loss"], trade_rows)}

<h2 id="checks">Five more checks</h2>
<h3>Random stock picks</h3>
<p>The cleanest test of a stock-picking rule is to compare it with the same rule choosing stocks at random. Each random version of A gets A's exact number of longs and shorts every day, so its net exposure follows A's and only the choice of stocks changes. Each random version of B holds as many random longs and shorts as B does each month. I ran {runs} of each and compared Sharpe ratios before costs.</p>
{figure(f"random_a_{period}", f"Strategy A against {runs} random versions with the same market timing. Sharpe ratio before costs, {y0}–{y1}.", "Histogram of random Strategy A results with the real result marked")}
<p>Real A had a Sharpe of {num(rb.loc[A].real_sharpe_before_costs)} before costs. The random versions averaged {num(rb.loc[A].random_mean)}, and {pct(rb.loc[A].share_random_at_least_as_good, False, 0)} of them did at least as well. So A's small return came from its market timing, and picking stocks by their own trend added nothing; if anything it cost a little. B landed in the middle of its random versions ({pct(rb.loc[B].share_random_at_least_as_good, False, 0)} did at least as well), so its picks were no better than chance either.</p>
{figure(f"random_b_{period}", f"Strategy B against {runs} random versions holding the same number of stocks. Sharpe ratio before costs.", "Histogram of random Strategy B results with the real result marked")}
<h3>Trading costs</h3>
<p>B loses money even with no costs (Sharpe {num(co.loc[B].sharpe_frictionless)}), so costs make a weak signal worse but aren't why it fails. At high costs (0.25% per trade and 3% a year to borrow), B falls to {num(co.loc[B].sharpe_stress)} and A to {num(co.loc[A].sharpe_stress)}.</p>
{figure(f"costs_{period}", "Sharpe ratio at each cost level: free, 0.05%, 0.10% and 0.25% per trade, with borrow fees of 0%, 0.5%, 1% and 3% a year.", "Sharpe ratio at four trading-cost levels")}
{table(["Strategy (Sharpe)", "Free", "Low", "Base", "Stress"], cost_rows)}
<h3>Hidden sector bets</h3>
<p>Ranking all stocks together let B pile into some sectors and short others: its net sector bets added up to {pct(sc.loc[B].avg_sector_tilt, False, 0)} of capital on average. Energy cost it {pct(-se.loc["Energy"].total_contribution_per_year, False, 2)} a year and financials {pct(-se.loc["Financial Services"].total_contribution_per_year, False, 2)}, while technology added {pct(se.loc["Technology"].total_contribution_per_year, False, 2)}. Ranking stocks within each sector instead cut those bets to {pct(sc.loc[BS].avg_sector_tilt, False, 1)} and lowered the worst fall from {pct(sc.loc[B].max_drawdown)} to {pct(sc.loc[BS].max_drawdown)}, but the Sharpe ratio barely moved ({num(sc.loc[B].net_sharpe)} to {num(sc.loc[BS].net_sharpe)}). Removing the sector bets lowered risk and left the losses in place.</p>
{figure(f"sector_tilt_{period}", "Strategy B's net sector bets by year: long minus short weight, yearly average. Blue is net long, red is net short.", "Heatmap of Strategy B's net sector weights by year")}
{figure(f"sector_contribution_{period}", f"Return contribution of each sector to Strategy B per year, before costs, {y0}–{y1}.", "Bar chart of Strategy B's return by sector")}
<h3>Survivorship bias, measured on the strategies</h3>
<p>Running the same strategies on today's stock list, instead of the list as it was, inflates long-only momentum by {pct(sv.loc[LO].return_difference, False)} a year (Sharpe {num(sv.loc[LO].sharpe_historical)} to {num(sv.loc[LO].sharpe_today_list)}), A by {pct(sv.loc[A].return_difference, False)} and B by only {pct(sv.loc[B].return_difference, False)}. B barely moves because the bias lifts its long and short sides alike. My historical list removes about {pct(removed, False, 0)} of this bias, so what's left can't explain much of B's gap to the academic factor below.</p>
{table(["Strategy", "Sharpe, historical list", "Sharpe, today's list", "Return / yr, historical", "Return / yr, today's", "Difference / yr"], sv_rows)}
<h3>Checking daily</h3>
<p>Before costs, B's Sharpe is about the same whichever way it's checked: {num(fq.loc[B].sharpe_before_costs)} monthly, {num(fq.loc[BD].sharpe_before_costs)} daily and {num(fq.loc[BB].sharpe_before_costs)} daily with the 30% buffer. So checking daily adds no information, only trading. Selling as soon as a stock leaves the top 20% meant {fq.loc[BD].trades_per_year:,.0f} trades a year, with {pct(fq.loc[BD].pct_held_5_days_or_less, False, 0)} of positions held five days or less, and {pct(fq.loc[BD].trading_cost_per_year_size_adj, False)} a year in trading costs per unit of size. The buffer cut that to {pct(fq.loc[BB].trading_cost_per_year_size_adj, False)}, against {pct(fq.loc[B].trading_cost_per_year_size_adj, False)} for checking monthly. A has the same Sharpe whether checked daily or monthly ({num(fq.loc[A].net_sharpe)} and {num(fq.loc[AM].net_sharpe)}).</p>
{table(["Strategy", "Sharpe before costs", "Sharpe after costs", "Trades / yr", "Held ≤ 5 days", "Trading cost / yr"], fq_rows)}

<h2 id="settings">Did I just pick bad settings?</h2>
<p>A fair objection: maybe 50/200-day averages and 12-month momentum are just bad settings. So I tried {len(tg) - 2} alternatives: 20/100 and 100/250-day averages for A, and 6, 9 and 12-month lookbacks with top and bottom 10%, 20% and 30% for B. Before running them I wrote down and committed a rule: a new setting only replaces the textbook one if it makes money in both 2010–2017 and 2018–2021, beats the textbook setting in both periods, and a neighboring setting does too. The commit predates the results.</p>
{figure("tuning_b_dev", "Strategy B's Sharpe ratio after costs for every combination of lookback and cut-off, in each period. The textbook setting is outlined.", "Heatmaps of Strategy B's Sharpe ratio across nine settings in two periods")}
<p>{"All nine versions of B lost money in both periods. " if b_all_negative else ""}The 30% cut-off, which the academic momentum factor uses, was no better, so the size of the tails doesn't explain B's gap to that factor either.</p>
{table(["Strategy A averages", "Sharpe 2010–2017", "Sharpe 2018–2021", "Sharpe 2010–2021", "t-stat 2010–2021"], a_rows)}
<p>For A, 100/250-day averages came closest: better than the textbook setting in both periods, but a Sharpe of {num(near.sharpe_2, 3)} in 2018–2021 misses the "makes money in both periods" rule by a hair, so A stays at 50/200. No setting of either strategy reaches a t-stat of 2 in any period (the highest is {num(max_t)}), and the gaps between settings are smaller than the noise in a Sharpe ratio over spans this short. The final test uses the textbook settings.</p>

<h2 id="final">The final test, {fy0}–{fy1}</h2>
<p>With every setting locked, I ran each strategy once on January {fy0} to November {fy1}. Nothing was changed afterwards.</p>
{table(["Strategy", "Sharpe", "t-stat", "Likely luck?", "Alpha / yr", "Beta", "Return / yr", "Max drawdown"], final_rows)}
<p class="small">After costs. Treasury bills paid about {rf_final} a year in this period, so a return below that gives a negative Sharpe ratio.</p>
<p>B did better than in the development period. Its ranking pointed the right way: the strongest fifth of stocks earned {pct(sBf.q5_avg_next_month, digits=2)} the next month against {pct(sBf.q1_avg_next_month, digits=2)} for the weakest, and the information coefficient averaged {num(sBf.mean_ic, 3)}, positive in {pct(sBf.pct_months_ic_positive, False, 0)} of months. Before costs, B beat {pct(1 - rbf.loc[B].share_random_at_least_as_good, False, 0)} of its random-pick versions. After costs it returned {pct(sf.loc[B].annual_return)} a year, a little more than Treasury bills paid, and its t-stat of {num(sf.loc[B].t_stat)} is far from reliable.</p>
{figure(f"quintiles_final", f"Average next-month return by signal group, {fy0}–{fy1}.", "Next-month return by signal quintile in the final test")}
<p>A lost ground. Trends didn't last in a market that fell in 2022 and then rallied, and A returned {pct(sf.loc[A].annual_return)} a year, less than Treasury bills. Over five years even SPY's t-stat is only {num(sf.loc[SPY].t_stat)}, so no strategy can be judged on this window alone.</p>
{table(["Strategy", f"Sharpe {y0}–{y1}", f"Sharpe {fy0}–{fy1}", f"Sharpe {y0}–{fy1}", f"t-stat {y0}–{fy1}", f"Return / yr {y0}–{fy1}"], dvf_rows)}
<p>Put together, {int(fy1) - int(y0) + 1} years of data say the same thing as the development period: no reliable edge after costs. The final test adds one detail. Momentum seems to come and go with the market: it was dead in {y0}–{y1} and mildly alive in {fy0}–{fy1}.</p>

<h2 id="check">Checking the engine against the academic version</h2>
<p>A weak result is only interesting if the code is right, so I compared B with the <a href="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/data_library.html">Ken French momentum factor</a> (UMD), the standard academic version built from all US stocks. At the same size and before costs, the two move together: correlation {umd["Correlation, daily"]} daily and {umd["Correlation, monthly"]} monthly, same direction in {umd["Months moving in the same direction"]} of months.</p>
{figure(f"umd_vs_b_{period}", "Growth of $1 before costs. B is scaled to 100% long and 100% short, like UMD.", "Strategy B vs the Ken French momentum factor")}
<p>B still earned less: {um["B average return / yr (before costs, UMD's size)"]} a year against UMD's {um["UMD average return / yr (before costs)"]}. UMD itself earned little in these years, so momentum was weak even across all US stocks. My best explanations for the rest of the gap: UMD covers all US stocks and half of it comes from small companies, where momentum is known to be stronger; B picks more extreme stocks (top and bottom 20% vs. 30%); and the bankrupt companies missing from my data are probably ones B would have shorted. The survivorship test above suggests the missing companies explain little of it. And the settings grid above shows that 30% tails don't help. In the final test the two lined up even more closely: correlation {umdf["Correlation, daily"]} daily, and almost the same return before costs ({umdf["B average return / yr (before costs, UMD's size)"]} a year for B against {umdf["UMD average return / yr (before costs)"]} for UMD).</p>

<h2 id="audit">Auditing the code</h2>
<p>After finishing, I audited every step with separately written code: I re-derived B's picks for every month, A's monthly resets and daily flips, the daily accounting, the costs and every headline number. It found no look-ahead and no accounting errors, and one bug in a side version: the daily-with-buffer version of B was selling stocks that were still inside its 30% band at each monthly reset. I fixed that, stopped the ranking check from using one price just outside each period, and reran every period, including the final test, as my plan requires when a bug turns up. Strategy A, Strategy B and the conclusions didn't change. Every finding is in the <a href="https://github.com/hzhong26/momentum-trading/blob/main/research_log.md">research log</a>.</p>

<h2 id="limits">Limitations</h2>
<ul>
<li>{dq["  with no Yahoo data (bought out / bankrupt / renamed)"]} former index members have no price data. The leftover bias is about {pct(hist.gap_vs_rsp_per_year, False)} a year in equal-weight returns, mostly before 2018.</li>
<li>Borrow costs are an assumption (1% a year for every stock), not observed rates.</li>
<li>Sector labels are Yahoo's current labels, applied to the whole period. A few companies changed sector over time.</li>
<li>One universe, a 12-year development period and a 5-year final test. Neither window can separate strategies whose Sharpe ratios differ by a few tenths.</li>
<li>Yahoo's data has errors. I found and fixed the ones above; others may remain.</li>
</ul>

<h2 id="next">What I'd try next</h2>
<p>Price data that includes delisted companies (Norgate, for example) would close the remaining survivorship gap. Testing mid and small caps would check momentum where it's known to be stronger, with higher trading costs to match. And since A's only useful part was market timing, a simple trend rule on SPY itself would capture that more cheaply than trading 500 stocks.</p>

<h2 id="run">Reproduce</h2>
<p>The code, tables and charts are on <a href="https://github.com/hzhong26/momentum-trading">GitHub</a>.</p>
<pre><code>git clone https://github.com/hzhong26/momentum-trading.git &amp;&amp; cd momentum-trading
python3 -m venv .venv &amp;&amp; source .venv/bin/activate
pip install -r requirements.txt &amp;&amp; pip install -e .
python scripts/get_data.py       # downloads once (about 15 minutes)
python scripts/build_data.py     # cleans the data, runs the data checks
python scripts/make_results.py   # tables and charts for 2010–2021
python scripts/make_checks.py    # the extra checks (about 4 minutes)
python scripts/make_tuning.py    # the settings grid (about 20 seconds)
python scripts/make_results.py --config config/final.yaml   # the final test (run once)
python scripts/make_checks.py --config config/final.yaml
python scripts/make_comparison.py   # development vs. final test
pytest                           # {len(list((PROJECT_ROOT / "tests").glob("test_*.py")))} test files, including the look-ahead tests</code></pre>
</main>
<footer><div class="wrap">Every number on this page is generated from the project's results files. Data: Yahoo Finance, fja05680/sp500, Ken French Data Library, FRED.</div></footer>
"""
    page = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>S&amp;P 500 Momentum Study</title><style>{CSS}</style></head><body>{body}</body></html>")
    assert "—" not in page, "em dash in the page"
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "figures").mkdir(exist_ok=True)
    for png in FIGS.glob("*.png"):
        shutil.copy(png, OUT / "figures" / png.name)
    (OUT / "index.html").write_text(page, encoding="utf-8")
    print(f"wrote {OUT / 'index.html'} ({len(page):,} bytes) and {len(list((OUT / 'figures').glob('*.png')))} charts")


if __name__ == "__main__":
    main()
