"""
Probe Invesco ETF holdings using Playwright (real Chromium browser).
Intercepts the download request to capture the CSV content.

Usage:
  cd backend
  python scripts/_probe_invesco_playwright.py
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TICKERS = ["PGX"]
HOLDINGS_URL_TMPL = (
    "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/"
    "0?audienceType=Investor&action=download&ticker={ticker}"
)
PRODUCT_URL_TMPL = (
    "https://www.invesco.com/us/financial-products/etfs/product-detail"
    "?audienceType=Investor&ticker={ticker}"
)


def probe(ticker: str) -> None:
    from playwright.sync_api import sync_playwright

    print(f"\n{'='*60}")
    print(f"Probing {ticker} via Playwright / Chromium")

    captured: list[bytes] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            accept_downloads=True,
        )
        page = context.new_page()

        # Intercept responses to capture CSV/xlsx data
        download_url = HOLDINGS_URL_TMPL.format(ticker=ticker)

        def on_response(response):
            if ticker.upper() in response.url and "download" in response.url:
                try:
                    body = response.body()
                    ctype = response.headers.get("content-type", "")
                    print(f"  Intercepted: {response.url[:80]}")
                    print(f"  Status: {response.status}  Type: {ctype}  Size: {len(body):,}")
                    if len(body) > 500:
                        captured.append(body)
                except Exception as exc:
                    print(f"  Body read error: {exc}")

        page.on("response", on_response)

        # Visit product page first (warms session)
        product_url = PRODUCT_URL_TMPL.format(ticker=ticker)
        print(f"  [1] Loading product page: {product_url}")
        try:
            page.goto(product_url, wait_until="domcontentloaded", timeout=30000)
            print(f"  Product page loaded. Title: {page.title()[:60]}")
        except Exception as exc:
            print(f"  Product page error: {exc}")

        # Navigate to holdings page and find the download button
        holdings_page = f"https://www.invesco.com/us/financial-products/etfs/holdings?audienceType=Investor&ticker={ticker}"
        print(f"\n  [2] Loading holdings page: {holdings_page}")
        try:
            page.goto(holdings_page, wait_until="networkidle", timeout=45000)
            print(f"  Holdings page loaded. Title: {page.title()[:60]}")
        except Exception as exc:
            print(f"  Holdings page load error (continuing): {exc}")

        # Look for download button
        print("\n  [3] Searching for download button...")
        # Try common button selectors
        selectors = [
            "a[href*='action=download']",
            "button:has-text('Download')",
            "a:has-text('Download')",
            "[data-action='download']",
            "a[download]",
            "button[class*='download']",
            "a[class*='download']",
        ]
        found_selector = None
        for sel in selectors:
            try:
                count = page.locator(sel).count()
                if count > 0:
                    print(f"  Found {count} element(s) matching: {sel}")
                    found_selector = sel
            except Exception:
                pass

        # Also dump all links containing 'download' or 'xlsx' or 'csv'
        links = page.eval_on_selector_all(
            "a[href]",
            "els => els.map(e => ({href: e.href, text: e.textContent.trim().slice(0,50)}))"
        )
        dl_links = [l for l in links if any(k in l['href'].lower() for k in ['download', 'xlsx', 'csv', 'action='])]
        if dl_links:
            print(f"  Download-related links found ({len(dl_links)}):")
            for l in dl_links[:10]:
                print(f"    {l['text']!r:30s} => {l['href'][:100]}")
        else:
            print("  No obvious download links found on page.")
            print(f"  Page URL: {page.url}")

        # Dismiss the country/audience splash overlay if present
        print(f"\n  [3b] Dismissing country-splash overlay if present...")
        try:
            splash = page.locator(".country-splash")
            if splash.count() > 0:
                print("  Country-splash detected. Clicking 'Individual Investor'...")
                # Click the individual investor option
                investor_btn = page.locator(".icon-IndividualInvestor").first
                if investor_btn.count() > 0:
                    investor_btn.click()
                    page.wait_for_timeout(2000)
                    print("  Clicked Individual Investor.")
                else:
                    # Try any confirm/accept button
                    for sel in ["button:has-text('Continue')", "button:has-text('Confirm')", "button:has-text('Accept')", ".country-splash button"]:
                        btns = page.locator(sel)
                        if btns.count() > 0:
                            btns.first.click()
                            page.wait_for_timeout(2000)
                            print(f"  Clicked: {sel}")
                            break
            else:
                print("  No splash detected.")
        except Exception as exc:
            print(f"  Splash dismiss error (continuing): {exc}")

        # Click the download button
        print(f"\n  [4] Clicking download button...")
        try:
            with page.expect_download(timeout=30000) as dl_info:
                # Try the button with download class
                btn = page.locator("button[class*='download']").first
                print(f"  Button text: {btn.text_content()[:60]!r}")
                btn.click()

            download = dl_info.value
            print(f"  Download filename: {download.suggested_filename}")
            out_path = Path(f"reports/invesco_{ticker}_raw")
            out_path.parent.mkdir(exist_ok=True)
            download.save_as(str(out_path))
            content = out_path.read_bytes()
            print(f"  Saved {len(content):,} bytes to {out_path}")
            _inspect_content(ticker, content)
        except Exception as exc:
            print(f"  Button click error: {exc}")
            # Take screenshot for debugging
            page.screenshot(path=f"reports/invesco_{ticker}_screenshot.png")
            print(f"  Screenshot saved to reports/invesco_{ticker}_screenshot.png")

        browser.close()

    # Check intercepted responses
    if captured:
        print(f"\n  Captured {len(captured)} response(s).")
        for c in captured:
            _inspect_content(ticker, c)


def _inspect_content(ticker: str, content: bytes) -> None:
    if content[:4] == b"PK\x03\x04":
        print("  => xlsx detected")
        import openpyxl, io
        wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        print(f"  Rows: {len(rows)}")
        for i, row in enumerate(rows[:10]):
            print(f"    [{i}] {[str(c)[:25] if c else None for c in row]}")
        wb.close()
    else:
        try:
            text = content.decode("utf-8", errors="replace")
            lines = text.splitlines()
            print(f"  => text/CSV, {len(lines)} lines")
            for i, line in enumerate(lines[:12]):
                print(f"    [{i:02d}] {line[:130]}")
        except Exception:
            print(f"  => binary, first 200: {content[:200]}")


if __name__ == "__main__":
    tickers = [t.upper() for t in sys.argv[1:]] if sys.argv[1:] else TICKERS
    for t in tickers:
        probe(t)
    print("\nDone.")
