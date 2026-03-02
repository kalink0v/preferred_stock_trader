"""
Yield to Worst (YTW) calculation.

Step 15.3: Create YTW = min(YTC, YTM, YT30, CY), ignoring nulls.
Reference: docs/FORMULAS.md Section 12.
"""

from typing import Optional


def ytw(
    ytc: Optional[float],
    ytm: Optional[float],
    yt30: Optional[float],
    cy: Optional[float],
) -> Optional[float]:
    """
    Compute Yield to Worst from available candidate yields.

    Returns:
        The minimum non-null candidate rounded to 4 decimals, or None if all are null.
    """
    candidates = [value for value in (ytc, ytm, yt30, cy) if value is not None]
    if not candidates:
        return None
    return round(min(float(value) for value in candidates), 4)
