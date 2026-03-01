"""
Accumulated Dividend calculation.

Step 12.1: Compute days since last payment, days in period, accrued amount.
Step 12.2: Edge case — no accrual between ex-date and payment date.
Reference: docs/FORMULAS.md Section 1.
"""

from datetime import date
from decimal import Decimal
import re
from typing import Optional


def parse_distribution_dates(distribution_dates: Optional[str]) -> list[tuple[int, int]]:
    """
    Parse distribution_dates string (e.g., "1/30, 4/30, 7/30 & 10/30") into (month, day) pairs.

    Handles formats like:
    - "1/30, 4/30, 7/30 & 10/30"
    - "1/15, 4/15, 7/15, 10/15"
    - "15th of each month" (not supported; returns empty)

    Returns:
        List of (month, day) tuples, sorted by calendar order within a year.
    """
    if not distribution_dates or not distribution_dates.strip():
        return []

    pairs: list[tuple[int, int]] = []
    # Split on comma, "&", "and"
    parts = re.split(r"[,&\s]+", distribution_dates.strip())
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # Match "1/30" or "01/30"
        m = re.match(r"(\d{1,2})/(\d{1,2})", part)
        if m:
            month = int(m.group(1))
            day = int(m.group(2))
            if 1 <= month <= 12 and 1 <= day <= 31:
                pairs.append((month, day))

    # Sort by (month, day) so we can find next/previous
    pairs.sort(key=lambda p: (p[0], p[1]))
    return pairs


def get_payment_dates_from_distribution(
    distribution_dates: Optional[str],
    as_of: date,
) -> tuple[Optional[date], Optional[date]]:
    """
    Derive last and next payment dates from distribution_dates string.

    Args:
        distribution_dates: e.g., "1/30, 4/30, 7/30 & 10/30"
        as_of: Reference date (typically today)

    Returns:
        (last_payment_date, next_payment_date). Either may be None if cannot derive.
    """
    pairs = parse_distribution_dates(distribution_dates)
    if not pairs:
        return None, None

    # Build list of dates for current and adjacent years
    def make_date(year: int, month: int, day: int) -> Optional[date]:
        try:
            return date(year, month, day)
        except ValueError:
            return None

    # Collect all payment dates in range (as_of - 400 days to as_of + 400 days)
    all_dates: list[date] = []
    for y in (as_of.year - 1, as_of.year, as_of.year + 1):
        for m, d in pairs:
            dt = make_date(y, m, d)
            if dt:
                all_dates.append(dt)
    all_dates.sort()

    last_payment: Optional[date] = None
    next_payment: Optional[date] = None
    for d in all_dates:
        if d <= as_of:
            last_payment = d
        if d > as_of:
            next_payment = d
            break

    return last_payment, next_payment


def accumulated_dividend(
    last_payment_date: Optional[date],
    next_payment_date: Optional[date],
    per_period_dividend: Optional[float],
    as_of_date: Optional[date] = None,
    next_ex_date: Optional[date] = None,
    is_suspended: bool = False,
) -> Optional[float]:
    """
    Compute accumulated dividend (dollar amount accrued since last payment).

    Formula: Accumulated Dividend = (Days_Elapsed / Days_In_Period) × Per_Period_Dividend

    Args:
        last_payment_date: Date of last dividend payment.
        next_payment_date: Date of next scheduled dividend payment.
        per_period_dividend: Dividend amount per period (Annual Amount / Frequency).
        as_of_date: Reference date (default: today).
        next_ex_date: Ex-date of the next dividend (for edge case).
        is_suspended: If True, return 0 (suspended dividends).

    Returns:
        Accumulated dividend in dollars, or None if cannot compute.
        Returns 0.0 (as float) for edge cases (suspended, between ex and payment).
    """
    if as_of_date is None:
        as_of_date = date.today()

    if is_suspended:
        return 0.0

    # Edge case: between ex-date and payment date — no accrual (FORMULAS.md)
    if next_ex_date is not None and next_payment_date is not None:
        if next_ex_date <= as_of_date < next_payment_date:
            return 0.0

    if last_payment_date is None or next_payment_date is None:
        return None
    if per_period_dividend is None or per_period_dividend <= 0:
        return None

    days_elapsed = (as_of_date - last_payment_date).days
    days_in_period = (next_payment_date - last_payment_date).days

    if days_in_period <= 0:
        return None
    if days_elapsed < 0:
        # Today is before last payment (shouldn't happen with correct inputs)
        return 0.0
    if days_elapsed >= days_in_period:
        # Past next payment — cap at one period's worth (safety)
        days_elapsed = days_in_period

    accrued = float(
        Decimal(str(days_elapsed))
        / Decimal(str(days_in_period))
        * Decimal(str(per_period_dividend))
    )
    return round(accrued, 6)


def days_since_last_payment(
    last_payment_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[int]:
    """Calendar days from last payment date to as_of_date. None if last_payment_date is None."""
    if last_payment_date is None:
        return None
    if as_of_date is None:
        as_of_date = date.today()
    return (as_of_date - last_payment_date).days


def days_in_period(
    last_payment_date: Optional[date],
    next_payment_date: Optional[date],
) -> Optional[int]:
    """Calendar days between last and next payment date. None if either is None."""
    if last_payment_date is None or next_payment_date is None:
        return None
    return (next_payment_date - last_payment_date).days
