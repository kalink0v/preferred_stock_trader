"""
Keyword pre-filter for news articles.

Milestone 39.1 -- fast zero-cost first pass before LLM classification.
Articles whose combined keyword_score >= 3 are forwarded to LLM classification;
all others are tagged impact_level='low' by the keyword engine alone.

Scoring tiers:
  - high-impact categories (3 pts each): dividend_action, credit_event,
    restructuring, tender_exchange
  - medium-impact categories (2 pts each): capital_action, earnings_coverage,
    regulatory
  - edge/context categories (1 pt each): series_specific

Total score >= 3 -> send to LLM
Total score 1-2  -> impact_level='low' (keyword only)
Total score 0    -> impact_level='low' (no keywords)

Noise blocklist: certain patterns are immediately tagged low without scoring,
e.g. securities class action lawsuit notices and law firm advertisements.

Earnings-date-announcement blocklist: press releases that only schedule an
earnings call or announce when results will be released are always low-impact
(zero price movement) and are short-circuited before keyword scoring to save
LLM API spend. Matched articles get matched_categories=["earnings_date_announcement"].
"""

from __future__ import annotations

import re

# ---------------------------------------------------------------------------
# Noise blocklist -- patterns that indicate low-value / irrelevant articles
# regardless of keyword score.  Checked BEFORE category scoring.
# Any article matching one of these patterns is immediately assigned:
#   keyword_score=0, matched_categories=["noise_blocked"], matched=False
# so it never reaches the LLM queue.
# ---------------------------------------------------------------------------

_NOISE_BLOCKLIST: list[str] = [
    # Securities class action / shareholder lawsuit notices
    r"class.action.notice",
    r"class.action.lawsuit",
    r"securities.class.action",
    r"shareholder.class.action",
    r"files.securities.class.action",
    r"reminds.investors.of.securities",
    r"investor.alert.*deadline",
    r"investigation.*securities.laws",
    r"investigating.potential.claims",
    r"securities.litigation",
    r"class.action.deadline",
    r"lead.plaintiff.*deadline",
    r"encourages.investors.who.suffered.losses",
    # Law firm advertisement patterns
    r"\b(faruqi|rosen law|pomerantz|robbins geller|bernstein liebhard|wolf haldenstein|levi &|glancy prongay)\b",
    r"equity.alert.*law.firm",
    r"shareholder.rights.law.firm",
]

_COMPILED_NOISE: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE) for p in _NOISE_BLOCKLIST
]


def is_noise(headline: str, summary: str | None = None) -> bool:
    """Return True if the article matches any noise blocklist pattern."""
    text = headline
    if summary:
        text = f"{headline} {summary}"
    return any(p.search(text) for p in _COMPILED_NOISE)


# ---------------------------------------------------------------------------
# Earnings-date-announcement blocklist
# Press releases that only schedule or announce when earnings will be reported.
# These have zero price impact and are routed directly to low without LLM.
# ---------------------------------------------------------------------------

