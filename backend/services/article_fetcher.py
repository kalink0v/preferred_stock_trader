"""
Press-release wire article content fetcher.

Detects publicly-accessible press-release wire sources (BusinessWire,
PRNewswire, GlobeNewswire, AccessWire, Cision/PRWeb) by source_name or URL
domain, then fetches and strips the full article text.

Returns first 8000 clean characters — sized to capture redemption detail
sections and other key data that appears later in press releases.

Usage:
    content = await fetch_article_content(source_url, source_name)
    # Returns None when the article is paywalled, the source is not a wire, or fetch fails.
"""

from __future__ import annotations

import logging
import re

import httpx

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Wire source detection
# ---------------------------------------------------------------------------

# Canonical press-release wire source names (case-insensitive substring match)
_WIRE_SOURCE_NAMES: frozenset[str] = frozenset({
    "businesswire",
    "business wire",
    "prnewswire",
    "pr newswire",
    "globenewswire",
    "globe newswire",
    "accesswire",
    "access wire",
    "cision",
    "prweb",
    "einpresswire",
    "ein presswire",
    "newswire",
    "globe wire",
    "marketwired",
    "market wired",
    "comtex",
})

# URL domain patterns for wire services
_WIRE_DOMAIN_RE = re.compile(
    r"(?:^|\.)(?:"
    r"businesswire\.com"
    r"|prnewswire\.com"
    r"|globenewswire\.com"
    r"|accesswire\.com"
    r"|prweb\.com"
    r"|einpresswire\.com"
    r"|newswire\.com"
    r"|marketwired\.com"
    r"|cision\.com"
    r")",
    re.IGNORECASE,
)


def is_press_release_wire(source_url: str | None, source_name: str | None) -> bool:
    """Return True if this article is from a publicly-accessible press-release wire."""
    if source_name:
        name_lower = source_name.lower()
        if any(wire in name_lower for wire in _WIRE_SOURCE_NAMES):
            return True
    if source_url and _WIRE_DOMAIN_RE.search(source_url):
        return True
    return False


# ---------------------------------------------------------------------------
# HTTP fetch and HTML strip
# ---------------------------------------------------------------------------

_FETCH_TIMEOUT = 10.0  # seconds — wire sites are generally fast
_MAX_CONTENT_CHARS = 8000  # large enough to capture redemption details buried in press releases
_MAX_FETCH_BYTES = 250_000  # 250KB ceiling to avoid downloading huge pages


_FETCH_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (compatible; PreferredStockTrader/1.0; "
        "+https://psttrader.com/bot)"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

# HTML elements whose content we want to remove entirely (not just the tags)
_REMOVE_ELEMENTS_RE = re.compile(
    r"<(script|style|nav|header|footer|aside|noscript)[^>]*>.*?</\1>",
    re.IGNORECASE | re.DOTALL,
)
# Strip remaining HTML tags
_TAG_RE = re.compile(r"<[^>]+>")
# HTML entity cleanup
_ENTITY_RE = re.compile(r"&#\d+;|&[a-zA-Z]{2,6};|&#x[0-9a-fA-F]+;")


def _strip_html(html: str) -> str:
    """Strip HTML to clean plain text, removing scripts/styles/nav chrome."""
    text = _REMOVE_ELEMENTS_RE.sub(" ", html)
    text = _TAG_RE.sub(" ", text)
    text = _ENTITY_RE.sub(" ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


async def fetch_article_content(
    source_url: str | None,
    source_name: str | None = None,
) -> str | None:
    """
    Fetch article content from a press-release wire URL.

    Returns up to 8000 clean characters of article text, or None on:
    - Non-wire source (not fetched at all)
    - Network / timeout error
    - Non-200 HTTP status
    - Empty body after stripping HTML

    Never raises — all errors are caught and logged at DEBUG level.
    """
    if not source_url:
        return None

    if not is_press_release_wire(source_url, source_name):
        return None

    try:
        async with httpx.AsyncClient(
            timeout=_FETCH_TIMEOUT,
            follow_redirects=True,
            headers=_FETCH_HEADERS,
        ) as client:
            resp = await client.get(
                source_url,
                headers={**_FETCH_HEADERS, "Range": f"bytes=0-{_MAX_FETCH_BYTES}"},
            )
            if resp.status_code not in (200, 206):
                logger.debug(
                    "article_fetcher: HTTP %s for %s", resp.status_code, source_url
                )
                return None
            html = resp.text
    except Exception as exc:
        logger.debug("article_fetcher: fetch error for %s: %s", source_url, exc)
        return None

    text = _strip_html(html)
    if not text:
        return None

    return text[:_MAX_CONTENT_CHARS]
