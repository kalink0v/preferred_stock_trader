"""
Unit tests for backend/services/llm_classifier.py (Milestone 39.10).

All HTTP calls are mocked -- no real LLM API calls are made.

Covers:
- Valid JSON response parsing (news article)
- Valid JSON response parsing (SEC filing)
- Markdown code-fence stripping
- Malformed JSON fallback (impact_level='medium', parse_error=True)
- Empty response fallback
- Unknown impact_level coerced to 'medium'
- Missing LLM_API_KEY returns fallback
- Unknown LLM_PROVIDER falls back to groq
- Retry on 429 rate limit
- Retry on connection error
- Exhausted retries raise LLMTransientError from classify_article
- Prompt includes matched_categories
- Prompt truncates long summaries to 500 chars
"""

from __future__ import annotations

import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from config import settings as app_settings

from services.llm_classifier import (
    LLMClassificationResult,
    LLMTransientError,
    NEWS_CANONICAL_CATEGORIES,
    _normalize_impact_category,
    _parse_llm_response,
    classify_article,
    classify_sec_filing,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

class _StubAsyncClient:
    """Minimal async context manager matching httpx.AsyncClient usage in llm_classifier."""

    def __init__(self, post_impl: AsyncMock):
        self.post = post_impl
        self.aclose = AsyncMock()

    async def __aenter__(self) -> "_StubAsyncClient":
        return self

    async def __aexit__(self, *args: object) -> None:
        return None


def _patch_httpx_client(mock_post: AsyncMock):
    return patch(
        "httpx.AsyncClient",
        side_effect=lambda *args, **kwargs: _StubAsyncClient(mock_post),
    )


def _make_response(content: str, status_code: int = 200, tokens: int = 42) -> MagicMock:
    """Build a mock httpx.Response that looks like a provider chat-completion response."""
    body = {
        "choices": [{"message": {"content": content}}],
        "usage": {"total_tokens": tokens},
    }
    mock = MagicMock()
    mock.status_code = status_code
    mock.json.return_value = body
    mock.raise_for_status = MagicMock()
    if status_code >= 400:
        mock.raise_for_status.side_effect = httpx.HTTPStatusError(
            f"HTTP {status_code}", request=MagicMock(), response=mock
        )
    return mock


_VALID_JSON = json.dumps({
    "impact_level": "high",
    "impact_category": "dividend_suspension",
    "affected_tickers": ["ABRA", "ABRB"],
    "expected_price_move": "-5-10%",
    "reason": "Company suspended preferred dividend due to liquidity constraints.",
})

_MEDIUM_JSON = json.dumps({
    "impact_level": "medium",
    "impact_category": "earnings_coverage",
    "affected_tickers": [],
    "expected_price_move": "neutral",
    "reason": "Earnings report shows declining interest coverage ratio.",
})


# ---------------------------------------------------------------------------
# _parse_llm_response (unit tests, no HTTP)
# ---------------------------------------------------------------------------

class TestParseLLMResponse:
    def test_valid_json(self):
        result = _parse_llm_response(_VALID_JSON, "test-model", 100, 42)
        assert result.impact_level == "high"
        assert result.impact_category == "dividend_suspension"
        assert result.affected_tickers == ["ABRA", "ABRB"]
        assert result.expected_price_move == "-5-10%"
        assert "suspended" in result.reason
        assert result.parse_error is False
        assert result.model_used == "test-model"
        assert result.latency_ms == 100
        assert result.tokens_used == 42

    def test_strips_markdown_fences(self):
        wrapped = f"```json\n{_VALID_JSON}\n```"
        result = _parse_llm_response(wrapped, "m", 0, None)
        assert result.impact_level == "high"
        assert result.parse_error is False

    def test_strips_bare_fences(self):
        wrapped = f"```\n{_VALID_JSON}\n```"
        result = _parse_llm_response(wrapped, "m", 0, None)
        assert result.impact_level == "high"

    def test_extracts_json_from_surrounding_text(self):
        noisy = f"Here is my analysis:\n{_VALID_JSON}\nHope that helps!"
        result = _parse_llm_response(noisy, "m", 0, None)
        assert result.impact_level == "high"
        assert result.parse_error is False

    def test_malformed_json_fallback(self):
        result = _parse_llm_response("this is not json at all", "m", 50, None)
        assert result.impact_level == "medium"
        assert result.impact_category == "general"
        assert result.reason == "LLM response unparseable"
        assert result.parse_error is True

    def test_empty_response_fallback(self):
        result = _parse_llm_response("", "m", 0, None)
        assert result.parse_error is True
        assert result.impact_level == "medium"

    def test_unknown_impact_level_coerced(self):
        data = json.dumps({"impact_level": "CRITICAL", "impact_category": "foo", "affected_tickers": [], "expected_price_move": "?", "reason": "test"})
        result = _parse_llm_response(data, "m", 0, None)
        assert result.impact_level == "medium"
        assert result.parse_error is False

    def test_missing_optional_fields_use_defaults(self):
        minimal = json.dumps({"impact_level": "low"})
        result = _parse_llm_response(minimal, "m", 0, None)
        assert result.impact_level == "low"
        assert result.impact_category == "general"
        assert result.affected_tickers == []
        assert result.expected_price_move == "unknown"

    def test_tickers_uppercased(self):
        data = json.dumps({"impact_level": "high", "impact_category": "x", "affected_tickers": ["abra", "abrb"], "expected_price_move": "?", "reason": "r"})
        result = _parse_llm_response(data, "m", 0, None)
        assert result.affected_tickers == ["ABRA", "ABRB"]

    def test_synonym_regulatory_action_news(self):
        data = json.dumps({
            "impact_level": "medium",
            "impact_category": "regulatory_action",
            "affected_tickers": [],
            "expected_price_move": "neutral",
            "reason": "r",
        })
        result = _parse_llm_response(data, "m", 0, None, domain="news")
        assert result.impact_category == "regulatory"

    def test_synonym_other_event_sec(self):
        data = json.dumps({
            "impact_level": "low",
            "impact_category": "other_event",
            "affected_tickers": [],
            "expected_price_move": "neutral",
            "reason": "r",
        })
        result = _parse_llm_response(data, "m", 0, None, domain="sec")
        assert result.impact_category == "other_events"

    def test_synonym_other_event_news_maps_to_general(self):
        data = json.dumps({
            "impact_level": "low",
            "impact_category": "other_event",
            "affected_tickers": [],
            "expected_price_move": "neutral",
            "reason": "r",
        })
        result = _parse_llm_response(data, "m", 0, None, domain="news")
        assert result.impact_category == "general"

    def test_earnings_date_announcement_category_parsed(self):
        data = json.dumps({
            "impact_level": "low",
            "impact_category": "earnings_date_announcement",
            "affected_tickers": [],
            "expected_price_move": "neutral",
            "reason": "Company announced it will report Q1 earnings on April 24.",
            "ai_summary": "Flagstar Bank announced Q1 2026 earnings call on April 24. No financial results yet.",
            "trader_action": "hold",
            "common_price_impact": "No immediate impact.",
            "preferred_price_impact": "No immediate impact on preferred prices.",
        })
        result = _parse_llm_response(data, "m", 0, None, domain="news")
        assert result.impact_level == "low"
        assert result.impact_category == "earnings_date_announcement"
        assert result.parse_error is False

    def test_earnings_announcement_synonym_parsed(self):
        data = json.dumps({
            "impact_level": "low",
            "impact_category": "earnings_announcement",
            "affected_tickers": [],
            "expected_price_move": "neutral",
            "reason": "r",
        })
        result = _parse_llm_response(data, "m", 0, None, domain="news")
        assert result.impact_category == "earnings_date_announcement"


class TestNormalizeImpactCategory:
    def test_hyphen_and_spaces(self):
        assert _normalize_impact_category("Regulatory Action", domain="news") == "regulatory"

    def test_earnings_date_announcement_in_canonical_set(self):
        assert "earnings_date_announcement" in NEWS_CANONICAL_CATEGORIES

    def test_earnings_date_announcement_passthrough(self):
        assert _normalize_impact_category("earnings_date_announcement", domain="news") == "earnings_date_announcement"

    def test_synonym_earnings_announcement(self):
        assert _normalize_impact_category("earnings_announcement", domain="news") == "earnings_date_announcement"

    def test_synonym_earnings_call_announcement(self):
        assert _normalize_impact_category("earnings_call_announcement", domain="news") == "earnings_date_announcement"

    def test_synonym_earnings_date(self):
        assert _normalize_impact_category("earnings_date", domain="news") == "earnings_date_announcement"

    def test_synonym_conference_call_announcement(self):
        assert _normalize_impact_category("conference_call_announcement", domain="news") == "earnings_date_announcement"

    def test_earnings_date_announcement_not_in_sec_canonical(self):
        from services.llm_classifier import SEC_CANONICAL_CATEGORIES
        # earnings_date_announcement is a news-only category
        # If the LLM returns it for SEC filings, it should fall through to "general"
        result = _normalize_impact_category("earnings_date_announcement", domain="sec")
        assert result == "general"


# ---------------------------------------------------------------------------
# classify_article (mocked HTTP, using asyncio.run per project convention)
# ---------------------------------------------------------------------------

class TestClassifyArticle:
    def test_successful_classification(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        mock_post = AsyncMock(return_value=_make_response(_VALID_JSON))
        with _patch_httpx_client(mock_post):

            result = asyncio.run(classify_article(
                headline="Arbor Realty Suspends Preferred Dividend",
                summary="Company cites liquidity concerns.",
                matched_categories=["dividend_action", "series_specific"],
            ))

        assert result.impact_level == "high"
        assert result.impact_category == "dividend_suspension"
        assert result.parse_error is False

    def test_no_api_key_returns_fallback(self, monkeypatch):
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        monkeypatch.setattr(app_settings, "llm_api_key", None)
        result = asyncio.run(classify_article("headline", None, []))
        assert result.impact_level == "low"
        assert result.parse_error is True
        assert "not configured" in result.reason

    def test_unknown_provider_falls_back_to_groq(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "unknown_provider_xyz")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        mock_post = AsyncMock(return_value=_make_response(_MEDIUM_JSON))
        with _patch_httpx_client(mock_post):

            result = asyncio.run(classify_article("headline", None, []))

        assert result.impact_level == "medium"

    def test_malformed_response_returns_fallback(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        mock_post = AsyncMock(return_value=_make_response("not json"))
        with _patch_httpx_client(mock_post):

            result = asyncio.run(classify_article("headline", None, []))

        assert result.impact_level == "medium"
        assert result.parse_error is True

    def test_summary_truncated_to_500_chars(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        long_summary = "x" * 2000
        captured_payload = {}

        async def mock_post(url, *, json, headers, **kwargs):
            captured_payload.update(json)
            return _make_response(_MEDIUM_JSON)

        with _patch_httpx_client(AsyncMock(side_effect=mock_post)):

            asyncio.run(classify_article("headline", long_summary, []))

        user_content = captured_payload["messages"][1]["content"]
        assert "x" * 501 not in user_content
        assert "x" * 500 in user_content

    def test_matched_categories_in_prompt(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        captured_payload = {}

        async def mock_post(url, *, json, headers, **kwargs):
            captured_payload.update(json)
            return _make_response(_MEDIUM_JSON)

        with _patch_httpx_client(AsyncMock(side_effect=mock_post)):

            asyncio.run(classify_article("headline", None, ["dividend_action", "credit_event"]))

        user_content = captured_payload["messages"][1]["content"]
        assert "dividend_action" in user_content
        assert "credit_event" in user_content

    def test_retry_on_429(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        call_count = 0

        async def mock_post(url, *, json, headers, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                return _make_response("{}", status_code=429)
            return _make_response(_VALID_JSON)

        with _patch_httpx_client(AsyncMock(side_effect=mock_post)):

            with patch("asyncio.sleep", new_callable=AsyncMock):
                result = asyncio.run(classify_article("headline", None, []))

        assert call_count == 3
        assert result.impact_level == "high"

    def test_retry_on_connection_error(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        call_count = 0

        async def mock_post(url, *, json, headers, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                raise httpx.ConnectError("Connection refused")
            return _make_response(_VALID_JSON)

        with _patch_httpx_client(AsyncMock(side_effect=mock_post)):

            with patch("asyncio.sleep", new_callable=AsyncMock):
                result = asyncio.run(classify_article("headline", None, []))

        assert call_count == 2
        assert result.parse_error is False

    def test_exhausted_retries_returns_error_fallback(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        async def always_fail(url, *, json, headers, **kwargs):
            raise httpx.ConnectError("Always fails")

        with _patch_httpx_client(AsyncMock(side_effect=always_fail)):

            with patch("asyncio.sleep", new_callable=AsyncMock):
                with pytest.raises(LLMTransientError, match="LLM call failed"):
                    asyncio.run(classify_article("headline", None, []))


# ---------------------------------------------------------------------------
# classify_sec_filing (mocked HTTP)
# ---------------------------------------------------------------------------

class TestClassifySecFiling:
    def test_successful_sec_classification(self, monkeypatch):
        monkeypatch.setenv("LLM_API_KEY", "test-key")
        monkeypatch.setenv("LLM_PROVIDER", "groq")
        monkeypatch.setattr(app_settings, "llm_api_key", "test-key")

        sec_json = json.dumps({
            "impact_level": "high",
            "impact_category": "material_agreement_termination",
            "affected_tickers": [],
            "expected_price_move": "-3-5%",
            "reason": "8-K Item 1.02 signals termination of a material credit agreement.",
        })

        mock_post = AsyncMock(return_value=_make_response(sec_json))
        with _patch_httpx_client(mock_post):

            result = asyncio.run(classify_sec_filing(
                company="Arbor Realty Trust",
                form_type="8-K",
                filing_date="2026-03-01",
                description="Item 1.02 - Termination of Material Definitive Agreement",
            ))

        assert result.impact_level == "high"
        assert result.impact_category == "material_agreement_termination"
        assert result.parse_error is False

    def test_no_api_key_returns_fallback(self, monkeypatch):
        monkeypatch.delenv("LLM_API_KEY", raising=False)
        monkeypatch.setattr(app_settings, "llm_api_key", None)
        result = asyncio.run(classify_sec_filing("Co", "8-K", "2026-01-01", "desc"))
        assert result.impact_level == "low"
        assert result.parse_error is True
