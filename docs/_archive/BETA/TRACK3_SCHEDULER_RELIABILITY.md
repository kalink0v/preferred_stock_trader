# Track 3: Scheduler & Job Reliability — Execution Plan

> **Purpose**: Make all 9 scheduled jobs production-reliable. Every step is atomic, independently verifiable, and safe for a coding agent to execute without ambiguity.
>
> **Prerequisite**: Track 1 (Security Baseline) and Track 2 (Deployment Architecture) complete.
>
> **Constraint**: No Celery, no Redis Queue. APScheduler stays in-process. No business logic changes inside jobs. One new dependency: `yahooquery` (Yahoo Finance fallback for price quotes FMP cannot provide).

---

## Current System Inventory

| Job ID | Function | Schedule | External Dependency | Current Error Handling |
|--------|----------|----------|--------------------|-----------------------|
| `fetch_prices_market_hours` | `run_scheduled_price_fetch` | Mon-Fri */5 min (market-hours guarded) | FMP API | Catch-and-reraise; waits for next interval |
| `fetch_dividends_daily` | `run_scheduled_dividend_fetch` | Mon-Fri 7:30 AM ET | FMP API | Catch-and-reraise |
| `fetch_earnings_daily` | `run_scheduled_earnings_fetch` | Mon-Fri 7:00 AM ET | FMP API | Catch-and-reraise |
| `fetch_news_5min` | `run_scheduled_news_fetch` | Every 5 min at :01, 7d/week | FMP API | Catch-and-reraise |
| `fetch_etf_holdings_daily` | `run_scheduled_etf_holdings_fetch` | Mon-Fri 6:00 AM ET | iShares (HTTP), Invesco (Playwright), First Trust (Playwright), FMP | Catch-and-reraise |
| `scout_news_publishers_daily` | `run_scheduled_news_scout` | Mon-Fri 9:00 AM ET | FMP API | Catch-and-reraise |
| `classify_news_5min` | `run_scheduled_news_classify` | Every 5 min at :03 | LLM API (Groq/DeepSeek/Together) | LLMTransientError leaves articles in queue; has own retry |
| `classify_sec_filings_30min` | `run_scheduled_sec_filings_classify` | Mon-Fri :15/:45, 6-18 ET | FMP + LLM API | FMPServiceError per-symbol; LLM has own retry |
| `purge_job_logs_daily` | `_run_job_log_purge` | Daily 2:00 AM ET | None (DB only) | None needed |

### Key Observations

1. **`stop_scheduler()` uses `wait=False`** (scheduler.py line 625) — running jobs are killed immediately on shutdown.
2. **`job_log.py` line 58**: bare `except Exception` swallows DB write failures silently — no fallback.
3. **LLM classifier already has retry**: `_call_llm()` in `llm_classifier.py` retries 3 times with backoff [1.0, 2.0, 4.0]s on 429/timeout/connect errors. The new retry decorator must NOT double-retry LLM jobs.
4. **Playwright scrapers** (Invesco, First Trust) cache browser state in JSON files. Stale state causes persistent failures.
5. **Admin concurrency guards** use in-memory boolean flags (`_running_fetches`, `_news_fetch_running`, etc.). Retry logic must not conflict with these.
6. **iShares scraper** is HTTP-only (httpx) — no Playwright, no circuit breaker needed, just retry.
7. **No job timeout protection** — a hung Playwright session blocks all subsequent runs of that job (`max_instances=1`).
8. **FMP service** (`fmp_service.py`) uses synchronous httpx calls wrapped in `asyncio.to_thread` for some operations.
9. **FRED service** (`fred_service.py`) is synchronous httpx. Raises `FredServiceError` on failures.
10. **FMP price coverage gap**: 79 of 691 symbols (11%) have no FMP price quotes — mostly preferred stocks and exchange-traded debt with non-standard tickers. These symbols have perpetually stale prices. Yahoo Finance covers them and can serve as a general fallback provider. See `backend/reports/fmp_missing_symbols_phase2_batch.txt`.

---

## Phase 1: Retry Infrastructure

### T3.1.1 — Create reusable async retry decorator

**Files to create**: `backend/services/retry.py`

**What to do**:
Create a module `backend/services/retry.py` containing an async retry decorator `with_retries` that wraps async callables. Specification:

```python
async def with_retries(
    coro_func,            # the async callable to retry
    *args,
    max_retries: int = 3,
    backoff_delays: list[float] = [2.0, 5.0, 10.0],
    retryable_exceptions: tuple = (Exception,),
    on_retry: Callable | None = None,   # optional callback(attempt, exc) for logging
    **kwargs,
) -> Any:
```

Behavior:
- Call `coro_func(*args, **kwargs)`.
- On exception matching `retryable_exceptions`, wait `backoff_delays[attempt]` seconds, then retry.
- After all retries exhausted, re-raise the last exception.
- `on_retry` callback receives `(attempt: int, exception: Exception)` for logging.
- If `backoff_delays` is shorter than `max_retries`, reuse the last delay value for remaining attempts.

Also create a convenience decorator factory:

```python
def retryable(
    max_retries: int = 3,
    backoff_delays: list[float] = [2.0, 5.0, 10.0],
    retryable_exceptions: tuple = (Exception,),
):
    """Decorator that adds retry logic to an async function."""
```

Define a `TransientAPIError` exception class in this module that API service wrappers can raise to signal retryable failures. This gives a clean type for `retryable_exceptions`.

**Verification**:
- Create `backend/tests/test_retry.py` with tests:
  1. Function succeeds on first call — no retry, returns result.
  2. Function fails once, succeeds on second call — one retry, returns result.
  3. Function fails all attempts — raises original exception after exhausting retries.
  4. `on_retry` callback is called with correct attempt number and exception.
  5. Backoff delays are respected (mock `asyncio.sleep` and verify delay values).
  6. Non-retryable exception is raised immediately without retrying.
- Run: `cd backend && python -m pytest tests/test_retry.py -v`

**Risks**: None — this is a new isolated module.

---

### T3.1.2 — Add transient error wrapping to FMP service

**Files to modify**: `backend/services/fmp_service.py`

**What to do**:
Import `TransientAPIError` from `services.retry`. In FMP service methods that make HTTP calls, catch transient HTTP errors and re-raise them as `TransientAPIError`. Transient errors are:
- `httpx.TimeoutException`
- `httpx.ConnectError`
- `httpx.RemoteProtocolError`
- HTTP 429 (rate limit)
- HTTP 5xx (server error)

Do NOT change the existing `FMPServiceError` — keep it as the base error. Make `TransientAPIError` a subclass of both `FMPServiceError` and the retry module's `TransientAPIError` so existing `except FMPServiceError` blocks still catch it, but retry logic can specifically target transient failures.

Implementation approach: Add a helper method `_raise_for_transient(self, exc)` or modify the existing HTTP call path to detect transient vs permanent failures. Permanent failures (400, 401, 403, 404) should NOT be wrapped as transient.

**Verification**:
- Existing FMP tests still pass: `cd backend && python -m pytest tests/test_fmp_service.py -v`
- Add 2 new test cases in `tests/test_fmp_service.py`:
  1. A 429 response raises `TransientAPIError` (which is also `FMPServiceError`).
  2. A 401 response raises `FMPServiceError` but NOT `TransientAPIError`.

**Risks**: Must not break existing error handling in fetch_news, fetch_earnings, etc. that catch `FMPServiceError`. Since `TransientAPIError` is a subclass of `FMPServiceError`, existing handlers will still catch it.

---

### T3.1.3 — Add transient error wrapping to FRED service

**Files to modify**: `backend/services/fred_service.py`

**What to do**:
Same pattern as T3.1.2. Import `TransientAPIError` from `services.retry`. In FRED service methods, catch transient HTTP errors (timeout, connect, 429, 5xx) and re-raise as `TransientAPIError` (subclassing `FredServiceError`). Permanent errors (bad API key, invalid series ID) remain `FredServiceError`.

**Verification**:
- Existing FRED tests still pass: `cd backend && python -m pytest tests/test_fred_service.py -v`
- Add test case: timeout raises `TransientAPIError`.

**Risks**: Same as T3.1.2 — subclass relationship preserves existing handler compatibility.

---

### T3.1.4 — Apply retry to `run_scheduled_price_fetch`

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
In `run_scheduled_price_fetch()`, wrap the call to `fetch_and_store_prices_for_universe()` with `with_retries()`. Configuration:
- `max_retries=2` (total 3 attempts including original)
- `backoff_delays=[5.0, 15.0]` (prices run every 5 min, so short backoff is fine)
- `retryable_exceptions=(TransientAPIError,)` — only retry on transient API failures
- `on_retry` callback logs a WARNING with the job name and attempt number

Structure:
```python
from services.retry import with_retries, TransientAPIError

async def run_scheduled_price_fetch(*, force_run: bool = False) -> None:
    # ... existing API key check and market hours check ...
    
    t0 = _time.monotonic()
    try:
        result = await with_retries(
            fetch_and_store_prices_for_universe,
            max_retries=2,
            backoff_delays=[5.0, 15.0],
            retryable_exceptions=(TransientAPIError,),
            on_retry=lambda attempt, exc: logger.warning(
                "Price fetch retry %d/2: %s", attempt, exc
            ),
        )
    except Exception as exc:
        await job_log.record("price_fetch", "scheduled", "error", {}, error_message=str(exc))
        raise
    # ... existing success logging ...
```

**Verification**:
- Scheduler test suite still passes: `cd backend && python -m pytest tests/test_scheduler.py -v`
- Manual verification: temporarily set FMP_API_KEY to an invalid value, start the app, and confirm the job retries before failing (check logs for "retry 1/2" messages).

**Risks**: Retry adds up to 20 seconds delay. With `misfire_grace_time=120` and 5-min interval, this is safe — the job won't overlap with itself (`max_instances=1`) and the next scheduled run will be coalesced.

---

### T3.1.5 — Apply retry to `run_scheduled_dividend_fetch`

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
Same pattern as T3.1.4. Wrap `fetch_and_store_dividends_daily()` with `with_retries()`:
- `max_retries=3`
- `backoff_delays=[10.0, 30.0, 60.0]` (daily job — more aggressive backoff is OK)
- `retryable_exceptions=(TransientAPIError,)`

This is the daily 7:30 AM job. If it fails all retries, there's no dividend data until tomorrow. The longer backoff gives the API more time to recover.

**Verification**:
- Scheduler tests pass.
- Log output shows retry parameters in the `on_retry` callback.

**Risks**: Total max wait is ~100 seconds. With `misfire_grace_time=600`, this is well within bounds.

---

