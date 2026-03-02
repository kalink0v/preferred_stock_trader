"""
Seed rate reset schedule tiers for special symbols.

Currently seeds AQNB schedule:
- 2024-07-01 to 2029-06-30: SOFR3M + 4.01%
- 2029-07-01 to 2049-06-30: SOFR3M + 4.26%
- 2049-07-01 onward:        SOFR3M + 5.01%
"""

from __future__ import annotations

import asyncio
import sys
from datetime import date
from pathlib import Path

# Allow running as script from backend directory.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import delete, select

from database import async_session_maker
from models.rate_reset_schedule import RateResetSchedule
from models.security import Security


AQNB_RULES = [
    ("SOFR3M", 4.01, date(2024, 7, 1), date(2029, 6, 30)),
    ("SOFR3M", 4.26, date(2029, 7, 1), date(2049, 6, 30)),
    ("SOFR3M", 5.01, date(2049, 7, 1), None),
]


async def main() -> None:
    async with async_session_maker() as session:
        sec = (
            await session.execute(select(Security).where(Security.symbol == "AQNB"))
        ).scalar_one_or_none()
        if sec is None:
            print("AQNB not found in securities table.")
            return

        await session.execute(
            delete(RateResetSchedule).where(RateResetSchedule.security_id == sec.id)
        )
        for benchmark_type, spread_pct, effective_from, effective_to in AQNB_RULES:
            session.add(
                RateResetSchedule(
                    security_id=sec.id,
                    benchmark_type=benchmark_type,
                    spread_pct=spread_pct,
                    effective_from=effective_from,
                    effective_to=effective_to,
                )
            )

        await session.commit()
        print(f"Seeded {len(AQNB_RULES)} reset schedule rows for AQNB.")


if __name__ == "__main__":
    asyncio.run(main())
