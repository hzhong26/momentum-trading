"""Former index members Yahoo has no prices for, filled in from Alpaca (2016 on). EXP-023.

Used only by the survivorship sensitivity check (scripts/make_survivorship_fill.py) and its tests:
the published results use Yahoo alone. Which tickers are filled depends only on index
membership, never on how a stock did, so the fill can't select winners or losers.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from momentum import data
from momentum.config import CONFIG_DIR
from momentum.market import MarketData, load_share_classes

# Same company under a new ticker, neither on Yahoo: one continuous history, as config/ticker_renames.csv does
RENAMES = {"COG": "CTRA", "CDAY": "DAY", "DISCA": "WBD"}  # Cabot -> Coterra, Ceridian -> Dayforce, Discovery -> WBD
# One share class per company, as config/share_classes.csv does for the Yahoo tickers
EXTRA_SHARE_CLASSES = pd.DataFrame([{"keep": "WBD", "drop": "DISCK", "reason": "Discovery: class A (now WBD) in the index longer"}])


@dataclass
class Filled:
    adj_close: pd.DataFrame     # Yahoo's panel plus the filled tickers
    membership: pd.DataFrame    # with RENAMES applied
    delisted: pd.Series         # filled ticker -> last trading day, for every one whose prices end before the data does
    missing: list[str]          # the filled tickers
    segments: pd.DataFrame
    quality: dict


def build_segments(mem: pd.DataFrame, missing: list[str], final_end: pd.Timestamp) -> pd.DataFrame:
    """What to download for each missing ticker: from Alpaca's first day to 45 days after it left the index."""
    overrides = pd.read_csv(CONFIG_DIR / "alpaca_symbols.csv")
    rows = []
    for t in missing:
        if t in set(overrides["ticker"]):
            rows += overrides[overrides["ticker"] == t].drop(columns="note").to_dict("records")
            continue
        days = mem.index[mem[t]]
        rows.append({"ticker": t, "symbol": t, "start": str(data.ALPACA_FIRST_DAY),
                     "end": str(min(days[-1] + pd.Timedelta(days=45), final_end).date()), "asof": str(days[-1].date())})
    segs = pd.DataFrame(rows)
    for c in ("start", "end", "asof"):
        segs[c] = pd.to_datetime(segs[c]).dt.date
    return segs


def build(final_end, refresh: bool = False) -> Filled:
    """Yahoo's prices plus Alpaca's for the missing tickers, cleaned with build_price_panels' checks."""
    final_end = pd.Timestamp(final_end)
    adj = data.load_panel("adj_close")
    mem = data.load_panel("membership").astype(bool)
    for old, new in RENAMES.items():
        mem[new] |= mem[old]
        mem[old] = False
    missing = [t for t in mem.columns if t not in adj.columns and mem.loc[str(data.ALPACA_FIRST_DAY):, t].any()]
    segs = build_segments(mem, missing, final_end)
    path = data.fetch_alpaca_prices(segs, refresh=refresh)
    panels, quality = data.build_price_panels([path], adj.index)
    alp = panels["adj_close"].reindex(columns=missing)
    last = alp.apply(pd.Series.last_valid_index).dropna()
    delisted = last[last < adj.index[-1]]
    filled = pd.concat([adj, alp], axis=1).sort_index(axis=1)
    return Filled(filled, mem, delisted, missing, segs, quality)


def market(f: Filled, min_history: int = 252) -> MarketData:
    sectors = pd.read_parquet(data.PROCESSED_DIR / "sectors.parquet").set_index("ticker")["sector"]
    return MarketData(f.adj_close, f.membership, min_history, sectors=sectors,
                      share_classes=pd.concat([load_share_classes(), EXTRA_SHARE_CLASSES]), delisted=f.delisted)
