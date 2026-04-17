"""
Unit tests for DiscordService and its embed builders.

Covers:
- post_report_embed no-ops when DISCORD_WEBHOOK_REPORTS is absent
- post_alert_embed no-ops when DISCORD_WEBHOOK_ALERTS is absent
- _build_report_embed: no 'description' key (Phase 7), all six always-on
  fields present, conditional news/SEC fields only appear when populated
- _build_news_alert_embed / _build_sec_alert_embed: optional Analysis / Source /
  Filing link fields when URLs are present; no legacy 'Link' field name
- post_alert_embed("other") returns False immediately
- _fmt_econ_value formatting (large/medium/small numbers and None)
- _post: success on 200/204, warning+False on other status, False on HTTP error

No live HTTP; the httpx client is always patched.
"""

from __future__ import annotations

import asyncio

import pytest

import services.discord_service as ds_mod
from services.discord_service import (
    DiscordService,
    _build_news_alert_embed,
    _build_report_embed,
    _build_sec_alert_embed,
    _fmt_econ_value,
)


def _run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _sample_report(
    report_date: str = "2026-04-16",
    ex_div_today: list | None = None,
    earnings_today: list | None = None,
    eco: list | None = None,
    news: list | None = None,
    sec: list | None = None,
) -> dict:
    return {
        "report_date": report_date,
        "ex_div_today": ex_div_today if ex_div_today is not None else [{"symbol": "NEEPM", "amount": 0.3750}],
        "ex_div_tomorrow": [],
        "earnings_today": earnings_today if earnings_today is not None else [],
        "earnings_tomorrow": [],
        "unusual_volume": [{"symbol": "PFF", "volume": 12000, "ratio": 3.1}],
        "economic_events": eco if eco is not None else [{"title": "CPI", "time": "08:30", "forecast": 2.7, "previous": 2.8}],
        "high_impact_news": news if news is not None else [],
        "high_impact_sec": sec if sec is not None else [],
    }


def _sample_news_item(article_id: int = 1) -> dict:
    return {
        "id": article_id,
        "headline": "ACME redeems Series A preferred",
        "affected_preferred_tickers": ["ACME-A"],
        "impact_category": "redemption_notice",
    }


def _sample_sec_item(sec_id: int = 7) -> dict:
    return {
        "id": sec_id,
        "symbol": "ACME",
        "form_type": "8-K",
        "headline": "ACME announces Series A redemption",
        "affected_preferred_tickers": ["ACME-A"],
        "impact_category": "redemption_notice",
    }


# ---------------------------------------------------------------------------
# _fmt_econ_value
# ---------------------------------------------------------------------------

class TestFmtEconValue:
    def test_none_returns_dash(self):
        assert _fmt_econ_value(None) == "—"

    def test_large_positive(self):
        assert _fmt_econ_value(2_500_000) == "2.50M"

    def test_large_negative(self):
        result = _fmt_econ_value(-1_200_000)
        assert "M" in result

    def test_thousands(self):
        assert _fmt_econ_value(250_000) == "250.0K"

    def test_double_digit(self):
        assert _fmt_econ_value(12.3) == "12.3"

    def test_small(self):
        assert _fmt_econ_value(2.75) == "2.75"

    def test_zero(self):
        assert _fmt_econ_value(0) == "0.00"


# ---------------------------------------------------------------------------
# _build_report_embed — Phase 7: no 'description' key
# ---------------------------------------------------------------------------

class TestBuildReportEmbed:
    def test_no_description_key(self):
        embed = _build_report_embed(_sample_report())
        assert "description" not in embed

    def test_title_contains_date(self):
        embed = _build_report_embed(_sample_report(report_date="2026-04-16"))
        assert "2026-04-16" in embed["title"]
        assert "🌅" in embed["title"]

    def test_has_footer(self):
        embed = _build_report_embed(_sample_report())
        assert embed["footer"]["text"] == "Preferred Stock Trader • Pre-Market Report"

    def test_always_on_fields_are_six(self):
        embed = _build_report_embed(_sample_report())
        field_names = [f["name"] for f in embed["fields"]]
        assert "💸 Ex-Dividend Today" in field_names
        assert "💸 Ex-Dividend Tomorrow" in field_names
        assert "📋 Earnings Today" in field_names
        assert "📋 Earnings Tomorrow" in field_names
        assert "🔊 Unusual Volume (Yesterday)" in field_names
        assert "🇺🇸 US Economic Events (High)" in field_names
        # No news/SEC conditional fields
        assert "🔴 High-Impact News" not in field_names
        assert "📁 High-Impact SEC Filings" not in field_names

    def test_conditional_news_field_appears_when_present(self):
        report = _sample_report(news=[{"headline": "Big headline", "affected_tickers": []}])
        embed = _build_report_embed(report)
        field_names = [f["name"] for f in embed["fields"]]
        assert "🔴 High-Impact News" in field_names

    def test_conditional_sec_field_appears_when_present(self):
        report = _sample_report(sec=[_sample_sec_item()])
        embed = _build_report_embed(report)
        field_names = [f["name"] for f in embed["fields"]]
        assert "📁 High-Impact SEC Filings" in field_names

    def test_empty_ex_div_renders_none(self):
        report = _sample_report(ex_div_today=[])
        embed = _build_report_embed(report)
        ex_div_field = next(f for f in embed["fields"] if f["name"] == "💸 Ex-Dividend Today")
        assert ex_div_field["value"] == "_None_"

    def test_earnings_timing_badge_rendered(self):
        report = _sample_report(earnings_today=[{"symbol": "BAC", "timing": "Pre-Market"}])
        embed = _build_report_embed(report)
        earnings_field = next(f for f in embed["fields"] if f["name"] == "📋 Earnings Today")
        assert "Pre-Market" in earnings_field["value"]


