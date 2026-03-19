"""
EmailLog ORM model for email audit trail.

Tracks every email sent (or attempted) by the platform. Used for
deduplication, rate limiting, and admin observability.
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class EmailLog(Base):
    """One row per email send attempt."""

    __tablename__ = "email_logs"
    __table_args__ = (
        Index("ix_email_logs_dedup", "user_id", "email_type", "event_id"),
        Index("ix_email_logs_user_date", "user_id", "created_at"),
        Index("ix_email_logs_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    email_type: Mapped[str] = mapped_column(String(30), nullable=False)
    event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)  # sent | failed | skipped
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
