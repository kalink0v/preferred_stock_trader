"""
iShares ETF holdings scraper.

Primary source: the internal JSON endpoint that powers the holdings table on
the iShares product page. This returns CUSIP and ISIN per holding.

Fallback: the public CSV download (no CUSIP/ISIN, but same Ticker/Name/Weight).

VPS / datacenter IPs are often blocked (HTTP 403) on cold httpx requests. This
module mitigates that by:
  1) Loading the product HTML first in the same httpx session (cookies).
  2) Sending browser-like Sec-Fetch-* / Origin headers on .ajax calls.
  3) If that still fails, using headless Chromium (Playwright) with optional
     persisted storage state — same approach as Invesco.
"""

from __future__ import annotations

import csv
import io
import logging
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

logger = logging.getLogger(__name__)

_ISHARES_STATE_FILE = Path(__file__).resolve().parent.parent / ".ishares_browser_state.json"

ISHARES_BASE = "https://www.ishares.com"
# The numeric ID used in download URLs — stable across all US iShares funds
CSV_AJAX_FILE_ID = "1467271812596"

# Catalog of iShares ETFs: ticker -> (product_id, url-slug)
ISHARES_ETF_CATALOG: dict[str, dict[str, str]] = {
    "PFF": {
        "product_id": "239826",
        "slug": "ishares-us-preferred-stock-etf",
    },
}

# Column order in the JSON aaData endpoint (list-of-lists, 17 columns)
_JSON_COL_TICKER = 0
_JSON_COL_NAME = 1
_JSON_COL_SECTOR = 2
_JSON_COL_ASSET_CLASS = 3
_JSON_COL_MARKET_VALUE = 4   # {"display": "$...", "raw": float}
_JSON_COL_WEIGHT = 5          # {"display": "4.26", "raw": float}
_JSON_COL_NOTIONAL = 6
_JSON_COL_QUANTITY = 7        # {"display": "...", "raw": float}
_JSON_COL_CUSIP = 8
_JSON_COL_ISIN = 9
_JSON_COL_SEDOL = 10
_JSON_COL_PRICE = 11          # {"display": "...", "raw": float}
_JSON_COL_LOCATION = 12
_JSON_COL_EXCHANGE = 13
_JSON_COL_CURRENCY = 14
_JSON_COL_FX_RATE = 15
_JSON_COL_ACCRUAL_DATE = 16

_CSV_HEADER_MARKERS = {"Ticker", "Name", "Weight (%)", "Quantity"}

_CHROME_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


@dataclass(frozen=True)
class ISharesHolding:
    """
    One parsed holding row from iShares. Superset of FMPETFHolding:
    all FMP fields (symbol, name, shares, weight_pct, market_value, cusip, isin)
    are present plus sector, asset_class, price, exchange from iShares.
    """

    symbol: str
    name: str | None
    shares: float | None
    weight_pct: float | None
    market_value: float | None
    cusip: str | None = None
    isin: str | None = None
    sector: str | None = None
    asset_class: str | None = None
    price: float | None = None
    exchange: str | None = None


