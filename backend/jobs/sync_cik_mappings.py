"""
CIK mapping sync job.

Downloads SEC's company_tickers.json (full ticker → CIK mapping) and updates
the `cik` column on securities rows whose `common_stock_symbol` matches a
ticker in the SEC file.

Run once after deploy, then daily via scheduler to pick up new securities.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import async_sessionmaker

from database import job_session_maker
from models.security import Security

logger = logging.getLogger(__name__)

SEC_COMPANY_TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"

# Request headers required by SEC EDGAR fair-use policy
_HEADERS = {
    "User-Agent": "PreferredStockTrader/1.0 (contact@preferredstocktrader.com)",
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/json",
}


@dataclass
class SyncCikMappingsResult:
    tickers_in_sec_file: int = 0
    symbols_checked: int = 0
    symbols_updated: int = 0
    symbols_already_set: int = 0
    symbols_not_found: int = 0
    errors: list[str] = field(default_factory=list)


async def sync_cik_mappings(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    http_client: httpx.AsyncClient | None = None,
) -> SyncCikMappingsResult:
    """
    Fetch SEC company_tickers.json and update securities.cik for matched symbols.

    Matches on `common_stock_symbol` (the parent common stock ticker), which is
    the identifier used in EDGAR filings.  Preferred-only symbols with no
    common_stock_symbol are skipped.
    """
    result = SyncCikMappingsResult()

    own_client = http_client is None
    if own_client:
        http_client = httpx.AsyncClient(headers=_HEADERS, timeout=30.0)

    try:
        # 1. Download SEC ticker → CIK map
        try:
            resp = await http_client.get(SEC_COMPANY_TICKERS_URL)
            resp.raise_for_status()
            raw: dict[str, dict] = resp.json()
        except Exception as exc:
            msg = f"Failed to download company_tickers.json: {exc}"
            logger.error("sync_cik_mappings: %s", msg)
            result.errors.append(msg)
            return result

        # SEC format: {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."},  …}
        # Normalise to uppercase ticker → zero-padded CIK string
        ticker_to_cik: dict[str, str] = {}
        for entry in raw.values():
            ticker = (entry.get("ticker") or "").strip().upper()
            cik_int = entry.get("cik_str")
            if ticker and cik_int is not None:
                # EDGAR CIKs are left-padded to 10 digits in URLs but stored plain
                ticker_to_cik[ticker] = str(int(cik_int))

        result.tickers_in_sec_file = len(ticker_to_cik)
        logger.info(
            "sync_cik_mappings: loaded %d ticker→CIK mappings from SEC",
            result.tickers_in_sec_file,
        )

        # 2. Load all securities with a common_stock_symbol
        async with session_maker() as session:
            rows = await session.execute(
                select(Security.id, Security.symbol, Security.common_stock_symbol, Security.cik)
                .where(Security.common_stock_symbol.isnot(None))
            )
            securities = rows.all()

        result.symbols_checked = len(securities)

        # 3. Match and update
        to_update: list[tuple[int, str]] = []  # (id, cik)
        for sec_id, symbol, common_sym, existing_cik in securities:
            lookup = (common_sym or "").strip().upper()
            matched_cik = ticker_to_cik.get(lookup)
            if matched_cik is None:
                result.symbols_not_found += 1
                continue
            if existing_cik == matched_cik:
                result.symbols_already_set += 1
                continue
            to_update.append((sec_id, matched_cik))

        if to_update:
            async with session_maker() as session:
                for sec_id, cik_val in to_update:
                    await session.execute(
                        update(Security)
                        .where(Security.id == sec_id)
                        .values(cik=cik_val)
                    )
                await session.commit()
            result.symbols_updated = len(to_update)

        logger.info(
            "sync_cik_mappings: checked=%d updated=%d already_set=%d not_found=%d",
            result.symbols_checked,
            result.symbols_updated,
            result.symbols_already_set,
            result.symbols_not_found,
        )

    finally:
        if own_client:
            await http_client.aclose()

    return result
