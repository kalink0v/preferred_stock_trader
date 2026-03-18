"""
DB-backed SEC filings impact feed queries.

Provides the latest high/medium impact filing classifications without making
external API calls. Used by the dedicated SEC Filings page impact-feed section.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.sec_filing_classification import SecFilingClassification
from models.security import Security


@dataclass(frozen=True)
class ImpactFeedRecord:
    filing: SecFilingClassification
    company_name: str | None


async def fetch_impact_feed(
    *,
    db: AsyncSession,
    limit: int,
    offset: int,
) -> tuple[int, list[ImpactFeedRecord]]:
    """
    Return the latest high/medium impact SEC filing classifications.

    Uses only data already stored in sec_filing_classifications, with an
    optional company-name lookup from securities for display purposes.
    """
    conditions = [
        SecFilingClassification.impact_level.in_(("high", "medium")),
    ]

    company_name_subquery = (
        select(Security.company_name)
        .where(
            or_(
                func.upper(Security.common_stock_symbol)
                == func.upper(SecFilingClassification.symbol),
                func.upper(Security.symbol) == func.upper(SecFilingClassification.symbol),
            )
        )
        .order_by(Security.symbol.asc())
        .limit(1)
        .scalar_subquery()
    )

    total_stmt = (
        select(func.count())
        .select_from(SecFilingClassification)
        .where(*conditions)
    )
    total = (await db.execute(total_stmt)).scalar_one()

    data_stmt = (
        select(
            SecFilingClassification,
            company_name_subquery.label("company_name"),
        )
        .where(*conditions)
        .order_by(
            SecFilingClassification.filing_date.desc().nullslast(),
            SecFilingClassification.classified_at.desc(),
        )
        .offset(offset)
        .limit(limit)
    )
    rows = (await db.execute(data_stmt)).all()

    records = [
        ImpactFeedRecord(
            filing=row[0],
            company_name=row.company_name,
        )
        for row in rows
    ]
    return total, records
