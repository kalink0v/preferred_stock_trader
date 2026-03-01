"""
Unit tests for stripped price calculation.

Step 12.4: Last Stripped = Last Price - Accumulated Dividend.
Step 12.5: Par Stripped % = (Last Stripped / Par) × 100.
Reference: docs/FORMULAS.md Sections 2 and 3.
"""

import pytest

from calculations.stripped_price import last_stripped, par_stripped_pct


def test_last_stripped_basic():
    """Last 17.45, accumulated 0.1107 -> stripped = 17.3393"""
    result = last_stripped(17.45, 0.1107)
    assert result is not None
    assert abs(result - 17.3393) < 0.0001


def test_last_stripped_abrpd_example():
    """ABRpD: Last 17.45, accumulated ~0.1107 (from FORMULAS.md example)"""
    result = last_stripped(17.45, 0.1107)
    assert result is not None
    assert result == round(17.45 - 0.1107, 4)


def test_last_stripped_zero_accumulated():
    """No accrued dividend -> stripped equals last price"""
    assert last_stripped(25.0, 0.0) == 25.0
    assert last_stripped(25.0, None) == 25.0


def test_last_stripped_clamp_negative():
    """If accumulated exceeds last price, clamp to 0"""
    result = last_stripped(1.0, 2.0)
    assert result == 0.0


def test_last_stripped_none_price():
    """None last_price -> None"""
    assert last_stripped(None, 0.5) is None


def test_last_stripped_negative_accumulated_treated_as_zero():
    """Negative accumulated (invalid) treated as 0"""
    result = last_stripped(25.0, -0.5)
    assert result == 25.0


# --- Step 12.5: Par Stripped % ---


def test_par_stripped_pct_at_par():
    """At par = 100%"""
    assert par_stripped_pct(25.0, 25.0) == 100.0


def test_par_stripped_pct_discount():
    """Below par = discount to par"""
    # ABRpD: last_stripped 17.34, par 25 -> 69.36%
    result = par_stripped_pct(17.34, 25.0)
    assert result is not None
    assert abs(result - 69.36) < 0.01


def test_par_stripped_pct_premium():
    """Above par = premium"""
    result = par_stripped_pct(27.0, 25.0)
    assert result is not None
    assert abs(result - 108.0) < 0.01


def test_par_stripped_pct_none_inputs():
    assert par_stripped_pct(None, 25.0) is None
    assert par_stripped_pct(17.34, None) is None


def test_par_stripped_pct_zero_par():
    assert par_stripped_pct(17.34, 0.0) is None
