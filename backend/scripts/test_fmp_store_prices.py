"""
Step 17.5 verification script.

Fetch latest prices for the universe and store/upsert them in prices table.

Run from backend directory:
  python scripts/test_fmp_store_prices.py

Optional env vars:
  FMP_BATCH_SIZE=100
  FMP_TEST_LIMIT=100
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import async_session_maker
from jobs.fetch_prices import fetch_and_store_prices_for_universe
from models.price import Price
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
        row = await session.execute(
            select(Price, Security.symbol)
            .join(Security, Security.id == Price.security_id)
            .where(Security.symbol == symbol)
        )
        sample = row.first()
        if sample is None:
            print(f"Sample {symbol}: no row found in prices table.")
            return
        price, sec_symbol = sample
        print(
            f"Sample {sec_symbol}: last={price.last} "
            f"net_change={price.net_change} change_pct={price.change_pct} "
            f"volume={price.volume} fetched_at={price.fetched_at}"
        )


async def _run() -> int:
    batch_size_raw = os.getenv("FMP_BATCH_SIZE", "").strip()
    batch_size = int(batch_size_raw) if batch_size_raw else 100
    limit_raw = os.getenv("FMP_TEST_LIMIT", "").strip()
    symbol_limit = int(limit_raw) if limit_raw else None

    result = await fetch_and_store_prices_for_universe(
        batch_size=batch_size,
        symbol_limit=symbol_limit,
    )

    print(
        "FMP fetch+store result: "
        f"requested={result.requested_symbols} "
        f"fetched={result.fetched_quotes} "
        f"stored={result.stored_quotes} "
        f"inserted={result.inserted_prices} "
        f"updated={result.updated_prices} "
        f"missing={len(result.missing_symbols)} "
        f"errors={len(result.errors)} "
        f"batches={result.batch_count}"
    )
    if result.recalculation is not None:
        print(
            "Recalculation result: "
            f"symbols={result.recalculation_symbols} "
            f"processed={result.recalculation.get('processed', 0)} "
            f"updated={result.recalculation.get('updated', 0)} "
            f"created={result.recalculation.get('created', 0)} "
            f"skipped={result.recalculation.get('skipped', 0)}"
        )
    if result.errors:
        print("Sample errors:")
        for error in result.errors[:10]:
            print(f"- {error}")

    await _print_sample("ABRpD")
    return 0 if result.stored_quotes > 0 else 1


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
