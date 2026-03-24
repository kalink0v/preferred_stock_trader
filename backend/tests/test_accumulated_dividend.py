"""
Unit tests for accumulated dividend calculation (ex-dividend anchored).

See docs/FORMULAS.md Section 1.
"""

from datetime import date

from calculations.accumulated_dividend import (
    accumulated_dividend,
    default_days_in_ex_period,
    days_in_period,
    days_since_last_ex,
    first_scheduled_payment_after,
    get_ex_dates_for_accrual,
    get_payment_dates_from_distribution,
    parse_distribution_dates,
    resolve_days_in_ex_period,
)


def test_abrpd_example_from_formulas():
    """
    ABRpD: Quarterly, $0.3984 per quarter.
    Last ex Jan 30 2026, next ex Apr 30 2026 -> calendar period 90 days.
    If today is Feb 24 2026: Days_Elapsed=25, Accumulated = (25/90) × 0.3984 = $0.1107
    """
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 4, 30)
    as_of = date(2026, 2, 24)
    per_period = 0.3984

    result = accumulated_dividend(
        last_ex,
        per_period,
        as_of_date=as_of,
        next_ex_date=next_ex,
        frequency=4,
    )
    assert result is not None
    assert abs(result - 0.1107) < 0.0001


def test_days_since_last_ex():
    last_ex = date(2026, 1, 30)
    as_of = date(2026, 2, 24)
    assert days_since_last_ex(last_ex, as_of) == 25


def test_days_in_period_calendar_between_ex_anchors():
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 4, 30)
    assert days_in_period(last_ex, next_ex) == 90


def test_default_days_quarterly_and_monthly():
    assert default_days_in_ex_period(4) == 90
    assert default_days_in_ex_period(12) == 30
    assert default_days_in_ex_period(2) == 180
    assert default_days_in_ex_period(1) == 365


def test_resolve_days_calendar_overrides_default():
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 4, 30)
    assert resolve_days_in_ex_period(last_ex, next_ex, 4) == 90


def test_resolve_days_uses_default_when_next_ex_missing():
    last_ex = date(2026, 1, 30)
    assert resolve_days_in_ex_period(last_ex, None, 4) == 90
    assert resolve_days_in_ex_period(last_ex, None, 12) == 30


def test_accumulated_quarterly_default_when_next_ex_missing():
    """When next_ex is unknown, Days_In_Period = 90 for quarterly."""
    last_ex = date(2026, 1, 30)
    as_of = date(2026, 2, 24)
    per_period = 0.3984
    result = accumulated_dividend(
        last_ex,
        per_period,
        as_of_date=as_of,
        next_ex_date=None,
        frequency=4,
    )
    assert result is not None
    assert abs(result - (25 / 90) * per_period) < 1e-6


def test_accumulated_monthly_default_when_next_ex_missing():
    """When next_ex is unknown, Days_In_Period = 30 for monthly."""
    last_ex = date(2026, 1, 15)
    as_of = date(2026, 1, 25)
    per_period = 0.10
    result = accumulated_dividend(
        last_ex,
        per_period,
        as_of_date=as_of,
        next_ex_date=None,
        frequency=12,
    )
    assert result is not None
    assert abs(result - (10 / 30) * per_period) < 1e-6


def test_accumulated_calendar_period_when_both_ex_known():
    """When last_ex and next_ex exist, period length is calendar (next_ex - last_ex).days."""
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 5, 15)
    as_of = date(2026, 3, 1)
    per_period = 1.0
    days = (next_ex - last_ex).days
    elapsed = (as_of - last_ex).days
    result = accumulated_dividend(
        last_ex,
        per_period,
        as_of_date=as_of,
        next_ex_date=next_ex,
        frequency=4,
    )
    assert result is not None
    assert abs(result - (elapsed / days) * per_period) < 1e-6


def test_accumulated_suspended_returns_zero():
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 4, 30)
    result = accumulated_dividend(
        last_ex,
        0.3984,
        as_of_date=date(2026, 2, 24),
        next_ex_date=next_ex,
        frequency=4,
        is_suspended=True,
    )
    assert result == 0.0


def test_accumulated_on_next_ex_date_full_period():
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 4, 30)
    as_of = date(2026, 4, 30)
    result = accumulated_dividend(
        last_ex,
        0.3984,
        as_of_date=as_of,
        next_ex_date=next_ex,
        frequency=4,
    )
    assert result is not None
    assert abs(result - 0.3984) < 0.0001


