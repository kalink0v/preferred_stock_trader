"""
Sorter result model.

Stores the output of each sorter run — one active row per (security, sorter_id) pair.
Historical rows are soft-deleted via is_active=False rather than physical deletion,
enabling 30-day sorter activity history for future charting.
"""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class SorterResult(Base):
    """One row per active sorter classification per security."""

    __tablename__ = "sorter_results"
    __table_args__ = (
        # One active result per security per sorter (enforced at upsert time via
        # deactivating the previous row rather than a DB unique constraint, so
        # history is preserved).
        Index("ix_sorter_results_security_id_active", "security_id", "is_active"),
        Index("ix_sorter_results_sorter_id_active", "sorter_id", "is_active"),
        Index("ix_sorter_results_confidence", "confidence"),
        Index("ix_sorter_results_detected_at", "detected_at"),
        Index("ix_sorter_results_expires_at", "expires_at"),
        # Composite for dashboard/API query pattern: active results ordered by family
        Index(
            "ix_sorter_results_family_active",
            "sorter_family",
            "is_active",
            "confidence",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # FK to securities.id (not a SQLAlchemy relationship — keeps model lightweight)
    security_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    # Sorter identifier — e.g. "new_ipo", "active_buying"
    sorter_id: Mapped[str] = mapped_column(String(50), nullable=False)

    # Sorter family — "lifecycle", "behavioral", "event_driven", "relative_value", "preferred_specific"
    sorter_family: Mapped[str] = mapped_column(String(50), nullable=False)

    # "high", "medium", or "low"
    confidence: Mapped[str] = mapped_column(String(10), nullable=False, default="medium")

    # Sorter-specific enrichment data (e.g. days_since_ipo, price_vs_par, etc.)
    metadata_json: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # When this classification was computed
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # When the classification should be considered stale (None = no expiry)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # False = historical / superseded; True = current classification
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