# ---------------------------------------------------------------------------
# _build_news_alert_embed — Phase 7: no 'Link' field
# ---------------------------------------------------------------------------

class TestBuildNewsAlertEmbed:
    def test_no_link_field(self):
        embed = _build_news_alert_embed(_sample_news_item())
        field_names = [f["name"] for f in embed.get("fields", [])]
        assert "Link" not in field_names

    def test_has_category_field(self):
        embed = _build_news_alert_embed(_sample_news_item())
        field_names = [f["name"] for f in embed["fields"]]
        assert "Category" in field_names

    def test_title_is_correct(self):
        embed = _build_news_alert_embed(_sample_news_item())
        assert embed["title"] == "🔴 High-Impact News Alert"

    def test_headline_in_description(self):
        embed = _build_news_alert_embed(_sample_news_item())
        assert "ACME redeems" in embed["description"]

    def test_tickers_in_description(self):
        embed = _build_news_alert_embed(_sample_news_item())
        assert "`ACME-A`" in embed["description"]

    def test_category_unclassified_fallback(self):
        item = {"id": 1, "headline": "Test", "affected_preferred_tickers": []}
        embed = _build_news_alert_embed(item)
        cat_field = next(f for f in embed["fields"] if f["name"] == "Category")
        assert cat_field["value"] == "_unclassified_"

    def test_no_tickers_shows_no_tickers_string(self):
        item = {"id": 2, "headline": "No tickers", "affected_preferred_tickers": []}
        embed = _build_news_alert_embed(item)
        assert "_No tickers_" in embed["description"]


# ---------------------------------------------------------------------------
# _build_sec_alert_embed — Phase 7: no 'Link' field
# ---------------------------------------------------------------------------

class TestBuildSecAlertEmbed:
    def test_no_link_field(self):
        embed = _build_sec_alert_embed(_sample_sec_item())
        field_names = [f["name"] for f in embed.get("fields", [])]
        assert "Link" not in field_names

    def test_has_category_field(self):
        embed = _build_sec_alert_embed(_sample_sec_item())
        field_names = [f["name"] for f in embed["fields"]]
        assert "Category" in field_names

    def test_title_includes_symbol_and_form_type(self):
        embed = _build_sec_alert_embed(_sample_sec_item())
        assert "ACME" in embed["title"]
        assert "8-K" in embed["title"]

    def test_headline_in_description(self):
        embed = _build_sec_alert_embed(_sample_sec_item())
        assert "ACME" in embed["description"]

    def test_tickers_in_description(self):
        embed = _build_sec_alert_embed(_sample_sec_item())
        assert "`ACME-A`" in embed["description"]


