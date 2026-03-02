"""
Run one benchmark-fetch job execution.

Step 16.5/16.6 manual verification helper:
  python scripts/fetch_benchmarks_once.py
"""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jobs.fetch_benchmarks import fetch_and_store_benchmark_rates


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
    result = await fetch_and_store_benchmark_rates()

    print(
        "Benchmark fetch job result: "
        f"inserted={result.inserted} updated={result.updated} failed={result.failed}"
    )
    for observation in result.fetched:
        print(
            f"- {observation.benchmark_type}: "
            f"{observation.rate_date.isoformat()} -> {observation.rate_value:.4f}%"
        )
    for error in result.errors:
        print(f"- ERROR: {error}")
    if result.recalculation is not None:
        print(
            "Recalculation result: "
            f"symbols={result.recalculation_symbols} "
            f"processed={result.recalculation.get('processed', 0)} "
            f"updated={result.recalculation.get('updated', 0)} "
            f"created={result.recalculation.get('created', 0)} "
            f"skipped={result.recalculation.get('skipped', 0)}"
        )

    return 1 if result.failed > 0 and not result.fetched else 0


def main() -> int:
    _load_env_file_into_process()
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())

