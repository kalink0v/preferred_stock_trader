"""
Repair duplicate PFF ETF holding rows for the same preferred ticker.

Duplicates can appear as both a matched row (security_id set) and an unmatched
row (same raw_ticker), or rarely as multiple rows per snapshot if constraints
were bypassed. For each snapshot_date, we keep one row per canonical ticker
and delete the rest.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import async_sessionmaker
from database import job_session_maker
from models.etf_holding import EtfHolding
from models.security import Security

logger = logging.getLogger(__name__)

PFF_SYMBOL = "PFF"


@dataclass
class DedupePffHoldingsResult:
    """Result of a PFF holdings deduplication pass."""

    snapshot_dates_checked: int = 0
    duplicate_groups_found: int = 0
    rows_deleted: int = 0
    deleted_row_ids: list[int] = field(default_factory=list)


def _canonical_ticker_key(
    *,
    security_id: int | None,
    security_symbol: str | None,
    raw_ticker: str | None,
    row_id: int,
) -> str:
    """Single grouping key per preferred ticker within a snapshot."""
    if security_id is not None and security_symbol:
        return security_symbol.strip().upper()
    if raw_ticker and raw_ticker.strip():
        return raw_ticker.strip().upper()
    return f"__orphan_{row_id}"


def _keeper_sort_tuple(h: EtfHolding) -> tuple[int, float, int]:
    """Prefer matched rows, then higher market_value, then lower id."""
    matched_rank = 0 if h.security_id is not None else 1
    mv = float(h.market_value or 0)
    return (matched_rank, -mv, h.id)


async def dedupe_pff_etf_holdings(
    *,
    session_maker: async_sessionmaker = job_session_maker,
) -> DedupePffHoldingsResult:
    """
    For PFF only: within each snapshot_date, ensure at most one row per
    canonical preferred ticker. Deletes extra rows after picking the best keeper.
    """
    result = DedupePffHoldingsResult()

    async with session_maker() as session:
        dates_rows = await session.execute(
            select(EtfHolding.snapshot_date)
            .where(EtfHolding.etf_symbol == PFF_SYMBOL)
            .distinct()
            .order_by(EtfHolding.snapshot_date)
        )
        snapshot_dates: list[date] = [r[0] for r in dates_rows.all()]
        result.snapshot_dates_checked = len(snapshot_dates)

        for snap in snapshot_dates:
            q = (
                select(EtfHolding, Security.symbol)
                .outerjoin(Security, EtfHolding.security_id == Security.id)
                .where(
                    EtfHolding.etf_symbol == PFF_SYMBOL,
                    EtfHolding.snapshot_date == snap,
                )
            )
            rows = (await session.execute(q)).all()

            groups: dict[str, list[EtfHolding]] = {}
            for h, sym in rows:
                key = _canonical_ticker_key(
                    security_id=h.security_id,
                    security_symbol=sym,
                    raw_ticker=h.raw_ticker,
                    row_id=h.id,
                )
                groups.setdefault(key, []).append(h)

            to_delete: list[int] = []
            for ticker_key, holdings in groups.items():
                if len(holdings) <= 1:
                    continue
                result.duplicate_groups_found += 1
                ordered = sorted(holdings, key=_keeper_sort_tuple)
                keeper = ordered[0]
                for loser in ordered[1:]:
                    to_delete.append(loser.id)
                    logger.info(
                        "dedupe_pff: removing duplicate id=%s (keeper id=%s snapshot=%s key=%s)",
                        loser.id,
                        keeper.id,
                        snap.isoformat(),
                        ticker_key,
                    )

            if to_delete:
                await session.execute(delete(EtfHolding).where(EtfHolding.id.in_(to_delete)))
                result.rows_deleted += len(to_delete)
                result.deleted_row_ids.extend(to_delete)

        await session.commit()

    if result.rows_deleted:
        logger.warning(
            "dedupe_pff: deleted %s duplicate row(s) in %s group(s) across %s snapshot date(s).",
            result.rows_deleted,
            result.duplicate_groups_found,
            result.snapshot_dates_checked,
        )
    else:
        logger.info(
            "dedupe_pff: no duplicate PFF rows found (%s snapshot date(s) checked).",
            result.snapshot_dates_checked,
        )

    return result
