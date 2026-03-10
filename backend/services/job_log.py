"""
In-memory job activity log.

Keeps the last MAX_ENTRIES job run records (scheduled and manual) in a
thread-safe ring buffer. No database required — this is a lightweight
operational dashboard for the admin panel.

Usage:
    from services.job_log import job_log
    job_log.record("news_fetch", "scheduled", "ok", {"inserted": 12, "updated": 3})
"""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

MAX_ENTRIES = 200


@dataclass
class JobLogEntry:
    job_name: str
    trigger: str          # "scheduled" | "manual"
    status: str           # "ok" | "error" | "skipped"
    summary: dict[str, Any]
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    duration_ms: int | None = None
    error_message: str | None = None


class JobActivityLog:
    def __init__(self, maxlen: int = MAX_ENTRIES) -> None:
        self._entries: deque[JobLogEntry] = deque(maxlen=maxlen)
        self._lock = threading.Lock()

    def record(
        self,
        job_name: str,
        trigger: str,
        status: str,
        summary: dict[str, Any] | None = None,
        *,
        duration_ms: int | None = None,
        error_message: str | None = None,
    ) -> None:
        entry = JobLogEntry(
            job_name=job_name,
            trigger=trigger,
            status=status,
            summary=summary or {},
            duration_ms=duration_ms,
            error_message=error_message,
        )
        with self._lock:
            self._entries.appendleft(entry)

    def entries(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            return [asdict(e) for e in list(self._entries)[:limit]]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


# Module-level singleton — import this everywhere
job_log = JobActivityLog()
