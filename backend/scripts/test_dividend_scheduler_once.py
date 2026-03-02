"""
Step 19.3 verification script.

Triggers the scheduled dividend job once so we can validate scheduler wiring
without waiting for the daily cron schedule.

Run from backend directory:
  python scripts/test_dividend_scheduler_once.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobs.scheduler import run_scheduled_dividend_fetch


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


async def _run() -> int:
    symbol_limit_raw = os.getenv("DIVIDEND_SYMBOL_LIMIT", "").strip()
    per_symbol_limit_raw = os.getenv("DIVIDEND_HISTORY_LIMIT", "").strip()
    symbol_limit = int(symbol_limit_raw) if symbol_limit_raw else 10
    per_symbol_limit = int(per_symbol_limit_raw) if per_symbol_limit_raw else 12

    await run_scheduled_dividend_fetch(
        symbol_limit=symbol_limit,
        per_symbol_limit=per_symbol_limit,
    )
    print(
        "Scheduled dividend fetch executed once "
        f"(symbol_limit={symbol_limit}, per_symbol_limit={per_symbol_limit})."
    )
    return 0


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
