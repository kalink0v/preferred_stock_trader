"""
Unit tests for XIRR solver.

Step 13.5: Verify scipy brentq-based XIRR root solving.
"""

from datetime import date, timedelta

from calculations.xirr import xirr_percent, xirr_rate, xnpv


def test_xirr_rate_simple_one_year_case():
    """-1000 today, +1100 in 1 year -> ~10% XIRR."""
    d0 = date(2026, 1, 1)
    flows = [(d0, -1000.0), (d0 + timedelta(days=365), 1100.0)]
    rate = xirr_rate(flows)
    assert rate is not None
    assert abs(rate - 0.10) < 0.0005


def test_xirr_percent_simple_one_year_case():
    """Percentage helper should return ~10.0 for the same case."""
    d0 = date(2026, 1, 1)
    flows = [(d0, -1000.0), (d0 + timedelta(days=365), 1100.0)]
    pct = xirr_percent(flows)
    assert pct is not None
    assert abs(pct - 10.0) < 0.05


def test_xirr_npv_is_near_zero_at_solution():
    """NPV at solved XIRR should be close to zero."""
    d0 = date(2026, 1, 1)
    flows = [
        (d0, -1000.0),
        (d0 + timedelta(days=120), 50.0),
        (d0 + timedelta(days=240), 60.0),
        (d0 + timedelta(days=365), 1100.0),
    ]
    rate = xirr_rate(flows)
    assert rate is not None
    assert abs(xnpv(rate, flows)) < 1e-6


def test_xirr_requires_both_signs():
    """All-positive or all-negative cash flows should return None."""
    d0 = date(2026, 1, 1)
    all_pos = [(d0, 10.0), (d0 + timedelta(days=365), 20.0)]
    all_neg = [(d0, -10.0), (d0 + timedelta(days=365), -20.0)]
    assert xirr_rate(all_pos) is None
    assert xirr_rate(all_neg) is None