@dataclass
class ISharesFetchResult:
    """Result of fetching and parsing one ETF's holdings."""

    etf_symbol: str
    snapshot_date: date | None
    source: str = "unknown"       # "json", "csv", or "playwright"
    holdings: list[ISharesHolding] = field(default_factory=list)
    raw_row_count: int = 0
    skipped_rows: int = 0
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _raw_float(cell: Any) -> float | None:
    """Extract a float from either a plain number or an iShares {"raw": ...} dict."""
    if cell is None:
        return None
    if isinstance(cell, dict):
        v = cell.get("raw")
        if v is None:
            return None
        try:
            return float(v)
        except (TypeError, ValueError):
            return None
    try:
        return float(str(cell).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _clean_str(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip().strip('"')
    return s if s and s != "-" else None


def _parse_comma_number(value: str) -> float | None:
    cleaned = value.strip().strip('"')
    if not cleaned or cleaned == "-":
        return None
    try:
        return float(cleaned.replace(",", ""))
    except (TypeError, ValueError):
        return None


def _parse_snapshot_date(metadata_lines: list[str]) -> date | None:
    """
    Extract the holdings 'as of' date from the CSV metadata header.
    Line format: 'Fund Holdings as of,"Mar 02, 2026"'
    """
    for line in metadata_lines:
        if "Fund Holdings as of" in line:
            combined = ",".join(line.split(",")[1:]).strip().strip('"')
            for fmt in ("%b %d, %Y", "%b %d %Y", "%Y-%m-%d"):
                try:
                    return datetime.strptime(combined, fmt).date()
                except ValueError:
                    continue
    return None


def _build_referer(etf_symbol: str) -> str:
    catalog = ISHARES_ETF_CATALOG.get(etf_symbol.upper())
    if not catalog:
        return f"{ISHARES_BASE}/us/"
    return f"{ISHARES_BASE}/us/products/{catalog['product_id']}/{catalog['slug']}"


def _document_headers(referer: str) -> dict[str, str]:
    """Headers for the initial HTML navigation (session warmup)."""
    return {
        "User-Agent": _CHROME_UA,
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,"
            "image/avif,image/webp,image/apng,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.9",
        "Referer": f"{ISHARES_BASE}/",
        "Sec-Fetch-Dest": "document",
        "Sec-Fetch-Mode": "navigate",
        "Sec-Fetch-Site": "none",
        "Sec-Fetch-User": "?1",
        "Upgrade-Insecure-Requests": "1",
    }


def _ajax_headers(referer: str, accept: str) -> dict[str, str]:
    """Headers for .ajax fund data requests (closer to real browser behavior)."""
    return {
        "User-Agent": _CHROME_UA,
        "Referer": referer,
        "Accept": accept,
        "Accept-Language": "en-US,en;q=0.9",
        "Origin": ISHARES_BASE,
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin",
        "Sec-Ch-Ua": '"Google Chrome";v="131", "Chromium";v="131", "Not_A Brand";v="24"',
        "Sec-Ch-Ua-Mobile": "?0",
        "Sec-Ch-Ua-Platform": '"Windows"',
    }


def _establish_ishares_session(client: httpx.Client, referer: str) -> None:
    """Load the product page first so httpx collects cookies before hitting .ajax."""
    try:
        resp = client.get(referer, headers=_document_headers(referer))
        resp.raise_for_status()
        logger.debug("iShares session warmup OK for %s (status %s)", referer, resp.status_code)
    except (httpx.HTTPStatusError, httpx.RequestError) as exc:
        logger.warning("iShares session warmup failed (continuing anyway): %s", exc)


def _parse_json_aa_data(data: Any, normalized: str) -> ISharesFetchResult:
    """Build holdings from an iShares JSON payload (aaData rows)."""
    result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="json")
    rows: list[Any] = data.get("aaData", []) if isinstance(data, dict) else []
    if not rows:
        result.errors.append("JSON response had no aaData rows.")
        return result

    for row in rows:
        if not isinstance(row, list) or len(row) < 10:
            result.skipped_rows += 1
            continue

        ticker = _clean_str(row[_JSON_COL_TICKER])
        if not ticker:
            result.skipped_rows += 1
            continue

        name = _clean_str(row[_JSON_COL_NAME])
        if not name or name.startswith("The content contained herein"):
            result.skipped_rows += 1
            continue

        cusip = _clean_str(row[_JSON_COL_CUSIP]) if len(row) > _JSON_COL_CUSIP else None
        isin = _clean_str(row[_JSON_COL_ISIN]) if len(row) > _JSON_COL_ISIN else None
        sector = _clean_str(row[_JSON_COL_SECTOR]) if len(row) > _JSON_COL_SECTOR else None
        asset_class = _clean_str(row[_JSON_COL_ASSET_CLASS]) if len(row) > _JSON_COL_ASSET_CLASS else None
        exchange = _clean_str(row[_JSON_COL_EXCHANGE]) if len(row) > _JSON_COL_EXCHANGE else None

        result.holdings.append(ISharesHolding(
            symbol=ticker,
            name=name,
            shares=_raw_float(row[_JSON_COL_QUANTITY]),
            weight_pct=_raw_float(row[_JSON_COL_WEIGHT]),
            market_value=_raw_float(row[_JSON_COL_MARKET_VALUE]),
            cusip=cusip,
            isin=isin,
            sector=sector,
            asset_class=asset_class,
            price=_raw_float(row[_JSON_COL_PRICE]) if len(row) > _JSON_COL_PRICE else None,
            exchange=exchange,
        ))

    result.raw_row_count = len(result.holdings) + result.skipped_rows
    logger.info(
        "JSON: parsed %d holdings for %s (skipped=%d errors=%d)",
        len(result.holdings), normalized, result.skipped_rows, len(result.errors),
    )
    return result


# ---------------------------------------------------------------------------
# JSON endpoint (primary — includes CUSIP + ISIN)
# ---------------------------------------------------------------------------

def _json_url(etf_symbol: str) -> str:
    catalog = ISHARES_ETF_CATALOG.get(etf_symbol.upper())
    if not catalog:
        raise ValueError(
            f"ETF '{etf_symbol}' not in iShares catalog. "
            f"Available: {', '.join(sorted(ISHARES_ETF_CATALOG.keys()))}"
        )
    product_id = catalog["product_id"]
    slug = catalog["slug"]
    return (
        f"{ISHARES_BASE}/us/products/{product_id}/{slug}/"
        f"{CSV_AJAX_FILE_ID}.ajax?tab=all&fileType=json"
    )


def _fetch_json(etf_symbol: str, client: httpx.Client) -> ISharesFetchResult:
    normalized = etf_symbol.strip().upper()
    referer = _build_referer(normalized)
    url = _json_url(normalized)
    logger.info("Fetching iShares JSON holdings for %s: %s", normalized, url)

    try:
        resp = client.get(url, headers=_ajax_headers(referer, "application/json, text/plain, */*"))
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="json")
        result.errors.append(f"JSON endpoint HTTP {exc.response.status_code}: {exc}")
        return result
    except httpx.RequestError as exc:
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="json")
        result.errors.append(f"JSON request error: {exc}")
        return result

    try:
        data = resp.json()
    except Exception as exc:
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="json")
        result.errors.append(f"JSON parse error: {exc}")
        return result

    return _parse_json_aa_data(data, normalized)


