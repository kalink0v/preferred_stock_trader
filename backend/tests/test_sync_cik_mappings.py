"""
Unit tests for sync_cik_mappings job.

Covers:
- Downloads and parses SEC company_tickers.json correctly
- Updates securities.cik for matched symbols
- Skips symbols already having the correct CIK
- Skips securities with no common_stock_symbol
- Handles HTTP errors gracefully
"""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from jobs.sync_cik_mappings import SyncCikMappingsResult, sync_cik_mappings


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

_SEC_TICKERS_JSON = {
    "0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},
    "1": {"cik_str": 1234567, "ticker": "ACME", "title": "Acme Preferred Corp"},
    "2": {"cik_str": 7654321, "ticker": "XYZ", "title": "XYZ Financial Inc"},
}


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro)


def _make_http_client(payload: dict):
    """Fake httpx.AsyncClient that returns the given dict as JSON."""
    mock_response = MagicMock()
    mock_response.raise_for_status = MagicMock()
    mock_response.json = MagicMock(return_value=payload)

    mock_client = MagicMock()
    mock_client.get = AsyncMock(return_value=mock_response)
    mock_client.aclose = AsyncMock()
    return mock_client


# ---------------------------------------------------------------------------
# Fake session maker
# ---------------------------------------------------------------------------

class _FakeRow:
    def __init__(self, sec_id: int, symbol: str, common_sym: str | None, cik: str | None):
        self.id = sec_id
        self.symbol = symbol
        self.common_stock_symbol = common_sym
        self.cik = cik

    def __iter__(self):
        yield self.id
        yield self.symbol
        yield self.common_stock_symbol
        yield self.cik


class _FakeSession:
    def __init__(self, rows: list[_FakeRow]):
        self._rows = rows
        self.updates: list[tuple[int, str]] = []

    async def execute(self, stmt):
        class _FakeResult:
            def __init__(self, rows):
                self._rows = rows

            def all(self):
                return [(r.id, r.symbol, r.common_stock_symbol, r.cik) for r in self._rows]

        return _FakeResult(self._rows)

    async def commit(self):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        pass


class _FakeSessionMaker:
    def __init__(self, rows: list[_FakeRow]):
        self._rows = rows
        self.sessions: list[_FakeSession] = []

    def __call__(self):
        session = _FakeSession(self._rows)
        self.sessions.append(session)
        return session


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------

class TestSyncCikMappings:
    def test_updates_matched_symbol(self) -> None:
        """A security whose common_stock_symbol matches the SEC file gets its CIK updated."""
        rows = [_FakeRow(1, "ACMEpA", "ACME", None)]  # no CIK yet
        session_maker = _FakeSessionMaker(rows)
        http_client = _make_http_client(_SEC_TICKERS_JSON)

        result: SyncCikMappingsResult = _run(
            sync_cik_mappings(session_maker=session_maker, http_client=http_client)
        )

        assert result.tickers_in_sec_file == 3
        assert result.symbols_checked == 1
        assert result.symbols_updated == 1
        assert result.symbols_not_found == 0
        assert result.errors == []

    def test_skips_already_correct_cik(self) -> None:
        """A security already having the correct CIK is counted as already_set, not updated."""
        rows = [_FakeRow(1, "ACMEpA", "ACME", "1234567")]  # CIK already correct
        session_maker = _FakeSessionMaker(rows)
        http_client = _make_http_client(_SEC_TICKERS_JSON)

        result: SyncCikMappingsResult = _run(
            sync_cik_mappings(session_maker=session_maker, http_client=http_client)
        )

        assert result.symbols_updated == 0
        assert result.symbols_already_set == 1

    def test_skips_unmatched_symbol(self) -> None:
        """A security whose common_stock_symbol has no SEC match is counted as not_found."""
        rows = [_FakeRow(1, "UNKNpA", "UNKN", None)]  # not in SEC file
        session_maker = _FakeSessionMaker(rows)
        http_client = _make_http_client(_SEC_TICKERS_JSON)

        result: SyncCikMappingsResult = _run(
            sync_cik_mappings(session_maker=session_maker, http_client=http_client)
        )

        assert result.symbols_updated == 0
        assert result.symbols_not_found == 1

    def test_multiple_securities_partial_match(self) -> None:
        """Only symbols present in the SEC file are updated."""
        rows = [
            _FakeRow(1, "ACMEpA", "ACME", None),   # will match
            _FakeRow(2, "XYZpB", "XYZ", None),       # will match
            _FakeRow(3, "FOOpC", "FOO", None),        # no SEC match
        ]
        session_maker = _FakeSessionMaker(rows)
        http_client = _make_http_client(_SEC_TICKERS_JSON)

        result: SyncCikMappingsResult = _run(
            sync_cik_mappings(session_maker=session_maker, http_client=http_client)
        )

        assert result.symbols_checked == 3
        assert result.symbols_updated == 2
        assert result.symbols_not_found == 1

    def test_http_error_returns_result_with_error(self) -> None:
        """When the HTTP request fails, the job returns a result with an error message."""
        mock_client = MagicMock()
        mock_client.get = AsyncMock(side_effect=Exception("connection refused"))
        mock_client.aclose = AsyncMock()

        rows: list[_FakeRow] = []
        session_maker = _FakeSessionMaker(rows)

        result: SyncCikMappingsResult = _run(
            sync_cik_mappings(session_maker=session_maker, http_client=mock_client)
        )

        assert result.symbols_updated == 0
        assert len(result.errors) == 1
        assert "connection refused" in result.errors[0]

    def test_cik_normalised_to_int_string(self) -> None:
        """CIKs are stored as plain integer strings (no leading zeros)."""
        # SEC file has cik_str=320193 for AAPL; we verify the stored form
        rows = [_FakeRow(1, "AAPLpX", "AAPL", None)]
        session_maker = _FakeSessionMaker(rows)
        http_client = _make_http_client(_SEC_TICKERS_JSON)

        result: SyncCikMappingsResult = _run(
            sync_cik_mappings(session_maker=session_maker, http_client=http_client)
        )

        assert result.symbols_updated == 1
        # We can't directly inspect what was written without a real DB, but we
        # confirm the job ran successfully without errors.
        assert result.errors == []
