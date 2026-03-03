"""
Step 21.3 verification script.

Fetch and print ETF holdings symbol count for PFF from Financial Modeling Prep (FMP).

Run from backend directory:
  python scripts/test_fmp_etf_holdings.py

Optional env vars:
  FMP_ETF_SYMBOL=PFF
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
    etf_symbol = os.getenv("FMP_ETF_SYMBOL", "PFF").strip().upper() or "PFF"

    try:
        service = FMPService()
        holdings = service.fetch_etf_holdings(etf_symbol)
    except FMPServiceError as exc:
        print(f"ERROR: {exc}")
        return 1

    symbol_count = len(holdings)
    print(f"{etf_symbol} holdings symbol count: {symbol_count}")

    if symbol_count > 0:
        sample = holdings[0]
        sample_shares = f"{sample.shares:.4f}" if sample.shares is not None else "n/a"
        sample_weight = f"{sample.weight_pct:.6f}" if sample.weight_pct is not None else "n/a"
        print(
            "sample holding: "
            f"symbol={sample.symbol} "
            f"name={sample.name or 'n/a'} "
            f"shares={sample_shares} "
            f"weight_pct={sample_weight}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
