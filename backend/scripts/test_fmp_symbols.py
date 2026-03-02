"""
Phase 1.2 verification script.

Check whether Financial Modeling Prep (FMP) has coverage for our symbols before
we migrate service code.

Run from backend directory:
  python scripts/test_fmp_symbols.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import async_session_maker
from models.security import Security

FMP_BASE_URL = "https://financialmodelingprep.com/stable"
FALLBACK_SYMBOLS = [
    "ABRpD",
    "ABRpE",
    "AGNCL",
    "AGNCN",
    "ALLpB",
    "BACpB",
    "BACpE",
    "BACpK",
    "CIMpA",
    "CIMpB",
    "CIMpD",
    "JPMpC",
    "JPMpD",
    "JPMpJ",
    "NLYpF",
    "NLYpG",
    "NRZpA",
    "PMTpA",
    "TFCpI",
    "WFCpL",
    "WFCpY",
    "ACGLN",
    "AELpA",
    "GNLpA",
    "GNLpB",
    "PSApF",
    "PSApG",
    "PSApH",
    "RITMpA",
    "RITMpB",
]


@dataclass(frozen=True)
class EndpointCheck:
    internal_symbol: str
    fmp_symbol: str
    endpoint: str
    ok: bool
    details: str


def _load_env_file_into_process() -> None:
    """
    Lightweight .env loader for local script usage.

    We only set keys that are not already present in process env, so explicit
    environment variables still win.
    """
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _to_fmp_symbol(symbol: str) -> str:
    """
    Convert project symbol format to FMP format for preferred stocks.

    - ABRpD -> ABR-PD
    - ACGLN -> ACGLN (unchanged)
    """
    value = symbol.strip().upper()
    if "P" in value:
        base, suffix = value.split("P", 1)
        if base and suffix:
            return f"{base}-P{suffix}"
    return value


def _fetch_json(path: str, params: dict[str, str], timeout_seconds: float = 15.0) -> object:
    url = f"{FMP_BASE_URL}{path}?{urlencode(params)}"
    with urlopen(url, timeout=timeout_seconds) as response:
        status = getattr(response, "status", 200)
        if status != 200:
            return {"error": f"http_status_{status}"}
        return json.load(response)


def _check_quote(symbol: str, api_key: str) -> EndpointCheck:
    fmp_symbol = _to_fmp_symbol(symbol)
    try:
        payload = _fetch_json("/quote", {"symbol": fmp_symbol, "apikey": api_key})
    except URLError as exc:
        return EndpointCheck(symbol, fmp_symbol, "quote", False, f"network_error: {exc}")
    except json.JSONDecodeError:
        return EndpointCheck(symbol, fmp_symbol, "quote", False, "invalid_json")

    if isinstance(payload, list):
        if not payload:
            return EndpointCheck(symbol, fmp_symbol, "quote", False, "empty_list")
        first = payload[0] if isinstance(payload[0], dict) else {}
        price = first.get("price")
        if isinstance(price, (int, float)) and float(price) > 0:
            return EndpointCheck(
                symbol,
                fmp_symbol,
                "quote",
                True,
                f"price={float(price):.4f}",
            )
        return EndpointCheck(symbol, fmp_symbol, "quote", False, "missing_or_invalid_price")

    if isinstance(payload, dict):
        if "Error Message" in payload:
            return EndpointCheck(symbol, fmp_symbol, "quote", False, str(payload["Error Message"]))
        return EndpointCheck(symbol, fmp_symbol, "quote", False, "unexpected_dict_payload")

    return EndpointCheck(symbol, fmp_symbol, "quote", False, "unexpected_payload_type")


def _check_dividends(symbol: str, api_key: str) -> EndpointCheck:
    fmp_symbol = _to_fmp_symbol(symbol)
    try:
        payload = _fetch_json("/dividends", {"symbol": fmp_symbol, "apikey": api_key})
    except URLError as exc:
        return EndpointCheck(symbol, fmp_symbol, "dividends", False, f"network_error: {exc}")
    except json.JSONDecodeError:
        return EndpointCheck(symbol, fmp_symbol, "dividends", False, "invalid_json")

    if isinstance(payload, list):
        return EndpointCheck(symbol, fmp_symbol, "dividends", True, f"rows={len(payload)}")

    if isinstance(payload, dict):
        if "Error Message" in payload:
            return EndpointCheck(
                symbol,
                fmp_symbol,
                "dividends",
                False,
                str(payload["Error Message"]),
            )
        # Some symbols may have no dividends history, but endpoint coverage still works.
        return EndpointCheck(symbol, fmp_symbol, "dividends", True, "dict_payload_no_error")

    return EndpointCheck(symbol, fmp_symbol, "dividends", False, "unexpected_payload_type")


async def _load_symbols(limit: int = 30) -> list[str]:
    async with async_session_maker() as session:
        query = select(Security.symbol).order_by(Security.symbol.asc()).limit(limit)
        result = await session.execute(query)
        symbols = [symbol for (symbol,) in result.all() if symbol]
    return symbols


def _print_results(results: list[EndpointCheck], label: str) -> None:
    print(f"\n=== {label} ===")
    for item in results:
        status = "OK" if item.ok else "FAIL"
        print(
            f"[{status}] symbol={item.internal_symbol:<10} "
            f"fmp={item.fmp_symbol:<10} endpoint={item.endpoint:<10} details={item.details}"
        )


def _success_rate(results: list[EndpointCheck]) -> float:
    if not results:
        return 0.0
    ok_count = sum(1 for item in results if item.ok)
    return ok_count / len(results)


async def _run() -> int:
    _load_env_file_into_process()
    api_key = os.getenv("FMP_API_KEY", "").strip()
    if not api_key:
        print("ERROR: FMP_API_KEY is missing. Set it in backend/.env or environment.")
        return 1

    try:
        symbols = await _load_symbols(limit=30)
        source = "database"
    except Exception as exc:  # pragma: no cover - this is a runtime helper path
        print(f"WARNING: Could not read symbols from database: {exc}")
        symbols = FALLBACK_SYMBOLS
        source = "fallback_list"

    if not symbols:
        symbols = FALLBACK_SYMBOLS
        source = "fallback_list_empty_db"

    symbols = symbols[:30]
    print(f"Loaded {len(symbols)} symbols from {source}.")

    quote_results = [_check_quote(symbol, api_key) for symbol in symbols]
    dividend_symbols = symbols[:5]
    dividend_results = [_check_dividends(symbol, api_key) for symbol in dividend_symbols]

    _print_results(quote_results, "QUOTE COVERAGE (30 symbols)")
    _print_results(dividend_results, "DIVIDEND COVERAGE (first 5 symbols)")

    quote_rate = _success_rate(quote_results)
    dividend_rate = _success_rate(dividend_results)

    print("\n=== SUMMARY ===")
    print(
        "Quotes: "
        f"{sum(1 for r in quote_results if r.ok)}/{len(quote_results)} "
        f"({quote_rate * 100:.1f}%)"
    )
    print(
        "Dividends: "
        f"{sum(1 for r in dividend_results if r.ok)}/{len(dividend_results)} "
        f"({dividend_rate * 100:.1f}%)"
    )

    if quote_rate >= 0.7:
        print("GO: Quote coverage looks good enough to continue Phase 2.")
        return 0

    print("NO-GO: Quote coverage is too low. Pause and investigate before Phase 2.")
    return 1


def main() -> int:
    return asyncio.run(_run())


if __name__ == "__main__":
    raise SystemExit(main())
