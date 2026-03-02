"""
Step 14.8: Verify floating-rate CY and YTC/YTM against CSV.

Run from backend directory:
  python scripts/verify_m14_floating.py --csv "C:\\path\\to\\Screener_fullDB_filled_with_data_24.02.2026.csv"

What this does:
1) Runs the batch calculation to refresh calculated_metrics.
2) Loads CSV reference values by symbol.
3) For floating-rate securities, compares:
   - CY (selected) vs CSV CY
   - YTC XIRR vs CSV YTC
   - YTM XIRR vs CSV YTM
4) Also validates CY_FLOAT formula from live DB inputs:
   CY_FLOAT = (benchmark + spread) * par / last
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
from calculations.current_yield import classify_rate_regime, is_variable_rate_regime
from database import async_session_maker
from models.calculated_metric import CalculatedMetric
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.security import Security


@dataclass
class CsvRow:
    cy: Optional[float]
    ytc: Optional[float]
    ytm: Optional[float]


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


def _load_csv(csv_path: Path) -> dict[str, CsvRow]:
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        raw_rows = list(csv.reader(f))

    if not raw_rows:
        return {}

    header_idx = None
    for i, row in enumerate(raw_rows[:10]):
        if row and str(row[0]).strip() == "Symbol":
            header_idx = i
            break

    if header_idx is None:
        return {}

    header = raw_rows[header_idx]
    body_rows = raw_rows[header_idx + 1 :]
    out: dict[str, CsvRow] = {}

    for values in body_rows:
        if not values:
            continue
        row = {
            header[j]: values[j] if j < len(values) else ""
            for j in range(len(header))
        }
        symbol = (row.get("Symbol") or "").strip()
        if not symbol:
            continue
        out[symbol] = CsvRow(
            cy=_to_float(row.get("CY")),
            ytc=_to_float(row.get("YTC")),
            ytm=_to_float(row.get("YTM")),
        )

    return out


def _resolve_csv_path(csv_arg: Optional[str]) -> Optional[Path]:
    if csv_arg:
        p = Path(csv_arg)
        return p if p.exists() else None

    candidates = [
        Path(__file__).resolve().parents[2]
        / "Sentian"
        / "Screener"
        / "Screener_fullDB_filled_with_data_24.02.2026.csv",
        Path(__file__).resolve().parents[3]
        / "Sentian"
        / "Screener"
        / "Screener_fullDB_filled_with_data_24.02.2026.csv",
    ]
    for c in candidates:
        if c.exists():
            return c
    return None


async def main() -> None:
    parser = argparse.ArgumentParser(description="Verify M14 floating metrics against CSV.")
    parser.add_argument(
        "--csv",
        type=str,
        default=None,
        help="Absolute or relative path to Screener CSV file.",
    )
    parser.add_argument(
        "--tolerance",
        type=float,
        default=0.05,
        help="Allowed absolute diff in percentage points. Default: 0.05",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=50,
        help="Max floating symbols to print in detail. Default: 50",
    )
    args = parser.parse_args()

    csv_path = _resolve_csv_path(args.csv)
    if csv_path is None:
        print("CSV file not found.")
        print(
            "Pass path explicitly, e.g.: "
            'python scripts/verify_m14_floating.py --csv "C:\\path\\to\\Screener_fullDB_filled_with_data_24.02.2026.csv"'
        )
        return

    csv_map = _load_csv(csv_path)
    print(f"Using CSV: {csv_path}")
    print(f"Loaded CSV rows: {len(csv_map)}")

    async with async_session_maker() as session:
        # Refresh computed values.
        batch = await run_cy_batch(session)
        await session.commit()
        print(
            f"Batch refreshed: processed={batch['processed']}, updated={batch['updated']}, "
            f"created={batch['created']}, skipped={batch['skipped']}"
        )

        stmt = (
            select(Security, FloatingRateParam, Price, CalculatedMetric)
            .join(FloatingRateParam, FloatingRateParam.security_id == Security.id)
            .outerjoin(Price, Price.security_id == Security.id)
            .outerjoin(CalculatedMetric, CalculatedMetric.security_id == Security.id)
            .order_by(Security.symbol.asc())
        )
        rows = (await session.execute(stmt)).all()

        checked = 0
        with_csv = 0
        mismatches = 0
        printed = 0
        by_rate_type: dict[str, int] = {}
        by_regime: dict[str, int] = {}
        mismatch_by_rate_type: dict[str, int] = {}
        mismatch_by_regime: dict[str, int] = {}
        spot_symbols = {"ABRpF", "ADAML"}
        spot_rows: list[str] = []

        print("\nSymbol | CY db/csv | YTC db/csv | YTM db/csv | CY_FLOAT formula check")
        print("-" * 90)

        for sec, frp, price, calc in rows:
            regime = classify_rate_regime(
                rate_type=sec.rate_type,
                fi_type=sec.fi_type,
                benchmark_type=frp.benchmark_type if frp else None,
                call_date=sec.call_date,
            )
            if not is_variable_rate_regime(regime):
                continue
            checked += 1
            rt = sec.rate_type or "NULL"
            by_rate_type[rt] = by_rate_type.get(rt, 0) + 1
            by_regime[regime] = by_regime.get(regime, 0) + 1

            csv_row = csv_map.get(sec.symbol)
            if csv_row is None:
                continue
            with_csv += 1

            db_cy = float(calc.cy) if calc and calc.cy is not None else None
            db_ytc = float(calc.ytc_xirr) if calc and calc.ytc_xirr is not None else None
            db_ytm = float(calc.ytm_xirr) if calc and calc.ytm_xirr is not None else None

            # CY_FLOAT formula sanity from available DB inputs.
            formula_cy_float = None
            if (
                price
                and price.last is not None
                and float(price.last) > 0
                and sec.par is not None
                and frp.benchmark_rate is not None
                and frp.fixed_spread is not None
            ):
                formula_cy_float = (
                    ((float(frp.benchmark_rate) + float(frp.fixed_spread)) / 100.0)
                    * float(sec.par)
                    / float(price.last)
                    * 100.0
                )

            cy_ok = (
                db_cy is not None
                and csv_row.cy is not None
                and abs(db_cy - csv_row.cy) <= args.tolerance
            )
            ytc_ok = (
                (db_ytc is None and csv_row.ytc is None)
                or (
                    db_ytc is not None
                    and csv_row.ytc is not None
                    and abs(db_ytc - csv_row.ytc) <= args.tolerance
                )
            )
            ytm_ok = (
                (db_ytm is None and csv_row.ytm is None)
                or (
                    db_ytm is not None
                    and csv_row.ytm is not None
                    and abs(db_ytm - csv_row.ytm) <= args.tolerance
                )
            )
            formula_ok = (
                formula_cy_float is None
                or calc is None
                or calc.cy_float is None
                or abs(float(calc.cy_float) - formula_cy_float) <= args.tolerance
            )

            row_ok = cy_ok and ytc_ok and ytm_ok and formula_ok
            if not row_ok:
                mismatches += 1
                mismatch_by_rate_type[rt] = mismatch_by_rate_type.get(rt, 0) + 1
                mismatch_by_regime[regime] = mismatch_by_regime.get(regime, 0) + 1
                if printed < args.limit:
                    printed += 1
                    print(
                        f"{sec.symbol:<8} | "
                        f"{db_cy} / {csv_row.cy} | "
                        f"{db_ytc} / {csv_row.ytc} | "
                        f"{db_ytm} / {csv_row.ytm} | "
                        f"{float(calc.cy_float) if calc and calc.cy_float is not None else None} / {formula_cy_float}"
                    )
            if sec.symbol in spot_symbols:
                spot_rows.append(
                    f"{sec.symbol}: rate_type={sec.rate_type}, regime={regime}, "
                    f"db(cy/ytc/ytm)=({db_cy},{db_ytc},{db_ytm}) csv=({csv_row.cy},{csv_row.ytc},{csv_row.ytm})"
                )

        print("\nSummary")
        print(f"- Floating symbols checked: {checked}")
        print(f"- Floating symbols with CSV row: {with_csv}")
        print(f"- Mismatched rows: {mismatches}")
        print(f"- Tolerance: {args.tolerance}")
        print("\nChecked by rate_type:")
        for key in sorted(by_rate_type):
            print(f"- {key}: {by_rate_type[key]}")
        print("\nChecked by regime:")
        for key in sorted(by_regime):
            print(f"- {key}: {by_regime[key]}")
        print("\nMismatches by rate_type:")
        for key in sorted(mismatch_by_rate_type):
            print(f"- {key}: {mismatch_by_rate_type[key]}")
        print("\nMismatches by regime:")
        for key in sorted(mismatch_by_regime):
            print(f"- {key}: {mismatch_by_regime[key]}")
        if spot_rows:
            print("\nSpot checks:")
            for row in spot_rows:
                print(f"- {row}")


if __name__ == "__main__":
    asyncio.run(main())
