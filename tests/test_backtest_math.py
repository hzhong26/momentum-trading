"""The engine's arithmetic and timing, checked against hand calculations."""

import numpy as np
import pandas as pd
import pytest
from conftest import Fixed, flat_rf, make_market

from momentum.backtest import Costs, run_backtest
from momentum.portfolio import Orders


def test_hand_calculated_long_short_with_costs_borrow_and_interest():
    # Day 0 decide: long X 60%, short Y 40%. Trades at day 1's close. Day 2: X +10%, Y -5%.
    m = make_market({"X": [100, 100, 110, 110], "Y": [50, 50, 47.5, 47.5]})
    strat = Fixed(m, {0: Orders({0: 0.6, 1: -0.4})})
    rf, fee, cost = 0.0001, 0.0001, 0.001  # per day; borrow 2.52%/yr = 0.01%/day; 10 bps per trade
    res = run_backtest(m, strat, m.dates[1], m.dates[3], flat_rf(m, rf), Costs(10, fee * 252))

    # Day 1: cash earns interest, then the trades fill at day 1's close.
    cash = 1.0 * (1 + rf)
    v = cash
    x, y = 0.6 * v, -0.4 * v
    cash = cash - x - y - cost * (abs(x) + abs(y))
    v1 = cash + x + y
    # Day 2: prices move, interest, borrow fee on the short.
    x, y = x * 1.10, y * 0.95
    cash = cash * (1 + rf) - fee * abs(y)
    v2 = cash + x + y
    # Day 3: no price moves.
    cash = cash * (1 + rf) - fee * abs(y)
    v3 = cash + x + y

    assert res.returns.to_numpy() == pytest.approx([v1 - 1, v2 / v1 - 1, v3 / v2 - 1], abs=1e-12)
    assert res.daily["long"].iloc[0] == pytest.approx(0.6 * 1.0001 / v1)
    assert res.daily["turnover"].iloc[0] == pytest.approx(0.5)  # one-way: half of 100% traded


def test_decision_on_day_t_first_earns_on_day_t_plus_2():
    # Decide at day 3's close to buy X. X jumps 10% on day 4 and 20% on day 5.
    m = make_market({"X": [100, 100, 100, 100, 110, 132, 132]})
    res = run_backtest(m, Fixed(m, {3: Orders({0: 1.0})}), m.dates[1], m.dates[6], flat_rf(m), Costs(0, 0))
    r = res.returns
    assert r.loc[m.dates[4]] == pytest.approx(0.0)   # trade fills at day 4's close: misses the +10%
    assert r.loc[m.dates[5]] == pytest.approx(0.20)  # first return earned on day 5 = t + 2
    assert r.loc[m.dates[6]] == pytest.approx(0.0)


def test_order_waits_while_stock_has_no_price():
    m = make_market({"X": [100, 100, np.nan, np.nan, 120, 120]})
    res = run_backtest(m, Fixed(m, {1: Orders({0: 1.0})}), m.dates[2], m.dates[5], flat_rf(m), Costs(0, 0))
    assert res.daily["long"].loc[m.dates[2]] == 0  # no price on days 2-3: can't buy
    assert res.daily["long"].loc[m.dates[4]] == pytest.approx(1.0)  # fills at day 4's price
    assert res.returns.loc[m.dates[5]] == pytest.approx(0.0)


def test_halted_position_carries_and_counts_the_full_move_on_return():
    m = make_market({"X": [100, 100, 100, np.nan, np.nan, 130]})
    res = run_backtest(m, Fixed(m, {0: Orders({0: 1.0})}), m.dates[1], m.dates[5], flat_rf(m), Costs(0, 0))
    r = res.returns
    assert r.loc[m.dates[3]] == 0 and r.loc[m.dates[4]] == 0
    assert r.loc[m.dates[5]] == pytest.approx(0.30)


def test_replace_all_closes_everything_not_listed():
    m = make_market({"X": [10] * 5, "Y": [20] * 5})
    plan = {0: Orders({0: 0.5, 1: 0.5}), 2: Orders({0: 1.0}, replace_all=True)}
    res = run_backtest(m, Fixed(m, plan), m.dates[1], m.dates[4], flat_rf(m), Costs(0, 0), record_weights=True)
    w = res.weights
    assert w.loc[m.dates[1]].tolist() == pytest.approx([0.5, 0.5])
    assert w.loc[m.dates[3]].tolist() == pytest.approx([1.0, 0.0])


def test_trade_log_records_entry_exit_and_flip():
    m = make_market({"X": [100, 100, 110, 110, 99, 99]})
    plan = {0: Orders({0: 1.0}), 2: Orders({0: -1.0}), 4: Orders({0: 0.0})}
    res = run_backtest(m, Fixed(m, plan), m.dates[1], m.dates[5], flat_rf(m), Costs(10, 0))
    t = res.trades.sort_values("entry_date").reset_index(drop=True)
    assert t["side"].tolist() == ["long", "short"]
    assert t["exit_reason"].tolist() == ["flip", "exit"]
    assert t.loc[0, "return_after_costs"] == pytest.approx(110 / 100 - 1 - 0.002)
    assert t.loc[1, "return_after_costs"] == pytest.approx(-(99 / 110 - 1) - 0.002)
    assert t["days_held"].tolist() == [2, 2]
