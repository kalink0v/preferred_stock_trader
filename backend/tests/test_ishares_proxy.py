"""Tests for iShares Webshare proxy support (Stages 2–6).

Five cases:
  1. mode=off  → _build_httpx_client called with proxy_url=None
  2. mode=always → _build_httpx_client called with configured proxy URL
  3. mode=fallback, direct fails → retries once with proxy
  4. mode=fallback, direct succeeds → proxy never called (single _build_httpx_client call)
  5. ISHARES_PROXY_MODE=invalid → Settings raises ValueError at instantiation
"""
from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, Mock, patch

import pytest


# ---------------------------------------------------------------------------
# Shared fixtures / factories
# ---------------------------------------------------------------------------

def _empty_result(etf_symbol: str = "PFF", errors: list[str] | None = None):
    from services.ishares_service import ISharesFetchResult

    r = ISharesFetchResult(etf_symbol=etf_symbol, snapshot_date=None, source="json")
    if errors:
        r.errors.extend(errors)
    return r


def _holdings_result(etf_symbol: str = "PFF"):
    from services.ishares_service import ISharesFetchResult, ISharesHolding

    r = ISharesFetchResult(etf_symbol=etf_symbol, snapshot_date=date.today(), source="json")
    r.holdings.append(
        ISharesHolding(
            symbol="TST",
            name="Test Corp",
            shares=100.0,
            weight_pct=0.5,
            market_value=10000.0,
        )
    )
    return r


def _ctx_for(proxy_arg_container: list):
    """Return a fake context-manager from _build_httpx_client that records proxy_url."""

    def fake_build(proxy_url, timeout):
        proxy_arg_container.append(proxy_url)
        ctx = MagicMock()
        ctx.__enter__ = Mock(return_value=MagicMock())
        ctx.__exit__ = Mock(return_value=False)
        return ctx

    return fake_build


# ---------------------------------------------------------------------------
# Test 1 — mode=off: proxy_url=None passed to _build_httpx_client
# ---------------------------------------------------------------------------

def test_mode_off_passes_no_proxy(monkeypatch):
    import config
    from services import ishares_service

    monkeypatch.setattr(config.settings, "ishares_proxy_mode", "off")
    monkeypatch.setattr(config.settings, "ishares_proxy_url", None)

    proxy_args: list = []
    with (
        patch.object(ishares_service, "_build_httpx_client", _ctx_for(proxy_args)),
        patch.object(ishares_service, "_establish_ishares_session", Mock()),
        patch.object(ishares_service, "_fetch_json", Mock(return_value=_holdings_result())),
        patch.object(ishares_service, "_fetch_csv_date", Mock(return_value=None)),
    ):
        result = ishares_service.fetch_ishares_holdings("PFF")

    assert result.holdings, "expected holdings in result"
    assert len(proxy_args) == 1
    assert proxy_args[0] is None, f"expected None but got {proxy_args[0]!r}"


# ---------------------------------------------------------------------------
# Test 2 — mode=always: configured proxy URL passed to _build_httpx_client
# ---------------------------------------------------------------------------

def test_mode_always_passes_proxy_url(monkeypatch):
    import config
    from services import ishares_service

    proxy = "http://u:p@host:1234"
    monkeypatch.setattr(config.settings, "ishares_proxy_mode", "always")
    monkeypatch.setattr(config.settings, "ishares_proxy_url", proxy)

    proxy_args: list = []
    with (
        patch.object(ishares_service, "_build_httpx_client", _ctx_for(proxy_args)),
        patch.object(ishares_service, "_establish_ishares_session", Mock()),
        patch.object(ishares_service, "_fetch_json", Mock(return_value=_holdings_result())),
        patch.object(ishares_service, "_fetch_csv_date", Mock(return_value=None)),
    ):
        result = ishares_service.fetch_ishares_holdings("PFF")

    assert result.holdings
    assert len(proxy_args) == 1
    assert proxy_args[0] == proxy, f"expected {proxy!r} but got {proxy_args[0]!r}"