# ---------------------------------------------------------------------------
# CSV endpoint (fallback — no CUSIP/ISIN but gives snapshot date)
# ---------------------------------------------------------------------------

def _csv_url(etf_symbol: str) -> str:
    catalog = ISHARES_ETF_CATALOG.get(etf_symbol.upper())
    if not catalog:
        raise ValueError(f"ETF '{etf_symbol}' not in iShares catalog.")
    product_id = catalog["product_id"]
    slug = catalog["slug"]
    ticker = etf_symbol.upper()
    return (
        f"{ISHARES_BASE}/us/products/{product_id}/{slug}/"
        f"{CSV_AJAX_FILE_ID}.ajax?fileType=csv&fileName={ticker}_holdings&dataType=fund"
    )


def _parse_csv_text(raw_text: str, normalized: str, source: str) -> ISharesFetchResult:
    """Parse full CSV body into holdings + snapshot date."""
    result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source=source)
    if not raw_text or len(raw_text.strip()) < 50:
        result.errors.append(f"Empty CSV response for {normalized}")
        return result

    lines = raw_text.splitlines()
    result.snapshot_date = _parse_snapshot_date(lines[:10])

    header_idx = None
    for i, line in enumerate(lines[:20]):
        if all(m in line for m in _CSV_HEADER_MARKERS):
            header_idx = i
            break
    if header_idx is None:
        result.errors.append(f"Could not find CSV header row for {normalized}")
        return result

    reader = csv.DictReader(io.StringIO("\n".join(lines[header_idx:])))
    for row in reader:
        ticker = (row.get("Ticker") or "").strip().strip('"')
        if not ticker:
            result.skipped_rows += 1
            continue
        name = (row.get("Name") or "").strip().strip('"')
        if not name or name.startswith("The content contained herein"):
            result.skipped_rows += 1
            continue
        result.holdings.append(ISharesHolding(
            symbol=ticker,
            name=name or None,
            shares=_parse_comma_number(row.get("Quantity", "")),
            weight_pct=_parse_comma_number(row.get("Weight (%)", "")),
            market_value=_parse_comma_number(row.get("Market Value", "")),
            sector=_clean_str(row.get("Sector")) or None,
            asset_class=_clean_str(row.get("Asset Class")) or None,
            price=_parse_comma_number(row.get("Price", "")),
            exchange=_clean_str(row.get("Exchange")) or None,
        ))

    result.raw_row_count = len(result.holdings) + result.skipped_rows
    logger.info(
        "CSV: parsed %d holdings for %s (skipped=%d errors=%d source=%s)",
        len(result.holdings), normalized, result.skipped_rows, len(result.errors), source,
    )
    return result


def _fetch_csv_date(etf_symbol: str, client: httpx.Client) -> date | None:
    """Fetch just the first few lines of the CSV to extract the snapshot date."""
    normalized = etf_symbol.strip().upper()
    referer = _build_referer(normalized)
    url = _csv_url(normalized)
    try:
        resp = client.get(url, headers=_ajax_headers(referer, "text/csv,text/plain,*/*"))
        resp.raise_for_status()
        lines = resp.text.splitlines()
        return _parse_snapshot_date(lines[:10])
    except Exception as exc:
        logger.warning("Could not fetch snapshot date from CSV for %s: %s", normalized, exc)
        return None


