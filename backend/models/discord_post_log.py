"""
DiscordPostLog ORM model — audit trail for auto-posted Discord alerts.

One row per event (news article or SEC filing). The unique constraint on
(event_type, event_id) prevents the job from posting duplicate Discord
embeds even if the dispatcher and the safety-net poller race.
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class DiscordPostLog(Base):
    """One row per Discord alert send attempt."""

    __tablename__ = "discord_post_log"
    __table_args__ = (
        UniqueConstraint("event_type", "event_id", name="uq_discord_post_log_event"),
        Index("ix_discord_post_log_event_type", "event_type"),
        Index("ix_discord_post_log_status", "status"),
        Index("ix_discord_post_log_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # "news" or "sec"
    event_type: Mapped[str] = mapped_column(String(10), nullable=False)

    # e.g. "news_42" or "sec_7"
    event_id: Mapped[str] = mapped_column(String(50), nullable=False)

    # "sent" or "failed"
    status: Mapped[str] = mapped_column(String(10), nullable=False)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
