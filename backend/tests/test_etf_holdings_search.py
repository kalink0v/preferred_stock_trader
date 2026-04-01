"""Tests for the search query param on GET /api/etf-holdings/{etf_symbol}."""

from __future__ import annotations

from routers.etf_holdings import _normalize_etf, TRACKED_ETF_SYMBOLS


def test_normalize_etf_accepts_tracked_symbols() -> None:
    for sym in TRACKED_ETF_SYMBOLS:
        assert _normalize_etf(sym) == sym
        assert _normalize_etf(sym.lower()) == sym  # case-insensitive


def test_normalize_etf_rejects_unknown_symbol() -> None:
    assert _normalize_etf("FAKE") == ""
    assert _normalize_etf("") == ""
    assert _normalize_etf("  ") == ""


def test_normalize_etf_strips_whitespace() -> None:
    assert _normalize_etf("  PFF  ") == "PFF"


def test_tracked_symbols_present() -> None:
    # 5 scraper ETFs (iShares, Invesco, First Trust — official site scrapers only)
    assert len(TRACKED_ETF_SYMBOLS) == 5
    expected = {"PFF", "PGX", "FPE", "PGF", "VRP"}
    assert set(TRACKED_ETF_SYMBOLS) == expected
