"""
Groups API router.

Step 27.x: aggregate securities by dimension for the Groups page.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.calculated_metric import CalculatedMetric
from models.credit_rating import CreditRating
from models.floating_rate_param import FloatingRateParam
from models.price import Price
from models.security import Security
from services.grouping import GROUP_BY_DIMENSIONS, grouping_expression_for_dimension

router = APIRouter(prefix="/api/groups", tags=["groups"])


def _to_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


class GroupStatsItem(BaseModel):
    group_value: str
    count: int
    avg_cy: float | None = None
    avg_ytw: float | None = None
    avg_last: float | None = None
    avg_par_stripped_pct: float | None = None
    total_market_cap: float | None = None


class GroupStatsResponse(BaseModel):
    group_by: str
    data: list[GroupStatsItem]


@router.get("", response_model=GroupStatsResponse)
async def get_groups(
    response: Response,
    by: str = Query(..., description=f"One of: {', '.join(GROUP_BY_DIMENSIONS)}"),
    db: AsyncSession = Depends(get_db),
) -> GroupStatsResponse:
    """
    Return aggregate statistics for all securities grouped by the requested dimension.
    """
    if by not in GROUP_BY_DIMENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported group dimension '{by}'. Expected one of: {', '.join(GROUP_BY_DIMENSIONS)}",
        )

    response.headers["Cache-Control"] = "max-age=120, stale-while-revalidate=60"

    group_expr = grouping_expression_for_dimension(by)
    stmt = (
        select(
            group_expr.label("group_value"),
            func.count(Security.id).label("count"),
            func.avg(CalculatedMetric.cy).label("avg_cy"),
            func.avg(CalculatedMetric.ytw).label("avg_ytw"),
            func.avg(Price.last).label("avg_last"),
            func.avg(CalculatedMetric.par_stripped_pct).label("avg_par_stripped_pct"),
            func.sum(Security.market_cap).label("total_market_cap"),
        )
        .select_from(Security)
        .outerjoin(Price, Price.security_id == Security.id)
        .outerjoin(CalculatedMetric, CalculatedMetric.security_id == Security.id)
        .outerjoin(FloatingRateParam, FloatingRateParam.security_id == Security.id)
        .outerjoin(CreditRating, CreditRating.security_id == Security.id)
        .group_by(group_expr)
        .order_by(func.count(Security.id).desc(), group_expr.asc())
    )

    rows = (await db.execute(stmt)).all()
    data = [
        GroupStatsItem(
            group_value=str(getattr(row, "group_value", "") or "Unspecified"),
            count=int(getattr(row, "count", 0) or 0),
            avg_cy=_to_float(getattr(row, "avg_cy", None)),
            avg_ytw=_to_float(getattr(row, "avg_ytw", None)),
            avg_last=_to_float(getattr(row, "avg_last", None)),
            avg_par_stripped_pct=_to_float(getattr(row, "avg_par_stripped_pct", None)),
            total_market_cap=_to_float(getattr(row, "total_market_cap", None)),
        )
        for row in rows
    ]
    return GroupStatsResponse(group_by=by, data=data)

