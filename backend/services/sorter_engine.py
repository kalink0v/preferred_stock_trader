"""
Stocksorters classification engine.

Provides:
- SorterMatch  — typed output from any sorter function
- SorterRegistry — registry of all registered sorter callables
- run_all_sorters — top-level entry point: loads data, fans out, upserts results

Design principles:
- Each sorter is an independent async function; a broken sorter does not block others.
- Results are upserted (deactivate previous, insert new) — one active row per
  (security_id, sorter_id) — so the table never bloats.
- The engine imports sorter modules lazily so Phase 2/3 modules can be added without
  touching this file.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Awaitable, Callable

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from models.sorter_result import SorterResult

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Public types
# ---------------------------------------------------------------------------

SorterFn = Callable[[AsyncSession], Awaitable[list["SorterMatch"]]]


@dataclass
class SorterMatch:
    """
    Typed result returned by a sorter function.

    Attributes
    ----------
    security_id:   FK to securities.id
    sorter_id:     Identifier string, e.g. "new_ipo"
    sorter_family: Family string, e.g. "lifecycle"
    confidence:    "high" | "medium" | "low"
    metadata:      Sorter-specific enrichment dict (stored as JSONB)
    expires_delta: Optional timedelta from now — how long before result is stale.
                   None = no expiry (good for lifecycle sorters like new_ipo).
    """

    security_id: int
    sorter_id: str
    sorter_family: str
    confidence: str = "medium"
    metadata: dict = field(default_factory=dict)
    expires_delta: timedelta | None = None


# ---------------------------------------------------------------------------
# Registry
# ---------------------------------------------------------------------------


class SorterRegistry:
    """Holds all registered sorter functions."""

    def __init__(self) -> None:
        self._sorters: list[SorterFn] = []

    def register(self, fn: SorterFn) -> SorterFn:
        """Register a sorter function. Can be used as a decorator."""
        self._sorters.append(fn)
        return fn

    @property
    def sorters(self) -> list[SorterFn]:
        return list(self._sorters)


# Module-level singleton registry
registry = SorterRegistry()


# ---------------------------------------------------------------------------
# Engine entry point
# ---------------------------------------------------------------------------


async def run_all_sorters(session: AsyncSession) -> dict[str, int]:
    """
    Run every registered sorter, then upsert results into sorter_results.

    Returns a dict of {sorter_id: match_count} for job logging.
    """
    # Import sorter modules so they self-register into the global registry.
    # Each module's top-level @registry.register decorators fire on import.
    import services.sorters.lifecycle  # noqa: F401  — Phase 1: new_ipo
    import services.sorters.behavioral  # noqa: F401  — Phase 2: active_buying/selling, range_chop, abnormal_price
    import services.sorters.event_driven  # noqa: F401  — Phase 2: unusual_vol_news, unusual_vol_no_news, sec_filing_reaction

    all_matches: list[SorterMatch] = []
    for sorter_fn in registry.sorters:
        try:
            matches = await sorter_fn(session)
            all_matches.extend(matches)
        except Exception:
            logger.exception(
                "Sorter '%s' raised an unhandled exception — skipping.",
                getattr(sorter_fn, "__name__", repr(sorter_fn)),
            )

    # ── Mutual exclusion: range-bound stocks are removed from price-activity sorters ──
    # A stock inside its 3-day intraday range cannot simultaneously be in
    # active_buying, active_selling, or abnormal_price.
    _PRICE_ACTIVITY_SORTERS = {"active_buying", "active_selling", "abnormal_price"}
    range_bound_ids = {m.security_id for m in all_matches if m.sorter_id == "range_chop"}
    if range_bound_ids:
        before = len(all_matches)
        all_matches = [
            m for m in all_matches
            if not (m.sorter_id in _PRICE_ACTIVITY_SORTERS and m.security_id in range_bound_ids)
        ]
        removed = before - len(all_matches)
        if removed:
            logger.info(
                "Mutual exclusion: removed %d price-activity matches for %d range-bound securities.",
                removed,
                len(range_bound_ids),
            )

    # ── Mutual exclusion: directional buying/selling preempts abnormal_price ──
    # If a security matched active_buying or active_selling, its abnormal_price match
    # is redundant — unless abnormal_price specifically flagged a 52w break, which is
    # a distinct signal worth preserving.
    directional_ids = {
        m.security_id
        for m in all_matches
        if m.sorter_id in ("active_buying", "active_selling")
    }
    if directional_ids:
        before = len(all_matches)
        all_matches = [
            m for m in all_matches
            if not (
                m.sorter_id == "abnormal_price"
                and m.security_id in directional_ids
                and not _has_52w_break(m.metadata)
            )
        ]
        removed = before - len(all_matches)
        if removed:
            logger.info(
                "Mutual exclusion: removed %d abnormal_price matches covered by directional sorters.",
                removed,
            )

    counts = await _upsert_results(session, all_matches)
    return counts


def _has_52w_break(metadata: dict) -> bool:
    """Return True if the abnormal_price metadata indicates a 52-week high/low break."""
    reasons = metadata.get("reasons") or []
    return "52w_high_break" in reasons or "52w_low_break" in reasons


async def _upsert_results(
    session: AsyncSession,
    matches: list[SorterMatch],
) -> dict[str, int]:
    """
    For each (security_id, sorter_id) pair:
    1. Mark all existing active rows as inactive.
    2. Insert a fresh active row.

    Returns match counts per sorter_id.
    """
    if not matches:
        return {}

    now = datetime.now(timezone.utc)
    counts: dict[str, int] = {}

    # Group matches by sorter_id for bulk deactivation
    by_sorter: dict[str, list[SorterMatch]] = {}
    for m in matches:
        by_sorter.setdefault(m.sorter_id, []).append(m)

    for sorter_id, sorter_matches in by_sorter.items():
        affected_ids = [m.security_id for m in sorter_matches]

        # Deactivate previous results for these securities under this sorter
        await session.execute(
            update(SorterResult)
            .where(
                SorterResult.sorter_id == sorter_id,
                SorterResult.security_id.in_(affected_ids),
                SorterResult.is_active.is_(True),
            )
            .values(is_active=False)
        )

        # Deactivate any securities that were previously active but no longer match
        # (security_ids NOT in the current batch)
        await session.execute(
            update(SorterResult)
            .where(
                SorterResult.sorter_id == sorter_id,
                SorterResult.security_id.not_in(affected_ids),
                SorterResult.is_active.is_(True),
            )
            .values(is_active=False)
        )

        # Insert new active rows
        for m in sorter_matches:
            expires_at = (now + m.expires_delta) if m.expires_delta else None
            session.add(
                SorterResult(
                    security_id=m.security_id,
                    sorter_id=m.sorter_id,
                    sorter_family=m.sorter_family,
                    confidence=m.confidence,
                    metadata_json=m.metadata or None,
                    detected_at=now,
                    expires_at=expires_at,
                    is_active=True,
                )
            )

        counts[sorter_id] = len(sorter_matches)

    # Deactivate any sorters that had active rows but produced zero matches this run
    # (those sorter_ids that are registered but returned no matches)
    active_sorter_ids_with_no_matches = set(
        s.__name__ if hasattr(s, "__name__") else ""
        for s in registry.sorters
    ) - set(by_sorter.keys())

    # More reliable: deactivate all active rows for sorters that ran but returned 0
    ran_sorter_ids = {m.sorter_id for m in matches}
    registered_sorter_ids = _get_registered_sorter_ids()
    for zero_sorter_id in registered_sorter_ids - ran_sorter_ids:
        await session.execute(
            update(SorterResult)
            .where(
                SorterResult.sorter_id == zero_sorter_id,
                SorterResult.is_active.is_(True),
            )
            .values(is_active=False)
        )

    await session.commit()
    logger.info(
        "Sorter upsert complete: %s",
        ", ".join(f"{k}={v}" for k, v in counts.items()),
    )
    return counts


def _get_registered_sorter_ids() -> set[str]:
    """Return the set of sorter_ids known to the registry (derived from module constants)."""
    # This is a best-effort — sorter modules export SORTER_ID constants.
    ids: set[str] = set()
    for fn in registry.sorters:
        sid = getattr(fn, "_sorter_id", None)
        if sid:
            ids.add(sid)
    return ids
