"""
Step 18.1 verification script.

Backfill 52-week daily historical prices from FMP for all securities.

Run from backend directory:
  python scripts/backfill_price_history_52w.py

Optional env vars:
  PRICE_HISTORY_LIMIT=50
  PRICE_HISTORY_FROM=2025-03-01
  PRICE_HISTORY_TO=2026-03-01
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import func, select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import async_session_maker
from jobs.backfill_price_history import backfill_price_history_52w
from models.price_history import PriceHistory
from models.security import Security


def _load_env_file_into_process() -> None:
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


async def _print_sample(symbol: str = "ABRpD") -> None:
    async with async_session_maker() as session:
        count_result = await session.execute(
            select(func.count())
            .select_from(PriceHistory)
            .join(Security, Security.id == PriceHistory.security_id)
            .where(Security.symbol == symbol)
        )
        row_count = int(count_result.scalar() or 0)
        print(f"Sample {symbol}: {row_count} price_history rows")


async def _run() -> int:
    limit_raw = os.getenv("PRICE_HISTORY_LIMIT", "").strip()
    symbol_limit = int(limit_raw) if limit_raw else None
    from_date = os.getenv("PRICE_HISTORY_FROM", "").strip() or None
    to_date = os.getenv("PRICE_HISTORY_TO", "").strip() or None

    result = await backfill_price_history_52w(
        symbol_limit=symbol_limit,
        from_date=from_date,
        to_date=to_date,
    )

    print(
        "Price history backfill result: "
        f"requested={result.requested_symbols} "
        f"processed={result.processed_symbols} "
        f"failed={len(result.failed_symbols)} "
        f"empty={len(result.empty_symbols)} "
        f"inserted_rows={result.inserted_rows} "
        f"updated_rows={result.updated_rows} "
        f"range={result.from_date}..{result.to_date}"
    )
    if result.errors:
        print("Sample errors:")
        for error in result.errors[:10]:
            print(f"- {error}")

    await _print_sample("ABRpD")
    return 0 if result.processed_symbols > 0 else 1


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
