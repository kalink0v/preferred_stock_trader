"""
Unit tests for future dividend projection date generation.

Step 13.2: Test dividend date generator with a quarterly stock (known dates).
Reference: docs/FORMULAS.md Section 8.
"""

from datetime import date

from calculations.dividends_until_date import (
    dividends_until_date,
    generate_future_payment_dates,
    total_dividends_until_date,
)


def test_generate_future_payment_dates_quarterly_known_dates():
    """
    Quarterly pattern: 1/30, 4/30, 7/30, 10/30.
    From Feb 24 2026 to Oct 30 2026 we should get:
    Apr 30, Jul 30, Oct 30.
    """
    result = generate_future_payment_dates(
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        start_date=date(2026, 2, 24),
        target_date=date(2026, 10, 30),
    )
    assert result == [date(2026, 4, 30), date(2026, 7, 30), date(2026, 10, 30)]


def test_generate_future_payment_dates_excludes_start_date_boundary():
    """Only dates strictly after start_date are included."""
    result = generate_future_payment_dates(
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        start_date=date(2026, 4, 30),
        target_date=date(2026, 10, 30),
    )
    assert result == [date(2026, 7, 30), date(2026, 10, 30)]


def test_dividends_until_date_quarterly_cash_flows():
    """Projected cash flow list uses one amount per generated payment date."""
    flows = dividends_until_date(
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        per_period_dividend=0.3984,
        target_date=date(2026, 10, 30),
        start_date=date(2026, 2, 24),
    )
    assert flows == [
        (date(2026, 4, 30), 0.3984),
        (date(2026, 7, 30), 0.3984),
        (date(2026, 10, 30), 0.3984),
    ]


def test_total_dividends_until_date_quarterly_sum():
    """Total projected dividends equals per-period amount times number of dates."""
    total = total_dividends_until_date(
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        per_period_dividend=0.3984,
        target_date=date(2026, 10, 30),
        start_date=date(2026, 2, 24),
    )
    assert abs(total - 1.1952) < 0.000001
