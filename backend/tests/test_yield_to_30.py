"""
Unit tests for Yield to 30 Days (YT30) calculation.

Step 15.1: Create YT30 calculation.
Reference: docs/FORMULAS.md Section 11.
"""

from calculations.yield_to_30 import yt30


def test_yt30_known_abrpd_reference_value():
    """
    ABRpD-like reference from API/docs examples:
    - par=25.00
    - last_price=17.45
    - dividends_until_30=0.2462
    Expected around 543.94%.
    """
    result = yt30(par=25.0, last_price=17.45, dividends_until_30=0.2462)
    assert result is not None
    assert abs(result - 543.9376) < 0.05


def test_yt30_treats_missing_dividends_until_30_as_zero():
    """When dividends_until_30 is missing, use 0.0 in the formula."""
    with_divs = yt30(par=25.0, last_price=17.45, dividends_until_30=0.2462)
    without_divs = yt30(par=25.0, last_price=17.45, dividends_until_30=None)
    assert with_divs is not None
    assert without_divs is not None
    assert without_divs < with_divs


def test_yt30_none_for_missing_or_non_positive_inputs():
    """Invalid par/price should return None."""
    assert yt30(par=None, last_price=17.45, dividends_until_30=0.2) is None
    assert yt30(par=25.0, last_price=None, dividends_until_30=0.2) is None
    assert yt30(par=0.0, last_price=17.45, dividends_until_30=0.2) is None
    assert yt30(par=25.0, last_price=0.0, dividends_until_30=0.2) is None
