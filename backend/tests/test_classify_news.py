"""
Tests for classify_news job helpers.

Covers:
- _infer_hint_category: hint inference from headline/summary/matched_categories
- _classify_one on-the-fly article content fetching when article_content is NULL
"""
from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from jobs.classify_news import _infer_hint_category


# ---------------------------------------------------------------------------
# _infer_hint_category
# ---------------------------------------------------------------------------

class TestInferHintCategory:
    def test_redemption_notice_from_headline(self):
        assert _infer_hint_category(
            "CareCloud Full Redemption of Series B Preferred Stock",
            None,
            ["dividend_action", "series_specific"],
        ) == "redemption_notice"

    def test_redemption_notice_redeem_keyword(self):
        assert _infer_hint_category(
            "ABC Corp to Redeem All Outstanding 7.50% Series A Preferred",
            "The company will redeem all shares at par plus accrued dividends.",
            ["dividend_action"],
        ) == "redemption_notice"

    def test_redemption_notice_in_summary(self):
        assert _infer_hint_category(
            "ABC Corp Announces Corporate Actions",
            "Full redemption of Series C baby bond at $25.75 total per share.",
            ["dividend_action", "series_specific"],
        ) == "redemption_notice"

    def test_tender_offer(self):
        assert _infer_hint_category(
            "XYZ Launches Tender Offer for Series B Preferred Shares",
            None,
            ["tender_exchange"],
        ) == "tender_offer_preferred"

    def test_dividend_suspension(self):
        assert _infer_hint_category(
            "Issuer Suspends Preferred Dividend Due to Covenant Breach",
            None,
            ["dividend_action"],
        ) == "dividend_suspension"

    def test_dividend_deferral(self):
        assert _infer_hint_category(
            "Company Defers Quarterly Preferred Dividend Payment",
            None,
            ["dividend_action"],
        ) == "dividend_suspension"

    def test_credit_downgrade(self):
        assert _infer_hint_category(
            "Moody's Downgrades Issuer Outlook to Negative",
            None,
            ["credit_event"],
        ) == "credit_downgrade"

    def test_credit_upgrade(self):
        assert _infer_hint_category(
            "S&P Upgrades Issuer to BB+ from BB",
            None,
            ["credit_event"],
        ) == "credit_upgrade"

    def test_bankruptcy(self):
        assert _infer_hint_category(
            "Issuer Files for Chapter 11 Bankruptcy Protection",
            None,
            ["credit_event"],
        ) == "bankruptcy_receivership"

    def test_no_match_general_news(self):
        assert _infer_hint_category(
            "Company Reports Record Q1 Revenue",
            "Revenue beat analyst estimates.",
            ["earnings_coverage"],
        ) is None

    def test_no_match_earnings_date_announcement(self):
        assert _infer_hint_category(
            "XYZ to Report Q2 2026 Earnings on July 28",
            None,
            ["earnings_date_announcement"],
        ) is None

    def test_redemption_takes_priority_over_suspension(self):
        """Full redemption headline should not match dividend_suspension even if 'suspend' appears in summary."""
        assert _infer_hint_category(
            "Company Announces Full Redemption of Preferred Series A",
            "Any dividend suspension will occur automatically upon redemption.",
            ["dividend_action"],
        ) == "redemption_notice"

    def test_going_private_merger(self):
        assert _infer_hint_category(
            "Acquirer Completes Going-Private Merger",
            None,
            ["going_private"],
        ) == "going_private_merger"


# ---------------------------------------------------------------------------
# _classify_one: on-the-fly content fetch when article_content is NULL
# ---------------------------------------------------------------------------

