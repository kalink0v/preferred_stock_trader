"""
Unit tests for Dividend Until 30 Days calculation.

Step 15.2: Create Dividend Until 30 Days.
Reference: docs/FORMULAS.md Section 11.
"""

from datetime import date

from calculations.dividends_until_30 import dividends_until_30_days


def test_dividends_until_30_days_exact_payment_date_uses_full_dividend():
    """
    If redemption date is exactly a payment date, include one full dividend.

    As-of 2026-03-31 -> redemption 2026-04-30 for quarterly ABRpD-style schedule.
    """
    result = dividends_until_30_days(
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        per_period_dividend=0.3984,
        as_of_date=date(2026, 3, 31),
    )
    assert result is not None
    assert abs(result - 0.3984) < 0.000001


def test_dividends_until_30_days_non_payment_date_uses_prorated_accrual():
    """
    If redemption date is between payment dates, use pro-rated final accrual.

    As-of 2026-02-24 -> redemption 2026-03-26.
    Prior payment: 2026-01-30, next payment: 2026-04-30 (90-day period).
    Pro-rated final dividend = 55/90 * 0.3984.
    """
    result = dividends_until_30_days(
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        per_period_dividend=0.3984,
        as_of_date=date(2026, 2, 24),
    )
    assert result is not None
    expected = (55 / 90) * 0.3984
    assert abs(result - expected) < 0.000001


def test_dividends_until_30_days_includes_interim_payments_plus_final_accrual():
    """
    Include both interim cash dividends and final redemption-date accrual.

    As-of 2026-04-10 -> redemption 2026-05-10:
    - Interim full payment on 2026-04-30: 0.3984
    - Final accrual from 2026-04-30 to 2026-05-10 in a 91-day period to 2026-07-30.
    """
    result = dividends_until_30_days(
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        per_period_dividend=0.3984,
        as_of_date=date(2026, 4, 10),
    )
    assert result is not None
    expected = 0.3984 + ((10 / 91) * 0.3984)
    assert abs(result - expected) < 0.000001


def test_dividends_until_30_days_none_for_invalid_inputs():
    """Invalid/absent per-period amount returns None."""
    assert (
        dividends_until_30_days(
            distribution_dates="1/30, 4/30, 7/30 & 10/30",
            per_period_dividend=None,
            as_of_date=date(2026, 2, 24),
        )
        is None
    )
    assert (
        dividends_until_30_days(
            distribution_dates="1/30, 4/30, 7/30 & 10/30",
            per_period_dividend=0.0,
            as_of_date=date(2026, 2, 24),
        )
        is None
    )
