"""
Quick smoke-test for invesco_service.py.

Downloads and parses holdings for PGX (and optionally PGF / VRP).
Run from the backend directory:
  python scripts/test_invesco_service.py [PGX] [PGF] [VRP]

Prints a summary: as-of date, row count, CUSIP coverage, and first 5 rows.
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.invesco_service import fetch_invesco_holdings, INVESCO_ETF_CATALOG


async def test_one(ticker: str) -> None:
    print(f"\n{'='*60}")
    print(f"Testing {ticker}")
    result = await fetch_invesco_holdings(ticker)

    if result.errors:
        print(f"  ERRORS: {result.errors}")
        if not result.holdings:
            return

    print(f"  Snapshot date : {result.snapshot_date}")
    print(f"  Source        : {result.source}")
    print(f"  Total holdings: {len(result.holdings)}  (raw_rows={result.raw_row_count} skipped={result.skipped_rows})")

    with_cusip = sum(1 for h in result.holdings if h.cusip)
    print(f"  CUSIP coverage: {with_cusip}/{len(result.holdings)} ({with_cusip * 100 // max(len(result.holdings), 1)}%)")

    print(f"\n  First 5 holdings:")
    for h in result.holdings[:5]:
        print(f"    {h.symbol:10s}  cusip={h.cusip or 'NONE':9s}  "
              f"weight={h.weight_pct or 0:6.2f}%  mv=${h.market_value or 0:,.0f}  "
              f"name={h.name or '?'}")


async def main() -> None:
    tickers = [t.upper() for t in sys.argv[1:]] if len(sys.argv) > 1 else ["PGX"]
    invalid = [t for t in tickers if t not in INVESCO_ETF_CATALOG]
    if invalid:
        print(f"Unknown tickers: {invalid}. Valid: {sorted(INVESCO_ETF_CATALOG.keys())}")
        sys.exit(1)

    for ticker in tickers:
        await test_one(ticker)

    print("\nDone.")


if __name__ == "__main__":
    asyncio.run(main())
