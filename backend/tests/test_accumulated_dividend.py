"""
Unit tests for accumulated dividend calculation.

Step 12.1/12.3: Verify formula and edge cases per docs/FORMULAS.md Section 1.
Step 12.3: Tests with known values from seed data (ABRpD, ABRpE, ACGLN, ACGLO).
"""

from datetime import date

import pytest

from calculations.accumulated_dividend import (
    accumulated_dividend,
    days_in_period,
    days_since_last_payment,
    get_payment_dates_from_distribution,
    parse_distribution_dates,
)


def test_abrpd_example_from_formulas():
    """
    ABRpD: Quarterly, $0.3984 per quarter.
    Last payment Jan 30 2026, next payment Apr 30 2026.
    If today is Feb 24 2026: Days_Elapsed=25, Days_In_Period=90.
    Accumulated = (25/90) × 0.3984 = $0.1107
    """
    last = date(2026, 1, 30)
    next_ = date(2026, 4, 30)
    as_of = date(2026, 2, 24)
    per_period = 0.3984

    result = accumulated_dividend(last, next_, per_period, as_of_date=as_of)
    assert result is not None
    assert abs(result - 0.1107) < 0.0001


def test_days_since_last_payment():
    last = date(2026, 1, 30)
    as_of = date(2026, 2, 24)
    assert days_since_last_payment(last, as_of) == 25


def test_days_in_period():
    last = date(2026, 1, 30)
    next_ = date(2026, 4, 30)
    assert days_in_period(last, next_) == 90


def test_accumulated_suspended_returns_zero():
    last = date(2026, 1, 30)
    next_ = date(2026, 4, 30)
    result = accumulated_dividend(
        last, next_, 0.3984, as_of_date=date(2026, 2, 24), is_suspended=True
    )
    assert result == 0.0


def test_accumulated_between_ex_and_payment_returns_zero():
    """
    Edge case: today between ex-date and payment date — no accrual.
    Ex-date Feb 15, payment date Feb 28. Today Feb 20 -> accumulated = 0.
    """
    last = date(2026, 1, 15)  # last payment
    next_ = date(2026, 2, 28)  # next payment
    next_ex = date(2026, 2, 15)  # ex-date for that dividend
    as_of = date(2026, 2, 20)  # between ex and payment

    result = accumulated_dividend(
        last, next_, 0.25, as_of_date=as_of, next_ex_date=next_ex
    )
    assert result == 0.0


def test_accumulated_on_payment_date():
    """On payment date itself, accrual should be full period (or we're at boundary)."""
    last = date(2026, 1, 30)
    next_ = date(2026, 4, 30)
    as_of = date(2026, 4, 30)  # exactly next payment date
    result = accumulated_dividend(last, next_, 0.3984, as_of_date=as_of)
    assert result is not None
    assert abs(result - 0.3984) < 0.0001


def test_accumulated_on_last_payment_date():
    """On last payment date, days_elapsed=0 -> accrued=0."""
    last = date(2026, 1, 30)
    next_ = date(2026, 4, 30)
    as_of = date(2026, 1, 30)
    result = accumulated_dividend(last, next_, 0.3984, as_of_date=as_of)
    assert result is not None
    assert result == 0.0


def test_accumulated_none_last_payment():
    assert accumulated_dividend(None, date(2026, 4, 30), 0.3984) is None


def test_accumulated_none_next_payment():
    assert accumulated_dividend(date(2026, 1, 30), None, 0.3984) is None


def test_accumulated_zero_per_period():
    result = accumulated_dividend(
        date(2026, 1, 30), date(2026, 4, 30), 0.0, as_of_date=date(2026, 2, 24)
    )
    assert result is None


def test_parse_distribution_dates():
    pairs = parse_distribution_dates("1/30, 4/30, 7/30 & 10/30")
    assert pairs == [(1, 30), (4, 30), (7, 30), (10, 30)]


def test_parse_distribution_dates_empty():
    assert parse_distribution_dates("") == []
    assert parse_distribution_dates(None) == []


def test_get_payment_dates_from_distribution():
    """For 1/30, 4/30, 7/30, 10/30 with as_of Feb 24 2026: last=Jan 30, next=Apr 30."""
    last, next_ = get_payment_dates_from_distribution(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 2, 24)
    )
    assert last == date(2026, 1, 30)
    assert next_ == date(2026, 4, 30)


def test_get_payment_dates_from_distribution_mid_year():
    """As_of Jul 15 2026: last=Apr 30, next=Jul 30."""
    last, next_ = get_payment_dates_from_distribution(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 7, 15)
    )
    assert last == date(2026, 4, 30)
    assert next_ == date(2026, 7, 30)


