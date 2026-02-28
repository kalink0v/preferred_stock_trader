"""
Seed script: insert 5 test preferred stocks (Step 6.8).

Run from backend directory: python scripts/seed_test_data.py

Data from project docs (FORMULAS.md, API_PLAN.md, PAGES_SPEC.md).
"""

import asyncio
import sys
from pathlib import Path

# Add backend to path so imports work when run as script
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from database import async_session_maker
from models.security import Security

SEED_SECURITIES = [
    {
        "symbol": "ABRpD",
        "company_name": "Arbor Realty Trust, Inc. 6.375% Series D Cumulative Redeemable Preferred Stock, Liquidation Preference $25.00 per Share",
        "par": 25.0,
        "coupon": 6.375,
        "annual_amount": 1.5938,
        "security_type": "Traditional Preferred Stock, PFD",
        "exchange": "XNYS",
        "sector": "MORTGAGE",
        "is_cumulative": True,
        "frequency": 4,
    },
    {
        "symbol": "ABRpE",
        "company_name": "Arbor Realty Trust, Inc. 6.25% Series E Cumulative Redeemable Preferred Stock, Liquidation Preference $25.00 per Share",
        "par": 25.0,
        "coupon": 6.25,
        "annual_amount": 1.5625,
        "security_type": "Traditional Preferred Stock, PFD",
        "exchange": "XNYS",
        "sector": "MORTGAGE",
        "is_cumulative": True,
        "frequency": 4,
    },
    {
        "symbol": "ABRpF",
        "company_name": "Arbor Realty Trust, Inc. 5.442% Series F Fixed-to-Floating Rate Cumulative Redeemable Preferred Stock, Liquidation Preference $25.00 per Share",
        "par": 25.0,
        "coupon": 5.442,
        "annual_amount": 1.3605,
        "security_type": "Traditional Preferred Stock, PFD",
        "exchange": "XNYS",
        "sector": "MORTGAGE",
        "is_cumulative": True,
        "frequency": 4,
    },
    {
        "symbol": "ACGLN",
        "company_name": "Arch Capital Group Ltd. 8% Senior Notes due 2036",
        "par": 25.0,
        "coupon": 8.0,
        "annual_amount": 2.0,
        "security_type": "Exchange-Traded Debt, ETD",
        "exchange": "XNYS",
        "sector": "INSURANCE",
        "is_cumulative": True,
        "frequency": 4,
    },
    {
        "symbol": "ACGLO",
        "company_name": "Arch Capital Group Ltd. 7.25% Senior Notes due 2029",
        "par": 25.0,
        "coupon": 7.25,
        "annual_amount": 1.8125,
        "security_type": "Exchange-Traded Debt, ETD",
        "exchange": "XNYS",
        "sector": "INSURANCE",
        "is_cumulative": True,
        "frequency": 4,
    },
]


async def seed() -> None:
    """Insert 5 test securities. Skips symbols that already exist."""
    async with async_session_maker() as session:
        for data in SEED_SECURITIES:
            result = await session.execute(
                select(Security).where(Security.symbol == data["symbol"])
            )
            existing = result.scalar_one_or_none()
            if existing:
                print(f"  Skip {data['symbol']} (already exists)")
                continue

            security = Security(**data)
            session.add(security)
            print(f"  Insert {data['symbol']}")

        await session.commit()
        print("Done.")


async def main() -> None:
    print("Seeding 5 test securities...")
    await seed()

    # Verify count
    async with async_session_maker() as session:
        result = await session.execute(select(Security))
        securities = result.scalars().all()
        print(f"Total securities in table: {len(securities)}")


if __name__ == "__main__":
    asyncio.run(main())
