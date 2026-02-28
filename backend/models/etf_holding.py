"""
ETF holdings model.

Step 8.7: daily snapshots of ETF holdings per security.
"""

from datetime import date

from sqlalchemy import BIGINT, Date, ForeignKey, Index, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class EtfHolding(Base):
    """One row per (etf, security, date). Used for ETF Holdings page and screener columns."""

    __tablename__ = "etf_holdings"
    __table_args__ = (
        UniqueConstraint(
            "etf_symbol", "security_id", "snapshot_date",
            name="uq_etf_holdings_etf_security_date",
        ),
        Index("ix_etf_holdings_etf_date", "etf_symbol", "snapshot_date"),
        Index("ix_etf_holdings_security_date", "security_id", "snapshot_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    etf_symbol: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    shares: Mapped[int | None] = mapped_column(BIGINT, nullable=True)
    weight_pct: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    market_value: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    delta_10d: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)
