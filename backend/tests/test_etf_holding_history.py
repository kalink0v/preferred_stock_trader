"""Tests for GET /api/etf-holdings/{etf}/holding-history/{symbol}."""

from __future__ import annotations

from datetime import date
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from routers.etf_holdings import get_holding_history


def _rows_result(rows: list):
    r = MagicMock()
    r.all.return_value = rows
    return r


def _make_row(**kwargs):
    return SimpleNamespace(**kwargs)


@pytest.mark.asyncio
async def test_returns_sorted_time_series() -> None:
    rows = [
        _make_row(snapshot_date=date(2025, 1, 10), shares=10_000, weight_pct=1.5, market_value=250_000),
        _make_row(snapshot_date=date(2025, 1, 11), shares=11_000, weight_pct=1.6, market_value=275_000),
        _make_row(snapshot_date=date(2025, 1, 12), shares=10_500, weight_pct=1.55, market_value=262_000),
    ]
    db = AsyncMock()
    db.execute.return_value = _rows_result(rows)

    result = await get_holding_history(etf_symbol="PFF", symbol="ALLY-A", db=db, _current_user=SimpleNamespace())

    assert result.etf_symbol == "PFF"
    assert result.security_symbol == "ALLY-A"
    assert len(result.data) == 3
    assert result.data[0].date == "2025-01-10"
    assert result.data[0].shares == 10_000
    assert result.data[1].shares == 11_000


@pytest.mark.asyncio
async def test_raises_404_for_invalid_etf() -> None:
    from fastapi import HTTPException

    db = AsyncMock()

    with pytest.raises(HTTPException) as exc_info:
        await get_holding_history(etf_symbol="NOTREAL", symbol="ALLY-A", db=db, _current_user=SimpleNamespace())

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_raises_404_when_no_rows() -> None:
    from fastapi import HTTPException

    db = AsyncMock()
    db.execute.return_value = _rows_result([])

    with pytest.raises(HTTPException) as exc_info:
        await get_holding_history(etf_symbol="PFF", symbol="UNKNOWN", db=db, _current_user=SimpleNamespace())

    assert exc_info.value.status_code == 404


@pytest.mark.asyncio
async def test_handles_null_weight_and_market_value() -> None:
    rows = [
        _make_row(snapshot_date=date(2025, 1, 10), shares=5_000, weight_pct=None, market_value=None),
    ]
    db = AsyncMock()
    db.execute.return_value = _rows_result(rows)

    result = await get_holding_history(etf_symbol="PFF", symbol="ALLY-A", db=db, _current_user=SimpleNamespace())

    assert result.data[0].weight_pct is None
    assert result.data[0].market_value is None
    assert result.data[0].shares == 5_000
