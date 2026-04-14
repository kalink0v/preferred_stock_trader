"""
Unit tests for backend/services/keyword_prefilter.py (Milestone 39.1).

Covers:
- High-impact headlines that should pass the LLM threshold (score >= 3)
- Low-impact / generic headlines that should be filtered out (score < 3)
- Case-insensitive matching
- Summary text contributing to the score
- Correct matched_categories and matched_keywords
- Series-specific keyword contributes but alone doesn't reach threshold
"""

import pytest

from services.keyword_prefilter import (
    LLM_THRESHOLD,
    is_earnings_date_announcement,
    prefilter_article,
)


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _should_pass(headline: str, summary: str | None = None) -> None:
    result = prefilter_article(headline, summary)
    assert result["matched"], (
        f"Expected LLM threshold to be reached for: {headline!r}\n"
        f"  score={result['keyword_score']}, categories={result['matched_categories']}"
    )
    assert result["keyword_score"] >= LLM_THRESHOLD


def _should_skip(headline: str, summary: str | None = None) -> None:
    result = prefilter_article(headline, summary)
    assert not result["matched"], (
        f"Expected article to be filtered out: {headline!r}\n"
        f"  score={result['keyword_score']}, categories={result['matched_categories']}"
    )


# ---------------------------------------------------------------------------
# Articles that SHOULD pass to LLM
# ---------------------------------------------------------------------------

class TestHighImpactPassThreshold:
    def test_dividend_suspension(self):
        _should_pass("Arbor Realty Suspends Preferred Dividend Amid Liquidity Concerns")

    def test_redemption_notice(self):
        _should_pass("Ready Capital Announces Redemption of Series C Preferred Stock")

    def test_dividend_cut(self):
        _should_pass("XYZ Corp Cuts Quarterly Dividend on Baby Bond Series A")

    def test_credit_downgrade(self):
        _should_pass("Moody's Downgrades Annaly Capital to Ba1, Outlook Negative")

    def test_sp_rating_change(self):
        _should_pass("S&P Changes Outlook to Negative on AGNC Preferred Series D")

    def test_bankruptcy(self):
        _should_pass("Global Net Lease Files Chapter 11 Bankruptcy Protection")

    def test_tender_offer(self):
        _should_pass("NexPoint Real Estate Finance Launches Tender Offer for Baby Bond")

    def test_exchange_offer(self):
        _should_pass("Saratoga Investment Launches Exchange Offer for Series A Notes")

    def test_deferral(self):
        _should_pass("Gladstone Capital Announces Deferral of Preferred Distribution")

    def test_omit_dividend(self):
        _should_pass("Board Votes to Omit Q3 Preferred Stock Dividend Payment")

    def test_cease_desist_preferred(self):
        _should_pass(
            "OCC Issues Cease and Desist Order Against Heartland BancCorp",
            "Company has preferred stock Series B outstanding",
        )

    def test_restructuring(self):
        _should_pass("Diversified Healthcare Trust Begins Debt Restructuring Process")

    def test_earnings_miss_with_preferred(self):
        _should_pass(
            "Saratoga Reports EPS Miss for Q4",
            "Company has preferred stock and baby bond series outstanding",
        )


# ---------------------------------------------------------------------------
# Articles that SHOULD be filtered out (score < 3)
# ---------------------------------------------------------------------------

class TestLowImpactFilteredOut:
    def test_generic_earnings(self):
        _should_skip("Apple Reports Record Q4 Earnings, Revenue Beats Expectations")

    def test_ceo_appointment(self):
        _should_skip("Goldman Sachs Names New Chief Executive Officer")

    def test_acquisition_unrelated(self):
        _should_skip("Microsoft Acquires Gaming Studio for $1.5 Billion")

    def test_product_launch(self):
        _should_skip("Tesla Unveils New Semi Truck Model with 500-Mile Range")

    def test_macro_economic(self):
        _should_skip("Fed Signals Possible Rate Cut in December Meeting")

    def test_pure_series_mention_only(self):
        # series_specific alone = 1 pt, below threshold
        _should_skip("Preferred Stock Market Update: Volume and Breadth")


# ---------------------------------------------------------------------------
# Structural / edge-case tests
# ---------------------------------------------------------------------------

class TestStructure:
    def test_case_insensitive(self):
        r = prefilter_article("MOODY'S UPGRADES SERIES B PREFERRED STOCK")
        assert r["matched"]
        assert "credit_event" in r["matched_categories"]

    def test_matched_keywords_populated(self):
        r = prefilter_article("Redemption of Series A Preferred Stock Announced")
        assert len(r["matched_keywords"]) > 0

    def test_summary_contributes_to_score(self):
        # headline alone has no keywords; summary pushes it over threshold
        r = prefilter_article(
            "Quarterly Update from Management",
            "Company announces suspension of preferred dividend due to covenant breach",
        )
        assert r["matched"]
        assert "dividend_action" in r["matched_categories"]

    def test_zero_score_article(self):
        r = prefilter_article("Weather Delays Construction on New Office Building")
        assert r["keyword_score"] == 0
        assert r["matched_categories"] == []
        assert not r["matched"]

    def test_return_structure(self):
        r = prefilter_article("Some headline")
        assert set(r.keys()) == {"matched", "matched_categories", "matched_keywords", "keyword_score", "noise_blocked"}
        assert isinstance(r["matched"], bool)
        assert isinstance(r["matched_categories"], list)
        assert isinstance(r["matched_keywords"], list)
        assert isinstance(r["keyword_score"], int)
        assert isinstance(r["noise_blocked"], bool)

    def test_none_summary_ok(self):
        r = prefilter_article("Moody's Downgrades Preferred", None)
        assert r["matched"]

    def test_empty_summary_ok(self):
        r = prefilter_article("Moody's Downgrades Preferred", "")
        assert r["matched"]

    def test_noise_blocked_key_present(self):
        r = prefilter_article("Class Action Lawsuit Notice Against XYZ Corp")
        assert "noise_blocked" in r
        assert r["noise_blocked"] is True


