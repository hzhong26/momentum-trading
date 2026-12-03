"""Phase 0 checks: the baseline config loads and the config rules reject bad settings."""

import copy
from datetime import date

import pytest

from momentum.config import ConfigError, load_config, period_range, validate


@pytest.fixture
def cfg():
    return load_config()


def test_baseline_matches_plan(cfg):
    assert cfg["period"] == "dev"
    assert (cfg["strategy_a"]["short_window"], cfg["strategy_a"]["long_window"]) == (50, 200)
    assert cfg["strategy_a"]["check_frequency"] == "daily"
    assert (cfg["strategy_b"]["lookback_days"], cfg["strategy_b"]["skip_days"]) == (252, 21)
    assert cfg["strategy_b"]["entry_pct"] == cfg["strategy_b"]["exit_pct"] == 0.20
    assert cfg["strategy_b"]["check_frequency"] == "monthly"
    assert cfg["costs"]["scenarios"]["base"] == {"trade_bps": 10, "borrow_annual": 0.01}


def test_period_guard_dev_stops_before_final_test(cfg):
    start, end = period_range(cfg)
    assert (start, end) == (date(2010, 1, 1), date(2021, 12, 31))
    assert end < cfg["dates"]["final_start"]


@pytest.mark.parametrize(
    "path, bad_value",
    [
        (("period",), "everything"),
        (("execution", "trade_lag_days"), 0),               # same-close trading = look-ahead
        (("strategy_a", "check_frequency"), "hourly"),
        (("strategy_a", "short_window"), 300),              # short longer than long
        (("strategy_b", "exit_pct"), 0.10),                 # exit band narrower than entry
        (("dates", "final_start"), date(2020, 1, 1)),       # final test overlapping dev period
        (("costs", "scenario"), "cheap"),
    ],
)
def test_bad_settings_are_rejected(cfg, path, bad_value):
    bad = copy.deepcopy(cfg)
    target = bad
    for key in path[:-1]:
        target = target[key]
    target[path[-1]] = bad_value
    with pytest.raises(ConfigError):
        validate(bad)
