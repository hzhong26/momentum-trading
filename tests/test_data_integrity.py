"""Checks on the real, built dataset (run scripts/get_data.py and scripts/build_data.py first).

These guard every rebuild: if a data refresh breaks membership, prices or the risk-free rate,
these fail. Skipped automatically when the processed data isn't there (e.g. a fresh clone).
"""

import numpy as np
import pandas as pd
import pytest

from momentum import data, universe
from momentum.config import PROJECT_ROOT, load_config

pytestmark = pytest.mark.skipif(
    not (data.PROCESSED_DIR / "membership.parquet").exists(), reason="processed data not built"
)

CFG = load_config()
START = pd.Timestamp(CFG["dates"]["dev_start"])
# Renames whose new ticker's Yahoo history starts after the old ticker joined (checked by hand).
LATE_HISTORY_OK = {("ARNC", "HWM")}


@pytest.fixture(scope="module")
def d():
    P = data.load_panel
    return {
        "adj": P("adj_close"), "close": P("close"), "mat": P("membership"),
        "bench": P("benchmarks"), "rf": P("risk_free"),
        "sectors": pd.read_parquet(data.PROCESSED_DIR / "sectors.parquet"),
    }


def test_calendar_is_spy_trading_days(d):
    cal = d["adj"].index
    assert cal.equals(d["bench"].index)
    assert not cal.duplicated().any()
    assert (cal.day_of_week < 5).all()
    assert cal[0] >= pd.Timestamp(CFG["dates"]["download_start"])
    assert cal[-1] == pd.Timestamp(CFG["dates"]["final_end"]) or cal[-1] < pd.Timestamp(CFG["dates"]["final_end"])
    assert 4700 < len(cal) < 4800


def test_benchmarks_complete(d):
    assert d["bench"][["SPY", "RSP"]].notna().all().all()


def test_about_500_members_every_day(d):
    counts = d["mat"].loc[START:].sum(axis=1)
    assert counts.between(490, 510).all(), counts[~counts.between(490, 510)]


def test_last_day_matches_todays_wikipedia_list(d):
    wiki = pd.read_csv(sorted((data.RAW_DIR / "wikipedia").glob("sp500_current_*.csv"))[-1])
    wiki = set(wiki["Symbol"].map(data.to_yahoo))
    last = set(d["mat"].columns[d["mat"].iloc[-1]])
    assert last == wiki, f"ours only: {sorted(last - wiki)}, Wikipedia only: {sorted(wiki - last)}"


def test_old_tickers_hold_no_membership_up_to_rename(d):
    mat = d["mat"]
    for r in universe.load_renames().itertuples():
        if r.old_ticker in mat.columns:
            assert not mat.loc[:r.until, r.old_ticker].any(), r.old_ticker


def test_rename_targets_have_prices_while_members(d):
    raw = universe.membership_matrix(data.load_membership_snapshots(), d["adj"].index).loc[START:]
    filled = set(data.load_panel("alpaca_filled").index)  # Alpaca prices start 2016-01-04 (EXP-024)
    for r in universe.load_renames().itertuples():
        if r.old_ticker not in raw.columns or (r.old_ticker, r.new_ticker) in LATE_HISTORY_OK:
            continue
        since = pd.Timestamp(data.ALPACA_FIRST_DAY) if r.new_ticker in filled else START
        days = raw.index[raw[r.old_ticker] & (raw.index <= r.until) & (raw.index >= since)]
        if len(days):
            share = d["adj"][r.new_ticker].reindex(days).notna().mean()
            assert share > 0.99, f"{r.old_ticker}->{r.new_ticker}: prices on {share:.0%} of member days"


def test_no_bad_prices_left(d):
    adj, close = d["adj"], d["close"]
    assert not (adj <= 0).any().any()
    ra, rc = adj.pct_change(fill_method=None), close.pct_change(fill_method=None)
    assert not (((ra - rc).abs() > 0.10) & (ra.abs() > 0.25)).any().any(), "unrepaired broken adjustment"
    member = d["mat"].reindex(columns=adj.columns, fill_value=False) & (adj.index >= START)[:, None]
    wild = ((ra > 3.0) | (ra < -0.95)) & member
    assert not wild.any().any(), ra.where(wild).stack().dropna()


def test_risk_free_is_tbill_and_plausible(d):
    rf = d["rf"]["rf"]
    assert rf.notna().all()
    assert rf.between(-0.0025 / 252, 0.0003).all()  # T-bills dipped just below 0% in 2015 and 2020
    assert rf.loc["2010":].round(10).nunique() > 100, "risk-free rate looks rounded"
    assert 0.045 < rf.loc["2024"].mean() * 252 < 0.055   # T-bills paid ~5% in 2024
    assert rf.loc["2010":"2015"].mean() * 252 < 0.005     # ~0% in 2010-2015


def test_momentum_factor_present(d):
    mom = d["rf"]["mom"].loc[START:].dropna()
    assert mom.index[-1] >= pd.Timestamp("2026-06-30")
    assert 0.005 < mom.std() < 0.02  # decimals, not percent


def test_coverage_of_real_index(d):
    mat, adj = d["mat"].loc[START:], d["adj"].loc[START:]
    cov = (mat & adj.reindex(columns=mat.columns).notna()).sum(axis=1) / mat.sum(axis=1)
    assert (cov > 0.65).all()
    assert cov.iloc[-1] > 0.99


def test_members_with_prices_have_sectors(d):
    mat, adj = d["mat"].loc[START:], d["adj"].loc[START:]
    member_days = (mat & adj.reindex(columns=mat.columns).notna()).sum()
    member_days = member_days[member_days > 0]
    has = set(d["sectors"].loc[d["sectors"]["sector"].notna(), "ticker"])
    missing = sorted(t for t in member_days.index if t not in has)
    assert not missing, f"members with prices but no sector: {missing}"


def test_config_tables_are_valid():
    ren = universe.load_renames()
    assert not ren["old_ticker"].duplicated().any()
    assert ren["until"].notna().all() and ren["note"].str.len().gt(0).all()
    ov = universe.load_overrides()
    assert ov["reason"].str.len().gt(10).all() and (ov["start"] <= ov["end"]).all()


def test_phase1_outputs_exist():
    for name in ("data_quality", "coverage_by_year", "data_flags", "membership_changes_after_list",
                 "survivorship_data_check", "big_moves", "adjustment_fixes"):
        for ext in ("csv", "md"):
            assert (PROJECT_ROOT / "results" / "tables" / f"{name}.{ext}").exists(), name
    for fig in ("coverage", "survivorship_check"):
        assert (PROJECT_ROOT / "results" / "figures" / f"{fig}.png").exists(), fig
