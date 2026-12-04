"""Who was in the S&P 500 on each day, and who can be picked.

Membership comes from the historical list (one snapshot per change date). It is turned
into a dates x tickers True/False table on the trading calendar. Everything here uses only
information available on or before each date.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from momentum.config import CONFIG_DIR


# --------------------------------------------------------------------------
# Membership table
# --------------------------------------------------------------------------

def extend_with_current_list(snaps: pd.Series, today: pd.DataFrame, renames: pd.DataFrame,
                             last_price: pd.Series, calendar: pd.DatetimeIndex) -> tuple[pd.Series, pd.DataFrame]:
    """Rebuild index changes between the historical list's last date and today.

    Uses today's Wikipedia list (which has each stock's 'Date added'):
    - Additions enter on their 'Date added'.
    - Renames (in config/ticker_renames.csv) swap on the first day after the list ends. After
      renaming, both tickers map to the same stock, so the exact day doesn't matter.
    - Removals that stopped trading (bought out) leave the day after their last Yahoo price.
    - Other removals leave on the first addition date (usually the quarterly rebalance).
      This date is an approximation, recorded in the returned log.
    """
    last_date = snaps.index[-1]
    after = calendar[calendar > last_date]
    old, now = set(snaps.iloc[-1]), set(today["ticker"])
    added_on = today.set_index("ticker")["date_added"]
    olds_of: dict[str, set[str]] = {}
    for r in renames.itertuples():
        olds_of.setdefault(r.new_ticker, set()).add(r.old_ticker)

    events = []  # (date, ticker, action, how the date was set)
    genuine_adds = sorted(t for t in now - old if added_on.get(t, pd.NaT) > last_date)
    for t in genuine_adds:
        events.append((added_on[t], t, "add", "Wikipedia 'Date added'"))
    renamed_away = set()
    for t in sorted(now - old - set(genuine_adds)):
        src = sorted(olds_of.get(t, set()) & old)
        if src:
            events += [(after[0], s, "remove", f"renamed to {t}") for s in src]
            events.append((after[0], t, "add", f"renamed from {', '.join(src)}"))
            renamed_away.update(src)
        else:
            events.append((after[0], t, "add", "in today's list but not the historical list; no rename found"))
    first_add = min((d for d, _, a, how in events if a == "add" and how.startswith("Wikipedia")), default=after[0])
    for t in sorted(old - now - renamed_away):
        lp = last_price.get(t, pd.NaT)
        if pd.isna(lp):
            events.append((first_add, t, "remove", "no Yahoo data at all (bought out): date approximate, no effect"))
        elif lp < calendar[-1]:
            nxt = calendar[calendar > lp]
            events.append((nxt[0] if len(nxt) else lp, t, "remove", "day after last Yahoo price"))
        else:
            events.append((first_add, t, "remove", "still trading: assumed to leave at the first addition date"))

    log = pd.DataFrame(events, columns=["date", "ticker", "action", "date_source"]).sort_values(["date", "action", "ticker"])
    members = set(old)
    extra = {}
    for d, grp in log.groupby("date"):
        members -= set(grp.loc[grp["action"] == "remove", "ticker"])
        members |= set(grp.loc[grp["action"] == "add", "ticker"])
        extra[d] = sorted(members)
    if extra:
        snaps = pd.concat([snaps, pd.Series(extra, name=snaps.name)]).sort_index()
    return snaps, log.reset_index(drop=True)


def membership_matrix(snaps: pd.Series, calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """Dates x tickers table: True if the ticker was in the index on that trading day.

    A snapshot dated d is the membership from d until the next snapshot.
    """
    start = snaps.index[snaps.index <= calendar[0]].max()
    snaps = snaps[snaps.index >= start]
    tickers = sorted(set().union(*snaps))
    snap_mat = pd.DataFrame(False, index=snaps.index, columns=tickers)
    for d, members in snaps.items():
        snap_mat.loc[d, members] = True
    mat = snap_mat.reindex(snap_mat.index.union(calendar)).ffill().reindex(calendar)
    return mat.fillna(False).astype(bool)


def load_renames(path: Path = CONFIG_DIR / "ticker_renames.csv") -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df["until"] = pd.to_datetime(df["until"].replace("", None))
    return df


def apply_renames(mat: pd.DataFrame, renames: pd.DataFrame) -> pd.DataFrame:
    """Move membership of an old ticker onto the ticker Yahoo now keeps its history under.

    `until` (last day the old ticker was used) limits the move, in case the old ticker was
    later reused by a different company.
    """
    new_cols = sorted(set(renames["new_ticker"]) - set(mat.columns))
    mat = mat.reindex(columns=[*mat.columns, *new_cols], fill_value=False)  # add new tickers in one go
    for row in renames.itertuples():
        if row.old_ticker not in mat.columns:
            continue
        move = mat[row.old_ticker].copy()
        if pd.notna(row.until):
            move &= mat.index <= row.until
        mat[row.new_ticker] |= move
        mat[row.old_ticker] &= ~move
    return mat.loc[:, mat.any()].sort_index(axis=1)


# --------------------------------------------------------------------------
# Data checks
# --------------------------------------------------------------------------

def rename_candidates(snaps: pd.Series, no_data: set[str], adj_close: pd.DataFrame, calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """Possible renames: a ticker with no Yahoo data leaves the index on the same day another
    joins, and the joining ticker's Yahoo history already covers the old ticker's membership.

    These are only candidates: every pair is checked by hand before going into
    config/ticker_renames.csv, because ordinary index swaps look the same.
    """
    snaps = snaps[snaps.index >= snaps.index[snaps.index <= calendar[0]].max()]
    first_price = adj_close.apply(pd.Series.first_valid_index)
    first_member: dict[str, pd.Timestamp] = {}
    rows = []
    prev = None
    for d, members in snaps.items():
        cur = set(members)
        for t in cur:
            first_member.setdefault(t, max(d, calendar[0]))
        if prev is not None:
            left, joined = prev - cur, cur - prev
            for old in sorted(left & no_data):
                for new in sorted(joined):
                    fp = first_price.get(new)
                    if fp is not None and pd.notna(fp) and fp <= first_member[old] + pd.Timedelta(days=10):
                        rows.append({
                            "old_ticker": old, "new_ticker": new, "change_date": d.date(),
                            "old_first_member": first_member[old].date(), "new_first_price": fp.date(),
                            "joined_same_day": len(joined), "left_same_day": len(left),
                        })
        prev = cur
    return pd.DataFrame(rows)


MID_SPELL = "data starts partway through a membership spell (review)"
AFTER_SPELL = "data starts after the membership spell ended (ticker reused; no effect)"
TINY_VOLUME = "tiny trading volume while a member (review)"


def recycled_ticker_check(mat: pd.DataFrame, adj_close: pd.DataFrame, close: pd.DataFrame,
                          volume: pd.DataFrame, tolerance_days: int = 10,
                          min_dollar_volume: float = 5e6, since: pd.Timestamp | None = None) -> pd.DataFrame:
    """Flag membership spells whose Yahoo data may belong to a different company.

    Days before a ticker's first price are never eligible (no price), so a late start on its
    own is harmless. The risk is data that starts *during* a spell: either the company's
    history just starts late (fine), or the ticker was reused by another company (wrong data).
    Those spells are listed for a manual look. Anything confirmed wrong goes into
    config/membership_overrides.csv.

    Also flags spells whose median daily dollar volume is far too small for an S&P 500 stock.
    Only spells that end on or after `since` are checked.
    """
    rows = []
    pos = pd.Series(np.arange(len(mat.index)), index=mat.index)
    for t in mat.columns:
        spells = [(s, e) for s, e in _spells(mat[t]) if since is None or e >= since]
        if not spells or t not in adj_close.columns or adj_close[t].notna().sum() == 0:
            continue
        first_price = adj_close[t].first_valid_index()
        for start, end in spells:
            if pos[first_price] - pos[start] > tolerance_days:
                check = MID_SPELL if first_price <= end else AFTER_SPELL
                rows.append({"ticker": t, "check": check, "spell_start": start.date(),
                             "spell_end": end.date(), "first_price": first_price.date(), "detail": ""})
            member = pd.Series(False, index=mat.index)
            member.loc[start:end] = True
            member &= adj_close[t].notna()
            dv = (close[t] * volume[t])[member]
            if len(dv) and dv.median() < min_dollar_volume:
                rows.append({"ticker": t, "check": TINY_VOLUME, "spell_start": start.date(),
                             "spell_end": end.date(), "first_price": first_price.date(),
                             "detail": f"median ${dv.median() / 1e6:.2f}M/day"})
    return pd.DataFrame(rows, columns=["ticker", "check", "spell_start", "spell_end", "first_price", "detail"])


def load_overrides(path: Path = CONFIG_DIR / "membership_overrides.csv") -> pd.DataFrame:
    return pd.read_csv(path, parse_dates=["start", "end"])


def apply_overrides(mat: pd.DataFrame, overrides: pd.DataFrame) -> pd.DataFrame:
    """Remove membership on dates where a manual review found the Yahoo data is the wrong company."""
    mat = mat.copy()
    for row in overrides.itertuples():
        if row.ticker in mat.columns:
            mat.loc[row.start : row.end, row.ticker] = False
    return mat


def _spells(member: pd.Series) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Contiguous runs of True as (first day, last day)."""
    m = member.to_numpy()
    if not m.any():
        return []
    edges = np.diff(np.concatenate([[0], m.astype(int), [0]]))
    starts, ends = np.where(edges == 1)[0], np.where(edges == -1)[0] - 1
    idx = member.index
    return [(idx[s], idx[e]) for s, e in zip(starts, ends)]


