"""
Price alerts CRUD router. All endpoints require Pro tier.
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import require_tier
from database import get_db
from models.price_alert import PriceAlert
from models.user import User

router = APIRouter(prefix="/api/price-alerts", tags=["price-alerts"])

MAX_ALERTS_PER_USER = 20


class PriceAlertCreate(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=20)
    direction: str = Field(..., pattern=r"^(above|below)$")
    threshold_price: float = Field(..., gt=0)


class PriceAlertUpdate(BaseModel):
    threshold_price: float | None = Field(default=None, gt=0)
    is_active: bool | None = None


class PriceAlertResponse(BaseModel):
    id: int
    symbol: str
    direction: str
    threshold_price: float
    is_active: bool
    last_triggered_at: datetime | None
    created_at: datetime


class PriceAlertListResponse(BaseModel):
    items: list[PriceAlertResponse]
    count: int


def _serialize(alert: PriceAlert) -> PriceAlertResponse:
    return PriceAlertResponse(
        id=alert.id,
        symbol=alert.symbol,
        direction=alert.direction,
        threshold_price=float(alert.threshold_price),
        is_active=alert.is_active,
        last_triggered_at=alert.last_triggered_at,
        created_at=alert.created_at,
    )


@router.get("", response_model=PriceAlertListResponse)
async def list_price_alerts(
    user: User = Depends(require_tier("pro")),
    db: AsyncSession = Depends(get_db),
) -> PriceAlertListResponse:
    """List the current user's price alerts."""
    result = await db.execute(
        select(PriceAlert)
        .where(PriceAlert.user_id == user.id)
        .order_by(PriceAlert.created_at.desc())
    )
    alerts = list(result.scalars().all())
    return PriceAlertListResponse(
        items=[_serialize(a) for a in alerts],
        count=len(alerts),
    )


@router.post("", response_model=PriceAlertResponse, status_code=status.HTTP_201_CREATED)
async def create_price_alert(
    body: PriceAlertCreate,
    user: User = Depends(require_tier("pro")),
    db: AsyncSession = Depends(get_db),
) -> PriceAlertResponse:
    """Create a new price alert (max 20 per user)."""
    count = (
        await db.execute(
            select(func.count(PriceAlert.id)).where(PriceAlert.user_id == user.id)
        )
    ).scalar() or 0

    if count >= MAX_ALERTS_PER_USER:
        raise HTTPException(
            status_code=400,
            detail=f"Maximum of {MAX_ALERTS_PER_USER} price alerts reached.",
        )

    alert = PriceAlert(
        user_id=user.id,
        symbol=body.symbol.upper().strip(),
        direction=body.direction,
        threshold_price=body.threshold_price,
    )
    db.add(alert)
    await db.flush()
    await db.refresh(alert)
    return _serialize(alert)


@router.put("/{alert_id}", response_model=PriceAlertResponse)
async def update_price_alert(
    alert_id: int,
    body: PriceAlertUpdate,
    user: User = Depends(require_tier("pro")),
    db: AsyncSession = Depends(get_db),
) -> PriceAlertResponse:
    """Update threshold or toggle active status."""
    result = await db.execute(
        select(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == user.id)
    )
    alert = result.scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="Price alert not found.")

    if body.threshold_price is not None:
        alert.threshold_price = body.threshold_price
    if body.is_active is not None:
        alert.is_active = body.is_active

    await db.flush()
    await db.refresh(alert)
    return _serialize(alert)


@router.delete("/{alert_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_price_alert(
    alert_id: int,
    user: User = Depends(require_tier("pro")),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a price alert."""
    result = await db.execute(
        select(PriceAlert).where(PriceAlert.id == alert_id, PriceAlert.user_id == user.id)
    )
    alert = result.scalar_one_or_none()
    if alert is None:
        raise HTTPException(status_code=404, detail="Price alert not found.")

    await db.delete(alert)
    await db.flush()
