"""
Calculations API router.

Step 11.4: POST /api/calculations/run - triggers batch CY calculation.
Auth will be added in Milestone 31; for now Public for development.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from calculations.batch_cy import run_cy_batch
from database import get_db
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
) -> RunCalculationsResponse:
    """
    Trigger batch CY calculation for all securities.

    Computes CY FIXED (Annual Amount / Last Price) and stores in calculated_metrics.
    Step 11.4. Auth: Public for development (Admin in M31).
    """
    result = await run_cy_batch(db, symbols=body.symbols if body else None)
    return RunCalculationsResponse(**result)
