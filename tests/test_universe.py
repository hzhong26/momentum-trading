"""Membership, renames, eligibility and the equal-weight check, on tiny made-up data."""

import numpy as np
import pandas as pd
import pytest

from momentum import universe

CAL = pd.bdate_range("2020-01-01", periods=10)


def snaps(entries):
    return pd.Series({pd.Timestamp(d): sorted(t) for d, t in entries.items()})


def test_snapshot_holds_until_next_snapshot():
    s = snaps({"2019-12-15": {"A", "B"}, CAL[4]: {"A", "C"}})
    m = universe.membership_matrix(s, CAL)
    assert m["B"].tolist() == [True] * 4 + [False] * 6
    assert m["C"].tolist() == [False] * 4 + [True] * 6
    assert m["A"].all()


def test_rename_moves_membership_only_up_to_until():
    s = snaps({"2019-12-15": {"FB"}, CAL[5]: {"META"}})
    m = universe.membership_matrix(s, CAL)
    renames = pd.DataFrame({"old_ticker": ["FB"], "new_ticker": ["META"], "until": [CAL[4]], "note": [""]})
    out = universe.apply_renames(m, renames)
    assert list(out.columns) == ["META"]
    assert out["META"].all()


def test_late_data_is_flagged_and_overrides_remove_membership():
    m = pd.DataFrame({"X": [True] * 10, "Y": [True] * 3 + [False] * 7}, index=CAL)
    px = pd.DataFrame({"X": [np.nan] * 3 + [10.0] * 7, "Y": [np.nan] * 6 + [5.0] * 4}, index=CAL)
    vol = pd.DataFrame({"X": [1e7] * 10, "Y": [1e7] * 10}, index=CAL)
    flags = universe.recycled_ticker_check(m, px, px, vol, tolerance_days=2).set_index("ticker")["check"]
    assert flags["X"] == universe.MID_SPELL     # data starts while still a member: review by hand
    assert flags["Y"] == universe.AFTER_SPELL   # ticker reused after it left: harmless
    overrides = pd.DataFrame({"ticker": ["X"], "start": [CAL[3]], "end": [CAL[9]], "reason": ["wrong company"]})
    assert not universe.apply_overrides(m, overrides)["X"].iloc[3:].any()


def test_eligibility_needs_membership_price_and_history():
    m = pd.DataFrame({"A": [True] * 10, "B": [False] * 5 + [True] * 5}, index=CAL)
    px = pd.DataFrame({"A": [1.0] * 10, "B": [1.0] * 10}, index=CAL)
    px.loc[CAL[7], "A"] = np.nan
    e = universe.eligibility(m, px, min_history=3)
    assert e["A"].tolist() == [False, False, True, True, True, True, True, False, True, True]
    assert e["B"].tolist() == [False] * 5 + [True] * 5


def test_eligibility_uses_only_the_past():
    """Changing prices after day t must not change eligibility on or before day t."""
    m = pd.DataFrame(True, index=CAL, columns=["A", "B"])
    px = pd.DataFrame(1.0, index=CAL, columns=["A", "B"])
    scrambled = px.copy()
    scrambled.iloc[6:] = np.nan
    a = universe.eligibility(m, px, min_history=3).iloc[:6]
    b = universe.eligibility(m, scrambled, min_history=3).iloc[:6]
    pd.testing.assert_frame_equal(a, b)


def test_equal_weight_monthly_matches_hand_calculation():
    cal = pd.to_datetime(["2020-01-30", "2020-01-31", "2020-02-03", "2020-02-28"])
    px = pd.DataFrame({"A": [10.0, 10.0, 11.0, 12.0], "B": [20.0, 20.0, 18.0, 20.0]}, index=cal)
    uni = pd.DataFrame(True, index=cal, columns=["A", "B"])
    r = universe.equal_weight_monthly(uni, px)
    # Bought equal amounts at the Jan 31 close. Feb 3: A +10%, B -10% -> 0%. Feb 28: (1.2 + 1.0)/2 = 1.10
    assert r.loc["2020-02-03"] == pytest.approx(0.0)
    assert (1 + r).prod() == pytest.approx(1.10)


def test_extend_with_current_list_rules():
    cal = pd.bdate_range("2026-08-17", "2026-10-30")
    s = snaps({"2026-08-18": {"KEEP", "OLD", "GONE", "QUIT"}})
    today = pd.DataFrame({
        "ticker": ["KEEP", "NEW", "NEWNAME"],
        "date_added": pd.to_datetime(["2000-01-01", "2026-09-21", "1990-01-01"]),
    })
    renames = pd.DataFrame({"old_ticker": ["OLD"], "new_ticker": ["NEWNAME"], "until": [pd.NaT], "note": [""]})
    last_price = pd.Series({"KEEP": cal[-1], "OLD": pd.NaT, "GONE": pd.Timestamp("2026-10-01"), "QUIT": cal[-1]})
    out, log = universe.extend_with_current_list(s, today, renames, last_price, cal)
    final = set(out.iloc[-1])
    assert final == {"KEEP", "NEW", "NEWNAME"}
    by = log.set_index(["ticker", "action"])["date"]
    assert by[("NEW", "add")] == pd.Timestamp("2026-09-21")
    assert by[("GONE", "remove")] == pd.Timestamp("2026-10-02")   # day after last price
    assert by[("QUIT", "remove")] == pd.Timestamp("2026-09-21")   # still trading -> first addition date
    assert by[("OLD", "remove")] == by[("NEWNAME", "add")]          # rename swaps on the same day
