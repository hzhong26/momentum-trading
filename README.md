# Momentum Trading in U.S. Large-Cap Stocks

> **Work in progress.** The research design is in [PLAN.md](PLAN.md) and every experiment is logged in [research_log.md](research_log.md). Results will appear here once the backtests are run.

**Question:** After trading costs, do two classic momentum strategies still make money in S&P 500 stocks? And is the trend-following strategy really picking stocks, or mostly riding the market?

- **Strategy A:** 50/200-day moving-average crossover, checked daily. Each stock is long or short on its own trend.
- **Strategy B:** 12-1 momentum, checked monthly. Long the top 20% and short the bottom 20%.

Built with historical S&P 500 membership to limit survivorship bias. Look-ahead bias is prevented by design: an information gate plus tests. The final 2022–2026 test is run once.

## Setup

Requires Python 3.11+.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
pytest
```
