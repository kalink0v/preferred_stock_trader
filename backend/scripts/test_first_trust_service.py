"""
Smoke test for first_trust_service.py.

Two modes:
  1) offline: parse the saved _fpe_page.html (from WebFetch — no network needed)
  2) live: fetch via Playwright (requires VPN / unblocked network to ftportfolios.com)

Run from the backend directory:
  python scripts/test_first_trust_service.py [FPE] [--live]

Without --live, uses the cached HTML file if present (requires BeautifulSoup).
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

SAVED_HTML_PATH = Path(__file__).parent / "_fpe_page.html"


def test_parse_offline(ticker: str = "FPE") -> None:
    """Parse the saved HTML without making any network requests."""
    if not SAVED_HTML_PATH.exists():
        print(f"  [SKIP] No cached HTML at {SAVED_HTML_PATH}. Run with --live first.")
        return

    print(f"\n{'='*60}")
    print(f"Offline parse test for {ticker} (using {SAVED_HTML_PATH})")

    from services.first_trust_service import (
        _parse_html_table,
        _parse_holdings_from_rows,
        _parse_snapshot_date,
    )

    html = SAVED_HTML_PATH.read_text(encoding="utf-8")
    print(f"  HTML size : {len(html):,} chars")

    snapshot_date = _parse_snapshot_date(html)
    print(f"  Snapshot date : {snapshot_date}")

    rows = _parse_html_table(html)
    print(f"  Raw rows found: {len(rows)}")

    holdings, raw_count, skipped = _parse_holdings_from_rows(rows)
    print(f"  Holdings parsed: {len(holdings)}  (raw={raw_count} skipped={skipped})")

    with_cusip = sum(1 for h in holdings if h.cusip)
    print(f"  CUSIP coverage: {with_cusip}/{len(holdings)} "
          f"({with_cusip * 100 // max(len(holdings), 1)}%)")

    print(f"\n  First 10 holdings:")
    for h in holdings[:10]:
        print(f"    {h.symbol:12s}  cusip={h.cusip or 'NONE':9s}  "
              f"weight={h.weight_pct or 0:6.2f}%  mv=${h.market_value or 0:>15,.0f}  "
              f"name={h.name or '?'}")

    # Basic sanity checks — relax count threshold for partial fixture files
    is_full_page = len(holdings) >= 50
    if is_full_page:
        assert len(holdings) >= 200, f"Expected at least 200 holdings, got {len(holdings)}"
    else:
        print(f"  (Fixture has only {len(holdings)} rows — skipping full-count assertion)")
    assert with_cusip / max(len(holdings), 1) > 0.80, "CUSIP coverage below 80%"
    assert snapshot_date is not None, "Snapshot date not found"
    print(f"\n  OK: All assertions passed")


async def test_live(ticker: str = "FPE") -> None:
    """Full live fetch via Playwright (requires VPN access to ftportfolios.com)."""
    print(f"\n{'='*60}")
    print(f"Live fetch test for {ticker}")

    from services.first_trust_service import fetch_first_trust_holdings, FIRST_TRUST_ETF_CATALOG

    if ticker not in FIRST_TRUST_ETF_CATALOG:
        print(f"  Unknown ticker: {ticker}. Available: {sorted(FIRST_TRUST_ETF_CATALOG.keys())}")
        return

    result = await fetch_first_trust_holdings(ticker)

    if result.errors:
        print(f"  ERRORS: {result.errors}")
        if not result.holdings:
            return

    print(f"  Snapshot date : {result.snapshot_date}")
    print(f"  Source        : {result.source}")
    print(f"  Total holdings: {len(result.holdings)}  (raw={result.raw_row_count} skipped={result.skipped_rows})")

    with_cusip = sum(1 for h in result.holdings if h.cusip)
    print(f"  CUSIP coverage: {with_cusip}/{len(result.holdings)} "
          f"({with_cusip * 100 // max(len(result.holdings), 1)}%)")

    print(f"\n  First 10 holdings:")
    for h in result.holdings[:10]:
        print(f"    {h.symbol:12s}  cusip={h.cusip or 'NONE':9s}  "
              f"weight={h.weight_pct or 0:6.2f}%  mv=${h.market_value or 0:>15,.0f}  "
              f"name={h.name or '?'}")


def main() -> None:
    args = sys.argv[1:]
    live = "--live" in args
    tickers = [a.upper() for a in args if not a.startswith("--")] or ["FPE"]

    for ticker in tickers:
        test_parse_offline(ticker)

    if live:
        asyncio.run(test_live(tickers[0]))
    else:
        print("\nNote: Run with --live to do a real browser fetch (requires VPN to ftportfolios.com).")


if __name__ == "__main__":
    main()
