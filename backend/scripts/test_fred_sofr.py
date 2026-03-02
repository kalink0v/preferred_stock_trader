"""
Step 16.3 verification script.

Print the latest SOFR benchmark rate fetched from FRED.

Run from backend directory:
  python scripts/test_fred_sofr.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from services.fred_service import FredService, FredServiceError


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
        service = FredService()
        observation = service.fetch_latest_sofr()
    except FredServiceError as exc:
        print(f"ERROR: {exc}")
        return 1

    print(
        "SOFR latest observation: "
        f"date={observation.rate_date.isoformat()} "
        f"value={observation.rate_value:.4f}% "
        f"source={observation.source}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

