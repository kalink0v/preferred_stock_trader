"""
Yield calculator helpers for the interactive Milestone 28 tool.

This module keeps the page API stateless and reuses the same yield formulas that
already power the batch calculations and security detail views.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from typing import Callable, Optional

from calculations.accumulated_dividend import (
    accumulated_dividend,
    get_ex_dates_for_accrual,
    parse_distribution_dates,
    resolve_days_in_ex_period,
)
from calculations.current_yield import (
    RATE_REGIME_FIXED,
    RATE_REGIME_FLOATING,
    RATE_REGIME_RESET_5Y,
    classify_rate_regime,
    cy_fixed,
    cy_float,
    cy_stripped,
    is_variable_rate_regime,
    select_cy,
)
from calculations.dividends_until_30 import dividends_until_30_days
from calculations.dividends_until_date import generate_future_payment_dates
from calculations.floating_rate import (
    current_annual_amount_floating,
    effective_floating_rate,
    effective_reset_rate,
    per_period_dividend_floating,
)
from calculations.stripped_price import last_stripped, par_stripped_pct
from calculations.xirr import CashFlow, xirr_percent
from calculations.yield_to_30 import yt30
from calculations.yield_to_call import years_until_call, ytc_simple
from calculations.yield_to_maturity import years_until_maturity, ytm_simple
from calculations.yield_to_worst import ytw

BenchmarkRateResolver = Callable[[str], Optional[float]]


@dataclass(slots=True)
class YieldCalculatorInput:
    last_price: float
    par: float | None = None
    coupon: float | None = None
    annual_amount: float | None = None
    frequency: int | None = None
    distribution_dates: str | None = None
    call_date: date | None = None
    maturity_date: date | None = None
    next_ex_date: date | None = None
    dividend_payment_rows: list[tuple[date, date | None]] | None = None
    fi_type: str | None = None
    rate_type: str | None = None
    benchmark_type: str | None = None
    benchmark_rate: float | None = None
    fixed_rate: float | None = None
    arrc_value: float | None = None
    min_rate: float | None = None
    max_rate: float | None = None
    is_pro_rata: bool = False
    day_count_convention: str | None = None


@dataclass(slots=True)
class YieldCalculatorCashFlow:
    date: date
    amount: float
    type: str
    running_total: float


@dataclass(slots=True)
class YieldCalculatorResult:
    resolved_benchmark_rate: float | None = None
    effective_rate: float | None = None
    current_annual_amount: float | None = None
    cy: float | None = None
    cy_fixed: float | None = None
    cy_float: float | None = None
    accumulated_dividend: float | None = None
    last_stripped: float | None = None
    par_stripped_pct: float | None = None
    cy_stripped: float | None = None
    dividends_until_call: float | None = None
    years_until_call: float | None = None
    ytc_simple: float | None = None
    ytc_xirr: float | None = None
    ytm_simple: float | None = None
    ytm_xirr: float | None = None
    dividends_until_maturity: float | None = None
    years_until_maturity: float | None = None
    dividends_until_30: float | None = None
    yt30: float | None = None
    ytw: float | None = None
    cash_flow_horizon: str | None = None
    cash_flow_end_date: date | None = None
    total_cash_flows: float | None = None
    net_return_pct: float | None = None
    cash_flows: list[YieldCalculatorCashFlow] = field(default_factory=list)


def _fixed_per_period(
    annual_amount: Optional[float],
    frequency: Optional[int],
) -> Optional[float]:
    if annual_amount is None or frequency is None or frequency <= 0:
        return None
    return float(Decimal(str(annual_amount)) / Decimal(str(frequency)))


def _fit_numeric_8_4(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    bounded = max(-9999.9999, min(9999.9999, float(value)))
    return round(bounded, 4)


def _resolve_base_annual_amount(params: YieldCalculatorInput) -> Optional[float]:
    if params.annual_amount is not None:
        return round(float(params.annual_amount), 4)
    if params.par is None or params.coupon is None:
        return None
    if params.par <= 0:
        return None
    value = (
        Decimal(str(params.par))
        * Decimal(str(params.coupon))
        / Decimal("100")
    )
    return round(float(value), 4)


def _resolve_manual_fi_type(params: YieldCalculatorInput) -> str:
    if params.fi_type and params.fi_type.strip():
        return params.fi_type
    if params.benchmark_type:
        return "Floating"
    return "Fixed"


def _resolve_benchmark_rate(
    params: YieldCalculatorInput,
    benchmark_lookup: BenchmarkRateResolver | None,
    *,
    override_type: str | None = None,
) -> Optional[float]:
    benchmark_type = override_type or params.benchmark_type
    if benchmark_type == params.benchmark_type and params.benchmark_rate is not None:
        return float(params.benchmark_rate)
    if benchmark_type and benchmark_lookup is not None:
        resolved = benchmark_lookup(benchmark_type)
        if resolved is not None:
            return float(resolved)
    return None


def _final_dividend_at_redemption(
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    redemption_date: date,
) -> float:
    if per_period_dividend is None or per_period_dividend <= 0:
        return 0.0

    pairs = parse_distribution_dates(distribution_dates)
    if not pairs:
        return 0.0

    schedule: list[date] = []
    for year in (
        redemption_date.year - 1,
        redemption_date.year,
        redemption_date.year + 1,
    ):
        for month, day in pairs:
            try:
                schedule.append(date(year, month, day))
            except ValueError:
                continue

    schedule = sorted(set(schedule))
    if redemption_date in schedule:
        return float(per_period_dividend)

    prev_dt: date | None = None
    next_dt: date | None = None
    for scheduled_date in schedule:
        if scheduled_date < redemption_date:
            prev_dt = scheduled_date
        elif scheduled_date > redemption_date:
            next_dt = scheduled_date
            break

    if prev_dt is None or next_dt is None:
        return 0.0

    elapsed_days = (redemption_date - prev_dt).days
    period_days = (next_dt - prev_dt).days
    if elapsed_days <= 0 or period_days <= 0:
        return 0.0

    return float(
        Decimal(str(per_period_dividend))
        * Decimal(str(elapsed_days))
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
    if target_date is None or target_date <= start_date:
        return []

    payment_dates = generate_future_payment_dates(
        distribution_dates,
        start_date,
        target_date,
    )
    flows: list[CashFlow] = []
    for payment_date in payment_dates:
        if per_period_for_date is not None:
            amount = per_period_for_date(payment_date)
        elif call_date is not None and payment_date > call_date:
            amount = post_call_per_period
        else:
            amount = pre_call_per_period

        if amount is not None and amount > 0:
            flows.append((payment_date, float(amount)))
    return flows


def _serialize_cash_flows(
    flows: list[tuple[date, float, str]],
) -> tuple[list[YieldCalculatorCashFlow], float | None, float | None]:
    if not flows:
        return [], None, None

    running_total = 0.0
    serialized: list[YieldCalculatorCashFlow] = []
    for flow_date, amount, flow_type in flows:
        running_total = round(running_total + float(amount), 6)
        serialized.append(
            YieldCalculatorCashFlow(
                date=flow_date,
                amount=round(float(amount), 6),
                type=flow_type,
                running_total=running_total,
            )
        )

    purchase_amount = abs(float(flows[0][1])) if flows[0][1] < 0 else None
    if purchase_amount is None or purchase_amount <= 0:
        net_return_pct = None
    else:
        inflows = sum(float(amount) for _, amount, _ in flows[1:])
        net_return_pct = round(((inflows - purchase_amount) / purchase_amount) * 100.0, 4)

    return serialized, round(running_total, 6), net_return_pct


def calculate_yield_metrics(
    params: YieldCalculatorInput,
    *,
    as_of_date: date | None = None,
    benchmark_lookup: BenchmarkRateResolver | None = None,
) -> YieldCalculatorResult:
    if as_of_date is None:
        as_of_date = date.today()

    last_price = float(params.last_price)
    result = YieldCalculatorResult()

    if last_price <= 0:
        return result

    resolved_fi_type = _resolve_manual_fi_type(params)
    resolved_benchmark_rate = _resolve_benchmark_rate(params, benchmark_lookup)
    base_annual_amount = _resolve_base_annual_amount(params)

    regime_today = classify_rate_regime(
        rate_type=params.rate_type,
        fi_type=resolved_fi_type,
        benchmark_type=params.benchmark_type,
        call_date=params.call_date,
        as_of_date=as_of_date,
    )
    is_variable_today = is_variable_rate_regime(regime_today)

    result.resolved_benchmark_rate = resolved_benchmark_rate
    result.cy_fixed = cy_fixed(base_annual_amount, last_price)

    cy_float_val: float | None = None
    effective_rate_today: float | None = None
    current_annual_amount_val = base_annual_amount

    if regime_today == RATE_REGIME_FLOATING:
        cy_float_val = cy_float(
            benchmark_rate=resolved_benchmark_rate,
            fixed_rate=params.fixed_rate,
            par=params.par,
            last_price=last_price,
        )
        effective_rate_today = effective_floating_rate(
            benchmark_rate=resolved_benchmark_rate,
            fixed_rate=params.fixed_rate,
            arrc_value=params.arrc_value,
            min_rate=params.min_rate,
            max_rate=params.max_rate,
        )
        current_annual_amount_val = current_annual_amount_floating(
            effective_rate_today,
            params.par,
        )
    elif regime_today == RATE_REGIME_RESET_5Y:
        reset_benchmark_rate = _resolve_benchmark_rate(
            params,
            benchmark_lookup,
            override_type=params.benchmark_type or "TY5Y",
        )
        result.resolved_benchmark_rate = reset_benchmark_rate
        cy_float_val = cy_float(
            benchmark_rate=reset_benchmark_rate,
            fixed_rate=params.fixed_rate,
            par=params.par,
            last_price=last_price,
        )
        effective_rate_today = effective_reset_rate(
            benchmark_rate=reset_benchmark_rate,
            fixed_rate=params.fixed_rate,
            min_rate=params.min_rate,
            max_rate=params.max_rate,
        )
        current_annual_amount_val = current_annual_amount_floating(
            effective_rate_today,
            params.par,
        )

    result.effective_rate = effective_rate_today
    result.cy_float = cy_float_val
    result.current_annual_amount = current_annual_amount_val
    result.cy = select_cy(
        is_variable_today,
        False,
        result.cy_fixed,
        None,
        cy_float_val,
    )

    ex_dates_from_rows = [
        ex for _, ex in (params.dividend_payment_rows or []) if ex is not None
    ]
    last_ex, next_ex = get_ex_dates_for_accrual(
        params.distribution_dates,
        as_of_date,
        ex_dates_from_db=ex_dates_from_rows or None,
    )
    if (
        next_ex is None
        and params.next_ex_date is not None
        and last_ex is not None
        and params.next_ex_date > last_ex
    ):
        next_ex = params.next_ex_date
    days_in_current_period = (
        resolve_days_in_ex_period(last_ex, next_ex, params.frequency)
        if last_ex is not None
        else None
    )

    per_period_fixed = _fixed_per_period(base_annual_amount, params.frequency)
    per_period_for_accrual = per_period_fixed
    if regime_today == RATE_REGIME_FLOATING:
        per_period_for_accrual = per_period_dividend_floating(
            current_annual_amount=current_annual_amount_val,
            frequency=params.frequency,
            is_pro_rata=params.is_pro_rata,
            day_count_convention=params.day_count_convention,
            days_in_period=days_in_current_period,
        )
    elif regime_today == RATE_REGIME_RESET_5Y:
        per_period_for_accrual = per_period_dividend_floating(
            current_annual_amount=current_annual_amount_val,
            frequency=params.frequency,
        )

    result.accumulated_dividend = accumulated_dividend(
        last_ex,
        per_period_for_accrual,
        as_of_date=as_of_date,
        next_ex_date=next_ex,
        frequency=params.frequency,
    )
    result.last_stripped = last_stripped(last_price, result.accumulated_dividend or 0.0)
    result.par_stripped_pct = par_stripped_pct(result.last_stripped, params.par)
    result.cy_stripped = cy_stripped(
        current_annual_amount_val,
        result.accumulated_dividend,
        result.last_stripped,
    )

    def _per_period_for_projection_date(target: date) -> Optional[float]:
        regime_at_target = classify_rate_regime(
            rate_type=params.rate_type,
            fi_type=resolved_fi_type,
            benchmark_type=params.benchmark_type,
            call_date=params.call_date,
            as_of_date=target,
        )

        if regime_at_target == RATE_REGIME_FIXED:
            return per_period_fixed

        if regime_at_target == RATE_REGIME_FLOATING:
            annual_amount_target = current_annual_amount_floating(
                effective_floating_rate(
                    benchmark_rate=resolved_benchmark_rate,
                    fixed_rate=params.fixed_rate,
                    arrc_value=params.arrc_value,
                    min_rate=params.min_rate,
                    max_rate=params.max_rate,
                ),
                params.par,
            )
            return per_period_dividend_floating(
                current_annual_amount=annual_amount_target,
                frequency=params.frequency,
            )

        if regime_at_target == RATE_REGIME_RESET_5Y:
            reset_benchmark_rate = _resolve_benchmark_rate(
                params,
                benchmark_lookup,
                override_type=params.benchmark_type or "TY5Y",
            )
            annual_amount_target = current_annual_amount_floating(
                effective_reset_rate(
                    benchmark_rate=reset_benchmark_rate,
                    fixed_rate=params.fixed_rate,
                    min_rate=params.min_rate,
                    max_rate=params.max_rate,
                ),
                params.par,
            )
            return per_period_dividend_floating(
                current_annual_amount=annual_amount_target,
                frequency=params.frequency,
            )

        return per_period_fixed

    per_period_projection_now = _per_period_for_projection_date(as_of_date)
    per_period_post_call = (
        _per_period_for_projection_date(params.call_date)
        if params.call_date is not None
        else per_period_projection_now
    )
    pre_call_per_period = (
        per_period_fixed
        if params.call_date is not None and as_of_date < params.call_date
        else per_period_projection_now
    )

    projected_until_call = _projected_dividend_cash_flows(
        distribution_dates=params.distribution_dates,
        start_date=as_of_date,
        target_date=params.call_date,
        call_date=params.call_date,
        pre_call_per_period=pre_call_per_period,
        post_call_per_period=per_period_post_call,
        per_period_for_date=_per_period_for_projection_date,
    )
    call_final_dividend = (
        _final_dividend_at_redemption(
            per_period_dividend=pre_call_per_period,
            distribution_dates=params.distribution_dates,
            redemption_date=params.call_date,
        )
        if params.call_date is not None and params.call_date > as_of_date
        else 0.0
    )
    result.dividends_until_call = (
        round(
            sum(
                amount
                for flow_date, amount in projected_until_call
                if params.call_date is None or flow_date < params.call_date
            ) + call_final_dividend,
            6,
        )
        if params.call_date is not None and params.call_date > as_of_date
        else None
    )
    result.years_until_call = years_until_call(params.call_date, as_of_date=as_of_date)
    result.ytc_simple = ytc_simple(
        par=params.par,
        last_price=last_price,
        dividends_until_call=result.dividends_until_call,
        call_date=params.call_date,
        as_of_date=as_of_date,
    )

    if (
        params.call_date is not None
        and params.call_date > as_of_date
        and params.par is not None
        and params.par > 0
    ):
        ytc_cash_flows: list[CashFlow] = [(as_of_date, -last_price)]
        ytc_cash_flows.extend(
            [(flow_date, amount) for flow_date, amount in projected_until_call if flow_date < params.call_date]
        )
        ytc_cash_flows.append(
            (params.call_date, float(params.par) + call_final_dividend)
        )
        ytc_cash_flows.sort(key=lambda flow: flow[0])
        result.ytc_xirr = xirr_percent(ytc_cash_flows) if len(ytc_cash_flows) >= 2 else None

    projected_until_maturity = _projected_dividend_cash_flows(
        distribution_dates=params.distribution_dates,
        start_date=as_of_date,
        target_date=params.maturity_date,
        call_date=params.call_date,
        pre_call_per_period=pre_call_per_period,
        post_call_per_period=per_period_post_call,
        per_period_for_date=_per_period_for_projection_date,
    )
    maturity_final_dividend = (
        _final_dividend_at_redemption(
            per_period_dividend=_per_period_for_projection_date(params.maturity_date),
            distribution_dates=params.distribution_dates,
            redemption_date=params.maturity_date,
        )
        if params.maturity_date is not None and params.maturity_date > as_of_date
        else 0.0
    )
    result.dividends_until_maturity = (
        round(
            sum(
                amount
                for flow_date, amount in projected_until_maturity
                if params.maturity_date is None or flow_date < params.maturity_date
            ) + maturity_final_dividend,
            6,
        )
        if params.maturity_date is not None and params.maturity_date > as_of_date
        else None
    )
    result.years_until_maturity = years_until_maturity(
        params.maturity_date,
        as_of_date=as_of_date,
    )
    result.ytm_simple = ytm_simple(
        par=params.par,
        last_price=last_price,
        dividends_until_maturity=result.dividends_until_maturity,
        maturity_date=params.maturity_date,
        as_of_date=as_of_date,
    )

    if (
        params.maturity_date is not None
        and params.maturity_date > as_of_date
        and params.par is not None
        and params.par > 0
    ):
        ytm_cash_flows: list[CashFlow] = [(as_of_date, -last_price)]
        ytm_cash_flows.extend(
            [(flow_date, amount) for flow_date, amount in projected_until_maturity if flow_date < params.maturity_date]
        )
        ytm_cash_flows.append(
            (params.maturity_date, float(params.par) + maturity_final_dividend)
        )
        ytm_cash_flows.sort(key=lambda flow: flow[0])
        result.ytm_xirr = xirr_percent(ytm_cash_flows) if len(ytm_cash_flows) >= 2 else None

    result.dividends_until_30 = dividends_until_30_days(
        distribution_dates=params.distribution_dates,
        per_period_dividend=_per_period_for_projection_date(as_of_date + timedelta(days=30)),
        as_of_date=as_of_date,
    )
    result.yt30 = _fit_numeric_8_4(
        yt30(
            par=params.par,
            last_price=last_price,
            dividends_until_30=result.dividends_until_30,
        )
    )
    result.ytw = _fit_numeric_8_4(
        ytw(
            ytc=result.ytc_xirr,
            ytm=result.ytm_xirr,
            yt30=result.yt30,
            cy=result.cy,
        )
    )

    raw_cash_flows: list[tuple[date, float, str]]
    cash_flow_end_date: date
    horizon: str

    if params.call_date is not None and params.call_date > as_of_date:
        horizon = "call"
        cash_flow_end_date = params.call_date
        raw_cash_flows = [(as_of_date, -last_price, "purchase")]
        raw_cash_flows.extend(
            (flow_date, amount, "dividend")
            for flow_date, amount in projected_until_call
            if flow_date < params.call_date
        )
        redemption_amount = (float(params.par) if params.par is not None else 0.0) + call_final_dividend
        raw_cash_flows.append((params.call_date, redemption_amount, "redemption"))
    elif params.maturity_date is not None and params.maturity_date > as_of_date:
        horizon = "maturity"
        cash_flow_end_date = params.maturity_date
        raw_cash_flows = [(as_of_date, -last_price, "purchase")]
        raw_cash_flows.extend(
            (flow_date, amount, "dividend")
            for flow_date, amount in projected_until_maturity
            if flow_date < params.maturity_date
        )
        redemption_amount = (float(params.par) if params.par is not None else 0.0) + maturity_final_dividend
        raw_cash_flows.append((params.maturity_date, redemption_amount, "redemption"))
    else:
        horizon = "30d"
        cash_flow_end_date = as_of_date + timedelta(days=30)
        projected_until_30 = _projected_dividend_cash_flows(
            distribution_dates=params.distribution_dates,
            start_date=as_of_date,
            target_date=cash_flow_end_date,
            call_date=params.call_date,
            pre_call_per_period=pre_call_per_period,
            post_call_per_period=per_period_post_call,
            per_period_for_date=_per_period_for_projection_date,
        )
        raw_cash_flows = [(as_of_date, -last_price, "purchase")]
        raw_cash_flows.extend(
            (flow_date, amount, "dividend")
            for flow_date, amount in projected_until_30
            if flow_date < cash_flow_end_date
        )
        final_dividend = _final_dividend_at_redemption(
            per_period_dividend=_per_period_for_projection_date(cash_flow_end_date),
            distribution_dates=params.distribution_dates,
            redemption_date=cash_flow_end_date,
        )
        redemption_amount = (float(params.par) if params.par is not None else 0.0) + final_dividend
        raw_cash_flows.append((cash_flow_end_date, redemption_amount, "redemption"))

    raw_cash_flows.sort(key=lambda flow: flow[0])
    (
        result.cash_flows,
        result.total_cash_flows,
        result.net_return_pct,
    ) = _serialize_cash_flows(raw_cash_flows)
    result.cash_flow_horizon = horizon
    result.cash_flow_end_date = cash_flow_end_date

    return result
