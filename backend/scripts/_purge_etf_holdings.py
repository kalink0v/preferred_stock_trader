"""
One-shot script: keep only PFF holdings for 2026-03-02.
Deletes all other ETFs (all dates) and all other PFF snapshot dates.

Usage:
  cd backend
  python scripts/_purge_etf_holdings.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")

from datetime import date

from sqlalchemy import text
from database import async_session_maker

KEEP_ETF = "PFF"
KEEP_DATE = date(2026, 3, 2)


async def run() -> None:
    async with async_session_maker() as session:
        total = await session.scalar(text("SELECT COUNT(*) FROM etf_holdings"))
        keep = await session.scalar(
            text(
                "SELECT COUNT(*) FROM etf_holdings "
                "WHERE etf_symbol = :etf AND snapshot_date = :dt"
            ),
            {"etf": KEEP_ETF, "dt": KEEP_DATE},
        )
        to_delete = total - keep
        print(f"Total rows:                        {total}")
        print(f"Rows to KEEP (PFF {KEEP_DATE}): {keep}")
        print(f"Rows to DELETE:                    {to_delete}")

        if to_delete == 0:
            print("Nothing to delete.")
            return

        confirm = input(f"\nDelete {to_delete} rows? [y/N] ").strip().lower()
        if confirm != "y":
            print("Aborted.")
            return

        result = await session.execute(
            text(
                "DELETE FROM etf_holdings "
                "WHERE NOT (etf_symbol = :etf AND snapshot_date = :dt)"
            ),
            {"etf": KEEP_ETF, "dt": KEEP_DATE},
        )
        await session.commit()
        print(f"Deleted {result.rowcount} rows.")
        remaining = await session.scalar(text("SELECT COUNT(*) FROM etf_holdings"))
        print(f"Remaining rows: {remaining}")


if __name__ == "__main__":
    asyncio.run(run())
