"""Shared helpers: small made-up markets for engine and look-ahead tests."""

import numpy as np
import pandas as pd

from momentum.market import MarketData
from momentum.portfolio import Orders, Strategy


def make_market(prices: dict, start="2020-01-01", member=None, min_history=1, **kw) -> MarketData:
    n = len(next(iter(prices.values())))
    df = pd.DataFrame(prices, index=pd.bdate_range(start, periods=n), dtype=float)
    mem = member if member is not None else pd.DataFrame(True, index=df.index, columns=df.columns)
    return MarketData(df, mem, min_history=min_history, **kw)


def random_market(n_stocks=80, n_days=620, seed=0):
    """Random-walk prices with different drifts, a few gaps, and index joiners/leavers."""
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2015-01-01", periods=n_days)
    drift = rng.normal(0.0003, 0.0006, n_stocks)
    rets = rng.normal(drift, 0.02, (n_days, n_stocks))
    px = pd.DataFrame(100 * np.exp(np.cumsum(rets, axis=0)), index=dates, columns=[f"S{k:02d}" for k in range(n_stocks)])
    px.iloc[rng.integers(0, n_days, 30), rng.integers(0, n_stocks, 30)] = np.nan  # occasional missing prices
    mem = pd.DataFrame(True, index=dates, columns=px.columns)
    for k in rng.choice(n_stocks, 12, replace=False):  # some stocks leave or join the index
        cut = rng.integers(300, n_days)
        if rng.random() < 0.5:
            mem.iloc[cut:, k] = False
        else:
            mem.iloc[:cut, k] = False
    return px, mem


class Fixed(Strategy):
    """Places given orders on given day numbers; otherwise does nothing."""

    name = "fixed"

    def __init__(self, market: MarketData, plan: dict[int, Orders]):
        self.market, self.plan = market, plan

    def decide(self, view, weights):
        return self.plan.get(self.market.index_of(view.t))


def flat_rf(market: MarketData, daily: float = 0.0) -> pd.Series:
    return pd.Series(daily, index=market.dates)
