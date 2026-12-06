"""The information gate: what is known at the close of each trading day.

In probability terms, F_t is the information set at the close of day t. A backtest has no
look-ahead if every trading decision made on day t can be computed from F_t alone, i.e. the
decision is F_t-measurable.

This module is the only route from the data to a strategy. `MarketData.view(i)` returns a
`MarketView` that holds *copies* of the data up to and including day i, made read-only.
Data after day i is not hidden from the strategy: it is not in the object at all.

What a view contains (all known at the close of day t):
  - prices for the last MAX_LOOKBACK trading days up to t (missing prices stay NaN)
  - index membership on day t (one share class per company)
  - how many prices each stock has up to t (for the history requirement)
  - whether t is the last trading day of its month. The exchange calendar is published
    in advance, so this is known on day t.
  - sector labels. These are today's labels, not point-in-time; they are only used for
    the sector analysis, and that limitation is stated in the README.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from momentum.config import CONFIG_DIR

MAX_LOOKBACK = 300  # trading days of price history a view carries (12-1 momentum needs 253)


def load_share_classes(path: Path = CONFIG_DIR / "share_classes.csv") -> pd.DataFrame:
    return pd.read_csv(path)


def one_class_per_company(membership: pd.DataFrame, share_classes: pd.DataFrame) -> pd.DataFrame:
    """Drop the second share class of a company on days its main class is a member."""
    mem = membership.copy()
    for r in share_classes.itertuples():
        if r.keep in mem.columns and r.drop in mem.columns:
            mem[r.drop] &= ~mem[r.keep]
    return mem


@dataclass(frozen=True)
class MarketView:
    """F_t: everything a strategy may use when deciding at the close of day t."""

    t: pd.Timestamp
    dates: pd.DatetimeIndex       # trading days in the price window, the last one is t
    tickers: pd.Index
    prices: np.ndarray            # (window, n_tickers) adjusted closes up to t; read-only copy
    member: np.ndarray            # index membership on day t
    history: np.ndarray           # number of prices each stock has up to and including t
    min_history: int
    is_month_end: bool            # t is the last trading day of its month
    sectors: np.ndarray | None    # sector label per ticker (today's labels)

    @property
    def has_price(self) -> np.ndarray:
        """Stocks with a price today (can be traded tomorrow)."""
        return ~np.isnan(self.prices[-1])

    @property
    def eligible(self) -> np.ndarray:
        """Stocks a strategy may pick today: member, priced today, enough price history."""
        return self.member & self.has_price & (self.history >= self.min_history)

    def window(self, n: int) -> np.ndarray:
        """The last n rows of prices (n <= MAX_LOOKBACK)."""
        if n > len(self.dates):
            raise ValueError(f"view holds {len(self.dates)} days of prices, {n} requested")
        return self.prices[-n:]

    def price_lag(self, lag: int) -> np.ndarray:
        """Each stock's last available price on or before `lag` trading days ago.

        lag=0 is today. Uses only past prices: a missing price is filled from earlier days.
        """
        if lag + 1 > len(self.dates):
            raise ValueError(f"view holds {len(self.dates)} days of prices, lag {lag} requested")
        upto = self.prices[: len(self.dates) - lag]
        valid = ~np.isnan(upto)
        last_row = np.where(valid.any(axis=0), upto.shape[0] - 1 - np.argmax(valid[::-1], axis=0), -1)
        out = np.full(upto.shape[1], np.nan)
        ok = last_row >= 0
        out[ok] = upto[last_row[ok], np.flatnonzero(ok)]
        return out


class MarketData:
    """All prices and membership. Strategies never see this object, only views of it."""

    def __init__(
        self,
        adj_close: pd.DataFrame,
        membership: pd.DataFrame,
        min_history: int = 252,
        sectors: pd.Series | None = None,
        share_classes: pd.DataFrame | None = None,
        adj_open: pd.DataFrame | None = None,
        delisted: pd.Series | None = None,
    ):
        tickers = adj_close.columns
        mem = membership.reindex(index=adj_close.index, columns=tickers, fill_value=False).astype(bool)
        if share_classes is not None:
            mem = one_class_per_company(mem, share_classes)
        self.dates = adj_close.index
        self.tickers = tickers
        self.min_history = min_history
        self._px = adj_close.to_numpy(dtype=float)
        self._member = mem.to_numpy(dtype=bool)
        self._history = np.cumsum(~np.isnan(self._px), axis=0)  # counts only past and present
        # Last trading day of each month. The exchange calendar is published in advance, so on
        # day t it is known whether t+1 falls in a new month. For the final day of the data,
        # use the business-day calendar instead of assuming it ends a month.
        months = self.dates.to_period("M")
        last = self.dates[-1]
        self._month_end = np.append(months[1:] != months[:-1], (last + pd.offsets.BDay(1)).month != last.month)
        self._sectors = None if sectors is None else sectors.reindex(tickers).to_numpy(dtype=object)
        # Opening prices are never put in a view: a decision at day t's close can't know day
        # t+1's open. The engine uses them only to fill orders when asked to (fill="open").
        self._open = None if adj_open is None else adj_open.reindex(index=self.dates, columns=tickers).to_numpy(dtype=float)
        # Delisting events (ticker -> last trading day), e.g. a buyout. Public on the day after that last
        # trade, like an exchange notice; the engine then pays a held position out at its last price.
        # Without this a held stock that stops trading stays in the portfolio forever at 0%.
        self._last_trade = np.full(len(tickers), len(self.dates), dtype=int)
        if delisted is not None:
            d = delisted.reindex(tickers).dropna()
            self._last_trade[tickers.get_indexer(d.index)] = self.dates.searchsorted(pd.DatetimeIndex(d.to_numpy()), side="right") - 1

    @classmethod
    def from_processed(cls, cfg: dict, adj_open: pd.DataFrame | None = None, yahoo_only: bool = False) -> "MarketData":
        """The processed data: Yahoo prices plus Alpaca's for delisted members from 2016 on (EXP-024).

        yahoo_only=True leaves the Alpaca-filled tickers out, as every result before EXP-024 did.
        """
        from momentum import data

        sectors = pd.read_parquet(data.PROCESSED_DIR / "sectors.parquet").set_index("ticker")["sector"]
        adj = data.load_panel("adj_close")
        filled = data.load_panel("alpaca_filled") if (data.PROCESSED_DIR / "alpaca_filled.parquet").exists() else None
        delisted = None
        if filled is not None:
            if yahoo_only:
                adj = adj.drop(columns=filled.index)
            else:
                delisted = filled.loc[filled["delisted"], "last_trade"]
        if adj_open is None and (data.PROCESSED_DIR / "adj_open.parquet").exists():
            adj_open = data.load_panel("adj_open")
        return cls(
            adj_close=adj,
            membership=data.load_panel("membership"),
            min_history=cfg["universe"]["min_history_days"],
            sectors=sectors,
            share_classes=load_share_classes(),
            adj_open=adj_open,
            delisted=delisted,
        )

    def index_of(self, date) -> int:
        return int(self.dates.get_loc(pd.Timestamp(date)))

    def view(self, i: int) -> MarketView:
        """F_t for day i: read-only copies of the data up to and including day i."""
        lo = max(0, i - MAX_LOOKBACK + 1)
        prices = self._px[lo : i + 1].copy()
        member = self._member[i].copy()
        history = self._history[i].copy()
        for arr in (prices, member, history):
            arr.flags.writeable = False
        return MarketView(
            t=self.dates[i],
            dates=self.dates[lo : i + 1],
            tickers=self.tickers,
            prices=prices,
            member=member,
            history=history,
            min_history=self.min_history,
            is_month_end=bool(self._month_end[i]),
            sectors=self._sectors,
        )

    # --- for the engine only (valuation uses realised prices, never for decisions) ---

    def valuation_prices(self) -> np.ndarray:
        """Prices carried forward over gaps, used only to value positions (0% return on a halt)."""
        return pd.DataFrame(self._px).ffill().to_numpy()

    def tradable(self) -> np.ndarray:
        """True where a stock has a real price that day (orders can only fill then)."""
        return ~np.isnan(self._px)

    def last_trade_days(self) -> np.ndarray:
        """Index of each stock's last trading day if it was delisted, else len(dates) (never)."""
        return self._last_trade

    def open_prices(self) -> np.ndarray:
        """Adjusted opening prices (NaN where missing), for filling orders at the open."""
        if self._open is None:
            raise ValueError("no opening prices loaded: rebuild the data (scripts/build_data.py) or pass adj_open")
        return self._open