def _fetch_csv_fallback(etf_symbol: str, client: httpx.Client) -> ISharesFetchResult:
    """CSV-only fallback (no CUSIP/ISIN). Used when JSON endpoint fails."""
    normalized = etf_symbol.strip().upper()
    referer = _build_referer(normalized)
    url = _csv_url(normalized)

    logger.info("CSV fallback: fetching iShares holdings for %s from %s", normalized, url)
    try:
        resp = client.get(url, headers=_ajax_headers(referer, "text/csv,text/plain,*/*"))
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="csv")
        result.errors.append(f"CSV HTTP {exc.response.status_code}: {exc}")
        return result
    except httpx.RequestError as exc:
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="csv")
        result.errors.append(f"CSV request error: {exc}")
        return result

    return _parse_csv_text(resp.text, normalized, "csv")


# ---------------------------------------------------------------------------
# Playwright (headless Chromium)
# ---------------------------------------------------------------------------

def _fetch_ishares_playwright_sync(
    etf_symbol: str, *, timeout_ms: int = 90_000, proxy_url: str | None = None
) -> ISharesFetchResult:
    """Load the product page in Chromium, then request .ajax URLs with browser cookies."""
    from playwright.sync_api import sync_playwright

    normalized = etf_symbol.strip().upper()
    referer = _build_referer(normalized)
    json_url = _json_url(normalized)
    csv_url = _csv_url(normalized)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context_kwargs: dict[str, Any] = {
            "user_agent": _CHROME_UA,
            "locale": "en-US",
            "timezone_id": "America/New_York",
        }
        if proxy_url:
            parsed = urlparse(proxy_url)
            proxy_dict: dict[str, str] = {"server": f"{parsed.scheme}://{parsed.hostname}:{parsed.port}"}
            if parsed.username:
                proxy_dict["username"] = parsed.username
            if parsed.password:
                proxy_dict["password"] = parsed.password
            context_kwargs["proxy"] = proxy_dict
        if _ISHARES_STATE_FILE.exists():
            context_kwargs["storage_state"] = str(_ISHARES_STATE_FILE)
            logger.debug("Loaded iShares browser state from %s", _ISHARES_STATE_FILE)

        context = browser.new_context(**context_kwargs)
        page = context.new_page()
        try:
            logger.info("Playwright: loading iShares product page for %s", normalized)
            page.goto(referer, wait_until="domcontentloaded", timeout=timeout_ms)
            page.wait_for_timeout(2_000)
            try:
                context.storage_state(path=str(_ISHARES_STATE_FILE))
            except OSError as exc:
                logger.warning("Could not persist iShares browser state: %s", exc)

            jresp = page.request.get(json_url, timeout=timeout_ms)
            if jresp.status == 200:
                try:
                    data = jresp.json()
                except Exception as exc:
                    logger.warning("Playwright JSON response not JSON: %s", exc)
                else:
                    parsed = _parse_json_aa_data(data, normalized)
                    if parsed.holdings:
                        parsed.source = "playwright"
                        cresp = page.request.get(csv_url, timeout=timeout_ms)
                        if cresp.status == 200:
                            parsed.snapshot_date = _parse_snapshot_date(cresp.text.splitlines()[:10])
                        else:
                            logger.warning(
                                "Playwright CSV date fetch HTTP %s (holdings still stored)",
                                cresp.status,
                            )
                        return parsed

            if jresp.status != 200:
                logger.warning(
                    "Playwright JSON HTTP %s — trying CSV body for %s",
                    jresp.status,
                    normalized,
                )

            cresp = page.request.get(csv_url, timeout=timeout_ms)
            if cresp.status != 200:
                result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="playwright")
                result.errors.append(f"Playwright CSV HTTP {cresp.status}")
                return result
            return _parse_csv_text(cresp.text, normalized, "playwright")
        finally:
            browser.close()


# ---------------------------------------------------------------------------
# HTTP client factory
# ---------------------------------------------------------------------------

def _redact_proxy_url(proxy_url: str) -> str:
    """Return proxy URL with password replaced by '***' for safe logging."""
    parsed = urlparse(proxy_url)
    if parsed.password:
        safe = parsed._replace(netloc=f"{parsed.username}:***@{parsed.hostname}:{parsed.port}")
        return safe.geturl()
    return proxy_url


