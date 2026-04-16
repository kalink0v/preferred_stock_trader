"""
Financial Modeling Prep (FMP) API service client.

Phase 2.1: Implement an FMP-first market data service.
"""

from __future__ import annotations

import json
import re
import socket
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo

try:
    import redis  # type: ignore
except Exception:  # pragma: no cover - optional dependency in some environments
    redis = None

from config import settings
from services.retry import TransientAPIError as RetryTransientAPIError

# FMP stock-news payloads often send `publishedDate` without a timezone offset.
# That timestamp is US/Eastern wall time; treating it as UTC skews "time ago" by ~4–5h.
_FMP_NEWS_NAIVE_TZ = ZoneInfo("America/New_York")


class FMPServiceError(RuntimeError):
    """Raised when FMP API retrieval or parsing fails."""


class TransientAPIError(FMPServiceError, RetryTransientAPIError):
    """Raised when FMP fails with a transient network/upstream condition."""


@dataclass(frozen=True)
class FMPPriceQuote:
    symbol: str
    fmp_symbol: str
    price: float
    change: float | None
    change_pct: float | None
    volume: int | None
    day_high: float | None
    day_low: float | None
    year_high: float | None
    year_low: float | None
    market_cap: float | None
    prev_close: float | None
    open: float | None
    avg50: float | None
    avg200: float | None
    timestamp: datetime
    bid: float | None = None
    ask: float | None = None
    source: str = "fmp"


@dataclass(frozen=True)
class FMPBatchPriceFetchResult:
    quotes: list[FMPPriceQuote]
    errors: list[str]
    fetched_at: datetime


@dataclass(frozen=True)
class FMPMultiBatchPriceFetchResult:
    quotes: list[FMPPriceQuote]
    errors: list[str]
    requested_symbols: int
    batch_size: int
    batch_count: int
    fetched_at: datetime


@dataclass(frozen=True)
class FMPHistoricalPrice:
    date: date
    open: float | None
    high: float | None
    low: float | None
    close: float | None
    volume: int | None
    vwap: float | None


@dataclass(frozen=True)
class FMPDividend:
    symbol: str
    amount: float | None
    adj_dividend: float | None
    ex_date: date | None
    payment_date: date | None
    declaration_date: date | None
    record_date: date | None
    frequency: str | None
    frequency_per_year: int | None


@dataclass(frozen=True)
class FMPEarning:
    symbol: str
    date: date | None
    eps: float | None
    eps_estimated: float | None
    revenue: float | None
    revenue_estimated: float | None
    time: str | None = None


@dataclass(frozen=True)
class FMPETFHolding:
    symbol: str
    name: str | None
    shares: float | None
    weight_pct: float | None
    market_value: float | None
    cusip: str | None = None
    isin: str | None = None


@dataclass(frozen=True)
class FMPMultiETFHoldingFetchResult:
    holdings_by_etf: dict[str, list[FMPETFHolding]]
    errors: list[str]
    requested_etf_symbols: int
    fetched_at: datetime


@dataclass(frozen=True)
class FMPCompanyProfile:
    symbol: str
    name: str | None
    market_cap: float | None
    pe: float | None
    eps: float | None
    dividend_yield: float | None
    shares_outstanding: float | None
    sector: str | None
    industry: str | None
    description: str | None
    beta: float | None
    range_52w: str | None


@dataclass(frozen=True)
class FMPIncomeStatement:
    revenue: float | None
    net_income: float | None
    eps: float | None
    shares_outstanding: float | None
    period: str | None
    date: date | None


@dataclass(frozen=True)
class FMPFinancialRatios:
    """Key financial ratios from /stable/ratios endpoint."""
    pe_ratio: float | None
    eps: float | None
    dividend_yield_pct: float | None       # already as percentage (e.g. 17.14)
    dividend_per_share: float | None
    book_value_per_share: float | None
    price_to_book: float | None
    return_on_equity: float | None         # fraction (e.g. 0.05)
    net_profit_margin: float | None        # fraction
    debt_to_equity: float | None
    period: str | None
    date: date | None


@dataclass(frozen=True)
class FMPNewsArticle:
    title: str
    text: str | None
    url: str | None
    source: str | None
    published_at: datetime | None
    symbols: list[str]


@dataclass(frozen=True)
class FMPSECFiling:
    symbol: str
    cik: str | None
    form_type: str | None
    filing_date: date | None
    accepted_date: datetime | None
    url: str | None


@dataclass(frozen=True)
class FMPAftermarketQuote:
    symbol: str
    bid: float | None
    ask: float | None
    bid_size: int | None
    ask_size: int | None
    volume: int | None
    timestamp: datetime | None


@dataclass(frozen=True)
class FMPEconomicEvent:
    event: str
    date: datetime | None
    country: str | None
    currency: str | None
    actual: float | None
    previous: float | None
    estimate: float | None
    change: float | None
    impact: str | None
    change_percentage: float | None


@dataclass(frozen=True)
class FMPTreasuryRates:
    date: date | None
    month_1: float | None
    month_3: float | None
    year_1: float | None
    year_5: float | None
    year_10: float | None
    year_30: float | None


