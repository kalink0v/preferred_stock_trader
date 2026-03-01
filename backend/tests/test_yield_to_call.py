"""
Unit tests for Yield to Call (YTC) calculations.

Step 13.4: Test YTC Simple against known reference values.
Reference: docs/FORMULAS.md Section 9 and docs/API_PLAN.md example payloads.
"""

from datetime import date, timedelta

from calculations.yield_to_call import (
    build_ytc_cash_flows,
    years_until_call,
    ytc30,
    ytc_simple,
    ytc_xirr,
)


def _expected_raw_30_day_return(
    *,
    last_price: float,
    par: float,
    per_period_dividend: float,
    distribution_dates: str,
    as_of: date,
) -> float:
    flows = build_ytc_cash_flows(
        last_price=last_price,
        par=par,
        per_period_dividend=per_period_dividend,
        distribution_dates=distribution_dates,
        call_date=as_of + timedelta(days=30),
        as_of_date=as_of,
    )
    cost = abs(float(flows[0][1]))
    inflows = sum(float(amount) for _, amount in flows[1:])
    return ((inflows - cost) / cost) * 100.0


def test_years_until_call_future_date():
    """Years until call uses a 365.25 basis."""
    result = years_until_call(date(2026, 6, 2), as_of_date=date(2026, 2, 24))
    assert result is not None
    assert abs(result - (98 / 365.25)) < 0.000001


def test_ytc_simple_known_abrpd_reference_value():
    """
    ABRpD-like reference from project docs.

    Inputs used throughout docs:
    - par=25.00
    - last_price=17.45
    - dividends_until_call=0.5429
    - call_date=2026-06-02

    API docs show ~172.9221 for this case. Our date-based year calculation uses
    exact calendar days and should be very close.
    """
    result = ytc_simple(
        par=25.0,
        last_price=17.45,
        dividends_until_call=0.5429,
        call_date=date(2026, 6, 2),
        as_of_date=date(2026, 2, 24),
    )
    assert result is not None
    assert abs(result - 172.9221) < 0.1


def test_ytc_simple_none_when_no_call_date():
    """YTC is null when call date does not exist."""
    assert ytc_simple(25.0, 17.45, 0.4, call_date=None, as_of_date=date(2026, 2, 24)) is None


def test_ytc_simple_none_when_call_date_not_future():
    """YTC is null when call date is today or in the past."""
    assert (
        ytc_simple(
            par=25.0,
            last_price=17.45,
            dividends_until_call=0.4,
            call_date=date(2026, 2, 24),
            as_of_date=date(2026, 2, 24),
        )
        is None
    )
    assert (
        ytc_simple(
            par=25.0,
            last_price=17.45,
            dividends_until_call=0.4,
            call_date=date(2026, 2, 23),
            as_of_date=date(2026, 2, 24),
        )
        is None
    )


def test_build_ytc_cash_flows_quarterly_known_dates():
    """Cash flows include purchase, interim dividend(s), and redemption + pro-rated final dividend."""
    flows = build_ytc_cash_flows(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=date(2026, 6, 2),
        as_of_date=date(2026, 2, 24),
    )
    assert len(flows) == 3
    assert flows[0] == (date(2026, 2, 24), -17.45)
    assert flows[1] == (date(2026, 4, 30), 0.3984)
    # 33/91 of one quarterly dividend accrued from Apr 30 to Jun 2.
    assert flows[2][0] == date(2026, 6, 2)
    assert abs(flows[2][1] - 25.1444) < 0.001


def test_build_ytc_cash_flows_does_not_double_count_call_date_dividend():
    """If call_date is a scheduled payment date, final dividend appears only in redemption flow."""
    flows = build_ytc_cash_flows(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=date(2026, 4, 30),
        as_of_date=date(2026, 2, 24),
    )
    assert flows == [
        (date(2026, 2, 24), -17.45),
        (date(2026, 4, 30), 25.3984),
    ]


def test_ytc_xirr_simple_one_year_no_dividends():
    """No dividend case reduces to basic IRR: -1000 today, +1100 in 1 year -> ~10%."""
    result = ytc_xirr(
        last_price=1000.0,
        par=1100.0,
        per_period_dividend=0.0,
        distribution_dates=None,
        call_date=date(2027, 1, 1),
        as_of_date=date(2026, 1, 1),
    )
    assert result is not None
    assert abs(result - 10.0) < 0.05


def test_ytc_xirr_none_when_call_date_not_future():
    """YTC XIRR is null when call date is missing/past/today."""
    assert (
        ytc_xirr(
            last_price=17.45,
            par=25.0,
            per_period_dividend=0.3984,
            distribution_dates="1/30, 4/30, 7/30 & 10/30",
            call_date=None,
            as_of_date=date(2026, 2, 24),
        )
        is None
    )


def test_ytc_xirr_known_abrpd_reference_value():
    """
    ABRpD-like YTC XIRR reference from project docs/API examples.

    Uses documented as-of/call window and quarterly schedule.
    """
    result = ytc_xirr(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=date(2026, 6, 2),
        as_of_date=date(2026, 2, 24),
    )
    assert result is not None
    assert abs(result - 317.3047) < 1.0


def test_ytc30_is_raw_30_day_return_not_xirr():
    """YTC30 should be a 30-day raw return percentage, not annualized XIRR."""
    as_of = date(2026, 2, 24)
    call = date(2026, 6, 2)  # Intentionally future; YTC30 should still use 30-day horizon.
    ytc_xirr_val = ytc_xirr(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=call,
        as_of_date=as_of,
    )
    ytc30_val = ytc30(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=call,
        as_of_date=as_of,
    )
    assert ytc_xirr_val is not None
    assert ytc30_val is not None
    expected_raw = _expected_raw_30_day_return(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        as_of=as_of,
    )
    assert abs(ytc30_val - expected_raw) < 0.0001
    assert abs(ytc30_val - ytc_xirr_val) > 1.0


def test_ytc30_uses_same_30_day_horizon_for_missing_past_or_future_call():
    """YTC30 should ignore call_date and always evaluate the same 30-day raw return."""
    as_of = date(2026, 2, 24)
    expected_raw = _expected_raw_30_day_return(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        as_of=as_of,
    )

    missing_call = ytc30(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=None,
        as_of_date=as_of,
    )
    past_call = ytc30(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=date(2026, 1, 15),
        as_of_date=as_of,
    )
    future_call = ytc30(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        call_date=date(2026, 12, 1),
        as_of_date=as_of,
    )

    assert missing_call is not None
    assert past_call is not None
    assert future_call is not None
    assert abs(missing_call - expected_raw) < 0.0001
    assert abs(past_call - expected_raw) < 0.0001
    assert abs(future_call - expected_raw) < 0.0001
    assert (
        ytc_xirr(
            last_price=17.45,
            par=25.0,
            per_period_dividend=0.3984,
            distribution_dates="1/30, 4/30, 7/30 & 10/30",
            call_date=date(2026, 2, 24),
            as_of_date=date(2026, 2, 24),
        )
        is None
    )
