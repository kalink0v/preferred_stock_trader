"""
TwitterPostLog ORM model — audit trail for auto-posted tweets.

One row per event (news article or SEC filing). The unique constraint on
(event_type, event_id) prevents the job from posting duplicate tweets even
if it runs multiple times within the lookback window.
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class TwitterPostLog(Base):
    """One row per tweet send attempt."""

    __tablename__ = "twitter_post_log"
    __table_args__ = (
        UniqueConstraint("event_type", "event_id", name="uq_twitter_post_log_event"),
        Index("ix_twitter_post_log_event_type", "event_type"),
        Index("ix_twitter_post_log_status", "status"),
        Index("ix_twitter_post_log_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # "news" or "sec"
    event_type: Mapped[str] = mapped_column(String(10), nullable=False)

    # e.g. "news_42" or "sec_7"
    event_id: Mapped[str] = mapped_column(String(50), nullable=False)

    # Tweet ID returned by Twitter API (null on failure)
    tweet_id: Mapped[str | None] = mapped_column(String(30), nullable=True)

    # Full text of the posted tweet
    tweet_text: Mapped[str] = mapped_column(Text, nullable=False)

    # "sent" or "failed"
    status: Mapped[str] = mapped_column(String(10), nullable=False)

    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
