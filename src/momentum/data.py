"""Download, clean and cache all data. Nothing here makes trading decisions.

Every download is cached under data/raw/, so backtests never touch the internet.
The as_of(t) information gate is added in Phase 2.
"""

from __future__ import annotations

import io
import json
import time
import zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from momentum.config import PROJECT_ROOT

RAW_DIR = PROJECT_ROOT / "data" / "raw"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"

# Generic client name: no personal details are sent to any outside service.
USER_AGENT = "momentum-research-script/0.1"

MEMBERSHIP_REPO = "fja05680/sp500"
MEMBERSHIP_FILE = "S&P 500 Historical Components & Changes (Updated).csv"
WIKIPEDIA_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
FRENCH_URL = "https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/"
FRENCH_FILES = {
    "factors": "F-F_Research_Data_Factors_daily_CSV.zip",  # Mkt-RF, SMB, HML, RF
    "momentum": "F-F_Momentum_Factor_daily_CSV.zip",  # Mom (UMD)
}
FRED_TBILL_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DTB3"
BENCHMARKS = ["SPY", "RSP"]


def _get(url: str, **kwargs) -> requests.Response:
    resp = requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=60, **kwargs)
    resp.raise_for_status()
    return resp


def to_yahoo(ticker: str) -> str:
    """Index-list ticker -> Yahoo ticker (BRK.B -> BRK-B)."""
    return ticker.strip().replace(".", "-")


def _write_manifest(folder: Path, info: dict) -> None:
    info = {**info, "downloaded": datetime.now().isoformat(timespec="seconds")}
    (folder / "manifest.json").write_text(json.dumps(info, indent=2))


# --------------------------------------------------------------------------
# Historical S&P 500 membership (fja05680/sp500)
# --------------------------------------------------------------------------

def fetch_membership(refresh: bool = False) -> Path:
    """Download the historical membership list, pinned to the repo's latest commit."""
    folder = RAW_DIR / "membership"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "sp500_historical_components.csv"
    if out.exists() and not refresh:
        return out
    commits = _get(f"https://api.github.com/repos/{MEMBERSHIP_REPO}/commits?per_page=1").json()
    sha = commits[0]["sha"]
    url = f"https://raw.githubusercontent.com/{MEMBERSHIP_REPO}/{sha}/" + requests.utils.quote(MEMBERSHIP_FILE)
    out.write_bytes(_get(url).content)
    _write_manifest(folder, {"source": f"github.com/{MEMBERSHIP_REPO}", "file": MEMBERSHIP_FILE, "commit": sha})
    return out


def load_membership_snapshots(path: Path | None = None) -> pd.Series:
    """Date -> list of Yahoo tickers that were members on that date."""
    path = path or RAW_DIR / "membership" / "sp500_historical_components.csv"
    df = pd.read_csv(path)
    snaps = pd.Series(
        [sorted({to_yahoo(t) for t in s.split(",") if t.strip()}) for s in df["tickers"]],
        index=pd.to_datetime(df["date"]),
        name="tickers",
    )
    if snaps.index.has_duplicates:
        snaps = snaps[~snaps.index.duplicated(keep="last")]
    return snaps.sort_index()


# --------------------------------------------------------------------------
# Today's S&P 500 list + recent changes (Wikipedia)
# --------------------------------------------------------------------------

def fetch_wikipedia_sp500(refresh: bool = False) -> Path:
    """Save today's constituent table (with each stock's 'Date added') as a dated CSV.

    The page no longer carries a change log, so changes after the historical list's last
    date are rebuilt from this table (see universe.extend_with_current_list).
    """
    folder = RAW_DIR / "wikipedia"
    folder.mkdir(parents=True, exist_ok=True)
    existing = sorted(folder.glob("sp500_current_*.csv"))
    if existing and not refresh:
        return existing[-1]
    html = _get(WIKIPEDIA_URL).text
    tables = pd.read_html(io.StringIO(html))
    current = next(t for t in tables if "Symbol" in t.columns and "GICS Sector" in t.columns)
    out = folder / f"sp500_current_{date.today().isoformat()}.csv"
    current.to_csv(out, index=False)
    _write_manifest(folder, {"source": WIKIPEDIA_URL})
    return out


