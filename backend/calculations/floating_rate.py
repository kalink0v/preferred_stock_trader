"""
Floating-rate coupon calculations.

Step 14.1: Effective Rate = clamp(benchmark + spread + ARRC, min, max)
Step 14.4: Current Annual Amount (floaters) = Effective Rate * Par
Step 14.6: Pro rata per-period dividend using actual/360 day count.
Reference: docs/FORMULAS.md Section 6.
"""

from decimal import Decimal
from datetime import date
from typing import Optional


def clamp_rate(
    rate: Optional[float],
    min_rate: Optional[float],
    max_rate: Optional[float],
) -> Optional[float]:
    """
    Clamp a rate to optional floor/ceiling bounds.

    Args:
        rate: Raw rate to clamp.
        min_rate: Optional floor rate (%).
        max_rate: Optional cap rate (%).

    Returns:
        Clamped rate as percentage, or None if rate is None.
    """
    if rate is None:
        return None

    value = float(rate)
    if min_rate is not None and value < float(min_rate):
        value = float(min_rate)
    if max_rate is not None and value > float(max_rate):
        value = float(max_rate)
    return round(value, 6)


def effective_floating_rate(
    benchmark_rate: Optional[float],
    fixed_spread: Optional[float],
    arrc_value: Optional[float] = None,
    min_rate: Optional[float] = None,
    max_rate: Optional[float] = None,
) -> Optional[float]:
    """
    Compute effective floating coupon rate.

    Formula:
        Raw Rate = Benchmark Rate + Fixed Spread + ARRC
        Effective Rate = clamp(Raw Rate, Min Rate, Max Rate)

    Notes:
    - ARRC defaults to 0 when missing.
    - Rates are percentages (e.g., 4.31 means 4.31%).

    Returns:
        Effective annual coupon rate as a percentage, or None when required
        inputs (benchmark_rate, fixed_spread) are missing.
    """
    if benchmark_rate is None or fixed_spread is None:
        return None

    arrc = arrc_value if arrc_value is not None else 0.0
    raw_rate = float(
        Decimal(str(benchmark_rate)) + Decimal(str(fixed_spread)) + Decimal(str(arrc))
    )
    return clamp_rate(raw_rate, min_rate=min_rate, max_rate=max_rate)


def current_annual_amount_floating(
    effective_rate: Optional[float],
    par: Optional[float],
) -> Optional[float]:
    """
    Compute current annual dividend amount for floating-rate securities.

    Formula (FORMULAS.md Section 7):
        Current Annual Amount = Effective Rate * Par

    Notes:
    - effective_rate is a percentage (e.g., 8.23841 means 8.23841%),
      so we divide by 100.

    Returns:
        Annual amount in dollars, or None for invalid/missing inputs.
    """
    if effective_rate is None or par is None:
        return None
    if par <= 0:
        return None

    annual_amount = float(
        Decimal(str(effective_rate)) / Decimal("100") * Decimal(str(par))
    )
    return round(annual_amount, 4)


def effective_reset_rate(
    benchmark_rate: Optional[float],
    fixed_rate: Optional[float],
    min_rate: Optional[float] = None,
    max_rate: Optional[float] = None,
) -> Optional[float]:
    """
    Compute effective reset coupon rate.

    Formula:
        Reset Rate = benchmark_rate + fixed_rate
        Effective Reset Rate = clamp(Reset Rate, min_rate, max_rate)
    """
    if benchmark_rate is None or fixed_rate is None:
        return None
    raw_rate = float(Decimal(str(benchmark_rate)) + Decimal(str(fixed_rate)))
    return clamp_rate(raw_rate, min_rate=min_rate, max_rate=max_rate)


def reset_period_start(
    call_date: Optional[date],
    as_of_date: Optional[date],
    interval_years: int = 5,
) -> Optional[date]:
    """
    Return the active reset period anchor date.

    Convention for Fix-Reset:
    - first reset anchor = call_date
    - subsequent resets every `interval_years`
    """
    if call_date is None or as_of_date is None or as_of_date < call_date:
        return None

    years = as_of_date.year - call_date.year
    completed_periods = max(0, years // interval_years)
    anchor_year = call_date.year + completed_periods * interval_years
    try:
        return date(anchor_year, call_date.month, call_date.day)
    except ValueError:
        # Handle leap-day style anchors by using month-end fallback.
        if call_date.month == 2 and call_date.day == 29:
            return date(anchor_year, 2, 28)
        return None


def per_period_dividend_floating(
    current_annual_amount: Optional[float],
    frequency: Optional[int],
    *,
    is_pro_rata: bool = False,
    day_count_convention: Optional[str] = None,
    days_in_period: Optional[int] = None,
) -> Optional[float]:
    """
    Compute floater per-period dividend.

    Formula (FORMULAS.md Section 7):
    - Pro rata (actual/360):
        per_period = current_annual_amount * (actual_days_in_period / 360)
    - Non-pro-rata:
        per_period = current_annual_amount / frequency
    """
    if current_annual_amount is None or current_annual_amount <= 0:
        return None
    if frequency is None or frequency <= 0:
        return None

    convention = (day_count_convention or "").strip().lower()
    use_actual_360 = is_pro_rata or convention == "actual/360"

    if use_actual_360:
        if days_in_period is None or days_in_period <= 0:
            return None
        value = float(
            Decimal(str(current_annual_amount))
            * Decimal(str(days_in_period))
            / Decimal("360")
        )
        return round(value, 6)

    value = float(Decimal(str(current_annual_amount)) / Decimal(str(frequency)))
    return round(value, 6)
