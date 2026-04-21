"""
SEC filing classification model.

Milestone 39.36: stores per-filing impact classifications in a separate table
so they don't require modifying the transient FMP filing objects.

Uniqueness is enforced by filing_url (the SEC EDGAR document URL).
"""

from datetime import datetime

from typing import Any

from sqlalchemy import Column, DateTime, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class SecFilingClassification(Base):
    """One row per classified SEC filing, keyed by filing_url."""

    __tablename__ = "sec_filing_classifications"
    __table_args__ = (
        Index("ix_sec_filing_cls_symbol", "symbol"),
        Index("ix_sec_filing_cls_impact_level", "impact_level"),
        Index("ix_sec_filing_cls_classified_at", "classified_at"),
        Index("ix_sec_filing_cls_filing_url", "filing_url", unique=True),
        # Canonical SEC accession number — the real dedupe key. Partial unique
        # index so legacy rows with NULL accession (unparseable URLs) coexist.
        Index(
            "ix_sec_filing_cls_accession",
            "accession_number",
            unique=True,
            postgresql_where=Column("accession_number").isnot(None),
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Unique identifier for the filing
    filing_url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)

    # Canonical SEC accession number, e.g. "0001040971-26-000056". Nullable for
    # legacy rows ingested before we stored it and for URLs we couldn't parse.
    accession_number: Mapped[str | None] = mapped_column(String(25), nullable=True)

    # FMP query symbol (typically parent common; may be preferred when no common is linked)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)

    # e.g. "8-K", "10-K", "424B5"
    form_type: Mapped[str | None] = mapped_column(String(20), nullable=True)

    # Filing date (ISO date string "YYYY-MM-DD")
    filing_date: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # Impact classification
    impact_level: Mapped[str | None] = mapped_column(String(10), nullable=True)
    impact_category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    impact_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Specific preferred/ETD tickers affected
    affected_preferred_tickers: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )

    expected_price_move: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Matched 8-K item numbers (e.g. ["3.03", "5.02"])
    matched_8k_items: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )

    # Keyword pre-filter results
    keyword_score: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)
    matched_categories: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )

    # Classification metadata
    classified_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # e.g. '8k_rule', 'keyword_only', 'llm_groq', '8k_rule+llm_groq', 'rule'
    classified_by: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # --- Enhanced summaries (plan: enhanced_llm_summaries) -------------------

    # Cleaned text extracted from first 50KB of filing (populated for high/medium)
    filing_content_cache: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Enriched 2–3 sentence trader-specific action summary from LLM
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 'sell', 'hold', 'watch', or 'buy' from LLM
    trader_action: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # LLM-generated one-liner on common stock price effect
    common_price_impact: Mapped[str | None] = mapped_column(Text, nullable=True)

    # LLM-generated one-liner on preferred/baby bond price effect
    preferred_price_impact: Mapped[str | None] = mapped_column(Text, nullable=True)

    # --- Structured facts (plan: sec-filing-summary-quality) -----------------
    # Short machine-parseable listing status token. Examples:
    #   "listed:NYSE:SCHW-J", "listed:Nasdaq:ABC", "unlisted",
    #   "delisting_intent", "unknown".
    listing_status: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # Array of key-date objects extracted from the filing. Each entry is
    # {"label": str, "date": "YYYY-MM-DD" | str, "time": str | None}.
    key_dates: Mapped[list[dict[str, Any]] | None] = mapped_column(
        JSONB, nullable=True
    )

    # Object with structured tender-offer terms. Fields are filled opportunistically
    # (may be null / missing):
    #   {
    #     "tender_price_per_share": "$25.00",
    #     "early_tender_premium": "$0.50",
    #     "pro_ration": "subject to $500M cap",
    #     "min_condition": "50% of outstanding",
    #     "post_tender_listing": "will remain on NYSE",
    #   }
    tender_details: Mapped[dict[str, Any] | None] = mapped_column(
        JSONB, nullable=True
    )
