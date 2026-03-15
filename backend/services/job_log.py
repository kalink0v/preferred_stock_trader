"""
Async database-backed job activity log.

Admin Panel Phase 1: replaces the in-memory ring buffer with a PostgreSQL-
backed log table. Records survive server restarts and are queryable with
filters (job_name, status, date range) and pagination.

A 30-day rolling window is enforced by the daily purge job in scheduler.py.

Usage (in async context):
    from services.job_log import job_log
    await job_log.record("news_fetch", "scheduled", "ok", {"inserted": 12})

Usage (fire-and-forget in sync context, e.g. scheduler wrappers):
    job_log.record_fire_and_forget("price_fetch", "scheduled", "ok", {})
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sqlalchemy import delete, func, select

from database import job_session_maker
from models.job_log import JobLog

logger = logging.getLogger(__name__)

_FALLBACK_LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "job_log_fallback.jsonl"
_FALLBACK_MAX_LINES = 1000


class JobActivityLog:
    async def record(
        self,
        job_name: str,
        trigger: str,
        status: str,
        summary: dict[str, Any] | None = None,
        *,
        duration_ms: int | None = None,
        error_message: str | None = None,
    ) -> None:
        """Persist a job run record to the database."""
        entry = JobLog(
            job_name=job_name,
            trigger=trigger,
            status=status,
            summary=summary or {},
            timestamp=datetime.now(timezone.utc),
            duration_ms=duration_ms,
            error_message=error_message,
        )
        try:
            async with job_session_maker() as session:
                session.add(entry)
                await session.commit()
        except Exception:
            logger.exception("Failed to persist job log entry for %s", job_name)
            self._write_fallback(
                job_name=job_name,
                trigger=trigger,
                status=status,
                summary=summary,
                duration_ms=duration_ms,
                error_message=error_message,
            )

    def record_nowait(
        self,
        job_name: str,
        trigger: str,
        status: str,
        summary: dict[str, Any] | None = None,
        *,
        duration_ms: int | None = None,
        error_message: str | None = None,
    ) -> None:
        """
        Schedule a DB write without blocking the caller.

        Safe to call from sync code; creates a fire-and-forget task if an
        event loop is running, otherwise logs a warning and does nothing.
        """
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            logger.warning(
                "record_nowait called with no running event loop; dropping log entry for %s",
                job_name,
            )
            return
        loop.create_task(
            self.record(
                job_name,
                trigger,
                status,
                summary,
                duration_ms=duration_ms,
                error_message=error_message,
            )
        )

    async def entries(
        self,
        *,
        job_name: str | None = None,
        status: str | None = None,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Query job log entries with optional filters and pagination."""
        async with job_session_maker() as session:
            stmt = select(JobLog).order_by(JobLog.timestamp.desc())
            if job_name:
                stmt = stmt.where(JobLog.job_name == job_name)
            if status:
                stmt = stmt.where(JobLog.status == status)
            if from_date:
                stmt = stmt.where(JobLog.timestamp >= from_date)
            if to_date:
                stmt = stmt.where(JobLog.timestamp <= to_date)
            stmt = stmt.limit(limit).offset(offset)
            result = await session.execute(stmt)
            rows = result.scalars().all()
            return [
                {
                    "id": r.id,
                    "job_name": r.job_name,
                    "trigger": r.trigger,
                    "status": r.status,
                    "summary": r.summary,
                    "timestamp": r.timestamp.isoformat(),
                    "duration_ms": r.duration_ms,
                    "error_message": r.error_message,
                }
                for r in rows
            ]

    async def stats(
        self,
        *,
        from_date: datetime | None = None,
        to_date: datetime | None = None,
    ) -> dict[str, Any]:
        """Return aggregated counts grouped by job_name and status."""
        async with job_session_maker() as session:
            stmt = (
                select(
                    JobLog.job_name,
                    JobLog.status,
                    func.count(JobLog.id).label("count"),
                )
                .group_by(JobLog.job_name, JobLog.status)
                .order_by(JobLog.job_name, JobLog.status)
            )
            if from_date:
                stmt = stmt.where(JobLog.timestamp >= from_date)
            if to_date:
                stmt = stmt.where(JobLog.timestamp <= to_date)
            result = await session.execute(stmt)
            rows = result.all()

            aggregated: dict[str, dict[str, int]] = {}
            for job_name, status, count in rows:
                if job_name not in aggregated:
                    aggregated[job_name] = {}
                aggregated[job_name][status] = count

            return {
                "by_job": aggregated,
                "totals": {
                    "ok": sum(v.get("ok", 0) for v in aggregated.values()),
                    "error": sum(v.get("error", 0) for v in aggregated.values()),
                    "skipped": sum(v.get("skipped", 0) for v in aggregated.values()),
                },
            }

    async def purge_old(self, days: int = 30) -> int:
        """Delete entries older than `days` days. Returns number of rows deleted."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=days)
        async with job_session_maker() as session:
            result = await session.execute(
                delete(JobLog).where(JobLog.timestamp < cutoff)
            )
            await session.commit()
            deleted = result.rowcount
            if deleted:
                logger.info("Job log purge: deleted %d entries older than %d days.", deleted, days)
            return deleted

    async def clear(self) -> None:
        """Delete all entries (admin use only)."""
        async with job_session_maker() as session:
            await session.execute(delete(JobLog))
            await session.commit()

    def _write_fallback(
        self,
        *,
        job_name: str,
        trigger: str,
        status: str,
        summary: dict[str, Any] | None,
        duration_ms: int | None,
        error_message: str | None,
    ) -> None:
        """Write a JSONL fallback entry when DB persistence is unavailable."""
        try:
            _FALLBACK_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "job_name": job_name,
                "trigger": trigger,
                "status": status,
                "summary": summary or {},
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_ms": duration_ms,
                "error_message": error_message,
                "fallback": True,
            }
            with _FALLBACK_LOG_PATH.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry, separators=(",", ":")) + "\n")
            self._maybe_truncate_fallback()
        except Exception:
            logger.error(
                "Failed to write fallback job log for %s (both DB and file failed)",
                job_name,
                exc_info=True,
            )

    def _maybe_truncate_fallback(self) -> None:
        """Keep fallback file bounded to the most recent _FALLBACK_MAX_LINES lines."""
        try:
            if not _FALLBACK_LOG_PATH.exists():
                return
            lines = _FALLBACK_LOG_PATH.read_text(encoding="utf-8").splitlines()
            if len(lines) <= _FALLBACK_MAX_LINES:
                return
            truncated = lines[-_FALLBACK_MAX_LINES:]
            _FALLBACK_LOG_PATH.write_text("\n".join(truncated) + "\n", encoding="utf-8")
            logger.info(
                "Truncated fallback job log from %d to %d lines.",
                len(lines),
                len(truncated),
            )
        except Exception:
            return


# Module-level singleton — import this everywhere
job_log = JobActivityLog()
