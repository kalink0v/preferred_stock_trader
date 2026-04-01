"""Tests for GET /api/etf-holdings/{etf}/changelog."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from routers.etf_holdings import get_etf_changelog


def _scalar_result(values: list):
    r = MagicMock()
    r.scalars.return_value.all.return_value = values
    return r


def _rows_result(rows: list):
    r = MagicMock()
    r.all.return_value = rows
    return r


def _make_row(**kwargs):
    return SimpleNamespace(**kwargs)


@pytest.mark.asyncio
async def test_returns_empty_when_fewer_than_two_dates() -> None:
    db = AsyncMock()
    db.execute.return_value = _scalar_result([date(2025, 1, 15)])

    result = await get_etf_changelog(etf_symbol="PFF", days=10, db=db, _current_user=SimpleNamespace())

    assert result.etf_symbol == "PFF"
    assert result.entries == []


@pytest.mark.asyncio
async def test_raises_404_for_invalid_etf() -> None:
    from fastapi import HTTPException

    db = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await get_etf_changelog(etf_symbol="FAKE", days=5, db=db, _current_user=SimpleNamespace())

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_changelog_classifies_added_removed_increased_decreased() -> None:
    d1 = date(2025, 1, 15)  # newer
    d0 = date(2025, 1, 14)  # older

    # Snapshot for d1: ALLY (increased), BAMI (new addition), no OLDC
    snap_d1 = [
        _make_row(symbol="ALLY-A", company_name="Ally", shares=12_000, security_id=1, raw_ticker=None),
        _make_row(symbol="BAMI-B", company_name="BofA", shares=5_000,  security_id=2, raw_ticker=None),
    ]
    # Snapshot for d0: ALLY (fewer), OLDC (removed next day)
    snap_d0 = [
        _make_row(symbol="ALLY-A", company_name="Ally", shares=10_000, security_id=1, raw_ticker=None),
        _make_row(symbol="OLDC-C", company_name="Old Co", shares=3_000, security_id=3, raw_ticker=None),
    ]

    db = AsyncMock()
    db.execute.side_effect = [
        _scalar_result([d1, d0]),
        _rows_result(snap_d1),
        _rows_result(snap_d0),
    ]

    result = await get_etf_changelog(etf_symbol="PFF", days=1, db=db, _current_user=SimpleNamespace())

    assert len(result.entries) == 1
    entry = result.entries[0]
    assert entry.date == "2025-01-15"
    assert entry.prev_date == "2025-01-14"
    assert entry.summary["added_count"] == 1
    assert entry.summary["removed_count"] == 1
    assert entry.summary["increased_count"] == 1
    assert entry.summary["decreased_count"] == 0
    assert any(e.symbol == "BAMI-B" for e in entry.added)
    assert any(e.symbol == "OLDC-C" for e in entry.removed)
    assert any(e.symbol == "ALLY-A" for e in entry.top_increases)


@pytest.mark.asyncio
async def test_changelog_top_increases_sorted_by_delta() -> None:
    d1 = date(2025, 1, 15)
    d0 = date(2025, 1, 14)

    snap_d1 = [
        _make_row(symbol="BIG-A",  company_name="Big", shares=200_000, security_id=1, raw_ticker=None),
        _make_row(symbol="SMLL-B", company_name="Small", shares=5_100, security_id=2, raw_ticker=None),
    ]
    snap_d0 = [
        _make_row(symbol="BIG-A",  company_name="Big", shares=100_000, security_id=1, raw_ticker=None),
        _make_row(symbol="SMLL-B", company_name="Small", shares=5_000,  security_id=2, raw_ticker=None),
    ]

    db = AsyncMock()
    db.execute.side_effect = [
        _scalar_result([d1, d0]),
        _rows_result(snap_d1),
        _rows_result(snap_d0),
    ]

    result = await get_etf_changelog(etf_symbol="PFF", days=1, db=db, _current_user=SimpleNamespace())

    entry = result.entries[0]
    assert entry.top_increases[0].symbol == "BIG-A"
    assert entry.top_increases[0].shares_delta == 100_000
    assert entry.top_increases[1].symbol == "SMLL-B"
    assert entry.top_increases[1].shares_delta == 100