def test_get_payment_dates_from_distribution_year_boundary():
    """As_of Dec 15 2026: last=Oct 30, next=Jan 30 2027."""
    last, next_ = get_payment_dates_from_distribution(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 12, 15)
    )
    assert last == date(2026, 10, 30)
    assert next_ == date(2027, 1, 30)


# --- Step 12.3: Tests with known values from seed data ---

# Per-period dividend = annual_amount / frequency (from seed_test_data.py)
ABRpD_PER_PERIOD = 1.5938 / 4  # 0.39845
ABRpE_PER_PERIOD = 1.5625 / 4  # 0.390625
ACGLN_PER_PERIOD = 2.0 / 4  # 0.5
ACGLO_PER_PERIOD = 1.8125 / 4  # 0.453125

DIST_DATES_QUARTERLY = "1/30, 4/30, 7/30 & 10/30"


def test_abrpd_known_values_mid_period():
    """
    ABRpD: annual_amount=1.5938, frequency=4 -> per_period=0.39845.
    Distribution 1/30, 4/30, 7/30, 10/30. As_of Mar 15 2026.
    Jan 30 to Mar 15 = 44 days elapsed, Jan 30 to Apr 30 = 90 days in period.
    Accumulated = (44/90) * 0.39845
    """
    last, next_ = get_payment_dates_from_distribution(
        DIST_DATES_QUARTERLY, date(2026, 3, 15)
    )
    acc = accumulated_dividend(last, next_, ABRpD_PER_PERIOD, as_of_date=date(2026, 3, 15))
    assert acc is not None
    days_elapsed = (date(2026, 3, 15) - date(2026, 1, 30)).days
    days_in_period = (date(2026, 4, 30) - date(2026, 1, 30)).days
    expected = (days_elapsed / days_in_period) * ABRpD_PER_PERIOD
    assert abs(acc - expected) < 0.0001


def test_abrpe_known_values():
    """
    ABRpE: annual_amount=1.5625, frequency=4 -> per_period=0.390625.
    As_of Feb 24 2026: 25 days elapsed, 90 in period.
    Accumulated = (25/90) * 0.390625 = 0.1085
    """
    last = date(2026, 1, 30)
    next_ = date(2026, 4, 30)
    acc = accumulated_dividend(last, next_, ABRpE_PER_PERIOD, as_of_date=date(2026, 2, 24))
    assert acc is not None
    assert abs(acc - 0.1085) < 0.0001


def test_acgln_known_values():
    """
    ACGLN: annual_amount=2.0, frequency=4 -> per_period=0.5.
    As_of Aug 15 2026: 16 days after Jul 30, 92 days in period (Jul 30 to Oct 30).
    Accumulated = (16/92) * 0.5 = 0.0870
    """
    last = date(2026, 7, 30)
    next_ = date(2026, 10, 30)
    acc = accumulated_dividend(last, next_, ACGLN_PER_PERIOD, as_of_date=date(2026, 8, 15))
    assert acc is not None
    expected = (16 / 92) * ACGLN_PER_PERIOD
    assert abs(acc - expected) < 0.0001


def test_acglo_known_values():
    """
    ACGLO: annual_amount=1.8125, frequency=4 -> per_period=0.453125.
    As_of May 15 2026: Apr 30 to May 15 = 15 days elapsed, Apr 30 to Jul 30 = 91 days in period.
    Accumulated = (15/91) * 0.453125
    """
    last = date(2026, 4, 30)
    next_ = date(2026, 7, 30)
    acc = accumulated_dividend(last, next_, ACGLO_PER_PERIOD, as_of_date=date(2026, 5, 15))
    assert acc is not None
    days_elapsed = (date(2026, 5, 15) - date(2026, 4, 30)).days
    days_in_period = (date(2026, 7, 30) - date(2026, 4, 30)).days
    expected = (days_elapsed / days_in_period) * ACGLO_PER_PERIOD
    assert abs(acc - expected) < 0.0001


def test_full_flow_abrpd_distribution_dates():
    """
    Full flow: distribution_dates -> last/next payment -> accumulated.
    ABRpD with "1/30, 4/30, 7/30 & 10/30", as_of Oct 10 2026.
    Last=Jul 30, next=Oct 30. Days_elapsed=72, days_in_period=92.
    """
    last, next_ = get_payment_dates_from_distribution(
        DIST_DATES_QUARTERLY, date(2026, 10, 10)
    )
    assert last == date(2026, 7, 30)
    assert next_ == date(2026, 10, 30)
    acc = accumulated_dividend(last, next_, ABRpD_PER_PERIOD, as_of_date=date(2026, 10, 10))
    assert acc is not None
    expected = (72 / 92) * ABRpD_PER_PERIOD
    assert abs(acc - expected) < 0.0001
