"""Inspect the aaData JSON endpoint that powers the holdings table."""
import httpx
import json
import sys

url = "https://www.ishares.com/us/products/239826/ishares-us-preferred-stock-etf/1467271812596.ajax?tab=all&fileType=json"
headers = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.ishares.com/us/products/239826/ishares-us-preferred-stock-etf",
    "Accept": "application/json, */*",
}
r = httpx.get(url, headers=headers, timeout=30, follow_redirects=True)
data = json.loads(r.content.decode("utf-8-sig", errors="replace"))

rows = data["aaData"]
out = sys.stdout.buffer

out.write(f"Total rows: {len(rows)}\n".encode())

# First row
first = rows[0]
out.write(f"Type of first row: {type(first).__name__}\n".encode())
if isinstance(first, list):
    out.write(f"Num columns: {len(first)}\n".encode())
    for i, v in enumerate(first):
        out.write(f"  col[{i}]: {str(v)[:120]}\n".encode("utf-8"))
elif isinstance(first, dict):
    out.write(f"Keys: {list(first.keys())}\n".encode())
    for k, v in first.items():
        out.write(f"  {k}: {str(v)[:120]}\n".encode("utf-8"))

# Save full JSON for further inspection
with open(r"c:\Users\kalin\CursorAI-Projects\Preferred_Stock_Trader_WEBAPP\backend\reports\pff_ishares_aadata.json", "wb") as f:
    f.write(r.content)
out.write(b"\nSaved full JSON to reports/pff_ishares_aadata.json\n")