def test_accumulated_on_last_ex_date_zero():
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 4, 30)
    as_of = date(2026, 1, 30)
    result = accumulated_dividend(
        last_ex,
        0.3984,
        as_of_date=as_of,
        next_ex_date=next_ex,
        frequency=4,
    )
    assert result is not None
    assert result == 0.0


def test_accumulated_none_last_ex():
    assert (
        accumulated_dividend(
            None,
            0.3984,
            next_ex_date=date(2026, 4, 30),
            frequency=4,
        )
        is None
    )


def test_accumulated_none_next_ex_requires_frequency_for_period():
    """Without next_ex and without frequency, period length cannot be resolved."""
    assert (
        accumulated_dividend(
            date(2026, 1, 30),
            0.3984,
            as_of_date=date(2026, 2, 24),
            next_ex_date=None,
            frequency=None,
        )
        is None
    )


def test_accumulated_zero_per_period():
    result = accumulated_dividend(
        date(2026, 1, 30),
        0.0,
        as_of_date=date(2026, 2, 24),
        next_ex_date=date(2026, 4, 30),
        frequency=4,
    )
    assert result is None


def test_parse_distribution_dates():
    pairs = parse_distribution_dates("1/30, 4/30, 7/30 & 10/30")
    assert pairs == [(1, 30), (4, 30), (7, 30), (10, 30)]


def test_parse_distribution_dates_empty():
    assert parse_distribution_dates("") == []
    assert parse_distribution_dates(None) == []


def test_get_payment_dates_from_distribution():
    last, next_ = get_payment_dates_from_distribution(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 2, 24)
    )
    assert last == date(2026, 1, 30)
    assert next_ == date(2026, 4, 30)


def test_get_payment_dates_from_distribution_mid_year():
    last, next_ = get_payment_dates_from_distribution(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 7, 15)
    )
    assert last == date(2026, 4, 30)
    assert next_ == date(2026, 7, 30)


def test_get_ex_dates_for_accrual_empty_db_matches_schedule():
    last_ex, next_ex = get_ex_dates_for_accrual(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 2, 24), ex_dates_from_db=None
    )
    l2, n2 = get_payment_dates_from_distribution(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 2, 24)
    )
    assert (last_ex, next_ex) == (l2, n2)


def test_get_ex_dates_for_accrual_prefers_db_and_infers_next_from_gap():
    """DB ex-dates drive last_ex; next from gap between last two ex dates."""
    wrong_schedule = "12/30, 3/30, 6/30, 9/30"
    ex_dates = [date(2025, 12, 10), date(2026, 3, 12)]
    as_of = date(2026, 3, 24)
    last_ex, next_ex = get_ex_dates_for_accrual(wrong_schedule, as_of, ex_dates_from_db=ex_dates)
    assert last_ex == date(2026, 3, 12)
    gap = date(2026, 3, 12) - date(2025, 12, 10)
    assert next_ex == date(2026, 3, 12) + gap


def test_get_ex_dates_for_accrual_next_ex_from_db():
    ex_dates = [
        date(2025, 12, 15),
        date(2026, 3, 15),
        date(2026, 6, 15),
    ]
    last_ex, next_ex = get_ex_dates_for_accrual(
        "3/15, 6/15, 9/15, 12/15", date(2026, 3, 20), ex_dates_from_db=ex_dates
    )
    assert last_ex == date(2026, 3, 15)
    assert next_ex == date(2026, 6, 15)


def test_first_scheduled_payment_after():
    assert first_scheduled_payment_after(
        "1/15, 4/15, 7/15, 10/15", date(2026, 3, 16)
    ) == date(2026, 4, 15)


def test_accrued_with_ex_gap_matches_pro_rata():
    """Two historical ex dates; next inferred; period = calendar gap."""
    wrong_schedule = "12/30, 3/30, 6/30, 9/30"
    ex_dates = [date(2025, 12, 10), date(2026, 3, 12)]
    as_of = date(2026, 3, 24)
    last_ex, next_ex = get_ex_dates_for_accrual(
        wrong_schedule, as_of, ex_dates_from_db=ex_dates
    )
    assert last_ex == date(2026, 3, 12)
    gap_days = (next_ex - last_ex).days if last_ex and next_ex else None
    assert gap_days is not None and gap_days > 0

    acc = accumulated_dividend(
        last_ex,
        0.5,
        as_of_date=as_of,
        next_ex_date=next_ex,
        frequency=4,
    )
    days_elapsed = (as_of - last_ex).days
    expected = (days_elapsed / gap_days) * 0.5
    assert acc is not None
    assert abs(acc - expected) < 1e-6
    assert days_elapsed == 12


