"""
QuantumOnline (QOL) scraper service.

Logs in via httpx session cookies, scrapes the IPO list page for new income
securities, then fetches each security's detail page and parses structured data.

QOL URL base: https://www.quantumonline.com
IPO list:     /listwipo.cfm?type=IncomeIPOs
Detail page:  /search.cfm?tickersymbol=<ticker>&sopt=symbol
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import httpx
from bs4 import BeautifulSoup

from config import settings

logger = logging.getLogger(__name__)

_BASE_URL = "https://www.quantumonline.com"
_LOGIN_URL = f"{_BASE_URL}/login.cfm"
_LOGIN_POST_URL = f"{_BASE_URL}/login_test.cfm"
_IPO_LIST_URL = f"{_BASE_URL}/listwipo.cfm?type=IncomeIPOs"
_DETAIL_URL = f"{_BASE_URL}/search.cfm"

_DEFAULT_TIMEOUT = 30.0
_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


@dataclass
class QOLIPOEntry:
    """A ticker + company name from the QOL IPO list."""

    qol_ticker: str
    company_name: str


@dataclass
class QOLSecurityDetail:
    """Parsed detail page data for a single security."""

    qol_ticker: str
    symbol: str  # FMP-format symbol (e.g. FHN-pH)
    company_name: str | None = None
    common_stock_symbol: str | None = None
    cusip: str | None = None
    exchange: str | None = None
    coupon: float | None = None
    annual_amount: float | None = None
    par: float | None = None
    call_date: date | None = None
    maturity_date: date | None = None
    ipo_date: date | None = None
    distribution_dates: str | None = None
    frequency: int | None = None
    is_cumulative: bool = False
    is_tax_deductible: bool | None = None
    security_type: str | None = None
    issue_size: int | None = None
    rate_type: str | None = None
    seniority: str | None = None
    moodys_rating: str | None = None
    sp_rating: str | None = None
    errors: list[str] = field(default_factory=list)


def _convert_qol_ticker_to_symbol(qol_ticker: str) -> str:
    """
    Convert QOL ticker format to FMP/DB format.

    QOL uses:  FHN-H, BAC-L, GS-D, ALL-PH (some use P-prefix for preferred)
    DB uses:   FHNpH, BACpL, GSpD, ALLpH  (no dash, lowercase p separator)

    Rule: remove the '-', replace with lowercase 'p', but if the suffix already
    starts with 'P' (e.g. ALL-PH), strip that leading P first (ALL-PH → ALLpH).
    """
    ticker = qol_ticker.strip().upper()
    match = re.match(r"^([A-Z0-9]+)-([A-Z]+)$", ticker)
    if not match:
        return ticker
    base, suffix = match.group(1), match.group(2)
    if suffix.startswith("P") and len(suffix) > 1:
        # e.g. ALL-PH → ALLpH (strip leading P, add lowercase p, no dash)
        return f"{base}p{suffix[1:]}"
    return f"{base}p{suffix}"


def _parse_date(text: str | None) -> date | None:
    """Parse date from various QOL date string formats."""
    if not text:
        return None
    text = text.strip()
    if not text or text.lower() in {"n/a", "none", "perpetual", "-", ""}:
        return None
    formats = ["%m/%d/%Y", "%B %d, %Y", "%b %d, %Y", "%Y-%m-%d", "%m-%d-%Y"]
    for fmt in formats:
        try:
            from datetime import datetime
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    logger.debug("Could not parse QOL date: %r", text)
    return None


def _parse_issue_size(text: str | None) -> int | None:
    """
    Parse issue size from QOL prospectus text.

    Examples:
      '16.00 Million Shares' → 16_000_000
      '4,000,000 Shares'     → 4_000_000
      '500 Thousand Shares'  → 500_000
    """
    if not text:
        return None
    text = text.strip()
    million_match = re.search(r"([\d,\.]+)\s*million", text, re.IGNORECASE)
    if million_match:
        try:
            return int(float(million_match.group(1).replace(",", "")) * 1_000_000)
        except ValueError:
            pass
    thousand_match = re.search(r"([\d,\.]+)\s*thousand", text, re.IGNORECASE)
    if thousand_match:
        try:
            return int(float(thousand_match.group(1).replace(",", "")) * 1_000)
        except ValueError:
            pass
    digits_match = re.search(r"([\d,]+)\s*shares", text, re.IGNORECASE)
    if digits_match:
        try:
            return int(digits_match.group(1).replace(",", ""))
        except ValueError:
            pass
    return None


def _infer_frequency(dist_dates: str | None) -> int | None:
    """
    Infer payment frequency by counting distribution dates.

    QOL format: '1/10, 4/10, 7/10 & 10/10' → 4 (quarterly)
    Counts comma-separated + ampersand items.
    """
    if not dist_dates:
        return None
    text = dist_dates.replace("&", ",")
    parts = [p.strip() for p in text.split(",") if p.strip()]
    count = len(parts)
    if count in {1, 2, 4, 12}:
        return count
    return count if count > 0 else None


def _parse_float(text: str | None) -> float | None:
    if not text:
        return None
    text = text.strip().rstrip("%")
    try:
        return float(text.replace(",", ""))
    except (ValueError, TypeError):
        return None


def _normalize_text(el: Any) -> str:
    """Extract and normalize text from a BeautifulSoup element or string."""
    if el is None:
        return ""
    if hasattr(el, "get_text"):
        return el.get_text(" ", strip=True)
    return str(el).strip()


def _parse_detail_page(html: str, qol_ticker: str) -> QOLSecurityDetail:
    """
    Parse a QOL security detail page into QOLSecurityDetail.

    QOL pages use a table-based layout where most data lives in two places:
    1. A large introductory TD cell containing the full description text with
       inline labels like "Ticker Symbol: FHN-H  CUSIP: 320517840  Exchange: NYSE"
       and "Security Type: Traditional Preferred Stock".
    2. A compact data row with fixed-position cells (exchange, chart link, coupon,
       annual amount, liq pref, call price, call date, maturity, moody's/S&P/dated,
       distribution dates, tax rate indicator).
    """
    soup = BeautifulSoup(html, "html.parser")
    symbol = _convert_qol_ticker_to_symbol(qol_ticker)
    detail = QOLSecurityDetail(qol_ticker=qol_ticker, symbol=symbol)

    full_text = soup.get_text(" ", strip=True)

    # ── Company name ─────────────────────────────────────────────────────────
    # The large description TD starts with "Company Name  Series Description"
    # e.g. "First Horizon Corp 6.75% Dep Shares Non-Cumulative Preferred Stock, Series H"
    # followed by "Ticker Symbol: FHN-H"
    # The big-cell text has: "<Company Name...> Ticker Symbol: <ticker>"
    ticker_label_match = re.search(
        r"^(.+?)\s+Ticker Symbol:\s*" + re.escape(qol_ticker),
        full_text,
        re.IGNORECASE | re.DOTALL,
    )
    if ticker_label_match:
        # company name is in that big cell just before "Ticker Symbol:"
        # find the big description TD specifically
        for td in soup.find_all("td"):
            td_text = td.get_text(" ", strip=True)
            if f"Ticker Symbol: {qol_ticker}" in td_text and len(td_text) > 100:
                # company name is up to "Ticker Symbol:"
                name_match = re.match(
                    r"^(.+?)\s+Ticker Symbol:",
                    td_text,
                    re.DOTALL,
                )
                if name_match:
                    # The match may include navigation text; company name appears
                    # right before "Ticker Symbol:" and after the last long sentence.
                    # Heuristic: take the last non-empty line segment
                    raw_name = name_match.group(1).strip()
                    # Strip very long preamble (navigation menus) — take last ≤200 chars
                    if len(raw_name) > 250:
                        # The company name comes right before "Ticker Symbol:"
                        # Find it from the raw td text instead
                        lines = [s.strip() for s in re.split(r"[\n\r]+|(?<=\. )", td_text) if s.strip()]
                        for line in reversed(lines):
                            if "Ticker Symbol:" in line:
                                # extract the part before "Ticker Symbol:"
                                before = line[:line.index("Ticker Symbol:")].strip()
                                if before and len(before) > 5:
                                    raw_name = before
                                    break
                    detail.company_name = raw_name if len(raw_name) <= 200 else None
                break

    # ── Extract inline labels from the big description cell ──────────────────
    # "Ticker Symbol: FHN-H    CUSIP: 320517840    Exchange: NYSE  Security Type: ..."
    cusip_m = re.search(r"CUSIP:\s*([A-Z0-9]{6,10})", full_text, re.IGNORECASE)
    if cusip_m:
        detail.cusip = cusip_m.group(1).strip()

    exchange_m = re.search(r"Exchange:\s*([A-Z]{2,6})", full_text, re.IGNORECASE)
    if exchange_m:
        detail.exchange = exchange_m.group(1).strip()

    sec_type_m = re.search(
        r"Security Type:\s*([^\n\r]{5,80}?)(?=\s{2,}|\n|\r|QUANTUMONLINE|The \d|$)",
        full_text,
        re.IGNORECASE,
    )
    if sec_type_m:
        detail.security_type = sec_type_m.group(1).strip()[:80]

    # ── Data row: find the 7-cell summary row ───────────────────────────────
    # QOL renders TWO TRs: a big 39-cell TR with all details (skip it), and a
    # compact 7-cell TR: [NYSE Chart mega-cell] [Cpn $Ann] [$Par $Call]
    # [CallDate MatDate] [Moodys SP Dated] [DistDates ... Click] [YES/No]
    # Detect by looking for a short TR (≤10 cells) where the first cell is a
    # long (>50 char) combined cell and the remaining cells are short structured data.
    data_row_cells: list[str] = []
    _EXCHANGES = {"NYSE", "NASDAQ", "AMEX", "OTC", "NYSE MKT", "NYSE ARCA"}
    for tr in soup.find_all("tr"):
        tds = tr.find_all("td")
        if len(tds) < 4 or len(tds) > 12:
            continue
        texts = [t.get_text(" ", strip=True) for t in tds]
        # The compact data row: cell[0] is a mega-cell (>50 chars) starting with exchange
        first_cell_long = len(texts[0]) > 50 and any(texts[0].startswith(ex) for ex in _EXCHANGES)
        # OR: cells include the split-cell pattern "6.75% $1.6875"
        has_cpn_ann = any(re.match(r"^\d+\.?\d*%\s+\$[\d.]+", t) for t in texts)
        # And includes a ratings cell like "Ba2 BB 3/06/2026" or "NR NR 2/27/2026"
        has_ratings = any(re.match(r"^(Ba[1-3]|Baa[1-3]|[ABC][a-z+\-]*|NR|N/?R)\s+(AA|A[A+-]?|BBB?[+-]?|BB?[+-]?|B[+-]?|CCC|NR|N/?R)\s+\d{1,2}/\d{2}/\d{4}", t) for t in texts)
        if (first_cell_long or has_cpn_ann) and has_ratings:
            data_row_cells = texts
            break

    if data_row_cells:
        _parse_data_row(detail, data_row_cells)

    # ── Fallback: extract coupon/annual/par from description text ─────────────
    if detail.coupon is None:
        cpn_m = re.search(r"(\d+\.?\d*)\s*%\s*(?:per annum|fixed|coupon|preferred|deposit|series)", full_text, re.IGNORECASE)
        if cpn_m:
            detail.coupon = _parse_float(cpn_m.group(1))

    if detail.annual_amount is None:
        ann_m = re.search(r"\(\$?([\d.]+)\s+per annum", full_text, re.IGNORECASE)
        if ann_m:
            detail.annual_amount = _parse_float(ann_m.group(1))

    if detail.par is None:
        par_m = re.search(r"liquidation preference \$([\d.]+)", full_text, re.IGNORECASE)
        if par_m:
            detail.par = _parse_float(par_m.group(1))

    # ── Common stock symbol from "Go to Parent Company's Record (TICKER)" ────
    parent_m = re.search(r"Go to Parent Company's Record \(([A-Z0-9.]+)\)", full_text, re.IGNORECASE)
    if parent_m:
        parent_ticker = parent_m.group(1).strip().upper()
        if parent_ticker != qol_ticker.upper():
            detail.common_stock_symbol = parent_ticker
    else:
        # Fallback: find link with parent company pattern
        parent_link = soup.find("a", string=re.compile(r"parent company", re.IGNORECASE))
        if parent_link and hasattr(parent_link, "get"):
            href = parent_link.get("href", "")
            m = re.search(r"tickersymbol=([A-Z0-9.]+)&sopt=symbol", href, re.IGNORECASE)
            if m:
                parent_ticker = m.group(1).strip().upper()
                if parent_ticker != qol_ticker.upper():
                    detail.common_stock_symbol = parent_ticker

    # ── Cumulative ────────────────────────────────────────────────────────────
    if re.search(r"\bnon.cumulative\b", full_text, re.IGNORECASE):
        detail.is_cumulative = False
    elif re.search(r"\bcumulative\b", full_text, re.IGNORECASE):
        detail.is_cumulative = True

    # ── Rate type ─────────────────────────────────────────────────────────────
    if re.search(r"\bfixed.to.float\b|\bfixed-to-floating\b", full_text, re.IGNORECASE):
        detail.rate_type = "fixed-to-float"
    elif re.search(r"\bfloating\b|\bvariable.rate\b", full_text, re.IGNORECASE):
        detail.rate_type = "floating"
    else:
        detail.rate_type = "fixed"

    # ── Seniority ─────────────────────────────────────────────────────────────
    seniority_match = re.search(
        r"(junior to (all )?(senior )?(secured |unsecured )?debt|senior to common|"
        r"subordinated|senior unsecured|junior subordinated)",
        full_text, re.IGNORECASE,
    )
    if seniority_match:
        detail.seniority = seniority_match.group(0).strip()

    # ── Issue size ────────────────────────────────────────────────────────────
    # QOL prospectus line: "16.00 Million Shares @ $25/share" or "4,000,000 Shares @ $X"
    # Only match the prospectus filing line, not conversion rates like "0.4348 shares"
    issue_match = re.search(
        r"([\d,]+\.?\d*\s*(?:million|thousand)\s*shares|[\d,]{5,}\s*shares)",
        full_text, re.IGNORECASE,
    )
    if issue_match:
        size = _parse_issue_size(issue_match.group(1))
        if size and size >= 10_000:
            detail.issue_size = size

    return detail


def _parse_data_row(detail: QOLSecurityDetail, cells: list[str]) -> None:
    """
    Parse the compact summary data row cells into detail fields.

    QOL's data row lives in a <tr> that also contains the full description mega-cell.
    After stripping exchange, chart, and cells > 200 chars, the remaining cells are:
      [Cpn% $AnnAmt] [$LiqPref $CallPx] [CallDate/MatDate] [Moodys SP Dated]
      [optional: conversion rates row for mandatory convertibles]
      [DistDates ... Click] [YES/No]
    """
    # Remove the mega-cell (first cell >50 chars starting with exchange), exchange, chart,
    # and any other mega cells (>200 chars)
    clean_cells = []
    _EXCHANGES = {"NYSE", "NASDAQ", "AMEX", "OTC", "NYSE MKT", "NYSE ARCA"}
    first_mega_skipped = False
    for c in cells:
        c = c.strip()
        if not c:
            continue
        # Skip the leading mega summary cell (starts with exchange and is long)
        if not first_mega_skipped and len(c) > 50 and any(c.startswith(ex) for ex in _EXCHANGES):
            if not detail.exchange:
                # Extract exchange from start of mega cell
                for ex in _EXCHANGES:
                    if c.startswith(ex):
                        detail.exchange = ex
                        break
            first_mega_skipped = True
            continue
        if c.lower() == "chart":
            continue
        if c in _EXCHANGES:
            if not detail.exchange:
                detail.exchange = c
            continue
        if len(c) > 200:
            continue
        clean_cells.append(c)

    if not clean_cells:
        return

    idx = 0

    def _next() -> str:
        nonlocal idx
        if idx < len(clean_cells):
            v = clean_cells[idx]
            idx += 1
            return v
        return ""

    # Cell 0: "6.75% $1.6875" — coupon + annual
    cpn_ann = _next()
    cpn_ann_m = re.match(r"^([\d.]+)%\s+\$([\d.]+)", cpn_ann)
    if cpn_ann_m:
        detail.coupon = _parse_float(cpn_ann_m.group(1))
        detail.annual_amount = _parse_float(cpn_ann_m.group(2))
    else:
        na_ann_m = re.match(r"^N/?A\s+\$([\d.]+)", cpn_ann, re.IGNORECASE)
        if na_ann_m:
            detail.annual_amount = _parse_float(na_ann_m.group(1))

    # Cell 1: "$25.00 $25.00" or "$50.00 N/A" — liq pref + call price
    par_call = _next()
    par_m = re.match(r"^\$([\d.]+)", par_call)
    if par_m and not detail.par:
        detail.par = _parse_float(par_m.group(1))

    # Cell 2: call date / maturity e.g. "4/10/2031 None" or "Not Callable 2/15/2029"
    call_mat = _next()
    if call_mat:
        not_callable = re.search(r"Not Callable", call_mat, re.IGNORECASE)
        dates = re.findall(r"\d{1,2}/\d{1,2}/\d{4}", call_mat)
        if not_callable:
            if dates:
                detail.maturity_date = _parse_date(dates[0])
        else:
            if dates:
                detail.call_date = _parse_date(dates[0])
                if len(dates) > 1:
                    detail.maturity_date = _parse_date(dates[1])

    # Cell 3: ratings + IPO date "Ba2 BB 3/06/2026" or "NR NR 2/27/2026"
    ratings_dated = _next()
    if ratings_dated:
        parts = ratings_dated.split()
        date_parts = [p for p in parts if re.match(r"\d{1,2}/\d{2}/\d{4}", p)]
        if date_parts:
            detail.ipo_date = _parse_date(date_parts[-1])
        non_date = [p for p in parts if not re.match(r"\d{1,2}/\d{2}/\d{4}", p)]
        if len(non_date) >= 1 and non_date[0].upper() not in {"NR", "N/R", "NA", "N/A"}:
            detail.moodys_rating = non_date[0]
        if len(non_date) >= 2 and non_date[1].upper() not in {"NR", "N/R", "NA", "N/A"}:
            detail.sp_rating = non_date[1]

    # Remaining cells: skip any conversion-rate cells (contain "@"), look for
    # distribution dates (contain "/" date patterns or month names) and YES/No
    for c in clean_cells[idx:]:
        c_strip = c.strip()
        c_up = c_strip.upper()
        if c_up in {"YES", "NO"}:
            detail.is_tax_deductible = c_up == "YES"
        elif "@" in c_strip:
            continue  # conversion rate cell — skip
        elif re.search(r"\d+/\d+", c_strip) and not detail.distribution_dates:
            dist_clean = re.split(r"Click for", c_strip, flags=re.IGNORECASE)[0].strip()
            if dist_clean:
                detail.distribution_dates = dist_clean
                detail.frequency = _infer_frequency(dist_clean)


async def _login(client: httpx.AsyncClient) -> bool:
    """
    Authenticate with QOL via POST form submission.

    Returns True if login succeeded (session cookies set), False otherwise.
    """
    username = (settings.qol_username or "").strip()
    password = (settings.qol_password or "").strip()
    if not username or not password:
        logger.warning("QOL credentials not configured; cannot log in.")
        return False

    try:
        # GET the login page first to pick up any CSRF tokens / cookies
        resp = await client.get(_LOGIN_URL, timeout=_DEFAULT_TIMEOUT)
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("QOL login GET failed: %s", exc)
        return False

    # Post credentials
    try:
        resp = await client.post(
            _LOGIN_POST_URL,
            data={
                "acctname": username,
                "pswrd": password,
                "submit": "Login",
            },
            timeout=_DEFAULT_TIMEOUT,
            follow_redirects=True,
        )
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("QOL login POST failed: %s", exc)
        return False

    # Heuristic: if we're redirected to a member page or the word "logout" appears
    body = resp.text.lower()
    logged_in = "logout" in body or "log out" in body or "member" in body
    if not logged_in:
        logger.warning("QOL login: credentials may be invalid (no logout link found).")
    return logged_in


async def fetch_ipo_tickers() -> list[QOLIPOEntry]:
    """
    Scrape the QOL IPO list page and return a list of QOLIPOEntry objects.

    Requires valid QOL_USERNAME / QOL_PASSWORD in settings.
    Returns an empty list if login fails or page is unreachable.
    """
    async with httpx.AsyncClient(headers=_HEADERS, follow_redirects=True) as client:
        logged_in = await _login(client)
        if not logged_in:
            logger.error("QOL: cannot fetch IPO list — login failed.")
            return []

        try:
            resp = await client.get(_IPO_LIST_URL, timeout=_DEFAULT_TIMEOUT)
            resp.raise_for_status()
        except Exception as exc:
            logger.error("QOL: failed to fetch IPO list page: %s", exc)
            return []

        return _parse_ipo_list_page(resp.text)


def _parse_ipo_list_page(html: str) -> list[QOLIPOEntry]:
    """Parse the QOL IPO list page HTML and return ticker/name pairs."""
    soup = BeautifulSoup(html, "html.parser")
    entries: list[QOLIPOEntry] = []
    seen: set[str] = set()

    # QOL IPO list: each row has a ticker symbol link to the detail page
    for link in soup.find_all("a", href=re.compile(r"search\.cfm\?tickersymbol=", re.IGNORECASE)):
        href = link.get("href", "")
        m = re.search(r"tickersymbol=([A-Z0-9\-]+)&sopt=symbol", href, re.IGNORECASE)
        if not m:
            continue
        qol_ticker = m.group(1).strip().upper()
        if qol_ticker in seen:
            continue
        seen.add(qol_ticker)
        company_name = _normalize_text(link)
        if not company_name:
            parent_tr = link.find_parent("tr")
            if parent_tr:
                tds = parent_tr.find_all("td")
                for td in tds:
                    txt = _normalize_text(td)
                    if txt and txt.upper() != qol_ticker:
                        company_name = txt
                        break
        entries.append(QOLIPOEntry(qol_ticker=qol_ticker, company_name=company_name or ""))

    logger.info("QOL IPO list: found %d tickers.", len(entries))
    return entries


async def fetch_security_detail(qol_ticker: str) -> QOLSecurityDetail | None:
    """
    Fetch and parse a single QOL security detail page.

    Returns None if login or fetch fails.
    """
    async with httpx.AsyncClient(headers=_HEADERS, follow_redirects=True) as client:
        logged_in = await _login(client)
        if not logged_in:
            logger.error("QOL: cannot fetch detail for %s — login failed.", qol_ticker)
            return None
        return await _fetch_detail_with_client(client, qol_ticker)


async def _fetch_detail_with_client(
    client: httpx.AsyncClient, qol_ticker: str
) -> QOLSecurityDetail | None:
    """Fetch a detail page using an already-authenticated client."""
    url = f"{_DETAIL_URL}?tickersymbol={qol_ticker}&sopt=symbol"
    try:
        resp = await client.get(url, timeout=_DEFAULT_TIMEOUT)
        resp.raise_for_status()
    except Exception as exc:
        logger.warning("QOL: failed to fetch detail page for %s: %s", qol_ticker, exc)
        return None

    return _parse_detail_page(resp.text, qol_ticker)


async def fetch_all_ipo_details() -> list[QOLSecurityDetail]:
    """
    Fetch the IPO list then scrape each detail page in a single login session.

    Returns a list of parsed QOLSecurityDetail objects (skips failures).
    """
    async with httpx.AsyncClient(headers=_HEADERS, follow_redirects=True) as client:
        logged_in = await _login(client)
        if not logged_in:
            logger.error("QOL: cannot fetch IPO details — login failed.")
            return []

        try:
            resp = await client.get(_IPO_LIST_URL, timeout=_DEFAULT_TIMEOUT)
            resp.raise_for_status()
        except Exception as exc:
            logger.error("QOL: failed to fetch IPO list: %s", exc)
            return []

        entries = _parse_ipo_list_page(resp.text)
        if not entries:
            return []

        results: list[QOLSecurityDetail] = []
        for entry in entries:
            detail = await _fetch_detail_with_client(client, entry.qol_ticker)
            if detail is not None:
                if not detail.company_name:
                    detail.company_name = entry.company_name
                results.append(detail)

        return results
