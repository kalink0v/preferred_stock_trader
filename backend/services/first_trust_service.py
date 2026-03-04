"""
First Trust ETF holdings scraper.

First Trust hosts ETF holdings at:
  https://www.ftportfolios.com/Retail/Etf/EtfHoldings.aspx?Ticker=<TICKER>

The page is server-rendered ASP.NET WebForms HTML. The holdings table is embedded
directly in the page HTML with the following columns:
  Security Name | Identifier | CUSIP | Shares / Quantity | Market Value | Weighting

The "Export to Excel" link uses __doPostBack, but scraping the HTML table is
sufficient since all data is already present in the rendered page.

CUSIP coverage is high (~95%+): most bonds have a CUSIP in the dedicated CUSIP column.
Some rows that look like pure CUSIP identifiers have the CUSIP in the Identifier column
and no separate ticker — these are stored with raw_ticker=CUSIP.

The page blocks plain HTTP clients (likely CF/geo-restriction), so Playwright
(headless Chromium) is used — same approach as the Invesco scraper.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Catalog
# ---------------------------------------------------------------------------

FIRST_TRUST_HOLDINGS_URL_TMPL = (
    "https://www.ftportfolios.com/Retail/Etf/EtfHoldings.aspx?Ticker={ticker}"
)

FIRST_TRUST_ETF_CATALOG: dict[str, str] = {
    "FPE": "First Trust Preferred Securities and Income ETF",
}

# Playwright browser storage state persisted between runs to avoid re-auth
_STATE_FILE = Path(__file__).parent.parent / ".first_trust_browser_state.json"

# Regex for CUSIP: 9 alphanumeric chars.  Some rows use CUSIP as their identifier.
_CUSIP_RE = re.compile(r"^[A-Z0-9]{9}$", re.IGNORECASE)

# Row identifiers that represent cash/placeholder — skip them
_SKIP_IDENTIFIERS = frozenset({"$USD", "--", ""})


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class FirstTrustHolding:
    """One parsed holding row from a First Trust ETF holdings page."""

    symbol: str                   # Identifier/ticker (may equal cusip for bond-only rows)
    name: str | None
    shares: float | None
    weight_pct: float | None
    market_value: float | None
    cusip: str | None = None


@dataclass
class FirstTrustFetchResult:
    """Result of fetching and parsing one First Trust ETF's holdings."""

    etf_symbol: str
    snapshot_date: date | None
    source: str = "first_trust"
    holdings: list[FirstTrustHolding] = field(default_factory=list)
    raw_row_count: int = 0
    skipped_rows: int = 0
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _parse_number(value: str | None) -> float | None:
    """Strip $, commas, and % then parse as float."""
    if not value:
        return None
    cleaned = value.strip().lstrip("$").replace(",", "").replace("%", "").strip()
    if not cleaned or cleaned == "--":
        return None
    try:
        return float(cleaned)
    except (TypeError, ValueError):
        return None


def _parse_snapshot_date(text: str) -> date | None:
    """
    Extract the holdings as-of date from the page text.
    Format found on the page: 'Holdings of the Fund as of M/D/YYYY'
    """
    m = re.search(r"Holdings of the Fund as of\s+(\d{1,2}/\d{1,2}/\d{4})", text)
    if m:
        try:
            return datetime.strptime(m.group(1), "%m/%d/%Y").date()
        except ValueError:
            pass
    # Fallback: look for MM/DD/YYYY anywhere near "Holdings"
    m = re.search(r"as of\s+(\d{1,2}/\d{1,2}/\d{4})", text, re.IGNORECASE)
    if m:
        try:
            return datetime.strptime(m.group(1), "%m/%d/%Y").date()
        except ValueError:
            pass
    return None


