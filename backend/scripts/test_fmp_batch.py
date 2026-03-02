"""
Step 2.4 verification script.

Fetch latest prices for all securities in one FMP batch request (without
storing), then print summary counts and sample rows.

Run from backend directory:
  python scripts/test_fmp_batch.py

Optional env var:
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
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError


def _load_env_file_into_process() -> None:
    """
    Lightweight .env loader for local script usage.

    We only set keys that are not already present in process env, so explicit
    environment variables still win.
    """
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


async def _load_symbols(limit: int | None) -> list[str]:
    async with async_session_maker() as session:
        query = select(Security.symbol).order_by(Security.symbol.asc())
        result = await session.execute(query)
        symbols = [symbol for (symbol,) in result.all() if symbol]
    if limit is not None and limit > 0:
        return symbols[:limit]
    return symbols


async def _run() -> int:
    limit_raw = os.getenv("FMP_TEST_LIMIT", "").strip()
    limit = int(limit_raw) if limit_raw else None

    symbols = await _load_symbols(limit)
    if not symbols:
        print("ERROR: No symbols found in securities table.")
        return 1

    print(f"Loaded {len(symbols)} symbols from database.")

    try:
        service = FMPService()
        result = service.fetch_latest_prices_batch(symbols)
    except FMPServiceError as exc:
        print(f"ERROR: {exc}")
        return 1

    success_count = len(result.quotes)
    quote_symbol_set = {quote.symbol for quote in result.quotes}
    failed_symbols = [symbol for symbol in symbols if symbol not in quote_symbol_set]
    failure_count = len(failed_symbols)

    print(
        "FMP batch fetch result: "
        f"requested={len(symbols)} "
        f"succeeded={success_count} "
        f"failed={failure_count}"
    )

    print("\nSample successful quotes:")
    for quote in result.quotes[:10]:
        print(
            f"- {quote.symbol}: "
            f"{quote.price:.4f} "
            f"(fmp_symbol={quote.fmp_symbol})"
        )

    if result.errors:
        print("\nSample errors:")
        for error in result.errors[:10]:
            print(f"- ERROR: {error}")

    if failed_symbols:
        print("\nSample missing symbols:")
        for symbol in failed_symbols[:10]:
            print(f"- {symbol}")

    return 0 if success_count > 0 else 1


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
