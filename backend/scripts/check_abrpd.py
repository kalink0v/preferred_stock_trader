r"""
Quick script to check distribution_dates for ABRpD (and other sample symbols).

Run from backend directory:
  python scripts/check_abrpd.py
Or: .venv\Scripts\python.exe scripts/check_abrpd.py
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import text
from database import engine


async def main():
    async with engine.connect() as conn:
        result = await conn.execute(text(
            "SELECT symbol, distribution_dates FROM securities WHERE symbol = 'ABRpD'"
        ))
        for row in result:
            print(row)


if __name__ == "__main__":
    asyncio.run(main())
