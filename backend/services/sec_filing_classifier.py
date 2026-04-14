"""
SEC filing classifier service.

Milestone 39.35 (updated): Classifies SEC filings by impact level for preferred
stock, baby bond, and ETD traders.

Classification pipeline for 424B* filings:
  1. Big-bank MTN blocklist (CIK + URL pattern)  -> rule low/structured_note, 0 cost
  2. Fetch first 2KB of filing from SEC EDGAR    -> 1 HTTP request, 0 LLM cost
  3. Content keyword rules (deterministic)       -> covers ~85% of cases
     - preferred_issuance   : "depositary shares", "preferred stock, series", etc.
     - listed_notes         : "notes due" + "listed on"/"nasdaq"/"nyse"
     - unlisted_notes       : "notes due" without exchange listing  -> LOW
     - common_equity        : "common stock" / "ordinary shares"    -> MEDIUM
     - merger_proxy         : "joint proxy", "proxy statement"      -> LOW
  4. LLM with extracted title as description     -> for ambiguous cases only (~15%)

8-K filings: item-number rule map (unchanged)
10-K/10-Q:   keyword scan only, no LLM (too long to fetch)

Business rules decided:
  - Unlisted retail notes (PSEC InterNotes, etc.) -> low  (not exchange-tradeable)
  - Common stock offerings by preferred issuers   -> medium (dilution signal)

Future improvement (post-MVP): Finer 424B2 signal/noise separation.
  Currently big-bank CIK blocklist + filing-agent URL pattern catches ~99% of
  structured note noise. Once the app gains traction, consider using the SEC EDGAR
  filing index to get the document title for remaining ambiguous cases.
  Tracked in: market-moving_news_filter_4c9f5930.plan.md § Future Improvements

8-K Item rules (SEC mandated sections):
  1.01  Entry into Material Agreement       -> low
  1.02  Termination of Material Agreement   -> high
  1.03  Bankruptcy / Receivership           -> high
  2.04  Triggering Events for Defaults      -> high
  3.01  Notice of Delisting                 -> high
  3.02  Unregistered Sales of Equity        -> low
  3.03  Material Modification to Rights     -> high (preferred rights changes!)
  4.01  Auditor change                      -> medium
  4.02  Non-reliance on Financials          -> high (restatement)
  5.01  Change in Control                   -> high
  5.02  Departure of Directors / Officers   -> medium
  5.03  Amendments to Articles              -> medium
  7.01  Regulation FD Disclosure            -> low
  8.01  Other Events                        -> keyword scan -> LLM if relevant
  9.01  Financial Statements                -> low
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import httpx

from config import settings
from services.keyword_prefilter import prefilter_article, LLM_THRESHOLD
from services.llm_classifier import classify_sec_filing

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Big-bank structured note issuer blocklist (CIKs)
# ---------------------------------------------------------------------------

_BIG_BANK_MTN_CIKS: frozenset[str] = frozenset({
    "200245",   # Citigroup / Citibank
    "70858",    # Bank of America
    "19617",    # JPMorgan Chase
    "886982",   # Goldman Sachs
    "895421",   # Morgan Stanley
    "72971",    # Wells Fargo
    "37808",    # HSBC USA
    "1281761",  # Barclays US
    "313070",   # Deutsche Bank
    "1159165",  # UBS AG
    "1136893",  # Credit Suisse (now UBS)
    "1070154",  # BNP Paribas
    "1102266",  # Societe Generale
    "1562180",  # Royal Bank of Canada Capital Markets
    "1326428",  # Nomura Securities
    "831001",   # Citigroup Global Markets (separate CIK from parent)
})

# Filing-agent URL patterns used by big banks for MTN programs
_MTN_URL_RE = re.compile(
    r"(000191870|000095010)[^/]*/form424b2\.htm$"
    r"|/form424b2\.htm$",
    re.IGNORECASE,
)


def _is_big_bank_mtn(cik: str | None, url: str | None) -> bool:
    """Return True if this 424B filing is a big-bank structured note program."""
    if cik and cik.lstrip("0") in _BIG_BANK_MTN_CIKS:
        return True
    if url and _MTN_URL_RE.search(url):
        return True
    return False


# ---------------------------------------------------------------------------
# Content keyword rules for 424B* prospectus classification
# ---------------------------------------------------------------------------

# Preferred stock / depositary share issuance — HIGH signal
_PREFERRED_RE = re.compile(
    r"depositary\s+share"
    r"|preferred\s+stock[,\s]+series\s+[a-z]"
    r"|non-cumulative\s+perpetual\s+preferred"
    r"|cumulative\s+perpetual\s+preferred"
    r"|liquidation\s+preference\s+per\s+(depositary\s+)?share"
    r"|interest\s+in\s+a\s+share\s+of\s+.*preferred",
    re.IGNORECASE,
)

# Listed baby bond / ETD — HIGH signal
# Must have "notes due YYYY" AND an exchange listing mention
_NOTES_DUE_RE = re.compile(r"\bnotes?\s+due\s+20\d\d", re.IGNORECASE)
_EXCHANGE_LISTED_RE = re.compile(
    r"listed\s+on\s+(?:the\s+)?(?:nasdaq|nyse|new\s+york\s+stock|american\s+stock)"
    r"|traded\s+on\s+(?:the\s+)?(?:nasdaq|nyse)"
    r"|nasdaq\s+global\s+select\s+market"
    r"|\bnyse\s+american\b"
    r"|exchange[- ]traded\s+(?:debt|note)"
    r"|\betd\b.*listed",
    re.IGNORECASE,
)

# Unlisted retail notes (PSEC InterNotes, etc.) — LOW
# Notes with no exchange listing mention
_INTERNOTES_RE = re.compile(
    r"internotes?"
    r"|notes?\s+will\s+not\s+be\s+listed"
    r"|not\s+listed\s+on\s+(?:any\s+)?(?:securities\s+)?exchange",
    re.IGNORECASE,
)

# Common stock / ordinary shares offering — MEDIUM (dilution signal)
_COMMON_EQUITY_RE = re.compile(
    r"\bcommon\s+stock\b(?!\s+purchase\s+right)"  # exclude rights plans
    r"|\bordinary\s+shares?\b"
    r"|\bclass\s+[ab]\s+common\b",
    re.IGNORECASE,
)

# Dividend Reinvestment / Stock Purchase Plan prospectus — LOW.
# DRIPs are mechanical reinvestment vehicles: no new capital raise, trivial share
# counts, and zero impact on preferred dividend coverage or redemption risk.
_DRIP_RE = re.compile(
    r"dividend\s+reinvestment\s+(?:and\s+(?:direct\s+)?stock\s+purchase\s+)?plan"
    r"|drip\s+(?:plan|program|shares?|prospectus)"
    r"|\bstock\s+purchase\s+plan\b(?!\s+of\s+preferred)"
    r"|direct\s+stock\s+purchase\s+plan",
    re.IGNORECASE,
)

# Common stock offering — cover-page title signal (first ~600 chars only).
# More specific than _COMMON_EQUITY_RE: looks for the exact offering header phrase
# that appears on the prospectus supplement cover before any shelf ToC noise.
# Checked BEFORE the merger-proxy rule so common-stock ATM supplements exit early.
_COMMON_OFFERING_TITLE_RE = re.compile(
    r"\bshares\s+of\s+(?:class\s+[a-c]\s+)?common\s+stock\b"
    r"|\bcommon\s+stock\s+offering\b"
    r"|\bcommon\s+shares\s+offered\b"
    r"|\bat[- ]the[- ]market\s+offering\s+of\s+(?:class\s+[a-c]\s+)?common",
    re.IGNORECASE,
)

# Merger proxy / joint proxy supplement — LOW (not an issuance)
_MERGER_PROXY_RE = re.compile(
    r"joint\s+proxy\s+statement"
    r"|proxy\s+statement[/\s]*prospectus"
    r"|supplement.*to\s+the\s+.*proxy"
    r"|\bmerger\s+agreement\b"
    r"|\bscheme\s+of\s+arrangement\b",
    re.IGNORECASE,
)

# S-3 offering amount — extracted from the cover page of shelf registration statements.
# Matches "up to $X [million/billion]" and "maximum aggregate offering price" variants.
_OFFERING_AMOUNT_RE = re.compile(
    r"up\s+to\s+\$[\d,]+(?:\s*(?:billion|million))?"
    r"|maximum\s+aggregate\s+offering\s+(?:price|amount)[^$\n]{0,60}\$[\d,]+(?:\s*(?:billion|million))?"
    r"|\$[\d,]+(?:\s*(?:billion|million))?\s+(?:aggregate\s+)?(?:offering|issuance)",
    re.IGNORECASE,
)

# Shelf registration / debt program — LOW (not yet an active issuance)
_SHELF_PROGRAM_RE = re.compile(
    r"medium[- ]term\s+note\s+program"
    r"|global\s+medium[- ]term\s+note"
    r"|global\s+notes?\s+due\s+20\d\d"          # AT&T-style global notes
    r"|senior\s+notes?\s+due\s+20\d\d(?!.*nasdaq|.*nyse|.*listed)"
    r"|covered\s+bond",
    re.IGNORECASE,
)

# ---------------------------------------------------------------------------
# Content keyword rules for 8-K / 6-K event filings
# These fire when FMP returns no item numbers (Item 8.01 catch-all or 6-K form).
# All patterns are HIGH impact — they represent the most critical events for
# preferred / baby bond / ETD holders.
# ---------------------------------------------------------------------------

# Preferred dividend suspension / omission / deferral — HIGH
# Negative lookaheads prevent common false-positives:
#   - "deferred tax" (residual XBRL taxonomy text e.g. "PreferredStockDividendsDeferredTax")
#   - "certificate of designations" boilerplate that discusses historic dividend terms
#   - "risk factors" disclosures that describe hypothetical scenarios
_DIV_SUSPENSION_RE = re.compile(
    r"suspend(?:ed|ing|s)?\s+(?:its\s+)?(?:the\s+)?(?:preferred\s+)?dividend"
    r"|dividend[s]?\s+(?:on\s+(?:\w+\s+){0,6}preferred(?:\s+\w+){0,3}\s+)?\s*(?:suspend|omit)(?:ted|ting|s|ed|s)?"
    r"|dividend[s]?\s+(?:on\s+(?:\w+\s+){0,6}preferred(?:\s+\w+){0,3}\s+)?\s*(?:discontinu)"
    r"|dividend[s]?\s+(?:on\s+(?:\w+\s+){0,6}preferred(?:\s+\w+){0,3}\s+)?\s*defer(?!red\s+(?:tax|income))"
    r"|omit(?:ted|ting|s)?\s+(?:its\s+)?(?:the\s+)?(?:\w+\s+){0,2}(?:preferred\s+)?dividend"
    r"|defer(?:red|ring|s)?\s+(?:its\s+)?(?:the\s+)?(?:\w+\s+){0,2}(?:preferred\s+)?dividend(?!\s+(?:tax|income\s+tax))"
    r"|will\s+not\s+(?:declare(?:\s+or\s+pay)?|pay)\s+(?:a\s+)?(?:preferred\s+)?dividend"
    r"|no\s+(?:preferred\s+)?dividend\s+(?:will\s+be\s+)?(?:declared|paid)"
    r"|preferred\s+(?:\w+\s+){0,10}dividend\s+(?:\w+\s+){0,5}(?:suspend|omit)(?!\s+(?:tax|deferred\s+tax))"
    r"|preferred\s+(?:\w+\s+){0,10}dividend\s+(?:\w+\s+){0,5}defer(?!red\s+(?:tax|income))"
    r"|dividend\s+(?:\w+\s+){0,5}(?:suspend|omit)\s+(?:\w+\s+){0,5}preferred"
    r"|previously\s+declared.*dividend.*suspended",
    re.IGNORECASE,
)

# Preferred / baby bond redemption notice — HIGH
_REDEMPTION_SIMPLE_RE = re.compile(
    r"elect(?:ed|s)?\s+to\s+redeem\s+all\s+outstanding"
    r"|will\s+redeem\s+all\s+outstanding"
    r"|full\s+redemption\s+and\s+(?:mandatory\s+)?exchange"
    r"|notice\s+of\s+(?:full\s+)?redemption"
    r"|redemption\s+(?:date|price)\s+(?:of\s+(?:the\s+)?)?\$?25(?:\.\d+)?"
    r"|redemption\s+price\s+equal\s+to\s+(?:the\s+)?(?:liquidation|stated)"
    r"|redeem(?:ing|s)?\s+all\s+outstanding\s+shares",
    re.IGNORECASE,
)

# Preferred share conversion to common — HIGH
_PREFERRED_CONVERSION_SIMPLE_RE = re.compile(
    r"conversion\s+of\s+(?:its\s+)?(?:all\s+)?(?:the\s+)?(?:preferred|series\s+[a-z])"
    r"|each\s+share\s+of\s+.*preferred.*(?:convert|exchange[d]?)\s+(?:into|for|to)"
    r"|mandatory\s+conversion\s+of\s+preferred"
    r"|preferred.*(?:convert\w*|exchange[d]*)\s+(?:into|for|to)\s+.*common"
    r"|(?:ninth|eighth|seventh|sixth|fifth|fourth|third|second|first)\s+amendment.*certificate.*preferred"
    r"|amendment.*(?:to\s+provide|allowing)\s+(?:that\s+)?each\s+share\s+of\s+.*preferred",
    re.IGNORECASE,
)

# Voluntary / involuntary delisting of preferred / baby bond / ETD — HIGH
_DELISTING_RE = re.compile(
    r"delist(?:ing|ed|s)?\s+(?:\w+\s+){0,5}(?:preferred|series\s+[a-z]|notes?|bonds?)"
    r"|(?:preferred|series\s+[a-z]|notes?|bonds?)\s+(?:\w+\s+){0,5}delist"
    r"|withdraw(?:ing|al)?\s+(?:the\s+)?(?:preferred\s+)?(?:shares?\s+)?from\s+(?:the\s+)?(?:nyse|nasdaq|exchange)"
    r"|delist(?:ing)?\s+.*from\s+(?:the\s+)?(?:nyse|nasdaq|new\s+york\s+stock)"
    r"|intention\s+to\s+(?:voluntarily\s+)?delist"
    r"|voluntarily\s+delist",
    re.IGNORECASE,
)

# Tender offer for preferred stock (often below par — a distress/capital signal) — HIGH
# Cedar-style: "tender offer...Series C...purchase price...per share"
_TENDER_OFFER_PREFERRED_RE = re.compile(
    r"tender\s+offer\s+(?:\w+\s+){0,8}(?:preferred|series\s+[a-z]|depositary\s+share)"
    r"|(?:preferred|series\s+[a-z]|depositary\s+share)\s+(?:\w+\s+){0,8}tender\s+offer"
    r"|commence\s+a\s+tender\s+offer.*(?:preferred|series\s+[a-z])"
    r"|purchase\s+(?:up\s+to\s+)?(?:\w+\s+){0,6}(?:preferred|series\s+[a-z]).*(?:tender|offer)"
    r"|repurchase\s+program.*(?:preferred|series\s+[a-z])"
    r"|(?:preferred|series\s+[a-z]).*repurchase\s+program",
    re.IGNORECASE,
)

# Going-private merger or acquisition that affects preferred holders — HIGH
# Enstar-style: "Agreement and Plan of Merger...preferred...going private"
_GOING_PRIVATE_RE = re.compile(
    r"agreement\s+and\s+plan\s+of\s+merger"
    r"|going[- ]private\s+transaction"
    r"|take[- ]private\s+transaction"
    r"|merger\s+(?:agreement|consideration).*(?:preferred|series\s+[a-z])"
    r"|(?:preferred|series\s+[a-z]).*merger\s+(?:agreement|consideration)"
    r"|(?:wholly\s+owned\s+subsidiary|privatization).*(?:preferred|series\s+[a-z])",
    re.IGNORECASE,
)

# Major asset or subsidiary sale significantly affecting the issuer — MEDIUM
# Only fires on clearly large deals where the amount is stated as "X billion/million"
# We intentionally skip digit-only amounts (e.g. $4,400,000,000) to avoid
# false positives on minority stake purchases (e.g. "$17.17 per share").
_MAJOR_ASSET_SALE_RE = re.compile(
    r"agreed\s+to\s+(?:sell|divest)\s+(?:its\s+)?(?:\w+\s+){0,6}"
    r"(?:operations?|assets?|business|subsidiary|division|spectrum)"
    r".*?\$[\d,.]+\s*(?:billion|million)"
    r"|definitive\s+agreement.*(?:sell|divest).*\$[\d,.]+\s*(?:billion|million)"
    r"|\$[\d,.]+\s*billion.*(?:sell|sale|divest|acqui)",
    re.IGNORECASE | re.DOTALL,
)


def _classify_event_from_content(text: str) -> tuple[str, str, str] | None:
    """
    Apply event-detection rules to 8-K (Item 8.01) / 6-K filing content.
    Returns (impact_level, impact_category, reason) or None if not matched.
    Rules ordered from most critical to least.
    """
    if _DIV_SUSPENSION_RE.search(text):
        return (
            "high",
            "dividend_suspension",
            "Preferred dividend suspended, deferred, or omitted — direct income impact on preferred holders.",
        )
    if _REDEMPTION_SIMPLE_RE.search(text):
        return (
            "high",
            "redemption_notice",
            "Issuer announced redemption of preferred stock or listed notes — holders must reinvest at call price.",
        )
    if _PREFERRED_CONVERSION_SIMPLE_RE.search(text):
        return (
            "high",
            "preferred_conversion",
            "Preferred shares being converted to common stock — preferred holders lose income priority and fixed dividend.",
        )
    if _DELISTING_RE.search(text):
        return (
            "high",
            "preferred_delisting",
            "Preferred stock or listed notes being voluntarily delisted — severe liquidity impact for holders.",
        )
    if _TENDER_OFFER_PREFERRED_RE.search(text):
        return (
            "high",
            "tender_offer_preferred",
            "Tender offer for preferred stock — issuer buying back at a discount or via repurchase program.",
        )
    if _GOING_PRIVATE_RE.search(text):
        return (
            "high",
            "going_private_merger",
            "Company entering a going-private merger — preferred holders face forced redemption or conversion terms.",
        )
    # _MAJOR_ASSET_SALE_RE intentionally excluded — too many false positives
    # (minority stake purchases, share buybacks also use "billion" + "sell" language)
    return None


def _classify_424b_from_content(text: str) -> tuple[str, str, str] | None:
    """
    Apply deterministic keyword rules to fetched 424B filing text.

    Returns (impact_level, impact_category, reason) or None if ambiguous.

    Rule ordering is intentional and critical:
    1. Merger/proxy — always low, exit early
    2. Common equity — checked BEFORE preferred to handle shelf supplements
       that list all security types (common stock, preferred stock, warrants)
       in their table of contents.  If the opening section says "Voting Common
       Stock", that wins even if "Depositary Shares" appears 3000 chars later
       in a boilerplate ToC inherited from the base shelf prospectus.
    3. Preferred — restricted to first 1500 chars to avoid ToC false positives
    4. Listed / unlisted notes, shelf programs
    """
    # Dividend Reinvestment / Stock Purchase Plan — always low.
    # DRIPs are mechanical reinvestment vehicles: no new capital raise, trivial
    # share counts, and zero impact on preferred dividend coverage or redemption risk.
    if _DRIP_RE.search(text[:2000]):
        return (
            "low",
            "general",
            "Dividend Reinvestment / Stock Purchase Plan prospectus — mechanical "
            "reinvestment shares, no new capital raise, no impact on preferred holders.",
        )

    # Cover-page common stock check — fires only on the very first ~600 chars,
    # which is the offering title before any shelf ToC or boilerplate.
    # Catches "X shares of Common Stock" / ATM common supplements unambiguously.
    cover_section = text[:600]
    if _COMMON_OFFERING_TITLE_RE.search(cover_section):
        return (
            "medium",
            "common_equity_offering",
            "New common stock offering — dilution may affect book value and preferred dividend coverage.",
        )

    # Merger/proxy supplement — always low regardless of other content
    if _MERGER_PROXY_RE.search(text):
        return (
            "low",
            "merger_proxy",
            "Prospectus supplement to a merger proxy statement — not a new security issuance.",
        )

    # Common stock offering — check BEFORE preferred.
    # 424B7 resale supplements and ATM supplements for common stock will have
    # "common stock" in the title (first ~3000 chars), while shelf ToC sections
    # may mention "preferred stock" and "depositary shares" much later.
    # 3000 chars (up from 1500) accommodates iXBRL preambles that push the
    # offering title past the former window.
    title_section = text[:3000]
    if _COMMON_EQUITY_RE.search(title_section):
        return (
            "medium",
            "common_equity_offering",
            "New common stock offering — dilution may affect book value and preferred dividend coverage.",
        )

    # Preferred stock / depositary shares — high.
    # Scan the title section (first 3000 chars) to avoid matching "Preferred Stock"
    # mentioned in the Table of Contents or exhibit list of a base shelf prospectus.
    if _PREFERRED_RE.search(title_section):
        return (
            "high",
            "preferred_issuance",
            "New preferred stock or depositary share offering — directly relevant to preferred holders.",
        )

    # Listed notes (baby bonds / ETDs) — check before unlisted
    if _NOTES_DUE_RE.search(text) and _EXCHANGE_LISTED_RE.search(text):
        return (
            "high",
            "listed_notes",
            "New exchange-listed notes (baby bond / ETD) — directly tradeable by preferred stock investors.",
        )

    # Explicitly unlisted retail notes — low
    if _INTERNOTES_RE.search(text) or (
        _NOTES_DUE_RE.search(text) and not _EXCHANGE_LISTED_RE.search(text)
        and _SHELF_PROGRAM_RE.search(text)
    ):
        return (
            "low",
            "unlisted_notes",
            "Unlisted retail or institutional notes — not exchange-tradeable, low relevance to preferred traders.",
        )

    # Global notes / MTN programs without exchange listing — low
    if _SHELF_PROGRAM_RE.search(text):
        return (
            "low",
            "debt_program",
            "Global notes or MTN program filing — institutional debt, not preferred/ETD relevant.",
        )

    # Notes due with no exchange info — ambiguous, send to LLM
    if _NOTES_DUE_RE.search(text):
        return None  # LLM needed to determine if listed or not

    return None  # Truly ambiguous — LLM needed


# ---------------------------------------------------------------------------
# SEC content fetcher
# ---------------------------------------------------------------------------

_SEC_FETCH_HEADERS = {
    "User-Agent": "PreferredStockTrader/1.0 research@psttrader.com",
    "Accept": "text/html,application/xhtml+xml",
}
_SEC_FETCH_BYTES = 50000  # 50KB — enough for 8-K/6-K body text beyond XBRL preamble
_SEC_FETCH_TIMEOUT = 8.0  # seconds — increased to handle larger fetches

# Matches primary document hrefs inside EDGAR filing index pages.
# EDGAR stores documents at /Archives/edgar/data/{CIK}/{accession_nodash}/{filename}.htm
# The index file itself uses the dashed accession as its filename (ends in -index.htm),
# which we skip so we always land on the actual filing document.
_EDGAR_PRIMARY_DOC_RE = re.compile(
    r'href="(/Archives/edgar/data/\d+/\d+/[^"#]+\.htm)"',
    re.IGNORECASE,
)


def _extract_primary_doc_url(index_html: str) -> str | None:
    """
    Parse an EDGAR filing index page and return the URL of the primary document.

    EDGAR index pages list documents in a table; the first .htm link that is NOT
    the index file itself is the main filing document.
    """
    for m in _EDGAR_PRIMARY_DOC_RE.finditer(index_html):
        path = m.group(1)
        if not path.endswith("-index.htm"):
            return "https://www.sec.gov" + path
    return None


async def _fetch_filing_text(url: str) -> str:
    """
    Fetch the first 50KB of an SEC filing and return cleaned plain text.

    Two-step for EDGAR RSS-sourced filings:
      1. Fetch the URL as given.  If the response is an EDGAR filing index page
         (RSS feeds give us .../ACCESSION-index.htm instead of the document itself),
         parse the primary document URL from the index HTML and fetch that instead.
      2. Strip HTML/XBRL markup, remove the iXBRL preamble using form-specific
         anchor phrases, and return up to 10 000 chars of human-readable text.

    Returns empty string on any error — caller falls back gracefully.
    """
    if not url or not url.startswith("http"):
        return ""
    try:
        async with httpx.AsyncClient(
            timeout=_SEC_FETCH_TIMEOUT,
            follow_redirects=True,
            headers=_SEC_FETCH_HEADERS,
        ) as client:
            resp = await client.get(
                url,
                headers={**_SEC_FETCH_HEADERS, "Range": f"bytes=0-{_SEC_FETCH_BYTES}"},
            )
            if resp.status_code not in (200, 206):
                logger.debug("_fetch_filing_text: HTTP %s for %s", resp.status_code, url)
                return ""
            html = resp.text

            # EDGAR RSS feeds store the filing index page URL, not the document URL.
            # Detect index pages (URL heuristic + content check) and transparently
            # swap to the actual filing document so content rules and the LLM receive
            # real filing text rather than the EDGAR document-listing table.
            is_index = url.endswith("-index.htm") or "EDGAR Filing Documents" in html
            if is_index:
                primary_url = _extract_primary_doc_url(html)
                if primary_url:
                    logger.debug(
                        "_fetch_filing_text: index page detected at %s — "
                        "fetching primary document %s",
                        url, primary_url,
                    )
                    try:
                        resp2 = await client.get(
                            primary_url,
                            headers={**_SEC_FETCH_HEADERS, "Range": f"bytes=0-{_SEC_FETCH_BYTES}"},
                        )
                        if resp2.status_code in (200, 206):
                            html = resp2.text
                        else:
                            logger.debug(
                                "_fetch_filing_text: primary doc HTTP %s for %s",
                                resp2.status_code, primary_url,
                            )
                    except Exception as exc2:
                        logger.debug(
                            "_fetch_filing_text: primary doc fetch error %s: %s",
                            primary_url, exc2,
                        )
                        # Fall through: use index page content (degraded but not fatal)

    except Exception as exc:
        logger.debug("_fetch_filing_text: fetch error for %s: %s", url, exc)
        return ""

    # Strip HTML/XML tags
    text = re.sub(r"<[^>]+>", " ", html)
    # Decode common HTML entities (including &#160; non-breaking spaces from iXBRL)
    text = re.sub(r"&#160;|&nbsp;", " ", text)
    text = re.sub(r"&#\d+;", " ", text)
    text = re.sub(r"&[a-z]{2,6};", " ", text)
    text = re.sub(r"\s+", " ", text).strip()

    # --- XBRL preamble removal ---
    # Inline XBRL filings (post-2020) have 3-15KB of taxonomy/namespace metadata
    # before the human-readable text.  The metadata contains concatenated taxonomy
    # identifiers like "PreferredStockDividendsDeferredTaxAsset" which can false-match
    # dividend/suspension regexes.  Skip everything before the first occurrence of a
    # standard SEC form header phrase to drop all XBRL preamble.
    _HUMAN_TEXT_ANCHORS = [
        # 8-K / 6-K / 10-K / annual reports
        "UNITED STATES",
        "CURRENT REPORT",
        "FORM 8-K",
        "FORM 6-K",
        "FORM 10-K",
        "FORM 10-Q",
        "SECURITIES AND EXCHANGE COMMISSION",
        "PRESS RELEASE",
        # 424B* prospectus supplements
        "PROSPECTUS SUPPLEMENT",
        "SUBJECT TO COMPLETION",
        "DIVIDEND REINVESTMENT",        # DRIP prospectuses
        "FILED PURSUANT TO RULE 424",   # alternate 424B header
        # S-3 / S-1 registration statements
        "FORM S-3",
        "REGISTRATION STATEMENT",
        # 20-F foreign annual reports
        "FORM 20-F",
        "ANNUAL REPORT ON FORM 20-F",
        # fallback for filings without a formal header
        "Item 1.",
    ]
    anchor_pos = len(text)
    for anchor in _HUMAN_TEXT_ANCHORS:
        pos = text.find(anchor)
        if pos != -1 and pos < anchor_pos:
            anchor_pos = pos
    if anchor_pos < len(text) - 200:
        text = text[anchor_pos:]

    # Strip residual XBRL namespace prefixes that survive tag stripping
    # (e.g., "us-gaap:", "mstr:", "dei:" left as orphaned text tokens)
    text = re.sub(r"\b[a-z]{2,10}:[A-Z][A-Za-z]+\b", " ", text)

    return text[:10000]


# ---------------------------------------------------------------------------
# 8-K item map and helpers (unchanged)
# ---------------------------------------------------------------------------

_8K_ITEM_RULES: dict[str, tuple[str, str]] = {
    "1.01": ("low",    "material_agreement_entry"),
    "1.02": ("high",   "material_agreement_termination"),
    "1.03": ("high",   "bankruptcy_receivership"),
    "2.02": ("medium", "earnings_coverage"),   # Results of Operations / earnings release
    "2.04": ("high",   "default_triggering_event"),
    "3.01": ("high",   "delisting_notice"),
    "3.02": ("low",    "unregistered_equity_sale"),
    "3.03": ("high",   "rights_modification"),
    "4.01": ("medium", "auditor_change"),
    "4.02": ("high",   "financial_restatement"),
    "5.01": ("high",   "change_in_control"),
    "5.02": ("low",    "management_departure"),
    "5.03": ("medium", "articles_amendment"),
    "5.04": ("medium", "bylaws_amendment"),
    "5.07": ("medium", "shareholder_vote"),
    "7.01": ("low",    "regulation_fd"),
    "8.01": (None,     "other_events"),
    "9.01": ("low",    "financial_statements"),
}
_LLM_CANDIDATE_ITEMS = {"1.02", "1.03", "2.04", "3.01", "3.03", "4.02", "5.01"}
_ITEM_RE = re.compile(r"\b(?:item[s]?\s*)(\d+\.\d+)", re.IGNORECASE)

# Keywords in an earnings 8-K (Item 2.02) body that indicate direct relevance
# to preferred / baby bond / ETD holders. Any match upgrades medium -> high.
_EARNINGS_PREFERRED_SIGNAL_RE = re.compile(
    r"dividend\s+coverage"
    r"|fixed[- ]charge\s+coverage"
    r"|interest\s+coverage\s+ratio"
    r"|net\s+(?:investment\s+income|interest\s+(?:income|margin))"
    r"|net\s+asset\s+value\b"
    r"|\bnav\s+per\s+(?:share|unit)"
    r"|payout\s+ratio"
    r"|preferred\s+dividend"
    r"|distribution\s+(?:per\s+share|coverage|rate)"
    r"|fixed\s+charge\s+(?:coverage|ratio)"
    r"|eps\s+(?:miss|beat|below|above|exceeded|fell\s+short)"
    r"|earnings\s+(?:miss|beat|below\s+expectations|exceeded)"
    r"|net\s+loss\s+(?:per\s+share|attributable)"
    r"|(?:below|above)\s+(?:analyst|consensus)\s+(?:estimate|expectation)",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Result dataclass
# ---------------------------------------------------------------------------

@dataclass
class SecFilingClassificationResult:
    impact_level: str
    impact_category: str
    impact_reason: str
    classified_by: str
    affected_tickers: list[str]
    expected_price_move: str
    matched_8k_items: list[str]
    keyword_score: int
    matched_categories: list[str]
    llm_used: bool
    # Enhanced summary fields (plan: enhanced_llm_summaries)
    filing_content: str = ""        # fetched text (populated for high/medium; empty otherwise)
    ai_summary: str = ""
    trader_action: str = ""
    common_price_impact: str = ""
    preferred_price_impact: str = ""


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _extract_8k_items(description: str) -> list[str]:
    return list(dict.fromkeys(_ITEM_RE.findall(description)))


def _rule_classify_8k(items: list[str]) -> tuple[str, str] | None:
    priority = {"high": 3, "medium": 2, "low": 1}
    best: tuple[str, str] | None = None
    best_score = 0
    for item in items:
        rule = _8K_ITEM_RULES.get(item)
        if rule and rule[0] is not None:
            score = priority.get(rule[0], 0)
            if score > best_score:
                best_score = score
                best = (rule[0], rule[1])
    return best


def _generate_rule_reason(form_type: str, items: list[str], level: str, category: str) -> str:
    descriptions: dict[str, str] = {
        "material_agreement_termination": "termination of a material agreement may affect debt service or preferred dividend coverage",
        "bankruptcy_receivership":         "bankruptcy or receivership filing is a critical credit event for preferred holders",
        "default_triggering_event":        "a default triggering event directly threatens preferred dividend and principal safety",
        "delisting_notice":                "delisting notice may impair liquidity and market access for preferred securities",
        "rights_modification":             "material modification to shareholder rights directly impacts preferred stockholder protections",
        "financial_restatement":           "financial restatement raises concerns about earnings reliability and dividend coverage",
        "change_in_control":               "change in control may trigger preferred redemption rights or covenant changes",
        "management_departure":            "key management departure at a financial issuer may affect preferred dividend policy",
        "articles_amendment":              "articles amendment may alter preferred stock rights or terms",
        "bylaws_amendment":                "bylaws amendment may affect shareholder rights and preferred stock governance",
        "auditor_change":                  "auditor change warrants monitoring for financial reporting concerns",
        "earnings_coverage":               "quarterly or annual earnings release — review for dividend coverage, NAV, and net investment income",
        "new_issuance":                    "new preferred stock or baby bond offering that may affect existing holder dilution",
        "other_events":                    "other material events disclosed under Item 8.01 of Form 8-K",
        "financial_statements":            "routine financial statement attachment",
        "material_agreement_entry":        "entry into a new material agreement",
        "unregistered_equity_sale":        "unregistered equity sale, typically low preferred impact",
        "regulation_fd":                   "Regulation FD disclosure",
        "shareholder_vote":                "results of a shareholder vote",
    }
    item_str = ", ".join(f"Item {i}" for i in items) if items else form_type
    desc = descriptions.get(category, f"{category} disclosure")
    return f"8-K {item_str}: {desc}."


def _provider() -> str:
    return settings.llm_provider.lower()


async def _llm_confirm_high_impact(
    *,
    symbol: str,
    company: str,
    form_type: str,
    filing_date: str,
    filing_content: str,
    proposed_category: str,
    proposed_level: str,
    proposed_reason: str,
    market_context: str | None,
) -> tuple[str, str, str, bool]:
    """
    Run an LLM confirmation call for a high-impact content_rule match.

    Returns (level, category, reason, llm_used).  If the LLM disagrees with the
    proposed classification, the LLM result is returned instead.  On any LLM error
    the rule result is returned as-is (conservative fallback — we never silently
    downgrade a valid detection, we only upgrade a likely false positive).
    """
    try:
        llm = await classify_sec_filing(
            company=company,
            form_type=form_type,
            filing_date=filing_date,
            description=f"Proposed classification: {proposed_category} ({proposed_level}). Confirm or correct.",
            filing_content=filing_content,
            market_context=market_context,
            hint_category=proposed_category,
        )
        if llm.impact_category != proposed_category and llm.impact_level != proposed_level:
            logger.info(
                "_llm_confirm: %s rule=%s/%s LLM disagrees => %s/%s",
                symbol, proposed_level, proposed_category, llm.impact_level, llm.impact_category,
            )
            return llm.impact_level, llm.impact_category, llm.reason or proposed_reason, True
        # LLM confirms — use LLM's enriched summary but keep rule category/level
        return proposed_level, proposed_category, llm.reason or proposed_reason, True
    except Exception as exc:
        logger.warning("_llm_confirm: LLM confirmation failed for %s, keeping rule result: %s", symbol, exc)
        return proposed_level, proposed_category, proposed_reason, False


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def classify_filing(
    *,
    symbol: str,
    company: str,
    form_type: str,
    filing_date: str,
    description: str | None,
    filing_url: str | None = None,
    cik: str | None = None,
    use_llm: bool = True,
    market_context: str | None = None,
) -> SecFilingClassificationResult:
    """
    Classify a single SEC filing.

    Pipeline for 424B* forms:
      1. Big-bank MTN blocklist  -> rule low, no HTTP, no LLM
      2. Fetch first 800 chars  -> 1 SEC HTTP request
      3. Content keyword rules  -> covers ~85% deterministically
      4. LLM with content       -> only for ambiguous cases

    For 8-K: item-number rule map + optional LLM for high-impact items.
    For 10-K/10-Q: keyword scan on description only (no fetch, no LLM).
    """
    form = (form_type or "").strip().upper()
    desc = (description or "").strip()

    # -------- 8-K --------------------------------------------------------
    if form == "8-K":
        items = _extract_8k_items(desc)
        rule_result = _rule_classify_8k(items)
        has_8_01 = "8.01" in items

        if rule_result:
            level, category = rule_result

            # Item 2.02: earnings release — fetch content to check for preferred-specific
            # signals (dividend coverage, NAV, net investment income, etc.)
            # No keyword hit → medium; hit → high. Zero LLM cost either way.
            if "2.02" in items and filing_url:
                content_text_202 = await _fetch_filing_text(filing_url)
                if content_text_202 and _EARNINGS_PREFERRED_SIGNAL_RE.search(content_text_202):
                    return SecFilingClassificationResult(
                        impact_level="high",
                        impact_category="earnings_coverage",
                        impact_reason=(
                            "Earnings release (Item 2.02) contains preferred-relevant signals "
                            "(dividend coverage, NAV, net investment income, or EPS impact) — "
                            "review for preferred/ETD dividend safety."
                        ),
                        classified_by="8k_rule+content_rule",
                        affected_tickers=[],
                        expected_price_move="unknown",
                        matched_8k_items=items,
                        keyword_score=0,
                        matched_categories=[],
                        llm_used=False,
                    )
                # No preferred signals found — return medium as-is
                return SecFilingClassificationResult(
                    impact_level="medium",
                    impact_category="earnings_coverage",
                    impact_reason=(
                        "Earnings release (Item 2.02) — quarterly or annual results "
                        "for a tracked issuer; review for dividend coverage data."
                    ),
                    classified_by="8k_rule",
                    affected_tickers=[],
                    expected_price_move="unknown",
                    matched_8k_items=items,
                    keyword_score=0,
                    matched_categories=[],
                    llm_used=False,
                )

            # For Item 3.03 (rights modification), fetch content to check for preferred conversion
            # which is a more specific and actionable category
            if "3.03" in items and filing_url:
                content_text_33 = await _fetch_filing_text(filing_url)
                if content_text_33 and _PREFERRED_CONVERSION_SIMPLE_RE.search(content_text_33):
                    category = "preferred_conversion"
                    reason = "Preferred shares being converted to common stock via amendment to certificate of designations — preferred holders lose income priority."
                    return SecFilingClassificationResult(
                        impact_level=level,
                        impact_category=category,
                        impact_reason=reason,
                        classified_by="8k_rule+content_rule",
                        affected_tickers=[],
                        expected_price_move="-10-25%",
                        matched_8k_items=items,
                        keyword_score=0,
                        matched_categories=[],
                        llm_used=False,
                    )
            # Content escalation for low/medium items (e.g. Item 7.01 Regulation FD,
            # Item 9.01, Item 1.01).  Companies occasionally bury dividend suspensions,
            # redemption notices, or other high-impact events inside a 7.01 press-release
            # attachment (AHT Jan 2026 is the canonical example).  Fetch the filing and
            # run event detection; if a high-impact pattern fires, override the rule result.
            # Zero LLM cost — pure regex.  No-op for the ~90%+ of filings that contain no
            # event language (the rule result is returned unchanged).
            if level in ("low", "medium") and filing_url:
                content_text_escalation = await _fetch_filing_text(filing_url)
                if content_text_escalation:
                    event_rule = _classify_event_from_content(content_text_escalation)
                    if event_rule:
                        e_level, e_category, e_reason = event_rule
                        logger.debug(
                            "classify_filing: %s 8-K item rule=%s/%s escalated to %s/%s via content_rule",
                            symbol, level, category, e_level, e_category,
                        )
                        # LLM confirmation for high-impact content escalations to prevent false positives
                        llm_confirmed = False
                        llm_result = None
                        if e_level == "high" and use_llm:
                            e_level, e_category, e_reason, llm_confirmed = await _llm_confirm_high_impact(
                                symbol=symbol,
                                company=company,
                                form_type=f"8-K {', '.join('Item ' + i for i in items)}",
                                filing_date=filing_date,
                                filing_content=content_text_escalation,
                                proposed_category=e_category,
                                proposed_level=e_level,
                                proposed_reason=e_reason,
                                market_context=market_context,
                            )
                            if llm_confirmed:
                                try:
                                    llm_result = await classify_sec_filing(
                                        company=company,
                                        form_type=f"8-K {', '.join('Item ' + i for i in items)}",
                                        filing_date=filing_date,
                                        description=e_reason,
                                        filing_content=content_text_escalation,
                                        market_context=market_context,
                                    )
                                except Exception:
                                    llm_result = None
                        return SecFilingClassificationResult(
                            impact_level=e_level,
                            impact_category=e_category,
                            impact_reason=e_reason,
                            classified_by=f"8k_rule+content_escalation+llm_{_provider()}" if llm_confirmed else "8k_rule+content_escalation",
                            affected_tickers=llm_result.affected_tickers if llm_result else [],
                            expected_price_move=llm_result.expected_price_move if llm_result else "-5-15%",
                            matched_8k_items=items,
                            keyword_score=0,
                            matched_categories=[],
                            llm_used=llm_confirmed,
                            filing_content=content_text_escalation if e_level in ("high", "medium") else "",
                            ai_summary=llm_result.ai_summary if llm_result else "",
                            trader_action=llm_result.trader_action if llm_result else "",
                            common_price_impact=llm_result.common_price_impact if llm_result else "",
                            preferred_price_impact=llm_result.preferred_price_impact if llm_result else "",
                        )

            if use_llm and any(i in _LLM_CANDIDATE_ITEMS for i in items):
                # Fetch content if we don't have it yet (may have been fetched above for 2.02/3.03)
                _llm_content = await _fetch_filing_text(filing_url or "") if filing_url else ""
                try:
                    llm = await classify_sec_filing(
                        company=company,
                        form_type=f"8-K {', '.join('Item ' + i for i in items)}",
                        filing_date=filing_date,
                        description=desc,
                        filing_content=_llm_content,
                        market_context=market_context,
                    )
                    return SecFilingClassificationResult(
                        impact_level=level,
                        impact_category=category,
                        impact_reason=llm.reason or _generate_rule_reason(form, items, level, category),
                        classified_by=f"8k_rule+llm_{_provider()}",
                        affected_tickers=llm.affected_tickers,
                        expected_price_move=llm.expected_price_move,
                        matched_8k_items=items,
                        keyword_score=0,
                        matched_categories=[],
                        llm_used=True,
                        filing_content=_llm_content if level in ("high", "medium") else "",
                        ai_summary=llm.ai_summary,
                        trader_action=llm.trader_action,
                        common_price_impact=llm.common_price_impact,
                        preferred_price_impact=llm.preferred_price_impact,
                    )
                except Exception as exc:
                    logger.warning("SEC filing LLM classify failed for %s: %s", symbol, exc)
            return SecFilingClassificationResult(
                impact_level=level,
                impact_category=category,
                impact_reason=_generate_rule_reason(form, items, level, category),
                classified_by="8k_rule",
                affected_tickers=[],
                expected_price_move="unknown",
                matched_8k_items=items,
                keyword_score=0,
                matched_categories=[],
                llm_used=False,
            )

        # Only 8.01 or no known items: fetch content and apply event rules, then LLM
        content_text = await _fetch_filing_text(filing_url or "")
        scan_text = content_text or desc
        kw = prefilter_article(headline=company + " " + form_type, summary=scan_text)

        # Step 1: apply high-impact event detection on content (highest priority)
        if scan_text:
            event_rule = _classify_event_from_content(scan_text)
            if event_rule:
                level, category, reason = event_rule
                logger.debug(
                    "classify_filing: %s 8-K Item 8.01 -> %s/%s via event_rule",
                    symbol, level, category,
                )
                # LLM confirmation for high-impact rule matches to eliminate false positives
                llm_confirmed = False
                llm_result = None
                if level == "high" and use_llm:
                    level, category, reason, llm_confirmed = await _llm_confirm_high_impact(
                        symbol=symbol,
                        company=company,
                        form_type=form_type,
                        filing_date=filing_date,
                        filing_content=scan_text,
                        proposed_category=category,
                        proposed_level=level,
                        proposed_reason=reason,
                        market_context=market_context,
                    )
                    if llm_confirmed:
                        try:
                            llm_result = await classify_sec_filing(
                                company=company,
                                form_type=form_type,
                                filing_date=filing_date,
                                description=reason,
                                filing_content=scan_text,
                                market_context=market_context,
                            )
                        except Exception:
                            llm_result = None
                return SecFilingClassificationResult(
                    impact_level=level,
                    impact_category=category,
                    impact_reason=reason,
                    classified_by=f"content_rule+llm_{_provider()}" if llm_confirmed else "content_rule",
                    affected_tickers=llm_result.affected_tickers if llm_result else [],
                    expected_price_move=llm_result.expected_price_move if llm_result else ("-5-15%" if level == "high" else "unknown"),
                    matched_8k_items=items,
                    keyword_score=kw["keyword_score"],
                    matched_categories=kw["matched_categories"],
                    llm_used=llm_confirmed,
                    filing_content=scan_text if level in ("high", "medium") else "",
                    ai_summary=llm_result.ai_summary if llm_result else "",
                    trader_action=llm_result.trader_action if llm_result else "",
                    common_price_impact=llm_result.common_price_impact if llm_result else "",
                    preferred_price_impact=llm_result.preferred_price_impact if llm_result else "",
                )

        # Step 2: try to extract item numbers from fetched content
        # (FMP passes empty description, but the filing HTML contains Item X.XX headings)
        # Only use this as a tiebreaker when event detection found nothing.
        if content_text and not items:
            content_items = _extract_8k_items(content_text)
            if content_items:
                content_rule_result = _rule_classify_8k(content_items)
                if content_rule_result:
                    c_level, c_category = content_rule_result

                    # Item 2.02 found via content: apply the same earnings signal upgrade
                    if "2.02" in content_items:
                        if _EARNINGS_PREFERRED_SIGNAL_RE.search(content_text):
                            return SecFilingClassificationResult(
                                impact_level="high",
                                impact_category="earnings_coverage",
                                impact_reason=(
                                    "Earnings release (Item 2.02) contains preferred-relevant signals "
                                    "(dividend coverage, NAV, net investment income, or EPS impact) — "
                                    "review for preferred/ETD dividend safety."
                                ),
                                classified_by="content_item_rule",
                                affected_tickers=[],
                                expected_price_move="unknown",
                                matched_8k_items=content_items,
                                keyword_score=kw["keyword_score"],
                                matched_categories=kw["matched_categories"],
                                llm_used=False,
                            )
                        return SecFilingClassificationResult(
                            impact_level="medium",
                            impact_category="earnings_coverage",
                            impact_reason=(
                                "Earnings release (Item 2.02) — quarterly or annual results "
                                "for a tracked issuer; review for dividend coverage data."
                            ),
                            classified_by="content_item_rule",
                            affected_tickers=[],
                            expected_price_move="unknown",
                            matched_8k_items=content_items,
                            keyword_score=kw["keyword_score"],
                            matched_categories=kw["matched_categories"],
                            llm_used=False,
                        )

                    return SecFilingClassificationResult(
                        impact_level=c_level,
                        impact_category=c_category,
                        impact_reason=_generate_rule_reason(form, content_items, c_level, c_category),
                        classified_by="content_item_rule",
                        affected_tickers=[],
                        expected_price_move="neutral" if c_level == "low" else "unknown",
                        matched_8k_items=content_items,
                        keyword_score=kw["keyword_score"],
                        matched_categories=kw["matched_categories"],
                        llm_used=False,
                    )
        if kw["keyword_score"] >= LLM_THRESHOLD and use_llm:
            try:
                llm = await classify_sec_filing(
                    company=company,
                    form_type=form_type,
                    filing_date=filing_date,
                    description=scan_text,
                    filing_content=content_text,
                    market_context=market_context,
                )
                return SecFilingClassificationResult(
                    impact_level=llm.impact_level,
                    impact_category=llm.impact_category,
                    impact_reason=llm.reason,
                    classified_by=f"content+llm_{_provider()}",
                    affected_tickers=llm.affected_tickers,
                    expected_price_move=llm.expected_price_move,
                    matched_8k_items=items,
                    keyword_score=kw["keyword_score"],
                    matched_categories=kw["matched_categories"],
                    llm_used=True,
                    filing_content=content_text if llm.impact_level in ("high", "medium") else "",
                    ai_summary=llm.ai_summary,
                    trader_action=llm.trader_action,
                    common_price_impact=llm.common_price_impact,
                    preferred_price_impact=llm.preferred_price_impact,
                )
            except Exception as exc:
                logger.warning("8-K Item 8.01 LLM classify failed for %s: %s", symbol, exc)

        level_fallback = "medium" if has_8_01 else "low"
        return SecFilingClassificationResult(
            impact_level=level_fallback,
            impact_category="other_events" if has_8_01 else "general",
            impact_reason=_generate_rule_reason(form, items, level_fallback, "other_events" if has_8_01 else "general"),
            classified_by="keyword_only",
            affected_tickers=[],
            expected_price_move="unknown",
            matched_8k_items=items,
            keyword_score=kw["keyword_score"],
            matched_categories=kw["matched_categories"],
            llm_used=False,
        )

    # -------- 424B* (prospectus supplements) --------------------------------
    if form in ("424B5", "424B2", "424B3", "424B4", "424B7", "424B8"):
        kw = prefilter_article(headline=f"{company} {form_type}", summary=desc)

        # 424B8 is exclusively used for pricing supplements to structured note programs
        # (futures-linked, commodity-linked, equity-linked notes). Never preferred/ETD.
        if form == "424B8":
            return SecFilingClassificationResult(
                impact_level="low",
                impact_category="structured_note",
                impact_reason=(
                    "424B8 pricing supplement — structured or futures-linked note, "
                    "not a preferred stock or baby bond offering."
                ),
                classified_by="rule",
                affected_tickers=[],
                expected_price_move="neutral",
                matched_8k_items=[],
                keyword_score=kw["keyword_score"],
                matched_categories=kw["matched_categories"],
                llm_used=False,
            )

        # Step 1: big-bank MTN blocklist — applies to ALL 424B* variants.
        # JPM, BAC, WFC, GS, C, MS etc. use 424B2/B3/B5/B7 interchangeably for
        # structured note programs.  If the CIK is on the blocklist, block it
        # regardless of the exact sub-form.
        if _is_big_bank_mtn(cik, filing_url):
            return SecFilingClassificationResult(
                impact_level="low",
                impact_category="structured_note",
                impact_reason=(
                    "424B2 from a known structured-note program (MTN) — "
                    "not a preferred stock or baby bond offering."
                ),
                classified_by="rule",
                affected_tickers=[],
                expected_price_move="neutral",
                matched_8k_items=[],
                keyword_score=kw["keyword_score"],
                matched_categories=kw["matched_categories"],
                llm_used=False,
            )

        # Step 2: fetch first 800 chars of filing
        content_text = await _fetch_filing_text(filing_url or "")

        # Step 3: apply content keyword rules
        if content_text:
            rule = _classify_424b_from_content(content_text)
            if rule is not None:
                level, category, reason = rule
                logger.debug(
                    "classify_filing: %s %s -> %s/%s via content_rule",
                    symbol, form, level, category,
                )
                return SecFilingClassificationResult(
                    impact_level=level,
                    impact_category=category,
                    impact_reason=reason,
                    classified_by="content_rule",
                    affected_tickers=[],
                    expected_price_move="unknown",
                    matched_8k_items=[],
                    keyword_score=kw["keyword_score"],
                    matched_categories=kw["matched_categories"],
                    llm_used=False,
                )

        # Step 4: ambiguous — send to LLM with extracted content as description
        if use_llm:
            try:
                llm = await classify_sec_filing(
                    company=company,
                    form_type=form_type,
                    filing_date=filing_date,
                    description=content_text if content_text else desc,
                    filing_content=content_text,
                    market_context=market_context,
                )
                return SecFilingClassificationResult(
                    impact_level=llm.impact_level,
                    impact_category=llm.impact_category,
                    impact_reason=llm.reason,
                    classified_by=f"content+llm_{_provider()}",
                    affected_tickers=llm.affected_tickers,
                    expected_price_move=llm.expected_price_move,
                    matched_8k_items=[],
                    keyword_score=kw["keyword_score"],
                    matched_categories=kw["matched_categories"],
                    llm_used=True,
                    filing_content=content_text if llm.impact_level in ("high", "medium") else "",
                    ai_summary=llm.ai_summary,
                    trader_action=llm.trader_action,
                    common_price_impact=llm.common_price_impact,
                    preferred_price_impact=llm.preferred_price_impact,
                )
            except Exception as exc:
                logger.warning("424B content+LLM classify failed for %s: %s", symbol, exc)

        # Fallback: no content, no LLM
        return SecFilingClassificationResult(
            impact_level="medium",
            impact_category="new_issuance",
            impact_reason=f"Prospectus supplement ({form}) — may be a new preferred, baby bond, or equity offering.",
            classified_by="rule",
            affected_tickers=[],
            expected_price_move="unknown",
            matched_8k_items=[],
            keyword_score=kw["keyword_score"],
            matched_categories=kw["matched_categories"],
            llm_used=False,
        )

    # -------- 6-K (foreign private issuer events — fetch + event rules) ----
    # 6-K is used by foreign companies for significant events, including
    # preferred redemptions (Argo blockchain), delistings (PartnerRe), etc.
    if form in ("6-K", "20-F"):
        content_text = await _fetch_filing_text(filing_url or "")
        if content_text:
            event_rule = _classify_event_from_content(content_text)
            if event_rule:
                level, category, reason = event_rule
                # LLM confirmation for high-impact 6-K/20-F content matches
                llm_confirmed = False
                llm_result = None
                if level == "high" and use_llm:
                    level, category, reason, llm_confirmed = await _llm_confirm_high_impact(
                        symbol=symbol,
                        company=company,
                        form_type=form_type,
                        filing_date=filing_date,
                        filing_content=content_text,
                        proposed_category=category,
                        proposed_level=level,
                        proposed_reason=reason,
                        market_context=market_context,
                    )
                    if llm_confirmed:
                        try:
                            llm_result = await classify_sec_filing(
                                company=company,
                                form_type=form_type,
                                filing_date=filing_date,
                                description=reason,
                                filing_content=content_text,
                                market_context=market_context,
                            )
                        except Exception:
                            llm_result = None
                return SecFilingClassificationResult(
                    impact_level=level,
                    impact_category=category,
                    impact_reason=reason,
                    classified_by=f"content_rule+llm_{_provider()}" if llm_confirmed else "content_rule",
                    affected_tickers=llm_result.affected_tickers if llm_result else [],
                    expected_price_move=llm_result.expected_price_move if llm_result else ("-5-15%" if level == "high" else "unknown"),
                    matched_8k_items=[],
                    keyword_score=0,
                    matched_categories=[],
                    llm_used=llm_confirmed,
                    filing_content=content_text if level in ("high", "medium") else "",
                    ai_summary=llm_result.ai_summary if llm_result else "",
                    trader_action=llm_result.trader_action if llm_result else "",
                    common_price_impact=llm_result.common_price_impact if llm_result else "",
                    preferred_price_impact=llm_result.preferred_price_impact if llm_result else "",
                )
        # No event found in 6-K — low by default
        return SecFilingClassificationResult(
            impact_level="low",
            impact_category="general",
            impact_reason=f"Routine {form} filing with no preferred-specific event detected.",
            classified_by="content_rule",
            affected_tickers=[],
            expected_price_move="neutral",
            matched_8k_items=[],
            keyword_score=0,
            matched_categories=[],
            llm_used=False,
        )

    # -------- S-3 / S-3A / S-3ASR (shelf registration statements) ----------
    # Shelf registrations for preferred-stock issuers are actionable signals:
    # they precede 424B5 prospectus supplements and often cover preferred stock,
    # baby bonds, or common stock.  We fetch the cover page to extract the
    # maximum aggregate offering amount and check for preferred/note language.
    if form in ("S-3", "S-3/A", "S-3ASR"):
        content_text = await _fetch_filing_text(filing_url or "")
        kw = prefilter_article(headline=f"{company} {form_type}", summary=desc)

        # Extract "up to $X [million/billion]" from the cover page
        amount_match = _OFFERING_AMOUNT_RE.search(content_text[:3000]) if content_text else None
        amount_clause = f" — {amount_match.group(0).strip()}" if amount_match else ""

        # Check whether the shelf explicitly covers preferred stock or listed notes
        covers_preferred = bool(
            content_text and (
                _PREFERRED_RE.search(content_text[:3000])
                or (_NOTES_DUE_RE.search(content_text) and _EXCHANGE_LISTED_RE.search(content_text))
            )
        )

        if covers_preferred:
            return SecFilingClassificationResult(
                impact_level="medium",
                impact_category="capital_action",
                impact_reason=(
                    f"Shelf registration (S-3){amount_clause} — covers preferred stock or "
                    f"exchange-listed notes; watch for 424B5 prospectus supplements."
                ),
                classified_by="content_rule",
                affected_tickers=[],
                expected_price_move="unknown",
                matched_8k_items=[],
                keyword_score=kw["keyword_score"],
                matched_categories=kw["matched_categories"],
                llm_used=False,
            )

        if kw["keyword_score"] >= LLM_THRESHOLD:
            return SecFilingClassificationResult(
                impact_level="medium",
                impact_category="capital_action",
                impact_reason=(
                    f"S-3 shelf registration{amount_clause} with preferred-relevant keywords: "
                    f"{', '.join(kw['matched_categories'])}."
                ),
                classified_by="keyword_only",
                affected_tickers=[],
                expected_price_move="unknown",
                matched_8k_items=[],
                keyword_score=kw["keyword_score"],
                matched_categories=kw["matched_categories"],
                llm_used=False,
            )

        return SecFilingClassificationResult(
            impact_level="low",
            impact_category="general",
            impact_reason=f"Routine S-3 shelf registration{amount_clause} with no preferred-specific content.",
            classified_by="keyword_only",
            affected_tickers=[],
            expected_price_move="neutral",
            matched_8k_items=[],
            keyword_score=kw["keyword_score"],
            matched_categories=kw["matched_categories"],
            llm_used=False,
        )

    # -------- 10-K / 10-Q (keyword scan only, no fetch, no LLM) ------------
    if form in ("10-K", "10-Q", "10-K/A", "10-Q/A"):
        kw = prefilter_article(headline=f"{company} {form_type}", summary=desc)
        # All 10-K/10-Q filings for tracked companies are earnings-relevant.
        # FMP rarely supplies a useful description, so keyword hits are unreliable.
        # Use "high" when preferred keywords fire, "medium" otherwise (never "low").
        impact = "high" if kw["keyword_score"] >= LLM_THRESHOLD else "medium"
        return SecFilingClassificationResult(
            impact_level=impact,
            impact_category="earnings_coverage",
            impact_reason=(
                f"Annual/quarterly report — review for dividend coverage, payout ratios, "
                f"and preferred distribution safety."
            ),
            classified_by="keyword_only",
            affected_tickers=[],
            expected_price_move="unknown",
            matched_8k_items=[],
            keyword_score=kw["keyword_score"],
            matched_categories=kw["matched_categories"],
            llm_used=False,
        )

    # -------- All other form types: keyword scan only -----------------------
    kw = prefilter_article(headline=f"{company} {form_type}", summary=desc)
    if kw["keyword_score"] >= LLM_THRESHOLD:
        return SecFilingClassificationResult(
            impact_level="medium",
            impact_category="general",
            impact_reason=f"{form} filing with preferred-relevant keywords: {', '.join(kw['matched_categories'])}.",
            classified_by="keyword_only",
            affected_tickers=[],
            expected_price_move="unknown",
            matched_8k_items=[],
            keyword_score=kw["keyword_score"],
            matched_categories=kw["matched_categories"],
            llm_used=False,
        )
    return SecFilingClassificationResult(
        impact_level="low",
        impact_category="general",
        impact_reason=f"Routine {form} filing with no preferred-specific keywords.",
        classified_by="keyword_only",
        affected_tickers=[],
        expected_price_move="neutral",
        matched_8k_items=[],
        keyword_score=kw["keyword_score"],
        matched_categories=kw["matched_categories"],
        llm_used=False,
    )
