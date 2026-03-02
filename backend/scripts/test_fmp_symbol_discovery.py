"""
Refinement helper: investigate symbols missing from FMP batch quotes.

The script:
1) loads all symbols from `securities`
2) runs one FMP batch quote
3) takes only failed symbols
4) probes each failed symbol via:
   - multi-format quote attempts
   - stable symbol directory search
   - parent/common stock symbol search
5) writes a CSV report with one row per failed symbol

Run from backend directory:
  python scripts/test_fmp_symbol_discovery.py
"""

from __future__ import annotations

import asyncio
import csv
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode

from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database import async_session_maker
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError

US_EXCHANGES = {"NYSE", "NASDAQ", "AMEX"}


@dataclass(frozen=True)
class SymbolDiscoveryRow:
    symbol: str
    common_stock_symbol: str
    company_name: str
    status: str
    quote_match_symbol: str
    quote_price: str
    directory_match_symbol: str
    directory_exchange: str
    parent_in_fmp_us: str
    candidate_tried: str
    note: str


def _load_env_file_into_process() -> None:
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


def _directory_exact_hit(
    service: FMPService,
    candidate_symbol: str,
) -> tuple[str, str]:
    payload = service._request_json("/stable/search-symbol", {"query": candidate_symbol})  # noqa: SLF001
    rows = payload if isinstance(payload, list) else []
    for row in rows:
        symbol = str(row.get("symbol") or "").strip().upper()
        exchange = str(row.get("exchange") or "").strip().upper()
        if symbol == candidate_symbol.upper() and exchange in US_EXCHANGES:
            return symbol, exchange
    return "", ""


def _quote_hit(service: FMPService, candidate_symbol: str) -> tuple[str, str]:
    payload = service._request_json("/stable/quote", {"symbol": candidate_symbol})  # noqa: SLF001
    rows = payload if isinstance(payload, list) else []
    if not rows:
        return "", ""
    row0 = rows[0] if isinstance(rows[0], dict) else {}
    price = row0.get("price")
    if isinstance(price, (int, float)) and float(price) > 0:
        symbol = str(row0.get("symbol") or candidate_symbol).strip().upper()
        return symbol, f"{float(price):.6f}"
    return "", ""


async def _load_security_rows() -> list[tuple[str, str, str]]:
    async with async_session_maker() as session:
        result = await session.execute(
            select(Security.symbol, Security.common_stock_symbol, Security.company_name).order_by(
                Security.symbol.asc()
            )
        )
        rows = result.all()
    return [(sym or "", common or "", company or "") for (sym, common, company) in rows]


def _write_csv(rows: list[SymbolDiscoveryRow], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "symbol",
                "common_stock_symbol",
                "company_name",
                "status",
                "quote_match_symbol",
                "quote_price",
                "directory_match_symbol",
                "directory_exchange",
                "parent_in_fmp_us",
                "candidate_tried",
                "note",
            ]
        )
        for row in rows:
            writer.writerow(
                [
                    row.symbol,
                    row.common_stock_symbol,
                    row.company_name,
                    row.status,
                    row.quote_match_symbol,
                    row.quote_price,
                    row.directory_match_symbol,
                    row.directory_exchange,
                    row.parent_in_fmp_us,
                    row.candidate_tried,
                    row.note,
                ]
            )


async def _run() -> int:
    _load_env_file_into_process()
    service = FMPService()

    security_rows = await _load_security_rows()
    symbols = [sym for (sym, _, _) in security_rows if sym]
    symbol_meta = {sym: (common, company) for (sym, common, company) in security_rows}

    batch_result = service.fetch_latest_prices_batch(symbols)
    succeeded = {quote.symbol for quote in batch_result.quotes}
    failed_symbols = [sym for sym in symbols if sym not in succeeded]

    findings: list[SymbolDiscoveryRow] = []
    parent_cache: dict[str, bool] = {}

    for symbol in failed_symbols:
        common_symbol, company_name = symbol_meta.get(symbol, ("", ""))
        candidates = service._candidate_symbols(symbol)  # noqa: SLF001
        quote_match_symbol = ""
        quote_price = ""
        directory_match_symbol = ""
        directory_exchange = ""
        status = "not_found"
        note = ""
        candidate_tried = ""

        for candidate in candidates:
            candidate_tried = candidate
            try:
                q_symbol, q_price = _quote_hit(service, candidate)
                if q_symbol:
                    # Validate quote symbol is in US directory to avoid false
                    # positives from non-US cross-listed tickers.
                    d_symbol_for_quote, d_exchange_for_quote = _directory_exact_hit(service, q_symbol)
                    if d_symbol_for_quote and d_exchange_for_quote in US_EXCHANGES:
                        quote_match_symbol = q_symbol
                        quote_price = q_price
                        status = "found_quote_via_variant"
                        note = "Variant quote lookup succeeded (US exchange validated)."
                        break
            except FMPServiceError:
                pass

            try:
                d_symbol, d_exchange = _directory_exact_hit(service, candidate)
                if d_symbol:
                    directory_match_symbol = d_symbol
                    directory_exchange = d_exchange
                    status = "in_directory_no_quote"
                    note = "Found in FMP symbol directory, but quote missing for tested variants."
                    break
            except FMPServiceError:
                pass

        parent_in_fmp_us = "no"
        common_upper = common_symbol.strip().upper()
        if common_upper:
            if common_upper not in parent_cache:
                try:
                    p_symbol, p_exchange = _directory_exact_hit(service, common_upper)
                    parent_cache[common_upper] = bool(p_symbol and p_exchange in US_EXCHANGES)
                except FMPServiceError:
                    parent_cache[common_upper] = False
            parent_in_fmp_us = "yes" if parent_cache[common_upper] else "no"

        if status == "not_found":
            if parent_in_fmp_us == "yes":
                note = "Parent/common symbol exists in FMP US directory."
            else:
                note = "No exact symbol match in tested variants and no US parent exact match."

        findings.append(
            SymbolDiscoveryRow(
                symbol=symbol,
                common_stock_symbol=common_upper,
                company_name=company_name,
                status=status,
                quote_match_symbol=quote_match_symbol,
                quote_price=quote_price,
                directory_match_symbol=directory_match_symbol,
                directory_exchange=directory_exchange,
                parent_in_fmp_us=parent_in_fmp_us,
                candidate_tried=candidate_tried,
                note=note,
            )
        )

    output_path = Path("reports") / "fmp_symbol_discovery.csv"
    _write_csv(findings, output_path)

    found_quote = sum(1 for row in findings if row.status == "found_quote_via_variant")
    in_directory = sum(1 for row in findings if row.status == "in_directory_no_quote")
    not_found = sum(1 for row in findings if row.status == "not_found")

    print(f"FAILED_FROM_BATCH={len(failed_symbols)}")
    print(f"FOUND_QUOTE_VIA_VARIANT={found_quote}")
    print(f"IN_DIRECTORY_NO_QUOTE={in_directory}")
    print(f"NOT_FOUND={not_found}")
    print(f"CSV={output_path.as_posix()}")

    for row in findings[:20]:
        print(
            f"{row.symbol}: status={row.status}, "
            f"candidate={row.candidate_tried}, "
            f"quote={row.quote_match_symbol or '-'}, "
            f"directory={row.directory_match_symbol or '-'}, "
            f"parent_in_fmp_us={row.parent_in_fmp_us}"
        )

    return 0


def main() -> int:
    try:
        return asyncio.run(_run())
    except FMPServiceError as exc:
        print(f"ERROR: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
