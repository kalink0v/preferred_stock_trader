"""
Background job: generate the daily pre-market report.

Runs Mon-Fri at 7:35 AM ET. Queries all data sources already present in the
database, builds a structured JSON payload and a markdown narrative, then
upserts to `pre_market_reports`. Discord and Twitter dispatch are delegated to
their respective services after the row is persisted.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import and_, func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from database import job_session_maker
from models.dividend import Dividend
from models.news_article import NewsArticle
from models.pre_market_report import PreMarketReport
from models.price import Price
from models.price_history import PriceHistory
from models.sec_filing_classification import SecFilingClassification
from models.security import Security
from services.fmp_service import FMPService, FMPServiceError

logger = logging.getLogger(__name__)

EASTERN_TZ = ZoneInfo("America/New_York")
_HIGH_IMPACT_LOOKBACK_HOURS = 24


@dataclass
class ReportJobResult:
    report_date: str = ""
    slug: str = ""
    upserted: bool = False
    ex_div_today_count: int = 0
    ex_div_tomorrow_count: int = 0
    earnings_today_count: int = 0
    earnings_tomorrow_count: int = 0
    unusual_volume_count: int = 0
    economic_events_count: int = 0
    news_high_count: int = 0
    sec_high_count: int = 0
    discord_posted: bool = False
    tweet_posted: bool = False
    errors: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Data source queries
# ---------------------------------------------------------------------------

async def _query_ex_div_for_date(session: AsyncSession, target_date: date) -> list[dict]:
    """Securities going ex-dividend on the given date."""
    result = await session.execute(
        select(
            Security.symbol,
            Security.company_name,
            Dividend.amount,
            Dividend.payment_date,
        )
        .join(Dividend, Dividend.security_id == Security.id)
        .where(Dividend.ex_date == target_date)
        .order_by(Security.symbol.asc())
    )
    rows = result.all()
    return [
        {
            "symbol": r.symbol,
            "name": r.company_name or r.symbol,
            "amount": float(r.amount) if r.amount else None,
            "payment_date": r.payment_date.isoformat() if r.payment_date else None,
        }
        for r in rows
    ]


async def _query_earnings_for_date(session: AsyncSession, target_date: date) -> list[dict]:
    """Companies reporting earnings on the given date (via next_report_date)."""
    result = await session.execute(
        select(
            Security.common_stock_symbol,
            func.min(Security.company_name).label("company_name"),
            func.count(Security.id).label("preferred_count"),
            func.max(Security.next_eps_estimated).label("eps_estimated"),
        )
        .where(
            Security.common_stock_symbol.isnot(None),
            Security.next_report_date == target_date,
        )
        .group_by(Security.common_stock_symbol)
        .order_by(Security.common_stock_symbol.asc())
    )
    rows = result.all()
    return [
        {
            "symbol": r.common_stock_symbol,
            "name": r.company_name or r.common_stock_symbol,
            "preferred_count": int(r.preferred_count),
            "eps_estimated": float(r.eps_estimated) if r.eps_estimated is not None else None,
            "timing": None,
        }
        for r in rows
    ]


def _normalize_earnings_timing(raw: str | None) -> str | None:
    """Map FMP's raw time code to a human-readable timing label."""
    if not raw:
        return None
    t = raw.lower().strip()
    if t in ("bmo", "before-market", "beforemarket", "before market", "pre-market", "premarket"):
        return "Pre-Market"
    if t in ("amc", "after-market", "aftermarket", "after market", "after-hours", "afterhours"):
        return "After-Hours"
    if t in ("dmh", "dmt", "during market hours", "during-market"):
        return "During Market"
    if t in ("--", "tba", "tbd", "unknown", ""):
        return None
    return raw


def _fetch_earnings_timing_map(today: date, tomorrow: date) -> dict[tuple[str, str], str]:
    """Fetch FMP earnings calendar for today/tomorrow → {(symbol, iso_date): timing}."""
    try:
        fmp = FMPService()
        rows = fmp.fetch_earnings_calendar(today.isoformat(), tomorrow.isoformat())
    except Exception as exc:
        logger.warning("Could not fetch earnings timing from FMP: %s", exc)
        return {}

    timing_map: dict[tuple[str, str], str] = {}
    for row in rows:
        if row.date is None:
            continue
        label = _normalize_earnings_timing(row.time)
        if not label:
            continue
        timing_map[(row.symbol.upper(), row.date.isoformat())] = label
    return timing_map


