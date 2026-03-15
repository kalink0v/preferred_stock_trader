from __future__ import annotations

import logging
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class CircuitBreaker:
    """
    Track consecutive failures for a named service.

    States: closed (normal), open (failing, skip calls), half_open (probe).
    """

    def __init__(
        self,
        name: str,
        failure_threshold: int = 3,
        cooldown_seconds: float = 3600.0,
        state_files: list[Path] | None = None,
    ) -> None:
        self.name = name
        self.failure_threshold = max(1, int(failure_threshold))
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self.state_files = list(state_files or [])

        self._state = "closed"
        self._consecutive_failures = 0
        self._opened_at_monotonic: float | None = None
        self._last_failure_time: datetime | None = None
        self._half_open_probe_available = True
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        """Return 'closed', 'open', or 'half_open'."""
        with self._lock:
            return self._state

    def record_success(self) -> None:
        """Reset consecutive failure count. If half-open, transition to closed."""
        with self._lock:
            self._state = "closed"
            self._consecutive_failures = 0
            self._opened_at_monotonic = None
            self._half_open_probe_available = True

    def record_failure(self) -> None:
        """Increment failure count. If threshold reached, open the circuit."""
        with self._lock:
            self._last_failure_time = datetime.now(timezone.utc)
            if self._state == "half_open":
                self._consecutive_failures = self.failure_threshold
                deleted = self._maybe_clear_state_files_unlocked()
                self._open_unlocked()
                self._log_open(deleted)
                return

            if self._state == "open":
                return

            self._consecutive_failures += 1

            if self._consecutive_failures < self.failure_threshold:
                if self._consecutive_failures == self.failure_threshold - 1:
                    deleted = self._maybe_clear_state_files_unlocked()
                    if deleted:
                        logger.warning(
                            "%s: %d/%d consecutive failures. Deleted %s - next attempt will use fresh browser context.",
                            self.name,
                            self._consecutive_failures,
                            self.failure_threshold,
                            ", ".join(deleted),
                        )
                    else:
                        logger.warning(
                            "%s: %d/%d consecutive failures.",
                            self.name,
                            self._consecutive_failures,
                            self.failure_threshold,
                        )
                else:
                    logger.warning(
                        "%s: %d/%d consecutive failures.",
                        self.name,
                        self._consecutive_failures,
                        self.failure_threshold,
                    )
                return

            deleted = self._maybe_clear_state_files_unlocked()
            self._open_unlocked()
            self._log_open(deleted)

    def should_attempt(self) -> bool:
        """
        Return True if the call should proceed.

        - closed: always True
        - open: True only if cooldown has elapsed (transitions to half_open)
        - half_open: one probe attempt is allowed
        """
        with self._lock:
            if self._state == "closed":
                return True

            now = time.monotonic()
            if self._state == "open":
                if self._opened_at_monotonic is None:
                    self._opened_at_monotonic = now
                if now - self._opened_at_monotonic < self.cooldown_seconds:
                    return False
                self._state = "half_open"
                self._half_open_probe_available = True

            if self._state == "half_open":
                if not self._half_open_probe_available:
                    return False
                self._half_open_probe_available = False
                return True

            return False

    def _maybe_clear_state_files(self) -> list[str]:
        """
        Delete browser state files.

        Returns list of deleted file paths for logging.
        """
        with self._lock:
            return self._maybe_clear_state_files_unlocked()

    def _maybe_clear_state_files_unlocked(self) -> list[str]:
        deleted: list[str] = []
        for state_file in self.state_files:
            try:
                if state_file.exists():
                    state_file.unlink()
                    deleted.append(str(state_file))
            except Exception as exc:
                logger.warning("%s: failed to delete state file %s (%s)", self.name, state_file, exc)
        return deleted

    def _open_unlocked(self) -> None:
        self._state = "open"
        self._opened_at_monotonic = time.monotonic()
        self._half_open_probe_available = False

    def _log_open(self, deleted: list[str]) -> None:
        extra = f" Cleared state files: {', '.join(deleted)}." if deleted else ""
        logger.error(
            "%s: %d/%d consecutive failures. circuit OPEN for %.0fs.%s",
            self.name,
            self._consecutive_failures,
            self.failure_threshold,
            self.cooldown_seconds,
            extra,
        )

    def status(self) -> dict[str, Any]:
        """Return serializable status dict for health endpoint."""
        with self._lock:
            now = time.monotonic()
            cooldown_remaining: float | None = None
            if self._state == "open" and self._opened_at_monotonic is not None:
                cooldown_remaining = max(0.0, self.cooldown_seconds - (now - self._opened_at_monotonic))
            return {
                "name": self.name,
                "state": self._state,
                "consecutive_failures": self._consecutive_failures,
                "failure_threshold": self.failure_threshold,
                "cooldown_seconds": self.cooldown_seconds,
                "cooldown_remaining_seconds": cooldown_remaining,
                "last_failure_time": (
                    self._last_failure_time.isoformat() if self._last_failure_time else None
                ),
                "state_files": [str(path) for path in self.state_files],
            }
