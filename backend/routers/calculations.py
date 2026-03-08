"""
Calculations API router.

Step 11.4: POST /api/calculations/run - triggers batch CY calculation.
Protected by user authentication in Milestone 31.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from auth import get_current_user
from calculations.batch_cy import run_cy_batch
from database import get_db
from models.user import User
from services.api_cache import invalidate_securities_cache
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api", tags=["calculations"])


class RunCalculationsRequest(BaseModel):
    """Request body for POST /api/calculations/run."""

    symbols: list[str] | None = None  # None = all securities
    force: bool = False


class RunCalculationsResponse(BaseModel):
    """Response for POST /api/calculations/run."""

    processed: int
    updated: int
    created: int
    skipped: int


@router.post("/calculations/run", response_model=RunCalculationsResponse)
async def run_calculations(
    db: AsyncSession = Depends(get_db),
    body: RunCalculationsRequest | None = None,
    _current_user: User = Depends(get_current_user),
) -> RunCalculationsResponse:
    """
    Trigger batch CY calculation for all securities.

    Computes CY FIXED (Annual Amount / Last Price) and stores in calculated_metrics.
    Step 11.4. Auth: logged-in users only.
    """
    result = await run_cy_batch(db, symbols=body.symbols if body else None)
    await db.commit()
    invalidate_securities_cache(body.symbols if body else None)
    return RunCalculationsResponse(**result)
