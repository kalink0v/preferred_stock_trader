"""
Probe Invesco with curl_cffi (browser TLS fingerprint) to bypass Cloudflare.
"""
from __future__ import annotations
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

TICKERS = ["PGX"]

HOLDINGS_URL = (
    "https://www.invesco.com/us/financial-products/etfs/holdings/main/holdings/"
    "0?audienceType=Investor&action=download&ticker={ticker}"
)

def try_curl_cffi(ticker: str) -> None:
    try:
        from curl_cffi import requests as cffi_requests
    except ImportError:
        print("curl_cffi not installed")
        return

    url = HOLDINGS_URL.format(ticker=ticker)
    print(f"curl_cffi -> {url}")
    for impersonate in ("chrome124", "chrome110", "firefox117"):
        try:
            resp = cffi_requests.get(url, impersonate=impersonate, timeout=20)
            print(f"  [{impersonate}] status={resp.status_code} size={len(resp.content):,} type={resp.headers.get('content-type','?')}")
            if resp.status_code == 200 and len(resp.content) > 500:
                snippet = resp.content[:800].decode("utf-8", errors="replace")
                print(f"  First 800 chars:\n{snippet}\n")
                return
        except Exception as exc:
            print(f"  [{impersonate}] Error: {exc}")

if __name__ == "__main__":
    tickers = [t.upper() for t in sys.argv[1:]] if sys.argv[1:] else TICKERS
    for t in tickers:
        try_curl_cffi(t)
    print("Done.")
