"""
Daily dividend fetch job.

Step 19.3: check for new dividend declarations daily and upsert them.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import async_sessionmaker

from calculations.batch_cy import run_cy_batch
from database import async_session_maker
from jobs.backfill_dividends import DividendBackfillResult, backfill_dividend_history
from services.api_cache import invalidate_securities_cache


@dataclass
class DividendFetchJobResult:
    requested_symbols: int = 0
    processed_symbols: int = 0
    failed_symbols: int = 0
    empty_symbols: int = 0
    inserted_rows: int = 0
    updated_rows: int = 0
    recalculation_symbols: int = 0
    recalculation: dict[str, int] | None = None
    errors: list[str] | None = None


def _to_job_result(result: DividendBackfillResult) -> DividendFetchJobResult:
    return DividendFetchJobResult(
        requested_symbols=result.requested_symbols,
        processed_symbols=result.processed_symbols,
        failed_symbols=len(result.failed_symbols),
        empty_symbols=len(result.empty_symbols),
        inserted_rows=result.inserted_rows,
        updated_rows=result.updated_rows,
        errors=result.errors,
    )


async def fetch_and_store_dividends_daily(
    *,
    session_maker: async_sessionmaker = async_session_maker,
    symbol_limit: int | None = None,
    per_symbol_limit: int = 24,
) -> DividendFetchJobResult:
    """
    Fetch recent dividend history for each symbol and upsert to dividends table.

    The job runs daily and is designed to catch new declarations and ex-dates.
    """
    backfill_result = await backfill_dividend_history(
        session_maker=session_maker,
        symbol_limit=symbol_limit,
        per_symbol_limit=per_symbol_limit,
    )
    job_result = _to_job_result(backfill_result)

    changed_symbols = sorted(set(backfill_result.changed_symbols))
    if changed_symbols:
        async with session_maker() as session:
            job_result.recalculation_symbols = len(changed_symbols)
            job_result.recalculation = await run_cy_batch(session, symbols=changed_symbols)
            await session.commit()
        invalidate_securities_cache(changed_symbols)

    return job_result
