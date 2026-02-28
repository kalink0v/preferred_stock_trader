"""
Credit ratings model.

Step 8.6: S&P, Moody's, Fitch ratings per security.
"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class CreditRating(Base):
    """Latest credit rating per agency per security."""

    __tablename__ = "credit_ratings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sp_rating: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sp_outlook: Mapped[str | None] = mapped_column(String(20), nullable=True)
    sp_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    moodys_rating: Mapped[str | None] = mapped_column(String(10), nullable=True)
    moodys_outlook: Mapped[str | None] = mapped_column(String(20), nullable=True)
    moodys_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    fitch_rating: Mapped[str | None] = mapped_column(String(10), nullable=True)
    fitch_outlook: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fitch_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
