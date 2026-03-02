"""
Rate reset schedule model.

Stores date-tiered benchmark/spread rules for special variable-rate issues.
"""

from datetime import date

from sqlalchemy import Date, ForeignKey, Index, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class RateResetSchedule(Base):
    """One row per security rate tier with effective date range."""

    __tablename__ = "rate_reset_schedule"
    __table_args__ = (
        Index("ix_rate_reset_schedule_security_date", "security_id", "effective_from"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    effective_from: Mapped[date] = mapped_column(Date, nullable=False)
    effective_to: Mapped[date | None] = mapped_column(Date, nullable=True)
    benchmark_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    spread_pct: Mapped[float] = mapped_column(Numeric(8, 4), nullable=False)
