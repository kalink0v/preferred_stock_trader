"""
Background job: send news and SEC filing alert emails.

Runs every 5 minutes (offset :05). For each recently-classified event with
impact_level in ('high', 'medium'), finds Pro users with matching notification
preferences, deduplicates against email_logs, enforces a daily cap, and sends
via the email_service.

Category matching uses each row's stored ``impact_category`` against the user's
``notify_*_categories`` list (empty/null means all categories at the selected
impact levels). Only high- and medium-impact classified rows are loaded here;
low-impact events never generate emails from this job.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import job_session_maker
from models.email_log import EmailLog
from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from models.user import User
from services.email_service import EmailMessage, email_service
from services.email_templates import render as render_email

logger = logging.getLogger(__name__)

DAILY_EMAIL_CAP = 20
LOOKBACK_MINUTES = 10


@dataclass
class AlertJobResult:
    news_events: int = 0
    sec_events: int = 0
    emails_sent: int = 0
    emails_skipped_dedup: int = 0
    emails_skipped_cap: int = 0
    emails_failed: int = 0


async def _get_recent_news(session: AsyncSession, since: datetime) -> list[NewsArticle]:
    result = await session.execute(
        select(NewsArticle)
        .where(
            and_(
                NewsArticle.classified_at >= since,
                NewsArticle.impact_level.in_(["high", "medium"]),
            )
        )
        .order_by(NewsArticle.classified_at.asc())
    )
    return list(result.scalars().all())


async def _get_recent_sec(session: AsyncSession, since: datetime) -> list[SecFilingClassification]:
    result = await session.execute(
        select(SecFilingClassification)
        .where(
            and_(
                SecFilingClassification.classified_at >= since,
                SecFilingClassification.impact_level.in_(["high", "medium"]),
            )
        )
        .order_by(SecFilingClassification.classified_at.asc())
    )
    return list(result.scalars().all())


async def _get_eligible_news_users(session: AsyncSession, impact_level: str, category: str | None) -> list[User]:
    """Find Pro users whose news notification prefs match this event."""
    conditions = [
        User.subscription_tier == "pro",
        User.notify_news_enabled.is_(True),
    ]
    if impact_level == "high":
        conditions.append(User.notify_news_impact_high.is_(True))
    elif impact_level == "medium":
        conditions.append(User.notify_news_impact_medium.is_(True))

    result = await session.execute(select(User).where(and_(*conditions)))
    users = list(result.scalars().all())

    if category:
        filtered = []
        for u in users:
            if u.notify_news_categories is None or len(u.notify_news_categories) == 0:
                filtered.append(u)
            elif category in u.notify_news_categories:
                filtered.append(u)
        return filtered

    return users


async def _get_eligible_sec_users(session: AsyncSession, impact_level: str, category: str | None) -> list[User]:
    """Find Pro users whose SEC notification prefs match this event."""
    conditions = [
        User.subscription_tier == "pro",
        User.notify_sec_enabled.is_(True),
    ]
    if impact_level == "high":
        conditions.append(User.notify_sec_impact_high.is_(True))
    elif impact_level == "medium":
        conditions.append(User.notify_sec_impact_medium.is_(True))

    result = await session.execute(select(User).where(and_(*conditions)))
    users = list(result.scalars().all())

    if category:
        filtered = []
        for u in users:
            if u.notify_sec_categories is None or len(u.notify_sec_categories) == 0:
                filtered.append(u)
            elif category in u.notify_sec_categories:
                filtered.append(u)
        return filtered

    return users


async def _already_sent(session: AsyncSession, user_id: int, email_type: str, event_id: str) -> bool:
    result = await session.execute(
        select(func.count(EmailLog.id)).where(
            and_(
                EmailLog.user_id == user_id,
                EmailLog.email_type == email_type,
                EmailLog.event_id == event_id,
            )
        )
    )
    return (result.scalar() or 0) > 0


async def _user_daily_count(session: AsyncSession, user_id: int) -> int:
    today_start = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    result = await session.execute(
        select(func.count(EmailLog.id)).where(
            and_(
                EmailLog.user_id == user_id,
                EmailLog.email_type.in_(["news_alert", "sec_alert", "price_alert"]),
                EmailLog.created_at >= today_start,
                EmailLog.status == "sent",
            )
        )
    )
    return result.scalar() or 0


async def send_alert_emails() -> AlertJobResult:
    """Main job entry point: match classified events to user prefs and send emails."""
    stats = AlertJobResult()
    since = datetime.now(timezone.utc) - timedelta(minutes=LOOKBACK_MINUTES)

    async with job_session_maker() as session:
        news_events = await _get_recent_news(session, since)
        sec_events = await _get_recent_sec(session, since)
        stats.news_events = len(news_events)
        stats.sec_events = len(sec_events)

        if not news_events and not sec_events:
            return stats

        daily_counts: dict[int, int] = {}

        for article in news_events:
            event_id = f"news_{article.id}"
            users = await _get_eligible_news_users(
                session, article.impact_level, article.impact_category
            )
            for user in users:
                if await _already_sent(session, user.id, "news_alert", event_id):
                    stats.emails_skipped_dedup += 1
                    continue

                if user.id not in daily_counts:
                    daily_counts[user.id] = await _user_daily_count(session, user.id)
                if daily_counts[user.id] >= DAILY_EMAIL_CAP:
                    stats.emails_skipped_cap += 1
                    continue

                subject = f"News Alert: {article.headline[:80]}"
                try:
                    html, text = render_email("news_alert.html", {
                        "subject": subject,
                        "impact_level": article.impact_level,
                        "headline": article.headline,
                        "impact_category": article.impact_category,
                        "impact_reason": article.impact_reason,
                        "ai_summary": article.ai_summary,
                        "expected_price_move": article.expected_price_move,
                        "trader_action": article.trader_action,
                        "affected_tickers": article.affected_preferred_tickers,
                        "article_url": article.source_url,
                        "detail_url": f"{settings.app_url.rstrip('/')}/news/{article.id}",
                        "unsubscribe_url": _unsubscribe_url(user, "news"),
                    })
                    msg = EmailMessage(
                        to=user.email,
                        subject=subject,
                        html=html,
                        text=text,
                        tags=["news_alert"],
                        unsubscribe_url=_unsubscribe_url(user, "news"),
                    )
                    provider_id = await email_service.send(msg)
                    session.add(EmailLog(
                        user_id=user.id,
                        email_type="news_alert",
                        event_id=event_id,
                        subject=subject,
                        provider_message_id=provider_id,
                        status="sent",
                    ))
                    daily_counts[user.id] = daily_counts.get(user.id, 0) + 1
                    stats.emails_sent += 1
                except Exception:
                    logger.exception("Failed to send news alert to user %s for event %s", user.id, event_id)
                    session.add(EmailLog(
                        user_id=user.id,
                        email_type="news_alert",
                        event_id=event_id,
                        subject=subject,
                        status="failed",
                        error_message="Send exception (see logs)",
                    ))
                    stats.emails_failed += 1

        for filing in sec_events:
            event_id = f"sec_{filing.id}"
            users = await _get_eligible_sec_users(
                session, filing.impact_level, filing.impact_category
            )
            for user in users:
                if await _already_sent(session, user.id, "sec_alert", event_id):
                    stats.emails_skipped_dedup += 1
                    continue

                if user.id not in daily_counts:
                    daily_counts[user.id] = await _user_daily_count(session, user.id)
                if daily_counts[user.id] >= DAILY_EMAIL_CAP:
                    stats.emails_skipped_cap += 1
                    continue

                subject = f"SEC Alert: {filing.form_type or 'Filing'} — {filing.symbol}"
                try:
                    html, text = render_email("sec_alert.html", {
                        "subject": subject,
                        "impact_level": filing.impact_level,
                        "filing_type": filing.form_type or "Filing",
                        "company_name": filing.symbol,
                        "impact_category": filing.impact_category,
                        "impact_reason": filing.impact_reason,
                        "ai_summary": filing.ai_summary,
                        "expected_price_move": filing.expected_price_move,
                        "trader_action": filing.trader_action,
                        "affected_tickers": filing.affected_preferred_tickers,
                        "filing_url": filing.filing_url,
                        "detail_url": f"{settings.app_url.rstrip('/')}/sec/{filing.id}",
                        "unsubscribe_url": _unsubscribe_url(user, "sec"),
                    })
                    msg = EmailMessage(
                        to=user.email,
                        subject=subject,
                        html=html,
                        text=text,
                        tags=["sec_alert"],
                        unsubscribe_url=_unsubscribe_url(user, "sec"),
                    )
                    provider_id = await email_service.send(msg)
                    session.add(EmailLog(
                        user_id=user.id,
                        email_type="sec_alert",
                        event_id=event_id,
                        subject=subject,
                        provider_message_id=provider_id,
                        status="sent",
                    ))
                    daily_counts[user.id] = daily_counts.get(user.id, 0) + 1
                    stats.emails_sent += 1
                except Exception:
                    logger.exception("Failed to send SEC alert to user %s for event %s", user.id, event_id)
                    session.add(EmailLog(
                        user_id=user.id,
                        email_type="sec_alert",
                        event_id=event_id,
                        subject=subject,
                        status="failed",
                        error_message="Send exception (see logs)",
                    ))
                    stats.emails_failed += 1

        await session.commit()

    return stats


def _unsubscribe_url(user: User, alert_type: str) -> str:
    return f"{settings.app_url.rstrip('/')}/api/auth/unsubscribe?token={user.unsubscribe_token}&type={alert_type}"
