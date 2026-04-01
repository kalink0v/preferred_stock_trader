"""Tests for GET /api/dashboard/etf-flows-summary."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from routers.dashboard import (
    EtfFlowsConsensus,
    EtfFlowsMover,
    EtfFlowsNetActivity,
    EtfFlowsSummaryResponse,
    get_etf_flows_summary,
)


# ---------------------------------------------------------------------------
# Helpers to build fake DB execute results
# ---------------------------------------------------------------------------

def _scalar_result(values: list):
    """Fake scalars().all() chain."""
    r = MagicMock()
    r.scalars.return_value.all.return_value = values
    return r


def _rows_result(rows: list):
    """Fake result.all() chain."""
    r = MagicMock()
    r.all.return_value = rows
    return r


def _make_row(**kwargs):
    return SimpleNamespace(**kwargs)


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_returns_empty_when_no_snapshots() -> None:
    db = AsyncMock()
    db.execute.return_value = _scalar_result([])

    result = await get_etf_flows_summary(db=db, _current_user=SimpleNamespace())

    assert result.net_activity.added == 0
    assert result.net_activity.removed == 0
    assert result.top_movers == []
    assert result.consensus == []


@pytest.mark.asyncio
async def test_returns_empty_when_only_one_snapshot() -> None:
    db = AsyncMock()
    db.execute.return_value = _scalar_result([date(2025, 1, 15)])

    result = await get_etf_flows_summary(db=db, _current_user=SimpleNamespace())

    assert result.report_date == "2025-01-15"
    assert result.prev_date is None
    assert result.net_activity.increased == 0
    assert result.top_movers == []


@pytest.mark.asyncio
async def test_counts_added_removed_increased_decreased() -> None:
    latest = date(2025, 1, 15)
    prev = date(2025, 1, 14)

    # Mock two execute calls: dates, then latest snapshot, then prev snapshot
    dates_result = _scalar_result([latest, prev])

    # Latest snapshot: PFF has ALLY-A (sid:1), PFF has BAMI-B (sid:2)
    latest_rows = [
        _make_row(etf_symbol="PFF", security_id=1, raw_ticker=None, shares=10_000, symbol="ALLY-A", company_name="Ally Financial"),
        _make_row(etf_symbol="PFF", security_id=2, raw_ticker=None, shares=5_000,  symbol="BAMI-B", company_name="Bank of America"),
    ]
    # Prev snapshot: PFF has ALLY-A (sid:1) fewer shares, BAMI-B gone, NEW-C added in prev only
    prev_rows = [
        _make_row(etf_symbol="PFF", security_id=1, raw_ticker=None, shares=8_000,  symbol="ALLY-A", company_name="Ally Financial"),
        _make_row(etf_symbol="PFF", security_id=3, raw_ticker=None, shares=3_000,  symbol="OLDC-C", company_name="Old Corp"),
    ]

    db = AsyncMock()
    db.execute.side_effect = [
        dates_result,
        _rows_result(latest_rows),
        _rows_result(prev_rows),
    ]

    result = await get_etf_flows_summary(db=db, _current_user=SimpleNamespace())

    assert result.report_date == "2025-01-15"
    assert result.prev_date == "2025-01-14"
    # BAMI-B: in latest but not prev -> added
    assert result.net_activity.added == 1
    # OLDC-C: in prev but not latest -> removed
    assert result.net_activity.removed == 1
    # ALLY-A: 10000 > 8000 -> increased
    assert result.net_activity.increased == 1
    assert result.net_activity.decreased == 0


@pytest.mark.asyncio
async def test_top_movers_sorted_by_abs_delta() -> None:
    latest = date(2025, 1, 15)
    prev = date(2025, 1, 14)

    # Three holdings with varying deltas
    latest_rows = [
        _make_row(etf_symbol="PFF", security_id=1, raw_ticker=None, shares=100_000, symbol="BIG-A", company_name="Big Co"),
        _make_row(etf_symbol="PFF", security_id=2, raw_ticker=None, shares=5_000,   symbol="SMLL-B", company_name="Small Co"),
        _make_row(etf_symbol="PFF", security_id=3, raw_ticker=None, shares=50_000,  symbol="MED-C", company_name="Medium Co"),
    ]
    prev_rows = [
        _make_row(etf_symbol="PFF", security_id=1, raw_ticker=None, shares=10_000, symbol="BIG-A", company_name="Big Co"),
        _make_row(etf_symbol="PFF", security_id=2, raw_ticker=None, shares=4_000,  symbol="SMLL-B", company_name="Small Co"),
        _make_row(etf_symbol="PFF", security_id=3, raw_ticker=None, shares=60_000, symbol="MED-C", company_name="Medium Co"),
    ]

    db = AsyncMock()
    db.execute.side_effect = [
        _scalar_result([latest, prev]),
        _rows_result(latest_rows),
        _rows_result(prev_rows),
    ]

    result = await get_etf_flows_summary(db=db, _current_user=SimpleNamespace())

    # BIG-A delta=+90000, MED-C delta=-10000, SMLL-B delta=+1000
    assert len(result.top_movers) == 3
    assert result.top_movers[0].symbol == "BIG-A"
    assert result.top_movers[0].shares_delta == 90_000
    assert result.top_movers[0].direction == "increased"
    assert result.top_movers[1].symbol == "MED-C"
    assert result.top_movers[1].shares_delta == -10_000
    assert result.top_movers[1].direction == "decreased"


@pytest.mark.asyncio
async def test_consensus_requires_two_plus_etfs() -> None:
    latest = date(2025, 1, 15)
    prev = date(2025, 1, 14)

    # ALLY-A increased in both PFF and PGX; SOLO-B increased only in PFF
    latest_rows = [
        _make_row(etf_symbol="PFF", security_id=1, raw_ticker=None, shares=20_000, symbol="ALLY-A", company_name="Ally"),
        _make_row(etf_symbol="PGX", security_id=1, raw_ticker=None, shares=15_000, symbol="ALLY-A", company_name="Ally"),
        _make_row(etf_symbol="PFF", security_id=2, raw_ticker=None, shares=5_000,  symbol="SOLO-B", company_name="Solo"),
    ]
    prev_rows = [
        _make_row(etf_symbol="PFF", security_id=1, raw_ticker=None, shares=10_000, symbol="ALLY-A", company_name="Ally"),
        _make_row(etf_symbol="PGX", security_id=1, raw_ticker=None, shares=10_000, symbol="ALLY-A", company_name="Ally"),
        _make_row(etf_symbol="PFF", security_id=2, raw_ticker=None, shares=4_000,  symbol="SOLO-B", company_name="Solo"),
    ]

    db = AsyncMock()
    db.execute.side_effect = [
        _scalar_result([latest, prev]),
        _rows_result(latest_rows),
        _rows_result(prev_rows),
    ]

    result = await get_etf_flows_summary(db=db, _current_user=SimpleNamespace())

    # Only ALLY-A qualifies (2 ETFs accumulating)
    assert len(result.consensus) == 1
    assert result.consensus[0].symbol == "ALLY-A"
    assert result.consensus[0].accumulating_etfs == 2
    assert result.consensus[0].net_direction == "accumulating"
