"""
Floating rate parameters model.

Step 8.2: model for floating-rate specific security parameters.
"""

from sqlalchemy import Boolean, ForeignKey, Integer, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class FloatingRateParam(Base):
    """Floating rate metadata for fixed-to-float and floating securities."""

    __tablename__ = "floating_rate_params"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    benchmark_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    benchmark_rate: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    # fixed_rate: the spread (%) added to the benchmark after conversion to floating.
    # Matches the "Fixed Rate" column in Sentian CSV exports.
    fixed_rate: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    arrc_value: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    min_rate: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    max_rate: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    day_count_convention: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_pro_rata: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
