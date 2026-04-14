"""
Canonical notification category metadata and allowlists for Profile / API.

When adding a new ``impact_category`` in ``sec_filing_classifier`` or news LLM paths,
add an entry to ``SEC_CATEGORY_META`` or ``NEWS_CATEGORY_META`` below.

``ALLOWED_*`` frozensets are derived from these lists so the allowlist always matches
``GET /api/auth/notification-categories``.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# News (keyword_prefilter + llm_classifier)
# ---------------------------------------------------------------------------

NEWS_CATEGORY_META: list[dict[str, str]] = [
    {
        "key": "dividend_action",
        "label": "Dividend Actions",
        "impact": "high",
        "description": "Suspensions, cuts, deferrals, resumptions, redemptions",
    },
    {
        "key": "credit_event",
        "label": "Credit Events",
        "impact": "high",
        "description": "Downgrades, upgrades, credit watch changes",
    },
    {
        "key": "restructuring",
        "label": "Restructuring",
        "impact": "high",
        "description": "Bankruptcy, chapter 11, liquidation, impairment, write-downs",
    },
    {
        "key": "tender_exchange",
        "label": "Tender / Exchange Offers",
        "impact": "high",
        "description": "Tender offers, exchange offers, consent solicitations",
    },
    {
        "key": "earnings_transcript",
        "label": "Earnings Transcripts",
        "impact": "high",
        "description": "Quarterly and full-year earnings call transcripts",
    },
    {
        "key": "dividend_suspension",
        "label": "Dividend Suspension",
        "impact": "high",
        "description": "LLM-identified dividend suspension events",
    },
    {
        "key": "redemption_notice",
        "label": "Redemption Notice",
        "impact": "high",
        "description": "LLM-identified call or redemption notices",
    },
    {
        "key": "credit_downgrade",
        "label": "Credit Downgrade",
        "impact": "high",
        "description": "LLM-identified credit rating downgrades",
    },
    {
        "key": "capital_action",
        "label": "Capital Actions",
        "impact": "medium",
        "description": "New issuances, shelf registrations, ATM offerings",
    },
    {
        "key": "earnings_coverage",
        "label": "Earnings Coverage",
        "impact": "medium",
        "description": "Reported earnings results, transcripts, or stated coverage metrics — not mere earnings *date* or call-scheduling notices",
    },
    {
        "key": "earnings_date_announcement",
        "label": "Earnings Date / Call Scheduling",
        "impact": "low",
        "description": "Press releases that only announce when results will be reported or schedule a conference call (no financial data yet); keyword pre-filter may tag these without an LLM",
    },
    {
        "key": "regulatory",
        "label": "Regulatory",
        "impact": "medium",
        "description": "FDIC actions, OCC enforcement, capital requirements",
    },
    {
        "key": "new_issuance",
        "label": "New Issuance",
        "impact": "medium",
        "description": "LLM-identified new preferred stock or baby bond issuances",
    },
    {
        "key": "general",
        "label": "General",
        "impact": "low",
        "description": "Broad or low-specificity news classified by the LLM",
    },
]

# ---------------------------------------------------------------------------
# SEC (sec_filing_classifier rule paths + LLM)
# ---------------------------------------------------------------------------

SEC_CATEGORY_META: list[dict[str, str]] = [
    {
        "key": "bankruptcy_receivership",
        "label": "Bankruptcy / Receivership",
        "impact": "high",
        "description": "Filing for bankruptcy or appointment of a receiver (8-K 1.03)",
    },
    {
        "key": "change_in_control",
        "label": "Change in Control",
        "impact": "high",
        "description": "Merger, acquisition, or change in controlling ownership (8-K 5.01)",
    },
    {
        "key": "default_triggering_event",
        "label": "Default Triggering Event",
        "impact": "high",
        "description": "Events triggering acceleration or default on obligations (8-K 2.04)",
    },
    {
        "key": "delisting_notice",
        "label": "Delisting Notice",
        "impact": "high",
        "description": "Exchange delisting notifications (8-K 3.01)",
    },
    {
        "key": "dividend_suspension",
        "label": "Dividend Suspension",
        "impact": "high",
        "description": "Preferred dividend suspended, deferred, or omitted (content rules / 6-K)",
    },
    {
        "key": "financial_restatement",
        "label": "Financial Restatement",
        "impact": "high",
        "description": "Restatement of previously issued financial statements (8-K 4.02)",
    },
    {
        "key": "going_private_merger",
        "label": "Going-Private / Merger",
        "impact": "high",
        "description": "Going-private or merger transaction affecting preferred holders",
    },
    {
        "key": "listed_notes",
        "label": "Listed Notes / ETD",
        "impact": "high",
        "description": "New exchange-listed baby bonds or ETDs (424B content rules)",
    },
    {
        "key": "material_agreement_termination",
        "label": "Material Agreement Termination",
        "impact": "high",
        "description": "Termination of agreements affecting debt service or dividend coverage (8-K 1.02)",
    },
    {
        "key": "preferred_conversion",
        "label": "Preferred Conversion",
        "impact": "high",
        "description": "Preferred shares converting to common or similar structural change",
    },
    {
        "key": "preferred_delisting",
        "label": "Preferred / Notes Delisting",
        "impact": "high",
        "description": "Voluntary delisting of preferred or listed notes",
    },
    {
        "key": "preferred_issuance",
        "label": "Preferred Issuance",
        "impact": "high",
        "description": "New preferred stock or depositary share offering (424B)",
    },
    {
        "key": "redemption_notice",
        "label": "Redemption Notice",
        "impact": "high",
        "description": "Issuer notice of redemption or call of preferred or notes",
    },
    {
        "key": "rights_modification",
        "label": "Rights Modification",
        "impact": "high",
        "description": "Modification of preferred stockholder rights (8-K 3.03)",
    },
    {
        "key": "tender_offer_preferred",
        "label": "Tender Offer (Preferred)",
        "impact": "high",
        "description": "Tender or repurchase offer for preferred or depositary shares",
    },
    {
        "key": "articles_amendment",
        "label": "Articles Amendment",
        "impact": "medium",
        "description": "Amendment to articles of incorporation (8-K 5.03)",
    },
    {
        "key": "auditor_change",
        "label": "Auditor Change",
        "impact": "medium",
        "description": "Change in independent auditor (8-K 4.01)",
    },
    {
        "key": "bylaws_amendment",
        "label": "Bylaws Amendment",
        "impact": "medium",
        "description": "Amendment to bylaws (8-K 5.04)",
    },
    {
        "key": "common_equity_offering",
        "label": "Common Equity Offering",
        "impact": "medium",
        "description": "New common stock offering — dilution signal (424B)",
    },
    {
        "key": "earnings_coverage",
        "label": "Earnings Coverage",
        "impact": "medium",
        "description": "Quarterly or annual earnings releases (8-K 2.02, 10-K/10-Q)",
    },
    {
        "key": "management_departure",
        "label": "Management Departure",
        "impact": "medium",
        "description": "Departure of directors or principal officers (8-K 5.02)",
    },
    {
        "key": "new_issuance",
        "label": "New Issuance",
        "impact": "medium",
        "description": "New preferred stock or baby bond issuance (424B fallback)",
    },
    {
        "key": "other_events",
        "label": "Other Events",
        "impact": "medium",
        "description": "Other material events under Item 8.01 or similar when no finer rule matched",
    },
    {
        "key": "shareholder_vote",
        "label": "Shareholder Vote",
        "impact": "medium",
        "description": "Results of shareholder votes (8-K 5.07)",
    },
    {
        "key": "debt_program",
        "label": "Debt / MTN Program",
        "impact": "low",
        "description": "Global notes or medium-term note program filing — typically not preferred-specific",
    },
    {
        "key": "financial_statements",
        "label": "Financial Statements",
        "impact": "low",
        "description": "Routine financial statement attachment (8-K 9.01)",
    },
    {
        "key": "general",
        "label": "General",
        "impact": "low",
        "description": "Routine filing with no preferred-specific keyword match",
    },
    {
        "key": "material_agreement_entry",
        "label": "Material Agreement Entry",
        "impact": "low",
        "description": "Entry into a new material agreement (8-K 1.01)",
    },
    {
        "key": "merger_proxy",
        "label": "Merger / Proxy Supplement",
        "impact": "low",
        "description": "Prospectus supplement to a merger proxy — not a new issuance",
    },
    {
        "key": "regulation_fd",
        "label": "Regulation FD",
        "impact": "low",
        "description": "Regulation FD disclosure (8-K 7.01)",
    },
    {
        "key": "structured_note",
        "label": "Structured Note (MTN)",
        "impact": "low",
        "description": "Big-bank structured note program — filtered as low relevance",
    },
    {
        "key": "unlisted_notes",
        "label": "Unlisted Notes",
        "impact": "low",
        "description": "Unlisted retail or institutional notes — not exchange-tradeable",
    },
    {
        "key": "unregistered_equity_sale",
        "label": "Unregistered Equity Sale",
        "impact": "low",
        "description": "Unregistered sales of equity (8-K 3.02)",
    },
]


def _meta_keys(meta: list[dict[str, str]]) -> frozenset[str]:
    keys = [row["key"] for row in meta]
    if len(keys) != len(set(keys)):
        dupes = [k for k in keys if keys.count(k) > 1]
        raise ValueError(f"Duplicate category keys: {sorted(set(dupes))}")
    return frozenset(keys)


ALLOWED_NEWS_CATEGORIES: frozenset[str] = _meta_keys(NEWS_CATEGORY_META)
ALLOWED_SEC_CATEGORIES: frozenset[str] = _meta_keys(SEC_CATEGORY_META)
