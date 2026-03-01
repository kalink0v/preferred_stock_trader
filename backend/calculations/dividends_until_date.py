"""
Future dividend projection utilities.

Step 13.1: Generate future dividend payment dates and amounts between a start
date and a target date.
Reference: docs/FORMULAS.md Section 8.
"""

from datetime import date
from decimal import Decimal
from typing import Optional

from calculations.accumulated_dividend import parse_distribution_dates


def _safe_date(year: int, month: int, day: int) -> Optional[date]:
    """Return a valid date or None for invalid month/day combinations."""
    try:
        return date(year, month, day)
    except ValueError:
        return None


def generate_future_payment_dates(
    distribution_dates: Optional[str],
    start_date: date,
    target_date: date,
) -> list[date]:
    """
    Generate future payment dates from distribution pattern between two dates.

    Args:
        distribution_dates: Human-readable payment pattern, e.g.
            "1/30, 4/30, 7/30 & 10/30".
        start_date: Lower bound reference date (typically today).
        target_date: Upper bound date (call date, maturity date, etc.).

    Returns:
        Sorted payment dates where start_date < payment_date <= target_date.
        Returns an empty list if inputs are invalid or no dates match.
    """
    if target_date <= start_date:
        return []

    month_day_pairs = parse_distribution_dates(distribution_dates)
    if not month_day_pairs:
        return []

    candidates: list[date] = []
    for year in range(start_date.year, target_date.year + 1):
        for month, day in month_day_pairs:
            dt = _safe_date(year, month, day)
            if dt is None:
                continue
            if start_date < dt <= target_date:
                candidates.append(dt)

    candidates.sort()
    return candidates


def dividends_until_date(
    distribution_dates: Optional[str],
    per_period_dividend: Optional[float],
    target_date: Optional[date],
    start_date: Optional[date] = None,
) -> list[tuple[date, float]]:
    """
    Build projected dividend cash flows between start_date and target_date.

    Args:
        distribution_dates: Payment schedule text from `securities.distribution_dates`.
        per_period_dividend: Dividend amount paid on each payment date.
        target_date: End date for projection.
        start_date: Start date for projection. Defaults to today.

    Returns:
        List of (payment_date, amount) tuples sorted by date.
        Empty list if projection cannot be generated.
    """
    if target_date is None or per_period_dividend is None:
        return []
    if per_period_dividend <= 0:
        return []

    if start_date is None:
        start_date = date.today()

    payment_dates = generate_future_payment_dates(
        distribution_dates=distribution_dates,
        start_date=start_date,
        target_date=target_date,
    )

    amount = float(Decimal(str(per_period_dividend)))
    return [(payment_date, amount) for payment_date in payment_dates]


def total_dividends_until_date(
    distribution_dates: Optional[str],
    per_period_dividend: Optional[float],
    target_date: Optional[date],
    start_date: Optional[date] = None,
) -> float:
    """
    Sum projected dividends up to target_date.

    Returns:
        Total projected dividends as float. Returns 0.0 when none are projected.
    """
    cash_flows = dividends_until_date(
        distribution_dates=distribution_dates,
        per_period_dividend=per_period_dividend,
        target_date=target_date,
        start_date=start_date,
    )
    total = sum(amount for _, amount in cash_flows)
    return round(total, 6)
