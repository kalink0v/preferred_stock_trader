"""
Stripped Price calculation.

Step 12.4: Last Stripped = Last Price - Accumulated Dividend.
Step 12.5: Par Stripped % = (Last Stripped / Par) × 100.
Reference: docs/FORMULAS.md Sections 2 and 3.
"""

from decimal import Decimal
from typing import Optional


def last_stripped(
    last_price: Optional[float],
    accumulated_dividend: Optional[float],
) -> Optional[float]:
    """
    Compute the stripped (clean) price: Last Price minus accrued dividend.

    Formula: Last Stripped = Last Price - Accumulated Dividend

    Always non-negative. If Accumulated Dividend exceeds Last Price (should not
    happen in practice), clamp to 0.

    Args:
        last_price: Most recent trade price.
        accumulated_dividend: Dollar amount accrued from last ex-date (FORMULAS.md §1).

    Returns:
        Stripped price in dollars, or None if last_price is None.
    """
    if last_price is None:
        return None

    acc = accumulated_dividend if accumulated_dividend is not None else 0.0
    if acc < 0:
        acc = 0.0

    stripped = float(Decimal(str(last_price)) - Decimal(str(acc)))
    if stripped < 0:
        stripped = 0.0
    return round(stripped, 4)


def par_stripped_pct(
    last_stripped: Optional[float],
    par: Optional[float],
) -> Optional[float]:
    """
    Compute Par Stripped %: how the stripped price compares to par value.

    Formula: Par Stripped % = (Last Stripped / Par) × 100

    - 100% = trades at par (stripped)
    - Below 100% = discount to par
    - Above 100% = premium to par

    Args:
        last_stripped: Stripped (clean) price.
        par: Par value (liquidation preference) per share.

    Returns:
        Percentage (e.g., 69.36 means 69.36%), or None if inputs invalid.
    """
    if last_stripped is None or par is None or par <= 0:
        return None
    return round(float(Decimal(str(last_stripped)) / Decimal(str(par)) * 100), 4)
