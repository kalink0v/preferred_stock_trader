"""
Unit tests for Yield to Worst (YTW) calculation.

Step 15.3: Create YTW = min(YTC, YTM, YT30, CY), ignoring nulls.
Reference: docs/FORMULAS.md Section 12.
"""

from calculations.yield_to_worst import ytw


def test_ytw_returns_minimum_of_all_available_yields():
    """YTW should be the lowest value across YTC/YTM/YT30/CY."""
    result = ytw(ytc=17.2311, ytm=12.9923, yt30=543.9376, cy=9.1335)
    assert result == 9.1335


def test_ytw_ignores_null_values():
    """Null candidates should be ignored when selecting min."""
    assert ytw(ytc=None, ytm=12.9923, yt30=None, cy=9.1335) == 9.1335
    assert ytw(ytc=None, ytm=None, yt30=543.9376, cy=None) == 543.9376


def test_ytw_returns_none_when_all_candidates_are_null():
    """All-null inputs should return None."""
    assert ytw(ytc=None, ytm=None, yt30=None, cy=None) is None


def test_ytw_rounds_to_four_decimals():
    """Output precision should match other yield metrics (4 decimals)."""
    result = ytw(ytc=9.123456, ytm=9.123455, yt30=None, cy=None)
    assert result == 9.1235