async def _query_unusual_volume_yesterday(session: AsyncSession, today: date) -> list[dict]:
    """
    Top 10 unusual-volume tickers from the most recent completed trading day.

    Ratio = latest daily volume / prices.avg_volume_10d. Applies minimum
    liquidity filters so tiny-float names don't dominate the list.
    """
    latest_date_result = await session.execute(
        select(func.max(PriceHistory.price_date))
        .where(PriceHistory.price_date < today)
    )
    latest_date = latest_date_result.scalar()
    if latest_date is None:
        return []

    result = await session.execute(
        select(
            Security.symbol,
            Security.company_name,
            PriceHistory.close,
            PriceHistory.volume,
            Price.avg_volume_10d,
            Price.change_pct,
        )
        .select_from(PriceHistory)
        .join(Security, Security.id == PriceHistory.security_id)
        .join(Price, Price.security_id == PriceHistory.security_id)
        .where(
            PriceHistory.price_date == latest_date,
            PriceHistory.volume.isnot(None),
            PriceHistory.volume > 5000,
            Price.avg_volume_10d.isnot(None),
            Price.avg_volume_10d > 1000,
        )
        .order_by((PriceHistory.volume / Price.avg_volume_10d).desc())
        .limit(10)
    )
    rows = result.all()
    return [
        {
            "symbol": r.symbol,
            "name": r.company_name or r.symbol,
            "close": float(r.close) if r.close is not None else None,
            "volume": int(r.volume) if r.volume is not None else 0,
            "avg_volume_10d": float(r.avg_volume_10d) if r.avg_volume_10d is not None else None,
            "ratio": (
                round(float(r.volume) / float(r.avg_volume_10d), 2)
                if r.avg_volume_10d and r.volume else None
            ),
            "change_pct": float(r.change_pct) if r.change_pct is not None else None,
            "price_date": latest_date.isoformat(),
        }
        for r in rows
    ]


async def _query_high_impact_news(session: AsyncSession, since: datetime) -> list[dict]:
    """High-impact news from the last 24 hours."""
    result = await session.execute(
        select(
            NewsArticle.id,
            NewsArticle.headline,
            NewsArticle.affected_preferred_tickers,
            NewsArticle.tagged_symbols,
            NewsArticle.impact_category,
            NewsArticle.classified_at,
        )
        .where(
            and_(
                NewsArticle.impact_level == "high",
                NewsArticle.classified_at >= since,
            )
        )
        .order_by(NewsArticle.classified_at.desc())
        .limit(20)
    )
    rows = result.all()
    return [
        {
            "id": r.id,
            "headline": r.headline,
            "affected_tickers": r.affected_preferred_tickers or [],
            "tagged_symbols": r.tagged_symbols or [],
            "category": r.impact_category,
        }
        for r in rows
    ]


async def _query_high_impact_sec(session: AsyncSession, since: datetime) -> list[dict]:
    """High-impact SEC filings from the last 24 hours."""
    result = await session.execute(
        select(
            SecFilingClassification.id,
            SecFilingClassification.symbol,
            SecFilingClassification.form_type,
            SecFilingClassification.impact_reason,
            SecFilingClassification.affected_preferred_tickers,
            SecFilingClassification.impact_category,
            SecFilingClassification.classified_at,
        )
        .where(
            and_(
                SecFilingClassification.impact_level == "high",
                SecFilingClassification.classified_at >= since,
            )
        )
        .order_by(SecFilingClassification.classified_at.desc())
        .limit(20)
    )
    rows = result.all()
    return [
        {
            "id": r.id,
            "symbol": r.symbol,
            "headline": r.impact_reason or f"{r.symbol} — {r.form_type}",
            "affected_tickers": r.affected_preferred_tickers or [],
            "form_type": r.form_type,
            "category": r.impact_category,
        }
        for r in rows
    ]


_US_COUNTRY_VALUES = {"US", "USA", "U.S.", "U.S.A.", "UNITED STATES", "UNITED STATES OF AMERICA"}


