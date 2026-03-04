"""
Probe script: Download Invesco holdings file for PGX, PGF, VRP and inspect structure.

Usage:
  cd backend
  python scripts/_probe_invesco.py
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import httpx

TICKERS = ["PGX", "PGF", "VRP"]

DOWNLOAD_URLS = [
    "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0"
    "?audienceType=Investor&action=download&ticker={ticker}",
    "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0"
    "?audienceType=Advisor&action=download&ticker={ticker}",
    "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/0"
    "?audienceType=Institutional&action=download&ticker={ticker}",
]

PRODUCT_PAGE = (
    "https://www.invesco.com/us/financial-products/etfs/product-detail"
    "?audienceType=Investor&ticker={ticker}"
)

BASE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/122.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def probe_ticker(ticker: str) -> None:
    print(f"\n{'='*60}")
    print(f"Probing {ticker}")

    product_url = PRODUCT_PAGE.format(ticker=ticker)

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        # Warm up session via product page to pick up cookies
        print(f"  [1] Warming up via: {product_url}")
        try:
            warm = client.get(product_url, headers={**BASE_HEADERS, "Accept": "text/html,*/*"})
            print(f"      Status: {warm.status_code}  Cookies: {len(client.cookies)} set")
        except Exception as exc:
            print(f"      Warmup failed: {exc}")

        # Try each download URL variant
        for tmpl in DOWNLOAD_URLS:
            dl_url = tmpl.format(ticker=ticker)
            print(f"\n  [2] Trying: {dl_url}")
            try:
                resp = client.get(
                    dl_url,
                    headers={
                        **BASE_HEADERS,
                        "Referer": product_url,
                        "Accept": (
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,"
                            "application/vnd.ms-excel,*/*"
                        ),
                    },
                )
            except Exception as exc:
                print(f"      Failed: {exc}")
                continue

            print(f"      Status : {resp.status_code}")
            print(f"      C-Type : {resp.headers.get('content-type', 'N/A')}")
            print(f"      C-Disp : {resp.headers.get('content-disposition', 'N/A')}")
            print(f"      Size   : {len(resp.content):,} bytes")

            if resp.status_code == 200 and len(resp.content) > 1000:
                _classify_and_inspect(ticker, resp.content)
                return
            else:
                snippet = resp.content[:200]
                try:
                    print(f"      Body   : {snippet.decode('utf-8', errors='replace')[:200]}")
                except Exception:
                    print(f"      Body   : {snippet}")

    print(f"\n  All download attempts failed for {ticker}.")


def _classify_and_inspect(ticker: str, content: bytes) -> None:
    # xlsx: PK zip magic bytes
    if content[:4] == b"PK\x03\x04":
        print("      => Excel xlsx")
        _inspect_xlsx(ticker, content)
        return
    # xls: Compound Document magic bytes
    if content[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        print("      => Excel xls (old format)")
        _inspect_xls(ticker, content)
        return
    # Text / CSV
    try:
        text = content.decode("utf-8", errors="replace")
        if "," in text[:500] or "\t" in text[:500]:
            print("      => CSV/TSV text")
            for i, line in enumerate(text.splitlines()[:12]):
                print(f"        [{i:02d}] {line[:130]}")
            return
    except Exception:
        pass
    print(f"      => Unknown. First 300 bytes: {content[:300]}")


def _inspect_xlsx(ticker: str, content: bytes) -> None:
    try:
        import openpyxl
    except ImportError:
        print("      openpyxl not installed")
        _save_file(ticker, content, ".xlsx")
        return

    wb = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    print(f"      Sheets: {wb.sheetnames}")
    ws = wb.active
    all_rows = list(ws.iter_rows(values_only=True))
    print(f"      Total rows: {len(all_rows)}")

    # Dump first 20 rows raw
    print("\n      First 20 rows (raw):")
    for i, row in enumerate(all_rows[:20]):
        cells = [str(c)[:28] if c is not None else "~" for c in row]
        print(f"        [{i:02d}] {cells}")

    wb.close()


def _inspect_xls(ticker: str, content: bytes) -> None:
    try:
        import xlrd
    except ImportError:
        print("      xlrd not installed")
        _save_file(ticker, content, ".xls")
        return

    wb = xlrd.open_workbook(file_contents=content)
    ws = wb.sheet_by_index(0)
    print(f"      Sheets: {wb.sheet_names()}  Rows: {ws.nrows}")
    for i in range(min(20, ws.nrows)):
        cells = [str(ws.cell_value(i, j))[:28] for j in range(ws.ncols)]
        print(f"        [{i:02d}] {cells}")


def _save_file(ticker: str, content: bytes, ext: str) -> None:
    out = Path(f"reports/invesco_{ticker}{ext}")
    out.parent.mkdir(exist_ok=True)
    out.write_bytes(content)
    print(f"      Saved to {out} for manual inspection.")


if __name__ == "__main__":
    tickers = [t.upper() for t in sys.argv[1:]] if sys.argv[1:] else TICKERS
    for t in tickers:
        probe_ticker(t)
    print("\nDone.")
