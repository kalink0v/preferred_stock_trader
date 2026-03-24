"""
Phase 1: trace accumulated_dividend inputs for specific symbols (read-only).
Run from backend/: python scripts/trace_accumulated_phase1.py
"""

from __future__ import annotations

import asyncio
import json
import sys
from datetime import date
from pathlib import Path
from typing import Any, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from calculations.accumulated_dividend import (
    accumulated_dividend,
    default_days_in_ex_period,
    get_ex_dates_for_accrual,
    resolve_days_in_ex_period,
)
from calculations.batch_cy import _active_reset_rule, _fixed_per_period
from calculations.current_yield import (
    RATE_REGIME_FLOATING,
    RATE_REGIME_RESET_5Y,
    classify_rate_regime,
)
from calculations.floating_rate import (
    current_annual_amount_floating,
    effective_floating_rate,
    effective_reset_rate,
    per_period_dividend_floating,
    reset_period_start,
)
from database import async_session_maker
from models.benchmark_rate import BenchmarkRate
from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.rate_reset_schedule import RateResetSchedule
from models.security import Security

TARGET_SYMBOLS = ["ECCV", "JXNpA", "CIMpA", "CIMpB", "CIMpC"]


def _period_length_source(
    last_ex: Optional[date],
    next_ex: Optional[date],
    frequency: Optional[int],
    resolved_days: Optional[int],
) -> str:
    if last_ex is None or resolved_days is None:
        return "n/a"
    if next_ex is not None and next_ex > last_ex:
        cal = (next_ex - last_ex).days
        if cal == resolved_days:
            return "calendar"
    if default_days_in_ex_period(frequency) == resolved_days:
        return "default"
    return "mixed"


