"""Former index members Yahoo has no prices for, filled in from Alpaca (2016 on).

Tested as a sensitivity check in EXP-023 and part of the main data build since EXP-024
(scripts/build_data.py). Which tickers are filled depends only on index membership, never on
how a stock did, so the fill can't select winners or losers. Renames and share classes for the
filled tickers live in config/ticker_renames.csv and config/share_classes.csv like any other.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from momentum import data
from momentum.config import CONFIG_DIR


@dataclass
class Fill:
    panels: dict[str, pd.DataFrame]  # adj_close, close (raw), volume, open (raw) for the filled tickers
    last_trade: pd.Series            # filled ticker -> last day with a price
    delisted: pd.Series              # the ones whose prices end before the data does (bought out or failed)
    missing: list[str]               # the filled tickers
    segments: pd.DataFrame
    quality: dict


def build_segments(mem: pd.DataFrame, missing: list[str], final_end) -> pd.DataFrame:
    """What to download for each missing ticker: from Alpaca's first day to 45 days after it left the index."""
    final_end = pd.Timestamp(final_end)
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


def fill(mem: pd.DataFrame, yahoo_tickers, calendar: pd.DatetimeIndex, final_end, refresh: bool = False) -> Fill:
    """Alpaca prices for every member from 2016 on that has no Yahoo prices, cleaned by build_price_panels."""
    have = set(yahoo_tickers)
    missing = [t for t in mem.columns if t not in have and mem.loc[str(data.ALPACA_FIRST_DAY):, t].any()]
    segs = build_segments(mem, missing, final_end)
    path = data.fetch_alpaca_prices(segs, refresh=refresh)
    panels, quality = data.build_price_panels([path], calendar)
    panels = {k: v.reindex(columns=missing) for k, v in panels.items()}
    last = panels["adj_close"].apply(pd.Series.last_valid_index)
    delisted = last[last < calendar[-1]].dropna()
    return Fill(panels, last, delisted, missing, segs, quality)
