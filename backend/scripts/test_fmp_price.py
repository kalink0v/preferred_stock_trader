"""
Step 17.3 verification script.

Fetch and print ABRpD latest price from Financial Modeling Prep (FMP).

Run from backend directory:
  python scripts/test_fmp_price.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.fmp_service import FMPService, FMPServiceError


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


def main() -> int:
    _load_env_file_into_process()

    try:
        service = FMPService()
        quote = service.fetch_latest_price("ABRpD")
    except FMPServiceError as exc:
        print(f"ERROR: {exc}")
        return 1

    print(
        "ABRpD latest price: "
        f"symbol={quote.symbol} "
        f"fmp_symbol={quote.fmp_symbol} "
        f"price={quote.price:.4f} "
        f"change={quote.change if quote.change is not None else 'n/a'} "
        f"change_pct={quote.change_pct if quote.change_pct is not None else 'n/a'} "
        f"timestamp={quote.timestamp.isoformat()} "
        f"source={quote.source}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