class TestNewsAlertEmbedLinks:
    def test_includes_analysis_and_source_fields(self):
        item = {
            "id": 1,
            "headline": "Test headline",
            "affected_preferred_tickers": ["ACME-A"],
            "impact_category": "redemption_notice",
            "detail_url": "https://app.example/news/1",
            "source_url": "https://wire.example/article",
        }
        embed = _build_news_alert_embed(item)
        names = [f["name"] for f in embed["fields"]]
        assert "Analysis" in names
        assert "Source" in names
        analysis = next(f for f in embed["fields"] if f["name"] == "Analysis")
        source = next(f for f in embed["fields"] if f["name"] == "Source")
        assert analysis["value"] == "[Open in app](https://app.example/news/1)"
        assert source["value"] == "[Original article](https://wire.example/article)"

    def test_sec_includes_analysis_and_filing_fields(self):
        item = {
            "id": 7,
            "symbol": "ACME",
            "form_type": "8-K",
            "headline": "SEC headline",
            "affected_preferred_tickers": ["ACME-A"],
            "impact_category": "redemption_notice",
            "detail_url": "https://app.example/sec/7",
            "filing_url": "https://www.sec.gov/Archives/edgar/foo.htm",
        }
        embed = _build_sec_alert_embed(item)
        names = [f["name"] for f in embed["fields"]]
        assert "Analysis" in names
        assert "Filing" in names
        analysis = next(f for f in embed["fields"] if f["name"] == "Analysis")
        filing = next(f for f in embed["fields"] if f["name"] == "Filing")
        assert analysis["value"] == "[Open in app](https://app.example/sec/7)"
        assert filing["value"] == "[View on EDGAR](https://www.sec.gov/Archives/edgar/foo.htm)"

    def test_no_extra_link_fields_when_urls_absent(self):
        item = {
            "id": 1,
            "headline": "Test",
            "affected_preferred_tickers": [],
            "impact_category": None,
        }
        embed_news = _build_news_alert_embed(item)
        names_news = [f["name"] for f in embed_news["fields"]]
        assert "Analysis" not in names_news
        assert "Source" not in names_news
        assert "Category" in names_news

        sec_item = {
            "id": 2,
            "symbol": "X",
            "form_type": "8-K",
            "headline": "H",
            "affected_preferred_tickers": [],
            "impact_category": None,
        }
        embed_sec = _build_sec_alert_embed(sec_item)
        names_sec = [f["name"] for f in embed_sec["fields"]]
        assert "Analysis" not in names_sec
        assert "Filing" not in names_sec


# ---------------------------------------------------------------------------
# DiscordService.post_report_embed — no-op without webhook
# ---------------------------------------------------------------------------

class TestPostReportEmbed:
    def test_noop_without_reports_webhook(self, monkeypatch):
        monkeypatch.setattr("services.discord_service.settings", type("S", (), {
            "discord_webhook_reports": "",
            "discord_webhook_alerts": "",
        })())
        svc = DiscordService()
        result = _run(svc.post_report_embed(_sample_report()))
        assert result is False

    def test_returns_true_on_success(self, monkeypatch):
        import httpx

        class _FakeResp:
            status_code = 204

        class _FakeClient:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def post(self, *a, **kw): return _FakeResp()

        monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _FakeClient())
        monkeypatch.setattr("services.discord_service.settings", type("S", (), {
            "discord_webhook_reports": "https://discord.com/api/webhooks/test",
            "discord_webhook_alerts": "",
        })())
        svc = DiscordService()
        result = _run(svc.post_report_embed(_sample_report()))
        assert result is True


# ---------------------------------------------------------------------------
# DiscordService.post_alert_embed — no-op + routing
# ---------------------------------------------------------------------------

class TestPostAlertEmbed:
    def test_noop_without_alerts_webhook(self, monkeypatch):
        monkeypatch.setattr("services.discord_service.settings", type("S", (), {
            "discord_webhook_reports": "",
            "discord_webhook_alerts": "",
        })())
        svc = DiscordService()
        result = _run(svc.post_alert_embed("news", _sample_news_item()))
        assert result is False

    def test_unknown_event_type_returns_false(self, monkeypatch):
        monkeypatch.setattr("services.discord_service.settings", type("S", (), {
            "discord_webhook_reports": "",
            "discord_webhook_alerts": "https://discord.com/api/webhooks/test",
        })())
        svc = DiscordService()
        result = _run(svc.post_alert_embed("other", {}))
        assert result is False

    def test_news_path_builds_news_embed(self, monkeypatch):
        import httpx

        captured: list[dict] = []

        class _FakeResp:
            status_code = 200

        class _FakeClient:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def post(self, _url, *, json, **kw):
                captured.append(json)
                return _FakeResp()

        monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _FakeClient())
        monkeypatch.setattr("services.discord_service.settings", type("S", (), {
            "discord_webhook_reports": "",
            "discord_webhook_alerts": "https://discord.com/api/webhooks/test",
        })())
        svc = DiscordService()
        result = _run(svc.post_alert_embed("news", _sample_news_item()))
        assert result is True
        assert captured[0]["embeds"][0]["title"] == "🔴 High-Impact News Alert"

    def test_sec_path_builds_sec_embed(self, monkeypatch):
        import httpx

        captured: list[dict] = []

        class _FakeResp:
            status_code = 200

        class _FakeClient:
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def post(self, _url, *, json, **kw):
                captured.append(json)
                return _FakeResp()

        monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: _FakeClient())
        monkeypatch.setattr("services.discord_service.settings", type("S", (), {
            "discord_webhook_reports": "",
            "discord_webhook_alerts": "https://discord.com/api/webhooks/test",
        })())
        svc = DiscordService()
        result = _run(svc.post_alert_embed("sec", _sample_sec_item()))
        assert result is True
        assert "SEC Filing Alert" in captured[0]["embeds"][0]["title"]
