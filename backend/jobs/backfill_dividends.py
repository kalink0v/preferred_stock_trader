"""
Dividend history backfill/upsert job.

Milestone 19.2: fetch dividend history from FMP and store in dividends table.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import async_session_maker
from models.dividend import Dividend
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError, FMPDividend


@dataclass
class DividendBackfillResult:
    requested_symbols: int = 0
    processed_symbols: int = 0
    failed_symbols: list[str] = field(default_factory=list)
    empty_symbols: list[str] = field(default_factory=list)
    inserted_rows: int = 0
    updated_rows: int = 0
    changed_symbols: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    per_symbol_limit: int | None = None


def _resolved_frequency(dividend: FMPDividend, security_frequency: int | None) -> int | None:
    return dividend.frequency_per_year or security_frequency


def _is_suspended(amount: float | None) -> bool:
    return amount is not None and amount <= 0.0


async def _load_universe_symbol_rows(
    *,
    session_maker: async_sessionmaker,
) -> list[tuple[int, str, int | None]]:
    async with session_maker() as session:
        rows = await session.execute(
            select(Security.id, Security.symbol, Security.frequency).order_by(Security.symbol.asc())
        )
        return [(security_id, symbol, frequency) for security_id, symbol, frequency in rows.all() if symbol]


async def backfill_dividend_history(
    *,
    session_maker: async_sessionmaker = async_session_maker,
    fmp_service: FMPService | None = None,
    symbol_limit: int | None = None,
    per_symbol_limit: int | None = None,
) -> DividendBackfillResult:
    if per_symbol_limit is not None and per_symbol_limit <= 0:
        raise ValueError("per_symbol_limit must be greater than zero when provided.")

    symbol_rows = await _load_universe_symbol_rows(session_maker=session_maker)
    if symbol_limit is not None and symbol_limit > 0:
        symbol_rows = symbol_rows[:symbol_limit]

    result = DividendBackfillResult(
        requested_symbols=len(symbol_rows),
        per_symbol_limit=per_symbol_limit,
    )
    if not symbol_rows:
        return result

    service = fmp_service or FMPService()

    async with session_maker() as session:
        for security_id, symbol, security_frequency in symbol_rows:
            symbol_changed = False
            try:
                history_rows = service.fetch_dividends(symbol=symbol, limit=per_symbol_limit)
            except FMPServiceError as exc:
                result.failed_symbols.append(symbol)
                result.errors.append(f"{symbol}: {exc}")
                continue

            result.processed_symbols += 1
            if not history_rows:
                result.empty_symbols.append(symbol)
                continue

            row_dates = [row.ex_date for row in history_rows if row.ex_date is not None]
            if not row_dates:
                result.empty_symbols.append(symbol)
                continue

            existing_rows_result = await session.execute(
                select(Dividend).where(
                    Dividend.security_id == security_id,
                    Dividend.ex_date.in_(row_dates),
                )
            )
            existing_by_date = {row.ex_date: row for row in existing_rows_result.scalars().all()}

            for row in history_rows:
                if row.ex_date is None:
                    continue

                resolved_frequency = _resolved_frequency(row, security_frequency)
                existing = existing_by_date.get(row.ex_date)
                if existing is None:
                    session.add(
                        Dividend(
                            security_id=security_id,
                            ex_date=row.ex_date,
                            declared_date=row.declaration_date,
                            payment_date=row.payment_date,
                            amount=row.amount,
                            frequency=resolved_frequency,
                            is_suspended=_is_suspended(row.amount),
                            source="fmp",
                        )
                    )
                    result.inserted_rows += 1
                    symbol_changed = True
                    continue

                existing.declared_date = row.declaration_date
                existing.payment_date = row.payment_date
                existing.amount = row.amount
                existing.frequency = resolved_frequency
                existing.is_suspended = _is_suspended(row.amount)
                existing.source = "fmp"
                result.updated_rows += 1
                symbol_changed = True

            if symbol_changed:
                result.changed_symbols.append(symbol)

        await session.commit()

    return result
