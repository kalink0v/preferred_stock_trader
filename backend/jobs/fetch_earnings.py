"""
Earnings fetch job — Milestone 25.7.

Fetches upcoming earnings dates from FMP's calendar endpoint and updates
`next_report_date` + `next_eps_estimated` on every preferred/ETD security
whose `common_stock_symbol` matches a reporting company.

Also back-fills `eps` (last actual) and `eps_surprise` by fetching per-symbol
history for any security where those fields are still null and a common_stock_symbol
is present.

Strategy:
  1. Call `/stable/earnings-calendar?from=TODAY&to=TODAY+90d` — one request,
     returns all upcoming earnings in the window.
  2. Build a dict: common_stock_symbol → (date, eps_estimated).
  3. UPDATE securities SET next_report_date, next_eps_estimated WHERE
     common_stock_symbol IN (matched symbols).
  4. For securities whose eps/eps_surprise are null, call
     `fetch_earnings(symbol)` to get the most recent past quarter.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from database import async_session_maker
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError
from sqlalchemy import select

logger = logging.getLogger(__name__)


@dataclass
class EarningsFetchResult:
    calendar_rows_fetched: int = 0
    symbols_matched: int = 0
    securities_updated: int = 0
    eps_backfilled: int = 0
    errors: list[str] = field(default_factory=list)


async def fetch_and_store_earnings(
    *,
    session_maker: async_sessionmaker = async_session_maker,
    lookahead_days: int = 90,
) -> EarningsFetchResult:
    """
    Main entry point for the scheduled earnings fetch job.

    1. Pull upcoming earnings calendar from FMP (today → today + lookahead_days).
    2. Match against common_stock_symbol values in our DB.
    3. Update next_report_date + next_eps_estimated on matching securities.
    4. Optionally back-fill eps / eps_surprise for securities missing those fields.
    """
    result = EarningsFetchResult()

    try:
        fmp = FMPService()
    except FMPServiceError as exc:
        result.errors.append(f"FMP init: {exc}")
        return result

    today = date.today()
    to_date = today + timedelta(days=lookahead_days)

    # ── Step 1: fetch upcoming calendar ──────────────────────────────────────
    try:
        calendar_rows = fmp.fetch_earnings_calendar(
            from_date=today.isoformat(),
            to_date=to_date.isoformat(),
        )
    except FMPServiceError as exc:
        result.errors.append(f"fetch_earnings_calendar: {exc}")
        logger.error("Earnings calendar fetch failed: %s", exc)
        return result

    result.calendar_rows_fetched = len(calendar_rows)
    logger.info("Earnings calendar: %d rows returned for %s → %s", len(calendar_rows), today, to_date)

    if not calendar_rows:
        logger.warning("FMP earnings calendar returned 0 rows — skipping update.")
        return result

    # Build mapping: common_stock_symbol (upper) → (earliest upcoming date, eps_estimated)
    # If a company reports multiple times in the window, keep the nearest date.
    upcoming: dict[str, tuple[date, float | None]] = {}
    for row in calendar_rows:
        if row.date is None:
            continue
        sym = row.symbol.strip().upper()
        if sym not in upcoming or row.date < upcoming[sym][0]:
            upcoming[sym] = (row.date, row.eps_estimated)

    result.symbols_matched = len(upcoming)
    logger.info("Unique common stock symbols with upcoming earnings: %d", len(upcoming))

    # ── Step 2: update securities rows ───────────────────────────────────────
    updated = 0
    async with session_maker() as db:
        for common_sym, (report_date, eps_est) in upcoming.items():
            stmt = (
                update(Security)
                .where(Security.common_stock_symbol == common_sym)
                .values(
                    next_report_date=report_date,
                    next_eps_estimated=eps_est,
                )
            )
            r = await db.execute(stmt)
            updated += r.rowcount

        await db.commit()

    result.securities_updated = updated
    logger.info("Updated next_report_date/next_eps_estimated on %d security rows.", updated)

    # ── Step 3: back-fill eps / eps_surprise for securities missing them ──────
    backfilled = 0
    async with session_maker() as db:
        # Find distinct common_stock_symbols where at least one security is missing eps data
        missing_q = await db.execute(
            select(Security.common_stock_symbol)
            .where(
                Security.common_stock_symbol.isnot(None),
                Security.eps.is_(None),
            )
            .distinct()
            .limit(50)  # cap per run to avoid hammering FMP
        )
        missing_syms = [row[0] for row in missing_q.all()]

    logger.info("Back-filling eps for %d common stock symbols", len(missing_syms))

    for common_sym in missing_syms:
        try:
            history = fmp.fetch_earnings(common_sym)
        except FMPServiceError as exc:
            result.errors.append(f"fetch_earnings({common_sym}): {exc}")
            continue

        # Find the most recent past quarter with actual eps
        past = [
            row for row in history
            if row.date is not None and row.date < today and row.eps is not None
        ]
        if not past:
            continue

        most_recent = max(past, key=lambda r: r.date)  # type: ignore[arg-type]
        surprise = None
        if most_recent.eps is not None and most_recent.eps_estimated not in (None, 0):
            surprise = round(
                ((most_recent.eps - most_recent.eps_estimated) / abs(most_recent.eps_estimated)) * 100, 4
            )

        async with session_maker() as db:
            stmt = (
                update(Security)
                .where(Security.common_stock_symbol == common_sym)
                .values(
                    eps=most_recent.eps,
                    eps_estimated=most_recent.eps_estimated,
                    eps_report_date=most_recent.date,
                    eps_surprise=surprise,
                )
            )
            r = await db.execute(stmt)
            backfilled += r.rowcount
            await db.commit()

    result.eps_backfilled = backfilled
    logger.info("Back-filled eps fields on %d security rows.", backfilled)

    return result
