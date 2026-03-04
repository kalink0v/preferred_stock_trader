"""
Test script: fetch PGX, PGF, and VRP holdings from Invesco and store them in
the database. Reports matched/unmatched counts, insert/update counts, and
lists all unmatched tickers.

Usage:
  cd backend
  python scripts/test_invesco_store.py [PGX] [PGF] [VRP]

  With no arguments, runs all three ETFs in sequence.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db",
)

from jobs.fetch_etf_holdings import (
    INVESCO_ETF_SYMBOLS,
    fetch_and_store_etf_holdings_snapshot,
)


async def run_one(ticker: str) -> bool:
    print(f"\n{'='*70}")
    print(f"Invesco {ticker} Holdings — Fetch & Store Test")
    print("=" * 70)

    result = await fetch_and_store_etf_holdings_snapshot(etf_symbol=ticker)

    print(f"  ETF          : {result.etf_symbol}")
    print(f"  Source       : {result.source}")
    print(f"  Snapshot date: {result.snapshot_date}")
    print(f"  Fetched rows : {result.fetched_rows}")
    print(f"  Matched      : {result.matched_rows}")
    print(f"  Unmatched    : {result.unmatched_rows}")
    print(f"  Inserted     : {result.inserted_rows}")
    print(f"  Updated      : {result.updated_rows}")
    print(f"  Errors       : {len(result.errors)}")

    if result.errors:
        print("\n  Errors (first 10):")
        for e in result.errors[:10]:
            print(f"    {e}")

    if result.unmatched_symbols:
        unique_unmatched = sorted(set(result.unmatched_symbols))
        print(f"\n  Unmatched tickers ({len(unique_unmatched)}):")
        for sym in unique_unmatched:
            print(f"    {sym}")

    match_rate = (
        result.matched_rows * 100 // result.fetched_rows
        if result.fetched_rows
        else 0
    )
    print(f"\n  Match rate   : {result.matched_rows}/{result.fetched_rows} ({match_rate}%)")

    ok = True
    if result.source != "invesco":
        print(f"  WARN: source='{result.source}', expected 'invesco' — check routing logic.")
        ok = False
    if result.fetched_rows == 0:
        print("  FAIL: No holdings fetched.")
        ok = False
    elif result.inserted_rows == 0 and result.updated_rows == 0:
        print("  NOTE: Nothing inserted or updated — data already up to date for this date.")
    else:
        print("  OK — holdings stored successfully.")

    return ok


async def main() -> int:
    requested = [t.upper() for t in sys.argv[1:]] if len(sys.argv) > 1 else sorted(INVESCO_ETF_SYMBOLS)
    invalid = [t for t in requested if t not in INVESCO_ETF_SYMBOLS]
    if invalid:
        print(f"Unknown tickers: {invalid}. Valid Invesco ETFs: {sorted(INVESCO_ETF_SYMBOLS)}")
        return 1

    results = []
    for ticker in requested:
        ok = await run_one(ticker)
        results.append((ticker, ok))

    print(f"\n{'='*70}")
    print("SUMMARY")
    print("=" * 70)
    all_ok = True
    for ticker, ok in results:
        status = "OK " if ok else "FAIL"
        print(f"  {ticker:6s}  {status}")
        if not ok:
            all_ok = False

    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
