"""
Yield calculator API router.

Milestone 28: interactive yield calculator with live metrics and projected cash
flow table.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user, require_tier
from calculations.yield_calculator import (
    YieldCalculatorCashFlow,
    YieldCalculatorInput,
    calculate_yield_metrics,
)
from database import get_db
from models.benchmark_rate import BenchmarkRate
from models.user import User

router = APIRouter(prefix="/api/yield-calculator", tags=["yield-calculator"])


class YieldCalculatorRequest(BaseModel):
    last_price: float = Field(..., gt=0)
    par: float | None = Field(None, gt=0)
    coupon: float | None = Field(default=None, ge=0)
    annual_amount: float | None = Field(default=None, ge=0)
    frequency: int | None = Field(None, gt=0)
    distribution_dates: str | None = Field(default=None, max_length=50)
    call_date: date | None = None
    maturity_date: date | None = None
    next_ex_date: date | None = None
    fi_type: str | None = Field(default=None, max_length=50)
    rate_type: str | None = Field(default=None, max_length=50)
    benchmark_type: str | None = Field(default=None, max_length=50)
    benchmark_rate: float | None = Field(default=None, ge=0)
    fixed_rate: float | None = Field(default=None, ge=0)
    arrc_value: float | None = Field(default=None, ge=0)
    min_rate: float | None = Field(default=None, ge=0)
    max_rate: float | None = Field(default=None, ge=0)
    is_pro_rata: bool = False
    day_count_convention: str | None = Field(default=None, max_length=50)


class YieldCalculatorCashFlowResponse(BaseModel):
    date: date
    amount: float
    type: str
    running_total: float

    @classmethod
    def from_calc(cls, row: YieldCalculatorCashFlow) -> "YieldCalculatorCashFlowResponse":
        return cls(
            date=row.date,
            amount=row.amount,
            type=row.type,
            running_total=row.running_total,
        )


class YieldCalculatorResponse(BaseModel):
    resolved_benchmark_rate: float | None = None
    effective_rate: float | None = None
    current_annual_amount: float | None = None
    cy: float | None = None
    cy_fixed: float | None = None
    cy_float: float | None = None
    accumulated_dividend: float | None = None
    last_stripped: float | None = None
    par_stripped_pct: float | None = None
    cy_stripped: float | None = None
    dividends_until_call: float | None = None
    years_until_call: float | None = None
    ytc_simple: float | None = None
    ytc_xirr: float | None = None
    ytm_simple: float | None = None
    ytm_xirr: float | None = None
    dividends_until_maturity: float | None = None
    years_until_maturity: float | None = None
    dividends_until_30: float | None = None
    yt30: float | None = None
    ytw: float | None = None
    cash_flow_horizon: str | None = None
    cash_flow_end_date: date | None = None
    total_cash_flows: float | None = None
    net_return_pct: float | None = None
    cash_flows: list[YieldCalculatorCashFlowResponse]


async def _fetch_latest_benchmark_rates(db: AsyncSession) -> dict[str, float]:
    result = await db.execute(
        select(BenchmarkRate).order_by(BenchmarkRate.rate_date.desc())
    )
    latest: dict[str, float] = {}
    for row in result.scalars().all():
        if row.benchmark_type not in latest:
            latest[row.benchmark_type] = float(row.rate_value)
    return latest


@router.post("/calculate", response_model=YieldCalculatorResponse)
async def calculate_yield(
    body: YieldCalculatorRequest,
    db: AsyncSession = Depends(get_db),
    _current_user: User = Depends(require_tier("pro")),
) -> YieldCalculatorResponse:
    latest_benchmarks = await _fetch_latest_benchmark_rates(db)
    calc = calculate_yield_metrics(
        YieldCalculatorInput(**body.model_dump()),
        benchmark_lookup=latest_benchmarks.get,
    )
    return YieldCalculatorResponse(
        resolved_benchmark_rate=calc.resolved_benchmark_rate,
        effective_rate=calc.effective_rate,
        current_annual_amount=calc.current_annual_amount,
        cy=calc.cy,
        cy_fixed=calc.cy_fixed,
        cy_float=calc.cy_float,
        accumulated_dividend=calc.accumulated_dividend,
        last_stripped=calc.last_stripped,
        par_stripped_pct=calc.par_stripped_pct,
        cy_stripped=calc.cy_stripped,
        dividends_until_call=calc.dividends_until_call,
        years_until_call=calc.years_until_call,
        ytc_simple=calc.ytc_simple,
        ytc_xirr=calc.ytc_xirr,
        ytm_simple=calc.ytm_simple,
        ytm_xirr=calc.ytm_xirr,
        dividends_until_maturity=calc.dividends_until_maturity,
        years_until_maturity=calc.years_until_maturity,
        dividends_until_30=calc.dividends_until_30,
        yt30=calc.yt30,
        ytw=calc.ytw,
        cash_flow_horizon=calc.cash_flow_horizon,
        cash_flow_end_date=calc.cash_flow_end_date,
        total_cash_flows=calc.total_cash_flows,
        net_return_pct=calc.net_return_pct,
        cash_flows=[
            YieldCalculatorCashFlowResponse.from_calc(flow)
            for flow in calc.cash_flows
        ],
    )
