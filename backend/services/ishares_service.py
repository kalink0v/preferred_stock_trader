"""
iShares ETF holdings scraper.

Primary source: the internal JSON endpoint that powers the holdings table on
the iShares product page. This returns CUSIP and ISIN per holding, which gives
reliable matching against our securities database.

Fallback: the public CSV download (no CUSIP/ISIN, but same Ticker/Name/Weight).
"""

from __future__ import annotations

import csv
import io
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

import httpx

logger = logging.getLogger(__name__)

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
    source: str = "unknown"       # "json" or "csv"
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
            # The date may span two CSV fields due to the comma in "Mar 02, 2026"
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


def _base_headers(referer: str) -> dict[str, str]:
    return {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        ),
        "Referer": referer,
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "en-US,en;q=0.9",
    }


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
    result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="json")
    referer = _build_referer(normalized)
    url = _json_url(normalized)
    logger.info("Fetching iShares JSON holdings for %s: %s", normalized, url)

    try:
        resp = client.get(url, headers=_base_headers(referer))
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        result.errors.append(f"JSON endpoint HTTP {exc.response.status_code}: {exc}")
        return result
    except httpx.RequestError as exc:
        result.errors.append(f"JSON request error: {exc}")
        return result

    try:
        data = resp.json()
    except Exception as exc:
        result.errors.append(f"JSON parse error: {exc}")
        return result

    rows: list[Any] = data.get("aaData", []) if isinstance(data, dict) else []
    if not rows:
        result.errors.append("JSON response had no aaData rows.")
        return result

    # The snapshot date isn't in the JSON response; we'll fall back to date.today()
    # unless we also fetch the CSV metadata. For now, leave snapshot_date=None and
    # let the caller set it from the CSV metadata fetch or default to today.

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


def _fetch_csv_date(etf_symbol: str, client: httpx.Client) -> date | None:
    """Fetch just the first few lines of the CSV to extract the snapshot date."""
    normalized = etf_symbol.strip().upper()
    referer = _build_referer(normalized)
    url = _csv_url(normalized)
    headers = _base_headers(referer)
    headers["Accept"] = "text/csv,text/plain,*/*"
    try:
        resp = client.get(url, headers=headers)
        resp.raise_for_status()
        lines = resp.text.splitlines()
        return _parse_snapshot_date(lines[:10])
    except Exception as exc:
        logger.warning("Could not fetch snapshot date from CSV for %s: %s", normalized, exc)
        return None


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def fetch_ishares_holdings(
    etf_symbol: str,
    *,
    timeout_seconds: float = 30.0,
) -> ISharesFetchResult:
    """
    Fetch and parse iShares ETF holdings, including CUSIP and ISIN.

    Uses the JSON endpoint (primary) which has full CUSIP/ISIN data, then
    fetches the CSV metadata to get the official snapshot date.

    Returns an ISharesFetchResult with all parsed holdings.
    """
    normalized = etf_symbol.strip().upper()

    if normalized not in ISHARES_ETF_CATALOG:
        result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="error")
        result.errors.append(
            f"'{normalized}' not in iShares catalog. "
            f"Available: {', '.join(sorted(ISHARES_ETF_CATALOG.keys()))}"
        )
        return result

    with httpx.Client(follow_redirects=True, timeout=timeout_seconds) as client:
        result = _fetch_json(normalized, client)
        if result.holdings and not result.errors:
            # Also get the snapshot date from the CSV metadata header
            snapshot = _fetch_csv_date(normalized, client)
            result.snapshot_date = snapshot
        elif result.errors:
            logger.warning("JSON fetch failed for %s, falling back to CSV: %s", normalized, result.errors)
            result = _fetch_csv_fallback(normalized, client)

    return result


def _fetch_csv_fallback(etf_symbol: str, client: httpx.Client) -> ISharesFetchResult:
    """CSV-only fallback (no CUSIP/ISIN). Used when JSON endpoint fails."""
    normalized = etf_symbol.strip().upper()
    result = ISharesFetchResult(etf_symbol=normalized, snapshot_date=None, source="csv")
    referer = _build_referer(normalized)
    url = _csv_url(normalized)
    headers = _base_headers(referer)
    headers["Accept"] = "text/csv,text/plain,*/*"

    logger.info("CSV fallback: fetching iShares holdings for %s from %s", normalized, url)
    try:
        resp = client.get(url, headers=headers)
        resp.raise_for_status()
    except httpx.HTTPStatusError as exc:
        result.errors.append(f"CSV HTTP {exc.response.status_code}: {exc}")
        return result
    except httpx.RequestError as exc:
        result.errors.append(f"CSV request error: {exc}")
        return result

    raw_text = resp.text
    if not raw_text or len(raw_text.strip()) < 50:
        result.errors.append(f"Empty CSV response for {normalized}")
        return result

    lines = raw_text.splitlines()
    result.snapshot_date = _parse_snapshot_date(lines[:10])

    # Find header row dynamically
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
        "CSV fallback: parsed %d holdings for %s (skipped=%d errors=%d)",
        len(result.holdings), normalized, result.skipped_rows, len(result.errors),
    )
    return result