def _parse_holdings_from_rows(rows: list[list[str]]) -> tuple[list[FirstTrustHolding], int, int]:
    """
    Parse a list of raw table rows (each a list of cell text strings) into
    FirstTrustHolding objects.

    First Trust uses a 6-column table:
      0: Security Name
      1: Identifier  — exchange ticker (e.g. WFC.L) OR a 9-char CUSIP for bond-only rows
      2: CUSIP       — 9-char CUSIP when Identifier is a real ticker; empty for bond-only rows
      3: Shares / Quantity
      4: Market Value
      5: Weighting

    Bond-only rows (no exchange listing):
      - Identifier = CUSIP  (9 alphanumeric chars)
      - CUSIP column = "" or blank
      → symbol = CUSIP value from identifier; cusip = same value

    Listed preferred rows:
      - Identifier = exchange ticker (e.g. WFC.L, ACGLN)
      - CUSIP column = 9-char CUSIP
      → symbol = ticker; cusip = CUSIP column value

    Cash/placeholder rows ($USD, --) are skipped.

    Returns (holdings, raw_row_count, skipped_rows).
    """
    holdings: list[FirstTrustHolding] = []
    skipped = 0
    total = 0

    for cells in rows:
        total += 1

        # Need at least: name, identifier, shares, market_value, weight (5 cells min)
        if len(cells) < 5:
            skipped += 1
            continue

        name_raw = cells[0].strip()
        identifier = cells[1].strip()
        # CUSIP column may be empty for bond-only rows
        cusip_col = cells[2].strip() if len(cells) > 2 else ""
        shares_raw = cells[3].strip() if len(cells) > 3 else ""
        market_value_raw = cells[4].strip() if len(cells) > 4 else ""
        weight_raw = cells[5].strip() if len(cells) > 5 else ""

        # Skip cash/placeholder rows
        if identifier in _SKIP_IDENTIFIERS:
            skipped += 1
            continue
        if not identifier and not name_raw:
            skipped += 1
            continue

        # Determine symbol and CUSIP
        cusip: str | None = None
        symbol: str

        if cusip_col and cusip_col not in ("--", ""):
            # Listed row: identifier = ticker, cusip_col = CUSIP
            cusip = cusip_col
            symbol = identifier if identifier and identifier not in _SKIP_IDENTIFIERS else cusip
        elif identifier and _CUSIP_RE.match(identifier):
            # Bond-only row: identifier IS the CUSIP, cusip_col is empty
            cusip = identifier
            symbol = identifier  # use CUSIP as the lookup key
        elif identifier and identifier not in _SKIP_IDENTIFIERS:
            # Has a ticker but no CUSIP (rare)
            symbol = identifier
        else:
            skipped += 1
            continue

        name = name_raw if name_raw and name_raw != "--" else None

        holdings.append(FirstTrustHolding(
            symbol=symbol,
            name=name,
            shares=_parse_number(shares_raw),
            weight_pct=_parse_number(weight_raw),
            market_value=_parse_number(market_value_raw),
            cusip=cusip,
        ))

    return holdings, total, skipped


# ---------------------------------------------------------------------------
# Playwright page fetch (sync, runs in thread)
# ---------------------------------------------------------------------------

def _fetch_page_sync(ticker: str) -> str:
    """
    Use Playwright (headless Chromium) to navigate to the First Trust holdings
    page and return the full page HTML.

    Runs synchronously — must be called inside asyncio.to_thread on Windows
    to avoid the SelectorEventLoop limitation.
    """
    from playwright.sync_api import sync_playwright

    url = FIRST_TRUST_HOLDINGS_URL_TMPL.format(ticker=ticker)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        context_kwargs: dict[str, Any] = {
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
        }
        if _STATE_FILE.exists():
            context_kwargs["storage_state"] = str(_STATE_FILE)
            logger.debug("Loaded First Trust browser state from %s", _STATE_FILE)

        context = browser.new_context(**context_kwargs)
        page = context.new_page()

        logger.info("Navigating to First Trust holdings page for %s: %s", ticker, url)
        page.goto(url, wait_until="networkidle", timeout=60_000)

        # Persist storage state for future runs
        context.storage_state(path=str(_STATE_FILE))
        logger.debug("Saved First Trust browser state to %s", _STATE_FILE)

        html = page.content()
        logger.info(
            "First Trust page fetched for %s (%d chars)",
            ticker, len(html),
        )
        browser.close()

    return html


async def _fetch_page_async(ticker: str) -> str:
    """Async wrapper: runs the sync Playwright fetch in a thread pool."""
    import asyncio
    return await asyncio.to_thread(_fetch_page_sync, ticker)


