"""
Securities API router.

Step 7.1: GET /api/securities - returns securities from the database.
Step 9.9: Pagination (page, limit, sort, order, search).
"""

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.security import Security

router = APIRouter(prefix="/api", tags=["securities"])


class SecurityResponse(BaseModel):
    """Response schema for a single security (10 basic columns from Step 6.5)."""

    id: int
    symbol: str
    company_name: str
    par: float | None
    coupon: float | None
    annual_amount: float | None
    security_type: str | None
    exchange: str | None
    sector: str | None
    is_cumulative: bool
    frequency: int | None

    model_config = {"from_attributes": True}


class PaginatedSecuritiesResponse(BaseModel):
    """Paginated response for GET /api/securities (Step 9.9)."""

    total: int
    page: int
    limit: int
    pages: int
    data: list[SecurityResponse]


@router.get("/securities", response_model=PaginatedSecuritiesResponse)
async def get_securities(
    db: AsyncSession = Depends(get_db),
    page: int = Query(1, ge=1, description="Page number (1-based)"),
    limit: int = Query(50, ge=1, le=200, description="Rows per page"),
    sort: str = Query("symbol", description="Column to sort by"),
    order: str = Query("asc", description="asc or desc"),
    search: str | None = Query(None, description="Filter by symbol or company name"),
) -> PaginatedSecuritiesResponse:
    """
    Return paginated securities from the database.

    Step 9.9: Pagination to avoid sending all ~700 rows at once.
    """
    # Build base query with optional search filter
    stmt = select(Security)
    count_stmt = select(func.count()).select_from(Security)

    if search and search.strip():
        q = f"%{search.strip()}%"
        stmt = stmt.where(
            or_(
                Security.symbol.ilike(q),
                Security.company_name.ilike(q),
            )
        )
        count_stmt = count_stmt.where(
            or_(
                Security.symbol.ilike(q),
                Security.company_name.ilike(q),
            )
        )

    # Get total count
    total_result = await db.execute(count_stmt)
    total = total_result.scalar() or 0

    # Sort - validate column exists on Security
    sort_col = getattr(Security, sort, None)
    if sort_col is None:
        sort_col = Security.symbol
    stmt = stmt.order_by(sort_col.desc() if order == "desc" else sort_col.asc())

    # Paginate
    offset = (page - 1) * limit
    stmt = stmt.offset(offset).limit(limit)
    result = await db.execute(stmt)
    securities = result.scalars().all()

    pages = (total + limit - 1) // limit if total > 0 else 1

    return PaginatedSecuritiesResponse(
        total=total,
        page=page,
        limit=limit,
        pages=pages,
        data=[SecurityResponse.model_validate(s) for s in securities],
    )
