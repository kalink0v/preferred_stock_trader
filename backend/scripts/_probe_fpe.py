"""
Probe script for First Trust FPE ETF holdings page.
Investigates whether there is an AJAX/JSON endpoint or if HTML parsing is needed.

Run from the backend directory:
  python scripts/_probe_fpe.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE_URL = "https://www.ftportfolios.com"
FPE_PAGE = f"{BASE_URL}/Retail/Etf/EtfHoldings.aspx?Ticker=FPE"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def probe_main_page(client: httpx.Client) -> str:
    print(f"\n{'='*60}")
    print(f"Fetching: {FPE_PAGE}")
    resp = client.get(FPE_PAGE, headers=HEADERS)
    print(f"Status: {resp.status_code}")
    print(f"Content-Type: {resp.headers.get('content-type', '?')}")
    print(f"Length: {len(resp.text)}")

    text = resp.text

    # Look for AJAX/JSON/download endpoint patterns
    # ScriptManager, UpdatePanel, webservice calls
    ws_patterns = re.findall(r'WebService\.([A-Za-z]+)', text)
    print(f"\nWebService calls: {ws_patterns[:20]}")

    # Look for .aspx, .asmx, or .ashx endpoint patterns
    aspx_refs = re.findall(r'["\']([^"\']*(?:Holdings|ETF|Download|Export)[^"\']*\.(?:aspx|asmx|ashx|json|csv))["\']', text, re.IGNORECASE)
    print(f"\nASPX/ASMX/ASHX refs: {aspx_refs[:20]}")

    # Look for API or ajax endpoint URLs
    api_refs = re.findall(r'(?:url|href|action)\s*[:=]\s*["\']([^"\']{5,150})["\']', text, re.IGNORECASE)
    for ref in api_refs[:30]:
        if any(kw in ref.lower() for kw in ['holding', 'download', 'export', 'csv', 'json', 'api']):
            print(f"  API ref: {ref}")

    # Look for download button
    download_btns = re.findall(r'(?:download|export|csv)[^<>"\']{0,80}', text, re.IGNORECASE)
    print(f"\nDownload/Export hints (first 10):")
    for d in download_btns[:10]:
        print(f"  {d[:100]}")

    # Check for __VIEWSTATE (classic WebForms)
    has_viewstate = '__VIEWSTATE' in text
    has_eventvalidation = '__EVENTVALIDATION' in text
    print(f"\nASP.NET WebForms: VIEWSTATE={has_viewstate}, EVENTVALIDATION={has_eventvalidation}")

    # Look for table/grid with holdings data
    table_count = text.count('<table')
    print(f"Tables: {table_count}")

    # Find any holdings-related elements
    holding_patterns = re.findall(r'(?:cusip|isin|ticker|symbol)[^<>"\']{0,80}', text, re.IGNORECASE)
    print(f"\nHolding-related patterns (first 10):")
    for p in holding_patterns[:10]:
        print(f"  {p[:100]}")

    return text


def probe_potential_endpoints(client: httpx.Client) -> None:
    """Try known First Trust download/API patterns."""
    candidates = [
        f"{BASE_URL}/Retail/Etf/EtfHoldings.aspx?Ticker=FPE&download=true",
        f"{BASE_URL}/Retail/Etf/EtfHoldings.aspx?Ticker=FPE&fileType=csv",
        f"{BASE_URL}/Common/Etf/Holdings.aspx?Ticker=FPE",
        f"{BASE_URL}/api/etf/holdings?ticker=FPE",
        f"{BASE_URL}/api/Retail/Etf/Holdings/FPE",
        f"{BASE_URL}/Retail/fund/EtfHoldings.aspx?Ticker=FPE",
        f"{BASE_URL}/Retail/Etf/EtfHoldingsDownload.aspx?Ticker=FPE",
        f"{BASE_URL}/Retail/ETF/EtfHoldingsDownload.aspx?Ticker=FPE",
    ]
    print(f"\n{'='*60}")
    print("Probing candidate endpoints:")
    for url in candidates:
        try:
            r = client.get(url, headers=HEADERS)
            ct = r.headers.get("content-type", "?")
            print(f"  [{r.status_code}] {url[:80]}")
            print(f"         Content-Type: {ct}  Length: {len(r.text)}")
            if r.status_code == 200 and len(r.text) > 200:
                snippet = r.text[:200].replace('\n', ' ')
                print(f"         Preview: {snippet}")
        except Exception as e:
            print(f"  [ERR] {url[:80]} -> {e}")


if __name__ == "__main__":
    with httpx.Client(follow_redirects=True, timeout=30) as client:
        page_html = probe_main_page(client)
        probe_potential_endpoints(client)

        # Save page HTML for inspection
        out_path = Path(__file__).parent / "_fpe_page.html"
        out_path.write_text(page_html, encoding="utf-8")
        print(f"\nPage HTML saved to: {out_path}")
