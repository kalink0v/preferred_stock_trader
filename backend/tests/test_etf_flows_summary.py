"""
Tests for GET /api/dashboard/etf-flows-summary (ETF flows widget).

Uses a sequential fake AsyncSession to avoid a live DB.
"""

from __future__ import annotations

import asyncio
from datetime import date
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest

from routers.dashboard import NET_FLOW_FLAT_THRESHOLD_USD, get_etf_flows_summary


class _FakeScalars:
    def __init__(self, values: list[Any]) -> None:
        self._values = values

    def all(self) -> list[Any]:
        return self._values


class _FakeResult:
    def __init__(self, rows: list[Any] | None = None, *, scalars_values: list[Any] | None = None) -> None:
        self._rows = rows or []
        self._scalars_values = scalars_values

    def scalars(self) -> _FakeScalars:
        return _FakeScalars(self._scalars_values if self._scalars_values is not None else [])

    def all(self) -> list[Any]:
        return self._rows


class _SequentialDB:
    def __init__(self, *results: _FakeResult) -> None:
        self._queue = list(results)

    async def execute(self, _stmt: Any) -> _FakeResult:
        return self._queue.pop(0)


def _run(coro):
    return asyncio.run(coro)


def _rows_prev_latest():
    """One ETF (PFF): two prefs + one USD cash row; two snapshot dates."""
    d_prev = date(2026, 1, 1)
    d_latest = date(2026, 1, 2)

    latest_rows = [
        SimpleNamespace(
            etf_symbol="PFF",
            security_id=101,
            raw_ticker=None,
            raw_name=None,
            shares=1100,
            symbol="PREFA",
            company_name="Preferred A",
            sector="Financials",
        ),
        SimpleNamespace(
            etf_symbol="PFF",
            security_id=102,
            raw_ticker=None,
            raw_name=None,
            shares=900,
            symbol="PREFB",
            company_name="Preferred B",
            sector="Utilities",
        ),
        SimpleNamespace(
            etf_symbol="PFF",
            security_id=None,
            raw_ticker="USD",
            raw_name="US Dollar",
            shares=5000,
            symbol="USD",
            company_name="US Dollar",
            sector=None,
        ),
    ]
    prev_rows = [
        SimpleNamespace(
            etf_symbol="PFF",
            security_id=101,
            raw_ticker=None,
            raw_name=None,
            shares=1000,
            symbol="PREFA",
            company_name="Preferred A",
            sector="Financials",
        ),
        SimpleNamespace(
            etf_symbol="PFF",
            security_id=102,
            raw_ticker=None,
            raw_name=None,
            shares=1000,
            symbol="PREFB",
            company_name="Preferred B",
            sector="Utilities",
        ),
        SimpleNamespace(
            etf_symbol="PFF",
            security_id=None,
            raw_ticker="USD",
            raw_name="US Dollar",
            shares=4800,
            symbol="USD",
            company_name="US Dollar",
            sector=None,
        ),
    ]
    price_rows = [
        SimpleNamespace(security_id=101, last=10.0),
        SimpleNamespace(security_id=102, last=25.0),
    ]
    return d_prev, d_latest, latest_rows, prev_rows, price_rows


def test_etf_flows_excludes_cash_from_counts_and_lists_cash_activity():
    d_prev, d_latest, latest_rows, prev_rows, price_rows = _rows_prev_latest()
    db = _SequentialDB(
        _FakeResult(scalars_values=[d_latest, d_prev]),
        _FakeResult(rows=latest_rows),
        _FakeResult(rows=prev_rows),
        _FakeResult(rows=price_rows),
    )
    out = _run(get_etf_flows_summary(db=db, _current_user=MagicMock(), include_cash=False))

    assert out.net_activity.increased == 1
    assert out.net_activity.decreased == 1
    assert len(out.cash_activity) == 1
    assert out.cash_activity[0].ticker == "USD"
    assert out.cash_activity[0].shares_delta == 200

    pff = next(n for n in out.net_flows if n.etf_symbol == "PFF")
    assert pff.accumulated_usd == pytest.approx(100 * 10.0)
    assert pff.distributed_usd == pytest.approx(100 * 25.0)
    assert pff.net_flow_usd == pytest.approx(1000.0 - 2500.0)
    assert abs(pff.net_flow_usd) < NET_FLOW_FLAT_THRESHOLD_USD
    assert pff.net_direction == "flat"


def test_etf_flows_include_cash_puts_cash_in_top_movers():
    d_prev, d_latest, latest_rows, prev_rows, price_rows = _rows_prev_latest()
    db = _SequentialDB(
        _FakeResult(scalars_values=[d_latest, d_prev]),
        _FakeResult(rows=latest_rows),
        _FakeResult(rows=prev_rows),
        _FakeResult(rows=price_rows),
    )
    out = _run(get_etf_flows_summary(db=db, _current_user=MagicMock(), include_cash=True))

    assert out.net_activity.increased >= 2
    symbols = [m.symbol for m in out.top_movers]
    assert "USD" in symbols
