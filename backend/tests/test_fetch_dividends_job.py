from __future__ import annotations

import asyncio

from jobs.backfill_dividends import DividendBackfillResult
from jobs.fetch_dividends import fetch_and_store_dividends_daily


class _FakeSessionMaker:
    def __init__(self) -> None:
        self.session = _FakeSession()

    def __call__(self):
        return self.session


class _FakeSession:
    def __init__(self) -> None:
        self.commit_calls = 0

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def commit(self) -> None:
        self.commit_calls += 1


def test_fetch_and_store_dividends_daily_maps_backfill_result(monkeypatch) -> None:
    fake_result = DividendBackfillResult(
        requested_symbols=25,
        processed_symbols=24,
        failed_symbols=["AAA"],
        empty_symbols=["BBB", "CCC"],
        inserted_rows=40,
        updated_rows=12,
        errors=["AAA: timeout"],
        per_symbol_limit=24,
    )

    async def _fake_backfill(**_kwargs):
        return fake_result

    monkeypatch.setattr("jobs.fetch_dividends.backfill_dividend_history", _fake_backfill)

    result = asyncio.run(
        fetch_and_store_dividends_daily(
            session_maker=_FakeSessionMaker(),
            per_symbol_limit=24,
        )
    )

    assert result.requested_symbols == 25
    assert result.processed_symbols == 24
    assert result.failed_symbols == 1
    assert result.empty_symbols == 2
    assert result.inserted_rows == 40
    assert result.updated_rows == 12
    assert result.errors == ["AAA: timeout"]
    assert result.recalculation_symbols == 0
    assert result.recalculation is None


def test_fetch_and_store_dividends_daily_recalculates_changed_symbols(monkeypatch) -> None:
    fake_result = DividendBackfillResult(
        requested_symbols=3,
        processed_symbols=3,
        changed_symbols=["ABRpD", "ABRpD", "AGNCL"],
        inserted_rows=1,
        updated_rows=2,
    )

    seen_symbols: list[str] = []

    async def _fake_backfill(**_kwargs):
        return fake_result

    async def _fake_run_cy_batch(_session, symbols):
        seen_symbols.extend(symbols)
        return {"processed": len(symbols), "updated": len(symbols), "created": 0, "skipped": 0}

    monkeypatch.setattr("jobs.fetch_dividends.backfill_dividend_history", _fake_backfill)
    monkeypatch.setattr("jobs.fetch_dividends.run_cy_batch", _fake_run_cy_batch)

    session_maker = _FakeSessionMaker()
    result = asyncio.run(
        fetch_and_store_dividends_daily(
            session_maker=session_maker,
            per_symbol_limit=24,
        )
    )

    assert seen_symbols == ["ABRpD", "AGNCL"]
    assert result.recalculation_symbols == 2
    assert result.recalculation is not None
    assert result.recalculation["processed"] == 2
    assert session_maker.session.commit_calls == 1
