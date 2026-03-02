"""
Dividend Until 30 Days calculation.

Step 15.2: Create Dividend Until 30 Days.
Reference: docs/FORMULAS.md Section 11.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Optional

from calculations.accumulated_dividend import parse_distribution_dates
from calculations.dividends_until_date import dividends_until_date


def _final_dividend_at_redemption(
    per_period_dividend: Optional[float],
    distribution_dates: Optional[str],
    redemption_date: date,
) -> float:
    """
    Final dividend component at redemption date.

    - Full period dividend if redemption_date is an exact payment date.
    - Otherwise, pro-rated accrual from prior scheduled payment date.
    """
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

    prev_dt: Optional[date] = None
    next_dt: Optional[date] = None
    for dt in schedule:
        if dt < redemption_date:
            prev_dt = dt
        elif dt > redemption_date:
            next_dt = dt
            break

    if prev_dt is None or next_dt is None:
        return 0.0

    days_elapsed = (redemption_date - prev_dt).days
    days_in_period = (next_dt - prev_dt).days
    if days_elapsed <= 0 or days_in_period <= 0:
        return 0.0

    return float(
        Decimal(str(per_period_dividend))
        * Decimal(str(days_elapsed))
        / Decimal(str(days_in_period))
    )


def dividends_until_30_days(
    distribution_dates: Optional[str],
    per_period_dividend: Optional[float],
    as_of_date: Optional[date] = None,
) -> Optional[float]:
    """
    Compute total dividends received over the next 30 days.

    Includes:
      - Interim full dividend payments strictly before the 30-day redemption date.
      - Final full/pro-rated dividend at the redemption date.
    """
    if per_period_dividend is None or per_period_dividend <= 0:
        return None
    if as_of_date is None:
        as_of_date = date.today()

    redemption_date = as_of_date + timedelta(days=30)
    projected = dividends_until_date(
        distribution_dates=distribution_dates,
        per_period_dividend=per_period_dividend,
        target_date=redemption_date,
        start_date=as_of_date,
    )
    interim_total = sum(amount for payment_date, amount in projected if payment_date < redemption_date)
    final_dividend = _final_dividend_at_redemption(
        per_period_dividend=per_period_dividend,
        distribution_dates=distribution_dates,
        redemption_date=redemption_date,
    )
    return round(float(interim_total + final_dividend), 6)
