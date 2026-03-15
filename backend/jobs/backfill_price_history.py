"""
One-time 52-week historical price backfill job.

Milestone 18.1: fetch and store daily price history from FMP for all symbols.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import job_session_maker
from models.price_history import PriceHistory
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError
from services.yahoo_service import YahooFinanceService


@dataclass
class PriceHistoryBackfillResult:
    requested_symbols: int = 0
    processed_symbols: int = 0
    failed_symbols: list[str] = field(default_factory=list)
    inserted_rows: int = 0
    updated_rows: int = 0
    empty_symbols: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    from_date: str = ""
    to_date: str = ""
    yahoo_resolved: int = 0
    yahoo_inserted: int = 0
    yahoo_updated: int = 0


async def _load_universe_symbol_ids(
    *,
    session_maker: async_sessionmaker,
) -> dict[str, int]:
    async with session_maker() as session:
        rows = await session.execute(select(Security.id, Security.symbol).order_by(Security.symbol.asc()))
        return {symbol: security_id for security_id, symbol in rows.all() if symbol}


def _resolve_backfill_range(
    *,
    from_date: str | None,
    to_date: str | None,
) -> tuple[str, str]:
    if from_date and to_date:
        return from_date, to_date
    today = date.today()
    start = today - timedelta(days=366)
    return start.isoformat(), today.isoformat()


async def backfill_price_history_52w(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    fmp_service: FMPService | None = None,
    symbol_limit: int | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    enable_yahoo_fallback: bool = True,
) -> PriceHistoryBackfillResult:
    symbol_to_id = await _load_universe_symbol_ids(session_maker=session_maker)
    symbols = sorted(symbol_to_id.keys())
    if symbol_limit is not None and symbol_limit > 0:
        symbols = symbols[:symbol_limit]

    range_from, range_to = _resolve_backfill_range(from_date=from_date, to_date=to_date)
    result = PriceHistoryBackfillResult(
        requested_symbols=len(symbols),
        from_date=range_from,
        to_date=range_to,
    )
    if not symbols:
        return result

    service = fmp_service or FMPService()
    run_fetched_at = datetime.now(tz=timezone.utc)

    async with session_maker() as session:
        for symbol in symbols:
            security_id = symbol_to_id[symbol]
            try:
                history_rows = service.fetch_historical_prices(
                    symbol=symbol,
                    from_date=range_from,
                    to_date=range_to,
                )
            except FMPServiceError as exc:
                result.failed_symbols.append(symbol)
                result.errors.append(f"{symbol}: {exc}")
                continue

            if not history_rows:
                result.empty_symbols.append(symbol)
                continue

            row_dates = [row.date for row in history_rows]
            existing_rows_result = await session.execute(
                select(PriceHistory).where(
                    PriceHistory.security_id == security_id,
                    PriceHistory.price_date.in_(row_dates),
                )
            )
            existing_by_date = {
                row.price_date: row for row in existing_rows_result.scalars().all()
            }

            for row in history_rows:
                existing = existing_by_date.get(row.date)
                if existing is None:
                    session.add(
                        PriceHistory(
                            security_id=security_id,
                            price_date=row.date,
                            open=row.open,
                            high=row.high,
                            low=row.low,
                            close=row.close,
                            volume=row.volume,
                            vwap=row.vwap,
                            source="fmp",
                            fetched_at=run_fetched_at,
                        )
                    )
                    result.inserted_rows += 1
                    continue

                existing.open = row.open
                existing.high = row.high
                existing.low = row.low
                existing.close = row.close
                existing.volume = row.volume
                existing.vwap = row.vwap
                existing.source = "fmp"
                existing.fetched_at = run_fetched_at
                result.updated_rows += 1

            result.processed_symbols += 1

        yahoo_candidates: list[str] = []
        seen_candidates: set[str] = set()
        for candidate in [*result.failed_symbols, *result.empty_symbols]:
            if candidate in seen_candidates:
                continue
            seen_candidates.add(candidate)
            yahoo_candidates.append(candidate)

        if enable_yahoo_fallback and yahoo_candidates:
            yahoo_svc = YahooFinanceService()
            yahoo_resolved_symbols: set[str] = set()
            for symbol in yahoo_candidates:
                security_id = symbol_to_id.get(symbol)
                if security_id is None:
                    continue
                try:
                    history_rows = await asyncio.to_thread(
                        yahoo_svc.fetch_historical_prices,
                        symbol,
                        range_from,
                        range_to,
                    )
                except Exception as exc:
                    result.errors.append(f"{symbol} (yahoo): {exc}")
                    continue

                if not history_rows:
                    continue

                row_dates = [row.date for row in history_rows]
                existing_rows_result = await session.execute(
                    select(PriceHistory).where(
                        PriceHistory.security_id == security_id,
                        PriceHistory.price_date.in_(row_dates),
                    )
                )
                existing_by_date = {
                    row.price_date: row for row in existing_rows_result.scalars().all()
                }

                for row in history_rows:
                    existing = existing_by_date.get(row.date)
                    if existing is None:
                        session.add(
                            PriceHistory(
                                security_id=security_id,
                                price_date=row.date,
                                open=row.open,
                                high=row.high,
                                low=row.low,
                                close=row.close,
                                volume=row.volume,
                                vwap=row.vwap,
                                source="yahoo",
                                fetched_at=run_fetched_at,
                            )
                        )
                        result.inserted_rows += 1
                        result.yahoo_inserted += 1
                        continue

                    existing.open = row.open
                    existing.high = row.high
                    existing.low = row.low
                    existing.close = row.close
                    existing.volume = row.volume
                    existing.vwap = row.vwap
                    existing.source = "yahoo"
                    existing.fetched_at = run_fetched_at
                    result.updated_rows += 1
                    result.yahoo_updated += 1

                yahoo_resolved_symbols.add(symbol)

            if yahoo_resolved_symbols:
                result.yahoo_resolved = len(yahoo_resolved_symbols)
                result.failed_symbols = [
                    symbol for symbol in result.failed_symbols if symbol not in yahoo_resolved_symbols
                ]
                result.empty_symbols = [
                    symbol for symbol in result.empty_symbols if symbol not in yahoo_resolved_symbols
                ]
                result.processed_symbols += len(yahoo_resolved_symbols)

        await session.commit()

    return result
