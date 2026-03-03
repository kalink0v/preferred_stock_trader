"""
Step 21.4 verification script.

Fetch one ETF holdings snapshot from FMP and upsert it into etf_holdings.

Run from backend directory:
  python scripts/test_fmp_store_etf_holdings.py

Optional env vars:
  FMP_ETF_SYMBOL=PFF
  FMP_ETF_SNAPSHOT_DATE=2026-03-03
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date
from pathlib import Path

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import async_session_maker
from jobs.fetch_etf_holdings import fetch_and_store_etf_holdings_snapshot
from models.etf_holding import EtfHolding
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


def _parse_snapshot_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid FMP_ETF_SNAPSHOT_DATE '{value}'. Use YYYY-MM-DD.") from exc


async def _print_sample(etf_symbol: str, snapshot_date: date) -> None:
    async with async_session_maker() as session:
        row = await session.execute(
            select(EtfHolding, Security.symbol)
            .join(Security, Security.id == EtfHolding.security_id)
            .where(
                EtfHolding.etf_symbol == etf_symbol,
                EtfHolding.snapshot_date == snapshot_date,
            )
            .order_by(EtfHolding.weight_pct.desc().nullslast(), Security.symbol.asc())
            .limit(1)
        )
        sample = row.first()
        if sample is None:
            print("Sample row: no matched etf_holding row found.")
            return

        holding, symbol = sample
        print(
            "Sample row: "
            f"security={symbol} "
            f"shares={holding.shares if holding.shares is not None else 'n/a'} "
            f"weight_pct={holding.weight_pct if holding.weight_pct is not None else 'n/a'} "
            f"market_value={holding.market_value if holding.market_value is not None else 'n/a'} "
            f"source={holding.source or 'n/a'}"
        )


async def _run() -> int:
    etf_symbol = os.getenv("FMP_ETF_SYMBOL", "PFF").strip().upper() or "PFF"
    snapshot_raw = os.getenv("FMP_ETF_SNAPSHOT_DATE", "").strip()
    snapshot_date = _parse_snapshot_date(snapshot_raw) if snapshot_raw else date.today()

    result = await fetch_and_store_etf_holdings_snapshot(
        etf_symbol=etf_symbol,
        snapshot_date=snapshot_date,
    )

    print(
        "FMP ETF fetch+store result: "
        f"etf={result.etf_symbol} "
        f"snapshot_date={result.snapshot_date.isoformat()} "
        f"fetched={result.fetched_rows} "
        f"matched={result.matched_rows} "
        f"inserted={result.inserted_rows} "
        f"updated={result.updated_rows} "
        f"delta_rows={result.delta_rows} "
        f"unmatched={len(result.unmatched_symbols)} "
        f"errors={len(result.errors)}"
    )
    if result.unmatched_symbols:
        print("Sample unmatched symbols:")
        for symbol in result.unmatched_symbols[:10]:
            print(f"- {symbol}")

    await _print_sample(result.etf_symbol, result.snapshot_date)
    return 0 if (result.inserted_rows + result.updated_rows) > 0 else 1


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
