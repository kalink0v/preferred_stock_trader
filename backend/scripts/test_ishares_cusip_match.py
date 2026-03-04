"""
Test iShares PFF CUSIP matching against the securities database.

Fetches live PFF holdings from iShares (with CUSIP/ISIN), then queries
the securities table to measure how many holdings we can match by CUSIP,
by symbol, and overall.

Usage:
  cd backend
  python scripts/test_ishares_cusip_match.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from services.ishares_service import ISharesHolding, fetch_ishares_holdings

DATABASE_URL = os.environ["DATABASE_URL"]


def _normalize_cusip(v: str | None) -> str:
    if not v:
        return ""
    import re
    return re.sub(r"[^A-Z0-9]", "", v.strip().upper())


async def run_match() -> None:
    print("=" * 70)
    print("iShares PFF CUSIP Matching Test")
    print("=" * 70)

    # 1. Fetch PFF holdings from iShares
    print("\n[1] Fetching PFF holdings from iShares...")
    fetch_result = fetch_ishares_holdings("PFF")
    if fetch_result.errors:
        print("  ERRORS:", fetch_result.errors)
        return
    holdings = fetch_result.holdings
    print(f"  Source: {fetch_result.source}")
    print(f"  Snapshot date: {fetch_result.snapshot_date}")
    print(f"  Holdings: {len(holdings)}")
    has_cusip = sum(1 for h in holdings if h.cusip)
    print(f"  Holdings with CUSIP: {has_cusip}/{len(holdings)}")

    # 2. Load all securities from DB (symbol + cusip)
    print("\n[2] Loading securities from database...")
    engine = create_async_engine(DATABASE_URL, echo=False)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as session:
        rows = await session.execute(
            text("SELECT id, symbol, cusip FROM securities")
        )
        db_securities = rows.all()

    print(f"  Total securities in DB: {len(db_securities)}")

    # Build lookup maps
    cusip_to_id: dict[str, int] = {}
    symbol_to_id: dict[str, int] = {}
    for sec_id, symbol, cusip in db_securities:
        if cusip:
            normalized = _normalize_cusip(cusip)
            if normalized:
                cusip_to_id.setdefault(normalized, sec_id)
        if symbol:
            symbol_to_id[symbol.strip().upper()] = sec_id

    db_cusip_count = len(cusip_to_id)
    print(f"  Securities with CUSIP in DB: {db_cusip_count}")
    print(f"  Securities with symbol in DB: {len(symbol_to_id)}")

    # 3. Run the matching
    print("\n[3] Matching PFF holdings...")

    matched_by_cusip: list[ISharesHolding] = []
    matched_by_symbol: list[ISharesHolding] = []
    unmatched: list[ISharesHolding] = []
    no_cusip_in_ishares: list[ISharesHolding] = []

    for h in holdings:
        norm_cusip = _normalize_cusip(h.cusip)
        matched_id = None

        # Try CUSIP first
        if norm_cusip:
            matched_id = cusip_to_id.get(norm_cusip)
            if matched_id is not None:
                matched_by_cusip.append(h)
                continue
        else:
            no_cusip_in_ishares.append(h)

        # Try symbol fallback
        sym = h.symbol.strip().upper()
        matched_id = symbol_to_id.get(sym)
        if matched_id is not None:
            matched_by_symbol.append(h)
        else:
            unmatched.append(h)

    total = len(holdings)
    total_matched = len(matched_by_cusip) + len(matched_by_symbol)

    print(f"\n--- Matching Results ---")
    print(f"  Total holdings:               {total}")
    print(f"  Matched by CUSIP:             {len(matched_by_cusip):>4}  ({100*len(matched_by_cusip)/total:.1f}%)")
    print(f"  Matched by symbol (fallback): {len(matched_by_symbol):>4}  ({100*len(matched_by_symbol)/total:.1f}%)")
    print(f"  Total matched:                {total_matched:>4}  ({100*total_matched/total:.1f}%)")
    print(f"  Unmatched:                    {len(unmatched):>4}  ({100*len(unmatched)/total:.1f}%)")
    print(f"  (holdings with no iShares CUSIP: {len(no_cusip_in_ishares)})")

    # 4. Detailed unmatched breakdown
    if unmatched:
        print(f"\n--- All Unmatched Holdings ({len(unmatched)}, sorted by weight) ---")
        top_unmatched = sorted(unmatched, key=lambda h: h.weight_pct or 0, reverse=True)
        print(f"  {'Ticker':<10} {'CUSIP':<12} {'Weight%':>8} {'Shares':>14} {'Name'}")
        print("  " + "-" * 75)
        for h in top_unmatched:
            w = f"{h.weight_pct:.3f}" if h.weight_pct else "-"
            s = f"{int(h.shares):,}" if h.shares else "-"
            print(f"  {h.symbol:<10} {(h.cusip or '-'):<12} {w:>8} {s:>14} {h.name}")

    # 5. CUSIP present in iShares but not found in DB
    cusip_in_ishares_not_db = [
        h for h in holdings
        if h.cusip and _normalize_cusip(h.cusip) not in cusip_to_id
    ]
    if cusip_in_ishares_not_db:
        print(f"\n--- Has iShares CUSIP but not in DB: {len(cusip_in_ishares_not_db)} holdings ---")
        top = sorted(cusip_in_ishares_not_db, key=lambda h: h.weight_pct or 0, reverse=True)
        for h in top:
            w = f"{h.weight_pct:.3f}" if h.weight_pct else "-"
            print(f"  {h.symbol:<10} CUSIP={h.cusip:<12} weight={w}  {h.name}")

    # 6. Summary of matched-by-CUSIP samples
    print(f"\n--- Sample CUSIP Matches (top 10 by weight) ---")
    top_matched = sorted(matched_by_cusip, key=lambda h: h.weight_pct or 0, reverse=True)[:10]
    for h in top_matched:
        w = f"{h.weight_pct:.3f}" if h.weight_pct else "-"
        s = f"{int(h.shares):,}" if h.shares else "-"
        print(f"  {h.symbol:<10} CUSIP={h.cusip}  weight={w}  shares={s}  {h.name}")

    await engine.dispose()
    print("\n" + "=" * 70)
    print("Done.")
    print("=" * 70)


if __name__ == "__main__":
    asyncio.run(run_match())
