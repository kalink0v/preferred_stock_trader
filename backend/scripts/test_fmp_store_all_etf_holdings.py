"""
Step 21.6 verification script.

Fetch and store ETF holdings snapshots for all 14 tracked ETFs.

Run from backend directory:
  python scripts/test_fmp_store_all_etf_holdings.py

Optional env vars:
  FMP_ETF_SNAPSHOT_DATE=2026-03-05
  FMP_ETF_LIST=PFF,PGX,FPE
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobs.fetch_etf_holdings import fetch_and_store_all_tracked_etf_holdings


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


def _parse_snapshot_date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Invalid FMP_ETF_SNAPSHOT_DATE '{value}'. Use YYYY-MM-DD.") from exc


def _parse_etf_list(value: str) -> list[str]:
    return [token.strip().upper() for token in value.split(",") if token.strip()]


async def _run() -> int:
    snapshot_raw = os.getenv("FMP_ETF_SNAPSHOT_DATE", "").strip()
    snapshot_date = _parse_snapshot_date(snapshot_raw) if snapshot_raw else date.today()
    etf_list_raw = os.getenv("FMP_ETF_LIST", "").strip()
    etf_symbols = _parse_etf_list(etf_list_raw) if etf_list_raw else None

    result = await fetch_and_store_all_tracked_etf_holdings(
        snapshot_date=snapshot_date,
        etf_symbols=etf_symbols,
    )

    print(
        "FMP all-ETF fetch+store result: "
        f"snapshot_date={result.snapshot_date.isoformat()} "
        f"requested_etfs={result.requested_etfs} "
        f"processed_etfs={result.processed_etfs} "
        f"failed_etfs={result.failed_etfs} "
        f"fetched={result.fetched_rows} "
        f"matched={result.matched_rows} "
        f"inserted={result.inserted_rows} "
        f"updated={result.updated_rows} "
        f"delta_rows={result.delta_rows} "
        f"unmatched={len(result.unmatched_symbols)} "
        f"errors={len(result.errors)}"
    )
    if result.errors:
        print("Sample errors:")
        for error in result.errors[:10]:
            print(f"- {error}")

    print("Per-ETF summary:")
    for etf_symbol, etf_result in sorted(result.per_etf.items()):
        print(
            f"- {etf_symbol}: fetched={etf_result.fetched_rows} "
            f"matched={etf_result.matched_rows} "
            f"inserted={etf_result.inserted_rows} "
            f"updated={etf_result.updated_rows} "
            f"delta_rows={etf_result.delta_rows} "
            f"unmatched={len(etf_result.unmatched_symbols)} "
            f"errors={len(etf_result.errors)}"
        )

    return 0 if result.processed_etfs > 0 and result.failed_etfs == 0 else 1


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
