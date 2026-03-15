from __future__ import annotations

from datetime import date
from datetime import datetime, timezone
from types import SimpleNamespace

import pandas as pd

from services.fmp_service import FMPHistoricalPrice
from services.yahoo_service import YahooFinanceService


class _FakeTicker:
    price_payload: dict[str, object] = {}
    summary_payload: dict[str, object] = {}

    def __init__(self, symbols: list[str], timeout: int = 30) -> None:
        self.symbols = symbols
        self.timeout = timeout
        self.price = self.price_payload
        self.summary_detail = self.summary_payload


def _install_fake_yahooquery(monkeypatch) -> None:
    fake_module = SimpleNamespace(Ticker=_FakeTicker)
    monkeypatch.setitem(__import__("sys").modules, "yahooquery", fake_module)


def test_to_yahoo_symbol_conversion() -> None:
    assert YahooFinanceService._to_yahoo_symbol("AGMpH") == "AGM-PH"
    assert YahooFinanceService._to_yahoo_symbol("BKpK") == "BK-PK"
    assert YahooFinanceService._to_yahoo_symbol("ADAMO") == "ADAMO"
    assert YahooFinanceService._to_yahoo_symbol("CpR") == "C-PR"
    assert YahooFinanceService._to_yahoo_symbol("ETIp") == "ETI-P"
    assert YahooFinanceService._to_yahoo_symbol("PHXEp") == "PHXE-P"
    assert YahooFinanceService._to_yahoo_symbol("TYp") == "TY-P"


def test_fetch_prices_batch_parses_successful_rows(monkeypatch) -> None:
    _install_fake_yahooquery(monkeypatch)
    _FakeTicker.price_payload = {
        "agm-ph": {
            "regularMarketPrice": 21.3,
            "regularMarketChange": 0.2,
            "regularMarketChangePercent": 0.95,
            "regularMarketVolume": 10000,
            "regularMarketDayHigh": 21.5,
            "regularMarketDayLow": 21.0,
            "marketCap": 900000000,
            "regularMarketPreviousClose": 21.1,
            "regularMarketOpen": 21.15,
            "regularMarketTime": 1710000000,
        }
    }
    _FakeTicker.summary_payload = {
        "agm-ph": {
            "fiftyTwoWeekHigh": 24.7,
            "fiftyTwoWeekLow": 17.4,
            "fiftyDayAverage": 20.2,
            "twoHundredDayAverage": 19.9,
        }
    }

    svc = YahooFinanceService()
    quotes = svc.fetch_prices_batch(["AGMpH"])

    assert len(quotes) == 1
    quote = quotes[0]
    assert quote.symbol == "AGMpH"
    assert quote.fmp_symbol == "AGM-PH"
    assert quote.price == 21.3
    assert quote.change == 0.2
    assert quote.change_pct == 0.95
    assert quote.volume == 10000
    assert quote.year_high == 24.7
    assert quote.year_low == 17.4
    assert quote.avg50 == 20.2
    assert quote.avg200 == 19.9
    assert quote.source == "yahoo"
    assert quote.timestamp == datetime.fromtimestamp(1710000000, tz=timezone.utc)


def test_fetch_prices_batch_skips_missing_symbol_errors(monkeypatch) -> None:
    _install_fake_yahooquery(monkeypatch)
    _FakeTicker.price_payload = {
        "agm-ph": {"regularMarketPrice": 21.3, "regularMarketTime": 1710000000},
        "bk-pk": "No data found",
    }
    _FakeTicker.summary_payload = {}

    svc = YahooFinanceService()
    quotes = svc.fetch_prices_batch(["AGMpH", "BKpK"])

    assert [quote.symbol for quote in quotes] == ["AGMpH"]


def test_fetch_prices_batch_handles_nan_values(monkeypatch) -> None:
    _install_fake_yahooquery(monkeypatch)
    _FakeTicker.price_payload = {
        "c-pr": {
            "regularMarketPrice": 19.0,
            "regularMarketChange": float("nan"),
            "regularMarketTime": 1710000000,
        }
    }
    _FakeTicker.summary_payload = {}

    svc = YahooFinanceService()
    quotes = svc.fetch_prices_batch(["CpR"])

    assert len(quotes) == 1
    assert quotes[0].change is None


