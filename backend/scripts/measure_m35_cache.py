"""
Measure screener/security endpoint latency before vs after Redis caching.

Usage:
    python scripts/measure_m35_cache.py
    python scripts/measure_m35_cache.py --base-url http://127.0.0.1:8000 --symbol ABRPD
"""

from __future__ import annotations

import argparse
import asyncio
import sys
import time
from pathlib import Path

import httpx

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from services.api_cache import invalidate_securities_cache


def _pct_improvement(first_ms: float, second_ms: float) -> float:
    if first_ms <= 0:
        return 0.0
    return ((first_ms - second_ms) / first_ms) * 100.0


async def _timed_get(client: httpx.AsyncClient, path: str, *, params: dict[str, object] | None = None):
    started = time.perf_counter()
    response = await client.get(path, params=params)
    elapsed_ms = (time.perf_counter() - started) * 1000.0
    response.raise_for_status()
    return elapsed_ms, response


async def main() -> None:
    parser = argparse.ArgumentParser(description="Measure Milestone 35 Redis cache timings.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000", help="Backend base URL.")
    parser.add_argument("--symbol", help="Optional symbol for detail endpoint benchmark.")
    args = parser.parse_args()

    invalidate_securities_cache()

    async with httpx.AsyncClient(base_url=args.base_url, timeout=30.0) as client:
        symbol = (args.symbol or "").strip().upper()
        if not symbol:
            _, discovery_response = await _timed_get(
                client,
                "/api/securities",
                params={"page": 1, "limit": 1, "sort": "symbol", "order": "asc"},
            )
            rows = discovery_response.json().get("data", [])
            if not rows:
                raise RuntimeError("No securities returned from /api/securities; cannot benchmark cache.")
            symbol = rows[0]["symbol"]

        invalidate_securities_cache([symbol])

        screener_params = {"page": 1, "limit": 50, "sort": "symbol", "order": "asc"}
        screener_first_ms, screener_first = await _timed_get(client, "/api/securities", params=screener_params)
        screener_second_ms, screener_second = await _timed_get(client, "/api/securities", params=screener_params)

        detail_first_ms, detail_first = await _timed_get(client, f"/api/securities/{symbol}")
        detail_second_ms, detail_second = await _timed_get(client, f"/api/securities/{symbol}")

    print(f"Screener symbol sample: {symbol}")
    print(
        "GET /api/securities -> "
        f"first={screener_first_ms:.2f}ms ({screener_first.headers.get('X-Cache', '?')}), "
        f"second={screener_second_ms:.2f}ms ({screener_second.headers.get('X-Cache', '?')}), "
        f"improvement={_pct_improvement(screener_first_ms, screener_second_ms):.1f}%"
    )
    print(
        f"GET /api/securities/{symbol} -> "
        f"first={detail_first_ms:.2f}ms ({detail_first.headers.get('X-Cache', '?')}), "
        f"second={detail_second_ms:.2f}ms ({detail_second.headers.get('X-Cache', '?')}), "
        f"improvement={_pct_improvement(detail_first_ms, detail_second_ms):.1f}%"
    )


if __name__ == "__main__":
    asyncio.run(main())
