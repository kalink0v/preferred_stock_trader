"""
News article model.

Step 24.2: updated for publisher-section classification.
Milestone 39.4: added impact classification columns.
"""

from datetime import datetime

from sqlalchemy import DateTime, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class NewsArticle(Base):
    """One row per article. Deduplicated by source_url."""

    __tablename__ = "news_articles"
    __table_args__ = (
        Index("ix_news_articles_published_at", "published_at"),
        Index("ix_news_articles_publisher_section", "publisher_section"),
        Index("ix_news_articles_source_name", "source_name"),
        Index("ix_news_articles_impact_level", "impact_level"),
        Index("ix_news_articles_classified_at", "classified_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    headline: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source_url: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    published_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
    )
    tagged_symbols: Mapped[list[str] | None] = mapped_column(
        ARRAY(String),
        nullable=True,
    )
    publisher_section: Mapped[str | None] = mapped_column(String(50), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # --- Milestone 39: Impact classification columns -------------------------

    # 'high', 'medium', 'low', or NULL (unclassified)
    impact_level: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # e.g. 'dividend_suspension', 'redemption_notice', 'credit_downgrade'
    impact_category: Mapped[str | None] = mapped_column(String(100), nullable=True)

    # One-sentence explanation from LLM
    impact_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Specific preferred/ETD tickers affected (e.g. ['ABRA', 'ABRB'])
    affected_preferred_tickers: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )

    # e.g. '+3-5%', '-5-10%', 'neutral'
    expected_price_move: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # Raw score from keyword pre-filter (0 = no keywords)
    keyword_score: Mapped[int | None] = mapped_column(Integer, nullable=True, default=0)

    # Which keyword categories matched (e.g. ['dividend_action', 'series_specific'])
    matched_categories: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )

    # When classification was last run
    classified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    # Who classified: 'keyword_only', 'llm_groq', 'llm_deepseek', 'manual'
    classified_by: Mapped[str | None] = mapped_column(String(50), nullable=True)

    # --- Enhanced summaries (plan: enhanced_llm_summaries) -------------------

    # Full fetched article text for press-release wire articles
    article_content: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Enriched 2–3 sentence trader-specific action summary from LLM
    ai_summary: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 'sell', 'hold', 'watch', or 'buy' from LLM
    trader_action: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # LLM-generated one-liner on common stock price effect
    common_price_impact: Mapped[str | None] = mapped_column(Text, nullable=True)

    # LLM-generated one-liner on preferred/baby bond price effect
    preferred_price_impact: Mapped[str | None] = mapped_column(Text, nullable=True)