_EARNINGS_DATE_PATTERNS: list[str] = [
    # "will report Q1 / first quarter / full year earnings [on/in/date]"
    r"\bto report\b.{0,40}\bearnings\b",
    r"\bscheduled\b.{0,40}\bto report\b.{0,40}\bearnings\b",
    r"\bwill report\b.{0,40}\b(first|second|third|fourth|q[1-4]|full.year)\b.{0,30}\b(earnings|results)\b",
    # "announces / sets / schedules earnings call date"
    r"\bannounces\b.{0,50}\bearnings (call|release|date|results)\b.{0,40}\b(date|scheduled|on)\b",
    r"\bschedules\b.{0,50}\bearnings (call|release)\b",
    r"\bsets\b.{0,50}\bearnings (call|release)\b",
    # "will host / plans to host / to hold a conference call to discuss results"
    r"\b(will host|plans to host|to host|will hold)\b.{0,60}\bconference call\b.{0,60}\b(results|earnings|quarter)\b",
    # "to discuss [Q1/first quarter/full year] [earnings/results/financial results]"
    r"\bconference call\b.{0,60}\bto discuss\b.{0,60}\b(earnings|results|financial results)\b",
    r"\bwebcast\b.{0,60}\bto discuss\b.{0,60}\b(earnings|results)\b",
    # "will release / will issue its [Q1 / first quarter] results on"
    r"\b(will release|will issue|will publish)\b.{0,50}\b(earnings|results|financial results)\b.{0,40}\bon\b",
    # headline pattern: "[Company] to Report [Quarter] [Year] Earnings"
    r"\bto report\b.{0,30}\b(first|second|third|fourth|q[1-4])\b.{0,20}\b(quarter|20\d\d)\b",
    # "earnings call to be held" / "earnings call scheduled for"
    r"\bearnings call\b.{0,40}\b(to be held|scheduled for|will be held|on [a-z]+ \d{1,2})\b",
    # "first quarter 2026 earnings and host conference call"
    r"\bearnings and (host|hold)\b.{0,40}\bconference call\b",
]

_COMPILED_EARNINGS_DATE: list[re.Pattern[str]] = [
    re.compile(p, re.IGNORECASE) for p in _EARNINGS_DATE_PATTERNS
]


def is_earnings_date_announcement(headline: str, summary: str | None = None) -> bool:
    """
    Return True if the article is only announcing WHEN earnings will be reported
    or scheduling a future conference call — no actual financial results present.

    These articles have zero price impact and are routed to low without LLM.
    """
    text = headline
    if summary:
        text = f"{headline} {summary[:300]}"
    return any(p.search(text) for p in _COMPILED_EARNINGS_DATE)

# ---------------------------------------------------------------------------
# Keyword catalogue
# ---------------------------------------------------------------------------

KEYWORD_CATEGORIES: dict[str, list[str]] = {
    # HIGH-IMPACT (3 pts each) -------------------------------------------------
    "dividend_action": [
        "redeem",
        "redemption",
        r"\bcall\b",
        "called",
        "callable",
        "dividend suspend",
        "dividend cut",
        "dividend defer",
        "deferral",
        "arrears",
        "dividend resume",
        "dividend resumption",
        r"\bomit\b",
        "omitted",
        "distribution suspend",
        "suspend.*dividend",
        "suspension.*dividend",
        "dividend.*suspend",
        "cut.*dividend",
        "defer.*dividend",
    ],
    "credit_event": [
        "downgrade",
        "upgrade",
        "credit watch",
        "creditwatch",
        "outlook negative",
        "outlook positive",
        "rating change",
        r"\bmoody",
        r"\bfitch\b",
        r"\bs&p\b",
        r"\bstandard.*poor",
    ],
    "restructuring": [
        "bankruptcy",
        "chapter 11",
        r"\bdistress",
        r"restructur",
        r"reorganiz",
        r"liquidat",
        r"\bimpair",
        "write-down",
        "writedown",
        "debt relief",
        "insolvency",
    ],
    "tender_exchange": [
        "tender offer",
        "exchange offer",
        "consent solicitation",
        "dutch auction",
        "debt exchange",
    ],
    # MEDIUM-IMPACT (2 pts each) -----------------------------------------------
    # Note: earnings_transcript is 3 pts (high tier) to ensure call transcripts
    # always reach the LLM even without other keyword signals.
    "earnings_transcript": [
        r"earnings call transcript",
        r"q[1-4] 20\d\d earnings call",
        r"q[1-4] 20\d\d earnings results",
        r"q[1-4] 20\d\d results",
        r"full.year 20\d\d earnings",
        r"fy20\d\d earnings",
    ],
    "capital_action": [
        "new issuance",
        "shelf registration",
        "preferred stock offering",
        "baby bond offering",
        "convertible offering",
        "atm offering",
        "at-the-market offering",
        r"424b[2345]",
        "prospectus supplement",
        "depositary share",
    ],
    "earnings_coverage": [
        "fixed charge coverage",
        "fixed-charge",
        "dividend coverage",
        "interest coverage",
        "earnings report",
        "eps miss",
        "eps beat",
        "revenue miss",
        "revenue beat",
        "net interest income",
        "net interest margin",
        "adjusted earnings",
        "payout ratio",
        "quarterly earnings",
        "full year results",
        "annual results",
    ],
    "regulatory": [
        r"\bfdic\b",
        r"\bocc\b",
        "fed enforcement",
        "cease and desist",
        "capital requirement",
        "capital ratio",
        r"\btier 1\b",
        r"\bcet1\b",
        "prompt corrective action",
        "enforcement action",
        "consent order",
        "well-capitalized",
    ],
    # EDGE/CONTEXT (1 pt each) -------------------------------------------------
    "series_specific": [
        r"series [a-z]\b",
        "preferred stock",
        "baby bond",
        "exchange-traded debt",
        r"\betd\b",
        "senior note",
        "junior subordinated",
        "trust preferred",
        "depositary share",
        r"\bpfd\b",
        r"\bpfx\b",
        r"\bpre[a-z]{0,2}\b",  # PRA, PRB, etc. -- loose match
    ],
}

