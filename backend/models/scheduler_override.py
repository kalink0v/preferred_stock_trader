"""
SchedulerOverride ORM model for persisting admin-driven scheduler changes.

Admin Panel Phase 1: stores per-job pause state and custom cron expressions
so scheduler overrides survive server restarts.
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class SchedulerOverride(Base):
    """One row per job_id that has been overridden by the admin."""

    __tablename__ = "scheduler_overrides"

    job_id: Mapped[str] = mapped_column(String(100), primary_key=True)
    cron_expression: Mapped[str | None] = mapped_column(String(200), nullable=True)  # null = use default
    is_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=lambda: datetime.now(timezone.utc),
    )