async def trace(session: AsyncSession, symbols: list[str]) -> list[dict[str, Any]]:
    today = date.today()

    stmt = (
        select(Security, Price)
        .outerjoin(Price, Security.id == Price.security_id)
        .where(Security.symbol.in_(symbols))
    )
    result = await session.execute(stmt)
    sec_price_rows = result.all()
    found_symbols = {sec.symbol for sec, _ in sec_price_rows}

    frp_result = await session.execute(select(FloatingRateParam))
    frp_by_sec = {r.security_id: r for r in frp_result.scalars().all()}

    reset_result = await session.execute(
        select(RateResetSchedule).order_by(
            RateResetSchedule.security_id.asc(),
            RateResetSchedule.effective_from.desc(),
        )
    )
    reset_rules_by_sec: dict[int, list[RateResetSchedule]] = {}
    for rule in reset_result.scalars().all():
        reset_rules_by_sec.setdefault(rule.security_id, []).append(rule)

    benchmark_result = await session.execute(
        select(BenchmarkRate).order_by(BenchmarkRate.rate_date.desc())
    )
    benchmark_rows = benchmark_result.scalars().all()
    latest_benchmark_by_type: dict[str, float] = {}
    for row in benchmark_rows:
        if row.benchmark_type not in latest_benchmark_by_type:
            latest_benchmark_by_type[row.benchmark_type] = float(row.rate_value)

    div_result = await session.execute(
        select(
            Dividend.security_id,
            Dividend.amount,
            Dividend.frequency,
            Dividend.ex_date,
        ).order_by(Dividend.ex_date.desc())
    )
    div_by_sec: dict[int, tuple[float | None, int | None, date | None]] = {}
    for security_id, amount, freq, ex_dt in div_result.all():
        if security_id not in div_by_sec:
            div_by_sec[security_id] = (
                float(amount) if amount is not None else None,
                freq,
                ex_dt,
            )

    ex_dates_result = await session.execute(
        select(Dividend.security_id, Dividend.ex_date).order_by(
            Dividend.security_id.asc(),
            Dividend.ex_date.asc(),
        )
    )
    ex_dates_by_sec: dict[int, list[date]] = {}
    for security_id, ex_dt in ex_dates_result.all():
        ex_dates_by_sec.setdefault(security_id, []).append(ex_dt)

    cm_result = await session.execute(select(CalculatedMetric))
    cm_by_sec = {cm.security_id: cm for cm in cm_result.scalars().all()}

    rows_out: list[dict[str, Any]] = []

    for sym in symbols:
        if sym not in found_symbols:
            rows_out.append(
                {
                    "symbol": sym,
                    "error": "not_found_in_securities",
                }
            )
            continue

    for sec, price in sec_price_rows:
        last_price = price.last if price else None
        frp = frp_by_sec.get(sec.id)
        reset_rules = reset_rules_by_sec.get(sec.id, [])
        regime_today = classify_rate_regime(
            rate_type=sec.rate_type,
            fi_type=sec.fi_type,
            benchmark_type=frp.benchmark_type if frp else None,
            call_date=sec.call_date,
            as_of_date=today,
        )

        _div_amt, div_freq, _div_ex_date = div_by_sec.get(sec.id, (None, None, None))
        freq = div_freq if div_freq is not None else sec.frequency

        t5y_rate_live = latest_benchmark_by_type.get("TY5Y")
        if (
            t5y_rate_live is None
            and frp
            and frp.benchmark_rate is not None
            and frp.benchmark_type == "TY5Y"
        ):
            t5y_rate_live = float(frp.benchmark_rate)

        def _resolve_benchmark_rate(benchmark_type: Optional[str]) -> Optional[float]:
            if not benchmark_type:
                return None
            rate_val = latest_benchmark_by_type.get(benchmark_type)
            if rate_val is None and frp and frp.benchmark_rate is not None and frp.benchmark_type == benchmark_type:
                rate_val = float(frp.benchmark_rate)
            return rate_val

        def _floating_inputs_for_date(as_of_date: date) -> tuple[Optional[str], Optional[float]]:
            rule = _active_reset_rule(reset_rules, as_of_date)
            bench = (
                rule.benchmark_type
                if rule and rule.benchmark_type
                else (frp.benchmark_type if frp else None)
            )
            spread = (
                float(rule.spread_pct)
                if rule is not None and rule.spread_pct is not None
                else (
                    float(frp.fixed_rate)
                    if frp and frp.fixed_rate is not None
                    else None
                )
            )
            return bench, spread

        current_annual_amount_val = sec.annual_amount
        if regime_today == RATE_REGIME_FLOATING and frp:
            amt_benchmark_type, amt_spread = _floating_inputs_for_date(today)
            effective_rate = effective_floating_rate(
                benchmark_rate=_resolve_benchmark_rate(amt_benchmark_type),
                fixed_rate=amt_spread,
                arrc_value=float(frp.arrc_value) if frp.arrc_value is not None else None,
                min_rate=float(frp.min_rate) if frp.min_rate is not None else None,
                max_rate=float(frp.max_rate) if frp.max_rate is not None else None,
            )
            current_annual_amount_val = current_annual_amount_floating(
                effective_rate=effective_rate,
                par=float(sec.par) if sec.par is not None else None,
            )
        elif regime_today == RATE_REGIME_RESET_5Y and frp:
            _ = reset_period_start(sec.call_date, today, interval_years=5)
            reset_rate = effective_reset_rate(
                benchmark_rate=t5y_rate_live,
                fixed_rate=float(frp.fixed_rate) if frp and frp.fixed_rate is not None else None,
                min_rate=float(frp.min_rate) if frp.min_rate is not None else None,
                max_rate=float(frp.max_rate) if frp.max_rate is not None else None,
            )
            current_annual_amount_val = current_annual_amount_floating(
                effective_rate=reset_rate,
                par=float(sec.par) if sec.par is not None else None,
            )

        last_ex, next_ex = get_ex_dates_for_accrual(
            sec.distribution_dates,
            today,
            ex_dates_from_db=ex_dates_by_sec.get(sec.id),
        )
        days_in_current_period = (
            resolve_days_in_ex_period(last_ex, next_ex, freq) if last_ex is not None else None
        )
        per_period_fixed = _fixed_per_period(sec.annual_amount, freq)
        per_period_for_accrual = per_period_fixed
        if regime_today == RATE_REGIME_FLOATING:
            per_period_for_accrual = per_period_dividend_floating(
                current_annual_amount=float(current_annual_amount_val)
                if current_annual_amount_val is not None
                else None,
                frequency=freq,
                is_pro_rata=bool(frp and frp.is_pro_rata),
                day_count_convention=frp.day_count_convention if frp else None,
                days_in_period=days_in_current_period,
            )
        elif regime_today == RATE_REGIME_RESET_5Y:
            per_period_for_accrual = per_period_dividend_floating(
                current_annual_amount=float(current_annual_amount_val)
                if current_annual_amount_val is not None
                else None,
                frequency=freq,
                is_pro_rata=False,
                day_count_convention=None,
                days_in_period=None,
            )

        acc_div = accumulated_dividend(
            last_ex,
            per_period_for_accrual,
            as_of_date=today,
            next_ex_date=next_ex,
            frequency=freq,
            is_suspended=sec.is_suspended,
        )

        cm = cm_by_sec.get(sec.id)
        ex_rows = ex_dates_by_sec.get(sec.id, [])

        days_elapsed = (today - last_ex).days if last_ex else None

        rows_out.append(
            {
                "symbol": sec.symbol,
                "as_of_date": str(today),
                "skipped_by_batch_no_price": last_price is None or last_price <= 0,
                "last_price": float(last_price) if last_price is not None else None,
                "is_suspended": sec.is_suspended,
                "regime_today": regime_today,
                "frequency": freq,
                "annual_amount": float(sec.annual_amount) if sec.annual_amount is not None else None,
                "distribution_dates": sec.distribution_dates,
                "ex_dates_sample_tail": [str(d) for d in ex_rows[-8:]],
                "last_ex": str(last_ex) if last_ex else None,
                "next_ex": str(next_ex) if next_ex else None,
                "days_in_period_resolved": days_in_current_period,
                "period_length_source": _period_length_source(
                    last_ex, next_ex, freq, days_in_current_period
                ),
                "per_period_fixed": per_period_fixed,
                "per_period_for_accrual": per_period_for_accrual,
                "days_elapsed_since_last_ex": days_elapsed,
                "computed_accumulated_dividend": acc_div,
                "stored_accumulated_dividend": float(cm.accumulated_dividend) if cm and cm.accumulated_dividend is not None else None,
                "stored_is_none": cm is None or cm.accumulated_dividend is None,
            }
        )

    order = {s: i for i, s in enumerate(symbols)}
    rows_out.sort(key=lambda r: order.get(r["symbol"], 999))
    return rows_out


async def main() -> None:
    async with async_session_maker() as session:
        rows = await trace(session, TARGET_SYMBOLS)
    print(json.dumps(rows, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