# ---------------------------------------------------------------------------
# Earnings-date-announcement detection
# ---------------------------------------------------------------------------

class TestEarningsDateAnnouncement:
    """Tests for is_earnings_date_announcement() and prefilter_article() early exit."""

    # --- Positive matches (should be detected as date announcements) ---

    def test_flagstar_style(self):
        assert is_earnings_date_announcement(
            "FLAGSTAR BANK, N.A. TO REPORT FIRST QUARTER 2026 EARNINGS AND HOST CONFERENCE CALL ON APRIL 24TH"
        )

    def test_chatham_style(self):
        assert is_earnings_date_announcement(
            "Chatham Lodging Trust Announces First Quarter 2026 Earnings Call to be Held on Thursday, May 7, 2026"
        )

    def test_aon_style(self):
        assert is_earnings_date_announcement(
            "Aon Announces First-Quarter 2026 Earnings Release and Conference Call Date"
        )

    def test_american_financial_style(self):
        assert is_earnings_date_announcement(
            "American Financial Group, Inc. Announces Its Conference Call and Webcast to Discuss 2026 First Quarter Results"
        )

    def test_will_host_conference_call(self):
        assert is_earnings_date_announcement(
            "XYZ Corp Will Host Conference Call to Discuss Q3 2025 Results"
        )

    def test_scheduled_to_report(self):
        assert is_earnings_date_announcement(
            "Arbor Realty Trust Scheduled to Report Second Quarter Earnings on July 30"
        )

    def test_will_release_results(self):
        assert is_earnings_date_announcement(
            "AGNC Investment Corp. Will Release Its First Quarter 2026 Financial Results on April 28"
        )

    def test_earnings_call_to_be_held(self):
        assert is_earnings_date_announcement(
            "Annaly Capital Management Earnings Call to Be Held on May 2, 2026"
        )

    def test_conference_call_to_discuss_quarter(self):
        assert is_earnings_date_announcement(
            "Ready Capital Announces Conference Call to Discuss Q1 2026 Earnings Results"
        )

    # --- Negative matches (actual earnings or other news, should NOT be detected) ---

    def test_actual_earnings_results_not_flagged(self):
        assert not is_earnings_date_announcement(
            "AGNC Reports Q1 2026 Net Spread Income of $0.42 Per Share, Covers Dividend"
        )

    def test_dividend_suspension_not_flagged(self):
        assert not is_earnings_date_announcement(
            "Arbor Realty Suspends Preferred Dividend Amid Liquidity Concerns"
        )

    def test_earnings_miss_not_flagged(self):
        assert not is_earnings_date_announcement(
            "Saratoga Investment Reports EPS Miss for Q4, Coverage Ratio Falls to 0.9x"
        )

    def test_redemption_not_flagged(self):
        assert not is_earnings_date_announcement(
            "Ready Capital Announces Redemption of Series C Preferred Stock at $25.00"
        )

    def test_generic_news_not_flagged(self):
        assert not is_earnings_date_announcement(
            "Goldman Sachs Names New Chief Executive Officer"
        )

    # --- prefilter_article() integration ---

    def test_prefilter_short_circuits_on_date_announcement(self):
        r = prefilter_article(
            "FLAGSTAR BANK, N.A. TO REPORT FIRST QUARTER 2026 EARNINGS AND HOST CONFERENCE CALL ON APRIL 24TH"
        )
        assert not r["matched"], "Date announcement should NOT be sent to LLM"
        assert r["keyword_score"] == 0
        assert "earnings_date_announcement" in r["matched_categories"]
        assert r["noise_blocked"] is False

    def test_prefilter_date_announcement_with_preferred_in_summary(self):
        # Even if summary mentions preferred stock, a pure date announcement stays low
        r = prefilter_article(
            "Chatham Lodging Announces Q1 2026 Earnings Call Date",
            "Chatham Lodging Trust, which has preferred stock series outstanding, will host a conference call.",
        )
        assert not r["matched"]
        assert "earnings_date_announcement" in r["matched_categories"]

    def test_prefilter_actual_earnings_still_pass_to_llm(self):
        # Actual earnings with preferred stock mention scores earnings_coverage (2) + series_specific (1) = 3
        _should_pass(
            "AGNC Reports Q1 2026 Earnings: NII of $0.42, Preferred Stock Dividend Coverage at 1.05x",
            "Company reports quarterly earnings results with preferred stock dividend coverage ratios.",
        )
