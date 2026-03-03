"""
ETF holdings fetch and store job.

Step 21.4: fetch one ETF snapshot (PFF first) and upsert rows into etf_holdings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import async_session_maker
from models.etf_holding import EtfHolding
from models.security import Security
from services.fmp_service import FMPETFHolding, FMPService


@dataclass
class EtfHoldingsStoreResult:
    etf_symbol: str
    snapshot_date: date
    fetched_rows: int = 0
    matched_rows: int = 0
    unmatched_symbols: list[str] = field(default_factory=list)
    inserted_rows: int = 0
    updated_rows: int = 0
    delta_rows: int = 0
    errors: list[str] = field(default_factory=list)


@dataclass
class EtfHoldingsBulkStoreResult:
    snapshot_date: date
    requested_etfs: int = 0
    processed_etfs: int = 0
    failed_etfs: int = 0
    inserted_rows: int = 0
    updated_rows: int = 0
    delta_rows: int = 0
    fetched_rows: int = 0
    matched_rows: int = 0
    unmatched_symbols: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    per_etf: dict[str, EtfHoldingsStoreResult] = field(default_factory=dict)


def _shares_to_int(value: float | None) -> int | None:
    if value is None:
        return None
    # FMP returns shares as numeric; store rounded integer share counts in BIGINT.
    return int(round(value))


def _security_symbol_aliases(symbol: str) -> list[str]:
    aliases = [candidate.upper() for candidate in FMPService._candidate_symbols(symbol)]
    primary_fmp = FMPService._primary_fmp_symbol(symbol).strip().upper()
    aliases.append(primary_fmp.replace("-", "."))
    seen: set[str] = set()
    ordered: list[str] = []
    for alias in aliases:
        if alias and alias not in seen:
            seen.add(alias)
            ordered.append(alias)
    return ordered


def _normalize_symbol_key(symbol: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", symbol.strip().upper())


def _normalize_cusip_key(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"[^A-Z0-9]", "", value.strip().upper())


async def fetch_and_store_etf_holdings_snapshot(
    *,
    etf_symbol: str = "PFF",
    snapshot_date: date | None = None,
    session_maker: async_sessionmaker = async_session_maker,
    fmp_service: FMPService | None = None,
) -> EtfHoldingsStoreResult:
    normalized_etf = etf_symbol.strip().upper()
    if not normalized_etf:
        raise ValueError("etf_symbol is required.")

    resolved_snapshot_date = snapshot_date or date.today()
    service = fmp_service or FMPService()
    holdings = service.fetch_etf_holdings(normalized_etf)
    result = EtfHoldingsStoreResult(
        etf_symbol=normalized_etf,
        snapshot_date=resolved_snapshot_date,
        fetched_rows=len(holdings),
    )
    if not holdings:
        return result

    async with session_maker() as session:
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

        matched_by_security_id: dict[int, FMPETFHolding] = {}
        for holding in holdings:
            holding_symbol = holding.symbol.strip().upper()
            security_id = cusip_to_security_id.get(_normalize_cusip_key(holding.cusip))
            if security_id is None:
                security_id = alias_to_security_id.get(holding_symbol)
            if security_id is None:
                security_id = compact_to_security_id.get(_normalize_symbol_key(holding_symbol))
            if security_id is None:
                result.unmatched_symbols.append(holding_symbol)
                continue
            existing_holding = matched_by_security_id.get(security_id)
            if existing_holding is None:
                matched_by_security_id[security_id] = holding
                continue

            existing_mv = existing_holding.market_value or 0.0
            incoming_mv = holding.market_value or 0.0
            if incoming_mv > existing_mv:
                matched_by_security_id[security_id] = holding
            result.errors.append(
                f"{holding_symbol}: duplicate mapped security_id={security_id}; kept higher market_value row"
            )

        result.matched_rows = len(matched_by_security_id)
        if not matched_by_security_id:
            return result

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

        # Step 21.5: compute deltas versus most recent prior snapshot date.
        previous_snapshot_date = await session.scalar(
            select(EtfHolding.snapshot_date)
            .where(
                EtfHolding.etf_symbol == normalized_etf,
                EtfHolding.snapshot_date < resolved_snapshot_date,
            )
            .order_by(EtfHolding.snapshot_date.desc())
            .limit(1)
        )
        previous_shares_by_security_id: dict[int, int | None] = {}
        if previous_snapshot_date is not None:
            previous_rows = await session.execute(
                select(EtfHolding.security_id, EtfHolding.shares).where(
                    EtfHolding.etf_symbol == normalized_etf,
                    EtfHolding.snapshot_date == previous_snapshot_date,
                    EtfHolding.security_id.in_(security_ids),
                )
            )
            previous_shares_by_security_id = {
                security_id: shares for security_id, shares in previous_rows.all()
            }

        for security_id, holding in matched_by_security_id.items():
            existing = existing_by_security_id.get(security_id)
            shares_value = _shares_to_int(holding.shares)
            previous_shares = previous_shares_by_security_id.get(security_id)
            delta_prev_day: float | None = None
            if shares_value is not None:
                if previous_snapshot_date is None:
                    delta_prev_day = None
                elif previous_shares is None:
                    delta_prev_day = float(shares_value)
                else:
                    delta_prev_day = float(shares_value - previous_shares)
            if delta_prev_day is not None:
                result.delta_rows += 1
            if existing is None:
                session.add(
                    EtfHolding(
                        etf_symbol=normalized_etf,
                        security_id=security_id,
                        snapshot_date=resolved_snapshot_date,
                        shares=shares_value,
                        weight_pct=holding.weight_pct,
                        market_value=holding.market_value,
                        delta_10d=delta_prev_day,
                        source="fmp",
                    )
                )
                result.inserted_rows += 1
                continue

            existing.shares = shares_value
            existing.weight_pct = holding.weight_pct
            existing.market_value = holding.market_value
            existing.delta_10d = delta_prev_day
            existing.source = "fmp"
            result.updated_rows += 1

        await session.commit()

    return result


async def fetch_and_store_all_tracked_etf_holdings(
    *,
    snapshot_date: date | None = None,
    etf_symbols: list[str] | None = None,
    session_maker: async_sessionmaker = async_session_maker,
    fmp_service: FMPService | None = None,
) -> EtfHoldingsBulkStoreResult:
    resolved_snapshot_date = snapshot_date or date.today()
    symbols = etf_symbols or list(FMPService.TRACKED_ETF_SYMBOLS)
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

    service = fmp_service or FMPService()
    for etf_symbol in normalized_symbols:
        try:
            result = await fetch_and_store_etf_holdings_snapshot(
                etf_symbol=etf_symbol,
                snapshot_date=resolved_snapshot_date,
                session_maker=session_maker,
                fmp_service=service,
            )
        except Exception as exc:
            bulk.failed_etfs += 1
            bulk.errors.append(f"{etf_symbol}: {exc}")
            continue

        bulk.processed_etfs += 1
        bulk.per_etf[etf_symbol] = result
        bulk.inserted_rows += result.inserted_rows
        bulk.updated_rows += result.updated_rows
        bulk.delta_rows += result.delta_rows
        bulk.fetched_rows += result.fetched_rows
        bulk.matched_rows += result.matched_rows
        bulk.unmatched_symbols.extend(result.unmatched_symbols)
        bulk.errors.extend(f"{etf_symbol}: {error}" for error in result.errors)

    return bulk
