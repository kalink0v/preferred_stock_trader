"""
Yield to Call (YTC) calculations.

Step 13.3: YTC Simple formula.
Step 13.6: YTC XIRR cash flow construction + solving.
Step 13.8: YTC30 logic.
Reference: docs/FORMULAS.md Section 9.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from calculations.accumulated_dividend import parse_distribution_dates
from calculations.dividends_until_date import dividends_until_date
from calculations.xirr import CashFlow, xirr_percent


def years_until_call(
    call_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """
    Compute fractional years until call date using 365.25 day basis.

    Returns:
        Fractional years, or None if call_date is missing/past/non-positive horizon.
    """
    if call_date is None:
        return None

    if as_of_date is None:
        as_of_date = date.today()

    days = (call_date - as_of_date).days
    if days <= 0:
        return None

    years = float(Decimal(str(days)) / Decimal("365.25"))
    return round(years, 6)


def ytc_simple(
    par: Optional[float],
    last_price: Optional[float],
    dividends_until_call: Optional[float],
    call_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """
    Compute simple Yield to Call (YTC).

    Formula:
        YTC Simple = ((Par - Last Price + Dividends Until Call) / Years Until Call) / Last Price

    Output is percentage (e.g., 30.0171 means 30.0171%).

    Notes:
        - Returns None when call_date is missing or not in the future.
        - Returns None for invalid/non-positive price or par.
    """
    if par is None or last_price is None or call_date is None:
        return None
    if par <= 0 or last_price <= 0:
        return None

    years = years_until_call(call_date=call_date, as_of_date=as_of_date)
    if years is None or years <= 0:
        return None

    divs = float(dividends_until_call) if dividends_until_call is not None else 0.0
    numerator = float(Decimal(str(par)) - Decimal(str(last_price)) + Decimal(str(divs)))
    annualized = float(Decimal(str(numerator)) / Decimal(str(years)))
    ytc_ratio = float(Decimal(str(annualized)) / Decimal(str(last_price)))

    return round(ytc_ratio * 100, 4)


def build_ytc_cash_flows(
    last_price: Optional[float],
    par: Optional[float],
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    call_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> list[CashFlow]:
    """
    Build YTC cash flow series for XIRR.

    Cash flow construction:
      - Today (settlement): -Last Price
      - Each future payment date before call_date: +Per_Period_Dividend
      - Call date: +(Par + Final Dividend)
    """
    if as_of_date is None:
        as_of_date = date.today()

    if call_date is None or call_date <= as_of_date:
        return []
    if last_price is None or par is None or last_price <= 0 or par <= 0:
        return []

    cash_flows: list[CashFlow] = [(as_of_date, -float(last_price))]

    projected = dividends_until_date(
        distribution_dates=distribution_dates,
        per_period_dividend=per_period_dividend,
        target_date=call_date,
        start_date=as_of_date,
    )
    for pay_date, amount in projected:
        if pay_date < call_date:
            cash_flows.append((pay_date, float(amount)))

    final_dividend = _final_dividend_at_call(
        per_period_dividend=per_period_dividend,
        distribution_dates=distribution_dates,
        call_date=call_date,
    )
    cash_flows.append((call_date, float(par) + final_dividend))
    cash_flows.sort(key=lambda x: x[0])
    return cash_flows


def _final_dividend_at_call(
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    call_date: date,
) -> float:
    """
    Estimate final dividend included in the call-date redemption cash flow.

    - Full period dividend when call date is an exact scheduled payment date.
    - Otherwise, pro-rated accrued dividend from prior scheduled payment to call date.
    """
    if per_period_dividend is None or per_period_dividend <= 0:
        return 0.0

    pairs = parse_distribution_dates(distribution_dates)
    if not pairs:
        return 0.0

    schedule: list[date] = []
    for y in (call_date.year - 1, call_date.year, call_date.year + 1):
        for m, d in pairs:
            try:
                schedule.append(date(y, m, d))
            except ValueError:
                continue
    schedule = sorted(set(schedule))

    if call_date in schedule:
        return float(per_period_dividend)

    prev_dt: Optional[date] = None
    next_dt: Optional[date] = None
    for dt in schedule:
        if dt < call_date:
            prev_dt = dt
        elif dt > call_date:
            next_dt = dt
            break

    if prev_dt is None or next_dt is None:
        return 0.0

    days_elapsed = (call_date - prev_dt).days
    days_in_period = (next_dt - prev_dt).days
    if days_elapsed <= 0 or days_in_period <= 0:
        return 0.0

    return float(
        Decimal(str(per_period_dividend))
        * Decimal(str(days_elapsed))
        / Decimal(str(days_in_period))
    )


def ytc_xirr(
    last_price: Optional[float],
    par: Optional[float],
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    call_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """
    Compute YTC using XIRR (percentage output).

    Returns:
        XIRR-based YTC as percentage, or None if calculation is not applicable.
    """
    if call_date is None:
        return None
    if as_of_date is None:
        as_of_date = date.today()
    if call_date <= as_of_date:
        return None

    cash_flows = build_ytc_cash_flows(
        last_price=last_price,
        par=par,
        per_period_dividend=per_period_dividend,
        distribution_dates=distribution_dates,
        call_date=call_date,
        as_of_date=as_of_date,
    )
    if len(cash_flows) < 2:
        return None
    return xirr_percent(cash_flows)


def ytc30(
    last_price: Optional[float],
    par: Optional[float],
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    call_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """
    Compute YTC30 as a non-annualized 30-day raw return percentage.

    YTC30 is intentionally separate from YTC XIRR:
      - YTC XIRR remains the annualized IRR-to-call metric.
      - YTC30 is the raw 30-day gain/loss if redeemed at par in 30 days.
    """
    if as_of_date is None:
        as_of_date = date.today()

    # Kept for signature compatibility with existing callers; YTC30 always uses a 30-day horizon.
    _ = call_date
    effective_call_date = as_of_date + timedelta(days=30)
    cash_flows = build_ytc_cash_flows(
        last_price=last_price,
        par=par,
        per_period_dividend=per_period_dividend,
        distribution_dates=distribution_dates,
        call_date=effective_call_date,
        as_of_date=as_of_date,
    )
    if len(cash_flows) < 2:
        return None

    initial = float(cash_flows[0][1])
    if initial >= 0:
        return None
    cost = abs(initial)
    if cost <= 0:
        return None

    inflows = sum(float(amount) for _, amount in cash_flows[1:])
    raw_return_pct = ((inflows - cost) / cost) * 100.0
    return round(raw_return_pct, 4)
