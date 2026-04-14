"""
Universe price fetch job.

Step 17.4/17.5: Fetch prices in batches and store into prices table.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from datetime import date

from calculations.batch_cy import run_cy_batch
from calculations.technical_metrics import run_technical_metrics_batch
from database import job_session_maker
from models.price import Price
from models.price_history import PriceHistory
from models.security import Security
from services.api_cache import invalidate_securities_cache
from services.fmp_service import FMPMultiBatchPriceFetchResult, FMPPriceQuote, FMPService
from services.yahoo_service import YahooFinanceService


@dataclass
class PriceFetchResult:
    requested_symbols: int = 0
    fetched_quotes: int = 0
    missing_symbols: list[str] = field(default_factory=list)
    batch_count: int = 0
    batch_size: int = 0
    quotes: list[FMPPriceQuote] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    inserted_prices: int = 0
    updated_prices: int = 0
    stored_quotes: int = 0
    recalculation_symbols: int = 0
    recalculation: dict[str, int] | None = None
    yahoo_fetched: int = 0
    yahoo_errors: list[str] = field(default_factory=list)
    yahoo_symbols: list[str] = field(default_factory=list)


async def _load_universe_symbols(*, session_maker: async_sessionmaker) -> list[str]:
    async with session_maker() as session:
        result = await session.execute(select(Security.symbol).order_by(Security.symbol.asc()))
        return [symbol for (symbol,) in result.all() if symbol]


def _apply_quote_to_existing_price(
    price_row: Price,
    quote: FMPPriceQuote,
    fetched_at: datetime,
) -> None:
    price_row.last = quote.price
    if quote.prev_close is not None:
        price_row.close = quote.prev_close
    if quote.change is not None:
        price_row.net_change = quote.change
    if quote.change_pct is not None:
        price_row.change_pct = quote.change_pct
    if quote.volume is not None:
        price_row.volume = quote.volume
    if quote.year_high is not None:
        price_row.high_52w = quote.year_high
    if quote.year_low is not None:
        price_row.low_52w = quote.year_low
    if quote.bid is not None:
        price_row.bid = quote.bid
    if quote.ask is not None:
        price_row.ask = quote.ask
    price_row.fetched_at = fetched_at


async def fetch_prices_for_universe(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    fmp_service: FMPService | None = None,
    batch_size: int = 100,
    symbol_limit: int | None = None,
    enable_yahoo_fallback: bool = True,
) -> PriceFetchResult:
    """
    Fetch latest quotes for all securities in the database using FMP batch requests.

    This step intentionally does not write prices to the DB. Storage/upsert is handled in Step 17.5.
    """
    symbols = await _load_universe_symbols(session_maker=session_maker)
    if symbol_limit is not None and symbol_limit > 0:
        symbols = symbols[:symbol_limit]
    if not symbols:
        return PriceFetchResult(batch_size=batch_size)

    service = fmp_service or FMPService()
    batch_result: FMPMultiBatchPriceFetchResult = service.fetch_latest_prices_batched(
        symbols,
        batch_size=batch_size,
    )

    fetched_symbol_set = {quote.symbol for quote in batch_result.quotes}
    missing_symbols = [symbol for symbol in symbols if symbol not in fetched_symbol_set]

    yahoo_quotes: list[FMPPriceQuote] = []
    yahoo_errors: list[str] = []
    if enable_yahoo_fallback and missing_symbols:
        try:
            yahoo_service = YahooFinanceService()
            yahoo_quotes = await asyncio.to_thread(
                yahoo_service.fetch_prices_batch,
                missing_symbols,
            )
        except Exception as exc:
            yahoo_errors.append(f"Yahoo fallback failed: {exc}")

    all_quotes = list(batch_result.quotes) + yahoo_quotes
    yahoo_symbol_set = {quote.symbol for quote in yahoo_quotes}
    still_missing_symbols = [symbol for symbol in missing_symbols if symbol not in yahoo_symbol_set]

    return PriceFetchResult(
        requested_symbols=len(symbols),
        fetched_quotes=len(all_quotes),
        missing_symbols=still_missing_symbols,
        batch_count=batch_result.batch_count,
        batch_size=batch_result.batch_size,
        quotes=all_quotes,
        errors=batch_result.errors + yahoo_errors,
        yahoo_fetched=len(yahoo_quotes),
        yahoo_errors=yahoo_errors,
        yahoo_symbols=[quote.symbol for quote in yahoo_quotes],
    )


async def fetch_and_store_prices_for_universe(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    fmp_service: FMPService | None = None,
    batch_size: int = 100,
    symbol_limit: int | None = None,
) -> PriceFetchResult:
    """
    Fetch latest quotes for the universe and upsert them into the prices table.

    Step 17.6: after successful price upsert, trigger yield recalculation for
    the stored symbols.
    """
    result = await fetch_prices_for_universe(
        session_maker=session_maker,
        fmp_service=fmp_service,
        batch_size=batch_size,
        symbol_limit=symbol_limit,
    )
    if not result.quotes:
        return result

    run_fetched_at = datetime.now(tz=timezone.utc)

    async with session_maker() as session:
        security_rows = await session.execute(select(Security.id, Security.symbol))
        symbol_to_id = {symbol: security_id for security_id, symbol in security_rows.all() if symbol}

        target_security_ids = [
            security_id
            for security_id in (symbol_to_id.get(quote.symbol) for quote in result.quotes)
            if security_id is not None
        ]
        existing_price_rows = await session.execute(
            select(Price).where(Price.security_id.in_(target_security_ids))
        )
        existing_by_security_id = {
            row.security_id: row for row in existing_price_rows.scalars().all()
        }

        inserted = 0
        updated = 0
        stored = 0
        stored_symbols: set[str] = set()

        for quote in result.quotes:
            security_id = symbol_to_id.get(quote.symbol)
            if security_id is None:
                result.errors.append(f"{quote.symbol}: symbol not found in securities table")
                continue

            existing = existing_by_security_id.get(security_id)
            if existing is None:
                session.add(
                    Price(
                        security_id=security_id,
                        last=quote.price,
                        close=quote.prev_close,
                        net_change=quote.change,
                        change_pct=quote.change_pct,
                        volume=quote.volume,
                        high_52w=quote.year_high,
                        low_52w=quote.year_low,
                        bid=quote.bid,
                        ask=quote.ask,
                        fetched_at=run_fetched_at,
                    )
                )
                inserted += 1
                stored += 1
                stored_symbols.add(quote.symbol)
                continue

            _apply_quote_to_existing_price(existing, quote, run_fetched_at)
            updated += 1
            stored += 1
            stored_symbols.add(quote.symbol)

        await session.commit()

        # Write today's OHLCV + bid/ask snapshot into price_history (upsert on security_id + date).
        # high/low from quote.day_high / quote.day_low = today's intraday high/low so far.
        # These become the previous day's high/low that behavioral sorters compare against
        # (the row written today is read tomorrow as "yesterday's" data).
        today = date.today()
        quote_by_security_id: dict[int, FMPPriceQuote] = {
            symbol_to_id[quote.symbol]: quote
            for quote in result.quotes
            if symbol_to_id.get(quote.symbol) is not None
        }
        if quote_by_security_id:
            existing_ph_rows = await session.execute(
                select(PriceHistory).where(
                    PriceHistory.security_id.in_(quote_by_security_id.keys()),
                    PriceHistory.price_date == today,
                )
            )
            existing_ph_by_sec = {row.security_id: row for row in existing_ph_rows.scalars().all()}
            for sec_id, quote in quote_by_security_id.items():
                ph = existing_ph_by_sec.get(sec_id)
                if ph is not None:
                    # Update any fields that arrived in this quote
                    if quote.open is not None:
                        ph.open = quote.open
                    if quote.day_high is not None:
                        ph.high = quote.day_high
                    if quote.day_low is not None:
                        ph.low = quote.day_low
                    if quote.price is not None:
                        ph.close = quote.price   # best available close during the day
                    if quote.volume is not None:
                        ph.volume = quote.volume
                    if quote.bid is not None:
                        ph.bid = quote.bid
                    if quote.ask is not None:
                        ph.ask = quote.ask
                else:
                    session.add(
                        PriceHistory(
                            security_id=sec_id,
                            price_date=today,
                            open=quote.open,
                            high=quote.day_high,
                            low=quote.day_low,
                            close=quote.price,
                            volume=quote.volume,
                            bid=quote.bid,
                            ask=quote.ask,
                            source="fmp_snapshot",
                            fetched_at=run_fetched_at,
                        )
                    )
            await session.commit()

        if stored_symbols:
            result.recalculation_symbols = len(stored_symbols)
            result.recalculation = await run_cy_batch(session, symbols=sorted(stored_symbols))
            await session.commit()
            # Phase 2: compute technical indicators (RSI, SMA, bid-ask spread, stddev)
            await run_technical_metrics_batch(session, symbols=sorted(stored_symbols))
            await session.commit()

    result.inserted_prices = inserted
    result.updated_prices = updated
    result.stored_quotes = stored
    if stored_symbols:
        invalidate_securities_cache(sorted(stored_symbols))
    return result
