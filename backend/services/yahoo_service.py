"""
Yahoo Finance price service used as a fallback when FMP misses symbols.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime, timezone
from typing import Any

from services.fmp_service import FMPHistoricalPrice, FMPPriceQuote

logger = logging.getLogger(__name__)

PREFERRED_SYMBOL_RE = re.compile(r"^([A-Za-z]+)p([A-Za-z0-9]+)$")
PREFERRED_TRAILING_P_RE = re.compile(r"^([A-Za-z]+)p$")


class YahooServiceError(RuntimeError):
    """Raised when Yahoo Finance data retrieval fails."""


class YahooFinanceService:
    """Fallback provider for quote fields via yahooquery."""

    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout

    def fetch_prices_batch(self, symbols: list[str]) -> list[FMPPriceQuote]:
        if not symbols:
            return []

        try:
            from yahooquery import Ticker
        except Exception as exc:  # pragma: no cover - depends on optional install
            raise YahooServiceError("yahooquery is not installed") from exc

        yahoo_map = {symbol: self._to_yahoo_symbol(symbol) for symbol in symbols}
        reverse_map = {yahoo_symbol.upper(): symbol for symbol, yahoo_symbol in yahoo_map.items()}
        yahoo_symbols = list(yahoo_map.values())

        try:
            tickers = Ticker(yahoo_symbols, timeout=self.timeout)
            price_data = tickers.price
            summary_data = tickers.summary_detail
        except Exception as exc:
            raise YahooServiceError(f"Yahoo lookup failed: {exc}") from exc

        if not isinstance(price_data, dict):
            logger.warning("Yahoo price data returned unexpected type: %s", type(price_data))
            return []

        quotes: list[FMPPriceQuote] = []
        for yahoo_symbol in yahoo_symbols:
            symbol_key = yahoo_symbol.lower()
            price_info = price_data.get(symbol_key) or price_data.get(yahoo_symbol)
            if not isinstance(price_info, dict):
                logger.debug("Yahoo: no price data for %s (got %r)", yahoo_symbol, price_info)
                continue

            regular_market_price = self._to_float(price_info.get("regularMarketPrice"))
            if regular_market_price is None:
                logger.debug("Yahoo: no regularMarketPrice for %s", yahoo_symbol)
                continue

            summary_info: dict[str, Any] = {}
            if isinstance(summary_data, dict):
                candidate = summary_data.get(symbol_key) or summary_data.get(yahoo_symbol) or {}
                if isinstance(candidate, dict):
                    summary_info = candidate

            internal_symbol = reverse_map.get(yahoo_symbol.upper(), yahoo_symbol)
            timestamp = self._parse_yahoo_time(
                price_info.get("regularMarketTime")
            ) or datetime.now(tz=timezone.utc)

            quotes.append(
                FMPPriceQuote(
                    symbol=internal_symbol,
                    fmp_symbol=yahoo_symbol,
                    price=regular_market_price,
                    change=self._to_float(price_info.get("regularMarketChange")),
                    change_pct=self._to_float(price_info.get("regularMarketChangePercent")),
                    volume=self._to_int(price_info.get("regularMarketVolume")),
                    day_high=self._to_float(price_info.get("regularMarketDayHigh")),
                    day_low=self._to_float(price_info.get("regularMarketDayLow")),
                    year_high=self._to_float(summary_info.get("fiftyTwoWeekHigh")),
                    year_low=self._to_float(summary_info.get("fiftyTwoWeekLow")),
                    market_cap=self._to_float(price_info.get("marketCap")),
                    prev_close=self._to_float(price_info.get("regularMarketPreviousClose")),
                    open=self._to_float(price_info.get("regularMarketOpen")),
                    avg50=self._to_float(summary_info.get("fiftyDayAverage")),
                    avg200=self._to_float(summary_info.get("twoHundredDayAverage")),
                    timestamp=timestamp,
                    source="yahoo",
                )
            )

        logger.info(
            "Yahoo fallback: requested=%d resolved=%d",
            len(symbols),
            len(quotes),
        )
        return quotes

    def fetch_historical_prices(
        self,
        symbol: str,
        from_date: str,
        to_date: str,
    ) -> list[FMPHistoricalPrice]:
        """Fetch daily OHLC history from Yahoo with FMP-compatible shape."""
        try:
            import pandas as pd
            from yahooquery import Ticker
        except Exception as exc:  # pragma: no cover - depends on optional install
            raise YahooServiceError("yahooquery (and pandas) are required") from exc

        yahoo_symbol = self._to_yahoo_symbol(symbol)
        try:
            ticker = Ticker(yahoo_symbol, timeout=self.timeout)
            history = ticker.history(start=from_date, end=to_date, interval="1d", adj_ohlc=False)
        except Exception as exc:
            raise YahooServiceError(f"Yahoo history lookup failed: {exc}") from exc

        if isinstance(history, str):
            logger.debug("Yahoo history error for %s: %s", yahoo_symbol, history)
            return []
        if not isinstance(history, pd.DataFrame) or history.empty:
            logger.debug("Yahoo history: no data for %s", yahoo_symbol)
            return []

        # yahooquery commonly returns MultiIndex (symbol, date).
        if isinstance(history.index, pd.MultiIndex):
            history = history.reset_index(level="symbol", drop=True)

        rows: list[FMPHistoricalPrice] = []
        for index_value, row in history.iterrows():
            if isinstance(index_value, pd.Timestamp):
                row_date = index_value.date()
            elif isinstance(index_value, date):
                row_date = index_value
            elif isinstance(index_value, str):
                try:
                    row_date = date.fromisoformat(index_value)
                except ValueError:
                    continue
            else:
                continue

            close_value = self._to_float(row.get("close"))
            if close_value is None:
                continue

            rows.append(
                FMPHistoricalPrice(
                    date=row_date,
                    open=self._to_float(row.get("open")),
                    high=self._to_float(row.get("high")),
                    low=self._to_float(row.get("low")),
                    close=close_value,
                    volume=self._to_int(row.get("volume")),
                    vwap=None,
                )
            )

        rows.sort(key=lambda row: row.date)
        logger.info(
            "Yahoo history: %s returned %d bars (%s to %s)",
            yahoo_symbol,
            len(rows),
            from_date,
            to_date,
        )
        return rows

    @classmethod
    def _to_yahoo_symbol(cls, symbol: str) -> str:
        normalized = symbol.strip()
        if not normalized:
            return ""
        match = PREFERRED_SYMBOL_RE.match(normalized)
        if match:
            base, suffix = match.groups()
            return f"{base.upper()}-P{suffix.upper()}"
        trailing_match = PREFERRED_TRAILING_P_RE.match(normalized)
        if trailing_match:
            base = trailing_match.group(1)
            return f"{base.upper()}-P"
        return normalized.upper()

    @staticmethod
    def _to_float(value: object) -> float | None:
        if value in (None, "", "None", "null", "NULL"):
            return None
        try:
            parsed = float(value)
        except (TypeError, ValueError):
            return None
        return None if parsed != parsed else parsed

    @staticmethod
    def _to_int(value: object) -> int | None:
        if value in (None, "", "None", "null", "NULL"):
            return None
        try:
            return int(float(value))
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _parse_yahoo_time(value: object) -> datetime | None:
        if value is None:
            return None
        if isinstance(value, (int, float)):
            try:
                return datetime.fromtimestamp(float(value), tz=timezone.utc)
            except (TypeError, ValueError, OSError):
                return None
        text = str(value).strip()
        if not text:
            return None
        try:
            parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                return parsed.replace(tzinfo=timezone.utc)
            return parsed.astimezone(timezone.utc)
        except ValueError:
            return None
