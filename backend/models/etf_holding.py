"""
ETF holdings model.

Step 8.7: daily snapshots of ETF holdings per security.
Unmatched holdings (not in our securities table) are stored with
security_id=None and raw_ticker/raw_name/raw_cusip for display.
"""

from datetime import date

from sqlalchemy import BIGINT, Date, ForeignKey, Index, Integer, Numeric, String, text
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class EtfHolding(Base):
    """
    One row per (etf, security-or-raw-ticker, date).

    Matched rows:   security_id IS NOT NULL, unique on (etf_symbol, security_id, snapshot_date).
    Unmatched rows: security_id IS NULL, unique on (etf_symbol, raw_ticker, snapshot_date).
    """

    __tablename__ = "etf_holdings"
    __table_args__ = (
        # Partial unique indexes defined in migration d1e2f3a4b5c6
        Index("ix_etf_holdings_etf_date", "etf_symbol", "snapshot_date"),
        Index("ix_etf_holdings_security_date", "security_id", "snapshot_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    etf_symbol: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    security_id: Mapped[int | None] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    snapshot_date: Mapped[date] = mapped_column(Date, nullable=False)
    shares: Mapped[int | None] = mapped_column(BIGINT, nullable=True)
    weight_pct: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    market_value: Mapped[float | None] = mapped_column(Numeric(18, 2), nullable=True)
    delta_10d: Mapped[float | None] = mapped_column(Numeric(14, 2), nullable=True)
    source: Mapped[str | None] = mapped_column(String(20), nullable=True)
    # Raw fields populated for unmatched rows (security_id IS NULL)
    raw_ticker: Mapped[str | None] = mapped_column(String(20), nullable=True)
    raw_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    raw_cusip: Mapped[str | None] = mapped_column(String(20), nullable=True)
