"""
Probe all three Invesco ETFs (PGX, PGF, VRP) via Playwright.
Documents column format, row count, CUSIP coverage, as-of date.

Usage:
  cd backend
  python scripts/_probe_invesco_all.py
"""
from __future__ import annotations
import sys, csv, io, re
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# Map ticker -> Invesco product page slug (from the redirect URL we observed)
ETF_SLUGS = {
    "PGX": "invesco-preferred-etf",
    "PGF": "invesco-financial-preferred-etf",
    "VRP": "invesco-variable-rate-preferred-etf",
}


def probe_all() -> None:
    from playwright.sync_api import sync_playwright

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
        splash_dismissed = False

        for ticker, slug in ETF_SLUGS.items():
            print(f"\n{'='*60}")
            print(f"Probing {ticker} (slug: {slug})")

            holdings_url = f"https://www.invesco.com/us/financial-products/etfs/holdings?audienceType=Investor&ticker={ticker}"
            print(f"  Loading: {holdings_url}")
            page.goto(holdings_url, wait_until="networkidle", timeout=45000)

            # Dismiss splash on first ETF only (cookie persists)
            if not splash_dismissed:
                splash = page.locator(".country-splash")
                if splash.count() > 0:
                    print("  Dismissing country-splash...")
                    investor_btn = page.locator(".icon-IndividualInvestor").first
                    if investor_btn.count() > 0:
                        investor_btn.click()
                        page.wait_for_timeout(2000)
                        splash_dismissed = True
                        print("  Splash dismissed.")

            # Click the Export data button
            print("  Clicking 'Export data' button...")
            try:
                with page.expect_download(timeout=30000) as dl_info:
                    btn = page.locator("button[class*='download']").first
                    btn.click()

                dl = dl_info.value
                print(f"  Filename: {dl.suggested_filename}")
                out = Path(f"reports/invesco_{ticker}.csv")
                out.parent.mkdir(exist_ok=True)
                dl.save_as(str(out))
                content = out.read_bytes().decode("utf-8-sig", errors="replace")
                _analyze(ticker, content)

            except Exception as exc:
                print(f"  ERROR: {exc}")

        browser.close()


def _analyze(ticker: str, content: str) -> None:
    lines = content.splitlines()
    # Find as-of date
    as_of = "unknown"
    for line in reversed(lines):
        m = re.search(r"as of (\d{4}-\d{2}-\d{2})", line)
        if m:
            as_of = m.group(1)
            break

    # Parse CSV
    data_lines = [l for l in lines if l and not l.startswith("#")]
    reader = csv.DictReader(io.StringIO("\n".join(data_lines)))
    rows = list(reader)

    # Check CUSIP coverage
    cusips = [r.get("CUSIP", "").strip() for r in rows if r.get("CUSIP", "").strip() and r.get("CUSIP", "").strip() not in ("--", "")]
    no_cusip = [r.get("Ticker", "?") for r in rows if not r.get("CUSIP", "").strip() or r.get("CUSIP", "") in ("--", "")]

    print(f"\n  Results for {ticker}:")
    print(f"    As-of date : {as_of}")
    print(f"    Total rows : {len(rows)}")
    print(f"    With CUSIP : {len(cusips)} ({len(cusips)*100//max(len(rows),1)}%)")
    print(f"    No CUSIP   : {len(no_cusip)} — {no_cusip[:5]}")
    print(f"    Columns    : {list(rows[0].keys()) if rows else []}")
    print(f"\n    Sample (first 3 rows):")
    for row in rows[:3]:
        print(f"      {dict(row)}")


if __name__ == "__main__":
    probe_all()
    print("\nDone.")
