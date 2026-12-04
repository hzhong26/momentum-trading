"""Metrics on series with known answers."""

import numpy as np
import pandas as pd
import pytest
from conftest import make_market

from momentum import metrics, signals


def test_sharpe_of_known_series():
    x = pd.Series([0.01, -0.01] * 126)  # mean 0, so Sharpe 0
    assert metrics.sharpe(x) == pytest.approx(0.0)
    y = x + 0.001
    assert metrics.sharpe(y) == pytest.approx(0.001 / y.std() * np.sqrt(252))


def test_max_drawdown_and_dates():
    idx = pd.bdate_range("2020-01-01", periods=5)
    r = pd.Series([0.10, -0.50, 0.20, 0.80, 0.0], index=idx)  # value 1.1, 0.55, 0.66, 1.188
    dd = metrics.max_drawdown(r)
    assert dd["max_drawdown"] == pytest.approx(-0.5)
    assert dd["dd_peak"] == idx[0] and dd["dd_trough"] == idx[1] and dd["dd_recovery"] == idx[3]


def test_alpha_and_beta_recovered():
    rng = np.random.default_rng(0)
    m = pd.Series(rng.normal(0, 0.01, 2000))
    y = 0.0002 + 0.5 * m + rng.normal(0, 1e-5, 2000)
    ab = metrics.alpha_beta(y, m)
    assert ab["beta"] == pytest.approx(0.5, abs=1e-3)
    assert ab["alpha"] == pytest.approx(0.0002 * 252, rel=1e-2)
    assert ab["alpha_t"] > 10


def test_newey_west_tstat_close_to_plain_tstat_for_independent_data():
    x = pd.Series(np.random.default_rng(1).normal(0.1, 1, 5000))
    plain = x.mean() / (x.std() / np.sqrt(len(x)))
    assert metrics.newey_west_tstat(x, lags=3) == pytest.approx(plain, rel=0.1)


def test_trade_stats():
    t = pd.DataFrame({"return_after_costs": [0.1, -0.05, 0.02, -0.01], "days_held": [20, 3, 40, 5],
                      "exit_reason": ["exit", "flip", "exit", "flip"]})
    s = metrics.trade_stats(t, years=2, whipsaw_days=10)
    assert s["trades_per_year"] == 2 and s["pct_trades_profitable"] == 0.5
    assert s["avg_win"] == pytest.approx(0.06) and s["avg_loss"] == pytest.approx(-0.03)
    assert s["whipsaws"] == 2


def test_signal_diagnostics_perfect_signal_has_ic_one():
    # Stocks grow at constant, different rates: past momentum ranks future returns perfectly.
    g = np.linspace(-0.001, 0.001, 50)
    n = 400
    prices = {f"S{k}": list(100 * np.exp(g[k] * np.arange(n))) for k in range(50)}
    m = make_market(prices, min_history=260)
    diag = metrics.signal_diagnostics(m, lambda v: signals.momentum(v), m.dates[300], m.dates[-1])
    assert len(diag) >= 2
    assert np.allclose(diag["ic"], 1.0)
    assert (diag["q5"] > diag["q1"]).all()


def _result(excess, rf=0.0001, gross=1.0):
    """A minimal backtest result with the given daily excess returns and constant size."""
    from momentum.backtest import BacktestResult

    idx = pd.bdate_range("2020-01-01", periods=len(excess))
    d = pd.DataFrame({"return": np.asarray(excess) + rf, "rf": rf, "turnover": 0.01, "trade_cost": 0.0001,
                      "borrow_cost": 0.0, "long_contrib": 0.0, "short_contrib": 0.0, "net": 0.0, "gross": gross},
                     index=idx)
    trades = pd.DataFrame(columns=["return_after_costs", "days_held", "exit_reason"])
    return BacktestResult("test", d, trades)


def test_size_adjustment_rescales_to_one_times_size():
    rng = np.random.default_rng(3)
    x = rng.normal(0.0004, 0.01, 1000)
    big, normal = _result(2 * x, gross=2.0), _result(x, gross=1.0)
    m = pd.Series(rng.normal(0, 0.01, 1000), index=big.daily.index)
    sb, sn = metrics.summarize(big, m), metrics.summarize(normal, m)
    # Twice the size, same stocks: size-adjusted figures match the 1x version...
    assert sb["annual_return_size_adj"] == pytest.approx(sn["annual_return"])
    assert sb["volatility_size_adj"] == pytest.approx(sn["volatility"])
    assert sb["max_drawdown_size_adj"] == pytest.approx(sn["max_drawdown"])
    assert sb["trading_cost_per_year_size_adj"] == pytest.approx(sn["trading_cost_per_year"] / 2)
    # ...and Sharpe needs no adjustment.
    assert sb["net_sharpe"] == pytest.approx(sn["net_sharpe"])
    assert sb["avg_size"] == 2.0


def test_b_daily_without_buffer_sells_as_soon_as_a_stock_leaves_the_top_20_percent():
    from momentum.config import load_config
    from momentum.portfolio import make_strategy

    s = make_strategy("B_daily", load_config())
    assert s.check == "daily" and s.exit == s.entry == 0.20


def test_cautious_tstat_takes_the_one_closer_to_zero():
    # Returns that alternate up/down: Newey-West would *raise* the t-stat, so the plain one is used.
    rng = np.random.default_rng(5)
    x = pd.Series(0.5 + np.tile([1.0, -1.0], 100) + rng.normal(0, 0.3, 200))
    plain = x.mean() / (x.std() / np.sqrt(len(x)))
    nw = metrics.newey_west_tstat(x, lags=3)
    assert abs(nw) > abs(plain)
    assert metrics.cautious_tstat(x, lags=3) == pytest.approx(plain)
    # Trending returns: Newey-West lowers the t-stat, so it is used.
    y = pd.Series(np.repeat(rng.normal(0.2, 1, 50), 4))
    assert abs(metrics.cautious_tstat(y, 3)) == pytest.approx(min(abs(metrics.newey_west_tstat(y, 3)),
                                                                   abs(y.mean() / (y.std() / np.sqrt(len(y))))))


def test_max_drawdown_counts_a_loss_on_the_first_day():
    idx = pd.bdate_range("2020-01-01", periods=4)
    dd = metrics.max_drawdown(pd.Series([-0.10, 0.05, 0.02, 0.10], index=idx))
    assert dd["max_drawdown"] == pytest.approx(-0.10)
    assert dd["dd_trough"] == idx[0]


def test_signal_diagnostics_uses_no_return_from_outside_the_period():
    g = np.linspace(-0.001, 0.001, 50)
    prices = {f"S{k}": list(100 * np.exp(g[k] * np.arange(400))) for k in range(50)}
    m = make_market(prices, min_history=260)
    end = m.dates[-30]
    diag = metrics.signal_diagnostics(m, lambda v: signals.momentum(v), m.dates[280], end)
    months = m.dates.to_period("M")
    me = np.flatnonzero(np.append(months[1:] != months[:-1], True))
    for d in diag.index:  # each counted month's forward return ends inside the period
        a = int(np.flatnonzero(m.dates == d)[0])
        b = me[me > a][0]
        assert m.dates[b + 1] <= end
