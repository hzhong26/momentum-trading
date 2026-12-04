"""Strategy rules: which stocks are picked, at what size, and when they are sold."""

import numpy as np
import pandas as pd
import pytest
from conftest import flat_rf

from momentum.backtest import Costs, run_backtest
from momentum.market import MarketData
from momentum.portfolio import CrossSectionalMomentum, TrendFollowing


def growth_market(growth, n_days=300, end="2021-06-30", member=None, min_history=252, **kw):
    """Stock k grows at a constant daily rate growth[k], so its momentum rank is known."""
    dates = pd.bdate_range(end=end, periods=n_days)
    t = np.arange(n_days)[:, None]
    px = pd.DataFrame(100 * np.exp(np.asarray(growth)[None, :] * t), index=dates,
                      columns=[f"S{k:03d}" for k in range(len(growth))])
    mem = member if member is not None else pd.DataFrame(True, index=dates, columns=px.columns)
    return MarketData(px, mem, min_history=min_history, **kw)


def test_b_picks_top_and_bottom_20_percent_at_equal_size():
    g = np.linspace(-0.002, 0.002, 100)
    m = growth_market(g)
    v = m.view(len(m.dates) - 1)
    assert v.is_month_end
    o = CrossSectionalMomentum().decide(v, np.zeros(100))
    assert o.replace_all
    longs = sorted(j for j, w in o.targets.items() if w > 0)
    shorts = sorted(j for j, w in o.targets.items() if w < 0)
    assert longs == list(range(80, 100)) and shorts == list(range(0, 20))
    assert all(o.targets[j] == pytest.approx(0.5 / 20) for j in longs)
    assert all(o.targets[j] == pytest.approx(-0.5 / 20) for j in shorts)
    assert sum(o.targets.values()) == pytest.approx(0.0)  # net zero, gross 100%


def test_b_long_only_puts_100_percent_in_the_top_tail():
    m = growth_market(np.linspace(-0.002, 0.002, 100))
    o = CrossSectionalMomentum(long_only=True).decide(m.view(len(m.dates) - 1), np.zeros(100))
    assert sorted(o.targets) == list(range(80, 100))
    assert sum(o.targets.values()) == pytest.approx(1.0)


def test_b_holds_cash_with_too_few_stocks():
    m = growth_market(np.linspace(-0.002, 0.002, 50))  # 20% of 50 = 10 < 20 per side
    o = CrossSectionalMomentum().decide(m.view(len(m.dates) - 1), np.zeros(50))
    assert o.replace_all and o.targets == {}


def test_b_ties_are_broken_by_ticker_order():
    m = growth_market(np.zeros(100))  # every stock has the same momentum
    o = CrossSectionalMomentum().decide(m.view(len(m.dates) - 1), np.zeros(100))
    assert sorted(j for j, w in o.targets.items() if w > 0) == list(range(80, 100))


def test_b_daily_buffer_keeps_winners_until_they_leave_the_top_30_percent():
    m = growth_market(np.linspace(-0.002, 0.002, 100), end="2021-06-29")  # not a month-end
    v = m.view(len(m.dates) - 1)
    assert not v.is_month_end
    w = np.zeros(100)
    w[75] = 0.025   # rank 76 of 100: inside the top 30% -> keep
    w[60] = 0.025   # rank 61: outside the top 30% -> sell
    w[95] = 0.025   # already held in the top 20% -> no new order
    o = CrossSectionalMomentum(exit=0.3, check="daily").decide(v, w)
    assert 75 not in o.targets and 95 not in o.targets
    assert o.targets[60] == 0.0
    new_longs = sorted(j for j, x in o.targets.items() if x > 0)
    assert new_longs == [j for j in range(80, 100) if j != 95]


def test_a_month_end_reset_is_long_uptrends_short_downtrends_net_floats():
    g = np.array([0.001] * 7 + [-0.001] * 3)  # 7 rising, 3 falling
    m = growth_market(g)
    o = TrendFollowing().decide(m.view(len(m.dates) - 1), np.zeros(10))
    w = np.array([o.targets[j] for j in range(10)])
    assert np.allclose(w[:7], 0.1) and np.allclose(w[7:], -0.1)
    assert w.sum() == pytest.approx(0.4)          # net = (7 - 3) / 10
    assert np.abs(w).sum() == pytest.approx(1.0)  # gross 100%


def test_a_flips_a_stock_whose_trend_reversed_at_the_same_size():
    m = growth_market(np.array([0.001, -0.001]), end="2021-06-29", min_history=200)
    w = np.array([0.5, 0.5])  # holding both long; the second is now in a downtrend
    o = TrendFollowing(check="daily").decide(m.view(len(m.dates) - 1), w)
    assert o.targets == {1: -0.5}


def test_stock_that_leaves_the_index_is_sold_next_day():
    dates = pd.bdate_range(end="2021-06-29", periods=300)
    mem = pd.DataFrame(True, index=dates, columns=["S000", "S001"])
    mem.iloc[-3:, 1] = False  # S001 leaves the index three days before the end
    m = growth_market(np.array([0.001, 0.001]), end="2021-06-29", member=mem, min_history=200)
    res = run_backtest(m, TrendFollowing(check="monthly"), dates[-30], dates[-1], flat_rf(m), Costs(0, 0),
                       record_weights=True)
    w = res.weights["S001"]
    assert w.loc[dates[-4]] > 0       # still held while in the index
    assert w.loc[dates[-3]] > 0       # left today: decision tonight...
    assert w.loc[dates[-2]] == 0      # ...sold at the next close


