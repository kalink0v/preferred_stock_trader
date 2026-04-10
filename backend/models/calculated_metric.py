"""
Calculated metrics model.

Step 8.8: pre-computed yield, technical, and ETF-derived values per security.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, Numeric, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class CalculatedMetric(Base):
    """One row per security. Recalculated when prices or benchmark rates change."""

    __tablename__ = "calculated_metrics"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # Yield calculations
    accumulated_dividend: Mapped[float | None] = mapped_column(Numeric(10, 6), nullable=True)
    last_stripped: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    par_stripped_pct: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    cy: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    cy_fixed: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    cy_div: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    cy_float: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    cy_stripped: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    current_annual_amount: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    ytc_simple: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    ytc_xirr: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    ytc30: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    dividends_until_call: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    years_until_call: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    ytm_simple: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    ytm_xirr: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    dividends_until_maturity: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    years_until_maturity: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    yt30: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    dividends_until_30: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    ytw: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)

    # Technical indicators
    rsi_14: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    hl_52w_pct: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    vwap_30: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    bid_ask_spread: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    # Phase 2: rolling metrics for behavioral sorters
    avg_bid_ask_spread_5d: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    change_pct_stddev_20d: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)

    # ETF aggregate metrics
    etf_volume_pct: Mapped[float | None] = mapped_column(Numeric(8, 4), nullable=True)
    years_since_ipo: Mapped[float | None] = mapped_column(Numeric(6, 2), nullable=True)
    sma_20: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)
    sma_200: Mapped[float | None] = mapped_column(Numeric(10, 4), nullable=True)

    # Metadata
    calculated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    calculation_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
