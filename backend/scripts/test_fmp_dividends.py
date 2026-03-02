"""
Step 19.1 verification script.

Fetch and print recent ABRpD dividend history from Financial Modeling Prep (FMP).

Run from backend directory:
  python scripts/test_fmp_dividends.py

Optional env vars:
  FMP_DIVIDEND_SYMBOL=ABRpD
  FMP_DIVIDEND_LIMIT=12
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.fmp_service import FMPService, FMPServiceError


def _load_env_file_into_process() -> None:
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
    symbol = os.getenv("FMP_DIVIDEND_SYMBOL", "ABRpD").strip() or "ABRpD"
    limit_raw = os.getenv("FMP_DIVIDEND_LIMIT", "").strip()
    limit = int(limit_raw) if limit_raw else 12

    try:
        service = FMPService()
        dividends = service.fetch_dividends(symbol, limit=limit)
    except FMPServiceError as exc:
        print(f"ERROR: {exc}")
        return 1

    if not dividends:
        print(f"No dividend history returned for {symbol}.")
        return 1

    print(f"{symbol} dividend history (showing {len(dividends)} rows):")
    for div in dividends:
        ex_date = div.ex_date.isoformat() if div.ex_date else "n/a"
        pay_date = div.payment_date.isoformat() if div.payment_date else "n/a"
        declared = div.declaration_date.isoformat() if div.declaration_date else "n/a"
        amount = f"{div.amount:.6f}" if div.amount is not None else "n/a"
        print(
            f"- ex_date={ex_date} payment_date={pay_date} "
            f"declared_date={declared} amount={amount} "
            f"frequency={div.frequency or 'n/a'} "
            f"frequency_per_year={div.frequency_per_year or 'n/a'}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