def test_only_one_share_class_per_company_is_eligible():
    dates = pd.bdate_range(end="2021-06-30", periods=300)
    px = pd.DataFrame(100.0, index=dates, columns=["GOOG", "GOOGL", "X"])
    mem = pd.DataFrame(True, index=dates, columns=px.columns)
    classes = pd.DataFrame({"keep": ["GOOGL"], "drop": ["GOOG"], "reason": ["same company"]})
    v = MarketData(px, mem, share_classes=classes).view(299)
    assert v.eligible.tolist() == [False, True, True]


def test_equal_weight_universe_holds_every_eligible_stock_equally():
    from momentum.portfolio import EqualWeightUniverse

    m = growth_market(np.linspace(-0.001, 0.001, 40))
    o = EqualWeightUniverse().decide(m.view(len(m.dates) - 1), np.zeros(40))
    assert o.replace_all and len(o.targets) == 40
    assert all(w == pytest.approx(1 / 40) for w in o.targets.values())


def test_sector_aware_b_takes_the_tails_of_each_sector():
    from momentum.portfolio import CrossSectionalMomentum

    g = np.linspace(-0.002, 0.002, 40)
    sectors = pd.Series(["Tech"] * 20 + ["Energy"] * 20, index=[f"S{k:03d}" for k in range(40)])
    m = growth_market(g, sectors=sectors)
    o = CrossSectionalMomentum(sector_aware=True, min_per_side=2).decide(m.view(len(m.dates) - 1), np.zeros(40))
    longs = sorted(j for j, w in o.targets.items() if w > 0)
    shorts = sorted(j for j, w in o.targets.items() if w < 0)
    assert longs == [16, 17, 18, 19, 36, 37, 38, 39]   # top 20% of each sector
    assert shorts == [0, 1, 2, 3, 20, 21, 22, 23]      # bottom 20% of each sector
    assert sum(o.targets.values()) == pytest.approx(0.0)


def test_random_b_holds_as_many_random_longs_and_shorts_as_b():
    from momentum.portfolio import RandomMomentum

    m = growth_market(np.linspace(-0.002, 0.002, 100))
    o = RandomMomentum(seed=7).decide(m.view(len(m.dates) - 1), np.zeros(100))
    longs = {j for j, w in o.targets.items() if w > 0}
    shorts = {j for j, w in o.targets.items() if w < 0}
    assert len(longs) == len(shorts) == 20 and not longs & shorts
    assert longs != set(range(80, 100))  # not the real top 20% (random)


def test_random_a_matches_a_up_and_down_counts_with_random_stocks():
    from momentum.portfolio import RandomTrend

    g = np.array([0.001] * 7 + [-0.001] * 3)
    m = growth_market(g)
    v = m.view(len(m.dates) - 1)
    real = TrendFollowing().decide(v, np.zeros(10)).targets
    rand = RandomTrend(seed=3).decide(v, np.zeros(10)).targets
    assert sum(w > 0 for w in rand.values()) == sum(w > 0 for w in real.values()) == 7
    assert sum(rand.values()) == pytest.approx(sum(real.values()))  # same net exposure


def test_random_a_flips_as_many_stocks_as_a_on_a_normal_day():
    from momentum.portfolio import RandomTrend

    m = growth_market(np.array([0.001, -0.001, 0.001, 0.001]), end="2021-06-29", min_history=200)
    v = m.view(len(m.dates) - 1)
    w = np.array([0.25, 0.25, -0.25, 0.25])  # A would want 3 up (stocks 0, 2, 3), random holds 3 up already
    assert RandomTrend(seed=1).decide(v, w) is None
    w2 = np.array([0.25, -0.25, -0.25, -0.25])  # holds 1 up, A has 3 up -> flip 2 random shorts to long
    o = RandomTrend(seed=1).decide(v, w2)
    assert len(o.targets) == 2 and all(t == 0.25 for t in o.targets.values())


def test_buffer_reset_keeps_stocks_still_inside_the_30_percent_band():
    m = growth_market(np.linspace(-0.002, 0.002, 100))  # month-end
    v = m.view(len(m.dates) - 1)
    w = np.zeros(100)
    w[75], w[22] = 0.005, -0.005    # rank 76 (inside top 30%) held long; rank 23 (inside bottom 30%) held short
    w[60] = 0.005                   # rank 61: outside the band -> dropped
    o = CrossSectionalMomentum(exit=0.3, check="daily").decide(v, w)
    longs = sorted(j for j, x in o.targets.items() if x > 0)
    shorts = sorted(j for j, x in o.targets.items() if x < 0)
    assert longs == [75] + list(range(80, 100)) and 60 not in o.targets
    assert shorts == list(range(0, 20)) + [22]
    assert sum(x for x in o.targets.values() if x > 0) == pytest.approx(0.5)
    assert sum(x for x in o.targets.values() if x < 0) == pytest.approx(-0.5)
    # the monthly version (no buffer) still resets to exactly the 20% tails
    o2 = CrossSectionalMomentum().decide(v, w)
    assert sorted(j for j, x in o2.targets.items() if x > 0) == list(range(80, 100))
