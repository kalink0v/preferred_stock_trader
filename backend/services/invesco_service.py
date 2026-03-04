"""
Invesco ETF holdings scraper.

Uses Playwright (headless Chromium) to simulate a real browser session on the
Invesco holdings page, dismiss the country-audience splash modal, click
"Export data", and capture the resulting CSV download.

Invesco hosts the holdings page at:
  https://www.invesco.com/us/financial-products/etfs/holdings?audienceType=Investor&ticker=<TICKER>

The exported CSV has the following columns:
  Ticker | Company | Share/ Par | % TNA | CUSIP | Market value

The last line of the file contains the as-of date comment:
  # as of YYYY-MM-DD

CUSIP coverage is 100% for all three Invesco preferred ETFs (PGX, PGF, VRP).
"""

from __future__ import annotations

import csv
import io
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

INVESCO_HOLDINGS_URL_TMPL = (
    "https://www.invesco.com/us/financial-products/etfs/holdings"
    "?audienceType=Investor&ticker={ticker}"
)

INVESCO_ETF_CATALOG: dict[str, str] = {
    "PGX": "invesco-preferred-etf",
    "PGF": "invesco-financial-preferred-etf",
    "VRP": "invesco-variable-rate-preferred-etf",
}

# Playwright browser storage state (cookies / localStorage) persisted between runs
# to avoid re-dismissing the country-audience splash modal each time.
_STATE_FILE = Path(__file__).parent.parent / ".invesco_browser_state.json"

# CSV columns
_COL_TICKER = "Ticker"
_COL_COMPANY = "Company"
_COL_SHARES = "Share/ Par"
_COL_WEIGHT = "% TNA"
_COL_CUSIP = "CUSIP"
_COL_MARKET_VALUE = "Market value"

# Placeholder tickers that represent cash or lending collateral — skip them
_SKIP_TICKERS = frozenset({"--", ""})
_SKIP_CUSIPS = frozenset({"BNYMLEND"})


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class InvescoHolding:
    """One parsed holding row from an Invesco ETF CSV download."""

    symbol: str
    name: str | None
    shares: float | None
    weight_pct: float | None
    market_value: float | None
    cusip: str | None = None


@dataclass
class InvescoFetchResult:
    """Result of fetching and parsing one Invesco ETF's holdings."""

    etf_symbol: str
    snapshot_date: date | None
    source: str = "invesco"
    holdings: list[InvescoHolding] = field(default_factory=list)
    raw_row_count: int = 0
    skipped_rows: int = 0
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# CSV parsing helpers
# ---------------------------------------------------------------------------

def _parse_number(value: str | None) -> float | None:
    """Strip currency symbols, commas, and percent signs then parse as float."""
    if not value:
        return None
    cleaned = value.strip().lstrip("$").replace(",", "").replace("%", "")
    if not cleaned or cleaned == "--":
        return None
    try:
        return float(cleaned)
    except (TypeError, ValueError):
        return None


def _parse_snapshot_date(lines: list[str]) -> date | None:
    """Extract the as-of date from the last comment line: '# as of YYYY-MM-DD'."""
    for line in reversed(lines):
        m = re.search(r"as of (\d{4}-\d{2}-\d{2})", line)
        if m:
            try:
                return datetime.strptime(m.group(1), "%Y-%m-%d").date()
            except ValueError:
                continue
    return None


def _parse_invesco_csv(csv_content: str, etf_symbol: str) -> tuple[list[InvescoHolding], date | None, int, int]:
    """
    Parse the Invesco holdings CSV.

    Returns (holdings, snapshot_date, raw_row_count, skipped_rows).
    """
    lines = csv_content.splitlines()
    snapshot_date = _parse_snapshot_date(lines)

    # Strip comment lines (start with #) before feeding to csv.DictReader
    data_lines = [ln for ln in lines if ln.strip() and not ln.startswith("#")]
    if not data_lines:
        return [], snapshot_date, 0, 0

    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    holdings: list[InvescoHolding] = []
    skipped = 0
    total = 0

    for row in reader:
        total += 1
        ticker = (row.get(_COL_TICKER) or "").strip()
        cusip = (row.get(_COL_CUSIP) or "").strip()

        if ticker in _SKIP_TICKERS or cusip in _SKIP_CUSIPS:
            skipped += 1
            continue

        name_raw = (row.get(_COL_COMPANY) or "").strip()
        name = name_raw if name_raw and name_raw != "--" else None

        weight_raw = _parse_number(row.get(_COL_WEIGHT))

        holdings.append(InvescoHolding(
            symbol=ticker,
            name=name,
            shares=_parse_number(row.get(_COL_SHARES)),
            weight_pct=weight_raw,
            market_value=_parse_number(row.get(_COL_MARKET_VALUE)),
            cusip=cusip if cusip and cusip != "--" else None,
        ))

    return holdings, snapshot_date, total, skipped


