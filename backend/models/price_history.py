"""
Price history model.

Milestone 18.1: one-time 52-week historical backfill source table.
"""

from datetime import datetime, date

from sqlalchemy import BIGINT, Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class PriceHistory(Base):
    """Daily historical OHLCV rows per security."""

    __tablename__ = "price_history"
    __table_args__ = (
        UniqueConstraint("security_id", "price_date", name="uq_price_history_security_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    price_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    open: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    high: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    low: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    close: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    volume: Mapped[int | None] = mapped_column(BIGINT, nullable=True)
    vwap: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    # Bid/ask snapshot at daily close — populated from fetch_prices (Phase 2)
    bid: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    ask: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
