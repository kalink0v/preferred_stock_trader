"""
News publisher discovery model.

Step 24.2: audit table populated by the scout_news_publishers job.
Tracks every publisher domain seen in the FMP feed so new/unclassified
sites surface for review and classification.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class NewsPublisherDiscovery(Base):
    """One row per unique publisher site seen in the FMP news feed."""

    __tablename__ = "news_publisher_discoveries"
    __table_args__ = (
        Index("ix_news_publisher_discoveries_last_seen", "last_seen"),
        Index("ix_news_publisher_discoveries_is_classified", "is_classified"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    site: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    article_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    example_headline: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_classified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
