"""
Daily benchmark fetch job.

Step 16.5: Fetch benchmark rates from FRED and store/upsert into benchmark_rates.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from calculations.batch_cy import run_cy_batch
from database import job_session_maker
from models.benchmark_rate import BenchmarkRate
from models.floating_rate_param import FloatingRateParam
from models.security import Security
from services.api_cache import invalidate_securities_cache
from services.fred_service import FredRateObservation, FredService, FredServiceError, TransientAPIError
from services.retry import retry_sync


@dataclass
class BenchmarkFetchResult:
    """Outcome summary for one benchmark-fetch run."""

    inserted: int = 0
    updated: int = 0
    failed: int = 0
    fetched: list[FredRateObservation] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    recalculation_symbols: int = 0
    recalculation: dict[str, int] | None = None


async def _upsert_one(
    *,
    observation: FredRateObservation,
    session,
) -> str:
    existing_result = await session.execute(
        select(BenchmarkRate).where(
            BenchmarkRate.benchmark_type == observation.benchmark_type,
            BenchmarkRate.rate_date == observation.rate_date,
        )
    )
    existing = existing_result.scalar_one_or_none()
    if existing:
        existing.rate_value = observation.rate_value
        existing.source = observation.source
        return "updated"

    session.add(
        BenchmarkRate(
            benchmark_type=observation.benchmark_type,
            rate_date=observation.rate_date,
            rate_value=observation.rate_value,
            source=observation.source,
        )
    )
    return "inserted"


async def fetch_and_store_benchmark_rates(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    fred_service: FredService | None = None,
) -> BenchmarkFetchResult:
    """
    Fetch SOFR + Treasuries from FRED and upsert into benchmark_rates.

    Returns:
        BenchmarkFetchResult with counts and per-run error details.
    """
    service = fred_service or FredService()
    result = BenchmarkFetchResult()

    planned_fetches = [
        ("SOFR",   service.fetch_latest_sofr),
        ("SOFR3M", service.fetch_latest_sofr3m),
        ("TY5Y",   service.fetch_latest_treasury_5y),
        ("TY10Y",  service.fetch_latest_treasury_10y),
        ("TB3M",   service.fetch_latest_tbill_3m),
    ]

    observations: list[FredRateObservation] = []
    for label, fetch_fn in planned_fetches:
        try:
            observation = retry_sync(
                fetch_fn,
                max_retries=2,
                backoff_delays=[5.0, 15.0],
                retryable_exceptions=(TransientAPIError,),
            )
            observations.append(observation)
            result.fetched.append(observation)
        except FredServiceError as exc:
            result.failed += 1
            result.errors.append(f"{label} fetch failed: {exc}")

    if not observations:
        return result

    async with session_maker() as session:
        for observation in observations:
            action = await _upsert_one(observation=observation, session=session)
            if action == "inserted":
                result.inserted += 1
            else:
                result.updated += 1
        await session.commit()

    # Step 16.6: After benchmark refresh, recalculate all floating-rate securities.
    if result.inserted > 0 or result.updated > 0:
        async with session_maker() as session:
            floaters_result = await session.execute(
                select(Security.symbol)
                .join(FloatingRateParam, FloatingRateParam.security_id == Security.id)
                .where(FloatingRateParam.benchmark_type.is_not(None))
            )
            floater_symbols = sorted({symbol for (symbol,) in floaters_result.all() if symbol})
            result.recalculation_symbols = len(floater_symbols)
            if floater_symbols:
                result.recalculation = await run_cy_batch(session, symbols=floater_symbols)
                await session.commit()
                invalidate_securities_cache(floater_symbols)

    return result

