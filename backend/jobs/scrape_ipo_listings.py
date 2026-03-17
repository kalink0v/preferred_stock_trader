"""
IPO listings scrape-and-ingest job.

Fetches the QOL IPO list, identifies new securities not yet in the DB,
scrapes their detail pages, and inserts them into securities + credit_ratings.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import job_session_maker
from models.credit_rating import CreditRating
from models.security import Security
from services.api_cache import invalidate_securities_cache
from services.quantumonline_service import QOLSecurityDetail, fetch_all_ipo_details

logger = logging.getLogger(__name__)


@dataclass
class IPOScrapeResult:
    tickers_found: int = 0
    new_tickers: int = 0
    inserted: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)
    new_symbols: list[str] = field(default_factory=list)


async def scrape_ipo_listings(
    session_maker: async_sessionmaker = job_session_maker,
) -> IPOScrapeResult:
    """
    Main job entry point.

    1. Call QOL service to get IPO list + detail pages.
    2. Query DB for existing symbols.
    3. Insert new Securities + CreditRating rows.
    4. Invalidate cache.
    """
    result = IPOScrapeResult()

    details = await fetch_all_ipo_details()
    result.tickers_found = len(details)

    if not details:
        logger.info("IPO scraper: no entries returned from QOL.")
        return result

    # Determine which symbols already exist in DB (case-insensitive: DB stores mixed-case like FOUR-pA)
    candidate_symbols_upper = {d.symbol.upper() for d in details}
    async with session_maker() as session:
        existing_rows = await session.execute(
            select(Security.symbol).where(
                func.upper(Security.symbol).in_(list(candidate_symbols_upper))
            )
        )
        existing_symbols: set[str] = {row[0].upper() for row in existing_rows.all()}

    new_details = [d for d in details if d.symbol.upper() not in existing_symbols]
    result.new_tickers = len(new_details)

    if not new_details:
        logger.info(
            "IPO scraper: %d tickers found, all already in DB.",
            result.tickers_found,
        )
        return result

    # Insert new securities
    for detail in new_details:
        try:
            await _insert_security(detail, session_maker)
            result.inserted += 1
            result.new_symbols.append(detail.symbol)
            logger.info("IPO scraper: inserted %s (%s)", detail.symbol, detail.company_name)
        except Exception as exc:
            logger.exception(
                "IPO scraper: failed to insert %s: %s", detail.symbol, exc
            )
            result.errors.append(f"{detail.symbol}: {exc}")
            result.skipped += 1

    # Invalidate cache so new securities appear immediately
    if result.inserted:
        try:
            invalidate_securities_cache()
        except Exception as exc:
            logger.warning("IPO scraper: cache invalidation failed: %s", exc)

    logger.info(
        "IPO scraper complete: found=%d new=%d inserted=%d skipped=%d errors=%d",
        result.tickers_found,
        result.new_tickers,
        result.inserted,
        result.skipped,
        len(result.errors),
    )
    return result


async def _insert_security(
    detail: QOLSecurityDetail,
    session_maker: async_sessionmaker,
) -> None:
    """Insert a new Security row and optional CreditRating row."""
    async with session_maker() as session:
        # Double-check it doesn't exist (race guard, case-insensitive)
        existing = await session.execute(
            select(Security).where(func.upper(Security.symbol) == detail.symbol.upper())
        )
        if existing.scalar_one_or_none() is not None:
            logger.info("IPO scraper: %s already exists, skipping insert.", detail.symbol)
            return

        security = Security(
            symbol=detail.symbol,
            company_name=detail.company_name or detail.symbol,
            common_stock_symbol=detail.common_stock_symbol,
            cusip=detail.cusip,
            exchange=detail.exchange,
            coupon=detail.coupon,
            annual_amount=detail.annual_amount,
            par=detail.par,
            call_date=detail.call_date,
            maturity_date=detail.maturity_date,
            ipo_date=detail.ipo_date,
            distribution_dates=detail.distribution_dates,
            frequency=detail.frequency,
            is_cumulative=detail.is_cumulative,
            is_tax_deductible=detail.is_tax_deductible,
            security_type=detail.security_type,
            issue_size=detail.issue_size,
            rate_type=detail.rate_type,
            seniority=detail.seniority,
            is_suspended=False,
            is_active=True,
        )
        session.add(security)
        await session.flush()  # get security.id

        # Insert credit rating if any ratings exist
        rating_date = detail.ipo_date or date.today()
        if detail.moodys_rating or detail.sp_rating:
            credit_rating = CreditRating(
                security_id=security.id,
                moodys_rating=detail.moodys_rating or None,
                moodys_date=rating_date if detail.moodys_rating else None,
                sp_rating=detail.sp_rating or None,
                sp_date=rating_date if detail.sp_rating else None,
            )
            session.add(credit_rating)

        await session.commit()
