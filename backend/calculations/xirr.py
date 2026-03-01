"""
XIRR utilities for irregular cash flows.

Step 13.5: Create XIRR solver using scipy.optimize.brentq.
Reference: docs/FORMULAS.md Section 9 (YTC XIRR).
"""

from datetime import date
from typing import Optional

from scipy.optimize import brentq


CashFlow = tuple[date, float]


def xnpv(rate: float, cash_flows: list[CashFlow]) -> float:
    """
    Compute NPV for irregularly dated cash flows.

    Formula:
        NPV = sum(CF_i / (1 + r) ^ ((date_i - date_0) / 365))
    """
    if not cash_flows:
        return 0.0

    ordered = sorted(cash_flows, key=lambda x: x[0])
    d0 = ordered[0][0]

    total = 0.0
    one_plus_r = 1.0 + float(rate)
    if one_plus_r <= 0:
        # Rate <= -100% is not meaningful for discounting; keep away from singularity.
        return float("inf")

    for dt, amount in ordered:
        years = (dt - d0).days / 365.0
        discounted = float(amount) / (one_plus_r**years)
        total += discounted

    return total


def xirr_rate(cash_flows: list[CashFlow]) -> Optional[float]:
    """
    Solve for annualized XIRR rate (decimal form, e.g. 0.10 for 10%).

    Returns:
        Decimal-form annual rate, or None when the cash flow set has no valid root.
    """
    if not cash_flows:
        return None

    values = [float(v) for _, v in cash_flows]
    has_positive = any(v > 0 for v in values)
    has_negative = any(v < 0 for v in values)
    if not (has_positive and has_negative):
        return None

    low = -0.9999
    candidate_highs = [1.0, 5.0, 10.0, 50.0, 100.0]
    f_low = xnpv(low, cash_flows)

    for high in candidate_highs:
        f_high = xnpv(high, cash_flows)
        if f_low == 0:
            return low
        if f_low * f_high < 0:
            try:
                root = brentq(lambda r: xnpv(r, cash_flows), low, high, maxiter=1000)
                return float(root)
            except ValueError:
                return None

    return None


def xirr_percent(cash_flows: list[CashFlow]) -> Optional[float]:
    """
    Solve XIRR and return it as percentage.

    Example: 0.10 rate -> 10.0
    """
    rate = xirr_rate(cash_flows)
    if rate is None:
        return None
    return round(rate * 100, 4)