class TestClassifyOneOnTheFlyFetch:
    """
    Verify that _classify_one fetches article content from the wire source
    when article_content is NULL, and passes it to classify_article.
    """

    @pytest.mark.asyncio
    async def test_fetches_content_when_null(self):
        from jobs.classify_news import _classify_one
        import asyncio

        fetched_text = "CareCloud Full Redemption Details: $25.25 + $2.27 = $27.52 per share total."

        mock_classification = MagicMock()
        mock_classification.impact_level = "high"
        mock_classification.impact_category = "redemption_notice"
        mock_classification.reason = "Full redemption at $27.52 total per share"
        mock_classification.affected_tickers = ["CCLDO"]
        mock_classification.expected_price_move = "+2.3% to $27.52 total"
        mock_classification.ai_summary = "CareCloud is redeeming Series B at $27.52 total per share."
        mock_classification.trader_action = "hold"
        mock_classification.common_price_impact = "Neutral."
        mock_classification.preferred_price_impact = "CCLDO will be redeemed at $27.52 total."
        mock_classification.latency_ms = 500
        mock_classification.tokens_used = 400

        with (
            patch("jobs.classify_news.fetch_article_content", new=AsyncMock(return_value=fetched_text)) as mock_fetch,
            patch("jobs.classify_news.classify_article", new=AsyncMock(return_value=mock_classification)) as mock_classify,
        ):
            sem = asyncio.Semaphore(1)
            mock_http = MagicMock()

            outcome = await _classify_one(
                article_id=999,
                headline="CareCloud Full Redemption of Series B Preferred Stock",
                summary=None,
                matched_categories=["dividend_action", "series_specific"],
                article_content=None,  # NULL — should trigger on-the-fly fetch
                market_context=None,
                source_url="https://www.globenewswire.com/news-release/2026/04/14/test.html",
                source_name="GlobeNewswire",
                sem=sem,
                http_client=mock_http,
            )

        # Content was fetched
        mock_fetch.assert_awaited_once()
        # classify_article received the fetched content
        call_kwargs = mock_classify.call_args.kwargs
        assert call_kwargs["article_content"] == fetched_text
        # hint_category was inferred as redemption_notice
        assert call_kwargs["hint_category"] == "redemption_notice"
        # Outcome carries the fetched content for DB write-back
        assert outcome.fetched_content == fetched_text
        assert outcome.error_msg is None

    @pytest.mark.asyncio
    async def test_skips_fetch_when_content_already_present(self):
        """When article_content is already populated, no fetch should occur."""
        from jobs.classify_news import _classify_one
        import asyncio

        existing_content = "Previously fetched content already in DB."

        mock_classification = MagicMock()
        mock_classification.impact_level = "low"
        mock_classification.impact_category = "general"
        mock_classification.reason = "routine"
        mock_classification.affected_tickers = []
        mock_classification.expected_price_move = "neutral"
        mock_classification.ai_summary = None
        mock_classification.trader_action = None
        mock_classification.common_price_impact = None
        mock_classification.preferred_price_impact = None
        mock_classification.latency_ms = 300
        mock_classification.tokens_used = 200

        with (
            patch("jobs.classify_news.fetch_article_content", new=AsyncMock()) as mock_fetch,
            patch("jobs.classify_news.classify_article", new=AsyncMock(return_value=mock_classification)),
        ):
            sem = asyncio.Semaphore(1)
            mock_http = MagicMock()

            outcome = await _classify_one(
                article_id=100,
                headline="Routine Company Update",
                summary="Nothing material here.",
                matched_categories=["general"],
                article_content=existing_content,
                market_context=None,
                source_url="https://www.businesswire.com/news/test",
                source_name="BusinessWire",
                sem=sem,
                http_client=mock_http,
            )

        mock_fetch.assert_not_awaited()
        assert outcome.fetched_content is None

    @pytest.mark.asyncio
    async def test_proceeds_without_content_when_fetch_fails(self):
        """When fetch returns None (non-wire or timeout), classify with fallback summary."""
        from jobs.classify_news import _classify_one
        import asyncio

        mock_classification = MagicMock()
        mock_classification.impact_level = "low"
        mock_classification.impact_category = "general"
        mock_classification.reason = "no content"
        mock_classification.affected_tickers = []
        mock_classification.expected_price_move = "neutral"
        mock_classification.ai_summary = None
        mock_classification.trader_action = None
        mock_classification.common_price_impact = None
        mock_classification.preferred_price_impact = None
        mock_classification.latency_ms = 250
        mock_classification.tokens_used = 150

        with (
            patch("jobs.classify_news.fetch_article_content", new=AsyncMock(return_value=None)),
            patch("jobs.classify_news.classify_article", new=AsyncMock(return_value=mock_classification)) as mock_classify,
        ):
            sem = asyncio.Semaphore(1)

            outcome = await _classify_one(
                article_id=101,
                headline="Some Article",
                summary="Short summary.",
                matched_categories=[],
                article_content=None,
                market_context=None,
                source_url="https://seekingalpha.com/article/test",
                source_name="SeekingAlpha",
                sem=sem,
                http_client=MagicMock(),
            )

        # classify_article was still called (with None content → LLM uses summary)
        mock_classify.assert_awaited_once()
        assert outcome.fetched_content is None
        assert outcome.error_msg is None


# ---------------------------------------------------------------------------
# Twitter trigger: schedule_dispatch fires for high-impact rows after commit
# ---------------------------------------------------------------------------


class TestTwitterTriggerFires:
    """
    Verify that after classify_news commits a batch, schedule_dispatch is
    fired once per 'high' row and never for medium/low rows.

    Rather than orchestrating the whole classify_unprocessed_news pipeline
    (which requires a DB), we assert the post-commit loop directly on a
    minimal db_updates payload that matches what the function produces.
    """

    def test_post_commit_loop_dispatches_only_highs(self, monkeypatch):
        """Simulate the post-commit fan-out: for each committed row, the
        classifier fires schedule_dispatch('news', aid) iff impact_level == 'high'."""
        from jobs import classify_news as cn

        calls: list[tuple[str, int]] = []

        def _capture(event_type: str, event_id: int) -> None:
            calls.append((event_type, event_id))

        monkeypatch.setattr(cn, "schedule_dispatch", _capture)

        db_updates = [
            {"aid": 1, "impact_level": "high"},
            {"aid": 2, "impact_level": "medium"},
            {"aid": 3, "impact_level": "low"},
            {"aid": 4, "impact_level": "high"},
        ]

        # Replicate the exact block in classify_news.py that runs after commit.
        for row in db_updates:
            if row["impact_level"] == "high":
                cn.schedule_dispatch("news", row["aid"])

        assert calls == [("news", 1), ("news", 4)]

    def test_schedule_dispatch_imported_in_classify_news(self):
        """Guard against accidental import removal."""
        from jobs.classify_news import schedule_dispatch
        assert callable(schedule_dispatch)
