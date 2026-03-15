"""
FRED API service client.

Step 16.2: Fetch SOFR benchmark rate from FRED.
"""

from __future__ import annotations

import json
import socket
from dataclasses import dataclass
from config import settings

from datetime import date
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from services.retry import TransientAPIError as RetryTransientAPIError


class FredServiceError(RuntimeError):
    """Raised when FRED API retrieval or parsing fails."""


class TransientAPIError(FredServiceError, RetryTransientAPIError):
    """Raised when FRED fails with a transient network/upstream condition."""


@dataclass(frozen=True)
class FredRateObservation:
    """Normalized benchmark rate observation from FRED."""

    benchmark_type: str
    rate_date: date
    rate_value: float
    source: str = "fred"
    series_id: str = "SOFR"


class FredService:
    """Client for FRED series observation endpoints."""

    BASE_URL = "https://api.stlouisfed.org/fred/series/observations"

    def __init__(self, api_key: str | None = None, timeout_seconds: float = 10.0) -> None:
        resolved_api_key = (api_key or settings.fred_api_key or "").strip()
        if not resolved_api_key:
            raise FredServiceError(
                "FRED API key is missing. Set FRED_API_KEY in your environment."
            )
        self.api_key = resolved_api_key
        self.timeout_seconds = timeout_seconds

    def fetch_latest_sofr(self) -> FredRateObservation:
        """Fetch latest SOFR (overnight) observation."""
        return self.fetch_latest_series(series_id="SOFR", benchmark_type="SOFR")

    def fetch_latest_sofr3m(self) -> FredRateObservation:
        """Fetch latest 90-day average SOFR (SOFR3M / SOFR90DAYAVG on FRED)."""
        return self.fetch_latest_series(series_id="SOFR90DAYAVG", benchmark_type="SOFR3M")

    def fetch_latest_treasury_5y(self) -> FredRateObservation:
        """Fetch latest 5-year Treasury constant maturity rate."""
        return self.fetch_latest_series(series_id="DGS5", benchmark_type="TY5Y")

    def fetch_latest_treasury_10y(self) -> FredRateObservation:
        """Fetch latest 10-year Treasury constant maturity rate."""
        return self.fetch_latest_series(series_id="DGS10", benchmark_type="TY10Y")

    def fetch_latest_tbill_3m(self) -> FredRateObservation:
        """Fetch latest 3-month Treasury bill rate (TB3M / DTB3 on FRED)."""
        return self.fetch_latest_series(series_id="DTB3", benchmark_type="TB3M")

    def fetch_latest_series(
        self,
        *,
        series_id: str,
        benchmark_type: str,
    ) -> FredRateObservation:
        """
        Fetch latest observation for any FRED series.

        Args:
            series_id: FRED series identifier (e.g. SOFR, DGS5, DGS10).
            benchmark_type: Internal benchmark name (e.g. SOFR, TY5Y, TY10Y).
        """
        params = urlencode(
            {
                "series_id": series_id,
                "api_key": self.api_key,
                "file_type": "json",
                "sort_order": "desc",
                # Pull a small window because some series may have "." for recent
                # calendar dates (e.g., weekends/holidays).
                "limit": 10,
            }
        )
        url = f"{self.BASE_URL}?{params}"

        try:
            with urlopen(url, timeout=self.timeout_seconds) as response:
                status = getattr(response, "status", 200)
                if status != 200:
                    message = f"FRED request failed with HTTP status {status} for {series_id}."
                    if self._is_transient_status(status):
                        raise TransientAPIError(message)
                    raise FredServiceError(message)
                payload = json.load(response)
        except HTTPError as exc:
            message = f"FRED request failed with HTTP {exc.code} for {series_id}."
            if self._is_transient_status(exc.code):
                raise TransientAPIError(message) from exc
            raise FredServiceError(message) from exc
        except TimeoutError as exc:
            raise TransientAPIError(f"FRED request timed out for {series_id}.") from exc
        except URLError as exc:
            message = f"Unable to reach FRED for {series_id}: {exc.reason!r}."
            if self._is_transient_url_error(exc.reason):
                raise TransientAPIError(message) from exc
            raise FredServiceError(message) from exc
        except json.JSONDecodeError as exc:
            raise FredServiceError(f"Invalid JSON returned by FRED for {series_id}.") from exc

        observations = payload.get("observations")
        if not observations:
            raise FredServiceError(f"No observations returned by FRED for {series_id}.")

        rate_value: float | None = None
        rate_date: date | None = None
        for candidate in observations:
            value_raw = candidate.get("value")
            date_raw = candidate.get("date")
            if value_raw in (None, "", ".") or not date_raw:
                continue

            try:
                parsed_value = float(value_raw)
                parsed_date = date.fromisoformat(date_raw)
            except (TypeError, ValueError):
                continue

            rate_value = parsed_value
            rate_date = parsed_date
            break

        if rate_value is None or rate_date is None:
            raise FredServiceError(
                f"No recent numeric observations returned by FRED for {series_id}."
            )

        return FredRateObservation(
            benchmark_type=benchmark_type,
            rate_date=rate_date,
            rate_value=rate_value,
            source="fred",
            series_id=series_id,
        )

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