# Points per category tier
_CATEGORY_POINTS: dict[str, int] = {
    "dividend_action": 3,
    "credit_event": 3,
    "restructuring": 3,
    "tender_exchange": 3,
    "earnings_transcript": 3,
    "capital_action": 2,
    "earnings_coverage": 2,
    "regulatory": 2,
    "series_specific": 1,
}

# Compile all patterns once at import time
_COMPILED: dict[str, list[re.Pattern[str]]] = {
    cat: [re.compile(kw, re.IGNORECASE) for kw in keywords]
    for cat, keywords in KEYWORD_CATEGORIES.items()
}

# Threshold above which an article is forwarded to the LLM
LLM_THRESHOLD = 3


def prefilter_article(
    headline: str,
    summary: str | None = None,
) -> dict:
    """
    Scan ``headline`` and ``summary`` against the keyword catalogue.

    Returns a dict with:
      matched         -- bool, True if keyword_score >= LLM_THRESHOLD
      matched_categories -- list of category names that had at least one hit
      matched_keywords   -- list of actual patterns (strings) that fired
      keyword_score      -- int, sum of tier points for matched categories
      noise_blocked      -- bool, True if article was blocked by noise list
    """
    text = headline
    if summary:
        text = f"{headline} {summary}"

    # Check noise blocklist first -- these articles are immediately low-impact
    if is_noise(headline, summary):
        return {
            "matched": False,
            "matched_categories": ["noise_blocked"],
            "matched_keywords": [],
            "keyword_score": 0,
            "noise_blocked": True,
        }

    # Earnings date announcements are always low — no LLM needed
    if is_earnings_date_announcement(headline, summary):
        return {
            "matched": False,
            "matched_categories": ["earnings_date_announcement"],
            "matched_keywords": [],
            "keyword_score": 0,
            "noise_blocked": False,
        }

    matched_categories: list[str] = []
    matched_keywords: list[str] = []

    for category, patterns in _COMPILED.items():
        hits: list[str] = []
        for pattern in patterns:
            if pattern.search(text):
                hits.append(pattern.pattern)
        if hits:
            matched_categories.append(category)
            matched_keywords.extend(hits)

    keyword_score = sum(_CATEGORY_POINTS.get(cat, 1) for cat in matched_categories)

    return {
        "matched": keyword_score >= LLM_THRESHOLD,
        "matched_categories": matched_categories,
        "matched_keywords": matched_keywords,
        "keyword_score": keyword_score,
        "noise_blocked": False,
    }
