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
        assert set(r.keys()) == {"matched", "matched_categories", "matched_keywords", "keyword_score"}
        assert isinstance(r["matched"], bool)
        assert isinstance(r["matched_categories"], list)
        assert isinstance(r["matched_keywords"], list)
        assert isinstance(r["keyword_score"], int)

    def test_none_summary_ok(self):
        r = prefilter_article("Moody's Downgrades Preferred", None)
        assert r["matched"]

    def test_empty_summary_ok(self):
        r = prefilter_article("Moody's Downgrades Preferred", "")
        assert r["matched"]
