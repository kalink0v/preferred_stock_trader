"""Tests for GET /api/etf-holdings/security/{symbol} (cross-ETF view)."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from routers.etf_holdings import ETF_NAMES, get_cross_etf_view


def _rows_result(rows: list):
    r = MagicMock()
    r.all.return_value = rows
    return r


def _scalar_result(value):
    r = MagicMock()
    r.scalar_one_or_none.return_value = value
    return r


def _first_result(row):
    r = MagicMock()
    r.first.return_value = row
    return r


def _make_row(**kwargs):
    return SimpleNamespace(**kwargs)


def test_etf_names_covers_all_14() -> None:
    assert len(ETF_NAMES) == 14
    assert "PFF" in ETF_NAMES
    assert "PFLD" in ETF_NAMES


@pytest.mark.asyncio
async def test_raises_404_when_symbol_not_found() -> None:
    from fastapi import HTTPException

    db = AsyncMock()
    db.execute.return_value = _rows_result([])

    with pytest.raises(HTTPException) as exc_info:
        await get_cross_etf_view(symbol="UNKWN", db=db, _current_user=SimpleNamespace())

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_returns_entry_with_correct_delta() -> None:
    snap_date = date(2025, 1, 15)
    prev_date = date(2025, 1, 14)

    latest_row = _make_row(
        etf_symbol="PFF",
        shares=12_000,
        weight_pct=1.5,
        snapshot_date=snap_date,
        company_name="Ally Financial",
    )

    db = AsyncMock()
    # Call 1: latest holdings query
    # Call 2: prev date query
    # Call 3: prev shares query
    db.execute.side_effect = [
        _rows_result([latest_row]),
        _scalar_result(prev_date),
        _first_result((10_000,)),
    ]

    result = await get_cross_etf_view(symbol="ALLY-A", db=db, _current_user=SimpleNamespace())

    assert result.security_symbol == "ALLY-A"
    assert result.company_name == "Ally Financial"
    assert len(result.etfs) == 1
    entry = result.etfs[0]
    assert entry.etf_symbol == "PFF"
    assert entry.shares == 12_000
    assert entry.shares_prev == 10_000
    assert entry.shares_delta == 2_000
    assert entry.latest_date == "2025-01-15"


@pytest.mark.asyncio
async def test_delta_is_none_when_no_prev_snapshot() -> None:
    snap_date = date(2025, 1, 15)

    latest_row = _make_row(
        etf_symbol="PFF",
        shares=8_000,
        weight_pct=1.2,
        snapshot_date=snap_date,
        company_name="Ally Financial",
    )

    db = AsyncMock()
    db.execute.side_effect = [
        _rows_result([latest_row]),
        _scalar_result(None),   # no prev date
    ]

    result = await get_cross_etf_view(symbol="ALLY-A", db=db, _current_user=SimpleNamespace())

    entry = result.etfs[0]
    assert entry.shares_prev is None
    assert entry.shares_delta is None
