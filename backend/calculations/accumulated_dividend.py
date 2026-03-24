"""
Accumulated Dividend calculation.

Ex-dividend anchor: accrual runs from `last_ex` (day 0) toward the next period end.
When the next ex-date is unknown, period length defaults by frequency (see FORMULAS.md).
Reference: docs/FORMULAS.md Section 1.
"""

from datetime import date
from decimal import Decimal
import re
from typing import Optional

# Years to scan when finding the next scheduled anchor after a given date
_YEAR_SCAN = (-1, 0, 1, 2)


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
    parts = re.split(r"[,&\s]+", distribution_dates.strip())
    for part in parts:
        part = part.strip()
        if not part:
            continue
        m = re.match(r"(\d{1,2})/(\d{1,2})", part)
        if m:
            month = int(m.group(1))
            day = int(m.group(2))
            if 1 <= month <= 12 and 1 <= day <= 31:
                pairs.append((month, day))

    pairs.sort(key=lambda p: (p[0], p[1]))
    return pairs


def get_payment_dates_from_distribution(
    distribution_dates: Optional[str],
    as_of: date,
) -> tuple[Optional[date], Optional[date]]:
    """
    Derive last and next calendar anchors from distribution_dates string.

    Used as ex-date placeholders when dividend history is sparse. Month/day pairs are
    projected into calendar dates around `as_of` (same logic as before; name kept for callers).

    Args:
        distribution_dates: e.g., "1/30, 4/30, 7/30 & 10/30"
        as_of: Reference date (typically today)

    Returns:
        (last_anchor_date, next_anchor_date). Either may be None if cannot derive.
    """
    pairs = parse_distribution_dates(distribution_dates)
    if not pairs:
        return None, None

    def make_date(year: int, month: int, day: int) -> Optional[date]:
        try:
            return date(year, month, day)
        except ValueError:
            return None

    all_dates: list[date] = []
    for y in (as_of.year - 1, as_of.year, as_of.year + 1):
        for m, d in pairs:
            dt = make_date(y, m, d)
            if dt:
                all_dates.append(dt)
    all_dates.sort()

    last_anchor: Optional[date] = None
    next_anchor: Optional[date] = None
    for d in all_dates:
        if d <= as_of:
            last_anchor = d
        if d > as_of:
            next_anchor = d
            break

    return last_anchor, next_anchor


def first_scheduled_payment_after(
    distribution_dates: Optional[str],
    after: date,
) -> Optional[date]:
    """
    Smallest calendar anchor from distribution_dates strictly after `after`.

    Used to infer a provisional next ex-date when history does not include a future ex.
    """
    pairs = parse_distribution_dates(distribution_dates)
    if not pairs:
        return None

    candidates: list[date] = []
    for y in (after.year + offset for offset in _YEAR_SCAN):
        for m, d in pairs:
            try:
                dt = date(y, m, d)
            except ValueError:
                continue
            if dt > after:
                candidates.append(dt)
    return min(candidates) if candidates else None


def _infer_next_ex_from_gap(
    sorted_unique_ex_dates: list[date],
    as_of: date,
) -> Optional[date]:
    """If we have at least two ex-dates on or before as_of, project next ex using the last gap."""
    past = [d for d in sorted_unique_ex_dates if d <= as_of]
    if len(past) < 2:
        return None
    last, prev = past[-1], past[-2]
    gap = last - prev
    if gap.days <= 0:
        return None
    return last + gap


def default_days_in_ex_period(frequency: int | None) -> int | None:
    """
    Default calendar length for an accrual period when the next ex-date is unknown.

    Maps: 12 -> 30 (monthly), 4 -> 90 (quarterly), 2 -> 180 (semi-annual), 1 -> 365 (annual).
    """
    if frequency is None:
        return None
    if frequency == 12:
        return 30
    if frequency == 4:
        return 90
    if frequency == 2:
        return 180
    if frequency == 1:
        return 365
    return None


def resolve_days_in_ex_period(
    last_ex: date,
    next_ex: Optional[date],
    frequency: Optional[int],
) -> Optional[int]:
    """
    Days in the current accrual period: calendar days to next ex when known; else frequency default.

    When `next_ex` is known and after `last_ex`, uses (next_ex - last_ex).days.
    Otherwise uses `default_days_in_ex_period(frequency)`.
    """
    if next_ex is not None and next_ex > last_ex:
        days = (next_ex - last_ex).days
        if days > 0:
            return days
    return default_days_in_ex_period(frequency)


