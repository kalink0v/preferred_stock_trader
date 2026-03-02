"""
Unit tests for current yield calculations.

Step 11.2: ABRpD (annual_amount=1.5938, last_price=17.45), CY should be ~9.13%
Step 11.6: CY DIV formula tests.
Step 11.8: Comprehensive tests for CY DIV and selection logic.
Step 12.6: CY Stripped formula tests.
"""

import pytest
from datetime import date, timedelta

from calculations.current_yield import (
    RATE_REGIME_FIXED,
    RATE_REGIME_FLOATING,
    RATE_REGIME_RESET_5Y,
    classify_rate_regime,
    cy_div,
    cy_fixed,
    cy_float,
    cy_stripped,
    is_variable_rate_regime,
    is_floating,
    select_cy,
)


def test_cy_fixed_abrpd():
    """ABRpD: annual_amount=1.5938, last_price=17.45 -> CY ~9.13%"""
    result = cy_fixed(annual_amount=1.5938, last_price=17.45)
    assert result is not None
    assert 9.1 <= result <= 9.2
    assert abs(result - 9.1335) < 0.01


def test_cy_fixed_none_annual_amount():
    """Returns None when annual_amount is None."""
    assert cy_fixed(None, 17.45) is None


def test_cy_fixed_none_last_price():
    """Returns None when last_price is None."""
    assert cy_fixed(1.5938, None) is None


def test_cy_fixed_zero_price():
    """Returns None when last_price is 0 (division by zero)."""
    assert cy_fixed(1.5938, 0) is None


def test_cy_fixed_negative_price():
    """Returns None when last_price is negative."""
    assert cy_fixed(1.5938, -1) is None


def test_cy_fixed_typical_values():
    """Typical preferred: 6% on $25 par, price $20 -> 7.5%."""
    result = cy_fixed(annual_amount=1.50, last_price=20.0)
    assert result is not None
    assert abs(result - 7.5) < 0.01


# Step 11.6: CY DIV formula
def test_cy_div_quarterly():
    """Quarterly $0.40 div, freq=4, price $17.50 -> (0.40*4)/17.50 = 9.14%."""
    result = cy_div(dividend_amount=0.40, frequency=4, last_price=17.50)
    assert result is not None
    assert abs(result - 9.1429) < 0.01


def test_cy_div_monthly():
    """Monthly $0.10 div, freq=12, price $12 -> (0.10*12)/12 = 10%."""
    result = cy_div(dividend_amount=0.10, frequency=12, last_price=12.0)
    assert result is not None
    assert abs(result - 10.0) < 0.01


def test_cy_div_none_inputs():
    """Returns None when any input is None."""
    assert cy_div(None, 4, 17.50) is None
    assert cy_div(0.40, None, 17.50) is None
    assert cy_div(0.40, 4, None) is None


def test_cy_div_invalid_inputs():
    """Returns None when price or frequency is invalid."""
    assert cy_div(0.40, 4, 0) is None
    assert cy_div(0.40, 4, -1) is None
    assert cy_div(0.40, 0, 17.50) is None


# Step 14.5: CY FLOAT formula
def test_cy_float_formula_reference():
    """CY_FLOAT = (benchmark + spread) * par / last."""
    result = cy_float(
        benchmark_rate=4.31,
        fixed_spread=3.6668,
        par=25.0,
        last_price=22.18,
    )
    assert result is not None
    expected = ((4.31 + 3.6668) / 100 * 25.0) / 22.18 * 100
    assert abs(result - expected) < 0.01


def test_cy_float_none_or_invalid_inputs():
    assert cy_float(None, 3.0, 25.0, 20.0) is None
    assert cy_float(4.0, None, 25.0, 20.0) is None
    assert cy_float(4.0, 3.0, None, 20.0) is None
    assert cy_float(4.0, 3.0, 25.0, None) is None
    assert cy_float(4.0, 3.0, 0.0, 20.0) is None
    assert cy_float(4.0, 3.0, 25.0, 0.0) is None


# Step 11.7: CY selection logic
def test_select_cy_fixed_uses_cy_fixed():
    """Fixed rate -> use CY_FIXED."""
    assert select_cy(False, False, 9.13, None) == 9.13
    assert select_cy(False, True, 9.13, 8.5) == 9.13  # fixed ignores dividend


def test_select_cy_floating_with_dividend_uses_cy_div():
    """Floating + dividend -> use CY_DIV."""
    assert select_cy(True, True, 9.13, 8.5) == 8.5


def test_select_cy_floating_no_dividend_uses_cy_float():
    """Floating, no dividend -> use CY_FLOAT (None until M14)."""
    assert select_cy(True, False, 9.13, None, None) is None
    assert select_cy(True, False, 9.13, None, 7.2) == 7.2  # when cy_float provided


# Step 11.8: Additional CY DIV and selection logic tests
def test_select_cy_fixed_none_cy_fixed_returns_none():
    """Fixed rate with no cy_fixed (e.g. no annual_amount) -> None."""
    assert select_cy(False, False, None, 8.5) is None


