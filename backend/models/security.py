"""
Security model for preferred stocks and baby bonds.

Step 8.1: expanded static schema for the securities table.
"""

from datetime import date, datetime

from sqlalchemy import BIGINT, Boolean, Date, DateTime, Integer, Numeric, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class Security(Base):
    """Preferred stock or baby bond. One row per traded symbol."""

    __tablename__ = "securities"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    symbol: Mapped[str] = mapped_column(String(20), unique=True, nullable=False, index=True)
    company_name: Mapped[str] = mapped_column(Text, nullable=False)
    cik: Mapped[str | None] = mapped_column(String(20), nullable=True)
    common_stock_symbol: Mapped[str | None] = mapped_column(String(10), nullable=True)
    cusip: Mapped[str | None] = mapped_column(String(9), nullable=True)
    sedol: Mapped[str | None] = mapped_column(String(7), nullable=True)
    figi: Mapped[str | None] = mapped_column(String(12), nullable=True)
    sector: Mapped[str | None] = mapped_column(String(50), nullable=True)
    sic_classification: Mapped[str | None] = mapped_column(String(100), nullable=True)
    gics_industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    annual_amount: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    par: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    coupon: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    is_tax_deductible: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    seniority: Mapped[str | None] = mapped_column(String(50), nullable=True)
    ipo_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    security_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fi_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    rate_type: Mapped[str | None] = mapped_column(String(20), nullable=True, index=True)
    issue_size: Mapped[int | None] = mapped_column(BIGINT, nullable=True)
    market_cap: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    exchange: Mapped[str | None] = mapped_column(String(10), nullable=True)
    call_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    maturity_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_suspended: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("true"),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_cumulative: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    distribution_dates: Mapped[str | None] = mapped_column(String(200), nullable=True)
    frequency: Mapped[int | None] = mapped_column(Integer, nullable=True)
    eps_report_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    eps: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    eps_estimated: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    eps_surprise: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    eps_fiscal_period: Mapped[str | None] = mapped_column(String(20), nullable=True)
    next_report_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    next_eps_estimated: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    next_fiscal_period: Mapped[str | None] = mapped_column(String(20), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