### T3.1.6 — Apply retry to `run_scheduled_earnings_fetch`

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
Same pattern. Wrap `fetch_and_store_earnings()` with `with_retries()`:
- `max_retries=3`
- `backoff_delays=[10.0, 30.0, 60.0]`
- `retryable_exceptions=(TransientAPIError,)`

**Verification**: Scheduler tests pass.

**Risks**: None beyond T3.1.5.

---

### T3.1.7 — Apply retry to `run_scheduled_news_fetch`

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
Wrap `fetch_and_store_news()` with `with_retries()`:
- `max_retries=2`
- `backoff_delays=[5.0, 15.0]` (runs every 5 min, keep backoff short)
- `retryable_exceptions=(TransientAPIError,)`

Note: `fetch_and_store_news()` internally catches `FMPServiceError` per-batch and continues. The retry here covers cases where the entire function fails (e.g., DB connection lost mid-transaction), not individual FMP batch failures.

**Verification**: Scheduler tests pass.

**Risks**: The news fetch already handles partial failures internally. Retry at the scheduler level covers catastrophic failures only.

---

### T3.1.8 — Apply retry to `run_scheduled_news_scout`

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
Wrap `scout_news_publishers()` with `with_retries()`:
- `max_retries=2`
- `backoff_delays=[10.0, 30.0]`
- `retryable_exceptions=(TransientAPIError,)`

**Verification**: Scheduler tests pass.

**Risks**: None. This is a lightweight daily job.

---

### T3.1.9 — Add retry to benchmark rates fetch (scheduled wrapper)

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
The benchmark fetch job is NOT currently scheduled via APScheduler — it's only triggered manually from admin.py and called after price updates. But `fetch_and_store_benchmark_rates()` calls FRED which can fail transiently.

Add a `run_scheduled_benchmarks_fetch()` wrapper to `scheduler.py` with the same pattern as other jobs (API key check, timing, job_log recording), and wrap the call with `with_retries()`:
- `max_retries=3`
- `backoff_delays=[10.0, 30.0, 60.0]`
- `retryable_exceptions=(TransientAPIError,)`

Then add the job to the scheduler in `start_scheduler()`:
```python
_scheduler.add_job(
    run_scheduled_benchmarks_fetch,
    trigger=CronTrigger(day_of_week="mon-fri", hour=7, minute=15, timezone=EASTERN_TZ),
    id="fetch_benchmarks_daily",
    replace_existing=True,
    coalesce=True,
    max_instances=1,
    misfire_grace_time=600,
)
```

Schedule at 7:15 AM ET (between earnings at 7:00 and dividends at 7:30) to maintain the staggered pattern.

Wait — the user said "Do NOT add new scheduled jobs or change what existing jobs do." Let me re-read. The constraint says "Do NOT add new scheduled jobs." So I should NOT add a new scheduled job for benchmarks. Instead, I should just ensure that the existing benchmark fetch path (called from admin.py and from the recalculation flow) has retry logic applied at the service level.

Let me reconsider. The fetch_benchmarks.py already catches `FredServiceError` per-rate and continues. The retry should be at the service level (T3.1.3 already adds TransientAPIError to FRED service). The `with_retries` wrapper can be applied in the `fetch_and_store_benchmark_rates()` function around each FRED call, or the admin endpoint can use it.

Actually, looking more carefully, the constraint says "Do NOT add new scheduled jobs." But the user's instruction section 1 says "Apply to: fetch_prices, fetch_dividends, fetch_earnings, fetch_news, fetch_benchmarks, scout_news_publishers." So benchmarks is called out specifically. Since it's not a scheduled job but is called manually, I should apply retry at the function level inside `fetch_and_store_benchmark_rates()`, not add a new scheduler job.

Let me revise T3.1.9.

**Revised T3.1.9 — Apply retry to benchmark rate fetches inside `fetch_and_store_benchmark_rates`**

**Files to modify**: `backend/jobs/fetch_benchmarks.py`

