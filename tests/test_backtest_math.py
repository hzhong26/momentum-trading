"""The engine's arithmetic and timing, checked against hand calculations."""

import numpy as np
import pandas as pd
import pytest
from conftest import Fixed, flat_rf, make_market, random_market

from momentum.backtest import Costs, run_backtest
from momentum.market import MarketData
from momentum.portfolio import Orders, TrendFollowing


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


# ---------------------------------------------------------------- filling at the next open (EXP-022)

def market_with_opens(closes: dict, opens: dict, start="2020-01-01") -> MarketData:
    n = len(next(iter(closes.values())))
    idx = pd.bdate_range(start, periods=n)
    px = pd.DataFrame(closes, index=idx, dtype=float)
    return MarketData(px, pd.DataFrame(True, index=idx, columns=px.columns), min_history=1,
                      adj_open=pd.DataFrame(opens, index=idx, dtype=float))


def test_open_fill_decision_on_day_t_earns_from_the_open_of_t_plus_1():
    # Decide at day 3's close to buy X. Day 4 opens at 104 and closes at 110; day 5 +20%.
    m = market_with_opens({"X": [100, 100, 100, 100, 110, 132, 132]}, {"X": [100, 100, 100, 100, 104, 120, 132]})
    res = run_backtest(m, Fixed(m, {3: Orders({0: 1.0})}), m.dates[1], m.dates[6], flat_rf(m), Costs(0, 0), fill="open")
    r = res.returns
    assert r.loc[m.dates[4]] == pytest.approx(110 / 104 - 1)  # bought at day 4's open: keeps the open -> close part
    assert r.loc[m.dates[5]] == pytest.approx(0.20)
    assert res.trades.loc[0, "entry_price"] == 104 and res.trades.loc[0, "entry_date"] == m.dates[4]


def test_open_fill_hand_calculated_long_short_with_costs_borrow_and_interest():
    # Day 0 decide: long X 60%, short Y 40%. Fills at day 1's open (X 101, Y 50.5).
    m = market_with_opens({"X": [100, 102, 110, 110], "Y": [50, 49, 47.5, 47.5]},
                          {"X": [100, 101, 105, 110], "Y": [50, 50.5, 48, 47.5]})
    rf, fee, cost = 0.0001, 0.0001, 0.001  # per day; 10 bps per trade
    res = run_backtest(m, Fixed(m, {0: Orders({0: 0.6, 1: -0.4})}), m.dates[1], m.dates[3], flat_rf(m, rf),
                       Costs(10, fee * 252), fill="open")
    # Day 1: interest, trades at the open, then the open -> close move.
    cash = 1.0 * (1 + rf)
    v = cash
    x, y = 0.6 * v, -0.4 * v
    cash = cash - x - y - cost * (abs(x) + abs(y))
    x, y = x * 102 / 101, y * 49 / 50.5
    v1 = cash + x + y
    # Day 2: overnight move, interest and borrow fee (on the short's value at the open), open -> close move.
    x, y = x * 105 / 102, y * 48 / 49
    cash = cash * (1 + rf) - fee * abs(y)
    x, y = x * 110 / 105, y * 47.5 / 48
    v2 = cash + x + y
    # Day 3: no price moves.
    cash = cash * (1 + rf) - fee * abs(y)
    v3 = cash + x + y

    assert res.returns.to_numpy() == pytest.approx([v1 - 1, v2 / v1 - 1, v3 / v2 - 1], abs=1e-12)
    assert res.daily["turnover"].iloc[0] == pytest.approx(0.5)
    # stock P&L by side adds up across the overnight and daytime parts
    assert res.daily["long_contrib"].iloc[1] == pytest.approx(0.6 * 1.0001 * (102 / 101) * (110 / 102 - 1) / v1)


def test_open_fill_without_an_open_fills_at_the_close():
    m = market_with_opens({"X": [100, 100, 110, 121]}, {"X": [100, 100, np.nan, 115]})
    res = run_backtest(m, Fixed(m, {1: Orders({0: 1.0})}), m.dates[2], m.dates[3], flat_rf(m), Costs(0, 0), fill="open")
    assert res.returns.loc[m.dates[2]] == pytest.approx(0.0)  # no open on day 2: bought at the 110 close
    assert res.trades.loc[0, "entry_price"] == 110
    assert res.returns.loc[m.dates[3]] == pytest.approx(0.10)


