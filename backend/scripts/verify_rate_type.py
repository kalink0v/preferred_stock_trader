"""
Verify securities.rate_type coverage and mapping quality.

Run from backend directory:
  python scripts/verify_rate_type.py
  python scripts/verify_rate_type.py --csv "C:\\Users\\kalin\\...\\Sentian\\rate_type.csv"
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import sys
from pathlib import Path

# Add backend to path so imports work when run as script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import func, select

from database import async_session_maker
from models.security import Security
from scripts.import_rate_type import _symbol_aliases, _default_csv_path


def _load_csv_symbols(csv_path: Path) -> set[str]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        return {
            (row.get("symbol") or "").strip()
            for row in reader
            if (row.get("symbol") or "").strip()
        }


async def main() -> None:
    parser = argparse.ArgumentParser(description="Verify rate_type coverage and symbol matching.")
    parser.add_argument(
        "--csv",
        type=str,
        default=str(_default_csv_path()),
        help="Path to Sentian rate_type mapping CSV.",
    )
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"CSV file not found: {csv_path}")
        raise SystemExit(1)

    csv_symbols = _load_csv_symbols(csv_path)

    async with async_session_maker() as session:
        # Coverage by rate_type in DB
        dist = (
            await session.execute(
                select(Security.rate_type, func.count())
                .group_by(Security.rate_type)
                .order_by(func.count().desc())
            )
        ).all()
        null_count = (
            await session.execute(
                select(func.count()).select_from(Security).where(Security.rate_type.is_(None))
            )
        ).scalar_one()
        total_count = (
            await session.execute(select(func.count()).select_from(Security))
        ).scalar_one()

        db_symbols = (await session.execute(select(Security.symbol))).scalars().all()

    # Determine unmatched CSV symbols by alias strategy used by importer.
    db_aliases: set[str] = set()
    for s in db_symbols:
        db_aliases.update(_symbol_aliases(s))

    unmatched_csv = [
        s for s in sorted(csv_symbols) if not any(a in db_aliases for a in _symbol_aliases(s))
    ]

    print(f"CSV: {csv_path}")
    print(f"Total securities: {total_count}")
    print(f"NULL rate_type count: {null_count}")
    print("\nRate type distribution:")
    for rt, cnt in dist:
        print(f"  - {rt}: {cnt}")

    print(f"\nCSV symbols: {len(csv_symbols)}")
    print(f"Unmatched CSV symbols: {len(unmatched_csv)}")
    if unmatched_csv:
        print("Unmatched list:")
        for sym in unmatched_csv[:500]:
            print(f"  - {sym}")


if __name__ == "__main__":
    asyncio.run(main())
