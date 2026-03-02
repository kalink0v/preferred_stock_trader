"""
Step 19.2 verification script.

Backfill dividend history from FMP for all securities and upsert into dividends table.

Run from backend directory:
  python scripts/backfill_dividend_history.py

Optional env vars:
  DIVIDEND_SYMBOL_LIMIT=50
  DIVIDEND_HISTORY_LIMIT=24
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

from sqlalchemy import desc, select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import async_session_maker
from jobs.backfill_dividends import backfill_dividend_history
from models.dividend import Dividend
from models.security import Security
from services.fmp_service import FMPServiceError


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
        rows = await session.execute(
            select(Dividend)
            .join(Security, Security.id == Dividend.security_id)
            .where(Security.symbol == symbol)
            .order_by(desc(Dividend.ex_date))
            .limit(5)
        )
        sample = rows.scalars().all()

    print(f"Sample {symbol}: {len(sample)} recent dividend rows")
    for row in sample:
        amount = float(row.amount) if row.amount is not None else None
        print(
            f"- ex_date={row.ex_date.isoformat()} "
            f"payment_date={row.payment_date.isoformat() if row.payment_date else 'n/a'} "
            f"declared_date={row.declared_date.isoformat() if row.declared_date else 'n/a'} "
            f"amount={f'{amount:.6f}' if amount is not None else 'n/a'} "
            f"frequency={row.frequency if row.frequency is not None else 'n/a'} "
            f"source={row.source or 'n/a'}"
        )


async def _run() -> int:
    symbol_limit_raw = os.getenv("DIVIDEND_SYMBOL_LIMIT", "").strip()
    history_limit_raw = os.getenv("DIVIDEND_HISTORY_LIMIT", "").strip()
    symbol_limit = int(symbol_limit_raw) if symbol_limit_raw else None
    per_symbol_limit = int(history_limit_raw) if history_limit_raw else None

    result = await backfill_dividend_history(
        symbol_limit=symbol_limit,
        per_symbol_limit=per_symbol_limit,
    )
    print(
        "Dividend backfill result: "
        f"requested={result.requested_symbols} "
        f"processed={result.processed_symbols} "
        f"failed={len(result.failed_symbols)} "
        f"empty={len(result.empty_symbols)} "
        f"inserted_rows={result.inserted_rows} "
        f"updated_rows={result.updated_rows} "
        f"per_symbol_limit={result.per_symbol_limit if result.per_symbol_limit is not None else 'all'}"
    )
    if result.errors:
        print("Sample errors:")
        for error in result.errors[:10]:
            print(f"- {error}")

    await _print_sample("ABRpD")
    return 0 if result.processed_symbols > 0 and not result.failed_symbols else 1


def main() -> int:
    _load_env_file_into_process()
    try:
        return asyncio.run(_run())
    except FMPServiceError as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