# ---------------------------------------------------------------------------
# Test 3 — mode=fallback, direct fails → retries with proxy
# ---------------------------------------------------------------------------

def test_mode_fallback_retries_with_proxy_on_failure(monkeypatch):
    import config
    from services import ishares_service

    proxy = "http://u:p@host:1234"
    monkeypatch.setattr(config.settings, "ishares_proxy_mode", "fallback")
    monkeypatch.setattr(config.settings, "ishares_proxy_url", proxy)

    proxy_args: list = []
    call_count = {"n": 0}

    def fake_build(proxy_url, timeout):
        call_count["n"] += 1
        proxy_args.append(proxy_url)
        ctx = MagicMock()
        ctx.__enter__ = Mock(return_value=MagicMock())
        ctx.__exit__ = Mock(return_value=False)
        return ctx

    # First run: _fetch_json returns failure; second run: returns success
    def fake_fetch_json(symbol, client):
        if call_count["n"] == 1:
            return _empty_result(errors=["HTTP 403"])
        return _holdings_result()

    with (
        patch.object(ishares_service, "_build_httpx_client", fake_build),
        patch.object(ishares_service, "_establish_ishares_session", Mock()),
        patch.object(ishares_service, "_fetch_json", fake_fetch_json),
        patch.object(ishares_service, "_fetch_csv_fallback", Mock(return_value=_empty_result())),
        patch.object(ishares_service, "_fetch_csv_date", Mock(return_value=None)),
        patch.object(
            ishares_service,
            "_fetch_ishares_playwright_sync",
            Mock(return_value=_empty_result(errors=["Playwright blocked"])),
        ),
    ):
        result = ishares_service.fetch_ishares_holdings("PFF")

    assert call_count["n"] == 2, f"expected 2 calls to _build_httpx_client, got {call_count['n']}"
    assert proxy_args[0] is None, "first attempt must use no proxy"
    assert proxy_args[1] == proxy, "second attempt must use proxy"
    assert result.holdings, "expected holdings from proxy retry"


# ---------------------------------------------------------------------------
# Test 4 — mode=fallback, direct succeeds → proxy never called
# ---------------------------------------------------------------------------

def test_mode_fallback_no_retry_when_direct_succeeds(monkeypatch):
    import config
    from services import ishares_service

    proxy = "http://u:p@host:1234"
    monkeypatch.setattr(config.settings, "ishares_proxy_mode", "fallback")
    monkeypatch.setattr(config.settings, "ishares_proxy_url", proxy)

    proxy_args: list = []
    with (
        patch.object(ishares_service, "_build_httpx_client", _ctx_for(proxy_args)),
        patch.object(ishares_service, "_establish_ishares_session", Mock()),
        patch.object(ishares_service, "_fetch_json", Mock(return_value=_holdings_result())),
        patch.object(ishares_service, "_fetch_csv_date", Mock(return_value=None)),
    ):
        result = ishares_service.fetch_ishares_holdings("PFF")

    assert result.holdings
    assert len(proxy_args) == 1, f"expected exactly 1 call, got {len(proxy_args)}"
    assert proxy_args[0] is None, "direct attempt must use no proxy"


# ---------------------------------------------------------------------------
# Test 5 — ISHARES_PROXY_MODE=invalid raises ValueError at Settings load
# ---------------------------------------------------------------------------

def test_invalid_proxy_mode_raises_at_config_load(monkeypatch):
    """ISHARES_PROXY_MODE with an invalid value must fail validation."""
    import config as config_module

    monkeypatch.setenv("ISHARES_PROXY_MODE", "invalid")
    with pytest.raises(Exception):
        config_module.Settings(
            DATABASE_URL="postgresql+asyncpg://x:x@localhost/x",
            JWT_SECRET="test-secret-that-is-at-least-32-chars-long",
            FMP_API_KEY="testkey",
            FRED_API_KEY="testkey",
            REDIS_URL="redis://localhost/0",
        )