def test_fetch_prices_batch_with_empty_input_returns_empty_list() -> None:
    svc = YahooFinanceService()
    assert svc.fetch_prices_batch([]) == []


def test_fetch_prices_batch_with_all_failures_returns_empty_list(monkeypatch) -> None:
    _install_fake_yahooquery(monkeypatch)
    _FakeTicker.price_payload = {
        "agm-ph": "No data found",
        "bk-pk": "No data found",
    }
    _FakeTicker.summary_payload = {}

    svc = YahooFinanceService()
    quotes = svc.fetch_prices_batch(["AGMpH", "BKpK"])
    assert quotes == []


def test_fetch_historical_prices_parses_and_sorts(monkeypatch) -> None:
    _install_fake_yahooquery(monkeypatch)
    index = pd.MultiIndex.from_tuples(
        [
            ("AGM-PH", pd.Timestamp("2026-01-03")),
            ("AGM-PH", pd.Timestamp("2026-01-01")),
            ("AGM-PH", pd.Timestamp("2026-01-02")),
        ],
        names=["symbol", "date"],
    )
    frame = pd.DataFrame(
        {
            "open": [10.0, 8.0, 9.0],
            "high": [11.0, 9.0, 10.0],
            "low": [9.0, 7.0, 8.0],
            "close": [10.5, 8.5, 9.5],
            "volume": [100, 80, 90],
        },
        index=index,
    )

    def _history(self, start: str, end: str, interval: str, adj_ohlc: bool):  # noqa: ANN001
        assert start == "2026-01-01"
        assert end == "2026-01-31"
        assert interval == "1d"
        assert adj_ohlc is False
        return frame

    _FakeTicker.history = _history

    svc = YahooFinanceService()
    rows = svc.fetch_historical_prices("AGMpH", "2026-01-01", "2026-01-31")

    assert all(isinstance(row, FMPHistoricalPrice) for row in rows)
    assert [row.date for row in rows] == [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 3)]
    assert rows[0].open == 8.0
    assert rows[0].close == 8.5
    assert rows[0].vwap is None


def test_fetch_historical_prices_empty_or_error_returns_empty(monkeypatch) -> None:
    _install_fake_yahooquery(monkeypatch)

    def _history_empty(self, start: str, end: str, interval: str, adj_ohlc: bool):  # noqa: ANN001
        return pd.DataFrame()

    _FakeTicker.history = _history_empty
    svc = YahooFinanceService()
    assert svc.fetch_historical_prices("AGMpH", "2026-01-01", "2026-01-31") == []

    def _history_error(self, start: str, end: str, interval: str, adj_ohlc: bool):  # noqa: ANN001
        return "No data found"

    _FakeTicker.history = _history_error
    assert svc.fetch_historical_prices("AGMpH", "2026-01-01", "2026-01-31") == []


def test_fetch_historical_prices_filters_nan_close(monkeypatch) -> None:
    _install_fake_yahooquery(monkeypatch)
    index = pd.MultiIndex.from_tuples(
        [
            ("AGM-PH", pd.Timestamp("2026-01-01")),
            ("AGM-PH", pd.Timestamp("2026-01-02")),
        ],
        names=["symbol", "date"],
    )
    frame = pd.DataFrame(
        {
            "open": [8.0, 9.0],
            "high": [9.0, 10.0],
            "low": [7.0, 8.0],
            "close": [8.5, float("nan")],
            "volume": [80, 90],
        },
        index=index,
    )

    def _history(self, start: str, end: str, interval: str, adj_ohlc: bool):  # noqa: ANN001
        return frame

    _FakeTicker.history = _history

    svc = YahooFinanceService()
    rows = svc.fetch_historical_prices("AGMpH", "2026-01-01", "2026-01-31")
    assert len(rows) == 1
    assert rows[0].date == date(2026, 1, 1)
