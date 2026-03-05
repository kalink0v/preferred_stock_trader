"""
Fix floating rate params and security fundamentals from Sentian_Floater-FIX-2026-03-06.csv.

This script:
1. Updates floating_rate_params.fixed_rate (from CSV "Fixed Rate" column — the spread
   over the benchmark after conversion), plus benchmark_type, min_rate, max_rate, arrc_value,
   is_pro_rata. Normalizes benchmark type names: TY5Y->T5Y, TY10Y->T10Y.
2. Updates securities.annual_amount and securities.coupon from the CSV.
3. Does NOT touch current_annual_amount (it's a calculated field).
4. Runs only as a one-off script (not a scheduled job).

Usage (from backend/ directory):
    python scripts/fix_floater_params.py
"""

import asyncio
import csv
import logging
import os
import sys
from pathlib import Path

# Ensure backend/ is on the path when run from project root
sys.path.insert(0, str(Path(__file__).parent.parent))

from sqlalchemy import select

from database import async_session_maker
from models.floating_rate_param import FloatingRateParam
from models.security import Security

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# Resolve path to CSV relative to this script's location
CSV_PATH = Path(__file__).parent.parent.parent / "Sentian" / "Sentian_Floater-FIX-2026-03-06.csv"

# Benchmark type names now match the CSV directly (TY5Y, TY10Y, SOFR3M, TB3M)
# No normalization needed — DB uses the same names as the CSV.
BENCHMARK_NORMALIZE: dict[str, str] = {}


def _parse_float(raw: str) -> float | None:
    v = raw.strip().strip('"').replace(",", "")
    if not v:
        return None
    try:
        return float(v)
    except ValueError:
        return None


def _parse_bool(raw: str) -> bool | None:
    v = raw.strip().lower()
    if v in ("true", "1", "yes"):
        return True
    if v in ("false", "0", "no"):
        return False
    return None


def load_csv() -> list[dict]:
    rows = []
    with open(CSV_PATH, newline="", encoding="utf-8-sig") as f:
        # Row 1 is a group-header row ("", "ID", "Fundamentals", "Float" …)
        # Row 2 is the real column header — skip the first line before passing to DictReader
        next(f)  # discard group header line
        reader = csv.DictReader(f)
        for row in reader:
            rows.append(row)
    logger.info("Loaded %d rows from %s", len(rows), CSV_PATH.name)
    return rows


async def run():
    rows = load_csv()

    stats = {
        "securities_updated": 0,
        "frp_updated": 0,
        "frp_created": 0,
        "symbols_not_found": [],
        "fixed_rate_set": 0,
    }

    async with async_session_maker() as session:
        for row in rows:
            symbol = row.get("Symbol", "").strip().strip('"')
            if not symbol:
                continue

            # --- look up security ---
            result = await session.execute(
                select(Security).where(Security.symbol == symbol)
            )
            sec = result.scalar_one_or_none()
            if sec is None:
                stats["symbols_not_found"].append(symbol)
                logger.warning("Symbol not found in DB: %s", symbol)
                continue

            # --- update security fundamentals (annual_amount, coupon) ---
            annual_amount = _parse_float(row.get("Annual Amount", ""))
            coupon = _parse_float(row.get("Coupon", ""))
            sec_changed = False
            if annual_amount is not None and sec.annual_amount != annual_amount:
                sec.annual_amount = annual_amount
                sec_changed = True
            if coupon is not None and sec.coupon != coupon:
                sec.coupon = coupon
                sec_changed = True
            if sec_changed:
                stats["securities_updated"] += 1

            # --- only update floating_rate_params if there's a benchmark ---
            raw_benchmark = row.get("Benchmark", "").strip().strip('"')
            if not raw_benchmark:
                continue  # fixed-rate security, no float params to update

            # Normalize benchmark type
            benchmark_type = BENCHMARK_NORMALIZE.get(raw_benchmark, raw_benchmark)

            # fixed_rate: the spread over benchmark after conversion — from "Fixed Rate" CSV col
            fixed_rate = _parse_float(row.get("Fixed Rate", ""))

            # Parse float fields
            min_rate     = _parse_float(row.get("Min Rate", ""))
            max_rate     = _parse_float(row.get("Max Rate", ""))
            arrc_raw     = row.get("ARRC", "").strip().strip('"')
            arrc_flag    = _parse_bool(arrc_raw)
            arrc_value   = 0.26161 if arrc_flag is True else (0.0 if arrc_flag is False else None)
            pro_rata     = _parse_bool(row.get("Pro Rata", ""))

            # --- upsert floating_rate_params ---
            frp_result = await session.execute(
                select(FloatingRateParam).where(FloatingRateParam.security_id == sec.id)
            )
            frp = frp_result.scalar_one_or_none()

            if frp is None:
                frp = FloatingRateParam(security_id=sec.id)
                session.add(frp)
                stats["frp_created"] += 1
                logger.info("Creating new FloatingRateParam for %s", symbol)
            else:
                stats["frp_updated"] += 1

            frp.benchmark_type = benchmark_type

            # fixed_rate: the spread over benchmark after conversion — from "Fixed Rate" CSV col
            if fixed_rate is not None:
                frp.fixed_rate = fixed_rate
                stats["fixed_rate_set"] += 1
            # fixed_rate: the coupon during fixed period — from "Coupon" CSV col (already set on security)
            # We keep frp.fixed_rate as-is (it already holds the right value from the original import)

            if min_rate is not None:
                frp.min_rate = min_rate
            if max_rate is not None:
                frp.max_rate = max_rate
            if arrc_value is not None:
                frp.arrc_value = arrc_value
            if pro_rata is not None:
                frp.is_pro_rata = pro_rata

        await session.commit()

    logger.info("=== Results ===")
    logger.info("Securities updated (annual_amount/coupon): %d", stats["securities_updated"])
    logger.info("FloatingRateParam rows updated:            %d", stats["frp_updated"])
    logger.info("FloatingRateParam rows created:            %d", stats["frp_created"])
    logger.info("fixed_rate values set:                   %d", stats["fixed_rate_set"])
    if stats["symbols_not_found"]:
        logger.warning("Symbols not found in DB (%d): %s",
                       len(stats["symbols_not_found"]),
                       ", ".join(stats["symbols_not_found"][:20]))


if __name__ == "__main__":
    asyncio.run(run())
