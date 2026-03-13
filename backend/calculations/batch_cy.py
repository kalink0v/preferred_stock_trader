"""
Batch Current Yield and Accumulated/Stripped calculations.

Step 11.3: Compute CY for all securities and store in calculated_metrics.
Step 11.7: CY selection logic — CY_FIXED for fixed, CY_DIV for floating with dividend.
Step 12.7: Compute accumulated_dividend, last_stripped, par_stripped_pct, cy_stripped.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from calculations.accumulated_dividend import (
    accumulated_dividend,
    get_payment_dates_from_distribution,
    parse_distribution_dates,
)
from calculations.current_yield import (
    RATE_REGIME_FIXED,
    RATE_REGIME_FLOATING,
    RATE_REGIME_RESET_5Y,
    classify_rate_regime,
    cy_div,
    cy_fixed,
    cy_float,
    cy_stripped,
    is_variable_rate_regime,
    select_cy,
)
from calculations.dividends_until_date import generate_future_payment_dates
from calculations.dividends_until_30 import dividends_until_30_days
from calculations.floating_rate import (
    current_annual_amount_floating,
    effective_floating_rate,
    effective_reset_rate,
    per_period_dividend_floating,
    reset_period_start,
)
from calculations.stripped_price import last_stripped, par_stripped_pct
from calculations.yield_to_30 import yt30
from calculations.yield_to_call import years_until_call, ytc_simple, ytc_xirr
from calculations.yield_to_maturity import years_until_maturity, ytm_simple
from calculations.yield_to_worst import ytw
from calculations.xirr import CashFlow, xirr_percent
from models.benchmark_rate import BenchmarkRate
from models.calculated_metric import CalculatedMetric
from models.dividend import Dividend
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.rate_reset_schedule import RateResetSchedule
from models.security import Security


def _fixed_per_period(annual_amount: Optional[float], frequency: Optional[int]) -> Optional[float]:
    if annual_amount is None or frequency is None or frequency <= 0:
        return None
    return float(Decimal(str(annual_amount)) / Decimal(str(frequency)))


def _fit_numeric_8_4(value: Optional[float]) -> Optional[float]:
    """Fit values into DECIMAL(8,4) bounds to avoid DB overflow."""
    if value is None:
        return None
    bounded = max(-9999.9999, min(9999.9999, float(value)))
    return round(bounded, 4)


def _final_dividend_at_redemption(
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    redemption_date: date,
) -> float:
    """Estimate final accrued/full dividend included at redemption date."""
    if per_period_dividend is None or per_period_dividend <= 0:
        return 0.0

    pairs = parse_distribution_dates(distribution_dates)
    if not pairs:
        return 0.0

    schedule: list[date] = []
    for y in (redemption_date.year - 1, redemption_date.year, redemption_date.year + 1):
        for m, d in pairs:
            try:
                schedule.append(date(y, m, d))
            except ValueError:
                continue
    schedule = sorted(set(schedule))
    if redemption_date in schedule:
        return float(per_period_dividend)

    prev_dt: date | None = None
    next_dt: date | None = None
    for dt in schedule:
        if dt < redemption_date:
            prev_dt = dt
        elif dt > redemption_date:
            next_dt = dt
            break

    if prev_dt is None or next_dt is None:
        return 0.0
    elapsed = (redemption_date - prev_dt).days
    period_days = (next_dt - prev_dt).days
    if elapsed <= 0 or period_days <= 0:
        return 0.0

    return float(
        Decimal(str(per_period_dividend))
        * Decimal(str(elapsed))
        / Decimal(str(period_days))
    )


def _projected_dividend_cash_flows(
    distribution_dates: Optional[str],
    start_date: date,
    target_date: Optional[date],
    call_date: Optional[date],
    pre_call_per_period: Optional[float],
    post_call_per_period: Optional[float],
    per_period_for_date: Optional[Callable[[date], Optional[float]]] = None,
) -> list[CashFlow]:
    """
    Build projected dividend payments with a phase split at call_date.
    """
    if target_date is None or target_date <= start_date:
        return []

    payment_dates = generate_future_payment_dates(distribution_dates, start_date, target_date)
    out: list[CashFlow] = []
    for dt in payment_dates:
        if per_period_for_date is not None:
            amount = per_period_for_date(dt)
        else:
            if call_date is not None and dt > call_date:
                amount = post_call_per_period
            else:
                amount = pre_call_per_period
        if amount is not None and amount > 0:
            out.append((dt, float(amount)))
    return out


def _active_reset_rule(
    rules: list[RateResetSchedule],
    as_of_date: date,
) -> Optional[RateResetSchedule]:
    for rule in rules:
        if rule.effective_from > as_of_date:
            continue
        if rule.effective_to is not None and as_of_date > rule.effective_to:
            continue
        return rule
    return None


async def run_cy_batch(
    db: AsyncSession,
    symbols: list[str] | None = None,
) -> dict[str, int]:
    """
    Compute CY for all securities using selection logic (Step 11.7).
    Fixed -> CY_FIXED. Floating + dividend -> CY_DIV. Floating, no dividend -> None (CY_FLOAT in M14).
    """
    # Load securities with price (all, or only requested symbols).
    stmt = select(Security, Price).outerjoin(Price, Security.id == Price.security_id)
    if symbols:
        normalized_symbols = [s.strip() for s in symbols if s and s.strip()]
        if not normalized_symbols:
            return {
                "processed": 0,
                "updated": 0,
                "created": 0,
                "skipped": 0,
            }
        stmt = stmt.where(Security.symbol.in_(normalized_symbols))
    result = await db.execute(stmt)
    sec_price_rows = result.all()

    # Load floating_rate_params: security_id -> frp
    frp_result = await db.execute(select(FloatingRateParam))
    frp_by_sec = {r.security_id: r for r in frp_result.scalars().all()}

    # Load reset schedule rules: security_id -> [rules newest first]
    reset_result = await db.execute(
        select(RateResetSchedule).order_by(
            RateResetSchedule.security_id.asc(),
            RateResetSchedule.effective_from.desc(),
        )
    )
    reset_rules_by_sec: dict[int, list[RateResetSchedule]] = {}
    for rule in reset_result.scalars().all():
        reset_rules_by_sec.setdefault(rule.security_id, []).append(rule)

    # Latest benchmark rate per benchmark_type (used for floating annual amount).
    benchmark_result = await db.execute(
        select(BenchmarkRate).order_by(BenchmarkRate.rate_date.desc())
    )
    benchmark_rows = benchmark_result.scalars().all()
    latest_benchmark_by_type: dict[str, float] = {}
    for row in benchmark_rows:
        if row.benchmark_type not in latest_benchmark_by_type:
            latest_benchmark_by_type[row.benchmark_type] = float(row.rate_value)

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
        reset_rules = reset_rules_by_sec.get(sec.id, [])
        regime_today = classify_rate_regime(
            rate_type=sec.rate_type,
            fi_type=sec.fi_type,
            benchmark_type=frp.benchmark_type if frp else None,
            call_date=sec.call_date,
            as_of_date=today,
        )
        is_variable_today = is_variable_rate_regime(regime_today)

        div_amt, div_freq, div_ex_date = div_by_sec.get(sec.id, (None, None, None))
        freq = div_freq if div_freq is not None else sec.frequency
        has_dividend = div_amt is not None and div_amt > 0 and freq is not None and freq > 0

        benchmark_rate_live = (
            latest_benchmark_by_type.get(frp.benchmark_type)
            if frp and frp.benchmark_type
            else None
        )
        if benchmark_rate_live is None and frp and frp.benchmark_rate is not None:
            benchmark_rate_live = float(frp.benchmark_rate)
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

        cy_fixed_val = cy_fixed(sec.annual_amount, last_price)
        cy_div_val = cy_div(div_amt, freq, last_price) if has_dividend else None

        cy_float_val = None
        if regime_today == RATE_REGIME_FLOATING:
            cy_benchmark_type, cy_spread = _floating_inputs_for_date(today)
            cy_float_val = cy_float(
                benchmark_rate=_resolve_benchmark_rate(cy_benchmark_type),
                fixed_rate=cy_spread,
                par=float(sec.par) if sec.par is not None else None,
                last_price=float(last_price),
            )
        elif regime_today == RATE_REGIME_RESET_5Y:
            cy_float_val = cy_float(
                benchmark_rate=t5y_rate_live,
                fixed_rate=float(frp.fixed_rate)
                if frp and frp.fixed_rate is not None
                else None,
                par=float(sec.par) if sec.par is not None else None,
                last_price=float(last_price),
            )

        cy_val = select_cy(
            is_variable_today,
            has_dividend,
            cy_fixed_val,
            cy_div_val,
            cy_float_val,
        )

        # Current annual amount from the active regime.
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
                fixed_rate=float(frp.fixed_rate) if frp.fixed_rate is not None else None,
                min_rate=float(frp.min_rate) if frp.min_rate is not None else None,
                max_rate=float(frp.max_rate) if frp.max_rate is not None else None,
            )
            current_annual_amount_val = current_annual_amount_floating(
                effective_rate=reset_rate,
                par=float(sec.par) if sec.par is not None else None,
            )

        # Step 12.7 + 14.6: Accumulated dividend, stripped price, par stripped %, CY stripped
        last_pay, next_pay = get_payment_dates_from_distribution(
            sec.distribution_dates, today
        )
        days_in_current_period = (
            (next_pay - last_pay).days if last_pay and next_pay else None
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
        # Edge case: no accrual between ex-date and payment date (FORMULAS.md).
        # next_ex = ex_date of the dividend we're WAITING for (payment = next_pay).
        # That dividend has ex_date > today (we haven't passed it yet). When we pass it,
        # we're "between" until payment. So we use the NEXT upcoming ex_date.
        next_ex = next_ex_by_sec.get(sec.id) if next_pay and next_pay > today else None

        acc_div = accumulated_dividend(
            last_pay,
            next_pay,
            per_period_for_accrual,
            as_of_date=today,
            next_ex_date=next_ex,
            is_suspended=sec.is_suspended,
        )
        stripped = last_stripped(last_price, acc_div) if acc_div is not None else last_stripped(last_price, 0.0)
        par_stripped = par_stripped_pct(stripped, sec.par) if stripped is not None else None
        # Annual distribution for CY stripped: prefer declared annualized when variable-rate.
        ann_dist = (
            (div_amt * freq)
            if is_variable_today and has_dividend and div_amt is not None and freq is not None
            else current_annual_amount_val
        )
        cy_stripped_val = (
            cy_stripped(ann_dist, acc_div, stripped)
            if stripped and stripped > 0
            else None
        )

        # Projection amounts by date for mixed-horizon paths.
        def _per_period_for_projection_date(dt: date) -> Optional[float]:
            if frp is None:
                return per_period_fixed
            regime_dt = classify_rate_regime(
                rate_type=sec.rate_type,
                fi_type=sec.fi_type,
                benchmark_type=frp.benchmark_type,
                call_date=sec.call_date,
                as_of_date=dt,
            )
            if regime_dt == RATE_REGIME_FIXED:
                return per_period_fixed
            if regime_dt == RATE_REGIME_FLOATING:
                proj_benchmark_type, proj_spread = _floating_inputs_for_date(dt)
                proj_effective_rate = effective_floating_rate(
                    benchmark_rate=_resolve_benchmark_rate(proj_benchmark_type),
                    fixed_rate=proj_spread,
                    arrc_value=float(frp.arrc_value) if frp.arrc_value is not None else None,
                    min_rate=float(frp.min_rate) if frp.min_rate is not None else None,
                    max_rate=float(frp.max_rate) if frp.max_rate is not None else None,
                )
                proj_annual = current_annual_amount_floating(
                    effective_rate=proj_effective_rate,
                    par=float(sec.par) if sec.par is not None else None,
                )
                return per_period_dividend_floating(
                    current_annual_amount=proj_annual,
                    frequency=freq,
                    is_pro_rata=False,
                )
            if regime_dt == RATE_REGIME_RESET_5Y:
                _ = reset_period_start(sec.call_date, dt, interval_years=5)
                proj_reset_rate = effective_reset_rate(
                    benchmark_rate=t5y_rate_live,
                    fixed_rate=float(frp.fixed_rate) if frp.fixed_rate is not None else None,
                    min_rate=float(frp.min_rate) if frp.min_rate is not None else None,
                    max_rate=float(frp.max_rate) if frp.max_rate is not None else None,
                )
                proj_annual = current_annual_amount_floating(
                    effective_rate=proj_reset_rate,
                    par=float(sec.par) if sec.par is not None else None,
                )
                return per_period_dividend_floating(
                    current_annual_amount=proj_annual,
                    frequency=freq,
                    is_pro_rata=False,
                )
            return per_period_fixed

        per_period_projection_now = _per_period_for_projection_date(today)
        per_period_post_call = (
            _per_period_for_projection_date(sec.call_date)
            if sec.call_date is not None
            else per_period_projection_now
        )

        projected_until_call = _projected_dividend_cash_flows(
            distribution_dates=sec.distribution_dates,
            start_date=today,
            target_date=sec.call_date,
            call_date=sec.call_date,
            pre_call_per_period=per_period_fixed if sec.call_date and today < sec.call_date else per_period_projection_now,
            post_call_per_period=per_period_post_call,
            per_period_for_date=_per_period_for_projection_date,
        )
        dividends_until_call = (
            round(sum(v for _, v in projected_until_call), 6)
            if sec.call_date and sec.call_date > today
            else None
        )

        # Step 13.10: horizon metrics for call/maturity paths
        years_to_call = years_until_call(sec.call_date, as_of_date=today)
        projected_until_maturity = _projected_dividend_cash_flows(
            distribution_dates=sec.distribution_dates,
            start_date=today,
            target_date=sec.maturity_date,
            call_date=sec.call_date,
            pre_call_per_period=per_period_fixed if sec.call_date and today < sec.call_date else per_period_projection_now,
            post_call_per_period=per_period_post_call,
            per_period_for_date=_per_period_for_projection_date,
        )
        dividends_until_maturity = (
            round(sum(v for _, v in projected_until_maturity), 6)
            if sec.maturity_date and sec.maturity_date > today
            else None
        )
        years_to_maturity = years_until_maturity(sec.maturity_date, as_of_date=today)
        ytc_simple_val = ytc_simple(
            par=sec.par,
            last_price=last_price,
            dividends_until_call=dividends_until_call,
            call_date=sec.call_date,
            as_of_date=today,
        )
        ytc_xirr_val = ytc_xirr(
            last_price=last_price,
            par=sec.par,
            per_period_dividend=per_period_fixed if sec.call_date and today < sec.call_date else per_period_projection_now,
            distribution_dates=sec.distribution_dates,
            call_date=sec.call_date,
            as_of_date=today,
        )
        # YTC30 with mixed phase support inside a 30-day horizon.
        ytc30_target = today + timedelta(days=30)
        ytc30_projected = _projected_dividend_cash_flows(
            distribution_dates=sec.distribution_dates,
            start_date=today,
            target_date=ytc30_target,
            call_date=sec.call_date,
            pre_call_per_period=per_period_fixed if sec.call_date and today < sec.call_date else per_period_projection_now,
            post_call_per_period=per_period_post_call,
            per_period_for_date=_per_period_for_projection_date,
        )
        ytc30_flows: list[CashFlow] = [(today, -float(last_price))]
        ytc30_flows.extend([(d, float(v)) for d, v in ytc30_projected if d < ytc30_target])
        ytc30_final_div = _final_dividend_at_redemption(
            per_period_dividend=_per_period_for_projection_date(ytc30_target),
            distribution_dates=sec.distribution_dates,
            redemption_date=ytc30_target,
        )
        ytc30_flows.append((ytc30_target, float(sec.par) + ytc30_final_div if sec.par else ytc30_final_div))
        ytc30_flows.sort(key=lambda x: x[0])
        if len(ytc30_flows) >= 2 and ytc30_flows[0][1] < 0:
            ytc30_cost = abs(float(ytc30_flows[0][1]))
            ytc30_inflows = sum(float(v) for _, v in ytc30_flows[1:])
            ytc30_val = round(((ytc30_inflows - ytc30_cost) / ytc30_cost) * 100.0, 4) if ytc30_cost > 0 else None
        else:
            ytc30_val = None
        dividends_until_30_val = dividends_until_30_days(
            distribution_dates=sec.distribution_dates,
            per_period_dividend=_per_period_for_projection_date(ytc30_target),
            as_of_date=today,
        )
        yt30_val = yt30(
            par=float(sec.par) if sec.par is not None else None,
            last_price=float(last_price),
            dividends_until_30=dividends_until_30_val,
        )
        yt30_stored = _fit_numeric_8_4(yt30_val)
        ytm_simple_val = ytm_simple(
            par=sec.par,
            last_price=last_price,
            dividends_until_maturity=dividends_until_maturity,
            maturity_date=sec.maturity_date,
            as_of_date=today,
        )
        if sec.maturity_date and sec.maturity_date > today and sec.par is not None and sec.par > 0:
            ytm_cash_flows: list[CashFlow] = [(today, -float(last_price))]
            ytm_cash_flows.extend(
                [(d, float(v)) for d, v in projected_until_maturity if d < sec.maturity_date]
            )
            ytm_final_div = _final_dividend_at_redemption(
                per_period_dividend=_per_period_for_projection_date(sec.maturity_date),
                distribution_dates=sec.distribution_dates,
                redemption_date=sec.maturity_date,
            )
            ytm_cash_flows.append((sec.maturity_date, float(sec.par) + ytm_final_div))
            ytm_cash_flows.sort(key=lambda x: x[0])
            ytm_xirr_val = xirr_percent(ytm_cash_flows) if len(ytm_cash_flows) >= 2 else None
        else:
            ytm_xirr_val = None
        ytw_val = ytw(
            ytc=ytc_xirr_val,
            ytm=ytm_xirr_val,
            yt30=yt30_stored,
            cy=cy_val,
        )
        ytw_stored = _fit_numeric_8_4(ytw_val)
        # Guard all DECIMAL(8,4) columns from overflow.
        cy_fixed_stored = _fit_numeric_8_4(cy_fixed_val)
        cy_div_stored = _fit_numeric_8_4(cy_div_val)
        cy_float_stored = _fit_numeric_8_4(cy_float_val)
        cy_stored = _fit_numeric_8_4(cy_val)
        par_stripped_stored = _fit_numeric_8_4(par_stripped)
        cy_stripped_stored = _fit_numeric_8_4(cy_stripped_val)
        ytc_simple_stored = _fit_numeric_8_4(ytc_simple_val)
        ytc_xirr_stored = _fit_numeric_8_4(ytc_xirr_val)
        ytc30_stored = _fit_numeric_8_4(ytc30_val)
        years_to_call_stored = _fit_numeric_8_4(years_to_call)
        ytm_simple_stored = _fit_numeric_8_4(ytm_simple_val)
        ytm_xirr_stored = _fit_numeric_8_4(ytm_xirr_val)
        years_to_maturity_stored = _fit_numeric_8_4(years_to_maturity)

        # Skip only if we have nothing to store (no yield, no stripped metrics)
        has_cy = (
            cy_val is not None
            or cy_fixed_val is not None
            or cy_div_val is not None
            or cy_float_val is not None
        )
        has_stripped = acc_div is not None or stripped is not None or par_stripped is not None or cy_stripped_val is not None
        has_horizons = any(
            v is not None
            for v in (
                ytc_simple_val,
                ytc_xirr_val,
                ytc30_val,
                ytm_simple_val,
                ytm_xirr_val,
                dividends_until_call,
                years_to_call,
                dividends_until_maturity,
                years_to_maturity,
                dividends_until_30_val,
                yt30_stored,
                ytw_stored,
            )
        )
        if (
            not has_cy
            and not has_stripped
            and not has_horizons
            and current_annual_amount_val is None
        ):
            skipped += 1
            continue

        processed += 1

        existing = await db.execute(
            select(CalculatedMetric).where(CalculatedMetric.security_id == sec.id)
        )
        cm = existing.scalar_one_or_none()

        if cm:
            cm.cy_fixed = cy_fixed_stored
            cm.cy_div = cy_div_stored
            cm.cy_float = cy_float_stored
            cm.cy = cy_stored
            cm.current_annual_amount = current_annual_amount_val
            cm.accumulated_dividend = acc_div
            cm.last_stripped = stripped
            cm.par_stripped_pct = par_stripped_stored
            cm.cy_stripped = cy_stripped_stored
            cm.ytc_simple = ytc_simple_stored
            cm.ytc_xirr = ytc_xirr_stored
            cm.ytc30 = ytc30_stored
            cm.dividends_until_call = dividends_until_call
            cm.years_until_call = years_to_call_stored
            cm.ytm_simple = ytm_simple_stored
            cm.ytm_xirr = ytm_xirr_stored
            cm.dividends_until_maturity = dividends_until_maturity
            cm.years_until_maturity = years_to_maturity_stored
            cm.dividends_until_30 = dividends_until_30_val
            cm.yt30 = yt30_stored
            cm.ytw = ytw_stored
            updated += 1
        else:
            db.add(
                CalculatedMetric(
                    security_id=sec.id,
                    cy_fixed=cy_fixed_stored,
                    cy_div=cy_div_stored,
                    cy_float=cy_float_stored,
                    cy=cy_stored,
                    current_annual_amount=current_annual_amount_val,
                    accumulated_dividend=acc_div,
                    last_stripped=stripped,
                    par_stripped_pct=par_stripped_stored,
                    cy_stripped=cy_stripped_stored,
                    ytc_simple=ytc_simple_stored,
                    ytc_xirr=ytc_xirr_stored,
                    ytc30=ytc30_stored,
                    dividends_until_call=dividends_until_call,
                    years_until_call=years_to_call_stored,
                    ytm_simple=ytm_simple_stored,
                    ytm_xirr=ytm_xirr_stored,
                    dividends_until_maturity=dividends_until_maturity,
                    years_until_maturity=years_to_maturity_stored,
                    dividends_until_30=dividends_until_30_val,
                    yt30=yt30_stored,
                    ytw=ytw_stored,
                )
            )
            created += 1

    return {
        "processed": processed,
        "updated": updated,
        "created": created,
        "skipped": skipped,
    }
