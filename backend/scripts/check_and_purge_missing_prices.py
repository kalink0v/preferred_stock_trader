"""
Check symbols from fmp_missing_symbols_phase2_batch.txt against FMP API
for live/latest price data. For any that return no price, delete stale
price rows from the DB.

Run from backend directory:
  python scripts/check_and_purge_missing_prices.py

Flags:
  --dry-run   Print what would be deleted without actually deleting.
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

MISSING_SYMBOLS_FILE = (
    Path(__file__).resolve().parent.parent.parent
    / "backend"
    / "reports"
    / "fmp_missing_symbols_phase2_batch.txt"
)


def _load_env() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _parse_symbols(path: Path) -> list[str]:
    symbols: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        # Skip blank lines and header/meta lines
        if not stripped or stripped.startswith("Missing") or stripped.startswith("Generated") \
                or stripped.startswith("Requested") or stripped.startswith("Succeeded") \
                or stripped.startswith("Missing:"):
            continue
        symbols.append(stripped)
    return symbols


async def _run(dry_run: bool) -> None:
    from sqlalchemy import delete, select

    from database import async_session_maker
    from models.price import Price
    from models.security import Security
    from services.fmp_service import FMPService, FMPServiceError

    symbols = _parse_symbols(MISSING_SYMBOLS_FILE)
    print(f"Loaded {len(symbols)} symbols from missing-symbols file.\n")

    # ── Step 1: Check FMP for live quotes ────────────────────────────────────
    fmp = FMPService()
    print(f"Checking {len(symbols)} symbols against FMP batch-quote …")
    try:
        result = fmp.fetch_latest_prices_batched(symbols, batch_size=100)
    except FMPServiceError as exc:
        print(f"FMP batch fetch error: {exc}")
        return

    symbols_with_price: set[str] = {q.symbol for q in result.quotes}
    symbols_no_price: list[str] = [s for s in symbols if s not in symbols_with_price]

    print(f"\nFMP results:")
    print(f"  Symbols with live price data : {len(symbols_with_price)}")
    print(f"  Symbols with NO price data   : {len(symbols_no_price)}")

    if symbols_with_price:
        print("\nSymbols that DO have a live FMP price (keeping any DB rows):")
        for sym in sorted(symbols_with_price):
            quote = next(q for q in result.quotes if q.symbol == sym)
            print(f"  {sym:15s}  price={quote.price}")

    if not symbols_no_price:
        print("\nAll symbols returned live price data — nothing to purge.")
        return

    print(f"\nSymbols with NO live price data ({len(symbols_no_price)}):")
    for sym in symbols_no_price:
        print(f"  {sym}")

    # ── Step 2: Check DB for price rows and delete them ───────────────────────
    async with async_session_maker() as session:
        stmt = (
            select(Security.id, Security.symbol)
            .where(Security.symbol.in_(symbols_no_price))
        )
        rows = (await session.execute(stmt)).all()

        security_ids_by_symbol: dict[str, int] = {row.symbol: row.id for row in rows}
        ids_with_db_row: list[int] = list(security_ids_by_symbol.values())

        if not ids_with_db_row:
            print("\nNone of the no-price symbols have a row in the securities table — nothing to delete.")
            return

        # Check which ones actually have a price row
        price_check = (
            select(Price.security_id)
            .where(Price.security_id.in_(ids_with_db_row))
        )
        price_rows = (await session.execute(price_check)).scalars().all()
        price_sec_ids: set[int] = set(price_rows)

        sym_id_map = {sym: sid for sym, sid in security_ids_by_symbol.items()}
        symbols_with_stale_prices = [
            sym for sym, sid in sym_id_map.items() if sid in price_sec_ids
        ]

        if not symbols_with_stale_prices:
            print("\nNo stale price rows found in DB for the no-price symbols — nothing to delete.")
            return

        print(f"\nStale price rows found in DB for {len(symbols_with_stale_prices)} symbol(s):")
        for sym in sorted(symbols_with_stale_prices):
            print(f"  {sym}")

        if dry_run:
            print("\n[DRY RUN] Would delete price rows for the above symbols. Re-run without --dry-run to apply.")
            return

        stale_ids = [sym_id_map[sym] for sym in symbols_with_stale_prices]
        del_stmt = delete(Price).where(Price.security_id.in_(stale_ids))
        del_result = await session.execute(del_stmt)
        await session.commit()

        deleted_count = del_result.rowcount
        print(f"\nDeleted {deleted_count} stale price row(s) from the DB.")
        print("Done.")


def main() -> None:
    _load_env()
    dry_run = "--dry-run" in sys.argv
    if dry_run:
        print("=== DRY RUN mode — no changes will be made ===\n")
    asyncio.run(_run(dry_run))


if __name__ == "__main__":
    main()