# ---------------------------------------------------------------------------
# Playwright download (async)
# ---------------------------------------------------------------------------

def _download_csv_sync(ticker: str) -> tuple[str, str]:
    """
    Synchronous Playwright download — runs inside a thread (via asyncio.to_thread)
    to avoid the Windows asyncio SelectorEventLoop subprocess limitation.

    Returns (csv_content, suggested_filename).
    """
    from playwright.sync_api import sync_playwright

    holdings_url = INVESCO_HOLDINGS_URL_TMPL.format(ticker=ticker)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)

        context_kwargs: dict[str, Any] = {
            "user_agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            "accept_downloads": True,
        }
        if _STATE_FILE.exists():
            context_kwargs["storage_state"] = str(_STATE_FILE)
            logger.debug("Loaded Invesco browser state from %s", _STATE_FILE)

        context = browser.new_context(**context_kwargs)
        page = context.new_page()

        logger.info("Navigating to Invesco holdings page for %s: %s", ticker, holdings_url)
        page.goto(holdings_url, wait_until="networkidle", timeout=60_000)

        # Dismiss the country / audience splash modal if it appears
        splash = page.locator(".country-splash")
        if splash.count() > 0:
            logger.info("Country-splash modal detected for %s — dismissing...", ticker)
            investor_btn = page.locator(".icon-IndividualInvestor").first
            if investor_btn.count() > 0:
                investor_btn.click()
                page.wait_for_timeout(2_000)
                logger.info("Splash dismissed for %s.", ticker)

        # Persist storage state so the modal won't appear on future runs
        context.storage_state(path=str(_STATE_FILE))
        logger.debug("Saved Invesco browser state to %s", _STATE_FILE)

        # Trigger the CSV download by clicking the "Export data" button
        logger.info("Clicking 'Export data' button for %s...", ticker)
        with page.expect_download(timeout=30_000) as dl_info:
            export_btn = page.locator("button[class*='download']").first
            export_btn.click()

        download = dl_info.value
        suggested_filename = download.suggested_filename
        logger.info("Download triggered for %s: %s", ticker, suggested_filename)

        # Read the downloaded bytes from Playwright's temp path
        tmp_path = download.path()
        if tmp_path:
            raw_bytes = Path(tmp_path).read_bytes()
        else:
            tmp_out = _STATE_FILE.parent / f"_invesco_{ticker}_tmp.csv"
            download.save_as(str(tmp_out))
            raw_bytes = tmp_out.read_bytes()
            tmp_out.unlink(missing_ok=True)

        browser.close()

    csv_content = raw_bytes.decode("utf-8-sig", errors="replace")
    return csv_content, suggested_filename


async def _download_csv_async(ticker: str) -> tuple[str, str]:
    """
    Async wrapper: runs the sync Playwright download in a thread pool.

    asyncio.to_thread avoids the Windows SelectorEventLoop limitation where
    subprocess creation (required by Playwright internally) raises
    NotImplementedError when called directly from an async context under uvicorn.
    """
    import asyncio
    return await asyncio.to_thread(_download_csv_sync, ticker)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def fetch_invesco_holdings(etf_symbol: str) -> InvescoFetchResult:
    """
    Fetch and parse Invesco ETF holdings for a single ticker.

    Uses Playwright (headless Chromium) to download the CSV from the Invesco
    website and parses it into a list of InvescoHolding objects.

    Args:
        etf_symbol: One of the tickers in INVESCO_ETF_CATALOG (PGX, PGF, VRP).

    Returns:
        InvescoFetchResult with parsed holdings and snapshot date.
    """
    normalized = etf_symbol.strip().upper()
    result = InvescoFetchResult(etf_symbol=normalized, snapshot_date=None)

    if normalized not in INVESCO_ETF_CATALOG:
        result.errors.append(
            f"'{normalized}' not in Invesco catalog. "
            f"Available: {', '.join(sorted(INVESCO_ETF_CATALOG.keys()))}"
        )
        return result

    try:
        csv_content, filename = await _download_csv_async(normalized)
    except Exception as exc:
        logger.exception("Playwright download failed for %s: %s", normalized, exc)
        result.errors.append(f"Download failed: {exc}")
        return result

    if not csv_content or len(csv_content.strip()) < 50:
        result.errors.append(f"Empty or too-short CSV content for {normalized}")
        return result

    holdings, snapshot_date, raw_count, skipped = _parse_invesco_csv(csv_content, normalized)
    result.holdings = holdings
    result.snapshot_date = snapshot_date
    result.raw_row_count = raw_count
    result.skipped_rows = skipped

    if not holdings:
        result.errors.append(f"No valid holdings parsed from CSV for {normalized}")

    logger.info(
        "Invesco: parsed %d holdings for %s (date=%s skipped=%d errors=%d)",
        len(holdings), normalized, snapshot_date, skipped, len(result.errors),
    )
    return result