**What to do**:
In `fetch_and_store_benchmark_rates()`, each FRED rate fetch is called in a loop. Wrap each `fetch_fn()` call with retry logic using `with_retries()`:
- `max_retries=2`
- `backoff_delays=[5.0, 15.0]`
- `retryable_exceptions=(TransientAPIError,)` (from the FRED service's transient error wrapping in T3.1.3)

The loop currently catches `FredServiceError` and appends to errors. Change it to:
1. Try calling `fetch_fn()` with `with_retries()`.
2. If all retries fail, catch the final `TransientAPIError` (or `FredServiceError`) and append to errors as before.

**Verification**:
- Add test in `tests/test_fred_service.py`: FRED call that fails twice then succeeds returns the observation.
- Existing benchmark tests pass.

**Risks**: Note that FRED `fetch_fn()` calls are synchronous. `with_retries` is async. Wrap the sync call in `asyncio.to_thread()` or create a sync version of the retry helper. Actually, looking at the code, `fetch_and_store_benchmark_rates` is async but calls `service.fetch_latest_sofr()` which is sync. The simplest approach is to use an async wrapper with `asyncio.to_thread` for the sync FRED calls, then apply `with_retries` to that wrapper. Alternatively, create a `with_retries_sync` variant.

Better approach: since the fetch functions are simple sync httpx calls, add a sync retry helper `retry_sync()` in `services/retry.py` alongside the async version. Keep it minimal:

```python
def retry_sync(
    func: Callable,
    *args,
    max_retries: int = 2,
    backoff_delays: list[float] = [5.0, 15.0],
    retryable_exceptions: tuple = (TransientAPIError,),
    on_retry: Callable | None = None,
    **kwargs,
) -> Any:
    """Synchronous retry wrapper for blocking calls."""
```

This uses `time.sleep()` for backoff. Apply it in the benchmark fetch loop.

---

### T3.1.10 — Ensure LLM-powered jobs are NOT double-retried

**Files to modify**: None (verification only)

**What to do**:
Verify and document that:

1. `classify_news_5min` (`run_scheduled_news_classify`) does NOT get the retry decorator applied. The LLM classifier in `llm_classifier.py` already handles its own retries (3 attempts with [1.0, 2.0, 4.0]s backoff). `LLMTransientError` leaves articles in the NULL queue for the next scheduled run. Adding a job-level retry would cause double-retrying.

2. `classify_sec_filings_30min` (`run_scheduled_sec_filings_classify`) does NOT get the retry decorator. SEC filing classification uses both FMP (for fetching filings) and LLM (for classifying). FMP errors are already caught per-symbol inside the job. LLM errors are handled by the classifier's own retry logic.

3. `purge_job_logs_daily` does NOT get the retry decorator — it's a DB-only operation with no external API calls.

**Verification**:
- Code review: confirm no `with_retries` wrapper is applied to the three jobs listed above.
- Add a comment in `scheduler.py` at the classify/purge job wrappers explaining why retry is not applied (e.g., "LLM classifier handles its own retries — see llm_classifier.py _call_llm()").

**Risks**: None.

---

## Phase 1B: Yahoo Finance Price Fallback

> **Context**: FMP API does not return price quotes for ~79 preferred stock / exchange-traded debt symbols (11% of the 691-symbol universe). These symbols have perpetually stale prices, which is unacceptable. Yahoo Finance covers them. The `yahooquery` library wraps Yahoo's unofficial API and provides the same data fields we need.
>
> **Design**: After FMP batch fetch completes and identifies missing symbols, pass them to a Yahoo Finance fallback service. Results are returned as `FMPPriceQuote` objects with `source="yahoo"` and merged seamlessly into the existing storage pipeline. This is a general fallback — it handles any symbol FMP misses, not just the known 79.
>
> **Known missing symbols**: See `backend/reports/fmp_missing_symbols_phase2_batch.txt` (79 symbols as of 2026-03-02).

### T3.1B.1 — Add `yahooquery` dependency

**Files to modify**: `backend/requirements.txt`

**What to do**:
Add `yahooquery` to `backend/requirements.txt`:

```
# Yahoo Finance fallback for symbols FMP cannot provide
yahooquery
```

Install in the virtual environment:
```bash
cd backend && pip install yahooquery
```

**Verification**:
- `python -c "from yahooquery import Ticker; print(Ticker('AAPL').price)"` returns a dict with `regularMarketPrice`.

**Risks**: `yahooquery` depends on `requests`, `lxml`, and `pandas`. These are well-maintained libraries but add to the dependency tree. `pandas` is the heaviest (~30MB) but is commonly used in financial applications and may already be pulled in by other dependencies.

---

### T3.1B.2 — Create Yahoo Finance price service

**Files to create**: `backend/services/yahoo_service.py`

**What to do**:
Create a service module that wraps `yahooquery.Ticker` to fetch price data and return `FMPPriceQuote`-compatible objects.

```python
"""
Yahoo Finance price service — fallback provider for symbols FMP does not cover.

Uses the yahooquery library (unofficial Yahoo Finance API wrapper).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any

from services.fmp_service import FMPPriceQuote

logger = logging.getLogger(__name__)

PREFERRED_SYMBOL_RE = re.compile(r"^([A-Za-z]+)p([A-Za-z0-9]+)$")


class YahooServiceError(RuntimeError):
    """Raised when Yahoo Finance data retrieval fails."""


class YahooFinanceService:
    """Fallback price provider using Yahoo Finance via yahooquery."""

    def __init__(self, timeout: int = 30) -> None:
        self.timeout = timeout

    def fetch_prices_batch(self, symbols: list[str]) -> list[FMPPriceQuote]:
        """
        Fetch current price quotes for a list of symbols from Yahoo Finance.

        Returns FMPPriceQuote objects with source="yahoo" for all symbols
        that Yahoo successfully resolves. Symbols Yahoo cannot find are
        silently skipped (logged at DEBUG level).
        """
        if not symbols:
            return []

        from yahooquery import Ticker

        yahoo_map = {s: self._to_yahoo_symbol(s) for s in symbols}
        reverse_map: dict[str, str] = {}
        for internal, yahoo_sym in yahoo_map.items():
            reverse_map[yahoo_sym.upper()] = internal

        yahoo_symbols = list(yahoo_map.values())
        tickers = Ticker(yahoo_symbols, timeout=self.timeout)

        price_data = tickers.price
        summary_data = tickers.summary_detail

        if not isinstance(price_data, dict):
            logger.warning("Yahoo price data returned unexpected type: %s", type(price_data))
            return []

        quotes: list[FMPPriceQuote] = []
        for yahoo_sym in yahoo_symbols:
            key = yahoo_sym.lower()
            price_info = price_data.get(key) or price_data.get(yahoo_sym)
            if not isinstance(price_info, dict):
                logger.debug("Yahoo: no price data for %s (got %r)", yahoo_sym, price_info)
                continue

            reg_price = self._to_float(price_info.get("regularMarketPrice"))
            if reg_price is None:
                logger.debug("Yahoo: no regularMarketPrice for %s", yahoo_sym)
                continue

            summary_info: dict[str, Any] = {}
            if isinstance(summary_data, dict):
                summary_info = summary_data.get(key) or summary_data.get(yahoo_sym) or {}
                if not isinstance(summary_info, dict):
                    summary_info = {}

            internal_symbol = reverse_map.get(yahoo_sym.upper(), yahoo_sym)

            timestamp = self._parse_yahoo_time(
                price_info.get("regularMarketTime")
            ) or datetime.now(tz=timezone.utc)

            quotes.append(FMPPriceQuote(
                symbol=internal_symbol,
                fmp_symbol=yahoo_sym,
                price=reg_price,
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
            ))

        logger.info(
            "Yahoo fallback: requested=%d resolved=%d (symbols: %s)",
            len(symbols),
            len(quotes),
            ", ".join(q.symbol for q in quotes[:10]),
        )
        return quotes

    @classmethod
    def _to_yahoo_symbol(cls, symbol: str) -> str:
        """
        Convert internal symbol format to Yahoo Finance format.

        Internal: AGMpH  → Yahoo: AGM-PH  (preferred stock)
        Internal: ADAMO  → Yahoo: ADAMO   (non-preferred, passthrough)
        """
        symbol = symbol.strip()
        if not symbol:
            return ""
        match = PREFERRED_SYMBOL_RE.match(symbol)
        if match:
            base, suffix = match.groups()
            return f"{base.upper()}-P{suffix.upper()}"
        return symbol.upper()

    @staticmethod
    def _to_float(value: object) -> float | None:
        if value in (None, "", "None", "null"):
            return None
        try:
            result = float(value)
            return None if result != result else result  # NaN check
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _to_int(value: object) -> int | None:
        if value in (None, "", "None", "null"):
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
            except (OSError, ValueError):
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
```

Key design decisions:
- **Reuses `FMPPriceQuote` dataclass** with `source="yahoo"` — the downstream storage pipeline (`_apply_quote_to_existing_price`, `Price` model) doesn't care about the source field. No model changes needed.
- **Symbol mapping** uses the same `XpY` → `X-PY` regex as FMP's `_primary_fmp_symbol()`. Yahoo Finance preferred stock format (`AGM-PH`) is identical to FMP's format.
- **Batch optimization**: `Ticker(yahoo_symbols)` creates one `Ticker` instance for all symbols. The `.price` and `.summary_detail` properties each make one HTTP request per symbol internally, but `yahooquery` handles session management and cookie/crumb caching.
- **NaN handling**: Yahoo sometimes returns `NaN` for missing numeric fields. The `_to_float` method explicitly checks for NaN.
- **Error resilience**: If Yahoo returns an error string (e.g., `"No data found"`) instead of a dict for a symbol, it's silently skipped and logged at DEBUG level.

**Verification**:
- Run `python -c "from services.yahoo_service import YahooFinanceService; svc = YahooFinanceService(); print(svc.fetch_prices_batch(['AGMpH', 'BApA', 'AAPL']))"` — should return 3 `FMPPriceQuote` objects with `source='yahoo'`.
- Verify symbol conversion: `_to_yahoo_symbol('AGMpH')` returns `'AGM-PH'`, `_to_yahoo_symbol('ADAMO')` returns `'ADAMO'`.

**Risks**:
- Yahoo Finance is an unofficial API — no SLA, may be rate-limited or change without notice. This is acceptable for a fallback provider covering ~11% of the universe.
- `yahooquery` calls are synchronous (uses `requests`). Since we call this from an async context, it must be wrapped in `asyncio.to_thread()` (handled in T3.1B.4).

---

### T3.1B.3 — Tests for Yahoo Finance service

**Files to create**: `backend/tests/test_yahoo_service.py`

**What to do**:
Create unit tests that mock `yahooquery.Ticker` to verify the service's parsing and symbol conversion logic without making real HTTP requests.

Tests:
1. **Symbol conversion**: `_to_yahoo_symbol('AGMpH')` → `'AGM-PH'`, `_to_yahoo_symbol('BKpK')` → `'BK-PK'`, `_to_yahoo_symbol('ADAMO')` → `'ADAMO'`, `_to_yahoo_symbol('CpR')` → `'C-PR'`.
2. **Successful price parse**: Mock `Ticker.price` and `Ticker.summary_detail` with valid Yahoo-format data. Verify `FMPPriceQuote` fields are correctly mapped (`regularMarketPrice` → `price`, `regularMarketChange` → `change`, etc.) and `source="yahoo"`.
3. **Missing symbol handling**: Mock one symbol returning a string error (e.g., `"No data found"`). Verify it's skipped and the other symbols still produce quotes.
4. **NaN handling**: Mock a response with `float('nan')` for `regularMarketChange`. Verify the field is `None` in the resulting `FMPPriceQuote`.
5. **Empty input**: `fetch_prices_batch([])` returns `[]`.
6. **All symbols fail**: Mock all symbols returning errors. Verify empty list returned, no exception raised.

Run: `cd backend && python -m pytest tests/test_yahoo_service.py -v`

**Risks**: None — tests mock the external dependency.

---

### T3.1B.4 — Integrate Yahoo fallback into price fetch pipeline

**Files to modify**: `backend/jobs/fetch_prices.py`

**What to do**:
After FMP batch fetch completes and identifies missing symbols, pass them to the Yahoo Finance fallback. Merge the results back into `PriceFetchResult`.

1. **Add fields to `PriceFetchResult`** for tracking Yahoo fallback:

```python
@dataclass
class PriceFetchResult:
    # ... existing fields ...
    yahoo_fetched: int = 0
    yahoo_errors: list[str] = field(default_factory=list)
    yahoo_symbols: list[str] = field(default_factory=list)
```

2. **Modify `fetch_prices_for_universe()`** to call Yahoo fallback:

```python
import asyncio
import logging
from services.yahoo_service import YahooFinanceService

logger = logging.getLogger(__name__)

async def fetch_prices_for_universe(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    fmp_service: FMPService | None = None,
    batch_size: int = 100,
    symbol_limit: int | None = None,
    enable_yahoo_fallback: bool = True,
) -> PriceFetchResult:
    # ... existing FMP fetch code ...

    fetched_symbol_set = {quote.symbol for quote in batch_result.quotes}
    missing_symbols = [symbol for symbol in symbols if symbol not in fetched_symbol_set]

    yahoo_quotes: list[FMPPriceQuote] = []
    yahoo_errors: list[str] = []

    if enable_yahoo_fallback and missing_symbols:
        try:
            yahoo_service = YahooFinanceService()
            yahoo_quotes = await asyncio.to_thread(
                yahoo_service.fetch_prices_batch, missing_symbols
            )
        except Exception as exc:
            yahoo_errors.append(f"Yahoo fallback failed: {exc}")
            logger.warning("Yahoo Finance fallback failed for %d symbols: %s", len(missing_symbols), exc)

    all_quotes = list(batch_result.quotes) + yahoo_quotes
    yahoo_fetched_set = {q.symbol for q in yahoo_quotes}
    still_missing = [s for s in missing_symbols if s not in yahoo_fetched_set]

    return PriceFetchResult(
        requested_symbols=len(symbols),
        fetched_quotes=len(all_quotes),
        missing_symbols=still_missing,
        batch_count=batch_result.batch_count,
        batch_size=batch_result.batch_size,
        quotes=all_quotes,
        errors=batch_result.errors + yahoo_errors,
        yahoo_fetched=len(yahoo_quotes),
        yahoo_errors=yahoo_errors,
        yahoo_symbols=[q.symbol for q in yahoo_quotes],
    )
```

3. **Update logging in `scheduler.py`** — `run_scheduled_price_fetch()` already logs `result.missing_symbols` count. Add `yahoo_fetched` to the log line:

```python
logger.info(
    "Scheduled price fetch completed: requested=%s fetched=%s stored=%s "
    "missing=%s yahoo_fallback=%s recalculated=%s",
    result.requested_symbols,
    result.fetched_quotes,
    result.stored_quotes,
    len(result.missing_symbols),
    result.yahoo_fetched,
    result.recalculation_symbols,
)
```

And update the `job_log.record()` summary dict to include `"yahoo_fetched"`.

Key design decisions:
- **`asyncio.to_thread`** wraps the synchronous `yahooquery` call to avoid blocking the event loop. This runs the Yahoo fetch in a thread pool.
- **`enable_yahoo_fallback=True`** parameter allows disabling the fallback in tests or when Yahoo is known to be down.
- **Merge strategy**: Yahoo quotes are appended to FMP quotes. The storage pipeline in `fetch_and_store_prices_for_universe()` iterates all `result.quotes` regardless of source — no changes needed there.
- **`still_missing`**: After Yahoo fallback, any symbols still missing are truly unavailable from both providers.

**Verification**:
- Run the app, trigger a manual price fetch, and check logs for `yahoo_fallback=N` where N is the number of symbols Yahoo resolved.
- Verify that previously-stale symbols (from `fmp_missing_symbols_phase2_batch.txt`) now have fresh prices.
- Run existing price fetch tests: `cd backend && python -m pytest tests/ -k price -v`
- Add a new test that mocks both FMP (returning partial results) and Yahoo (resolving the rest), and verifies the merged `PriceFetchResult` has all symbols covered.

**Risks**:
- Yahoo fallback adds latency (~10-30 seconds for 79 symbols). This runs within the 5-minute price fetch cycle and inside the job timeout (Phase 5), so it's acceptable.
- If Yahoo is also down, the symbols remain missing (same as before this change). The stale data detection (Phase 3) will flag them.
- The `asyncio.to_thread` call uses a thread from the default executor. With 79 symbols, `yahooquery` makes ~79 HTTP requests sequentially inside that thread. This is fine — the default executor has enough threads.

---

### T3.1B.5 — Update scheduler logging and job_log for Yahoo fallback metrics

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
Update `run_scheduled_price_fetch()` to include Yahoo fallback metrics in log output and job_log recording:

1. Add `yahoo_fetched` to the `logger.info()` call (see T3.1B.4 for format).
2. Add `"yahoo_fetched": result.yahoo_fetched` to the job_log summary dict.
3. If `result.yahoo_errors`, log them at WARNING level.

Also update the admin manual trigger endpoint in `admin.py` if it returns a summary of the price fetch — ensure `yahoo_fetched` appears in the response.

**Verification**:
- Trigger a price fetch and verify `yahoo_fetched` appears in the job_log summary.
- Check the admin response model includes `yahoo_fetched`.

**Risks**: None — purely additive logging changes.

---

### T3.1B.6 — Verify Yahoo fallback with the known missing symbols

**Files to modify**: None (verification step)

**What to do**:
Run a targeted test against the 79 known missing symbols from `backend/reports/fmp_missing_symbols_phase2_batch.txt`:

```python
from services.yahoo_service import YahooFinanceService

with open("reports/fmp_missing_symbols_phase2_batch.txt") as f:
    lines = f.read().strip().split("\n")
    symbols = [line.strip() for line in lines if line.strip() and not line.startswith("Missing") and not line.startswith("Generated") and not line.startswith("Requested") and not line.startswith("Succeeded")]

svc = YahooFinanceService()
results = svc.fetch_prices_batch(symbols)
print(f"Resolved: {len(results)} / {len(symbols)}")
for q in results:
    print(f"  {q.symbol} → {q.price} (yahoo: {q.fmp_symbol})")
missing = set(symbols) - {q.symbol for q in results}
if missing:
    print(f"Still missing ({len(missing)}): {sorted(missing)}")
```

Document the resolution rate. If some symbols still fail on Yahoo (e.g., delisted tickers), note them in the report file.

**Verification**:
- Resolution rate should be >= 90% (70+ of 79 symbols).
- Any symbols Yahoo also cannot resolve are likely delisted or have non-standard ticker formats — document and investigate individually.

**Risks**: Yahoo's coverage of obscure preferred stock tickers may not be 100%. This step quantifies the gap.

---

## Phase 1C: Yahoo Finance Historical Price Charts

> **Context**: The security detail page renders OHLC candlestick charts via `GET /api/securities/{symbol}/chart`. The endpoint tries FMP's `/stable/historical-price-eod/full` first, then falls back to the `price_history` DB table. For the ~79 symbols FMP cannot cover, both sources are empty — resulting in blank charts.
>
> **Design**: Three-pronged approach:
> 1. Add a `fetch_historical_prices()` method to `YahooFinanceService` (created in Phase 1B).
> 2. Insert a Yahoo fallback into the chart endpoint between FMP and DB.
> 3. Extend the price history backfill job to use Yahoo for FMP-failed symbols, so the DB is populated and future chart requests don't need live Yahoo calls.
>
> **Data flow after Phase 1C**:
> ```
> Chart request → Try FMP API → (empty?) → Try Yahoo API → (empty?) → Try price_history DB → Return
>                                                                ↓
>                              Backfill job also stores Yahoo data into price_history DB
> ```

### T3.1C.1 — Add `fetch_historical_prices()` to `YahooFinanceService`

**Files to modify**: `backend/services/yahoo_service.py`

**What to do**:
Add a method to `YahooFinanceService` that fetches daily OHLC historical data via `yahooquery.Ticker.history()` and returns `list[FMPHistoricalPrice]` for compatibility with the existing chart pipeline.

```python
from services.fmp_service import FMPHistoricalPrice

def fetch_historical_prices(
    self,
    symbol: str,
    from_date: str,
    to_date: str,
) -> list[FMPHistoricalPrice]:
    """
    Fetch daily OHLC history from Yahoo Finance for a single symbol.

    Parameters match FMPService.fetch_historical_prices() for drop-in use.
    from_date / to_date are ISO strings (YYYY-MM-DD).

    Returns list sorted by date ascending (oldest first).
    """
    from yahooquery import Ticker
    import pandas as pd

    yahoo_sym = self._to_yahoo_symbol(symbol)
    ticker = Ticker(yahoo_sym, timeout=self.timeout)

    df = ticker.history(start=from_date, end=to_date, interval="1d", adj_ohlc=False)

    if isinstance(df, str):
        logger.debug("Yahoo history error for %s: %s", yahoo_sym, df)
        return []
    if not isinstance(df, pd.DataFrame) or df.empty:
        logger.debug("Yahoo history: no data for %s", yahoo_sym)
        return []

    # yahooquery returns a MultiIndex DataFrame: (symbol, date)
    # Reset index to get 'date' as a column
    if isinstance(df.index, pd.MultiIndex):
        df = df.reset_index(level="symbol", drop=True)

    rows: list[FMPHistoricalPrice] = []
    for idx, row in df.iterrows():
        price_date = idx
        if isinstance(price_date, pd.Timestamp):
            price_date = price_date.date()
        elif isinstance(price_date, str):
            try:
                price_date = date.fromisoformat(price_date)
            except ValueError:
                continue

        close_val = self._to_float(row.get("close"))
        if close_val is None:
            continue

        rows.append(FMPHistoricalPrice(
            date=price_date,
            open=self._to_float(row.get("open")),
            high=self._to_float(row.get("high")),
            low=self._to_float(row.get("low")),
            close=close_val,
            volume=self._to_int(row.get("volume")),
            vwap=None,  # Yahoo does not provide VWAP
        ))

    rows.sort(key=lambda r: r.date)
    logger.info("Yahoo history: %s returned %d bars (%s to %s)", yahoo_sym, len(rows), from_date, to_date)
    return rows
```

Key design decisions:
- **Returns `FMPHistoricalPrice`** — the exact same dataclass used by `FMPService.fetch_historical_prices()`. This means the chart endpoint and backfill job can consume Yahoo data without any model changes.
- **`adj_ohlc=False`** — returns raw (unadjusted) prices, matching FMP's behavior. Users see the actual trading prices.
- **MultiIndex handling**: `yahooquery` returns `(symbol, date)` MultiIndex. We drop the symbol level and iterate over dates.
- **NaN filtering**: Yahoo returns NaN for dates with no trading. Rows with `close=None` are skipped.
- **`vwap=None`**: Yahoo does not provide VWAP. The `PriceHistory` model and chart endpoint handle None gracefully.

**Verification**:
- `python -c "from services.yahoo_service import YahooFinanceService; svc = YahooFinanceService(); print(len(svc.fetch_historical_prices('AGMpH', '2025-03-01', '2026-03-01')))"` — should return ~250 bars.
- Verify returned objects are `FMPHistoricalPrice` instances with date, open, high, low, close, volume fields populated.

**Risks**:
- `pandas` is a dependency of `yahooquery` (already added in T3.1B.1). No new dependencies.
- Yahoo historical data goes back many years but may have gaps for very obscure tickers. This is handled gracefully (empty list returned).

---

### T3.1C.2 — Add Yahoo fallback to the chart endpoint

**Files to modify**: `backend/routers/securities.py`

**What to do**:
Modify `get_security_chart()` to try Yahoo Finance as a second fallback when FMP returns no data. Insert the Yahoo attempt between the FMP attempt and the DB fallback.

Current flow: `FMP → DB`
New flow: `FMP → Yahoo → DB`

```python
import asyncio
from services.yahoo_service import YahooFinanceService

@router.get("/securities/{symbol}/chart", response_model=ChartResponse)
async def get_security_chart(
    symbol: str,
    range: str = Query("1Y", ...),
    db: AsyncSession = Depends(get_db),
) -> ChartResponse:
    sym = symbol.strip().upper()
    sym_original_case = symbol.strip()
    days = _RANGE_DAYS.get(range, 380)
    today = date.today()
    from_date = (today - timedelta(days=days)).isoformat()
    to_date = today.isoformat()

    fmp = _get_fmp()
    candles: list[OHLCBar] = []
    source = "fmp"

    # 1. Try FMP
    if fmp is not None:
        try:
            bars = fmp.fetch_historical_prices(sym_original_case, from_date, to_date)
            bars_sorted = sorted(bars, key=lambda b: b.date)
            candles = [
                OHLCBar(date=b.date.isoformat(), open=b.open, high=b.high,
                        low=b.low, close=b.close, volume=b.volume)
                for b in bars_sorted
            ]
        except FMPServiceError as exc:
            logger.warning("FMP error fetching chart for %s: %s", sym, exc)

    # 2. Try Yahoo Finance fallback
    if not candles:
        source = "yahoo"
        try:
            yahoo_svc = YahooFinanceService()
            bars = await asyncio.to_thread(
                yahoo_svc.fetch_historical_prices, sym_original_case, from_date, to_date
            )
            bars_sorted = sorted(bars, key=lambda b: b.date)
            candles = [
                OHLCBar(date=b.date.isoformat(), open=b.open, high=b.high,
                        low=b.low, close=b.close, volume=b.volume)
                for b in bars_sorted
            ]
        except Exception as exc:
            logger.warning("Yahoo error fetching chart for %s: %s", sym, exc)

    # 3. Fallback to price_history table
    if not candles:
        source = "db"
        # ... existing DB fallback code unchanged ...

    return ChartResponse(symbol=sym, range=range, candles=candles, source=source)
```

Also update the `ChartResponse.source` docstring/comment to reflect the new possible value:
```python
class ChartResponse(BaseModel):
    symbol: str
    range: str
    candles: list[OHLCBar]
    source: str  # "fmp", "yahoo", or "db"
```

Key design decisions:
- **`asyncio.to_thread`**: Yahoo calls are synchronous (`yahooquery` uses `requests`). Wrapping in `to_thread` prevents blocking the event loop.
- **Source tracking**: The `source` field in the response tells the frontend (and admin/debugging) which provider served the data.
- **No caching at this level**: Chart data from Yahoo is not cached in-memory. For repeated requests, the backfill job (T3.1C.3) populates the `price_history` table, which serves as the cache. After backfill, most requests for these symbols will hit the DB fallback path instead of live Yahoo.
- **Symbol conversion**: `sym_original_case` preserves the lowercase `p` needed for preferred symbol conversion (`AGMpH` → `AGM-PH` in Yahoo too).

**Verification**:
- Start the app, navigate to the security detail page for a known missing symbol (e.g., `AGMpH`).
- The chart should now render with Yahoo data. Inspect the response: `source` should be `"yahoo"`.
- FMP-covered symbols should still show `source: "fmp"` (Yahoo is not called).
- If Yahoo also has no data, `source` should be `"db"`.

**Risks**:
- First chart load for a Yahoo-only symbol takes ~2-5 seconds (one HTTP request to Yahoo). After backfill, DB serves the data instantly.
- Rate limiting: Yahoo's unofficial API may throttle aggressive polling. Since chart requests are user-initiated (not automated), this is unlikely to trigger limits. For safety, `YahooFinanceService` uses a 30-second timeout.

---

### T3.1C.3 — Add Yahoo fallback to the price history backfill job

**Files to modify**: `backend/jobs/backfill_price_history.py`

**What to do**:
After the FMP-based backfill loop completes, run a second pass for symbols that FMP could not provide. This populates the `price_history` table with Yahoo data so the chart endpoint's DB fallback serves these symbols without live Yahoo calls.

```python
import asyncio
from services.yahoo_service import YahooFinanceService

async def backfill_price_history_52w(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    fmp_service: FMPService | None = None,
    symbol_limit: int | None = None,
    from_date: str | None = None,
    to_date: str | None = None,
    enable_yahoo_fallback: bool = True,
) -> PriceHistoryBackfillResult:
    # ... existing FMP backfill loop (unchanged) ...

    # Second pass: Yahoo fallback for symbols FMP could not provide
    yahoo_candidates = result.failed_symbols + result.empty_symbols
    if enable_yahoo_fallback and yahoo_candidates:
        yahoo_svc = YahooFinanceService()
        yahoo_inserted = 0
        yahoo_updated = 0
        yahoo_resolved: list[str] = []

        async with session_maker() as session:
            for symbol in yahoo_candidates:
                security_id = symbol_to_id.get(symbol)
                if security_id is None:
                    continue
                try:
                    history_rows = await asyncio.to_thread(
                        yahoo_svc.fetch_historical_prices,
                        symbol, range_from, range_to,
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
                        session.add(PriceHistory(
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
                        ))
                        yahoo_inserted += 1
                    else:
                        existing.open = row.open
                        existing.high = row.high
                        existing.low = row.low
                        existing.close = row.close
                        existing.volume = row.volume
                        existing.source = "yahoo"
                        existing.fetched_at = run_fetched_at
                        yahoo_updated += 1

                yahoo_resolved.append(symbol)

            await session.commit()

        result.inserted_rows += yahoo_inserted
        result.updated_rows += yahoo_updated
        # Remove symbols Yahoo resolved from the failed/empty lists
        result.failed_symbols = [s for s in result.failed_symbols if s not in yahoo_resolved]
        result.empty_symbols = [s for s in result.empty_symbols if s not in yahoo_resolved]
        result.processed_symbols += len(yahoo_resolved)
```

Add tracking fields to `PriceHistoryBackfillResult`:
```python
@dataclass
class PriceHistoryBackfillResult:
    # ... existing fields ...
    yahoo_resolved: int = 0
    yahoo_inserted: int = 0
    yahoo_updated: int = 0
```

Key design decisions:
- **Second pass only for failed/empty symbols**: Yahoo is not called for symbols FMP already handled. This minimizes Yahoo API usage.
- **`source="yahoo"` in `PriceHistory`**: The `source` column (already in the model, `String(20)`) distinguishes FMP vs Yahoo data. This is useful for debugging and data quality auditing.
- **`enable_yahoo_fallback=True`**: Can be disabled for testing or when Yahoo is known to be down.
- **Cleaned up result lists**: Symbols Yahoo resolves are removed from `failed_symbols`/`empty_symbols`, giving an accurate count of truly unresolvable symbols.

**Verification**:
- Run the backfill job from the admin panel. Check logs for Yahoo fallback activity.
- Query `price_history` table for a known missing symbol: `SELECT COUNT(*), source FROM price_history WHERE security_id = (SELECT id FROM securities WHERE symbol = 'AGMpH') GROUP BY source` — should show rows with `source = 'yahoo'`.
- After backfill, the chart endpoint for that symbol should return `source: "db"` (served from the now-populated table).

**Risks**:
- The Yahoo fallback pass for ~79 symbols makes ~79 sequential HTTP requests. Each request fetches up to 1 year of daily data (~250 rows). Total time: ~2-5 minutes. This is acceptable for a backfill job that runs manually or infrequently.
- If Yahoo is rate-limited during backfill, individual symbols fail and land in `result.errors`. They can be retried on the next backfill run.

---

### T3.1C.4 — Tests for historical price fallback

**Files to modify**: `backend/tests/test_yahoo_service.py`

**What to do**:
Add test cases to the existing Yahoo service test file (created in T3.1B.3):

1. **`fetch_historical_prices` — successful parse**: Mock `yahooquery.Ticker.history()` returning a DataFrame with 5 rows. Verify 5 `FMPHistoricalPrice` objects are returned with correct fields, sorted by date ascending.

2. **`fetch_historical_prices` — symbol conversion**: Verify `AGMpH` is converted to `AGM-PH` when calling `Ticker()`.

3. **`fetch_historical_prices` — empty DataFrame**: Mock `history()` returning an empty DataFrame. Verify empty list returned.

4. **`fetch_historical_prices` — error string**: Mock `history()` returning a string (Yahoo error). Verify empty list returned, no exception raised.

5. **`fetch_historical_prices` — NaN filtering**: Mock a DataFrame where one row has `close=NaN`. Verify that row is excluded from results.

6. **Chart endpoint with Yahoo fallback**: Mock FMP returning empty, Yahoo returning 10 bars. Verify the chart endpoint returns 10 candles with `source="yahoo"`.

7. **Backfill with Yahoo fallback**: Mock FMP failing for 2 symbols, Yahoo resolving them. Verify `price_history` rows are created with `source="yahoo"` and result counters are correct.

Run: `cd backend && python -m pytest tests/test_yahoo_service.py -v`

**Risks**: None — tests use mocks.

---

### T3.1C.5 — Verify charts render for known missing symbols

**Files to modify**: None (manual/scripted verification)

**What to do**:
After T3.1C.1–T3.1C.4 are implemented:

1. Run the backfill job (with Yahoo fallback enabled) for a subset of known missing symbols:
   ```python
   await backfill_price_history_52w(symbol_limit=None)  # or via admin panel
   ```

2. Open the security detail page in the browser for 5-10 representative missing symbols (e.g., `AGMpH`, `BApA`, `KKRpD`, `NEEpS`, `CpR`).

3. Verify:
   - Charts render with candlestick data (not blank).
   - All time ranges work (1D, 1W, 1M, 3M, 6M, 1Y).
   - The chart response `source` field shows `"db"` (backfill populated the table) or `"yahoo"` (live fallback).
   - For FMP-covered symbols, charts still show `source: "fmp"` (no regression).

4. Document any symbols that still have blank charts (Yahoo also has no data) — these are likely delisted or truly obscure.

**Verification**:
- Visual confirmation that charts display for previously-blank symbols.
- Network tab in browser devtools shows chart API response with candles array populated.

**Risks**: None — read-only verification.

---

## Phase 2: Circuit Breaker for Playwright Scrapers

### T3.2.1 — Create circuit breaker module

**Files to create**: `backend/services/circuit_breaker.py`

**What to do**:
Create a module implementing a simple in-memory circuit breaker. No external dependencies.

```python
class CircuitBreaker:
    """
    Track consecutive failures for a named service.
    States: CLOSED (normal), OPEN (failing, skip calls), HALF_OPEN (probing).
    """
    
    def __init__(
        self,
        name: str,
        failure_threshold: int = 3,
        cooldown_seconds: float = 3600.0,  # 1 hour
        state_files: list[Path] | None = None,  # browser state files to delete on suspected stale state
    ):
        ...
    
    @property
    def state(self) -> str:
        """Return 'closed', 'open', or 'half_open'."""
    
    def record_success(self) -> None:
        """Reset consecutive failure count. If half-open, transition to closed."""
    
    def record_failure(self) -> None:
        """Increment failure count. If threshold reached, open the circuit."""
    
    def should_attempt(self) -> bool:
        """
        Return True if the call should proceed.
        - CLOSED: always True
        - OPEN: True only if cooldown has elapsed (transitions to HALF_OPEN)
        - HALF_OPEN: True (one probe attempt)
        """
    
    def _maybe_clear_state_files(self) -> list[str]:
        """
        Delete browser state files when transitioning to OPEN.
        Returns list of deleted file paths for logging.
        """
    
    def status(self) -> dict:
        """Return serializable status dict for the health endpoint."""
```

Key design decisions:
- In-memory state is acceptable — circuit breaker resets on restart, which is fine since stale browser state is the main failure mode and a restart clears the Playwright process anyway.
- `state_files` parameter allows the circuit breaker to automatically delete stale browser state files when opening the circuit, so the next probe attempt uses a fresh browser context.
- Thread-safe via a simple lock (the scheduler runs in the event loop, so we only need basic protection).

**Verification**:
- Create `backend/tests/test_circuit_breaker.py` with tests:
  1. Fresh breaker is in CLOSED state, `should_attempt()` returns True.
  2. After `failure_threshold` consecutive failures, state transitions to OPEN.
  3. In OPEN state, `should_attempt()` returns False before cooldown expires.
  4. After cooldown, `should_attempt()` returns True and state is HALF_OPEN.
  5. In HALF_OPEN, a success transitions to CLOSED and resets failure count.
  6. In HALF_OPEN, a failure transitions back to OPEN.
  7. State files are deleted when circuit opens (use temp files).
  8. `status()` returns correct state and metadata.
- Run: `cd backend && python -m pytest tests/test_circuit_breaker.py -v`

**Risks**: None — isolated new module.

---

### T3.2.2 — Create circuit breaker instances for Invesco and First Trust

**Files to modify**: `backend/jobs/fetch_etf_holdings.py`

**What to do**:
At module level, create two circuit breaker instances:

```python
from pathlib import Path
from services.circuit_breaker import CircuitBreaker

_invesco_circuit = CircuitBreaker(
    name="invesco_scraper",
    failure_threshold=3,
    cooldown_seconds=3600,
    state_files=[Path(__file__).parent.parent / ".invesco_browser_state.json"],
)

_first_trust_circuit = CircuitBreaker(
    name="first_trust_scraper",
    failure_threshold=3,
    cooldown_seconds=3600,
    state_files=[Path(__file__).parent.parent / ".first_trust_browser_state.json"],
)
```

Modify `_fetch_holdings_for_etf()` to check the circuit breaker before attempting Playwright scraper calls:

For Invesco ETFs:
```python
if etf_symbol in INVESCO_ETF_SYMBOLS:
    if not _invesco_circuit.should_attempt():
        raise RuntimeError(
            f"Invesco scraper circuit is OPEN (consecutive failures >= {_invesco_circuit.failure_threshold}). "
            f"Skipping {etf_symbol}. Will probe again after cooldown."
        )
    try:
        fetch_result = await fetch_invesco_holdings(etf_symbol)
        if fetch_result.errors and not fetch_result.holdings:
            _invesco_circuit.record_failure()
            raise RuntimeError(...)
        _invesco_circuit.record_success()
        return ...
    except Exception:
        _invesco_circuit.record_failure()
        raise
```

Same pattern for First Trust.

Do NOT apply circuit breaker to iShares (HTTP-only, no Playwright fragility). iShares failures are handled by the existing retry logic from Phase 1.

**Verification**:
- ETF holdings tests still pass.
- Add a test that simulates 3 consecutive Invesco failures and verifies the circuit opens (subsequent calls raise RuntimeError without attempting the scraper).
- Verify iShares calls are unaffected.

**Risks**:
- When the circuit opens, 3 ETFs (PGX, PGF, VRP for Invesco) or 1 ETF (FPE for First Trust) will have no data until the circuit resets. This is acceptable — stale data is better than infinite retry loops.
- The circuit breaker deletes browser state files when opening, so the next probe starts with a fresh browser context.

---

### T3.2.3 — Expose circuit breaker status for health endpoint

**Files to modify**: `backend/jobs/fetch_etf_holdings.py`

**What to do**:
Add a module-level function to retrieve circuit breaker status:

```python
def get_scraper_circuit_status() -> dict[str, dict]:
    """Return circuit breaker status for all Playwright scrapers."""
    return {
        "invesco": _invesco_circuit.status(),
        "first_trust": _first_trust_circuit.status(),
    }
```

This will be consumed by the health endpoint in Phase 3.

**Verification**:
- Call `get_scraper_circuit_status()` and verify it returns the expected structure.

**Risks**: None.

---

### T3.2.4 — Add retry with state file cleanup before opening circuit

**Files to modify**: `backend/services/circuit_breaker.py`

**What to do**:
Enhance the circuit breaker's failure handling. When consecutive failures reach `failure_threshold - 1` (i.e., one failure away from opening), automatically delete the state files and log:

```
WARNING: invesco_scraper: 2/3 consecutive failures. Deleted .invesco_browser_state.json — next attempt will use fresh browser context.
```

This gives the scraper one more attempt with a clean state before the circuit fully opens. The flow becomes:
1. Failure 1: log warning, continue.
2. Failure 2: delete state file, log warning, continue.
3. Failure 3: open circuit, log error with "circuit OPEN" message.

This self-healing behavior handles the most common failure mode (stale cookies/localStorage) without manual intervention.

**Verification**:
- Update `tests/test_circuit_breaker.py`:
  1. After `failure_threshold - 1` failures, state files are deleted.
  2. After `failure_threshold` failures, circuit opens.
  3. After a successful probe following circuit open, state returns to CLOSED.

**Risks**: Deleting state files forces a full browser session (re-dismissing splash modals). This adds ~5-10 seconds but is necessary for self-healing.

---

## Phase 3: Stale Data Detection and Health Endpoint

### T3.3.1 — Create stale data detection module

**Files to create**: `backend/services/data_freshness.py`

**What to do**:
Create a module that checks data freshness against the database. All checks use `job_session_maker` to avoid impacting the web request pool.

```python
@dataclass
class FreshnessCheck:
    source: str             # e.g., "prices", "benchmark_rates", "etf_holdings", "news"
    is_fresh: bool
    last_updated: datetime | None
    threshold_description: str   # e.g., "30 min during market hours"
    staleness_seconds: int | None  # how many seconds past threshold; None if fresh
    details: str            # human-readable status message

@dataclass
class FreshnessReport:
    checked_at: datetime
    is_market_hours: bool
    checks: list[FreshnessCheck]
    
    @property
    def overall_status(self) -> str:
        """Return 'healthy', 'degraded', or 'unhealthy'."""

async def check_data_freshness() -> FreshnessReport:
    """Run all freshness checks and return a report."""
```

Implement these checks:

1. **Prices**: Query `MAX(prices.fetched_at)`. If older than 30 minutes AND current time is Mon-Fri 9:30-16:00 ET, mark as stale. Outside market hours, always fresh.

2. **Benchmark rates (SOFR)**: Query `MAX(benchmark_rates.rate_date) WHERE benchmark_type = 'SOFR'`. If older than 2 business days (skip weekends), mark as stale.

3. **ETF holdings**: For each scraped ETF source (ishares, invesco, first_trust), query `MAX(etf_holdings.snapshot_date) WHERE source = ?`. If older than 2 business days, mark as stale.

4. **News articles**: Query `MAX(news_articles.fetched_at)`. If no new rows in the last 60 minutes (any day, since news runs 24/7), mark as stale.

Business day calculation helper:
```python
def _business_days_ago(reference_date: date, n: int) -> date:
    """Return the date that is n business days before reference_date."""
```

**Verification**:
- Create `backend/tests/test_data_freshness.py` with tests using mock DB sessions:
  1. Prices fetched 10 min ago during market hours → fresh.
  2. Prices fetched 45 min ago during market hours → stale.
  3. Prices fetched 45 min ago outside market hours → fresh (not checked).
  4. SOFR rate_date is yesterday (weekday) → fresh.
  5. SOFR rate_date is 4 days ago (spanning a weekend) → fresh (only 2 business days).
  6. SOFR rate_date is 5 business days ago → stale.
  7. News fetched 30 min ago → fresh. News fetched 90 min ago → stale.
  8. Overall status is "degraded" when 1-2 checks are stale, "unhealthy" when 3+ are stale.
- Run: `cd backend && python -m pytest tests/test_data_freshness.py -v`

**Risks**: Freshness checks query the DB — use `job_session_maker` and keep queries simple (single MAX aggregation each, no joins). Total query count: ~6 queries, all fast index scans.

---

### T3.3.2 — Create scheduler health endpoint

**Files to modify**: `backend/routers/admin.py`

**What to do**:
Add `GET /api/admin/scheduler/health` endpoint. This combines:

1. **Per-job status** from APScheduler + job_log:
   - `job_id`, `job_name`
   - `last_run_time`: from job_log (most recent entry for this job)
   - `last_status`: from job_log (ok/error/skipped)
   - `last_duration_ms`: from job_log
   - `next_scheduled_run`: from APScheduler (`job.next_run_time`)
   - `consecutive_failures`: count of consecutive error entries in job_log (query most recent entries until a non-error is found)

2. **Data freshness** from `check_data_freshness()` (T3.3.1):
   - Per-source freshness checks

3. **Circuit breaker status** from `get_scraper_circuit_status()` (T3.2.3)

4. **Overall status**:
   - `healthy`: all jobs ran successfully on their last run, all data is fresh, all circuits closed.
   - `degraded`: some jobs have errors or some data is stale, but the system is still partially functional.
   - `unhealthy`: critical jobs (price_fetch, dividend_fetch) have consecutive failures, or circuit breakers are open.

Response model:
```python
class JobHealthStatus(BaseModel):
    job_id: str
    last_run_time: str | None
    last_status: str | None  # ok, error, skipped
    last_duration_ms: int | None
    next_scheduled_run: str | None
    consecutive_failures: int
    is_paused: bool

class DataSourceFreshness(BaseModel):
    source: str
    is_fresh: bool
    last_updated: str | None
    threshold: str
    staleness_seconds: int | None
    details: str

class CircuitBreakerStatus(BaseModel):
    name: str
    state: str  # closed, open, half_open
    consecutive_failures: int
    last_failure_time: str | None

class SchedulerHealthResponse(BaseModel):
    status: str  # healthy, degraded, unhealthy
    checked_at: str
    is_market_hours: bool
    jobs: list[JobHealthStatus]
    data_freshness: list[DataSourceFreshness]
    circuit_breakers: list[CircuitBreakerStatus]
```

Endpoint should be admin-protected and rate-limited. Use the same `require_admin` dependency.

For computing `consecutive_failures`: query `job_log` for the most recent N entries for each job, ordered by timestamp desc. Count consecutive "error" status entries from the top. Stop counting when a non-error entry is found.

```python
async def _get_consecutive_failures(job_name: str) -> int:
    """Count consecutive error entries from most recent job_log for this job."""
    entries = await job_log.entries(job_name=job_name, limit=10)
    count = 0
    for entry in entries:
        if entry["status"] == "error":
            count += 1
        else:
            break
    return count
```

**Verification**:
- Start the app, trigger a few jobs manually via admin endpoints, then call `GET /api/admin/scheduler/health` and verify:
  1. Response includes all 9 jobs with correct `next_scheduled_run`.
  2. `last_run_time` and `last_status` match the most recent job_log entries.
  3. `data_freshness` section shows per-source status.
  4. `circuit_breakers` section shows invesco and first_trust status.
  5. `status` is "healthy" when everything is OK.

**Risks**:
- The consecutive_failures query reads up to 10 entries per job (9 jobs = 90 rows max). This is lightweight.
- This endpoint will be consumed by Track 5 (Observability) for uptime monitoring.

---

### T3.3.3 — Add stale data WARNING logging to scheduler

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
Add a new function `_check_and_log_data_freshness()` that is called periodically (e.g., every 15 minutes) to log warnings for stale data. This is separate from the health endpoint — it produces log output that can be captured by Sentry/log aggregation in Track 5.

```python
async def _check_and_log_data_freshness() -> None:
    """Check data freshness and log warnings for stale sources."""
    from services.data_freshness import check_data_freshness
    
    report = await check_data_freshness()
    for check in report.checks:
        if not check.is_fresh:
            logger.warning(
                "STALE DATA: %s — last updated %s (%s stale). Threshold: %s",
                check.source,
                check.last_updated.isoformat() if check.last_updated else "never",
                f"{check.staleness_seconds}s" if check.staleness_seconds else "unknown",
                check.threshold_description,
            )
```

Register this as a scheduled job in `start_scheduler()`:
```python
_scheduler.add_job(
    _check_and_log_data_freshness,
    trigger=CronTrigger(minute="*/15", timezone=EASTERN_TZ),
    id="check_data_freshness_15min",
    replace_existing=True,
    coalesce=True,
    max_instances=1,
    misfire_grace_time=300,
)
```

Wait — the constraint says "Do NOT add new scheduled jobs." But this is an internal monitoring check, not a data pipeline job. Let me re-read the constraint: "Do NOT add new scheduled jobs or change what existing jobs do." This means I shouldn't add `check_data_freshness_15min` as a new job.

Alternative approach: run the freshness check inside the health endpoint only (on-demand via the admin panel or monitoring system). The WARNING logging can be triggered from the health endpoint itself, so external monitoring (Track 5's UptimeRobot) polls the health endpoint and the log warnings are produced as a side effect.

**Revised approach**: Instead of a new scheduled job, add the freshness check and WARNING logging directly to the `GET /api/admin/scheduler/health` endpoint. Every time it's polled (by monitoring, by admin, etc.), stale data warnings are logged. This keeps it within the constraint.

Additionally, add freshness checks to the existing job completion paths — after each successful price fetch, check if other data sources are stale and log a warning. This is lightweight and doesn't require a new job.

Actually, the simplest approach that respects the constraint: have the health endpoint log warnings when stale data is detected. External monitoring (Track 5) will poll this endpoint every 5 minutes, producing timely warnings.

**Verification**:
- Call `GET /api/admin/scheduler/health` when prices are stale → log output contains "STALE DATA: prices".
- Call when everything is fresh → no stale data warnings in logs.

**Risks**: Logging from a GET endpoint is unusual but harmless. The alternative (adding checks to every job's completion path) would be more intrusive and violate "do not change what existing jobs do."

---

## Phase 4: Job Log Resilience and Fallback

### T3.4.1 — Add file-based fallback to job_log.py

**Files to modify**: `backend/services/job_log.py`

**What to do**:
In the `record()` method, the current `except Exception` block (line 58) only logs the error. Add a fallback that writes the log entry to a local JSONL file.

```python
import json
from pathlib import Path

_FALLBACK_LOG_PATH = Path(__file__).parent.parent / "logs" / "job_log_fallback.jsonl"
_FALLBACK_MAX_LINES = 1000

class JobActivityLog:
    async def record(self, ...):
        entry = JobLog(...)
        try:
            async with job_session_maker() as session:
                session.add(entry)
                await session.commit()
        except Exception:
            logger.exception("Failed to persist job log entry for %s", job_name)
            self._write_fallback(job_name, trigger, status, summary, duration_ms, error_message)
    
    def _write_fallback(
        self,
        job_name: str,
        trigger: str,
        status: str,
        summary: dict | None,
        duration_ms: int | None,
        error_message: str | None,
    ) -> None:
        """Write a log entry to the fallback JSONL file when DB is unavailable."""
        try:
            _FALLBACK_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "job_name": job_name,
                "trigger": trigger,
                "status": status,
                "summary": summary or {},
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "duration_ms": duration_ms,
                "error_message": error_message,
                "fallback": True,
            }
            with open(_FALLBACK_LOG_PATH, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
            
            self._maybe_truncate_fallback()
        except Exception:
            logger.error(
                "Failed to write fallback job log for %s (both DB and file failed)",
                job_name,
            )
    
    def _maybe_truncate_fallback(self) -> None:
        """Keep the fallback file bounded at _FALLBACK_MAX_LINES."""
        try:
            if not _FALLBACK_LOG_PATH.exists():
                return
            lines = _FALLBACK_LOG_PATH.read_text(encoding="utf-8").splitlines()
            if len(lines) > _FALLBACK_MAX_LINES:
                # Keep the most recent entries
                truncated = lines[-_FALLBACK_MAX_LINES:]
                _FALLBACK_LOG_PATH.write_text(
                    "\n".join(truncated) + "\n",
                    encoding="utf-8",
                )
                logger.info(
                    "Truncated fallback job log from %d to %d lines.",
                    len(lines),
                    len(truncated),
                )
        except Exception:
            pass  # best-effort truncation
```

**Verification**:
- Create `backend/tests/test_job_log_fallback.py` with tests:
  1. Normal record: DB write succeeds, no fallback file created.
  2. DB write fails (mock `job_session_maker` to raise): fallback file is created with correct JSON entry.
  3. Fallback file truncation: write 1100 entries, verify file is truncated to 1000.
  4. Both DB and file fail: error is logged but no exception propagates (graceful degradation).
- Run: `cd backend && python -m pytest tests/test_job_log_fallback.py -v`

**Risks**:
- File I/O inside an async method. Since this only triggers on DB failure (rare), and the write is small (one line), blocking is acceptable. If concerned, wrap in `asyncio.to_thread`.
- Ensure `backend/logs/` directory is in `.gitignore` (it should be — verify).
- The `_maybe_truncate_fallback` reads and rewrites the entire file. With a 1000-line cap and ~200 bytes/line, this is ~200KB — negligible.

---

### T3.4.2 — Add `backend/logs/` to `.gitignore`

**Files to modify**: `.gitignore`

**What to do**:
Add `backend/logs/` to `.gitignore` if not already present. This directory will contain the fallback JSONL file and should not be committed.

Check existing `.gitignore` for a pattern that already covers it (e.g., `*.log`, `logs/`). If not present, add:

```
# Job log fallback files
backend/logs/
```

**Verification**:
- Run `git status` after creating a test file in `backend/logs/` — it should not appear as untracked.

**Risks**: None.

---

### T3.4.3 — Add fallback log entries to health endpoint

**Files to modify**: `backend/routers/admin.py`

**What to do**:
In the `GET /api/admin/scheduler/health` endpoint response, add a field indicating whether fallback log entries exist:

```python
class SchedulerHealthResponse(BaseModel):
    # ... existing fields ...
    fallback_log_entries: int  # number of entries in the fallback JSONL file
```

Read the fallback file and count lines:
```python
fallback_count = 0
fallback_path = Path(__file__).parent.parent / "logs" / "job_log_fallback.jsonl"
if fallback_path.exists():
    fallback_count = sum(1 for _ in fallback_path.open(encoding="utf-8"))
```

If `fallback_count > 0`, this is a signal that the DB was recently unavailable for job logging — worth investigating.

**Verification**:
- Health endpoint returns `fallback_log_entries: 0` when no fallback file exists.
- After simulating a DB failure during job logging, the count is > 0.

**Risks**: None. Reading a small file is fast.

---

## Phase 5: Shutdown, Timeouts, and Operational Hardening

### T3.5.1 — Fix graceful shutdown to wait for running jobs

**Files to modify**: `backend/jobs/scheduler.py`, `backend/main.py`

**What to do**:

**In `scheduler.py`**: Change `stop_scheduler()` from `wait=False` to `wait=True`:

```python
def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=True)  # was wait=False
    _scheduler = None
    logger.info("APScheduler stopped (waited for running jobs).")
```

**In `main.py`**: Add a timeout to the shutdown sequence so a hung job doesn't block deployment forever. Use `asyncio.wait_for` or `asyncio.to_thread` with a timeout:

```python
@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_scheduler()
    await load_scheduler_overrides()
    logger.info("Application startup: scheduler initialization requested.")
    try:
        yield
    finally:
        # Give running jobs up to 30 seconds to finish
        import asyncio
        try:
            await asyncio.wait_for(
                asyncio.to_thread(stop_scheduler),
                timeout=30.0,
            )
        except asyncio.TimeoutError:
            logger.warning(
                "Scheduler shutdown timed out after 30s — forcing stop."
            )
            force_stop_scheduler()
        await job_engine.dispose()
        await engine.dispose()
```

Add `force_stop_scheduler()` to `scheduler.py`:
```python
def force_stop_scheduler() -> None:
    """Force-stop the scheduler without waiting for running jobs."""
    global _scheduler
    if _scheduler is None:
        return
    _scheduler.shutdown(wait=False)
    _scheduler = None
    logger.warning("APScheduler force-stopped (did not wait for running jobs).")
```

**Verification**:
- Start the app, trigger a long-running job (e.g., ETF holdings fetch), then send SIGTERM.
- Verify in logs: "APScheduler stopped (waited for running jobs)." appears — the job completed before shutdown.
- If job takes > 30s, verify: "Scheduler shutdown timed out" warning appears, followed by force stop.

**Risks**:
- Docker's default SIGTERM timeout is 10 seconds before SIGKILL. The 30-second wait may be killed by Docker. To handle this, ensure `docker-compose.prod.yml` (from Track 2) has `stop_grace_period: 45s` for the backend service.
- APScheduler's `shutdown(wait=True)` is a blocking call — wrapping in `asyncio.to_thread` is correct since the lifespan is async.

---

### T3.5.2 — Add job timeout protection via asyncio.wait_for

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
Add a timeout wrapper to each scheduled job. When a job exceeds its timeout, `asyncio.TimeoutError` is raised, which the existing exception handler catches, logs, and records in job_log.

Create a helper:
```python
import asyncio

_JOB_TIMEOUTS: dict[str, float] = {
    "price_fetch": 300.0,           # 5 minutes
    "dividend_fetch": 600.0,        # 10 minutes
    "earnings_fetch": 600.0,        # 10 minutes
    "news_fetch": 300.0,            # 5 minutes
    "news_scout": 300.0,            # 5 minutes
    "news_classify": 300.0,         # 5 minutes
    "sec_filings_classify": 1200.0, # 20 minutes (processes many filings sequentially)
    "etf_holdings_fetch": 600.0,    # 10 minutes (Playwright downloads)
    "job_log_purge": 60.0,          # 1 minute
}

async def _with_timeout(coro, job_name: str):
    """Wrap an awaitable with the configured timeout for this job."""
    timeout = _JOB_TIMEOUTS.get(job_name, 600.0)
    try:
        return await asyncio.wait_for(coro, timeout=timeout)
    except asyncio.TimeoutError:
        logger.error(
            "Job '%s' timed out after %.0f seconds — cancelled.",
            job_name, timeout,
        )
        raise
```

Apply to each `run_scheduled_*` function. For example, in `run_scheduled_price_fetch`:
```python
try:
    result = await _with_timeout(
        with_retries(fetch_and_store_prices_for_universe, ...),
        "price_fetch",
    )
except asyncio.TimeoutError:
    await job_log.record("price_fetch", "scheduled", "error", {}, error_message="Job timed out")
    return  # don't re-raise — let the scheduler schedule the next run normally
except Exception as exc:
    await job_log.record("price_fetch", "scheduled", "error", {}, error_message=str(exc))
    raise
```

Important: catch `asyncio.TimeoutError` separately and do NOT re-raise it. Instead, log the timeout error and return normally. Re-raising would trigger APScheduler's error handling which may have side effects. The job will simply run again at the next scheduled time.

**Verification**:
- Add test in `tests/test_scheduler.py`:
  1. Mock a job function that sleeps for 10 seconds. Set timeout to 1 second. Verify the job is cancelled and "timed out" is logged.
  2. Mock a job that completes in 0.1 seconds with a 5-second timeout. Verify normal completion.
- Verify no regressions in existing scheduler tests.

**Risks**:
- `asyncio.wait_for` cancels the underlying coroutine, but Playwright runs in a thread (`asyncio.to_thread`). Cancelling an `asyncio.to_thread` coroutine does NOT kill the thread — the Playwright process may still be running. This is a known limitation.
- Mitigation: for Playwright-based jobs (ETF holdings), the thread will eventually complete or error out on its own. The `max_instances=1` guard prevents the next scheduled run from overlapping. The timeout ensures the scheduler doesn't wait forever.
- For truly hung Playwright processes, the circuit breaker (Phase 2) will eventually open and stop attempting the scraper.

---

### T3.5.3 — Add timeout values to health endpoint response

**Files to modify**: `backend/routers/admin.py`

**What to do**:
In the `JobHealthStatus` model, add the configured timeout:

```python
class JobHealthStatus(BaseModel):
    job_id: str
    last_run_time: str | None
    last_status: str | None
    last_duration_ms: int | None
    next_scheduled_run: str | None
    consecutive_failures: int
    is_paused: bool
    timeout_seconds: float  # from _JOB_TIMEOUTS
```

Populate it from `_JOB_TIMEOUTS` in the health endpoint.

**Verification**:
- Health endpoint response includes `timeout_seconds` for each job.

**Risks**: None.

---

### T3.5.4 — Verify admin manual triggers are compatible with retry and circuit breaker

**Files to modify**: None (verification and documentation only)

**What to do**:
Review all manual trigger endpoints in `admin.py` and verify:

1. **No conflict with retry**: Manual triggers call the job functions directly (e.g., `fetch_and_store_prices_for_universe()`), not the `run_scheduled_*` wrappers. The retry logic is in the `run_scheduled_*` wrappers, so manual triggers do NOT have automatic retry. This is correct behavior — the admin UI shows results immediately and the user can retry manually.

2. **No conflict with circuit breaker**: Manual ETF holdings fetch (`trigger_etf_holdings_fetch`) calls `fetch_and_store_etf_holdings_snapshot()`, which goes through `_fetch_holdings_for_etf()` where the circuit breaker checks live. When the circuit is open, manual fetches will also be blocked.

   Decision: manual fetches should bypass the circuit breaker. The admin is explicitly choosing to try the scraper. Add a `bypass_circuit_breaker: bool = False` parameter to `_fetch_holdings_for_etf()`:
   
   In `fetch_etf_holdings.py`, modify `_fetch_holdings_for_etf()` to accept `bypass_circuit_breaker` parameter. When True, skip the `should_attempt()` check but still call `record_success()`/`record_failure()` to update the circuit state.

3. **Concurrency guards are preserved**: The `_running_fetches` and `_*_running` flags in admin.py prevent duplicate concurrent runs. These flags are only set by the admin endpoints, not by the scheduler wrappers. The scheduler's `max_instances=1` prevents duplicate scheduled runs. These two mechanisms don't conflict.

4. **Verify existing test coverage**: Run all admin-related tests.

**Verification**:
- Manual ETF fetch works even when circuit is open (with bypass).
- Manual ETF fetch still records success/failure to the circuit breaker.
- All existing admin endpoint tests pass.

**Risks**: Allowing manual bypass when the scraper is truly broken will fail and return an error to the admin — but the admin explicitly chose to try, so this is acceptable behavior.

---

### T3.5.5 — Write comprehensive integration test for retry + circuit breaker + timeout interaction

**Files to create**: `backend/tests/test_job_reliability.py`

**What to do**:
Create an integration test file that verifies the Phase 1-5 components work together correctly:

1. **Retry exhaustion flows into circuit breaker**: Simulate an Invesco scraper that fails with a transient error. Verify:
   - First scheduled run: retries 2 times, then fails. Circuit records 1 failure.
   - Second scheduled run: retries 2 times, fails. Circuit records 2 failures.
   - Third scheduled run: retries 2 times, fails. Circuit opens, browser state file deleted.
   - Fourth scheduled run: circuit is open, scraper is skipped immediately (no Playwright launch).

2. **Timeout cancels a hung job**: Mock a job that sleeps forever. Verify:
   - `asyncio.TimeoutError` is raised after the configured timeout.
   - Job log records "error" with "Job timed out" message.
   - The next scheduled run proceeds normally.

3. **Retry succeeds on second attempt**: Mock FMP returning 503, then 200. Verify:
   - First attempt fails.
   - Backoff wait occurs (mock `asyncio.sleep` to verify).
   - Second attempt succeeds.
   - Job log records "ok".

4. **Job log fallback**: Mock DB to fail during job log write. Verify:
   - Fallback JSONL file is created.
   - Job itself still completes (the log failure doesn't crash the job).

Use `unittest.mock.AsyncMock` and `unittest.mock.patch` for mocking.

**Verification**:
- Run: `cd backend && python -m pytest tests/test_job_reliability.py -v`
- All 4 test scenarios pass.

**Risks**: Integration tests are slower and more brittle than unit tests. Use proper mocking to avoid real API calls or Playwright launches.

---

## Phase Summary and File Inventory

> **Total steps**: 33 (Phase 1: 10, Phase 1B: 6, Phase 1C: 5, Phase 2: 4, Phase 3: 3, Phase 4: 3, Phase 5: 5).

### New files
| File | Phase | Purpose |
|------|-------|---------|
| `backend/services/retry.py` | 1 | Reusable async/sync retry decorator and `TransientAPIError` |
| `backend/services/yahoo_service.py` | 1B | Yahoo Finance fallback price provider via `yahooquery` |
| `backend/services/circuit_breaker.py` | 2 | Circuit breaker for Playwright scrapers |
| `backend/services/data_freshness.py` | 3 | Stale data detection queries |
| `backend/tests/test_retry.py` | 1 | Retry decorator tests |
| `backend/tests/test_yahoo_service.py` | 1B | Yahoo Finance service tests |
| `backend/tests/test_circuit_breaker.py` | 2 | Circuit breaker tests |
| `backend/tests/test_data_freshness.py` | 3 | Data freshness check tests |
| `backend/tests/test_job_log_fallback.py` | 4 | Job log fallback tests |
| `backend/tests/test_job_reliability.py` | 5 | Integration tests |

### Modified files
| File | Phase | Changes |
|------|-------|---------|
| `backend/requirements.txt` | 1B | Add `yahooquery` dependency |
| `backend/services/fmp_service.py` | 1 | Add `TransientAPIError` subclass of `FMPServiceError` |
| `backend/services/fred_service.py` | 1 | Add `TransientAPIError` subclass of `FredServiceError` |
| `backend/jobs/fetch_prices.py` | 1B | Integrate Yahoo fallback for missing symbols after FMP batch |
| `backend/jobs/backfill_price_history.py` | 1C | Add Yahoo fallback for FMP-failed symbols in history backfill |
| `backend/routers/securities.py` | 1C | Add Yahoo fallback to chart endpoint (FMP → Yahoo → DB) |
| `backend/jobs/scheduler.py` | 1, 1B, 3, 5 | Add retry to 6 job wrappers, Yahoo metrics logging, timeout wrapper, graceful shutdown |
| `backend/jobs/fetch_benchmarks.py` | 1 | Add retry to FRED fetch calls |
| `backend/jobs/fetch_etf_holdings.py` | 2 | Add circuit breaker for Invesco/First Trust |
| `backend/services/job_log.py` | 4 | Add file-based fallback when DB write fails |
| `backend/routers/admin.py` | 3 | Add `GET /api/admin/scheduler/health` endpoint |
| `backend/main.py` | 5 | Graceful shutdown with timeout |
| `.gitignore` | 4 | Add `backend/logs/` |

### Unchanged files (explicitly)
| File | Reason |
|------|--------|
| `backend/jobs/classify_news.py` | LLM classifier has own retry; no job-level retry needed |
| `backend/jobs/classify_sec_filings.py` | FMP errors handled per-symbol; LLM has own retry |
| `backend/services/llm_classifier.py` | Already has retry with backoff; do not modify |
| `backend/services/invesco_service.py` | Circuit breaker is in `fetch_etf_holdings.py`, not in the service |
| `backend/services/first_trust_service.py` | Same as above |
| `backend/services/ishares_service.py` | HTTP-only, no circuit breaker needed |
| `backend/database.py` | Pool config unchanged |
| All `backend/calculations/*.py` | No changes to business logic |

---

## Execution Order

Execute phases sequentially. Within each phase, steps can be executed in order.

```
Phase 1 (Retry):
  T3.1.1 → T3.1.2 → T3.1.3 → T3.1.4 → T3.1.5 → T3.1.6 → T3.1.7 → T3.1.8 → T3.1.9 → T3.1.10

Phase 1B (Yahoo Finance Price Fallback):
  T3.1B.1 → T3.1B.2 → T3.1B.3 → T3.1B.4 → T3.1B.5 → T3.1B.6

Phase 1C (Yahoo Finance Historical Charts):
  T3.1C.1 → T3.1C.2 → T3.1C.3 → T3.1C.4 → T3.1C.5

Phase 2 (Circuit Breaker):
  T3.2.1 → T3.2.2 → T3.2.3 → T3.2.4

Phase 3 (Stale Data + Health):
  T3.3.1 → T3.3.2 → T3.3.3

Phase 4 (Job Log Fallback):
  T3.4.1 → T3.4.2 → T3.4.3

Phase 5 (Shutdown + Timeouts):
  T3.5.1 → T3.5.2 → T3.5.3 → T3.5.4 → T3.5.5
```

### Dependencies between phases:
- Phase 1B depends on Phase 1 (uses `TransientAPIError` for consistency, though Yahoo errors are handled separately).
- Phase 1C depends on Phase 1B (extends `YahooFinanceService` with `fetch_historical_prices`).
- Phase 2 depends on Phase 1 (circuit breaker integrates with retry flow in T3.5.5 integration test).
- Phase 3 depends on Phase 1B/1C and Phase 2 (health endpoint includes Yahoo fallback metrics and circuit breaker status; stale data checks should reflect Yahoo-augmented freshness).
- Phase 4 is independent — can run after Phase 1.
- Phase 5 depends on Phases 1-4 (integration test covers all).

---

## Definition of Done

Track 3 is complete when:

- [ ] All 6 API-dependent jobs have retry logic (price, dividend, earnings, news, benchmarks, scout)
- [ ] LLM-powered jobs (classify_news, classify_sec_filings) are explicitly excluded from retry
- [ ] Yahoo Finance fallback resolves price quotes for symbols FMP cannot provide (~79 known symbols)
- [ ] Yahoo fallback is general — automatically covers any new symbol FMP fails to return
- [ ] `PriceFetchResult` tracks `yahoo_fetched` count and scheduler logs report it
- [ ] Security detail page charts render for Yahoo-only symbols (not blank)
- [ ] Chart endpoint returns `source: "yahoo"` when FMP has no data but Yahoo does
- [ ] Price history backfill job stores Yahoo data with `source="yahoo"` for FMP-failed symbols
- [ ] After backfill, chart requests for Yahoo-only symbols serve from DB (`source: "db"`)
- [ ] Circuit breaker protects Invesco and First Trust Playwright scrapers
- [ ] Circuit breaker auto-deletes stale browser state files before final failure
- [ ] `GET /api/admin/scheduler/health` returns per-job status, data freshness, circuit breaker state
- [ ] Stale data detection warns on stale prices (30 min market hours), benchmarks (2 biz days), ETF holdings (2 biz days), news (60 min)
- [ ] Job log writes fallback to `backend/logs/job_log_fallback.jsonl` when DB is unavailable
- [ ] Fallback file stays bounded at 1000 lines
- [ ] Graceful shutdown waits up to 30 seconds for running jobs
- [ ] Every job has a timeout (5-20 min depending on job type)
- [ ] Admin manual triggers bypass circuit breaker but still update circuit state
- [ ] All existing tests pass
- [ ] All new tests pass (retry, yahoo_service, circuit breaker, data freshness, fallback, integration)
- [ ] `yahooquery` is the only new Python dependency added
