"""
Test script: fetch PFF holdings from iShares and store them in the database.

Usage:
  cd backend
  python scripts/test_ishares_store_pff.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")

from jobs.fetch_etf_holdings import fetch_and_store_etf_holdings_snapshot


async def run() -> int:
    print("=" * 70)
    print("iShares PFF Holdings — Fetch & Store Test")
    print("=" * 70)

    result = await fetch_and_store_etf_holdings_snapshot(etf_symbol="PFF")

    print(f"\nETF:          {result.etf_symbol}")
    print(f"Source:       {result.source}")
    print(f"Snapshot Date:{result.snapshot_date}")
    print(f"Fetched rows: {result.fetched_rows}")
    print(f"Matched:      {result.matched_rows}")
    print(f"Unmatched:    {result.unmatched_rows}")
    print(f"Inserted:     {result.inserted_rows}")
    print(f"Updated:      {result.updated_rows}")
    print(f"Delta rows:   {result.delta_rows}")
    print(f"Errors:       {len(result.errors)}")

    if result.errors:
        print("\nErrors (first 10):")
        for e in result.errors[:10]:
            print(f"  {e}")

    if result.unmatched_symbols:
        print(f"\nUnmatched tickers ({len(result.unmatched_symbols)}):")
        for sym in sorted(set(result.unmatched_symbols)):
            print(f"  {sym}")

    print("\n" + "=" * 70)
    if result.source != "ishares":
        print("WARN: source is not 'ishares' — check routing logic.")
        return 1
    if result.fetched_rows == 0:
        print("FAIL: No holdings fetched.")
        return 1
    if result.inserted_rows == 0 and result.updated_rows == 0:
        print("WARN: Nothing inserted or updated (already up to date?).")
    print("SUCCESS — PFF iShares holdings stored.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(run()))
