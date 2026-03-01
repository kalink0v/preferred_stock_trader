"""
Current Yield (CY) calculations.

Step 11.1: CY FIXED formula for fixed-rate securities.
Step 11.6: CY DIV formula for floating-rate securities with declared dividend.
Step 11.7: CY selection logic (fixed vs floating).
Step 12.6: CY Stripped = (Annual Distribution - Accumulated Dividend) / Last Stripped.
Reference: docs/FORMULAS.md Sections 4 and 5.
"""

from datetime import date
from decimal import Decimal
from typing import Optional


def is_floating(
    fi_type: Optional[str],
    benchmark_type: Optional[str],
    call_date: Optional[date],
) -> bool:
    """
    True if security is in floating phase (FORMULAS.md Section 4).
    - Fixed: never floating.
    - Floating: always floating.
    - Fixed-to-Float: floating only after conversion date (we use call_date).
    """
    if not benchmark_type:
        return False
    if fi_type == "Fixed":
        return False
    if fi_type == "Floating":
        return True
    if fi_type == "Fixed-to-Float":
        return call_date is not None and date.today() >= call_date
    return bool(benchmark_type)


def select_cy(
    is_floating: bool,
    has_declared_dividend: bool,
    cy_fixed_val: Optional[float],
    cy_div_val: Optional[float],
    cy_float_val: Optional[float] = None,
) -> Optional[float]:
    """
    Select which CY formula to use based on security type and dividend availability.

    Logic (FORMULAS.md Section 4):
    - Fixed rate -> CY_FIXED
    - Floating + declared dividend -> CY_DIV
    - Floating + no dividend -> CY_FLOAT (None until M14)

    Args:
        is_floating: True if security has benchmark_type and is past conversion date.
        has_declared_dividend: True if security has a dividend (next declared or last distributed).
        cy_fixed_val: Result of cy_fixed().
        cy_div_val: Result of cy_div().
        cy_float_val: Result of cy_float() (M14). Pass None for now.

    Returns:
        The selected CY percentage, or None.
    """
    if not is_floating:
        return cy_fixed_val
    if has_declared_dividend:
        return cy_div_val
    return cy_float_val


def cy_div(
    dividend_amount: Optional[float],
    frequency: Optional[int],
    last_price: Optional[float],
) -> Optional[float]:
    """
    Compute Current Yield (DIV) for securities with declared dividend.

    Formula: CY_DIV = (Dividend × Frequency) / Last Price
    Where Dividend is the per-period amount; Frequency is dividends per year (4 quarterly, 12 monthly).
    Output: percentage (e.g., 9.13 means 9.13%).

    Args:
        dividend_amount: Per-period dividend amount (next declared or last distributed).
        frequency: Dividends per year (4 for quarterly, 12 for monthly).
        last_price: Last traded price.

    Returns:
        CY as percentage, or None if inputs are missing or invalid.
    """
    if dividend_amount is None or frequency is None or last_price is None:
        return None
    if last_price <= 0 or frequency <= 0:
        return None
    annualized = float(Decimal(str(dividend_amount)) * Decimal(str(frequency)))
    return round(annualized / float(Decimal(str(last_price))) * 100, 4)


def cy_fixed(annual_amount: Optional[float], last_price: Optional[float]) -> Optional[float]:
    """
    Compute Current Yield (FIXED) for fixed-rate securities.

    Formula: CY_FIXED = Annual Amount / Last Price
    Output: percentage (e.g., 9.13 means 9.13%).

    Args:
        annual_amount: Annual dividend amount from prospectus (e.g., coupon × par).
        last_price: Last traded price.

    Returns:
        CY as percentage, or None if inputs are missing or invalid (e.g., price is 0).
    """
    if annual_amount is None or last_price is None:
        return None
    if last_price <= 0:
        return None
    return round(float(Decimal(str(annual_amount)) / Decimal(str(last_price)) * 100), 4)


def cy_stripped(
    annual_distribution: Optional[float],
    accumulated_dividend: Optional[float],
    last_stripped: Optional[float],
) -> Optional[float]:
    """
    Compute CY Stripped: current yield based on stripped (clean) price.

    Formula: CY Stripped = (Annual Distribution - Accumulated Dividend) / Last Stripped

    - For fixed-rate: Annual Distribution = Annual Amount
    - For floating-rate: Annual Distribution = Dividend × Frequency (last declared annualized)

    Output: percentage (e.g., 9.13 means 9.13%).

    Args:
        annual_distribution: Annual dividend (fixed: annual_amount; floating: dividend × frequency).
        accumulated_dividend: Dollar amount accrued since last payment.
        last_stripped: Stripped (clean) price.

    Returns:
        CY Stripped as percentage, or None if inputs invalid.
    """
    if last_stripped is None or last_stripped <= 0:
        return None
    ann = float(annual_distribution) if annual_distribution is not None else 0.0
    acc = float(accumulated_dividend) if accumulated_dividend is not None else 0.0
    numerator = ann - acc
    if numerator < 0:
        numerator = 0.0
    return round(float(Decimal(str(numerator)) / Decimal(str(last_stripped)) * 100), 4)
