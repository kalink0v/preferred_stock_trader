"""
News publisher classifier.

Step 24.1: Maps FMP `site` domain strings to section slugs used by the
news page tabs and the `publisher_section` column in `news_articles`.

Section slugs
─────────────
  seekingalpha   – SeekingAlpha articles, analysis, and transcripts
  press_releases – Official corporate wire services
  analysis       – Financial news outlets and analyst commentary
  youtube        – YouTube video content
  other          – Anything not yet mapped (shown in All News only)

To add a newly discovered publisher, append its domain to the appropriate
list below and redeploy. The scout job logs WARNING for any site not present
in PUBLISHER_SECTION_MAP so new sources surface automatically in server logs.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Section slug constants — import these instead of bare strings
# ---------------------------------------------------------------------------

SECTION_SEEKINGALPHA = "seekingalpha"
SECTION_PRESS_RELEASES = "press_releases"
SECTION_ANALYSIS = "analysis"
SECTION_YOUTUBE = "youtube"
SECTION_OTHER = "other"

ALL_SECTIONS: frozenset[str] = frozenset(
    {
        SECTION_SEEKINGALPHA,
        SECTION_PRESS_RELEASES,
        SECTION_ANALYSIS,
        SECTION_YOUTUBE,
        SECTION_OTHER,
    }
)

# ---------------------------------------------------------------------------
# Publisher → section mapping
# Keys are the exact domain strings returned by the FMP `site` field.
# ---------------------------------------------------------------------------

PUBLISHER_SECTION_MAP: dict[str, str] = {
    # ── SeekingAlpha ──────────────────────────────────────────────────────
    "seekingalpha.com": SECTION_SEEKINGALPHA,
    # ── Press release wire services ───────────────────────────────────────
    "businesswire.com": SECTION_PRESS_RELEASES,
    "prnewswire.com": SECTION_PRESS_RELEASES,
    "globenewswire.com": SECTION_PRESS_RELEASES,
    "accesswire.com": SECTION_PRESS_RELEASES,
    "accessnewswire.com": SECTION_PRESS_RELEASES,
    "einpresswire.com": SECTION_PRESS_RELEASES,
    "newswire.ca": SECTION_PRESS_RELEASES,
    "newsfilecorp.com": SECTION_PRESS_RELEASES,
    "thenewswire.com": SECTION_PRESS_RELEASES,
    # ── Financial analysis / news outlets ─────────────────────────────────
    "zacks.com": SECTION_ANALYSIS,
    "fool.com": SECTION_ANALYSIS,
    "barrons.com": SECTION_ANALYSIS,
    "benzinga.com": SECTION_ANALYSIS,
    "feeds.benzinga.com": SECTION_ANALYSIS,
    "marketwatch.com": SECTION_ANALYSIS,
    "reuters.com": SECTION_ANALYSIS,
    "finance.yahoo.com": SECTION_ANALYSIS,
    "yahoofinance.com": SECTION_ANALYSIS,
    "wsj.com": SECTION_ANALYSIS,
    "thestreet.com": SECTION_ANALYSIS,
    "investorplace.com": SECTION_ANALYSIS,
    "247wallst.com": SECTION_ANALYSIS,
    "schaeffersresearch.com": SECTION_ANALYSIS,
    "stockanalysis.com": SECTION_ANALYSIS,
    "moneymorning.com": SECTION_ANALYSIS,
    "etftrends.com": SECTION_ANALYSIS,
    "etfdailynews.com": SECTION_ANALYSIS,
    "dividendinvestor.com": SECTION_ANALYSIS,
    "nasdaq.com": SECTION_ANALYSIS,
    "bloomberg.com": SECTION_ANALYSIS,
    "businessinsider.com": SECTION_ANALYSIS,
    "gurufocus.com": SECTION_ANALYSIS,
    "investors.com": SECTION_ANALYSIS,
    # ── YouTube ───────────────────────────────────────────────────────────
    "youtube.com": SECTION_YOUTUBE,
    "youtu.be": SECTION_YOUTUBE,
}


def classify_publisher(site: str | None) -> str:
    """
    Return the section slug for a given FMP `site` domain string.

    Performs a case-insensitive exact-match lookup after stripping whitespace.
    Returns ``SECTION_OTHER`` for ``None``, empty string, or any domain not
    present in ``PUBLISHER_SECTION_MAP``.

    Examples
    --------
    >>> classify_publisher("seekingalpha.com")
    'seekingalpha'
    >>> classify_publisher("BusinessWire.com")
    'press_releases'
    >>> classify_publisher("defenseworld.net")
    'other'
    >>> classify_publisher(None)
    'other'
    """
    if not site:
        return SECTION_OTHER
    return PUBLISHER_SECTION_MAP.get(site.strip().lower(), SECTION_OTHER)


def is_classified(site: str | None) -> bool:
    """Return True if the site is explicitly mapped to a named section."""
    if not site:
        return False
    return site.strip().lower() in PUBLISHER_SECTION_MAP
