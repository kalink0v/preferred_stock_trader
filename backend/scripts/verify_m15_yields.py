"""
Step 15.5: Compare YTW-suite metrics vs CSV across 20+ securities.

Run from backend directory:
  .venv\\Scripts\\python.exe scripts/verify_m15_yields.py --csv "C:\\path\\to\\reference.csv"
"""

import argparse
import asyncio
import csv
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select

from calculations.batch_cy import run_cy_batch
from database import async_session_maker
from models.calculated_metric import CalculatedMetric
from models.security import Security


@dataclass
class CsvYieldRow:
    cy: Optional[float]
    ytc: Optional[float]
    ytm: Optional[float]
    yt30: Optional[float]
    div30: Optional[float]
    ytw: Optional[float]


def _to_float(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    text = str(value).strip()
    if text == "" or text in {"—", "-", "N/A", "n/a", "None", "null"}:
        return None
    text = text.replace("%", "").replace(",", "")
    try:
        return float(text)
    except ValueError:
        return None


def _pick(row: dict[str, str], names: list[str]) -> Optional[float]:
    for name in names:
        if name in row:
            return _to_float(row.get(name))
    return None


def _load_csv(csv_path: Path) -> dict[str, CsvYieldRow]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        raw_rows = list(csv.reader(f))

    if not raw_rows:
        return {}

    header_idx = None
    for i, row in enumerate(raw_rows[:20]):
        if row and str(row[0]).strip() in {"Symbol", "symbol"}:
            header_idx = i
            break
    if header_idx is None:
        return {}

    header = raw_rows[header_idx]
    body_rows = raw_rows[header_idx + 1 :]

    out: dict[str, CsvYieldRow] = {}
    for values in body_rows:
        if not values:
            continue
        row = {
            header[j]: values[j] if j < len(values) else ""
            for j in range(len(header))
        }
        symbol = (row.get("Symbol") or row.get("symbol") or "").strip()
        if not symbol:
            continue
        out[symbol] = CsvYieldRow(
            cy=_pick(row, ["CY", "cy"]),
            ytc=_pick(row, ["YTC", "ytc", "YTC XIRR", "ytc_xirr"]),
            ytm=_pick(row, ["YTM", "ytm", "YTM XIRR", "ytm_xirr"]),
            yt30=_pick(row, ["YT30", "yt30"]),
            div30=_pick(
                row,
                ["Dividend Until 30 Days", "Dividends Until 30 Days", "dividends_until_30"],
            ),
            ytw=_pick(row, ["YTW", "ytw"]),
        )
    return out


def _diff_ok(db_val: Optional[float], csv_val: Optional[float], tolerance: float) -> bool:
    if db_val is None and csv_val is None:
        return True
    if db_val is None or csv_val is None:
        return False
    return abs(db_val - csv_val) <= tolerance


async def main() -> None:
    parser = argparse.ArgumentParser(description="Verify M15 yield suite vs CSV.")
    parser.add_argument("--csv", type=str, required=True, help="Path to reference CSV.")
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.10,
        help="Allowed absolute diff in percentage points. Default: 0.10",
    )
    parser.add_argument(
        "--min-samples",
        type=int,
        default=20,
        help="Minimum number of CSV-matched symbols to compare. Default: 20",
    )
    parser.add_argument(
        "--print-limit",
        type=int,
        default=30,
        help="Maximum mismatches to print. Default: 30",
    )
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        print(f"CSV not found: {csv_path}")
        return

    csv_map = _load_csv(csv_path)
    print(f"Using CSV: {csv_path}")
    print(f"Loaded CSV rows: {len(csv_map)}")

    async with async_session_maker() as session:
        batch = await run_cy_batch(session)
        await session.commit()
        print(
            f"Batch refreshed: processed={batch['processed']}, updated={batch['updated']}, "
            f"created={batch['created']}, skipped={batch['skipped']}"
        )

        stmt = (
            select(Security, CalculatedMetric)
            .join(CalculatedMetric, CalculatedMetric.security_id == Security.id)
            .order_by(Security.symbol.asc())
        )
        rows = (await session.execute(stmt)).all()

    compared = 0
    mismatches = 0
    printed = 0
    by_rate_type: dict[str, int] = {}

    print("\nSymbol | CY db/csv | YTC db/csv | YTM db/csv | YT30 db/csv | Div30 db/csv | YTW db/csv")
    print("-" * 120)

    for sec, calc in rows:
        csv_row = csv_map.get(sec.symbol)
        if csv_row is None:
            continue

        compared += 1
        rt = sec.rate_type or "NULL"
        by_rate_type[rt] = by_rate_type.get(rt, 0) + 1

        db_cy = float(calc.cy) if calc.cy is not None else None
        db_ytc = float(calc.ytc_xirr) if calc.ytc_xirr is not None else None
        db_ytm = float(calc.ytm_xirr) if calc.ytm_xirr is not None else None
        db_yt30 = float(calc.yt30) if calc.yt30 is not None else None
        db_div30 = (
            float(calc.dividends_until_30) if calc.dividends_until_30 is not None else None
        )
        db_ytw = float(calc.ytw) if calc.ytw is not None else None

        row_ok = all(
            [
                _diff_ok(db_cy, csv_row.cy, args.tolerance),
                _diff_ok(db_ytc, csv_row.ytc, args.tolerance),
                _diff_ok(db_ytm, csv_row.ytm, args.tolerance),
                _diff_ok(db_yt30, csv_row.yt30, args.tolerance),
                _diff_ok(db_div30, csv_row.div30, args.tolerance),
                _diff_ok(db_ytw, csv_row.ytw, args.tolerance),
            ]
        )
        if not row_ok:
            mismatches += 1
            if printed < args.print_limit:
                printed += 1
                print(
                    f"{sec.symbol:<8} | "
                    f"{db_cy} / {csv_row.cy} | "
                    f"{db_ytc} / {csv_row.ytc} | "
                    f"{db_ytm} / {csv_row.ytm} | "
                    f"{db_yt30} / {csv_row.yt30} | "
                    f"{db_div30} / {csv_row.div30} | "
                    f"{db_ytw} / {csv_row.ytw}"
                )

    print("\nSummary")
    print(f"- Compared symbols with CSV rows: {compared}")
    print(f"- Mismatched symbols: {mismatches}")
    print(f"- Tolerance: {args.tolerance}")
    print("- Compared by rate_type:")
    for key in sorted(by_rate_type):
        print(f"  - {key}: {by_rate_type[key]}")

    if compared < args.min_samples:
        print(f"\nWARNING: compared={compared} is below min-samples={args.min_samples}")


if __name__ == "__main__":
    asyncio.run(main())
