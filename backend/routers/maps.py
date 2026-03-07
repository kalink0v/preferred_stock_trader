"""
Maps API router.

Step 26.2: serves aggregated common-stock data for the treemap heatmap.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping, Sequence

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.calculated_metric import CalculatedMetric
from models.security import Security
from services.fmp_service import FMPPriceQuote, FMPService, FMPServiceError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/maps", tags=["maps"])

_COUPON_SUFFIX_RE = re.compile(
    r"\s+\d[\d.]*\s*%.*$"
    r"|\s+\d[\d.]*\s*\s.*(?:Senior|Subordinated|Notes|Series|Preferred|Mandatory|Units).*$",
    re.IGNORECASE,
)


def _clean_company_name(raw: str | None) -> str | None:
    """Strip preferred-series suffixes from a security company name."""
    if not raw:
        return raw
    cleaned = _COUPON_SUFFIX_RE.sub("", raw).strip().rstrip(",").strip()
    return cleaned or raw


def _to_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _get_fmp() -> FMPService | None:
    """Return an FMP service with a 120-second Redis quote cache when available."""
    try:
        return FMPService(price_cache_ttl_seconds=120)
    except FMPServiceError:
        return None


class CommonStockMapItem(BaseModel):
    common_stock_symbol: str
    company_name: str | None = None
    gics_industry: str | None = None
    common_stock_price: float | None = None
    common_stock_change_pct: float | None = None
    market_cap: float | None = None
    preferred_count: int
    avg_preferred_cy: float | None = None
    avg_preferred_ytw: float | None = None


class CommonStockMapResponse(BaseModel):
    data: list[CommonStockMapItem]


def _build_quote_map(symbols: Sequence[str]) -> dict[str, FMPPriceQuote]:
    requested = [symbol.strip().upper() for symbol in symbols if symbol and symbol.strip()]
    if not requested:
        return {}

    fmp = _get_fmp()
    if fmp is None:
        return {}

    try:
        result = fmp.fetch_latest_prices_batched(list(requested), batch_size=100)
    except FMPServiceError as exc:
        logger.warning("Maps quote fetch failed for %d symbols: %s", len(requested), exc)
        return {}

    if result.errors:
        logger.warning(
            "Maps quote fetch returned %d partial errors; sample: %s",
            len(result.errors),
            "; ".join(result.errors[:5]),
        )

    quote_map: dict[str, FMPPriceQuote] = {}
    for quote in result.quotes:
        symbol = quote.symbol.strip().upper()
        if symbol:
            quote_map[symbol] = quote
    return quote_map


def _build_map_items(
    rows: Sequence[object],
    quote_map: Mapping[str, FMPPriceQuote],
) -> list[CommonStockMapItem]:
    items: list[CommonStockMapItem] = []
    for row in rows:
        common_stock_symbol = str(getattr(row, "common_stock_symbol", "") or "").strip().upper()
        if not common_stock_symbol:
            continue

        quote = quote_map.get(common_stock_symbol)
        items.append(
            CommonStockMapItem(
                common_stock_symbol=common_stock_symbol,
                company_name=_clean_company_name(getattr(row, "company_name", None)),
                gics_industry=getattr(row, "gics_industry", None),
                common_stock_price=quote.price if quote is not None else None,
                common_stock_change_pct=quote.change_pct if quote is not None else None,
                market_cap=quote.market_cap if quote is not None else None,
                preferred_count=int(getattr(row, "preferred_count", 0) or 0),
                avg_preferred_cy=_to_float(getattr(row, "avg_preferred_cy", None)),
                avg_preferred_ytw=_to_float(getattr(row, "avg_preferred_ytw", None)),
            )
        )

    items.sort(
        key=lambda item: (
            (item.gics_industry or "ZZZ").lower(),
            item.common_stock_symbol,
        )
    )
    return items


@router.get("/common-stocks", response_model=CommonStockMapResponse)
async def get_common_stock_map(
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> CommonStockMapResponse:
    """
    Return one record per unique parent common stock for the Maps treemap.

    Aggregates preferred issue counts and average yield metrics from the database,
    then enriches each parent common stock with live FMP quote/market-cap data.
    """
    response.headers["Cache-Control"] = "max-age=120, stale-while-revalidate=60"

    common_symbol = func.upper(func.trim(Security.common_stock_symbol))
    trimmed_gics = func.nullif(func.trim(Security.gics_industry), "")

    stmt = (
        select(
            common_symbol.label("common_stock_symbol"),
            func.min(Security.company_name).label("company_name"),
            func.min(trimmed_gics).label("gics_industry"),
            func.count(Security.id).label("preferred_count"),
            func.avg(CalculatedMetric.cy).label("avg_preferred_cy"),
            func.avg(CalculatedMetric.ytw).label("avg_preferred_ytw"),
        )
        .select_from(Security)
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == Security.id)
        .where(
            Security.common_stock_symbol.isnot(None),
            func.trim(Security.common_stock_symbol) != "",
            func.upper(Security.symbol) != common_symbol,
        )
        .group_by(common_symbol)
        .order_by(func.coalesce(func.min(trimmed_gics), "ZZZ").asc(), common_symbol.asc())
    )
    rows = (await db.execute(stmt)).all()

    quote_map = _build_quote_map([str(row.common_stock_symbol) for row in rows])
    return CommonStockMapResponse(data=_build_map_items(rows, quote_map))
