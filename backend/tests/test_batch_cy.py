from datetime import date

from calculations.batch_cy import (
    _active_reset_rule,
    _fit_numeric_8_4,
    _projected_dividend_cash_flows,
)
from models.rate_reset_schedule import RateResetSchedule


def test_projected_dividend_cash_flows_splits_pre_post_call_rate():
    flows = _projected_dividend_cash_flows(
        distribution_dates="1/15, 4/15, 7/15, 10/15",
        start_date=date(2026, 1, 1),
        target_date=date(2026, 12, 31),
        call_date=date(2026, 6, 30),
        pre_call_per_period=0.40,
        post_call_per_period=0.60,
    )

    # 4/15 is pre-call, 7/15 and 10/15 are post-call.
    assert flows == [
        (date(2026, 1, 15), 0.40),
        (date(2026, 4, 15), 0.40),
        (date(2026, 7, 15), 0.60),
        (date(2026, 10, 15), 0.60),
    ]


def test_projected_dividend_cash_flows_uses_per_date_callback():
    flows = _projected_dividend_cash_flows(
        distribution_dates="1/15, 4/15, 7/15, 10/15",
        start_date=date(2029, 1, 1),
        target_date=date(2029, 12, 31),
        call_date=date(2024, 7, 1),
        pre_call_per_period=0.40,
        post_call_per_period=0.60,
        per_period_for_date=lambda dt: 0.50 if dt < date(2029, 7, 1) else 0.70,
    )
    assert flows == [
        (date(2029, 1, 15), 0.50),
        (date(2029, 4, 15), 0.50),
        (date(2029, 7, 15), 0.70),
        (date(2029, 10, 15), 0.70),
    ]


def test_active_reset_rule_selects_matching_date_tier():
    rules = [
        RateResetSchedule(
            security_id=1,
            benchmark_type="SOFR3M",
            spread_pct=5.01,
            effective_from=date(2049, 7, 1),
            effective_to=None,
        ),
        RateResetSchedule(
            security_id=1,
            benchmark_type="SOFR3M",
            spread_pct=4.26,
            effective_from=date(2029, 7, 1),
            effective_to=date(2049, 6, 30),
        ),
        RateResetSchedule(
            security_id=1,
            benchmark_type="SOFR3M",
            spread_pct=4.01,
            effective_from=date(2024, 7, 1),
            effective_to=date(2029, 6, 30),
        ),
    ]
    assert _active_reset_rule(rules, date(2026, 1, 1)).spread_pct == 4.01
    assert _active_reset_rule(rules, date(2035, 1, 1)).spread_pct == 4.26
    assert _active_reset_rule(rules, date(2055, 1, 1)).spread_pct == 5.01


def test_fit_numeric_8_4_clamps_out_of_range_values():
    assert _fit_numeric_8_4(None) is None
    assert _fit_numeric_8_4(123.456789) == 123.4568
    # Regression: observed scheduler overflow from ytc_simple=10633.0098
    assert _fit_numeric_8_4(10633.0098) == 9999.9999
    assert _fit_numeric_8_4(21305.0992) == 9999.9999
    assert _fit_numeric_8_4(-21305.0992) == -9999.9999
