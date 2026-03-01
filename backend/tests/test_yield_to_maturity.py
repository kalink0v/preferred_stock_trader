"""
Unit tests for Yield to Maturity (YTM) calculations.

Step 13.9: YTM Simple and YTM XIRR.
Reference: docs/FORMULAS.md Section 10.
"""

from datetime import date

from calculations.yield_to_maturity import (
    build_ytm_cash_flows,
    years_until_maturity,
    ytm_simple,
    ytm_xirr,
)


def test_years_until_maturity_future_date():
    """Years to maturity uses a 365.25 basis."""
    result = years_until_maturity(date(2027, 6, 2), as_of_date=date(2026, 2, 24))
    assert result is not None
    assert abs(result - ((date(2027, 6, 2) - date(2026, 2, 24)).days / 365.25)) < 0.000001


def test_ytm_simple_known_formula_value():
    """YTM simple should follow the documented formula exactly."""
    result = ytm_simple(
        par=25.0,
        last_price=17.45,
        dividends_until_maturity=1.1952,
        maturity_date=date(2026, 10, 30),
        as_of_date=date(2026, 2, 24),
    )
    assert result is not None
    years = (date(2026, 10, 30) - date(2026, 2, 24)).days / 365.25
    expected = (((25.0 - 17.45 + 1.1952) / years) / 17.45) * 100
    assert abs(result - expected) < 0.01


def test_ytm_simple_none_when_no_or_past_maturity():
    """Perpetual or matured securities should return None for YTM."""
    assert ytm_simple(25.0, 17.45, 1.0, None, as_of_date=date(2026, 2, 24)) is None
    assert (
        ytm_simple(
            25.0,
            17.45,
            1.0,
            date(2026, 2, 24),
            as_of_date=date(2026, 2, 24),
        )
        is None
    )


def test_build_ytm_cash_flows_quarterly_known_dates():
    """Cash flows include purchase, interim dividends, and maturity redemption flow."""
    flows = build_ytm_cash_flows(
        last_price=17.45,
        par=25.0,
        per_period_dividend=0.3984,
        distribution_dates="1/30, 4/30, 7/30 & 10/30",
        maturity_date=date(2026, 10, 30),
        as_of_date=date(2026, 2, 24),
    )
    assert flows == [
        (date(2026, 2, 24), -17.45),
        (date(2026, 4, 30), 0.3984),
        (date(2026, 7, 30), 0.3984),
        (date(2026, 10, 30), 25.3984),
    ]


def test_ytm_xirr_simple_one_year_no_dividends():
    """No-dividend one-year case should solve to ~10%."""
    result = ytm_xirr(
        last_price=1000.0,
        par=1100.0,
        per_period_dividend=0.0,
        distribution_dates=None,
        maturity_date=date(2027, 1, 1),
        as_of_date=date(2026, 1, 1),
    )
    assert result is not None
    assert abs(result - 10.0) < 0.05


def test_ytm_xirr_none_when_no_or_past_maturity():
    """YTM XIRR is None when maturity is missing or non-future."""
    assert (
        ytm_xirr(
            last_price=17.45,
            par=25.0,
            per_period_dividend=0.3984,
            distribution_dates="1/30, 4/30, 7/30 & 10/30",
            maturity_date=None,
            as_of_date=date(2026, 2, 24),
        )
        is None
    )
    assert (
        ytm_xirr(
            last_price=17.45,
            par=25.0,
            per_period_dividend=0.3984,
            distribution_dates="1/30, 4/30, 7/30 & 10/30",
            maturity_date=date(2026, 2, 24),
            as_of_date=date(2026, 2, 24),
        )
        is None
    )
