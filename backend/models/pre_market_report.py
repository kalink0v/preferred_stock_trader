"""Pre-market report model — daily aggregated market snapshot."""

from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, Index, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class PreMarketReport(Base):
    """One row per trading day. Stores both raw JSON payload and rendered markdown."""

    __tablename__ = "pre_market_reports"
    __table_args__ = (
        UniqueConstraint("report_date", name="uq_pre_market_reports_date"),
        UniqueConstraint("slug", name="uq_pre_market_reports_slug"),
        Index("ix_pre_market_reports_report_date", "report_date"),
        Index("ix_pre_market_reports_is_published", "is_published"),
        Index("ix_pre_market_reports_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)

    # e.g. 2026-04-16
    report_date: Mapped[date] = mapped_column(Date, nullable=False)

    # URL-safe slug — same as report_date ISO string by convention
    slug: Mapped[str] = mapped_column(Text, nullable=False)

    # Full structured JSON payload (see plan for schema)
    report_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Rendered markdown body for the blog page
    markdown_content: Mapped[str | None] = mapped_column(Text, nullable=True)

    is_published: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