def get_ex_dates_for_accrual(
    distribution_dates: Optional[str],
    as_of: date,
    *,
    ex_dates_from_db: Optional[list[date]] = None,
) -> tuple[Optional[date], Optional[date]]:
    """
    Resolve last_ex and next_ex for accumulated dividend.

    Prefers ex-dates from `ex_dates_from_db` (dividends.ex_date). Falls back to month/day
    anchors parsed from `distribution_dates`, then gap inference, then the next anchor
    after last_ex from the schedule string.

    Args:
        distribution_dates: Month/day schedule on the security (ex-anchor placeholders).
        as_of: Valuation date.
        ex_dates_from_db: All known ex-dates for the security (duplicates allowed).

    Returns:
        (last_ex, next_ex). next_ex may be None if no future/derived anchor exists; callers
        then rely on `resolve_days_in_ex_period` with frequency defaults for period length.
    """
    unique_ex = sorted(set(ex_dates_from_db or []))
    last_db = max((d for d in unique_ex if d <= as_of), default=None)
    next_db = min((d for d in unique_ex if d > as_of), default=None)

    last_sched, next_sched = get_payment_dates_from_distribution(distribution_dates, as_of)

    last_ex = last_db if last_db is not None else last_sched

    next_ex: Optional[date]
    if next_db is not None:
        next_ex = next_db
    else:
        next_ex = _infer_next_ex_from_gap(unique_ex, as_of)
        if next_ex is None and last_ex is not None:
            next_ex = first_scheduled_payment_after(distribution_dates, last_ex)
        if next_ex is None:
            next_ex = next_sched

    return last_ex, next_ex


def accumulated_dividend(
    last_ex_date: Optional[date],
    per_period_dividend: Optional[float],
    as_of_date: Optional[date] = None,
    *,
    next_ex_date: Optional[date] = None,
    frequency: Optional[int] = None,
    is_suspended: bool = False,
) -> Optional[float]:
    """
    Compute accumulated dividend (dollar amount accrued since last ex-date).

    Formula: Accumulated Dividend = (Days_Elapsed / Days_In_Period) × Per_Period_Dividend
    Days_Elapsed = (as_of - last_ex_date).days
    Days_In_Period = resolve_days_in_ex_period(last_ex_date, next_ex_date, frequency)

    Args:
        last_ex_date: Latest ex-date on or before as_of.
        per_period_dividend: Dividend amount per period (Annual Amount / Frequency for fixed).
        as_of_date: Reference date (default: today).
        next_ex_date: Next ex-date after as_of when known (optional).
        frequency: Used when next_ex is unknown to choose default period length.
        is_suspended: If True, return 0 (suspended dividends).

    Returns:
        Accumulated dividend in dollars, or None if cannot compute.
    """
    if as_of_date is None:
        as_of_date = date.today()

    if is_suspended:
        return 0.0

    if last_ex_date is None:
        return None
    if per_period_dividend is None or per_period_dividend <= 0:
        return None

    days_in_period_val = resolve_days_in_ex_period(last_ex_date, next_ex_date, frequency)
    if days_in_period_val is None or days_in_period_val <= 0:
        return None

    days_elapsed = (as_of_date - last_ex_date).days
    if days_elapsed < 0:
        return 0.0
    if days_elapsed >= days_in_period_val:
        days_elapsed = days_in_period_val

    accrued = float(
        Decimal(str(days_elapsed))
        / Decimal(str(days_in_period_val))
        * Decimal(str(per_period_dividend))
    )
    return round(accrued, 6)


def days_since_last_ex(
    last_ex_date: Optional[date],
    as_of_date: Optional[date] = None,
) -> Optional[int]:
    """Calendar days from last ex-date to as_of_date. None if last_ex_date is None."""
    if last_ex_date is None:
        return None
    if as_of_date is None:
        as_of_date = date.today()
    return (as_of_date - last_ex_date).days


def days_in_period(
    last_anchor_date: date,
    next_anchor_date: date,
) -> Optional[int]:
    """Calendar days between two ex anchors (both required). None if invalid."""
    if next_anchor_date <= last_anchor_date:
        return None
    return (next_anchor_date - last_anchor_date).days