def test_open_fill_with_opens_equal_to_closes_matches_close_fill():
    px, mem = random_market()
    m = MarketData(px, mem, adj_open=px)
    s, e = m.dates[300], m.dates[560]
    a = run_backtest(m, TrendFollowing(50, 200), s, e, flat_rf(m, 0.0001), Costs(10, 0.01))
    b = run_backtest(m, TrendFollowing(50, 200), s, e, flat_rf(m, 0.0001), Costs(10, 0.01), fill="open")
    np.testing.assert_allclose(a.returns.to_numpy(), b.returns.to_numpy(), rtol=0, atol=1e-14)


def test_open_fill_needs_opening_prices():
    m = make_market({"X": [100, 100, 100]})
    with pytest.raises(ValueError, match="opening prices"):
        run_backtest(m, Fixed(m, {}), m.dates[1], m.dates[2], flat_rf(m), Costs(0, 0), fill="open")
    with pytest.raises(ValueError, match="fill must be"):
        run_backtest(m, Fixed(m, {}), m.dates[1], m.dates[2], flat_rf(m), Costs(0, 0), fill="noon")


# ---------------------------------------------------------------- delisting payouts (EXP-023)

def test_delisted_position_is_paid_out_at_its_last_price():
    # Buy X on day 1 at 100. It last trades on day 3 at 120 (bought out), then has no prices.
    idx = pd.bdate_range("2020-01-01", periods=7)
    prices = {"X": [100, 100, 110, 120, np.nan, np.nan, np.nan]}
    m = make_market(prices, delisted=pd.Series({"X": idx[3]}))
    # The day-3 order (buy again) comes after its last trade and is dropped.
    res = run_backtest(m, Fixed(m, {0: Orders({0: 1.0}), 3: Orders({0: 1.0})}), m.dates[1], m.dates[6],
                       flat_rf(m, 0.0001), Costs(0, 0), record_weights=True)
    assert res.weights.loc[m.dates[3], "X"] == pytest.approx(1.0)
    assert res.weights.loc[m.dates[4], "X"] == 0                  # paid out the day after its last trade
    t = res.trades.iloc[0]
    assert (t["exit_reason"], t["exit_price"], t["exit_date"]) == ("delisted", 120, m.dates[4])
    assert res.returns.loc[m.dates[4]] == pytest.approx(0.0)
    assert res.returns.loc[m.dates[5]] == pytest.approx(0.0001)    # the cash now earns interest
    # day 1 interest, then 100 -> 120, then two days of interest on the payout
    assert (1 + res.returns).prod() == pytest.approx(1.0001 * 1.2 * 1.0001 ** 2, rel=1e-12)
    assert res.daily["turnover"].loc[m.dates[4]] == 0             # a payout is not a trade: no cost
    with_costs = run_backtest(m, Fixed(m, {0: Orders({0: 1.0})}), m.dates[1], m.dates[6], flat_rf(m), Costs(10, 0))
    assert with_costs.daily["trade_cost"].loc[m.dates[4]] == 0

    # Without the delisting event the position is stuck at its last price for good, earning nothing.
    stuck = make_market(prices)
    res2 = run_backtest(stuck, Fixed(stuck, {0: Orders({0: 1.0})}), stuck.dates[1], stuck.dates[6], flat_rf(stuck, 0.0001),
                        Costs(0, 0), record_weights=True)
    assert res2.weights.loc[stuck.dates[6], "X"] == pytest.approx(1.0)


def test_delisted_short_is_closed_at_its_last_price_and_orders_are_dropped():
    idx = pd.bdate_range("2020-01-01", periods=6)
    m = make_market({"X": [100, 100, 90, np.nan, np.nan, np.nan], "Y": [50] * 6}, delisted=pd.Series({"X": idx[2]}))
    plan = {0: Orders({0: -0.5}), 2: Orders({0: -1.0})}            # an order placed on the last trading day is dropped
    res = run_backtest(m, Fixed(m, plan), m.dates[1], m.dates[5], flat_rf(m), Costs(0, 0), record_weights=True)
    assert res.returns.loc[m.dates[2]] == pytest.approx(0.05)      # short 50% of a stock that fell 10%
    assert res.weights.loc[m.dates[3]].abs().sum() == 0
    assert res.weights.loc[m.dates[5]].abs().sum() == 0
    assert res.trades.iloc[0]["exit_reason"] == "delisted"