def _build_httpx_client(proxy_url: str | None, timeout: float) -> httpx.Client:
    """Return an httpx.Client with optional proxy support (httpx 0.24+ proxy= API)."""
    kwargs: dict[str, Any] = {
        "follow_redirects": True,
        "timeout": timeout,
    }
    if proxy_url:
        kwargs["proxy"] = proxy_url
    return httpx.Client(**kwargs)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_ishares_holdings(
    etf_symbol: str,
    *,
    timeout_seconds: float = 30.0,
) -> ISharesFetchResult:
    """
    Fetch and parse iShares ETF holdings, including CUSIP and ISIN when available.

    Order: httpx session warmup → JSON → CSV snapshot date; if JSON fails,
    CSV-only; if still no holdings, Playwright (headless Chromium).

    Proxy behavior is controlled by ISHARES_PROXY_MODE / ISHARES_PROXY_URL env vars:
      off      — direct fetch only (default)
      always   — always use proxy
      fallback — try direct first; if no holdings and errors, retry via proxy
    """
    from config import settings  # lazy import: avoids .env requirement in unit tests

    normalized = etf_symbol.strip().upper()

    if normalized not in ISHARES_ETF_CATALOG:
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="error")
        result.errors.append(
            f"'{normalized}' not in iShares catalog. "
            f"Available: {', '.join(sorted(ISHARES_ETF_CATALOG.keys()))}"
        )
        return result

    def _run_fetch(proxy_url: str | None) -> ISharesFetchResult:
        referer = _build_referer(normalized)
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="json")
        csv_try = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="csv")

        with _build_httpx_client(proxy_url, timeout_seconds) as client:
            _establish_ishares_session(client, referer)

            result = _fetch_json(normalized, client)
            if result.holdings and not result.errors:
                result.snapshot_date = _fetch_csv_date(normalized, client)
                return result

            if result.errors:
                logger.warning(
                    "JSON fetch failed for %s, falling back to CSV: %s", normalized, result.errors
                )

            csv_try = _fetch_csv_fallback(normalized, client)
            if csv_try.holdings:
                return csv_try

        logger.info("iShares HTTP paths failed for %s; trying Playwright", normalized)
        pw_timeout_ms = int(timeout_seconds * 1000) + 60_000
        try:
            pw_result = _fetch_ishares_playwright_sync(
                normalized, timeout_ms=pw_timeout_ms, proxy_url=proxy_url
            )
        except Exception as exc:
            logger.exception("Playwright iShares fetch failed for %s: %s", normalized, exc)
            merged = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="error")
            merged.errors.extend(result.errors)
            merged.errors.extend(csv_try.errors)
            merged.errors.append(f"Playwright failed: {exc}")
            return merged

        if pw_result.holdings:
            return pw_result

        merged = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="error")
        merged.errors.extend(result.errors)
        merged.errors.extend(csv_try.errors)
        merged.errors.extend(pw_result.errors or ["Playwright returned no holdings"])
        return merged

    mode = settings.ishares_proxy_mode
    configured_proxy = settings.ishares_proxy_url
    safe_proxy = _redact_proxy_url(configured_proxy) if configured_proxy else None

    if mode == "always":
        if not configured_proxy:
            logger.warning(
                "iShares proxy mode=always but ISHARES_PROXY_URL is not set; falling back to direct"
            )
        else:
            logger.info("iShares proxy mode=always; proxy=%s", safe_proxy)
        result = _run_fetch(configured_proxy)
        logger.info(
            "iShares %s fetch complete source=%s via=%s holdings=%d",
            normalized, result.source, "proxy" if configured_proxy else "direct", len(result.holdings),
        )
        return result

    if mode == "fallback":
        if not configured_proxy:
            logger.warning(
                "iShares proxy mode=fallback but ISHARES_PROXY_URL is not set; using direct only"
            )
        else:
            logger.info("iShares proxy mode=fallback; proxy configured proxy=%s", safe_proxy)
        direct_result = _run_fetch(None)
        if not direct_result.holdings and direct_result.errors and configured_proxy:
            logger.warning(
                "iShares direct fetch failed for %s (errors=%s); retrying via proxy",
                normalized,
                direct_result.errors,
            )
            proxy_result = _run_fetch(configured_proxy)
            logger.info(
                "iShares %s fetch complete source=%s via=proxy holdings=%d",
                normalized, proxy_result.source, len(proxy_result.holdings),
            )
            return proxy_result
        logger.info(
            "iShares %s fetch complete source=%s via=direct holdings=%d",
            normalized, direct_result.source, len(direct_result.holdings),
        )
        return direct_result

    # mode == "off" (default)
    return _run_fetch(None)
