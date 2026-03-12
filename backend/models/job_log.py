"""
JobLog ORM model for persistent activity log.

Admin Panel Phase 1: replaces the in-memory ring buffer with DB-backed storage.
30-day rolling window enforced by a daily purge job.
"""

from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class JobLog(Base):
    """One row per job execution (scheduled or manual)."""

    __tablename__ = "job_logs"
    __table_args__ = (
        Index("ix_job_logs_timestamp", "timestamp"),
        Index("ix_job_logs_job_name", "job_name"),
        Index("ix_job_logs_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_name: Mapped[str] = mapped_column(String(100), nullable=False)
    trigger: Mapped[str] = mapped_column(String(20), nullable=False)  # "scheduled" | "manual"
    status: Mapped[str] = mapped_column(String(20), nullable=False)   # "ok" | "error" | "skipped"
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
