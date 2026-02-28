"""
Securities API router.

Step 7.1: GET /api/securities - returns all securities from the database.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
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


@router.get("/securities", response_model=list[SecurityResponse])
async def get_securities(db: AsyncSession = Depends(get_db)) -> list[Security]:
    """
    Return all securities from the database as JSON.

    Step 7.1: Basic endpoint. Pagination and filters added in later steps.
    """
    result = await db.execute(select(Security).order_by(Security.symbol))
    securities = result.scalars().all()
    return list(securities)
