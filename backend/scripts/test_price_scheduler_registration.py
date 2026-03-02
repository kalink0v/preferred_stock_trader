"""
Step 17.8 helper: verify scheduler job registration.

Run from backend directory:
  python scripts/test_price_scheduler_registration.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobs.scheduler import start_scheduler, stop_scheduler
import jobs.scheduler as scheduler_module


async def _run() -> int:
    start_scheduler()
    job = scheduler_module._scheduler.get_job("fetch_prices_market_hours")  # noqa: SLF001
    if job is None:
        print("ERROR: Scheduler job fetch_prices_market_hours not found.")
        stop_scheduler()
        return 1
    print(f"Scheduler job registered: id={job.id} trigger={job.trigger}")
    stop_scheduler()
    return 0


def main() -> int:
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
