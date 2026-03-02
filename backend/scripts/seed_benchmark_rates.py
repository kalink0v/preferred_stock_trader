"""
Seed benchmark_rates with a manually sourced FRED rate.

Step 14.2: Seed benchmark_rates table with current SOFR rate.

Run from backend directory:
  python scripts/seed_benchmark_rates.py --benchmark SOFR --date 2026-02-26 --rate 3.67
"""

import argparse
import asyncio
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from database import async_session_maker
from models.benchmark_rate import BenchmarkRate


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Insert or update one benchmark rate row."
    )
    parser.add_argument(
        "--benchmark",
        default="SOFR",
        help="Benchmark type (e.g. SOFR, SOFR3M, T5Y, T10Y, PRIME). Default: SOFR",
    )
    parser.add_argument(
        "--date",
        dest="rate_date",
        required=True,
        help="Rate date in YYYY-MM-DD format (from FRED observation date).",
    )
    parser.add_argument(
        "--rate",
        type=float,
        required=True,
        help="Rate value as percentage (e.g. 3.67 means 3.67%%).",
    )
    parser.add_argument(
        "--source",
        default="manual",
        help='Source tag for row metadata. Default: "manual".',
    )
    return parser.parse_args()


async def upsert_benchmark_rate(
    *,
    benchmark_type: str,
    rate_date: date,
    rate_value: float,
    source: str,
) -> str:
    """
    Upsert one benchmark rate row by (benchmark_type, rate_date).

    Returns:
        "inserted" or "updated".
    """
    async with async_session_maker() as session:
        existing_result = await session.execute(
            select(BenchmarkRate).where(
                BenchmarkRate.benchmark_type == benchmark_type,
                BenchmarkRate.rate_date == rate_date,
            )
        )
        existing = existing_result.scalar_one_or_none()

        if existing:
            existing.rate_value = rate_value
            existing.source = source
            action = "updated"
        else:
            session.add(
                BenchmarkRate(
                    benchmark_type=benchmark_type,
                    rate_date=rate_date,
                    rate_value=rate_value,
                    source=source,
                )
            )
            action = "inserted"

        await session.commit()
        return action


async def main() -> None:
    args = parse_args()

    if args.rate < 0:
        raise ValueError("Rate must be non-negative.")

    rate_date = date.fromisoformat(args.rate_date)
    benchmark_type = args.benchmark.strip().upper()

    action = await upsert_benchmark_rate(
        benchmark_type=benchmark_type,
        rate_date=rate_date,
        rate_value=args.rate,
        source=args.source,
    )

    print(
        f"{action.upper()}: benchmark_type={benchmark_type}, "
        f"rate_date={rate_date.isoformat()}, rate_value={args.rate:.4f}, source={args.source}"
    )


if __name__ == "__main__":
    asyncio.run(main())
