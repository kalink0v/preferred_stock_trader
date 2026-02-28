"""
Batch Current Yield calculation.

Step 11.3: Compute CY for all securities and store in calculated_metrics.
Step 11.7: CY selection logic — CY_FIXED for fixed, CY_DIV for floating with dividend.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from calculations.current_yield import cy_div, cy_fixed, is_floating, select_cy
from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.security import Security


async def run_cy_batch(db: AsyncSession) -> dict[str, int]:
    """
    Compute CY for all securities using selection logic (Step 11.7).
    Fixed -> CY_FIXED. Floating + dividend -> CY_DIV. Floating, no dividend -> None (CY_FLOAT in M14).
    """
    # Load all securities with price
    stmt = select(Security, Price).outerjoin(Price, Security.id == Price.security_id)
    result = await db.execute(stmt)
    sec_price_rows = result.all()

    # Load floating_rate_params: security_id -> frp
    frp_result = await db.execute(select(FloatingRateParam))
    frp_by_sec = {r.security_id: r for r in frp_result.scalars().all()}

    # Load dividends: security_id -> (amount, frequency)
    # One row per security in import; dividends ordered by ex_date desc
    div_result = await db.execute(
        select(Dividend.security_id, Dividend.amount, Dividend.frequency).order_by(
            Dividend.ex_date.desc()
        )
    )
    div_rows = div_result.all()

    div_by_sec: dict[int, tuple[float | None, int | None]] = {}
    for security_id, amount, freq in div_rows:
        if security_id not in div_by_sec:
            div_by_sec[security_id] = (float(amount) if amount is not None else None, freq)

    processed = 0
    updated = 0
    created = 0
    skipped = 0

    for sec, price in sec_price_rows:
        last_price = price.last if price else None
        if last_price is None or last_price <= 0:
            skipped += 1
            continue

        frp = frp_by_sec.get(sec.id)
        sec_is_floating = is_floating(
            sec.fi_type,
            frp.benchmark_type if frp else None,
            sec.call_date,
        )

        div_amt, div_freq = div_by_sec.get(sec.id, (None, None))
        freq = div_freq if div_freq is not None else sec.frequency
        has_dividend = div_amt is not None and div_amt > 0 and freq is not None and freq > 0

        cy_fixed_val = cy_fixed(sec.annual_amount, last_price)
        cy_div_val = cy_div(div_amt, freq, last_price) if has_dividend else None

        cy_val = select_cy(sec_is_floating, has_dividend, cy_fixed_val, cy_div_val)

        if cy_val is None and cy_fixed_val is None and cy_div_val is None:
            skipped += 1
            continue

        processed += 1

        existing = await db.execute(
            select(CalculatedMetric).where(CalculatedMetric.security_id == sec.id)
        )
        cm = existing.scalar_one_or_none()

        if cm:
            cm.cy_fixed = cy_fixed_val
            cm.cy_div = cy_div_val
            cm.cy = cy_val
            updated += 1
        else:
            db.add(
                CalculatedMetric(
                    security_id=sec.id,
                    cy_fixed=cy_fixed_val,
                    cy_div=cy_div_val,
                    cy=cy_val,
                )
            )
            created += 1

    return {
        "processed": processed,
        "updated": updated,
        "created": created,
        "skipped": skipped,
    }
