"""
Unit tests for floating-rate coupon calculations.

Step 14.1: Effective Rate = clamp(benchmark + spread + ARRC, min, max)
Step 14.4: Current Annual Amount (floaters) = Effective Rate * Par
Reference: docs/FORMULAS.md Section 6.
"""

from datetime import date

from calculations.floating_rate import (
    clamp_rate,
    current_annual_amount_floating,
    effective_reset_rate,
    effective_floating_rate,
    per_period_dividend_floating,
    reset_period_start,
)


def test_effective_floating_rate_abrpf_sofr3m_reference():
    """
    Step 14.3 reference case:
    ABRpF with SOFR3M benchmark from FORMULAS.md.

    4.31 + 3.6668 + 0.26161 = 8.23841 (no floor/cap).
    """
    result = effective_floating_rate(
        benchmark_rate=4.31,
        fixed_spread=3.6668,
        arrc_value=0.26161,
        min_rate=None,
        max_rate=None,
    )
    assert result is not None
    assert abs(result - 8.23841) < 0.000001


def test_effective_floating_rate_with_floor():
    """When raw rate is below floor, result is floor."""
    result = effective_floating_rate(
        benchmark_rate=0.5,
        fixed_spread=1.0,
        arrc_value=0.0,
        min_rate=2.0,
        max_rate=None,
    )
    assert result == 2.0


def test_effective_floating_rate_with_cap():
    """When raw rate is above cap, result is cap."""
    result = effective_floating_rate(
        benchmark_rate=6.0,
        fixed_spread=2.0,
        arrc_value=1.0,
        min_rate=None,
        max_rate=8.0,
    )
    assert result == 8.0


def test_effective_floating_rate_inside_bounds():
    """When raw rate is within bounds, no clamp is applied."""
    result = effective_floating_rate(
        benchmark_rate=4.0,
        fixed_spread=2.0,
        arrc_value=0.2,
        min_rate=5.0,
        max_rate=7.0,
    )
    assert result == 6.2


def test_effective_floating_rate_missing_required_inputs():
    """Benchmark and spread are required inputs."""
    assert effective_floating_rate(None, 2.0) is None
    assert effective_floating_rate(4.0, None) is None


def test_clamp_rate_none_input():
    """None raw rate returns None."""
    assert clamp_rate(None, 1.0, 10.0) is None


def test_current_annual_amount_floating_abrpf_reference():
    """ABRpF-style example: 8.23841% on $25 par -> 2.0596 annual amount."""
    result = current_annual_amount_floating(effective_rate=8.23841, par=25.0)
    assert result is not None
    assert abs(result - 2.0596) < 0.0001


def test_current_annual_amount_floating_invalid_inputs():
    """Missing/invalid inputs return None."""
    assert current_annual_amount_floating(None, 25.0) is None
    assert current_annual_amount_floating(8.0, None) is None
    assert current_annual_amount_floating(8.0, 0.0) is None
    assert current_annual_amount_floating(8.0, -25.0) is None


def test_per_period_dividend_floating_actual_360():
    """Pro-rata floaters use actual/360 day count."""
    # 2.0596 annual amount, 92-day period -> 2.0596 * 92/360 = 0.5263
    result = per_period_dividend_floating(
        current_annual_amount=2.0596,
        frequency=4,
        is_pro_rata=True,
        day_count_convention="actual/360",
        days_in_period=92,
    )
    assert result is not None
    assert abs(result - 0.5263) < 0.0001


def test_per_period_dividend_floating_non_pro_rata():
    """Non-pro-rata floaters use annual/frequency."""
    result = per_period_dividend_floating(
        current_annual_amount=2.0596,
        frequency=4,
        is_pro_rata=False,
        day_count_convention=None,
        days_in_period=90,
    )
    assert result is not None
    assert abs(result - 0.5149) < 0.0001


def test_projection_uses_current_indicated_annual_amount():
    """
    Step 14.7 convention for floaters:
    projection uses current indicated annual amount, not legacy stated annual amount.
    """
    # If current indicated annual is 2.0 and quarterly frequency, projected per-period is 0.5.
    result = per_period_dividend_floating(
        current_annual_amount=2.0,
        frequency=4,
        is_pro_rata=False,
    )
    assert result == 0.5


def test_per_period_dividend_floating_invalid_inputs():
    assert per_period_dividend_floating(None, 4) is None
    assert per_period_dividend_floating(2.0, None) is None
    assert per_period_dividend_floating(2.0, 0) is None
    assert (
        per_period_dividend_floating(
            2.0,
            4,
            is_pro_rata=True,
            day_count_convention="actual/360",
            days_in_period=None,
        )
        is None
    )


def test_effective_reset_rate_t5y_plus_fixed_rate():
    result = effective_reset_rate(
        benchmark_rate=4.20,
        fixed_rate=5.10,
        min_rate=None,
        max_rate=None,
    )
    assert result is not None
    assert abs(result - 9.30) < 0.000001


def test_effective_reset_rate_with_cap_floor():
    assert effective_reset_rate(1.0, 1.0, min_rate=3.0, max_rate=8.0) == 3.0
    assert effective_reset_rate(6.0, 4.0, min_rate=3.0, max_rate=8.0) == 8.0


def test_reset_period_start_uses_5y_steps_from_call_date():
    call_dt = date(2020, 10, 15)
    assert reset_period_start(call_dt, date(2021, 1, 1)) == date(2020, 10, 15)
    assert reset_period_start(call_dt, date(2026, 10, 16)) == date(2025, 10, 15)
    assert reset_period_start(call_dt, date(2032, 6, 1)) == date(2030, 10, 15)