# ---------------------------------------------------------------------------
# HTML table parsing
# ---------------------------------------------------------------------------

def _parse_html_table(html: str) -> list[list[str]]:
    """
    Extract rows from the holdings <table> on the First Trust page.

    The holdings table has a header row with exactly these 6 columns:
      Security Name | Identifier | CUSIP | Shares / Quantity | Market Value | Weighting

    We find it by looking for a <tr> whose <th> or <td> cells contain
    "Security Name" and "Weighting" — and whose individual header cells
    (not the whole table text) match. This avoids accidentally matching the
    site navigation tables whose collapsed text also contains these words.

    Returns a list of data rows (header excluded); each row is a list of
    cell text strings.
    """
    try:
        from bs4 import BeautifulSoup
    except ImportError:
        raise ImportError(
            "beautifulsoup4 is required for First Trust HTML parsing. "
            "Install it with: pip install beautifulsoup4"
        )

    soup = BeautifulSoup(html, "html.parser")

    target_table = None
    header_row_idx = None

    for table in soup.find_all("table"):
        for row_idx, tr in enumerate(table.find_all("tr")):
            cells = [c.get_text(" ", strip=True) for c in tr.find_all(["td", "th"])]
            # The header row has exactly 6 cells, first cell is "Security Name"
            # and last cell is "Weighting"
            if (
                len(cells) >= 5
                and cells[0].strip().lower() == "security name"
                and any("weighting" in c.lower() for c in cells)
            ):
                target_table = table
                header_row_idx = row_idx
                break
        if target_table is not None:
            break

    if target_table is None:
        logger.warning("Could not find holdings table header in First Trust HTML.")
        return []

    rows: list[list[str]] = []
    all_trs = target_table.find_all("tr")
    for tr in all_trs[header_row_idx + 1 :]:
        cells = [td.get_text(" ", strip=True) for td in tr.find_all(["td", "th"])]
        if not cells:
            continue
        rows.append(cells)

    return rows

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def fetch_first_trust_holdings(etf_symbol: str) -> FirstTrustFetchResult:
    """
    Fetch and parse First Trust ETF holdings for a single ticker.

    Uses Playwright (headless Chromium) to render the holdings page and
    parses the HTML table directly (no download/export required — all data
    is present in the server-rendered HTML).

    Args:
        etf_symbol: One of the tickers in FIRST_TRUST_ETF_CATALOG (e.g. "FPE").

    Returns:
        FirstTrustFetchResult with parsed holdings and snapshot date.
    """
    normalized = etf_symbol.strip().upper()
    result = FirstTrustFetchResult(etf_symbol=normalized, snapshot_date=None)

    if normalized not in FIRST_TRUST_ETF_CATALOG:
        result.errors.append(
            f"'{normalized}' not in First Trust catalog. "
            f"Available: {', '.join(sorted(FIRST_TRUST_ETF_CATALOG.keys()))}"
        )
        return result

    try:
        html = await _fetch_page_async(normalized)
    except Exception as exc:
        logger.exception("Playwright page fetch failed for %s: %s", normalized, exc)
        result.errors.append(f"Page fetch failed: {exc}")
        return result

    if not html or len(html.strip()) < 500:
        result.errors.append(f"Empty or too-short HTML response for {normalized}")
        return result

    # Extract snapshot date from page text
    result.snapshot_date = _parse_snapshot_date(html)

    # Parse the holdings table
    try:
        rows = _parse_html_table(html)
    except Exception as exc:
        logger.exception("HTML table parsing failed for %s: %s", normalized, exc)
        result.errors.append(f"HTML parse error: {exc}")
        return result

    if not rows:
        result.errors.append(
            f"No table rows found in First Trust HTML for {normalized}. "
            "The page structure may have changed."
        )
        return result

    holdings, raw_count, skipped = _parse_holdings_from_rows(rows)
    result.holdings = holdings
    result.raw_row_count = raw_count
    result.skipped_rows = skipped

    if not holdings:
        result.errors.append(f"No valid holdings parsed from HTML table for {normalized}")

    logger.info(
        "First Trust: parsed %d holdings for %s (date=%s skipped=%d errors=%d)",
        len(holdings), normalized, result.snapshot_date, skipped, len(result.errors),
    )
    return result