def _fetch_economic_events_today(today: date) -> list[dict]:
    """
    Fetch today's US-only, HIGH-impact economic events from FMP.

    Returns [] on any upstream error (graceful degradation).
    """
    try:
        fmp = FMPService()
        events = fmp.fetch_economic_calendar()
    except (FMPServiceError, Exception) as exc:
        logger.warning("Could not fetch economic calendar from FMP: %s", exc)
        return []

    result: list[dict] = []
    for ev in events:
        if ev.date is None:
            continue
        if isinstance(ev.date, datetime):
            ev_date = ev.date.astimezone(EASTERN_TZ).date() if ev.date.tzinfo else ev.date.date()
        else:
            ev_date = ev.date
        if ev_date != today:
            continue
        if (ev.impact or "").upper() != "HIGH":
            continue
        if (ev.country or "").upper() not in _US_COUNTRY_VALUES:
            continue

        time_str: str | None = None
        if isinstance(ev.date, datetime):
            local = ev.date.astimezone(EASTERN_TZ) if ev.date.tzinfo else ev.date
            time_str = local.strftime("%H:%M")

        result.append({
            "title": ev.event,
            "time": time_str,
            "impact": (ev.impact or "").lower(),
            "country": ev.country,
            "forecast": ev.estimate,
            "previous": ev.previous,
            "actual": ev.actual,
        })
    return result


# ---------------------------------------------------------------------------
# Markdown renderer
# ---------------------------------------------------------------------------

def _fmt_econ_value(value: float | None) -> str:
    """Render a numeric economic-event value compactly, or '—' if missing."""
    if value is None:
        return "—"
    abs_v = abs(value)
    if abs_v >= 1_000_000:
        return f"{value / 1_000_000:.2f}M"
    if abs_v >= 1_000:
        return f"{value / 1_000:.1f}K"
    if abs_v >= 10:
        return f"{value:.1f}"
    return f"{value:.2f}"


def _render_ex_div(lines: list[str], header: str, items: list[dict]) -> None:
    if not items:
        return
    lines.append(header)
    for item in items:
        amt = f"${item['amount']:.4f}" if item.get("amount") else "N/A"
        lines.append(f"- **{item['symbol']}** ({item['name']}) — {amt}")
    lines.append("")


def _render_earnings(lines: list[str], header: str, items: list[dict]) -> None:
    if not items:
        return
    lines.append(header)
    for item in items:
        timing = item.get("timing")
        timing_badge = f" _[{timing}]_" if timing else ""
        eps_est = item.get("eps_estimated")
        eps_str = f" — EPS est. ${eps_est:.2f}" if eps_est is not None else ""
        lines.append(f"- **{item['symbol']}** ({item['name']}){timing_badge}{eps_str}")
    lines.append("")


def _render_markdown(data: dict) -> str:
    """Build a markdown summary of the report payload."""
    report_date = data.get("report_date", "")
    lines: list[str] = [
        f"# Pre-Market Report — {report_date}",
        "",
    ]

    # Ex-div today / tomorrow
    _render_ex_div(lines, "## Going Ex-Dividend Today", data.get("ex_div_today", []))
    _render_ex_div(lines, "## Going Ex-Dividend Tomorrow", data.get("ex_div_tomorrow", []))

    # Earnings today / tomorrow
    _render_earnings(lines, "## Earnings Today", data.get("earnings_today", []))
    _render_earnings(lines, "## Earnings Tomorrow", data.get("earnings_tomorrow", []))

    # Yesterday's unusual volume
    uv = data.get("unusual_volume", [])
    if uv:
        price_date = uv[0].get("price_date") or "previous session"
        lines.append(f"## Unusual Volume — {price_date}")
        for item in uv:
            ratio = item.get("ratio")
            ratio_str = f"{ratio:.2f}x" if ratio is not None else "—"
            vol = item.get("volume") or 0
            close = item.get("close")
            close_str = f" @ ${close:.2f}" if close is not None else ""
            chg = item.get("change_pct")
            chg_str = ""
            if chg is not None:
                arrow = "▲" if chg >= 0 else "▼"
                chg_str = f" ({arrow} {abs(chg):.2f}%)"
            lines.append(
                f"- **{item['symbol']}**{close_str}{chg_str} — {vol:,} shares ({ratio_str} avg)"
            )
        lines.append("")

    # Economic events (US, HIGH impact only)
    eco = data.get("economic_events", [])
    if eco:
        lines.append("## US Economic Events — High Impact")
        for item in eco:
            time_label = item.get("time") or "TBD"
            forecast = _fmt_econ_value(item.get("forecast"))
            previous = _fmt_econ_value(item.get("previous"))
            actual = item.get("actual")
            actual_str = f" | Actual: {_fmt_econ_value(actual)}" if actual is not None else ""
            lines.append(
                f"- {time_label} ET — **{item['title']}** — "
                f"Forecast: {forecast} | Previous: {previous}{actual_str}"
            )
        lines.append("")

    # High-impact news + SEC — combined, only rendered when at least one item exists
    news = data.get("high_impact_news", [])
    sec = data.get("high_impact_sec", [])
    if news or sec:
        lines.append("## High-Impact News & SEC Filings (Last 24h)")
        for item in news[:10]:
            tickers = " ".join(f"${t}" for t in (item.get("affected_tickers") or [])[:5])
            ticker_str = f" — {tickers}" if tickers else ""
            lines.append(f"- {item['headline']}{ticker_str}")
        for item in sec[:10]:
            lines.append(
                f"- 📄 **{item['symbol']}** ({item.get('form_type', '')}) — {item['headline']}"
            )
        lines.append("")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Upsert helper
