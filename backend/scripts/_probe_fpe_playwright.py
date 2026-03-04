"""
Probe script for First Trust FPE ETF holdings page using Playwright.
Investigates whether there is an AJAX/JSON endpoint or if HTML parsing is needed.

Run from the backend directory:
  python scripts/_probe_fpe_playwright.py
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

BASE_URL = "https://www.ftportfolios.com"
FPE_PAGE = f"{BASE_URL}/Retail/Etf/EtfHoldings.aspx?Ticker=FPE"

intercepted_requests = []
intercepted_responses = []


def probe_fpe_page() -> None:
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            )
        )
        page = context.new_page()

        # Intercept network requests to find API calls
        def on_request(request):
            url = request.url
            if any(kw in url.lower() for kw in ['holding', 'download', 'csv', 'json', 'api', 'export', 'data']):
                intercepted_requests.append(f"[{request.method}] {url}")

        def on_response(response):
            url = response.url
            ct = response.headers.get('content-type', '')
            if any(kw in url.lower() for kw in ['holding', 'download', 'csv', 'json', 'api', 'export', 'data']):
                intercepted_responses.append(f"[{response.status}] {ct} {url}")

        page.on("request", on_request)
        page.on("response", on_response)

        print(f"Navigating to {FPE_PAGE}")
        page.goto(FPE_PAGE, wait_until="networkidle", timeout=60_000)
        print("Page loaded.")

        # Save page HTML
        html = page.content()
        out_path = Path(__file__).parent / "_fpe_page.html"
        out_path.write_text(html, encoding="utf-8")
        print(f"Saved HTML: {out_path} ({len(html)} chars)")

        # Print page title
        print(f"Page title: {page.title()}")

        # Print intercepted requests
        print(f"\nIntercepted API-like requests ({len(intercepted_requests)}):")
        for r in intercepted_requests[:30]:
            print(f"  {r}")

        print(f"\nIntercepted API-like responses ({len(intercepted_responses)}):")
        for r in intercepted_responses[:30]:
            print(f"  {r}")

        # Find the holdings table
        tables = page.locator("table")
        print(f"\nTables found: {tables.count()}")

        # Look for any download/export buttons
        btns = page.locator("a[href*='download'], a[href*='export'], a[href*='csv'], button:has-text('Download'), button:has-text('Export'), a:has-text('Download'), a:has-text('Export')")
        print(f"\nDownload/Export buttons: {btns.count()}")
        for i in range(min(btns.count(), 5)):
            btn = btns.nth(i)
            href = btn.get_attribute("href") or ""
            text = btn.inner_text()
            print(f"  [{i}] text='{text}' href='{href}'")

        # Look at all links for interesting patterns
        links = page.locator("a")
        print(f"\nAll links ({links.count()}):")
        for i in range(min(links.count(), 50)):
            lnk = links.nth(i)
            href = lnk.get_attribute("href") or ""
            if any(kw in href.lower() for kw in ['holding', 'download', 'csv', 'export', 'fund', 'etf']):
                text = lnk.inner_text()[:50]
                print(f"  href='{href}' text='{text}'")

        # Examine page HTML for useful patterns
        print(f"\nSearching HTML for AJAX/JSON patterns:")
        ajax_hits = re.findall(r'(?:\.ashx|\.asmx|WebService|PageMethod|ScriptManager)[^\n"\'<>]{0,120}', html, re.IGNORECASE)
        for h in ajax_hits[:20]:
            print(f"  {h[:120]}")

        # Check for UpdatePanel / __doPostBack (WebForms)
        print(f"\n__doPostBack: {'__doPostBack' in html}")
        print(f"UpdatePanel: {'UpdatePanel' in html}")
        print(f"ScriptManager: {'ScriptManager' in html}")

        # Look for any data source patterns
        datasource_hits = re.findall(r'(?:GetHoldings|getHoldings|FundHoldings|fundholdings|EtfData|etfdata)[^\n"\'<>]{0,100}', html, re.IGNORECASE)
        for h in datasource_hits[:20]:
            print(f"  datasource: {h[:100]}")

        # First 5 rows of any visible table to see structure
        row_cells = page.locator("table tr:nth-child(2) td")
        if row_cells.count() > 0:
            print(f"\nFirst table data row ({row_cells.count()} cells):")
            for i in range(min(row_cells.count(), 10)):
                print(f"  [{i}]: {row_cells.nth(i).inner_text()[:80]}")

        browser.close()


if __name__ == "__main__":
    probe_fpe_page()
    print("\nDone.")
