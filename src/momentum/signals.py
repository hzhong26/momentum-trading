"""Signals. Every function takes a MarketView (F_t) and nothing else, so a signal on day t
can only be computed from information known at the close of day t."""

from __future__ import annotations

import numpy as np

from momentum.market import MarketView

MIN_COVERAGE = 0.9  # a moving average needs prices on at least 90% of its days (allows short halts)


def _moving_average(prices: np.ndarray) -> np.ndarray:
    valid = ~np.isnan(prices)
    count = valid.sum(axis=0)
    total = np.where(valid, prices, 0.0).sum(axis=0)
    out = np.full(prices.shape[1], np.nan)
    ok = count >= MIN_COVERAGE * prices.shape[0]
    out[ok] = total[ok] / count[ok]
    return out


def ma_crossover(view: MarketView, short: int = 50, long: int = 200) -> tuple[np.ndarray, np.ndarray]:
    """Strategy A's signal.

    Returns (direction, strength):
      direction = +1 if the short average is above the long average, -1 if below, NaN if unknown
      strength  = short average / long average - 1 (the continuous version, used for the IC)
    """
    w = view.window(long)
    sma_long = _moving_average(w)
    sma_short = _moving_average(w[-short:])
    strength = sma_short / sma_long - 1
    direction = np.where(np.isnan(strength), np.nan, np.where(strength > 0, 1.0, -1.0))
    return direction, strength


def momentum(view: MarketView, lookback: int = 252, skip: int = 21) -> np.ndarray:
    """Strategy B's signal: return from `lookback` days ago to `skip` days ago (12-1 momentum).

    P(t - skip) / P(t - lookback) - 1, using each stock's last available price on or before
    those days.
    """
    return view.price_lag(skip) / view.price_lag(lookback) - 1
