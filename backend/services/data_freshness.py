from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select

from database import job_session_maker
from models.benchmark_rate import BenchmarkRate
from models.etf_holding import EtfHolding
from models.news_article import NewsArticle
from models.price import Price

EASTERN_TZ = ZoneInfo("America/New_York")
MARKET_OPEN = time(hour=9, minute=30)
MARKET_CLOSE = time(hour=16, minute=0)


@dataclass
class FreshnessCheck:
    source: str
    is_fresh: bool
    last_updated: datetime | None
    threshold_description: str
    staleness_seconds: int | None
    details: str


@dataclass
class FreshnessReport:
    checked_at: datetime
    is_market_hours: bool
    checks: list[FreshnessCheck]

    @property
    def overall_status(self) -> str:
        stale_count = sum(1 for check in self.checks if not check.is_fresh)
        if stale_count == 0:
            return "healthy"
        if stale_count <= 2:
            return "degraded"
        return "unhealthy"


def _business_days_ago(reference_date: date, n: int) -> date:
    """Return the date that is n business days before reference_date."""
    if n <= 0:
        return reference_date
    current = reference_date
    seen = 0
    while seen < n:
        current -= timedelta(days=1)
        if current.weekday() < 5:
            seen += 1
    return current


def _is_market_hours(now_et: datetime) -> bool:
    if now_et.weekday() >= 5:
        return False
    local_time = now_et.time()
    return MARKET_OPEN <= local_time <= MARKET_CLOSE


def _normalize_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _date_to_utc_datetime(value: date | None) -> datetime | None:
    if value is None:
        return None
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _staleness_seconds(last_updated: datetime | None, threshold: datetime) -> int | None:
    if last_updated is None:
        return None
    if last_updated >= threshold:
        return None
    return int((threshold - last_updated).total_seconds())


async def check_data_freshness(
    *,
    _checked_at: datetime | None = None,
    _session_maker=job_session_maker,
) -> FreshnessReport:
    """Run all freshness checks and return a report."""
    checked_at = _checked_at or datetime.now(timezone.utc)
    now_et = checked_at.astimezone(EASTERN_TZ)
    is_market_hours = _is_market_hours(now_et)

    async with _session_maker() as session:
        last_price_at = _normalize_datetime(
            (
                await session.execute(
                    select(func.max(Price.fetched_at))
                )
            ).scalar_one_or_none()
        )
        last_sofr_date = (
            await session.execute(
                select(func.max(BenchmarkRate.rate_date)).where(BenchmarkRate.benchmark_type == "SOFR")
            )
        ).scalar_one_or_none()
        ishares_snapshot = (
            await session.execute(
                select(func.max(EtfHolding.snapshot_date)).where(EtfHolding.source == "ishares")
            )
        ).scalar_one_or_none()
        invesco_snapshot = (
            await session.execute(
                select(func.max(EtfHolding.snapshot_date)).where(EtfHolding.source == "invesco")
            )
        ).scalar_one_or_none()
        first_trust_snapshot = (
            await session.execute(
                select(func.max(EtfHolding.snapshot_date)).where(EtfHolding.source == "first_trust")
            )
        ).scalar_one_or_none()
        last_news_at = _normalize_datetime(
            (
                await session.execute(
                    select(func.max(NewsArticle.fetched_at))
                )
            ).scalar_one_or_none()
        )

    checks: list[FreshnessCheck] = []

    price_threshold = checked_at - timedelta(minutes=30)
    if not is_market_hours:
        checks.append(
            FreshnessCheck(
                source="prices",
                is_fresh=True,
                last_updated=last_price_at,
                threshold_description="30 min during market hours",
                staleness_seconds=None,
                details="Outside market hours; price freshness check skipped.",
            )
        )
    else:
        price_is_fresh = last_price_at is not None and last_price_at >= price_threshold
        checks.append(
            FreshnessCheck(
                source="prices",
                is_fresh=price_is_fresh,
                last_updated=last_price_at,
                threshold_description="30 min during market hours",
                staleness_seconds=None if price_is_fresh else _staleness_seconds(last_price_at, price_threshold),
                details=(
                    "Latest prices are within the 30-minute market-hours threshold."
                    if price_is_fresh
                    else "Latest prices are stale during market hours."
                ),
            )
        )

    benchmark_threshold_date = _business_days_ago(now_et.date(), 2)
    last_sofr_at = _date_to_utc_datetime(last_sofr_date)
    benchmark_threshold_dt = _date_to_utc_datetime(benchmark_threshold_date) or checked_at
    benchmark_is_fresh = last_sofr_date is not None and last_sofr_date >= benchmark_threshold_date
    checks.append(
        FreshnessCheck(
            source="benchmark_rates",
            is_fresh=benchmark_is_fresh,
            last_updated=last_sofr_at,
            threshold_description="Within 2 business days",
            staleness_seconds=(
                None if benchmark_is_fresh else _staleness_seconds(last_sofr_at, benchmark_threshold_dt)
            ),
            details=(
                "SOFR benchmark data is within the 2-business-day threshold."
                if benchmark_is_fresh
                else "SOFR benchmark data is stale."
            ),
        )
    )

    etf_threshold_date = _business_days_ago(now_et.date(), 2)
    etf_threshold_dt = _date_to_utc_datetime(etf_threshold_date) or checked_at
    for source_name, snapshot in (
        ("etf_holdings_ishares", ishares_snapshot),
        ("etf_holdings_invesco", invesco_snapshot),
        ("etf_holdings_first_trust", first_trust_snapshot),
    ):
        last_snapshot_at = _date_to_utc_datetime(snapshot)
        is_fresh = snapshot is not None and snapshot >= etf_threshold_date
        checks.append(
            FreshnessCheck(
                source=source_name,
                is_fresh=is_fresh,
                last_updated=last_snapshot_at,
                threshold_description="Within 2 business days",
                staleness_seconds=(
                    None if is_fresh else _staleness_seconds(last_snapshot_at, etf_threshold_dt)
                ),
                details=(
                    f"{source_name} holdings are within the 2-business-day threshold."
                    if is_fresh
                    else f"{source_name} holdings are stale."
                ),
            )
        )

    news_threshold = checked_at - timedelta(minutes=60)
    news_is_fresh = last_news_at is not None and last_news_at >= news_threshold
    checks.append(
        FreshnessCheck(
            source="news",
            is_fresh=news_is_fresh,
            last_updated=last_news_at,
            threshold_description="60 min (24/7)",
            staleness_seconds=None if news_is_fresh else _staleness_seconds(last_news_at, news_threshold),
            details=(
                "News ingestion is within the 60-minute threshold."
                if news_is_fresh
                else "News ingestion is stale."
            ),
        )
    )

    return FreshnessReport(
        checked_at=checked_at,
        is_market_hours=is_market_hours,
        checks=checks,
    )
