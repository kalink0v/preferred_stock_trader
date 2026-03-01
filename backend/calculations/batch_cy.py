"""
Batch Current Yield and Accumulated/Stripped calculations.

Step 11.3: Compute CY for all securities and store in calculated_metrics.
Step 11.7: CY selection logic — CY_FIXED for fixed, CY_DIV for floating with dividend.
Step 12.7: Compute accumulated_dividend, last_stripped, par_stripped_pct, cy_stripped.
"""

from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from calculations.accumulated_dividend import (
    accumulated_dividend,
    get_payment_dates_from_distribution,
)
from calculations.current_yield import cy_div, cy_fixed, cy_stripped, is_floating, select_cy
from calculations.stripped_price import last_stripped, par_stripped_pct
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

    today = date.today()

    # Load dividends: security_id -> (amount, frequency, ex_date)
    # One row per security; dividends ordered by ex_date desc (most recent first)
    div_result = await db.execute(
        select(
            Dividend.security_id,
            Dividend.amount,
            Dividend.frequency,
            Dividend.ex_date,
        ).order_by(Dividend.ex_date.desc())
    )
    div_rows = div_result.all()

    div_by_sec: dict[int, tuple[float | None, int | None, date | None]] = {}
    for security_id, amount, freq, ex_dt in div_rows:
        if security_id not in div_by_sec:
            div_by_sec[security_id] = (
                float(amount) if amount is not None else None,
                freq,
                ex_dt,
            )

    # Load NEXT ex-date (ex_date > today, smallest) for edge case: "between ex and payment"
    # We need the ex_date of the dividend we're WAITING for (payment = next_pay).
    # That dividend has ex_date > today. Only zero out when next_ex <= today < next_pay.
    next_ex_result = await db.execute(
        select(Dividend.security_id, Dividend.ex_date)
        .where(Dividend.ex_date > today)
        .order_by(Dividend.ex_date.asc())
    )
    next_ex_rows = next_ex_result.all()
    next_ex_by_sec: dict[int, date] = {}
    for security_id, ex_dt in next_ex_rows:
        if security_id not in next_ex_by_sec:
            next_ex_by_sec[security_id] = ex_dt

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

        div_amt, div_freq, div_ex_date = div_by_sec.get(sec.id, (None, None, None))
        freq = div_freq if div_freq is not None else sec.frequency
        has_dividend = div_amt is not None and div_amt > 0 and freq is not None and freq > 0

        cy_fixed_val = cy_fixed(sec.annual_amount, last_price)
        cy_div_val = cy_div(div_amt, freq, last_price) if has_dividend else None

        cy_val = select_cy(sec_is_floating, has_dividend, cy_fixed_val, cy_div_val)

        # Step 12.7: Accumulated dividend, stripped price, par stripped %, CY stripped
        last_pay, next_pay = get_payment_dates_from_distribution(
            sec.distribution_dates, today
        )
        per_period = (
            (sec.annual_amount / freq) if sec.annual_amount and freq and freq > 0 else None
        )
        # Edge case: no accrual between ex-date and payment date (FORMULAS.md).
        # next_ex = ex_date of the dividend we're WAITING for (payment = next_pay).
        # That dividend has ex_date > today (we haven't passed it yet). When we pass it,
        # we're "between" until payment. So we use the NEXT upcoming ex_date.
        next_ex = next_ex_by_sec.get(sec.id) if next_pay and next_pay > today else None

        acc_div = accumulated_dividend(
            last_pay,
            next_pay,
            per_period,
            as_of_date=today,
            next_ex_date=next_ex,
            is_suspended=sec.is_suspended,
        )
        stripped = last_stripped(last_price, acc_div) if acc_div is not None else last_stripped(last_price, 0.0)
        par_stripped = par_stripped_pct(stripped, sec.par) if stripped is not None else None
        # Annual distribution: fixed = annual_amount; floating = dividend * frequency
        ann_dist = sec.annual_amount if not sec_is_floating else (div_amt * freq if has_dividend and div_amt and freq else sec.annual_amount)
        cy_stripped_val = (
            cy_stripped(ann_dist, acc_div, stripped)
            if stripped and stripped > 0
            else None
        )

        # Skip only if we have nothing to store (no yield, no stripped metrics)
        has_cy = cy_val is not None or cy_fixed_val is not None or cy_div_val is not None
        has_stripped = acc_div is not None or stripped is not None or par_stripped is not None or cy_stripped_val is not None
        if not has_cy and not has_stripped:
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
            cm.accumulated_dividend = acc_div
            cm.last_stripped = stripped
            cm.par_stripped_pct = par_stripped
            cm.cy_stripped = cy_stripped_val
            updated += 1
        else:
            db.add(
                CalculatedMetric(
                    security_id=sec.id,
                    cy_fixed=cy_fixed_val,
                    cy_div=cy_div_val,
                    cy=cy_val,
                    accumulated_dividend=acc_div,
                    last_stripped=stripped,
                    par_stripped_pct=par_stripped,
                    cy_stripped=cy_stripped_val,
                )
            )
            created += 1

    return {
        "processed": processed,
        "updated": updated,
        "created": created,
        "skipped": skipped,
    }