class FMPService:
    """Client for Financial Modeling Prep stable endpoints."""

    PREFERRED_SYMBOL_RE = re.compile(r"^([A-Za-z]+)p([A-Za-z0-9]+)$")
    PRICE_CACHE_KEY_PREFIX = "fmp:quote"
    ETF_HOLDINGS_ENDPOINT_CANDIDATES: tuple[str, ...] = (
        "/stable/etf/holdings",
        "/stable/holdings",
    )
    TRACKED_ETF_SYMBOLS: tuple[str, ...] = (
        "PFF",
        "PGX",
        "FPE",
        "PGF",
        "VRP",
        "PSK",
        "PFXF",
        "PFFD",
        "EPRF",
        "PFFA",
        "PFFV",
        "PFFR",
        "SPFF",
        "PFLD",
    )

    def __init__(
        self,
        api_key: str | None = None,
        timeout_seconds: float = 15.0,
        base_url: str = "https://financialmodelingprep.com",
        price_cache_ttl_seconds: int = 60,
        cache_client: Any | None = None,
    ) -> None:
        resolved_api_key = (api_key or settings.fmp_api_key or "").strip()
        if not resolved_api_key:
            raise FMPServiceError("FMP API key is missing. Set FMP_API_KEY in your environment.")

        self.api_key = resolved_api_key
        self.timeout_seconds = timeout_seconds
        self.base_url = base_url.rstrip("/")
        self.price_cache_ttl_seconds = max(0, int(price_cache_ttl_seconds))
        self.cache_client = cache_client
        if self.cache_client is None and self.price_cache_ttl_seconds > 0 and redis is not None:
            redis_url = (settings.redis_url or "redis://localhost:6379/0").strip()
            try:
                self.cache_client = redis.from_url(redis_url, decode_responses=True)
            except Exception:
                self.cache_client = None

    def fetch_latest_price(self, symbol: str) -> FMPPriceQuote:
        normalized_symbol = symbol.strip()
        if not normalized_symbol:
            raise FMPServiceError("Symbol is required.")

        cached_quote = self._read_cached_quote(normalized_symbol)
        if cached_quote is not None:
            return cached_quote

        errors: list[str] = []
        for candidate in self._candidate_symbols(normalized_symbol):
            payload = self._request_json("/stable/quote", {"symbol": candidate})
            rows = self._as_list(payload)
            if not rows:
                errors.append(f"{candidate}: empty response")
                continue

            quote = self._parse_price_quote_row(
                row=rows[0],
                original_symbol=normalized_symbol,
                fallback_fmp_symbol=candidate,
            )
            if quote is not None:
                self._write_cached_quote(normalized_symbol, quote)
                return quote
            errors.append(f"{candidate}: missing numeric price")

        raise FMPServiceError(
            f"Could not fetch a numeric quote for {normalized_symbol}. "
            f"Tried candidates: {', '.join(self._candidate_symbols(normalized_symbol))}. "
            f"Errors: {'; '.join(errors)}"
        )

    def fetch_latest_prices_batch(self, symbols: list[str]) -> FMPBatchPriceFetchResult:
        normalized_symbols = self._normalize_symbols(symbols)
        if not normalized_symbols:
            return FMPBatchPriceFetchResult(
                quotes=[],
                errors=[],
                fetched_at=datetime.now(tz=timezone.utc),
            )

        primary_map = {s: self._primary_fmp_symbol(s) for s in normalized_symbols}
        reverse_map = {fmp_symbol.upper(): internal for internal, fmp_symbol in primary_map.items()}

        payload = self._request_json(
            "/stable/batch-quote",
            {"symbols": ",".join(primary_map.values())},
        )
        rows = self._as_list(payload)

        quotes: list[FMPPriceQuote] = []
        found_internal: set[str] = set()
        errors: list[str] = []

        for row in rows:
            row_symbol = str(row.get("symbol") or "").strip()
            matched_internal = reverse_map.get(row_symbol.upper())
            if matched_internal is None:
                matched_internal = row_symbol

            quote = self._parse_price_quote_row(
                row=row,
                original_symbol=matched_internal,
                fallback_fmp_symbol=row_symbol or primary_map.get(matched_internal, matched_internal),
            )
            if quote is None:
                errors.append(f"{matched_internal}: missing numeric price in batch row")
                continue

            quotes.append(quote)
            found_internal.add(matched_internal)

        for internal_symbol in normalized_symbols:
            if internal_symbol not in found_internal:
                errors.append(
                    f"{internal_symbol}: no batch quote returned for {primary_map[internal_symbol]}"
                )

        return FMPBatchPriceFetchResult(
            quotes=quotes,
            errors=errors,
            fetched_at=datetime.now(tz=timezone.utc),
        )

    def fetch_latest_prices_batched(
        self,
        symbols: list[str],
        *,
        batch_size: int = 100,
    ) -> FMPMultiBatchPriceFetchResult:
        normalized_symbols = self._normalize_symbols(symbols)
        if batch_size <= 0:
            raise FMPServiceError("batch_size must be greater than zero.")

        if not normalized_symbols:
            return FMPMultiBatchPriceFetchResult(
                quotes=[],
                errors=[],
                requested_symbols=0,
                batch_size=batch_size,
                batch_count=0,
                fetched_at=datetime.now(tz=timezone.utc),
            )

        quotes: list[FMPPriceQuote] = []
        errors: list[str] = []
        batch_count = 0

        for idx in range(0, len(normalized_symbols), batch_size):
            chunk = normalized_symbols[idx : idx + batch_size]
            batch_count += 1
            try:
                batch_result = self.fetch_latest_prices_batch(chunk)
            except FMPServiceError as exc:
                errors.append(
                    f"Batch {batch_count} failed for {len(chunk)} symbols "
                    f"({chunk[0]}..{chunk[-1]}): {exc}"
                )
                continue

            quotes.extend(batch_result.quotes)
            errors.extend(batch_result.errors)

        return FMPMultiBatchPriceFetchResult(
            quotes=quotes,
            errors=errors,
            requested_symbols=len(normalized_symbols),
            batch_size=batch_size,
            batch_count=batch_count,
            fetched_at=datetime.now(tz=timezone.utc),
        )

    def _cache_key(self, symbol: str) -> str:
        return f"{self.PRICE_CACHE_KEY_PREFIX}:{symbol.strip().upper()}"

    def _read_cached_quote(self, symbol: str) -> FMPPriceQuote | None:
        if self.cache_client is None or self.price_cache_ttl_seconds <= 0:
            return None
        for candidate in self._candidate_symbols(symbol):
            try:
                raw = self.cache_client.get(self._cache_key(candidate))
            except Exception:
                return None
            if not raw:
                continue
            parsed = self._deserialize_price_quote(raw, symbol.strip())
            if parsed is not None:
                return parsed
        return None

    def _write_cached_quote(self, symbol: str, quote: FMPPriceQuote) -> None:
        if self.cache_client is None or self.price_cache_ttl_seconds <= 0:
            return
        payload = self._serialize_price_quote(quote)
        keys = {self._cache_key(self._primary_fmp_symbol(symbol)), self._cache_key(quote.fmp_symbol)}
        for key in keys:
            try:
                self.cache_client.setex(key, self.price_cache_ttl_seconds, payload)
            except Exception:
                return

    @staticmethod
    def _serialize_price_quote(quote: FMPPriceQuote) -> str:
        return json.dumps(
            {
                "symbol": quote.symbol,
                "fmp_symbol": quote.fmp_symbol,
                "price": quote.price,
                "change": quote.change,
                "change_pct": quote.change_pct,
                "volume": quote.volume,
                "day_high": quote.day_high,
                "day_low": quote.day_low,
                "year_high": quote.year_high,
                "year_low": quote.year_low,
                "market_cap": quote.market_cap,
                "prev_close": quote.prev_close,
                "open": quote.open,
                "avg50": quote.avg50,
                "avg200": quote.avg200,
                "timestamp": quote.timestamp.isoformat(),
                "source": quote.source,
            }
        )

    @staticmethod
    def _deserialize_price_quote(raw: str, requested_symbol: str) -> FMPPriceQuote | None:
        try:
            payload = json.loads(raw)
        except (TypeError, ValueError):
            return None
        if not isinstance(payload, dict):
            return None
        timestamp = FMPService._to_datetime(payload.get("timestamp")) or datetime.now(tz=timezone.utc)
        price = FMPService._to_float(payload.get("price"))
        if price is None:
            return None
        symbol = (requested_symbol or str(payload.get("symbol") or "")).strip()
        fmp_symbol = str(payload.get("fmp_symbol") or symbol).strip().upper()
        return FMPPriceQuote(
            symbol=symbol,
            fmp_symbol=fmp_symbol,
            price=price,
            change=FMPService._to_float(payload.get("change")),
            change_pct=FMPService._to_float(payload.get("change_pct")),
            volume=FMPService._to_int(payload.get("volume")),
            day_high=FMPService._to_float(payload.get("day_high")),
            day_low=FMPService._to_float(payload.get("day_low")),
            year_high=FMPService._to_float(payload.get("year_high")),
            year_low=FMPService._to_float(payload.get("year_low")),
            market_cap=FMPService._to_float(payload.get("market_cap")),
            prev_close=FMPService._to_float(payload.get("prev_close")),
            open=FMPService._to_float(payload.get("open")),
            avg50=FMPService._to_float(payload.get("avg50")),
            avg200=FMPService._to_float(payload.get("avg200")),
            timestamp=timestamp,
            source=str(payload.get("source") or "fmp"),
        )

    def fetch_historical_prices(
        self,
        symbol: str,
        from_date: str,
        to_date: str,
    ) -> list[FMPHistoricalPrice]:
        fmp_symbol = self._primary_fmp_symbol(symbol)
        payload = self._request_json(
            "/stable/historical-price-eod/full",
            {"symbol": fmp_symbol, "from": from_date, "to": to_date},
        )
        rows = self._as_list(payload)

        historical: list[FMPHistoricalPrice] = []
        for row in rows:
            parsed_date = self._to_date(row.get("date"))
            if parsed_date is None:
                continue
            historical.append(
                FMPHistoricalPrice(
                    date=parsed_date,
                    open=self._to_float(row.get("open")),
                    high=self._to_float(row.get("high")),
                    low=self._to_float(row.get("low")),
                    close=self._to_float(row.get("close")),
                    volume=self._to_int(row.get("volume")),
                    vwap=self._to_float(row.get("vwap")),
                )
            )
        return historical

    def fetch_dividends(self, symbol: str, limit: int | None = None) -> list[FMPDividend]:
        normalized_symbol = symbol.strip()
        if not normalized_symbol:
            raise FMPServiceError("symbol is required.")
        if limit is not None and limit <= 0:
            raise FMPServiceError("limit must be greater than zero when provided.")

        for candidate in self._candidate_symbols(normalized_symbol):
            params = {"symbol": candidate}
            if limit is not None:
                params["limit"] = str(limit)
            payload = self._request_json("/stable/dividends", params)
            parsed = self._parse_dividend_rows(payload, fallback_symbol=candidate)
            history = [row for row in parsed if row.ex_date is not None]
            if history:
                history.sort(key=lambda row: row.ex_date or date.min, reverse=True)
                return history[:limit] if limit is not None else history
        return []

    def fetch_dividends_calendar(self, from_date: str, to_date: str) -> list[FMPDividend]:
        payload = self._request_json(
            "/stable/dividends-calendar",
            {"from": from_date, "to": to_date},
        )
        return self._parse_dividend_rows(payload, fallback_symbol="")

    def fetch_earnings(self, symbol: str) -> list[FMPEarning]:
        fmp_symbol = self._primary_fmp_symbol(symbol)
        payload = self._request_json("/stable/earnings", {"symbol": fmp_symbol})
        return self._parse_earnings_rows(payload, fallback_symbol=fmp_symbol)

    def fetch_earnings_calendar(self, from_date: str, to_date: str) -> list[FMPEarning]:
        payload = self._request_json(
            "/stable/earnings-calendar",
            {"from": from_date, "to": to_date},
        )
        return self._parse_earnings_rows(payload, fallback_symbol="")

    def fetch_etf_holdings(self, etf_symbol: str) -> list[FMPETFHolding]:
        symbol = etf_symbol.strip().upper()
        if not symbol:
            raise FMPServiceError("etf_symbol is required.")

        endpoint_errors: list[str] = []
        saw_successful_response = False
        rows: list[dict[str, Any]] = []
        for endpoint in self.ETF_HOLDINGS_ENDPOINT_CANDIDATES:
            try:
                payload = self._request_json(endpoint, {"symbol": symbol})
            except FMPServiceError as exc:
                endpoint_errors.append(f"{endpoint}: {exc}")
                continue
            saw_successful_response = True
            rows = self._as_list(payload)
            if rows:
                break

        if not rows:
            if saw_successful_response:
                return []
            raise FMPServiceError(
                f"Could not fetch ETF holdings for {symbol}. "
                f"Tried endpoints: {', '.join(self.ETF_HOLDINGS_ENDPOINT_CANDIDATES)}. "
                f"Errors: {'; '.join(endpoint_errors)}"
            )

        return self._parse_etf_holding_rows(rows)

    def fetch_etf_holdings_batch(
        self,
        etf_symbols: list[str],
    ) -> FMPMultiETFHoldingFetchResult:
        normalized_symbols = self._normalize_symbols(etf_symbols)
        requested_symbols = [symbol.strip().upper() for symbol in normalized_symbols]
        if not requested_symbols:
            return FMPMultiETFHoldingFetchResult(
                holdings_by_etf={},
                errors=[],
                requested_etf_symbols=0,
                fetched_at=datetime.now(tz=timezone.utc),
            )

        holdings_by_etf: dict[str, list[FMPETFHolding]] = {}
        errors: list[str] = []
        for symbol in requested_symbols:
            try:
                holdings_by_etf[symbol] = self.fetch_etf_holdings(symbol)
            except FMPServiceError as exc:
                errors.append(f"{symbol}: {exc}")
                holdings_by_etf[symbol] = []

        return FMPMultiETFHoldingFetchResult(
            holdings_by_etf=holdings_by_etf,
            errors=errors,
            requested_etf_symbols=len(requested_symbols),
            fetched_at=datetime.now(tz=timezone.utc),
        )

    def fetch_all_tracked_etf_holdings(self) -> FMPMultiETFHoldingFetchResult:
        return self.fetch_etf_holdings_batch(list(self.TRACKED_ETF_SYMBOLS))

    def _parse_etf_holding_rows(self, rows: list[dict[str, Any]]) -> list[FMPETFHolding]:
        holdings: list[FMPETFHolding] = []
        for row in rows:
            raw_asset = self._to_str_or_none(row.get("asset"))
            asset_as_symbol = (
                raw_asset.strip().upper()
                if raw_asset and " " not in raw_asset and len(raw_asset.strip()) <= 20
                else None
            )
            holding_symbol = str(
                row.get("assetSymbol")
                or row.get("holdingSymbol")
                or row.get("ticker")
                or asset_as_symbol
                or row.get("symbol")
                or ""
            ).strip().upper()
            if not holding_symbol:
                continue
            holdings.append(
                FMPETFHolding(
                    symbol=holding_symbol,
                    name=self._to_str_or_none(
                        row.get("name")
                        or row.get("asset")
                        or row.get("assetName")
                        or row.get("companyName")
                    ),
                    shares=self._to_float(
                        row.get("sharesNumber") or row.get("shares") or row.get("numberOfShares")
                    ),
                    weight_pct=self._to_float(
                        row.get("weightPercentage")
                        or row.get("weight")
                        or row.get("holdingPercent")
                    ),
                    market_value=self._to_float(row.get("marketValue") or row.get("market_value")),
                    cusip=self._to_str_or_none(row.get("securityCusip") or row.get("cusip")),
                    isin=self._to_str_or_none(row.get("isin")),
                )
            )
        return holdings

    def fetch_company_profile(self, symbol: str) -> FMPCompanyProfile:
        common_symbol = symbol.strip().upper()
        payload = self._request_json("/stable/profile", {"symbol": common_symbol})
        rows = self._as_list(payload)
        if not rows:
            raise FMPServiceError(f"No company profile returned for symbol {common_symbol}.")
        row = rows[0]

        return FMPCompanyProfile(
            symbol=str(row.get("symbol") or common_symbol).strip().upper(),
            name=self._to_str_or_none(row.get("companyName") or row.get("name")),
            market_cap=self._to_float(row.get("marketCap")),
            pe=self._to_float(row.get("pe")),
            eps=self._to_float(row.get("eps")),
            dividend_yield=self._to_float(row.get("lastDiv") or row.get("dividendYield")),
            shares_outstanding=self._to_float(row.get("sharesOutstanding")),
            sector=self._to_str_or_none(row.get("sector")),
            industry=self._to_str_or_none(row.get("industry")),
            description=self._to_str_or_none(row.get("description")),
            beta=self._to_float(row.get("beta")),
            range_52w=self._to_str_or_none(row.get("range")),
        )

    def fetch_income_statement(self, symbol: str) -> FMPIncomeStatement:
        common_symbol = symbol.strip().upper()
        payload = self._request_json("/stable/income-statement", {"symbol": common_symbol})
        rows = self._as_list(payload)
        if not rows:
            raise FMPServiceError(f"No income statement returned for symbol {common_symbol}.")
        row = rows[0]

        return FMPIncomeStatement(
            revenue=self._to_float(row.get("revenue")),
            net_income=self._to_float(row.get("netIncome") or row.get("bottomLineNetIncome")),
            eps=self._to_float(row.get("eps") or row.get("epsDiluted")),
            shares_outstanding=self._to_float(
                row.get("weightedAverageShsOut") or row.get("weightedAverageShsOutDil")
            ),
            period=self._to_str_or_none(row.get("period")),
            date=self._to_date(row.get("date")),
        )

    def fetch_financial_ratios(self, symbol: str) -> FMPFinancialRatios:
        common_symbol = symbol.strip().upper()
        payload = self._request_json("/stable/ratios", {"symbol": common_symbol})
        rows = self._as_list(payload)
        if not rows:
            raise FMPServiceError(f"No financial ratios returned for symbol {common_symbol}.")
        row = rows[0]

        return FMPFinancialRatios(
            pe_ratio=self._to_float(row.get("priceToEarningsRatio")),
            eps=self._to_float(row.get("netIncomePerShare")),
            dividend_yield_pct=self._to_float(row.get("dividendYieldPercentage")),
            dividend_per_share=self._to_float(row.get("dividendPerShare")),
            book_value_per_share=self._to_float(row.get("bookValuePerShare") or row.get("tangibleBookValuePerShare")),
            price_to_book=self._to_float(row.get("priceToBookRatio")),
            return_on_equity=self._to_float(row.get("returnOnEquity")),
            net_profit_margin=self._to_float(row.get("netProfitMargin") or row.get("bottomLineProfitMargin")),
            debt_to_equity=self._to_float(row.get("debtToEquityRatio")),
            period=self._to_str_or_none(row.get("period")),
            date=self._to_date(row.get("date")),
        )

    def fetch_technical_indicator(
        self,
        symbol: str,
        indicator: str,
        period: int,
    ) -> list[dict[str, Any]]:
        if period <= 0:
            raise FMPServiceError("period must be greater than zero.")

        normalized_indicator = indicator.strip().lower()
        if not normalized_indicator:
            raise FMPServiceError("indicator is required.")

        fmp_symbol = self._primary_fmp_symbol(symbol)
        payload = self._request_json(
            f"/stable/technical-indicators/{normalized_indicator}",
            {
                "symbol": fmp_symbol,
                "periodLength": str(period),
                "timeframe": "1day",
            },
        )
        rows = self._as_list(payload)
        return [row for row in rows if isinstance(row, dict)]

    def fetch_news(self, symbols: list[str] | None = None, limit: int = 50) -> list[FMPNewsArticle]:
        if limit <= 0:
            raise FMPServiceError("limit must be greater than zero.")

        params: dict[str, str] = {"limit": str(limit)}
        if symbols:
            normalized = self._normalize_symbols(symbols)
            params["symbols"] = ",".join(self._primary_fmp_symbol(symbol) for symbol in normalized)
            payload = self._request_json("/stable/news/stock", params)
        else:
            payload = self._request_json("/stable/news/stock-latest", params)

        rows = self._as_list(payload)
        articles: list[FMPNewsArticle] = []
        for row in rows:
            title = self._to_str_or_none(row.get("title"))
            if not title:
                continue

            # FMP /stable/news/stock returns a singular "symbol" field per article.
            # Some endpoints may return a "symbols" list — handle both.
            raw_symbols = row.get("symbols")
            parsed_symbols: list[str]
            if isinstance(raw_symbols, list):
                parsed_symbols = [
                    str(item).strip().upper() for item in raw_symbols if str(item).strip()
                ]
            elif isinstance(raw_symbols, str) and raw_symbols.strip():
                parsed_symbols = [s.strip().upper() for s in raw_symbols.split(",") if s.strip()]
            else:
                parsed_symbols = []

            # Fall back to the singular "symbol" field if no list was provided
            if not parsed_symbols:
                raw_single = row.get("symbol")
                if isinstance(raw_single, str) and raw_single.strip():
                    parsed_symbols = [raw_single.strip().upper()]

            articles.append(
                FMPNewsArticle(
                    title=title,
                    text=self._to_str_or_none(row.get("text")),
                    url=self._to_str_or_none(row.get("url")),
                    source=self._to_str_or_none(row.get("site") or row.get("source")),
                    published_at=self._to_datetime_fmp_news_published(
                        row.get("publishedDate") or row.get("date") or row.get("timestamp")
                    ),
                    symbols=parsed_symbols,
                )
            )
        return articles

    def fetch_sec_filings(
        self,
        symbol: str,
        form_type: str | None = None,
        from_date: date | None = None,
        to_date: date | None = None,
        page: int = 0,
        limit: int = 100,
    ) -> list[FMPSECFiling]:
        today = date.today()
        fmp_sym = self._primary_fmp_symbol(symbol)
        if not fmp_sym:
            return []
        params = {
            "symbol": fmp_sym,
            "from": (from_date or (today - timedelta(days=365))).isoformat(),
            "to": (to_date or today).isoformat(),
            "page": page,
            "limit": limit,
        }
        if form_type:
            params["formType"] = form_type.strip().upper()
        payload = self._request_json("/stable/sec-filings-search/symbol", params)
        rows = self._as_list(payload)

        filings: list[FMPSECFiling] = []
        for row in rows:
            filing_symbol = str(row.get("symbol") or params["symbol"]).strip().upper()
            filings.append(
                FMPSECFiling(
                    symbol=filing_symbol,
                    cik=self._to_str_or_none(row.get("cik")),
                    form_type=self._to_str_or_none(row.get("formType") or row.get("form")),
                    filing_date=self._to_date(row.get("fillingDate") or row.get("filingDate")),
                    accepted_date=self._to_datetime(row.get("acceptedDate")),
                    url=self._to_str_or_none(
                        row.get("finalLink") or row.get("link") or row.get("url")
                    ),
                )
            )
        return filings

    def fetch_aftermarket_quote(self, symbol: str) -> FMPAftermarketQuote:
        fmp_symbol = self._primary_fmp_symbol(symbol)
        payload = self._request_json("/stable/aftermarket-quote", {"symbol": fmp_symbol})
        rows = self._as_list(payload)
        if not rows:
            raise FMPServiceError(f"No aftermarket quote returned for symbol {fmp_symbol}.")
        row = rows[0]

        return FMPAftermarketQuote(
            symbol=str(row.get("symbol") or fmp_symbol).strip().upper(),
            bid=self._to_float(row.get("bid")),
            ask=self._to_float(row.get("ask")),
            bid_size=self._to_int(row.get("bidSize")),
            ask_size=self._to_int(row.get("askSize")),
            volume=self._to_int(row.get("volume")),
            timestamp=self._to_datetime(row.get("timestamp")),
        )

    def fetch_economic_calendar(self) -> list[FMPEconomicEvent]:
        payload = self._request_json("/stable/economic-calendar", {})
        rows = self._as_list(payload)
        events: list[FMPEconomicEvent] = []
        for row in rows:
            event_name = self._to_str_or_none(
                row.get("event") or row.get("title") or row.get("indicator")
            )
            if not event_name:
                continue
            events.append(
                FMPEconomicEvent(
                    event=event_name,
                    date=self._to_datetime(row.get("date")),
                    country=self._to_str_or_none(row.get("country")),
                    currency=self._to_str_or_none(row.get("currency")),
                    actual=self._to_float(row.get("actual")),
                    previous=self._to_float(row.get("previous")),
                    estimate=self._to_float(row.get("estimate")),
                    change=self._to_float(row.get("change")),
                    impact=self._to_str_or_none(row.get("impact")),
                    change_percentage=self._to_float(row.get("changePercentage") or row.get("change_percent")),
                )
            )
        return events

    def fetch_treasury_rates(self) -> FMPTreasuryRates:
        payload = self._request_json("/stable/treasury-rates", {})
        rows = self._as_list(payload)
        if not rows:
            raise FMPServiceError("No treasury rates returned by FMP.")
        row = rows[0]
        return FMPTreasuryRates(
            date=self._to_date(row.get("date")),
            month_1=self._to_float(row.get("month1") or row.get("1m")),
            month_3=self._to_float(row.get("month3") or row.get("3m")),
            year_1=self._to_float(row.get("year1") or row.get("1y")),
            year_5=self._to_float(row.get("year5") or row.get("5y")),
            year_10=self._to_float(row.get("year10") or row.get("10y")),
            year_30=self._to_float(row.get("year30") or row.get("30y")),
        )

    @classmethod
    def _primary_fmp_symbol(cls, symbol: str) -> str:
        symbol = symbol.strip()
        if not symbol:
            return ""

        preferred_match = cls.PREFERRED_SYMBOL_RE.match(symbol)
        if preferred_match:
            base, suffix = preferred_match.groups()
            return f"{base.upper()}-P{suffix.upper()}"
        return symbol.upper()

    @classmethod
    def _candidate_symbols(cls, symbol: str) -> list[str]:
        candidates: list[str] = []
        seen: set[str] = set()

        def add(value: str) -> None:
            cleaned = value.strip().upper()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                candidates.append(cleaned)

        normalized = symbol.strip()
        add(normalized)

        preferred_match = cls.PREFERRED_SYMBOL_RE.match(normalized)
        if preferred_match:
            base, suffix = preferred_match.groups()
            add(f"{base}-P{suffix}")
            add(f"{base}p{suffix}")
            add(f"{base}.P{suffix}")
        elif "-" in normalized:
            add(normalized.replace("-", "P"))
            add(normalized.replace("-", "."))
        elif "." in normalized:
            add(normalized.replace(".", "-"))

        # Ensure hyphen notation is first for preferred symbols.
        primary = cls._primary_fmp_symbol(normalized)
        if primary in candidates:
            candidates.remove(primary)
        candidates.insert(0, primary)

        return candidates

    @staticmethod
    def _normalize_symbols(symbols: list[str]) -> list[str]:
        normalized: list[str] = []
        seen: set[str] = set()
        for raw_symbol in symbols:
            symbol = raw_symbol.strip()
            if not symbol:
                continue
            if symbol in seen:
                continue
            seen.add(symbol)
            normalized.append(symbol)
        return normalized

    def _request_json(self, path: str, params: dict[str, str]) -> object:
        clean_params: dict[str, str] = dict(params)
        clean_params["apikey"] = self.api_key
        query = urlencode(clean_params)
        url = f"{self.base_url}{path}?{query}"

        try:
            with urlopen(url, timeout=self.timeout_seconds) as response:
                status = getattr(response, "status", 200)
                if status != 200:
                    error_msg = f"FMP request failed with HTTP status {status}: {path}"
                    if self._is_transient_status(status):
                        raise TransientAPIError(error_msg)
                    raise FMPServiceError(error_msg)
                return json.load(response)
        except HTTPError as exc:
            body_text = ""
            try:
                body_text = exc.read().decode("utf-8", errors="ignore").strip()
            except Exception:
                body_text = ""
            detail = f" ({body_text})" if body_text else ""
            message = f"FMP request failed with HTTP {exc.code} for {path}{detail}"
            if self._is_transient_status(exc.code):
                raise TransientAPIError(message) from exc
            raise FMPServiceError(message) from exc
        except URLError as exc:
            reason = exc.reason
            msg = f"Unable to reach FMP for {path}: {reason!r}"
            if reason and ("getaddrinfo failed" in str(reason) or "gaierror" in type(reason).__name__.lower()):
                msg += " — DNS/network issue: check internet, firewall, proxy, or VPN."
            if self._is_transient_url_error(reason):
                raise TransientAPIError(msg) from exc
            raise FMPServiceError(msg) from exc
        except json.JSONDecodeError as exc:
            raise FMPServiceError(f"Invalid JSON returned by FMP for {path}.") from exc

    @staticmethod
    def _is_transient_status(status: int) -> bool:
        return status == 429 or 500 <= status <= 599

    @staticmethod
    def _is_transient_url_error(reason: object) -> bool:
        return isinstance(
            reason,
            (
                TimeoutError,
                socket.timeout,
                ConnectionError,
                ConnectionResetError,
                ConnectionAbortedError,
                ConnectionRefusedError,
            ),
        )

    @staticmethod
    def _as_list(payload: object) -> list[dict[str, Any]]:
        if isinstance(payload, list):
            return [item for item in payload if isinstance(item, dict)]
        if isinstance(payload, dict):
            for key in ("historical", "data", "results"):
                value = payload.get(key)
                if isinstance(value, list):
                    return [item for item in value if isinstance(item, dict)]
            # Single-row dict payload fallback.
            if payload:
                return [payload]
        return []

    def _parse_price_quote_row(
        self,
        *,
        row: dict[str, Any],
        original_symbol: str,
        fallback_fmp_symbol: str,
    ) -> FMPPriceQuote | None:
        price = self._to_float(row.get("price"))
        if price is None:
            return None

        symbol = self._to_str_or_none(row.get("symbol")) or fallback_fmp_symbol
        return FMPPriceQuote(
            symbol=original_symbol,
            fmp_symbol=symbol.strip().upper(),
            price=price,
            change=self._to_float(row.get("change")),
            change_pct=self._to_float(row.get("changesPercentage") or row.get("changePercentage")),
            volume=self._to_int(row.get("volume")),
            day_high=self._to_float(row.get("dayHigh")),
            day_low=self._to_float(row.get("dayLow")),
            year_high=self._to_float(row.get("yearHigh")),
            year_low=self._to_float(row.get("yearLow")),
            market_cap=self._to_float(row.get("marketCap")),
            prev_close=self._to_float(row.get("previousClose")),
            open=self._to_float(row.get("open")),
            avg50=self._to_float(row.get("priceAvg50") or row.get("avg50")),
            avg200=self._to_float(row.get("priceAvg200") or row.get("avg200")),
            timestamp=self._to_datetime(row.get("timestamp")) or datetime.now(tz=timezone.utc),
            bid=self._to_float(row.get("bid")),
            ask=self._to_float(row.get("ask")),
            source="fmp",
        )

    def _parse_dividend_rows(self, payload: object, fallback_symbol: str) -> list[FMPDividend]:
        rows = self._as_list(payload)
        dividends: list[FMPDividend] = []
        for row in rows:
            symbol = self._to_str_or_none(row.get("symbol")) or fallback_symbol
            dividends.append(
                FMPDividend(
                    symbol=symbol.strip().upper(),
                    amount=self._to_float(row.get("dividend") or row.get("amount")),
                    adj_dividend=self._to_float(row.get("adjDividend")),
                    ex_date=self._to_date(row.get("date") or row.get("exDate")),
                    payment_date=self._to_date(row.get("paymentDate")),
                    declaration_date=self._to_date(row.get("declarationDate")),
                    record_date=self._to_date(row.get("recordDate")),
                    frequency=self._to_str_or_none(row.get("frequency")),
                    frequency_per_year=self._frequency_to_per_year(row.get("frequency")),
                )
            )
        return dividends

    def _parse_earnings_rows(self, payload: object, fallback_symbol: str) -> list[FMPEarning]:
        rows = self._as_list(payload)
        earnings: list[FMPEarning] = []
        for row in rows:
            symbol = self._to_str_or_none(row.get("symbol")) or fallback_symbol
            earnings.append(
                FMPEarning(
                    symbol=symbol.strip().upper(),
                    date=self._to_date(row.get("date")),
                    eps=self._to_float(row.get("eps")),
                    eps_estimated=self._to_float(row.get("epsEstimated") or row.get("eps_estimated")),
                    revenue=self._to_float(row.get("revenue")),
                    revenue_estimated=self._to_float(
                        row.get("revenueEstimated") or row.get("revenue_estimated")
                    ),
                    time=self._to_str_or_none(row.get("time") or row.get("reportingTime")),
                )
            )
        return earnings

    @staticmethod
    def _to_str_or_none(value: object) -> str | None:
        if value is None:
            return None
        parsed = str(value).strip()
        return parsed or None

    @staticmethod
    def _frequency_to_per_year(value: object) -> int | None:
        normalized = FMPService._to_str_or_none(value)
        if not normalized:
            return None
        text = normalized.lower()
        if text in {"12", "monthly", "month", "m"}:
            return 12
        if text in {"4", "quarterly", "quarter", "q"}:
            return 4
        if text in {"2", "semi-annual", "semi annual", "semiannual", "biannual"}:
            return 2
        if text in {"1", "annual", "annually", "yearly", "y"}:
            return 1
        if text.isdigit():
            parsed = int(text)
            return parsed if parsed > 0 else None
        return None

    @staticmethod
    def _to_float(value: object) -> float | None:
        if value in (None, "", "None", "null", "NULL"):
            return None
        try:
            return float(value)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_int(value: object) -> int | None:
        parsed = FMPService._to_float(value)
        if parsed is None:
            return None
        try:
            return int(parsed)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_date(value: object) -> date | None:
        if value in (None, "", "None", "null", "NULL"):
            return None
        text = str(value).strip()
        if not text:
            return None
        if "T" in text:
            text = text.split("T", 1)[0]
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None

    @staticmethod
    def _to_datetime(value: object) -> datetime | None:
        if value in (None, "", "None", "null", "NULL"):
            return None

        if isinstance(value, (int, float)):
            try:
                return datetime.fromtimestamp(float(value), tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                return None

        text = str(value).strip()
        if not text:
            return None

        if text.isdigit():
            try:
                return datetime.fromtimestamp(float(text), tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                return None

        normalized = text.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(normalized)
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            return None

    @staticmethod
    def _to_datetime_fmp_news_published(value: object) -> datetime | None:
        """
        Parse FMP stock news publish time.

        Offset-bearing values are converted to UTC. Naive strings are interpreted
        as America/New_York (FMP wire timestamps) then converted to UTC.
        Integer/float epoch values are treated as UTC (FMP convention).
        """
        if value in (None, "", "None", "null", "NULL"):
            return None

        if isinstance(value, (int, float)):
            try:
                return datetime.fromtimestamp(float(value), tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                return None

        text = str(value).strip()
        if not text:
            return None

        if text.isdigit():
            try:
                return datetime.fromtimestamp(float(text), tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                return None

        normalized = text.replace("Z", "+00:00")
        try:
            parsed = datetime.fromisoformat(normalized)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=_FMP_NEWS_NAIVE_TZ)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            return None

