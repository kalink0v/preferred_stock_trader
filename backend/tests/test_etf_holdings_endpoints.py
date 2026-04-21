"""
Tests for ETF holdings router helpers and Phase 2 fields (delta, cash, summary/changelog contracts).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from routers.etf_holdings import _holding_row_from_db_row


def test_holding_row_shares_delta_matches_shares_minus_prev():
    row = SimpleNamespace(
        symbol="ABC",
        company_name="Co",
        sector="Financials",
        shares=1100,
        weight_pct=1.5,
        market_value=100.0,
        last=25.0,
        cy=6.0,
        matched=True,
        security_id=1,
        raw_ticker=None,
        raw_name=None,
        shares_prev=1000,
    )
    h = _holding_row_from_db_row(row)
    assert h.shares_delta == 100
    assert h.shares_delta_pct == pytest.approx(10.0)
    assert h.is_cash is False


def test_holding_row_shares_delta_none_when_no_prev():
    row = SimpleNamespace(
        symbol="ABC",
        company_name="Co",
        sector=None,
        shares=500,
        weight_pct=None,
        market_value=None,
        last=None,
        cy=None,
        matched=False,
        security_id=None,
        raw_ticker="USD",
        raw_name="US Dollar",
        shares_prev=None,
    )
    h = _holding_row_from_db_row(row)
    assert h.shares_delta is None
    assert h.shares_delta_pct is None
    assert h.is_cash is True


def test_holding_row_cash_false_for_matched_even_if_ticker_usd():
    row = SimpleNamespace(
        symbol="USD",
        company_name="Some Preferred",
        sector="Financials",
        shares=100,
        weight_pct=0.1,
        market_value=1.0,
        last=20.0,
        cy=5.0,
        matched=True,
        security_id=99,
        raw_ticker="USD",
        raw_name=None,
        shares_prev=100,
    )
    h = _holding_row_from_db_row(row)
    assert h.is_cash is False
