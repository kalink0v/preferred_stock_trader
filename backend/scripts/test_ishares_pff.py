"""
Test script for the iShares PFF holdings scraper.

Usage:
  cd backend
  python scripts/test_ishares_pff.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.ishares_service import fetch_ishares_holdings


def main() -> int:
    print("=" * 70)
    print("iShares PFF Holdings Scraper Test")
    print("=" * 70)

    result = fetch_ishares_holdings("PFF")

    print(f"\nETF Symbol:    {result.etf_symbol}")
    print(f"Snapshot Date: {result.snapshot_date}")
    print(f"Holdings:      {len(result.holdings)}")
    print(f"Raw Rows:      {result.raw_row_count}")
    print(f"Skipped:       {result.skipped_rows}")
    print(f"Errors:        {len(result.errors)}")

    if result.errors:
        print("\nERRORS:")
        for err in result.errors:
            print(f"  - {err}")
        return 1

    if not result.holdings:
        print("\nNO HOLDINGS PARSED — something went wrong.")
        return 1

    print(f"\n--- Top 15 Holdings (by weight) ---")
    sorted_holdings = sorted(
        result.holdings, key=lambda h: h.weight_pct or 0, reverse=True
    )
    print(f"{'Ticker':<10} {'Weight%':>8} {'Shares':>14} {'Market Value':>18} {'Name'}")
    print("-" * 80)
    for h in sorted_holdings[:15]:
        shares_str = f"{int(h.shares):,}" if h.shares is not None else "-"
        mv_str = f"${h.market_value:,.0f}" if h.market_value is not None else "-"
        weight_str = f"{h.weight_pct:.2f}" if h.weight_pct is not None else "-"
        print(f"{h.symbol:<10} {weight_str:>8} {shares_str:>14} {mv_str:>18} {h.name}")

    total_mv = sum(h.market_value for h in result.holdings if h.market_value and h.market_value > 0)
    total_weight = sum(h.weight_pct for h in result.holdings if h.weight_pct and h.weight_pct > 0)
    print(f"\nTotal Market Value (positive): ${total_mv:,.0f}")
    print(f"Total Weight (positive):       {total_weight:.2f}%")

    sectors = {}
    for h in result.holdings:
        s = h.sector or "Unknown"
        sectors[s] = sectors.get(s, 0) + 1
    print(f"\n--- Sector Breakdown ---")
    for sector, count in sorted(sectors.items(), key=lambda x: -x[1]):
        print(f"  {sector:<30} {count:>4} holdings")

    print(f"\n--- Sample holding object ---")
    sample = sorted_holdings[0]
    print(f"  symbol:      {sample.symbol}")
    print(f"  name:        {sample.name}")
    print(f"  shares:      {sample.shares}")
    print(f"  weight_pct:  {sample.weight_pct}")
    print(f"  market_value:{sample.market_value}")
    print(f"  sector:      {sample.sector}")
    print(f"  asset_class: {sample.asset_class}")
    print(f"  price:       {sample.price}")
    print(f"  exchange:    {sample.exchange}")
    print(f"  cusip:       {sample.cusip}")
    print(f"  isin:        {sample.isin}")

    print("\n" + "=" * 70)
    print("SUCCESS — iShares PFF scraper is working correctly.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    sys.exit(main())
