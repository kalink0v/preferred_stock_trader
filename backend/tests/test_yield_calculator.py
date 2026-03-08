"""
Unit tests for the Milestone 28 yield calculator helper.
"""

from datetime import date, timedelta

from calculations.yield_calculator import (
    YieldCalculatorInput,
    calculate_yield_metrics,
)


def test_yield_calculator_fixed_reference_case_matches_docs():
    result = calculate_yield_metrics(
        YieldCalculatorInput(
            last_price=17.45,
            par=25.0,
            coupon=6.375,
            annual_amount=1.5938,
            frequency=4,
            distribution_dates="1/30, 4/30, 7/30 & 10/30",
            call_date=date(2026, 6, 2),
        ),
        as_of_date=date(2026, 2, 24),
    )

    assert result.cy is not None
    assert abs(result.cy - 9.1335) < 0.01
    assert result.ytc_simple is not None
    assert abs(result.ytc_simple - 172.9221) < 0.1
    assert result.ytc_xirr is not None
    assert abs(result.ytc_xirr - 317.3047) < 1.0
    assert result.ytw == result.cy
    assert result.cash_flow_horizon == "call"
    assert result.cash_flow_end_date == date(2026, 6, 2)
    assert len(result.cash_flows) == 3
    assert result.cash_flows[0].type == "purchase"
    assert result.cash_flows[-1].type == "redemption"


def test_yield_calculator_resolves_floating_benchmark_rate():
    result = calculate_yield_metrics(
        YieldCalculatorInput(
            last_price=20.0,
            par=25.0,
            frequency=4,
            distribution_dates="3/15, 6/15, 9/15 & 12/15",
            fi_type="Floating",
            benchmark_type="SOFR3M",
            fixed_rate=3.0,
            arrc_value=0.1,
            min_rate=7.5,
            max_rate=9.0,
        ),
        as_of_date=date(2026, 3, 7),
        benchmark_lookup=lambda key: 5.0 if key == "SOFR3M" else None,
    )

    assert result.resolved_benchmark_rate == 5.0
    assert result.cy_float == 10.0
    assert result.cy == 10.0
    assert result.effective_rate == 8.1
    assert result.current_annual_amount == 2.025
    assert result.cash_flow_horizon == "30d"
    assert result.cash_flow_end_date == date(2026, 4, 6)


def test_yield_calculator_uses_30_day_horizon_without_redemption_dates():
    as_of_date = date(2026, 3, 7)
    result = calculate_yield_metrics(
        YieldCalculatorInput(
            last_price=24.5,
            par=25.0,
            coupon=7.0,
            frequency=4,
            distribution_dates="1/15, 4/15, 7/15 & 10/15",
        ),
        as_of_date=as_of_date,
    )

    assert result.cash_flow_horizon == "30d"
    assert result.cash_flow_end_date == as_of_date + timedelta(days=30)
    assert len(result.cash_flows) >= 2
    assert result.total_cash_flows is not None
    assert result.net_return_pct is not None
