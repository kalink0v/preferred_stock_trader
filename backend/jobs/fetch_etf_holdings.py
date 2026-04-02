"""
ETF holdings fetch and store job.

Data sources (official-site scrapers only):

  PFF              → iShares/BlackRock website scraper (no API key required).
  PGX / PGF / VRP  → Invesco website scraper via Playwright (no API key required).
  FPE              → First Trust website scraper via Playwright (no API key required).

ETFs removed (FMP data was unreliable — future dates, incorrect holdings):
  PSK, PFXF, PFFD, EPRF, PFFA, PFFV, PFFR, SPFF, PFLD
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import job_session_maker
from models.etf_holding import EtfHolding
from models.security import Security
from services.circuit_breaker import CircuitBreaker
from services.ishares_service import ISHARES_ETF_CATALOG, fetch_ishares_holdings
from services.invesco_service import INVESCO_ETF_CATALOG, fetch_invesco_holdings
from services.first_trust_service import FIRST_TRUST_ETF_CATALOG, fetch_first_trust_holdings

logger = logging.getLogger(__name__)

# Pattern for preferred-stock symbols in compact FMP form (e.g. "BMLpL" → base="BML", suffix="L").
_PREFERRED_SYMBOL_RE = re.compile(r"^([A-Za-z]+)p([A-Za-z0-9]+)$")

# Official-site scrapers
ISHARES_ETF_SYMBOLS: frozenset[str] = frozenset(ISHARES_ETF_CATALOG.keys())
INVESCO_ETF_SYMBOLS: frozenset[str] = frozenset(INVESCO_ETF_CATALOG.keys())
FIRST_TRUST_ETF_SYMBOLS: frozenset[str] = frozenset(FIRST_TRUST_ETF_CATALOG.keys())

SCRAPER_ETF_SYMBOLS: frozenset[str] = (
    ISHARES_ETF_SYMBOLS | INVESCO_ETF_SYMBOLS | FIRST_TRUST_ETF_SYMBOLS
)

# All supported ETF symbols (scrapers only; FMP sources removed as unreliable)
ALL_SUPPORTED_ETF_SYMBOLS: frozenset[str] = SCRAPER_ETF_SYMBOLS

_BACKEND_DIR = Path(__file__).resolve().parent.parent
_invesco_circuit = CircuitBreaker(
    name="invesco_scraper",
    failure_threshold=3,
    cooldown_seconds=3600.0,
    state_files=[_BACKEND_DIR / ".invesco_browser_state.json"],
)
_first_trust_circuit = CircuitBreaker(
    name="first_trust_scraper",
    failure_threshold=3,
    cooldown_seconds=3600.0,
    state_files=[_BACKEND_DIR / ".first_trust_browser_state.json"],
)


@dataclass
class EtfHoldingsStoreResult:
    etf_symbol: str
    snapshot_date: date
    source: str = "unknown"
    fetched_rows: int = 0
    matched_rows: int = 0
    unmatched_rows: int = 0
    unmatched_symbols: list[str] = field(default_factory=list)
    inserted_rows: int = 0
    updated_rows: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class EtfHoldingsBulkStoreResult:
    snapshot_date: date
    requested_etfs: int = 0
    processed_etfs: int = 0
    failed_etfs: int = 0
    inserted_rows: int = 0
    updated_rows: int = 0
    fetched_rows: int = 0
    matched_rows: int = 0
    unmatched_symbols: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    per_etf: dict[str, EtfHoldingsStoreResult] = field(default_factory=dict)


def _shares_to_int(value: float | None) -> int | None:
    if value is None:
        return None
    return int(round(value))


def _security_symbol_aliases(symbol: str) -> list[str]:
    """
    Return all lookup aliases for a DB security symbol (handles dash/dot/compact variants).

    Preferred-stock symbols may be stored in several notations:
      BML-PL  (dash — canonical DB form)
      BMLpL   (FMP compact form)
      BML.PL  (dot — some ETF providers)
      BMLPL   (no separator — compact key used by _normalize_symbol_key)
    """
    normalized = symbol.strip().upper()
    if not normalized:
        return []

    candidates: list[str] = []
    seen: set[str] = set()

    def add(value: str) -> None:
        v = value.strip().upper()
        if v and v not in seen:
            seen.add(v)
            candidates.append(v)

    preferred_match = _PREFERRED_SYMBOL_RE.match(symbol.strip())
    if preferred_match:
        base, suffix = preferred_match.groups()
        base, suffix = base.upper(), suffix.upper()
        add(f"{base}-P{suffix}")   # canonical dash form
        add(f"{base}.P{suffix}")   # dot form
        add(normalized)            # original compact form (e.g. BMLpL → BMLPL after upper)
    elif "-" in normalized:
        add(normalized)
        add(normalized.replace("-", "."))
        add(normalized.replace("-", "P"))
    elif "." in normalized:
        add(normalized)
        add(normalized.replace(".", "-"))
    else:
        add(normalized)

    # Always include the dot variant of the dash primary (catches edge cases).
    if candidates:
        dot_variant = candidates[0].replace("-", ".")
        add(dot_variant)

    return candidates


def _normalize_symbol_key(symbol: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", symbol.strip().upper())


def _normalize_cusip_key(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"[^A-Z0-9]", "", value.strip().upper())


async def _fetch_holdings_for_etf(
    etf_symbol: str,
    *,
    bypass_circuit_breaker: bool = False,
) -> tuple[list[Any], str, date | None]:
    """
    Fetch holdings for one ETF from the appropriate scraper source.

    Returns (holdings, source_tag, snapshot_date_override).
    snapshot_date_override is the date reported by the fund provider (or None → caller uses scheduled date).

    Raises RuntimeError for unsupported ETF symbols.
    """
    if etf_symbol in ISHARES_ETF_SYMBOLS:
        fetch_result = fetch_ishares_holdings(etf_symbol)
        if fetch_result.errors and not fetch_result.holdings:
            raise RuntimeError(f"iShares fetch failed: {'; '.join(fetch_result.errors)}")
        return fetch_result.holdings, "ishares", fetch_result.snapshot_date

    if etf_symbol in INVESCO_ETF_SYMBOLS:
        if not bypass_circuit_breaker and not _invesco_circuit.should_attempt():
            raise RuntimeError(
                "Invesco scraper circuit is OPEN (consecutive failures >= "
                f"{_invesco_circuit.failure_threshold}). Skipping {etf_symbol}. "
                "Will probe again after cooldown."
            )
        try:
            fetch_result = await fetch_invesco_holdings(etf_symbol)
            if fetch_result.errors and not fetch_result.holdings:
                raise RuntimeError(f"Invesco fetch failed: {'; '.join(fetch_result.errors)}")
        except Exception:
            _invesco_circuit.record_failure()
            raise
        _invesco_circuit.record_success()
        return fetch_result.holdings, "invesco", fetch_result.snapshot_date

    if etf_symbol in FIRST_TRUST_ETF_SYMBOLS:
        if not bypass_circuit_breaker and not _first_trust_circuit.should_attempt():
            raise RuntimeError(
                "First Trust scraper circuit is OPEN (consecutive failures >= "
                f"{_first_trust_circuit.failure_threshold}). Skipping {etf_symbol}. "
                "Will probe again after cooldown."
            )
        try:
            fetch_result = await fetch_first_trust_holdings(etf_symbol)
            if fetch_result.errors and not fetch_result.holdings:
                raise RuntimeError(f"First Trust fetch failed: {'; '.join(fetch_result.errors)}")
        except Exception:
            _first_trust_circuit.record_failure()
            raise
        _first_trust_circuit.record_success()
        return fetch_result.holdings, "first_trust", fetch_result.snapshot_date

    raise RuntimeError(
        f"{etf_symbol} is not supported. "
        f"Supported ETFs: {sorted(ALL_SUPPORTED_ETF_SYMBOLS)}"
    )


def get_scraper_circuit_status() -> dict[str, dict[str, Any]]:
    """Return circuit breaker status for Playwright-backed scrapers."""
    return {
        "invesco": _invesco_circuit.status(),
        "first_trust": _first_trust_circuit.status(),
    }


async def fetch_and_store_etf_holdings_snapshot(
    *,
    etf_symbol: str = "PFF",
    snapshot_date: date | None = None,
    session_maker: async_sessionmaker = job_session_maker,
    bypass_circuit_breaker: bool = False,
) -> EtfHoldingsStoreResult:
    """
    Fetch and upsert one ETF's holdings snapshot.

    Snapshot date precedence:
      1. Date returned by the scraper (fund provider's reported date).
      2. Caller-supplied snapshot_date.
      3. date.today() as last resort.

    All unmatched holdings are stored with security_id=None and raw fields.
    """
    normalized_etf = etf_symbol.strip().upper()
    if not normalized_etf:
        raise ValueError("etf_symbol is required.")

    holdings, source_tag, date_override = await _fetch_holdings_for_etf(
        normalized_etf,
        bypass_circuit_breaker=bypass_circuit_breaker,
    )

    resolved_snapshot_date = date_override or snapshot_date or date.today()

    result = EtfHoldingsStoreResult(
        etf_symbol=normalized_etf,
        snapshot_date=resolved_snapshot_date,
        source=source_tag,
        fetched_rows=len(holdings),
    )
    if not holdings:
        result.errors.append(f"No holdings returned from {source_tag} for {normalized_etf}.")
        return result

    logger.info(
        "Fetched %d holdings for %s from %s (date=%s)",
        len(holdings), normalized_etf, source_tag, resolved_snapshot_date,
    )

    async with session_maker() as session:
        # Build lookup maps from securities table
        security_rows = await session.execute(select(Security.id, Security.symbol, Security.cusip))
        alias_to_security_id: dict[str, int] = {}
        compact_to_security_id: dict[str, int] = {}
        cusip_to_security_id: dict[str, int] = {}
        for security_id, symbol, cusip in security_rows.all():
            if not symbol:
                continue
            for alias in _security_symbol_aliases(symbol):
                alias_to_security_id.setdefault(alias, security_id)
                compact = _normalize_symbol_key(alias)
                if compact:
                    compact_to_security_id.setdefault(compact, security_id)
            normalized_cusip = _normalize_cusip_key(cusip)
            if normalized_cusip:
                cusip_to_security_id.setdefault(normalized_cusip, security_id)

        # Classify each holding as matched or unmatched
        matched_by_security_id: dict[int, Any] = {}
        unmatched_holdings: list[Any] = []

        for holding in holdings:
            holding_symbol = holding.symbol.strip().upper()
            security_id = cusip_to_security_id.get(_normalize_cusip_key(holding.cusip))
            if security_id is None:
                security_id = alias_to_security_id.get(holding_symbol)
            if security_id is None:
                security_id = compact_to_security_id.get(_normalize_symbol_key(holding_symbol))
            if security_id is None:
                result.unmatched_symbols.append(holding_symbol)
                unmatched_holdings.append(holding)
                continue
            # De-duplicate: keep highest market_value when same security maps to multiple rows
            existing_h = matched_by_security_id.get(security_id)
            if existing_h is None:
                matched_by_security_id[security_id] = holding
                continue
            existing_mv = existing_h.market_value or 0.0
            incoming_mv = holding.market_value or 0.0
            if incoming_mv > existing_mv:
                matched_by_security_id[security_id] = holding
            result.errors.append(
                f"{holding_symbol}: duplicate security_id={security_id}; kept higher market_value row"
            )

        result.matched_rows = len(matched_by_security_id)
        result.unmatched_rows = len(unmatched_holdings)

        # ── Upsert MATCHED rows ───────────────────────────────────────────────
        if matched_by_security_id:
            security_ids = list(matched_by_security_id.keys())
            existing_rows = await session.execute(
                select(EtfHolding).where(
                    EtfHolding.etf_symbol == normalized_etf,
                    EtfHolding.snapshot_date == resolved_snapshot_date,
                    EtfHolding.security_id.in_(security_ids),
                )
            )
            existing_by_security_id = {
                row.security_id: row for row in existing_rows.scalars().all()
            }

            for security_id, holding in matched_by_security_id.items():
                existing = existing_by_security_id.get(security_id)
                shares_value = _shares_to_int(holding.shares)

                if existing is None:
                    session.add(EtfHolding(
                        etf_symbol=normalized_etf,
                        security_id=security_id,
                        snapshot_date=resolved_snapshot_date,
                        shares=shares_value,
                        weight_pct=holding.weight_pct,
                        market_value=holding.market_value,
                        source=source_tag,
                    ))
                    result.inserted_rows += 1
                else:
                    existing.shares = shares_value
                    existing.weight_pct = holding.weight_pct
                    existing.market_value = holding.market_value
                    existing.source = source_tag
                    result.updated_rows += 1

        # ── Upsert UNMATCHED rows (security_id=None, raw fields stored) ───────
        if unmatched_holdings:
            # Deduplicate by raw_ticker (keep highest market_value).
            # Skip cash/placeholder rows (ticker == etf_symbol or empty).
            deduped_unmatched: dict[str, Any] = {}
            for holding in unmatched_holdings:
                raw_ticker = holding.symbol.strip().upper()
                if not raw_ticker or raw_ticker == normalized_etf:
                    continue
                existing_h = deduped_unmatched.get(raw_ticker)
                if existing_h is None:
                    deduped_unmatched[raw_ticker] = holding
                elif (holding.market_value or 0.0) > (existing_h.market_value or 0.0):
                    deduped_unmatched[raw_ticker] = holding

            if deduped_unmatched:
                raw_tickers = list(deduped_unmatched.keys())
                existing_unmatched = await session.execute(
                    select(EtfHolding).where(
                        EtfHolding.etf_symbol == normalized_etf,
                        EtfHolding.snapshot_date == resolved_snapshot_date,
                        EtfHolding.security_id.is_(None),
                        EtfHolding.raw_ticker.in_(raw_tickers),
                    )
                )
                existing_unmatched_by_ticker = {
                    row.raw_ticker: row for row in existing_unmatched.scalars().all()
                }

                for raw_ticker, holding in deduped_unmatched.items():
                    existing = existing_unmatched_by_ticker.get(raw_ticker)
                    shares_value = _shares_to_int(holding.shares)
                    raw_cusip = getattr(holding, "cusip", None)
                    raw_name = holding.name

                    if existing is None:
                        session.add(EtfHolding(
                            etf_symbol=normalized_etf,
                            security_id=None,
                            snapshot_date=resolved_snapshot_date,
                            shares=shares_value,
                            weight_pct=holding.weight_pct,
                            market_value=holding.market_value,
                            delta_10d=None,
                            source=source_tag,
                            raw_ticker=raw_ticker,
                            raw_name=raw_name,
                            raw_cusip=raw_cusip,
                        ))
                        result.inserted_rows += 1
                    else:
                        existing.shares = shares_value
                        existing.weight_pct = holding.weight_pct
                        existing.market_value = holding.market_value
                        existing.raw_name = raw_name
                        existing.raw_cusip = raw_cusip
                        existing.source = source_tag
                        result.updated_rows += 1

        await session.commit()

    logger.info(
        "Stored %s holdings for %s (date=%s source=%s matched=%d unmatched=%d "
        "inserted=%d updated=%d errors=%d)",
        result.fetched_rows, normalized_etf, resolved_snapshot_date, source_tag,
        result.matched_rows, result.unmatched_rows,
        result.inserted_rows, result.updated_rows, len(result.errors),
    )
    return result


async def fetch_and_store_all_tracked_etf_holdings(
    *,
    snapshot_date: date | None = None,
    etf_symbols: list[str] | None = None,
    session_maker: async_sessionmaker = job_session_maker,
) -> EtfHoldingsBulkStoreResult:
    """
    Fetch and store holdings for all supported ETFs (scraper sources only).

    Supported: PFF (iShares), PGX / PGF / VRP (Invesco), FPE (First Trust).
    All other ETFs are unsupported and will raise an error.
    """
    resolved_snapshot_date = snapshot_date or date.today()
    symbols = etf_symbols or sorted(ALL_SUPPORTED_ETF_SYMBOLS)
    normalized_symbols: list[str] = []
    seen: set[str] = set()
    for symbol in symbols:
        cleaned = symbol.strip().upper()
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        normalized_symbols.append(cleaned)

    bulk = EtfHoldingsBulkStoreResult(
        snapshot_date=resolved_snapshot_date,
        requested_etfs=len(normalized_symbols),
    )
    if not normalized_symbols:
        return bulk

    for etf_symbol in normalized_symbols:
        try:
            result = await fetch_and_store_etf_holdings_snapshot(
                etf_symbol=etf_symbol,
                snapshot_date=resolved_snapshot_date,
                session_maker=session_maker,
            )
        except Exception as exc:
            logger.exception("Failed to fetch/store holdings for %s: %s", etf_symbol, exc)
            bulk.failed_etfs += 1
            bulk.errors.append(f"{etf_symbol}: {exc}")
            continue

        bulk.processed_etfs += 1
        bulk.per_etf[etf_symbol] = result
        bulk.inserted_rows += result.inserted_rows
        bulk.updated_rows += result.updated_rows
        bulk.fetched_rows += result.fetched_rows
        bulk.matched_rows += result.matched_rows
        bulk.unmatched_symbols.extend(result.unmatched_symbols)
        bulk.errors.extend(f"{etf_symbol}: {error}" for error in result.errors)

    return bulk
