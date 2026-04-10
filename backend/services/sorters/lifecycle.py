"""
Lifecycle sorters — corporate event / lifecycle classification.

Phase 1 sorter: new_ipo
  Flags any active security whose ipo_date falls within the last NEW_IPO_DAYS calendar days.
  Near-zero false positive risk — IPO date is a fact from the QOL scraper.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from models.calculated_metric import CalculatedMetric
from models.price import Price
from models.security import Security
from services.sorter_engine import SorterMatch, registry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Thresholds
# ---------------------------------------------------------------------------

NEW_IPO_DAYS = 30          # calendar days since ipo_date to be considered "new"
SORTER_ID = "new_ipo"
SORTER_FAMILY = "lifecycle"


# ---------------------------------------------------------------------------
# Sorter implementation
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_new_ipo(session: AsyncSession) -> list[SorterMatch]:
    """
    Classify securities whose ipo_date is within the last NEW_IPO_DAYS calendar days.

    Enrichment stored in metadata_json:
      - days_since_ipo
      - ipo_date (ISO string)
      - price_vs_par  (last / par, if both available)
      - cy            (current yield from calculated_metrics, if available)
      - coupon
      - call_date     (ISO string)
      - security_type
      - fi_type
      - exchange
    """
    evaluate_new_ipo._sorter_id = SORTER_ID  # type: ignore[attr-defined]

    cutoff = date.today() - timedelta(days=NEW_IPO_DAYS)

    stmt = (
        select(
            Security.id,
            Security.symbol,
            Security.ipo_date,
            Security.par,
            Security.coupon,
            Security.call_date,
            Security.security_type,
            Security.fi_type,
            Security.exchange,
            Security.seniority,
            Security.frequency,
            Price.last.label("last_price"),
            CalculatedMetric.cy,
        )
        .outerjoin(Price, Price.security_id == Security.id)
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == Security.id)
        .where(
            Security.is_active.is_(True),
            Security.ipo_date >= cutoff,
            Security.ipo_date.is_not(None),
        )
        .order_by(Security.ipo_date.desc())
    )

    rows = (await session.execute(stmt)).all()

    matches: list[SorterMatch] = []
    today = date.today()

    for row in rows:
        days_since = (today - row.ipo_date).days

        price_vs_par: float | None = None
        if row.last_price and row.par and float(row.par) > 0:
            price_vs_par = round(float(row.last_price) / float(row.par), 4)

        meta: dict = {
            "days_since_ipo": days_since,
            "ipo_date": row.ipo_date.isoformat(),
            "security_type": row.security_type,
            "fi_type": row.fi_type,
            "exchange": row.exchange,
        }
        if price_vs_par is not None:
            meta["price_vs_par"] = price_vs_par
        if row.par is not None:
            meta["par"] = float(row.par)
        if row.cy is not None:
            meta["cy"] = float(row.cy)
        if row.coupon is not None:
            meta["coupon"] = float(row.coupon)
        if row.call_date is not None:
            meta["call_date"] = row.call_date.isoformat()
        if row.seniority is not None:
            meta["seniority"] = row.seniority
        if row.frequency is not None:
            meta["frequency"] = row.frequency

        # Confidence: high if < 7 days, medium otherwise
        confidence = "high" if days_since < 7 else "medium"

        matches.append(
            SorterMatch(
                security_id=row.id,
                sorter_id=SORTER_ID,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata=meta,
                expires_delta=None,  # lifecycle sorter — no explicit expiry
            )
        )

    logger.info(
        "new_ipo sorter: found %d securities with ipo_date in last %d days.",
        len(matches),
        NEW_IPO_DAYS,
    )
    return matches


# Attach sorter_id for registry introspection
evaluate_new_ipo._sorter_id = SORTER_ID  # type: ignore[attr-defined]
