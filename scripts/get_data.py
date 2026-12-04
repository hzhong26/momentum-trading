"""Phase 1, step 1: download every raw input once and cache it under data/raw/.

    python scripts/get_data.py             # download whatever isn't cached yet
    python scripts/get_data.py --refresh   # download everything again

Then run scripts/build_data.py to clean the data and make the checks and charts.
"""

from __future__ import annotations

import argparse

import pandas as pd

from momentum import data
from momentum.config import load_config


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refresh", action="store_true", help="download again even if cached")
    parser.add_argument("--skip-sectors", action="store_true", help="skip the slow per-ticker sector lookup")
    args = parser.parse_args()

    cfg = load_config()
    start, end = cfg["dates"]["download_start"], cfg["dates"]["final_end"]

    print("1/6 historical membership list")
    snaps = data.load_membership_snapshots(data.fetch_membership(refresh=args.refresh))

    print("2/6 Wikipedia: today's list")
    today = data.load_today_list(data.fetch_wikipedia_sp500(refresh=args.refresh))

    # Every ticker that was a member at any point from the download start onward, plus
    # today's list (which covers additions after the historical list ends).
    first = snaps.index[snaps.index <= pd.Timestamp(start)].max()
    window = snaps[snaps.index >= first]
    tickers = set().union(*window) | set(today["ticker"])
    print(f"    {len(tickers)} stock tickers to download")

    print("3/6 prices (stocks)")
    main_path = data.fetch_prices(sorted(tickers), start, end, name="stocks", refresh=args.refresh)

    # Rename targets that were never in the list under their new ticker (e.g. GPS -> GAP).
    from momentum.universe import load_renames
    have = set(pd.read_parquet(main_path, columns=["ticker"])["ticker"])
    extra = sorted(set(load_renames()["new_ticker"]) - have)
    extra_path = data.RAW_DIR / "prices" / "stocks_extra.parquet"
    cached = set(pd.read_parquet(extra_path, columns=["ticker"])["ticker"]) if extra_path.exists() else set()
    if extra and (args.refresh or not set(extra) <= cached):
        print(f"    extra rename targets: {', '.join(extra)}")
        data.fetch_prices(extra, start, end, name="stocks_extra", refresh=True)
    print("    prices (benchmarks)")
    data.fetch_prices(data.BENCHMARKS, start, end, name="benchmarks", refresh=args.refresh)

    print("4/6 Ken French factors")
    data.fetch_french(refresh=args.refresh)
    print("5/6 FRED 3-month T-bill")
    data.fetch_fred_tbill(refresh=args.refresh)

    if args.skip_sectors:
        print("6/6 sectors skipped")
    else:
        print("6/6 sectors (one lookup per ticker with price data; slow, resumable)")
        files = [p for p in (main_path, extra_path) if p.exists()]
        have = set().union(*(set(pd.read_parquet(p, columns=["ticker"])["ticker"]) for p in files))
        data.fetch_sectors(sorted(have), refresh=args.refresh)

    print("done")


if __name__ == "__main__":
    main()
