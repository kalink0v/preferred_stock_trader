"""
Portfolio holding model.

Step 8.9: individual position within a portfolio.
"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Numeric, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class PortfolioHolding(Base):
    """One row per (portfolio, security). Supports fractional shares."""

    __tablename__ = "portfolio_holdings"
    __table_args__ = (
        UniqueConstraint(
            "portfolio_id",
            "security_id",
            name="uq_portfolio_holdings_portfolio_security",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    security_id: Mapped[int] = mapped_column(
        ForeignKey("securities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    shares: Mapped[float] = mapped_column(Numeric(14, 4), nullable=False)
    cost_basis_per_share: Mapped[float | None] = mapped_column(
        Numeric(10, 4),
        nullable=True,
    )
    added_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
