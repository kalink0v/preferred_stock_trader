"""
Prices model.

Step 8.3: latest market data per security.
"""

from datetime import datetime

from sqlalchemy import BIGINT, DateTime, ForeignKey, Integer, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class Price(Base):
    """Latest market snapshot for one security."""

    __tablename__ = "prices"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    last: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    close: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    net_change: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    change_pct: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    volume: Mapped[int | None] = mapped_column(BIGINT, nullable=True)
    avg_volume_10d: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    bid: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    ask: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    high_52w: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    low_52w: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        index=True,
        server_default=func.now(),
    )