def load_today_list(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    return pd.DataFrame({
        "ticker": df["Symbol"].map(to_yahoo),
        "name": df["Security"],
        "gics_sector": df["GICS Sector"],
        "date_added": pd.to_datetime(df["Date added"], errors="coerce"),
    })


# --------------------------------------------------------------------------
# Prices (yfinance)
# --------------------------------------------------------------------------

def fetch_prices(
    tickers: list[str],
    start: date,
    end: date,
    name: str,
    batch_size: int = 100,
    pause: float = 2.0,
    refresh: bool = False,
) -> Path:
    """Download daily prices for `tickers` into one long-format parquet file.

    Columns: date, ticker, open, high, low, close, adj_close, volume.
    Yahoo's `close` is split-adjusted; `adj_close` is split- and dividend-adjusted.
    Tickers Yahoo has no data for are listed in <name>_no_data.txt.
    """
    import yfinance as yf

    folder = RAW_DIR / "prices"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{name}.parquet"
    if out.exists() and not refresh:
        return out

    tickers = sorted(set(tickers))
    end_exclusive = end + timedelta(days=1)

    def download(batch: list[str]) -> pd.DataFrame:
        df = yf.download(
            batch, start=start, end=end_exclusive, auto_adjust=False, actions=False,
            progress=False, threads=True, group_by="column",
        )
        if df.empty:
            return pd.DataFrame()
        if not isinstance(df.columns, pd.MultiIndex):  # single ticker
            df.columns = pd.MultiIndex.from_product([df.columns, batch])
        long = df.stack(level=1).reset_index()
        long.columns = [str(c).lower().replace(" ", "_") for c in long.columns]
        long = long.rename(columns={"price": "ticker"}) if "price" in long.columns else long
        long = long.dropna(subset=["adj_close", "close"], how="all")
        return long

    frames = []
    for i in range(0, len(tickers), batch_size):
        batch = tickers[i : i + batch_size]
        frames.append(download(batch))
        print(f"  prices: {min(i + batch_size, len(tickers))}/{len(tickers)} tickers")
        time.sleep(pause)

    prices = pd.concat([f for f in frames if not f.empty], ignore_index=True)
    got = set(prices["ticker"])
    missing = [t for t in tickers if t not in got]
    if missing:  # second try, to separate "no data" from a temporary download failure
        print(f"  retrying {len(missing)} tickers with no data")
        time.sleep(pause * 3)
        retry = [download(missing[i : i + batch_size]) for i in range(0, len(missing), batch_size)]
        retry = [r for r in retry if not r.empty]
        if retry:
            prices = pd.concat([prices, *retry], ignore_index=True)
        got = set(prices["ticker"])  # build the set once, not once per ticker
        missing = [t for t in tickers if t not in got]

    prices["date"] = pd.to_datetime(prices["date"]).dt.tz_localize(None).dt.normalize()
    keep = ["date", "ticker", "open", "high", "low", "close", "adj_close", "volume"]
    prices = prices[keep].sort_values(["ticker", "date"], ignore_index=True)
    prices.to_parquet(out, index=False)
    (folder / f"{name}_no_data.txt").write_text("\n".join(missing) + ("\n" if missing else ""))
    _write_manifest(folder, {"source": "Yahoo Finance via yfinance", "start": str(start), "end": str(end)})
    return out


# --------------------------------------------------------------------------
# Prices for delisted former members (Alpaca, 2016 on), EXP-023
# --------------------------------------------------------------------------

ALPACA_URL = "https://data.alpaca.markets/v2/stocks/bars"
ALPACA_FIRST_DAY = date(2016, 1, 4)  # Alpaca's daily history starts here, for every stock


def alpaca_keys() -> tuple[str, str]:
    """Alpaca API keys from the environment, or from the git-ignored .env file in the project folder."""
    import os

    env = dict(os.environ)
    dotenv = PROJECT_ROOT / ".env"
    if dotenv.exists():
        for line in dotenv.read_text().splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                env.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))
    key, secret = env.get("APCA_API_KEY_ID"), env.get("APCA_API_SECRET_KEY")
    if not key or not secret:
        raise RuntimeError("Alpaca keys missing: set APCA_API_KEY_ID and APCA_API_SECRET_KEY (environment or .env)")
    return key, secret


