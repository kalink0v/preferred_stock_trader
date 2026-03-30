"""Tests for FMP query symbol resolution (common vs preferred-only)."""

from __future__ import annotations

import pytest

from jobs.fmp_parent_symbols import effective_fmp_symbol, load_fmp_query_symbols


def test_effective_fmp_symbol_prefers_common() -> None:
    assert effective_fmp_symbol("ABR", "ABR-PA") == "ABR"
    assert effective_fmp_symbol("  abr  ", "x") == "ABR"


def test_effective_fmp_symbol_falls_back_to_preferred() -> None:
    assert effective_fmp_symbol(None, "SOHON") == "SOHON"
    assert effective_fmp_symbol("", "PRIFpJ") == "PRIF-PJ"


def test_effective_fmp_symbol_empty() -> None:
    assert effective_fmp_symbol(None, None) is None
    assert effective_fmp_symbol("   ", None) is None
    assert effective_fmp_symbol(None, "   ") is None


@pytest.mark.asyncio
async def test_load_fmp_query_symbols_dedupes_and_orders() -> None:
    class FakeResult:
        def all(self):
            return [
                ("ABR", "ABR-PA", "Arbor Realty"),
                ("ABR", "ABR-PB", "Arbor Realty"),
                (None, "SOHON", "Sotherly Hotels"),
            ]

    class FakeSession:
        async def execute(self, _stmt):
            return FakeResult()

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

    class FakeMaker:
        def __call__(self):
            return FakeSession()

    symbols, symbol_map = await load_fmp_query_symbols(session_maker=FakeMaker())

    assert symbols == ["ABR", "SOHON"]
    assert symbol_map["ABR"] == "Arbor Realty"
    assert symbol_map["SOHON"] == "Sotherly Hotels"
