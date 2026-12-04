"""Price cleaning on tiny made-up data."""

import numpy as np
import pandas as pd
import pytest

from momentum import data


def test_broken_adjustment_is_repaired_and_other_returns_kept(tmp_path):
    cal = pd.bdate_range("2020-01-01", periods=5)
    # Day 3: split-adjusted close +2%, but adjusted close jumps +60% (broken spin-off adjustment).
    close = [100.0, 101.0, 103.02, 104.0, 105.0]
    adj = [50.0, 50.5, 80.8, 81.58, 82.36]
    long = pd.DataFrame({"date": cal, "ticker": "X", "open": close, "high": close, "low": close,
                         "close": close, "adj_close": adj, "volume": 1e6})
    path = tmp_path / "p.parquet"
    long.to_parquet(path)
    panels, quality = data.build_price_panels([path], cal)
    r = panels["adj_close"]["X"].pct_change()
    assert r.iloc[2] == pytest.approx(0.0)                 # broken day neutralised
    assert r.iloc[1] == pytest.approx(0.01)                # earlier return unchanged
    assert r.iloc[3] == pytest.approx(81.58 / 80.8 - 1)    # later return unchanged
    assert len(quality["adjustment_fixes"]) == 1


def test_normal_special_dividend_is_not_touched(tmp_path):
    cal = pd.bdate_range("2020-01-01", periods=3)
    # Special dividend: close drops 20%, adjusted price flat. That's correct and left alone.
    close, adj = [100.0, 80.0, 81.0], [80.0, 80.0, 81.0]
    long = pd.DataFrame({"date": cal, "ticker": "Y", "open": close, "high": close, "low": close,
                         "close": close, "adj_close": adj, "volume": 1e6})
    path = tmp_path / "p.parquet"
    long.to_parquet(path)
    panels, quality = data.build_price_panels([path], cal)
    assert np.allclose(panels["adj_close"]["Y"].values, adj)
    assert quality["adjustment_fixes"].empty