def test_select_cy_floating_with_dividend_but_cy_div_none_returns_none():
    """Floating + has_dividend but cy_div computed as None -> None (invalid div data)."""
    assert select_cy(True, True, 9.13, None) is None


def test_select_cy_floating_prefers_cy_div_over_cy_fixed():
    """When floating with dividend, cy_div is used even if cy_fixed differs."""
    assert select_cy(True, True, 10.0, 8.0) == 8.0


def test_cy_div_semi_annual():
    """Semi-annual $0.50 div, freq=2, price $25 -> 4%."""
    result = cy_div(dividend_amount=0.50, frequency=2, last_price=25.0)
    assert result is not None
    assert abs(result - 4.0) < 0.01


def test_cy_div_zero_dividend_yields_zero():
    """Zero dividend amount -> 0% yield."""
    result = cy_div(0, 4, 17.50)
    assert result is not None
    assert result == 0.0


def test_is_floating_fixed_never_floating():
    """fi_type Fixed -> never floating."""
    assert is_floating("Fixed", "SOFR3M", None) is False
    assert is_floating("Fixed", "SOFR3M", date.today()) is False


def test_is_floating_pure_floater_always_floating():
    """fi_type Floating -> always floating."""
    assert is_floating("Floating", "SOFR3M", None) is True
    assert is_floating("Floating", "SOFR3M", date.today() + timedelta(days=365)) is True


def test_is_floating_fixed_to_float_before_call():
    """Fixed-to-Float before call_date -> not yet floating."""
    future_call = date.today() + timedelta(days=30)
    assert is_floating("Fixed-to-Float", "SOFR3M", future_call) is False


def test_is_floating_fixed_to_float_after_call():
    """Fixed-to-Float on or after call_date -> floating."""
    past_call = date.today() - timedelta(days=1)
    assert is_floating("Fixed-to-Float", "SOFR3M", past_call) is True
    assert is_floating("Fixed-to-Float", "SOFR3M", date.today()) is True


def test_is_floating_no_benchmark_type():
    """No benchmark_type -> never floating."""
    assert is_floating("Floating", None, None) is False
    assert is_floating("Fixed-to-Float", None, date.today()) is False


def test_is_floating_fixed_to_float_null_call_treated_as_fixed():
    """Fixed-to-Float with null call_date -> not floating (conservative)."""
    assert is_floating("Fixed-to-Float", "SOFR3M", None) is False


def test_classify_rate_regime_fix_float_pre_call():
    future_call = date.today() + timedelta(days=30)
    assert (
        classify_rate_regime(
            rate_type="Fix-Float",
            fi_type="Fixed-to-Float",
            benchmark_type="SOFR3M",
            call_date=future_call,
            as_of_date=date.today(),
        )
        == RATE_REGIME_FIXED
    )


def test_classify_rate_regime_fix_float_post_call():
    past_call = date.today() - timedelta(days=1)
    assert (
        classify_rate_regime(
            rate_type="Fix-Float",
            fi_type="Fixed-to-Float",
            benchmark_type="SOFR3M",
            call_date=past_call,
            as_of_date=date.today(),
        )
        == RATE_REGIME_FLOATING
    )


def test_classify_rate_regime_fix_reset_post_call():
    past_call = date.today() - timedelta(days=1)
    assert (
        classify_rate_regime(
            rate_type="Fix-Reset",
            fi_type="Fixed",
            benchmark_type="T5Y",
            call_date=past_call,
            as_of_date=date.today(),
        )
        == RATE_REGIME_RESET_5Y
    )


def test_is_variable_rate_regime_true_for_floating_and_reset():
    assert is_variable_rate_regime(RATE_REGIME_FLOATING) is True
    assert is_variable_rate_regime(RATE_REGIME_RESET_5Y) is True
    assert is_variable_rate_regime(RATE_REGIME_FIXED) is False


# Step 12.6: CY Stripped
def test_cy_stripped_fixed_rate():
    """
    ABRpD: annual_distribution=1.5938, accumulated=0.1107, last_stripped=17.3393.
    CY Stripped = (1.5938 - 0.1107) / 17.3393 * 100 = 8.55%
    """
    result = cy_stripped(1.5938, 0.1107, 17.3393)
    assert result is not None
    expected = (1.5938 - 0.1107) / 17.3393 * 100
    assert abs(result - expected) < 0.01


def test_cy_stripped_zero_accumulated():
    """No accrued -> CY Stripped = annual_distribution / last_stripped * 100"""
    result = cy_stripped(1.5, 0.0, 20.0)
    assert result is not None
    assert abs(result - 7.5) < 0.01


def test_cy_stripped_none_inputs():
    assert cy_stripped(None, 0.1, 17.0) is not None  # ann=None -> 0
    assert cy_stripped(1.5, None, 17.0) is not None  # acc=None -> 0
    assert cy_stripped(1.5, 0.1, None) is None
    assert cy_stripped(1.5, 0.1, 0) is None


def test_cy_stripped_negative_numerator_clamped():
    """If accumulated > annual_distribution, clamp numerator to 0 -> 0%"""
    result = cy_stripped(0.5, 1.0, 17.0)
    assert result is not None
    assert result == 0.0