# ---------------------------------------------------------------------------

async def _upsert_report(
    session: AsyncSession,
    report_date: date,
    slug: str,
    report_data: dict,
    markdown_content: str,
) -> None:
    stmt = (
        pg_insert(PreMarketReport)
        .values(
            report_date=report_date,
            slug=slug,
            report_data=report_data,
            markdown_content=markdown_content,
            is_published=True,
        )
        .on_conflict_do_update(
            index_elements=["report_date"],
            set_={
                "report_data": report_data,
                "markdown_content": markdown_content,
                "is_published": True,
                "slug": slug,
            },
        )
    )
    await session.execute(stmt)


# ---------------------------------------------------------------------------
# Main job entry point
# ---------------------------------------------------------------------------

async def generate_pre_market_report() -> ReportJobResult:
    """
    Assemble the daily pre-market report and persist it to `pre_market_reports`.
    Gracefully degrades when any data source is unavailable — missing sections
    are omitted from the payload rather than aborting the whole job.
    """
    stats = ReportJobResult()
    now_et = datetime.now(EASTERN_TZ)
    today = now_et.date()
    tomorrow = today + timedelta(days=1)
    slug = today.isoformat()
    stats.report_date = slug
    stats.slug = slug

    since_24h = datetime.now(timezone.utc) - timedelta(hours=_HIGH_IMPACT_LOOKBACK_HOURS)

    async with job_session_maker() as session:
        # --- Ex-div today
        try:
            ex_div_today = await _query_ex_div_for_date(session, today)
            stats.ex_div_today_count = len(ex_div_today)
        except Exception as exc:
            logger.exception("Error querying ex-div today: %s", exc)
            ex_div_today = []
            stats.errors.append(f"ex_div_today: {exc}")

        # --- Ex-div tomorrow
        try:
            ex_div_tomorrow = await _query_ex_div_for_date(session, tomorrow)
            stats.ex_div_tomorrow_count = len(ex_div_tomorrow)
        except Exception as exc:
            logger.exception("Error querying ex-div tomorrow: %s", exc)
            ex_div_tomorrow = []
            stats.errors.append(f"ex_div_tomorrow: {exc}")

        # --- Earnings today
        try:
            earnings_today = await _query_earnings_for_date(session, today)
            stats.earnings_today_count = len(earnings_today)
        except Exception as exc:
            logger.exception("Error querying earnings today: %s", exc)
            earnings_today = []
            stats.errors.append(f"earnings_today: {exc}")

        # --- Earnings tomorrow
        try:
            earnings_tomorrow = await _query_earnings_for_date(session, tomorrow)
            stats.earnings_tomorrow_count = len(earnings_tomorrow)
        except Exception as exc:
            logger.exception("Error querying earnings tomorrow: %s", exc)
            earnings_tomorrow = []
            stats.errors.append(f"earnings_tomorrow: {exc}")

        # --- Unusual volume (most recent completed trading day)
        try:
            unusual_volume = await _query_unusual_volume_yesterday(session, today)
            stats.unusual_volume_count = len(unusual_volume)
        except Exception as exc:
            logger.exception("Error querying unusual volume: %s", exc)
            unusual_volume = []
            stats.errors.append(f"unusual_volume: {exc}")

        # --- High-impact news/SEC
        try:
            high_news = await _query_high_impact_news(session, since_24h)
            stats.news_high_count = len(high_news)
        except Exception as exc:
            logger.exception("Error querying high-impact news: %s", exc)
            high_news = []
            stats.errors.append(f"news: {exc}")

        try:
            high_sec = await _query_high_impact_sec(session, since_24h)
            stats.sec_high_count = len(high_sec)
        except Exception as exc:
            logger.exception("Error querying high-impact SEC: %s", exc)
            high_sec = []
            stats.errors.append(f"sec: {exc}")

    # --- Earnings timing overlay (FMP — outside DB session)
    try:
        timing_map = _fetch_earnings_timing_map(today, tomorrow)
        for item in earnings_today:
            item["timing"] = timing_map.get((item["symbol"].upper(), today.isoformat()))
        for item in earnings_tomorrow:
            item["timing"] = timing_map.get((item["symbol"].upper(), tomorrow.isoformat()))
    except Exception as exc:
        logger.warning("Earnings timing overlay failed (non-fatal): %s", exc)
        stats.errors.append(f"earnings_timing: {exc}")

    # --- Economic events (FMP)
    try:
        economic_events = _fetch_economic_events_today(today)
        stats.economic_events_count = len(economic_events)
    except Exception as exc:
        logger.exception("Error fetching economic events: %s", exc)
        economic_events = []
        stats.errors.append(f"economic_events: {exc}")

    # --- Build payload
    report_data: dict[str, Any] = {
        "report_date": slug,
        "ex_div_today": ex_div_today,
        "ex_div_tomorrow": ex_div_tomorrow,
        "earnings_today": earnings_today,
        "earnings_tomorrow": earnings_tomorrow,
        "unusual_volume": unusual_volume,
        "economic_events": economic_events,
        "high_impact_news": high_news,
        "high_impact_sec": high_sec,
    }

    markdown_content = _render_markdown(report_data)

    # --- Upsert
    async with job_session_maker() as session:
        try:
            await _upsert_report(session, today, slug, report_data, markdown_content)
            await session.commit()
            stats.upserted = True
            logger.info(
                "Pre-market report upserted for %s: ex_div=%d/%d earnings=%d/%d "
                "uv=%d news=%d sec=%d eco=%d",
                slug,
                stats.ex_div_today_count, stats.ex_div_tomorrow_count,
                stats.earnings_today_count, stats.earnings_tomorrow_count,
                stats.unusual_volume_count,
                stats.news_high_count, stats.sec_high_count, stats.economic_events_count,
            )
        except Exception as exc:
            logger.exception("Failed to upsert pre-market report for %s: %s", slug, exc)
            stats.errors.append(f"upsert: {exc}")
            return stats

    # --- Discord dispatch (no-op until Phase 3)
    try:
        from services.discord_service import discord_service  # type: ignore[import]
        if discord_service.is_configured:
            await discord_service.post_report_embed(report_data)
            stats.discord_posted = True
    except ImportError:
        logger.debug("DiscordService not yet available (Phase 3); skipping Discord post.")
    except Exception as exc:
        logger.warning("Discord post failed (non-fatal): %s", exc)
        stats.errors.append(f"discord: {exc}")

    # --- Twitter dispatch: posts the marketing-forward Pre-Market thread
    # (hook + up to 4 content tweets + soft CTA) when credentials are set.
    try:
        from services.twitter_service import twitter_service  # type: ignore[import]
        if hasattr(twitter_service, "post_morning_report_tweet") and twitter_service.is_configured:
            root_id = await twitter_service.post_morning_report_tweet(report_data)
            if root_id:
                stats.tweet_posted = True
                logger.info("Twitter Pre-Market thread posted (root id=%s)", root_id)
            else:
                logger.info(
                    "Twitter Pre-Market thread skipped (no content or post failed)."
                )
    except Exception as exc:
        logger.warning("Twitter report thread failed (non-fatal): %s", exc)
        stats.errors.append(f"twitter: {exc}")

    return stats
