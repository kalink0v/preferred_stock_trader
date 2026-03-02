"""
Step 17.8 verification script.

Triggers the scheduled fetch job once (forced) so we can validate wiring
without waiting for the cron schedule.

Run from backend directory:
  python scripts/test_price_scheduler_once.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobs.scheduler import run_scheduled_price_fetch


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
    await run_scheduled_price_fetch(force_run=True)
    print("Scheduled price fetch executed once (force_run=True).")
    return 0


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
