"""No look-ahead: every decision on day t must be computable from F_t alone.

The core check is the future-scramble test. Replace everything after day T (prices and
index membership) with random values. If any decision or return up to day T changes, the
code used information from after T. A deliberately cheating strategy must fail the test,
which shows the test can catch a leak.
"""

import numpy as np
import pandas as pd
import pytest
from conftest import flat_rf, random_market

from momentum import data
from momentum.backtest import Costs, run_backtest
from momentum.market import MarketData
from momentum.portfolio import (CrossSectionalMomentum, Orders, RandomMomentum, RandomTrend, Strategy,
                                TrendFollowing)

STRATEGIES = {
    "A daily": lambda: TrendFollowing(50, 200, check="daily"),
    "A monthly": lambda: TrendFollowing(50, 200, check="monthly"),
    "B monthly": lambda: CrossSectionalMomentum(min_per_side=5),
    "B daily buffer": lambda: CrossSectionalMomentum(exit=0.3, check="daily", min_per_side=5),
    "B long only": lambda: CrossSectionalMomentum(long_only=True, min_per_side=5),
    "B sector-aware": lambda: CrossSectionalMomentum(sector_aware=True, min_per_side=5),
    "A random": lambda: RandomTrend(seed=11),
    "B random": lambda: RandomMomentum(min_per_side=5, seed=11),
}


def scramble_after(px: pd.DataFrame, mem: pd.DataFrame, t: int, seed: int = 1):
    """Copies of prices and membership with every row after day t replaced by random values."""
    rng = np.random.default_rng(seed)
    px2, mem2 = px.copy(), mem.copy()
    shape = px2.iloc[t + 1:].shape
    px2.iloc[t + 1:] = np.where(rng.random(shape) < 0.05, np.nan, rng.lognormal(4, 1, shape))
    mem2.iloc[t + 1:] = rng.random(shape) < 0.5
    return px2, mem2


def decisions_up_to(result, t_date):
    return [(d, o.targets, o.replace_all) for d, o in result.decisions if d <= t_date]


def run(market, strategy, start, end):
    return run_backtest(market, strategy, start, end, flat_rf(market, 0.0001), Costs(10, 0.01), record_decisions=True)


def changed_before(make_strategy, px, mem, t, start_i, end_i, min_history=252):
    """True if scrambling the data after day t changes any decision or return up to day t."""
    sectors = pd.Series([["Tech", "Energy", "Health"][k % 3] for k in range(px.shape[1])], index=px.columns)
    real = MarketData(px, mem, min_history=min_history, sectors=sectors)
    fake = MarketData(*scramble_after(px, mem, t), min_history=min_history, sectors=sectors)
    s, e, td = px.index[start_i], px.index[end_i], px.index[t]
    a, b = run(real, make_strategy(real), s, e), run(fake, make_strategy(fake), s, e)
    # The test only means something if trading happened before t and the scramble bit after t.
    assert sum(len(o.targets) for _, o in a.decisions if _ <= td) > 0, "no decisions before t"
    assert not np.array_equal(a.returns.loc[td:].iloc[2:].to_numpy(), b.returns.loc[td:].iloc[2:].to_numpy()), \
        "scrambling had no effect after t"
    same_decisions = decisions_up_to(a, td) == decisions_up_to(b, td)
    same_returns = np.array_equal(a.returns.loc[:td].to_numpy(), b.returns.loc[:td].to_numpy())
    return not (same_decisions and same_returns)


# ---------------------------------------------------------------- the gate itself

def test_view_contains_nothing_after_day_t():
    px, mem = random_market()
    m = MarketData(px, mem)
    v = m.view(400)
    assert v.t == px.index[400] and v.dates[-1] == px.index[400]
    assert (v.dates <= v.t).all()
    np.testing.assert_array_equal(v.prices, px.iloc[400 - len(v.dates) + 1 : 401].to_numpy())


def test_view_is_a_read_only_copy():
    px, mem = random_market()
    m = MarketData(px, mem)
    v = m.view(400)
    assert not np.shares_memory(v.prices, m._px)
    with pytest.raises(ValueError):
        v.prices[-1, 0] = 1.0
    with pytest.raises(ValueError):
        v.member[0] = False


# ---------------------------------------------------------------- future-scramble

@pytest.mark.parametrize("name", STRATEGIES)
def test_scrambling_the_future_changes_nothing_before_it(name):
    px, mem = random_market()
    assert not changed_before(lambda m: STRATEGIES[name](), px, mem, t=480, start_i=300, end_i=560)


class Peek(Strategy):
    """Cheats: buys the 10 stocks that will rise most tomorrow, read from the full data."""

    name = "cheater"

    def __init__(self, market):
        self.market = market

    def decide(self, view, weights):
        i = self.market.index_of(view.t)
        nxt = self.market._px[i + 1] / self.market._px[i] - 1
        best = np.argsort(np.nan_to_num(nxt, nan=-np.inf))[-10:]
        return Orders({int(j): 0.1 for j in best}, replace_all=True)


def test_leak_detector_catches_a_cheating_strategy():
    px, mem = random_market()
    assert changed_before(lambda m: Peek(m), px, mem, t=480, start_i=300, end_i=560)


@pytest.mark.skipif(not (data.PROCESSED_DIR / "membership.parquet").exists(), reason="processed data not built")
@pytest.mark.parametrize("name", ["A daily", "B monthly"])
def test_scramble_on_real_data(name):
    """Same test on the real S&P 500 data, Jan-Aug 2015 with the future scrambled after Apr 30."""
    from momentum.market import load_share_classes, one_class_per_company

    px = data.load_panel("adj_close").loc[:"2015-12-31"]
    mem = one_class_per_company(data.load_panel("membership").reindex(columns=px.columns, fill_value=False),
                                load_share_classes()).loc[:"2015-12-31"]
    t = px.index.get_loc(pd.Timestamp("2015-04-30"))
    s, e = px.index.get_loc(pd.Timestamp("2015-01-02")), px.index.get_loc(pd.Timestamp("2015-08-31"))
    maker = {"A daily": lambda m: TrendFollowing(50, 200, "daily"), "B monthly": lambda m: CrossSectionalMomentum()}[name]
    assert not changed_before(maker, px, mem, t=t, start_i=s, end_i=e)
