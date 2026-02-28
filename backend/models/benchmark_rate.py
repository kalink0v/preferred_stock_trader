"""
Benchmark rates model.

Step 8.5: historical and current floating rate benchmark values.
"""

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Index, Integer, Numeric, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class BenchmarkRate(Base):
    """One row per benchmark per date. Updated daily by FRED service."""

    __tablename__ = "benchmark_rates"
    __table_args__ = (
        UniqueConstraint("benchmark_type", "rate_date", name="uq_benchmark_rates_type_date"),
        Index("ix_benchmark_rates_type_date", "benchmark_type", "rate_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    benchmark_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    rate_date: Mapped[date] = mapped_column(Date, nullable=False)
    rate_value: Mapped[float] = mapped_column(Numeric(8, 4), nullable=False)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
