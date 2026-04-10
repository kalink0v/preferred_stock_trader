"""
Stocksorters classification job.

Phase 1 schedule: Once daily at 8:15 AM ET (Mon–Fri).
  - Only lifecycle sorters run in Phase 1 (new_ipo).
  - No FMP key required; uses existing DB data only.

Phase 2 will add a market-hours 5-minute schedule for behavioral + event-driven sorters.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from database import job_session_maker
from services.sorter_engine import run_all_sorters

logger = logging.getLogger(__name__)


@dataclass
class StocksorterRunResult:
    match_counts: dict[str, int] = field(default_factory=dict)
    total_matches: int = 0
    errors: list[str] = field(default_factory=list)


async def run_stocksorters() -> StocksorterRunResult:
    """
    Main job entry point.

    Opens a job-pool session, calls run_all_sorters, and returns a summary result.
    All exceptions from individual sorters are swallowed inside the engine;
    only session-level errors propagate here.
    """
    result = StocksorterRunResult()

    try:
        async with job_session_maker() as session:
            counts = await run_all_sorters(session)
        result.match_counts = counts
        result.total_matches = sum(counts.values())
    except Exception as exc:
        logger.exception("run_stocksorters: unhandled error during sorter run: %s", exc)
        result.errors.append(str(exc))

    logger.info(
        "run_stocksorters complete: total_matches=%d counts=%s errors=%d",
        result.total_matches,
        result.match_counts,
        len(result.errors),
    )
    return result
