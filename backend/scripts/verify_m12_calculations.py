"""
Step 12.8: Verify Accumulated Dividend, Last Stripped, Par Stripped %, CY Stripped.

Run from backend directory (with venv activated):
  python scripts/verify_m12_calculations.py

Or: .venv\\Scripts\\python.exe scripts/verify_m12_calculations.py

1. Runs the batch calculation to ensure calculated_metrics are up to date.
2. Prints values for 5-10 securities in a table for comparison with your CSV.
3. Compare the output to your CSV columns: Accumulated Dividend, Last Stripped,
   Par Stripped %, CY Stripped.
"""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from calculations.batch_cy import run_cy_batch
from database import async_session_maker
from models.calculated_metric import CalculatedMetric
from models.price import Price
from models.security import Security

# Preferred symbols for verification (seed + common from import)
VERIFY_SYMBOLS = ["ABRpD", "ABRpE", "ABRpF", "ACGLN", "ACGLO"]


def _fmt(v, decimals: int = 4) -> str:
    if v is None:
        return "—"
    if isinstance(v, (int, float)):
        return f"{v:.{decimals}f}".rstrip("0").rstrip(".")
    return str(v)


async def main() -> None:
    print("Step 12.8: Verifying Accumulated Dividend, Last Stripped, Par Stripped %, CY Stripped")
    print("=" * 90)

    async with async_session_maker() as session:
        # 1. Run batch calculation
        print("\n1. Running batch calculation...")
        result = await run_cy_batch(session)
        print(f"   Processed: {result['processed']}, Updated: {result['updated']}, Created: {result['created']}, Skipped: {result['skipped']}")

        # 2. Fetch securities to verify (prioritize VERIFY_SYMBOLS, then up to 5 more)
        stmt = (
            select(Security, Price, CalculatedMetric)
            .outerjoin(Price, Security.id == Price.security_id)
            .outerjoin(CalculatedMetric, Security.id == CalculatedMetric.security_id)
            .where(Security.symbol.in_(VERIFY_SYMBOLS))
        )
        rows = (await session.execute(stmt)).all()

        # If we have fewer than 5 from preferred list, add more
        if len(rows) < 5:
            extra_stmt = (
                select(Security, Price, CalculatedMetric)
                .outerjoin(Price, Security.id == Price.security_id)
                .outerjoin(CalculatedMetric, Security.id == CalculatedMetric.security_id)
                .where(Security.symbol.notin_(VERIFY_SYMBOLS))
                .limit(10 - len(rows))
            )
            rows = list(rows) + list((await session.execute(extra_stmt)).all())

        if not rows:
            print("\nNo securities found. Run import_csv.py first.")
            return

        print(f"\n2. Sample of {len(rows)} securities for CSV comparison:\n")
        print(f"{'Symbol':<10} {'Last':>8} {'Accum Div':>10} {'Last Str':>10} {'Par Str %':>10} {'CY Str':>8} {'CY':>8}")
        print("-" * 90)

        for sec, price, calc in rows:
            last = float(price.last) if price and price.last else None
            acc = float(calc.accumulated_dividend) if calc and calc.accumulated_dividend is not None else None
            stripped = float(calc.last_stripped) if calc and calc.last_stripped is not None else None
            par_pct = float(calc.par_stripped_pct) if calc and calc.par_stripped_pct is not None else None
            cy_str = float(calc.cy_stripped) if calc and calc.cy_stripped is not None else None
            cy = float(calc.cy) if calc and calc.cy is not None else None

            par_str = f"{par_pct:.2f}%" if par_pct is not None else "—"
            cy_str_fmt = f"{cy_str:.2f}%" if cy_str is not None else "—"
            cy_fmt = f"{cy:.2f}%" if cy is not None else "—"
            print(
                f"{sec.symbol:<10} "
                f"{_fmt(last, 2):>8} "
                f"{_fmt(acc, 4):>10} "
                f"{_fmt(stripped, 2):>10} "
                f"{par_str:>10} "
                f"{cy_str_fmt:>8} "
                f"{cy_fmt:>8}"
            )

        print("\n" + "=" * 90)
        print("Compare the above to your CSV columns: Accumulated Dividend, Last Stripped,")
        print("Par Stripped %, CY Stripped. Values should match (or be very close).")
        print("Note: Accumulated Dividend changes daily; CSV may have been generated on a different date.")


if __name__ == "__main__":
    asyncio.run(main())