def coverage(mat: pd.DataFrame, adj_close: pd.DataFrame) -> pd.DataFrame:
    """Per day: index members, members with a Yahoo price that day, and the share covered."""
    has_price = adj_close.reindex(columns=mat.columns).notna()
    members = mat.sum(axis=1)
    with_price = (mat & has_price).sum(axis=1)
    return pd.DataFrame({"members": members, "with_price": with_price, "pct_covered": with_price / members})


# --------------------------------------------------------------------------
# Eligibility
# --------------------------------------------------------------------------

def eligibility(mat: pd.DataFrame, adj_close: pd.DataFrame, min_history: int = 252) -> pd.DataFrame:
    """Can this stock be picked on this day? Member, has a price today, and has at least
    `min_history` days of price history up to and including today (past data only)."""
    px = adj_close.reindex(columns=mat.columns)
    has_price = px.notna()
    history = has_price.cumsum()
    return mat & has_price & (history >= min_history)


# --------------------------------------------------------------------------
# Survivorship data check
# --------------------------------------------------------------------------

def equal_weight_monthly(universe: pd.DataFrame, adj_close: pd.DataFrame) -> pd.Series:
    """Daily returns of an equal-weight portfolio rebalanced at each month-end close.

    At each month-end, hold every stock that is in `universe` and has a price that day, in
    equal amounts, until the next month-end. Missing prices inside the month carry the last
    price (0% return), so the full move is counted when trading resumes.
    """
    px = adj_close.reindex(columns=universe.columns)
    dates = px.index
    month_ends = dates[dates.to_series().groupby(dates.to_period("M")).transform("max") == dates]
    out = []
    for d0, d1 in zip(month_ends[:-1], month_ends[1:]):
        hold = universe.loc[d0] & px.loc[d0].notna()
        sub = px.loc[d0:d1, hold[hold].index].ffill()
        value = (sub / sub.iloc[0]).mean(axis=1)
        out.append(value.pct_change().iloc[1:])
    return pd.concat(out).rename("ew_return")