def _alpaca_bars(session: requests.Session, symbol: str, start: date, end: date, asof: date, adjustment: str) -> pd.DataFrame:
    params = {"symbols": symbol, "timeframe": "1Day", "start": str(start), "end": str(end), "adjustment": adjustment,
              "feed": "sip", "limit": 10000, "asof": str(asof)}
    rows, token = [], None
    while True:
        if token:
            params["page_token"] = token
        r = session.get(ALPACA_URL, params=params, timeout=30)
        if r.status_code == 429:  # rate limit: wait and retry
            time.sleep(5)
            continue
        r.raise_for_status()
        j = r.json()
        rows += (j.get("bars") or {}).get(symbol, [])
        token = j.get("next_page_token")
        if not token:
            break
    df = pd.DataFrame(rows, columns=["t", "o", "h", "l", "c", "v"])
    df["date"] = pd.to_datetime(df["t"], utc=True).dt.tz_convert("America/New_York").dt.tz_localize(None).dt.normalize()
    return df.drop(columns="t")


def fetch_alpaca_prices(segments: pd.DataFrame, name: str = "missing_members", refresh: bool = False) -> Path:
    """Daily bars from Alpaca for former members Yahoo has no data for, in fetch_prices' long format.

    `segments` has one row per (ticker, symbol, start, end, asof): `asof` tells Alpaca which company
    the symbol meant on that date, so a later reuse of the ticker isn't picked up. `adj_close` is
    split-, dividend- and spin-off-adjusted. Unlike Yahoo, open/high/low/close are the raw traded
    prices: Alpaca's split adjustment treats some spin-offs as splits (WRK 2016-05-16, TGNA
    2017-06-01), so only raw prices give build_price_panels' repair check a sound reference.
    A ticker downloaded in several segments (a new symbol, or a new legal entity for the same
    company) is joined so that the adjusted/raw ratio carries across each seam.
    """
    folder = RAW_DIR / "alpaca"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"{name}.parquet"
    seg_file = folder / f"{name}_segments.csv"
    if out.exists() and seg_file.exists() and not refresh:
        as_text = lambda df: df.astype(str).sort_values(["ticker", "start"]).reset_index(drop=True)  # noqa: E731
        if as_text(pd.read_csv(seg_file)).equals(as_text(segments[["ticker", "symbol", "start", "end", "asof"]])):
            return out  # same request as last time: use the saved copy
        print("  alpaca: the list of tickers or dates changed, downloading again")
    key, secret = alpaca_keys()
    s = requests.Session()
    s.headers.update({"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret})
    frames: dict[str, list[pd.DataFrame]] = {}
    for n, seg in enumerate(segments.sort_values(["ticker", "start"]).itertuples(), 1):
        raw = _alpaca_bars(s, seg.symbol, seg.start, seg.end, seg.asof, "raw").set_index("date")
        full = _alpaca_bars(s, seg.symbol, seg.start, seg.end, seg.asof, "all").set_index("date")
        df = pd.DataFrame({"ticker": seg.ticker, "open": raw["o"], "high": raw["h"], "low": raw["l"],
                           "close": raw["c"], "adj_close": full["c"].reindex(raw.index), "volume": raw["v"],
                           "alpaca_symbol": seg.symbol})
        if not df.empty:
            frames.setdefault(seg.ticker, []).append(df)
        if n % 20 == 0 or n == len(segments):
            print(f"  alpaca: {n}/{len(segments)} segments")
    for parts in frames.values():  # join segments: rescale earlier ones so adj/raw is continuous at each seam
        for k in range(len(parts) - 2, -1, -1):
            nxt, prev = parts[k + 1].iloc[0], parts[k].iloc[-1]
            parts[k]["adj_close"] *= (nxt["adj_close"] / nxt["close"]) / (prev["adj_close"] / prev["close"])
    prices = pd.concat([p.reset_index() for parts in frames.values() for p in parts], ignore_index=True)
    prices = prices.sort_values(["ticker", "date"], ignore_index=True)
    prices.to_parquet(out, index=False)
    segments.to_csv(folder / f"{name}_segments.csv", index=False)
    _write_manifest(folder, {"source": "Alpaca market data API v2, SIP feed, daily bars", "segments": len(segments)})
    return out


def fetch_sectors(tickers: list[str], pause: float = 0.3, refresh: bool = False) -> Path:
    """Yahoo sector, industry and company name for each ticker (cached, resumable)."""
    import yfinance as yf

    out = RAW_DIR / "sectors.csv"
    cache = pd.read_csv(out) if out.exists() and not refresh else pd.DataFrame(columns=["ticker", "sector"])
    cache = cache[cache["sector"].notna()]  # tickers that came back empty are tried again
    todo = [t for t in sorted(set(tickers)) if t not in set(cache["ticker"])]
    rows = []
    for n, t in enumerate(todo, 1):
        try:
            info = yf.Ticker(t).info or {}
        except Exception as exc:  # network hiccup or unknown ticker: record and move on
            info = {"error": type(exc).__name__}
        rows.append({
            "ticker": t,
            "name": info.get("longName") or info.get("shortName"),
            "sector": info.get("sector"),
            "industry": info.get("industry"),
            "quote_type": info.get("quoteType"),
        })
        if n % 50 == 0 or n == len(todo):
            cache = pd.concat([cache, pd.DataFrame(rows)], ignore_index=True)
            cache.to_csv(out, index=False)
            rows = []
            print(f"  sectors: {n}/{len(todo)}")
        time.sleep(pause)
    return out


# --------------------------------------------------------------------------
# Ken French factors and the FRED T-bill rate
# --------------------------------------------------------------------------

def _parse_french_csv(text: str) -> pd.DataFrame:
    """Read the daily block of a Ken French CSV (values in percent -> decimals)."""
    lines = text.splitlines()
    header = next(i for i, line in enumerate(lines) if line.strip().startswith(",") and len(line.split(",")) > 1)
    block = []
    for line in lines[header + 1 :]:
        first = line.split(",")[0].strip()
        if not (first.isdigit() and len(first) == 8):
            break
        block.append(line)
    cols = ["date"] + [c.strip() for c in lines[header].split(",")[1:]]
    df = pd.read_csv(io.StringIO("\n".join(block)), header=None, names=cols)
    df["date"] = pd.to_datetime(df["date"].astype(str), format="%Y%m%d")
    return df.set_index("date").astype(float) / 100.0


def fetch_french(refresh: bool = False) -> Path:
    """Daily Fama-French factors + momentum factor, saved as one parquet (decimals)."""
    folder = RAW_DIR / "french"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "french_daily.parquet"
    if out.exists() and not refresh:
        return out
    parts = []
    for key, fname in FRENCH_FILES.items():
        raw = _get(FRENCH_URL + fname).content
        (folder / fname).write_bytes(raw)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            text = z.read(z.namelist()[0]).decode("latin-1")
        parts.append(_parse_french_csv(text))
    df = parts[0].join(parts[1], how="outer")
    df.columns = [c.lower().replace("-", "_") for c in df.columns]  # mkt_rf, smb, hml, rf, mom
    df.to_parquet(out)
    _write_manifest(folder, {"source": FRENCH_URL, "files": list(FRENCH_FILES.values())})
    return out


def fetch_fred_tbill(refresh: bool = False) -> Path:
    """3-month T-bill rate (annual %, daily), used to fill the risk-free rate after French data ends."""
    folder = RAW_DIR / "fred"
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / "DTB3.csv"
    if out.exists() and not refresh:
        return out
    out.write_bytes(_get(FRED_TBILL_URL).content)
    _write_manifest(folder, {"source": FRED_TBILL_URL})
    return out


# --------------------------------------------------------------------------
# Build the clean, wide (dates x tickers) dataset
# --------------------------------------------------------------------------

def build_price_panels(prices_paths: list[Path], calendar: pd.DatetimeIndex) -> tuple[dict[str, pd.DataFrame], dict]:
    """Long prices -> wide panels on the trading calendar, plus data-quality counts.

    No forward-filling here: a missing price stays missing (NaN).
    """
    long = pd.concat([pd.read_parquet(p) for p in prices_paths], ignore_index=True)
    dupes = int(long.duplicated(["date", "ticker"]).sum())
    long = long.drop_duplicates(["date", "ticker"], keep="last")
    long = long[long["date"].isin(calendar)]

    panels = {
        field: long.pivot(index="date", columns="ticker", values=field).reindex(calendar).sort_index(axis=1)
        for field in ("adj_close", "close", "volume", "open")
    }
    adj = panels["adj_close"]
    nonpositive = adj.le(0)
    adj = adj.mask(nonpositive)  # zero/negative prices are data errors: flag and blank them

    # Broken corporate-action adjustments. On a normal day the dividend-adjusted and the
    # split-adjusted returns differ only by a dividend. If they disagree by >10 points AND
    # the adjusted move itself is >25%, Yahoo mis-applied a spin-off/special-dividend
    # adjustment (e.g. DHR +61% on the 2016 Fortive spin-off). Set that day's return to 0
    # by rescaling earlier adjusted prices; every other day's return is unchanged.
    ra = adj.pct_change(fill_method=None)
    rc = panels["close"].pct_change(fill_method=None)
    glitch = (ra - rc).abs().gt(0.10) & ra.abs().gt(0.25)
    fixes = []
    for (d, t), r in ra.where(glitch).stack().dropna().items():
        adj.loc[adj.index < d, t] *= 1 + r
        fixes.append({"date": d, "ticker": t, "adj_return_removed": r, "close_return": rc.at[d, t]})
    panels["adj_close"] = adj

    rets = adj / adj.ffill().shift(1) - 1  # return since the last available price
    big = rets.abs().gt(0.5)
    big_moves = rets.where(big).stack().dropna().rename("return").reset_index()  # pandas 3 keeps NaN in stack
    big_moves.columns = ["date", "ticker", "return"]

    quality = {
        "duplicate_rows_removed": dupes,
        "nonpositive_prices_blanked": int(nonpositive.sum().sum()),
        "daily_moves_over_50pct": int(big.sum().sum()),
        "big_moves": big_moves,
        "adjustment_fixes": pd.DataFrame(fixes, columns=["date", "ticker", "adj_return_removed", "close_return"]),
    }
    return panels, quality


def adjusted_open(open_: pd.DataFrame, adj_close: pd.DataFrame, close: pd.DataFrame) -> pd.DataFrame:
    """Opening prices on the same split- and dividend-adjusted basis as `adj_close`.

    Yahoo's `open` is split-adjusted like `close`, so each day's open is scaled by that day's
    adjustment factor adj_close / close (taken after the spin-off repairs above). The
    open-to-close move then equals the raw one, and a dividend lands in the overnight move on
    its ex-date, where it belongs. Missing or non-positive opens stay NaN; the engine then
    fills that day's order at the close instead.
    """
    adj_open = open_.reindex_like(adj_close) * adj_close / close.reindex_like(adj_close)
    return adj_open.mask(adj_open.le(0))


def build_risk_free(french_path: Path, fred_path: Path, calendar: pd.DatetimeIndex) -> pd.DataFrame:
    """Daily risk-free rate from the FRED 3-month T-bill, plus Ken French's momentum factor.

    Ken French's *daily* RF is rounded to 0.01% per day (only 0, 0.01, 0.02 occur since 2010),
    i.e. steps of ~2.5% a year, so it is not used. The T-bill rate (annual %) is converted to a
    daily rate by /252 and carried forward over bond-market holidays.
    """
    french = pd.read_parquet(french_path)
    fred = pd.read_csv(fred_path)
    fred.columns = ["date", "dtb3"]
    fred["date"] = pd.to_datetime(fred["date"])
    fred["dtb3"] = pd.to_numeric(fred["dtb3"], errors="coerce")
    tbill = fred.set_index("date")["dtb3"].dropna()
    rf = (tbill / 100.0 / 252.0).reindex(tbill.index.union(calendar)).ffill().reindex(calendar)
    return pd.DataFrame({"rf": rf, "mom": french["mom"].reindex(calendar),
                         "mkt_rf": french["mkt_rf"].reindex(calendar)})


def save_panel(df: pd.DataFrame, name: str) -> Path:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    path = PROCESSED_DIR / f"{name}.parquet"
    df.to_parquet(path)
    return path


def load_panel(name: str) -> pd.DataFrame:
    return pd.read_parquet(PROCESSED_DIR / f"{name}.parquet")
