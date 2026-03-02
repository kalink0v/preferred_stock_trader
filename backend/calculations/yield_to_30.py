"""
Yield to 30 Days (YT30) calculation.

Step 15.1: Create YT30 calculation.
Reference: docs/FORMULAS.md Section 11.
"""

from decimal import Decimal
from typing import Optional


def yt30(
    par: Optional[float],
    last_price: Optional[float],
    dividends_until_30: Optional[float],
) -> Optional[float]:
    """
    Compute annualized 30-day yield percentage.

    Formula (FORMULAS.md):
      YT30 = ((Par - Last Price + Dividend Until 30 Days) / (30 / 365.25)) / Last Price

    Returns:
        Percentage output (e.g., 543.9376 means 543.9376%),
        or None for invalid inputs.
    """
    if par is None or last_price is None:
        return None
    if par <= 0 or last_price <= 0:
        return None

    divs_30 = float(dividends_until_30) if dividends_until_30 is not None else 0.0
    year_fraction = float(Decimal("30") / Decimal("365.25"))
    if year_fraction <= 0:
        return None

    numerator = float(Decimal(str(par)) - Decimal(str(last_price)) + Decimal(str(divs_30)))
    annualized = float(Decimal(str(numerator)) / Decimal(str(year_fraction)))
    ratio = float(Decimal(str(annualized)) / Decimal(str(last_price)))
    return round(ratio * 100, 4)
