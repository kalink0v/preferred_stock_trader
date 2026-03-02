"""
Step 17.4 verification script.

Fetch latest prices for all securities using batched FMP requests (without
storing), then print summary counts and sample rows.

Run from backend directory:
  python scripts/test_fmp_batch.py

Optional env var:
  FMP_BATCH_SIZE=100
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobs.fetch_prices import fetch_prices_for_universe
from services.fmp_service import FMPServiceError


def _load_env_file_into_process() -> None:
    """
    Lightweight .env loader for local script usage.

    We only set keys that are not already present in process env, so explicit
    environment variables still win.
    """
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


async def _run() -> int:
    batch_size_raw = os.getenv("FMP_BATCH_SIZE", "").strip()
    batch_size = int(batch_size_raw) if batch_size_raw else 100

    try:
        result = await fetch_prices_for_universe(batch_size=batch_size)
    except FMPServiceError as exc:
        print(f"ERROR: {exc}")
        return 1

    if result.requested_symbols == 0:
        print("ERROR: No symbols found in securities table.")
        return 1

    success_count = result.fetched_quotes
    failure_count = len(result.missing_symbols)

    print(
        "FMP batched fetch result: "
        f"requested={result.requested_symbols} "
        f"batches={result.batch_count} "
        f"batch_size={result.batch_size} "
        f"succeeded={success_count} "
        f"failed={failure_count}"
    )

    print("\nSample successful quotes:")
    for quote in result.quotes[:10]:
        print(
            f"- {quote.symbol}: "
            f"{quote.price:.4f} "
            f"(fmp_symbol={quote.fmp_symbol})"
        )

    if result.errors:
        print("\nSample errors:")
        for error in result.errors[:10]:
            print(f"- ERROR: {error}")

    if result.missing_symbols:
        print("\nSample missing symbols:")
        for symbol in result.missing_symbols[:10]:
            print(f"- {symbol}")

    return 0 if success_count > 0 else 1


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