def test_jxn_style_accumulated_dividend_ex_anchored():
    """
    Schedule string can disagree with data; ex dates from DB anchor accrual.
    """
    wrong_schedule = "12/30, 3/30, 6/30, 9/30"
    ex_dates = [date(2025, 12, 10), date(2026, 3, 12)]
    as_of = date(2026, 3, 24)
    last_ex, next_ex = get_ex_dates_for_accrual(
        wrong_schedule, as_of, ex_dates_from_db=ex_dates
    )
    assert last_ex == date(2026, 3, 12)
    gap = date(2026, 3, 12) - date(2025, 12, 10)
    assert next_ex == date(2026, 3, 12) + gap

    per_quarter = 0.5
    acc = accumulated_dividend(
        last_ex,
        per_quarter,
        as_of_date=as_of,
        next_ex_date=next_ex,
        frequency=4,
    )
    assert acc is not None
    expected = (12 / gap.days) * per_quarter
    assert abs(acc - expected) < 1e-6


def test_get_payment_dates_from_distribution_year_boundary():
    last, next_ = get_payment_dates_from_distribution(
        "1/30, 4/30, 7/30 & 10/30", date(2026, 12, 15)
    )
    assert last == date(2026, 10, 30)
    assert next_ == date(2027, 1, 30)


# --- Known values (ex anchors from quarterly schedule) ---

ABRpD_PER_PERIOD = 1.5938 / 4
ABRpE_PER_PERIOD = 1.5625 / 4
ACGLN_PER_PERIOD = 2.0 / 4
ACGLO_PER_PERIOD = 1.8125 / 4

DIST_DATES_QUARTERLY = "1/30, 4/30, 7/30 & 10/30"


def test_abrpd_known_values_mid_period():
    last_ex, next_ex = get_payment_dates_from_distribution(
        DIST_DATES_QUARTERLY, date(2026, 3, 15)
    )
    acc = accumulated_dividend(
        last_ex,
        ABRpD_PER_PERIOD,
        as_of_date=date(2026, 3, 15),
        next_ex_date=next_ex,
        frequency=4,
    )
    assert acc is not None
    assert last_ex == date(2026, 1, 30)
    assert next_ex == date(2026, 4, 30)
    days_elapsed = (date(2026, 3, 15) - date(2026, 1, 30)).days
    period_days = (date(2026, 4, 30) - date(2026, 1, 30)).days
    expected = (days_elapsed / period_days) * ABRpD_PER_PERIOD
    assert abs(acc - expected) < 0.0001


def test_abrpe_known_values():
    last_ex = date(2026, 1, 30)
    next_ex = date(2026, 4, 30)
    acc = accumulated_dividend(
        last_ex,
        ABRpE_PER_PERIOD,
        as_of_date=date(2026, 2, 24),
        next_ex_date=next_ex,
        frequency=4,
    )
    assert acc is not None
    assert abs(acc - 0.1085) < 0.0001


def test_acgln_known_values():
    last_ex = date(2026, 7, 30)
    next_ex = date(2026, 10, 30)
    acc = accumulated_dividend(
        last_ex,
        ACGLN_PER_PERIOD,
        as_of_date=date(2026, 8, 15),
        next_ex_date=next_ex,
        frequency=4,
    )
    assert acc is not None
    expected = (16 / 92) * ACGLN_PER_PERIOD
    assert abs(acc - expected) < 0.0001


def test_acglo_known_values():
    last_ex = date(2026, 4, 30)
    next_ex = date(2026, 7, 30)
    acc = accumulated_dividend(
        last_ex,
        ACGLO_PER_PERIOD,
        as_of_date=date(2026, 5, 15),
        next_ex_date=next_ex,
        frequency=4,
    )
    assert acc is not None
    days_elapsed = (date(2026, 5, 15) - date(2026, 4, 30)).days
    period_days = (date(2026, 7, 30) - date(2026, 4, 30)).days
    expected = (days_elapsed / period_days) * ACGLO_PER_PERIOD
    assert abs(acc - expected) < 0.0001


def test_full_flow_abrpd_distribution_dates():
    last_ex, next_ex = get_payment_dates_from_distribution(
        DIST_DATES_QUARTERLY, date(2026, 10, 10)
    )
    assert last_ex == date(2026, 7, 30)
    assert next_ex == date(2026, 10, 30)
    acc = accumulated_dividend(
        last_ex,
        ABRpD_PER_PERIOD,
        as_of_date=date(2026, 10, 10),
        next_ex_date=next_ex,
        frequency=4,
    )
    assert acc is not None
    expected = (72 / 92) * ABRpD_PER_PERIOD
    assert abs(acc - expected) < 0.0001
