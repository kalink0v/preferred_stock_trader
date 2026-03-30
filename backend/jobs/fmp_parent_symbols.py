"""
FMP query symbols derived from the securities table.

For FMP news and SEC filing lookups we use the parent common ticker when
available; when common_stock_symbol is NULL (preferred-only issuers), we fall
back to the preferred symbol — same rule as routers/edgar.py.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker

from models.security import Security
from services.fmp_service import FMPService


def effective_fmp_symbol(
    common_stock_symbol: str | None,
    preferred_symbol: str | None,
) -> str | None:
    """
    Return the canonical ticker FMP expects: trimmed common or preferred,
    normalized via FMPService._primary_fmp_symbol (e.g. PRIFpJ → PRIF-PJ).

    Returns None if both are empty or only whitespace.
    """
    if common_stock_symbol and (c := common_stock_symbol.strip()):
        return FMPService._primary_fmp_symbol(c) or None
    if preferred_symbol and (p := preferred_symbol.strip()):
        out = FMPService._primary_fmp_symbol(p)
        return out or None
    return None


async def load_fmp_query_symbols(
    *,
    session_maker: async_sessionmaker,
) -> tuple[list[str], dict[str, str]]:
    """
    Load distinct FMP query symbols and a symbol -> company_name map.

    First row wins for each effective symbol (matches prior classify_sec_filings
    behavior for duplicate commons).

    Returns:
        (sorted_symbols, symbol_to_company) where symbol_to_company keys are
        uppercase effective symbols.
    """
    async with session_maker() as session:
        result = await session.execute(
            select(Security.common_stock_symbol, Security.symbol, Security.company_name)
        )
        rows = result.all()

    symbol_to_company: dict[str, str] = {}
    for common, pref, name in rows:
        eff = effective_fmp_symbol(common, pref)
        if not eff:
            continue
        if eff not in symbol_to_company:
            symbol_to_company[eff] = (name or eff).strip() if name else eff

    symbols = sorted(symbol_to_company.keys())
    return symbols, symbol_to_company
