"""
Security model for preferred stocks and baby bonds.

Step 6.5: 10 basic columns. Full schema in Milestone 8.
"""

from sqlalchemy import Boolean, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class Security(Base):
    """Preferred stock or baby bond. One row per traded symbol."""

    __tablename__ = "securities"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(Text, nullable=False)
    par: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    coupon: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    annual_amount: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    security_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    exchange: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sector: Mapped[str | None] = mapped_column(String(50), nullable=True)
    is_cumulative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    frequency: Mapped[int | None] = mapped_column(Integer, nullable=True)
