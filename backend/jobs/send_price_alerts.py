"""
Background job: send price threshold alert emails.

Runs every 5 minutes at :02 offset during market hours. Checks active price
alerts against the latest prices, applies a 24-hour cooldown per alert, and
sends notifications via email_service.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import job_session_maker
from models.email_log import EmailLog
from models.price import Price
from models.price_alert import PriceAlert
from models.security import Security
from models.user import User
from services.email_service import EmailMessage, email_service
from services.email_templates import render as render_email

logger = logging.getLogger(__name__)

COOLDOWN_HOURS = 24


@dataclass
class PriceAlertJobResult:
    alerts_checked: int = 0
    alerts_triggered: int = 0
    emails_sent: int = 0
    emails_failed: int = 0
    skipped_cooldown: int = 0
    skipped_no_price: int = 0


async def send_price_alerts() -> PriceAlertJobResult:
    """Main job entry point: check price alerts and send emails."""
    stats = PriceAlertJobResult()
    now = datetime.now(timezone.utc)
    cooldown_cutoff = now - timedelta(hours=COOLDOWN_HOURS)

    async with job_session_maker() as session:
        active_alerts = await _get_active_alerts(session)
        stats.alerts_checked = len(active_alerts)

        if not active_alerts:
            return stats

        for alert, user, symbol, current_price in active_alerts:
            if current_price is None:
                stats.skipped_no_price += 1
                continue

            if alert.last_triggered_at is not None:
                last = alert.last_triggered_at
                if last.tzinfo is None:
                    last = last.replace(tzinfo=timezone.utc)
                if last > cooldown_cutoff:
                    stats.skipped_cooldown += 1
                    continue

            threshold = float(alert.threshold_price)
            price_val = float(current_price)

            triggered = False
            if alert.direction == "above" and price_val >= threshold:
                triggered = True
            elif alert.direction == "below" and price_val <= threshold:
                triggered = True

            if not triggered:
                continue

            stats.alerts_triggered += 1
            subject = f"Price Alert: {symbol} is {'above' if alert.direction == 'above' else 'below'} ${threshold:.2f}"

            try:
                html, text = render_email("price_alert.html", {
                    "subject": subject,
                    "symbol": symbol,
                    "direction": alert.direction,
                    "threshold_price": threshold,
                    "current_price": price_val,
                    "unsubscribe_url": _unsubscribe_url(user),
                })
                msg = EmailMessage(
                    to=user.email,
                    subject=subject,
                    html=html,
                    text=text,
                    tags=["price_alert"],
                    unsubscribe_url=_unsubscribe_url(user),
                )
                provider_id = await email_service.send(msg)

                alert.last_triggered_at = now
                session.add(EmailLog(
                    user_id=user.id,
                    email_type="price_alert",
                    event_id=f"price_alert_{alert.id}",
                    subject=subject,
                    provider_message_id=provider_id,
                    status="sent",
                ))
                stats.emails_sent += 1
            except Exception:
                logger.exception(
                    "Failed to send price alert email user=%s alert=%s symbol=%s",
                    user.id, alert.id, symbol,
                )
                session.add(EmailLog(
                    user_id=user.id,
                    email_type="price_alert",
                    event_id=f"price_alert_{alert.id}",
                    subject=subject,
                    status="failed",
                    error_message="Send exception (see logs)",
                ))
                stats.emails_failed += 1

        await session.commit()

    return stats


async def _get_active_alerts(
    session: AsyncSession,
) -> list[tuple[PriceAlert, User, str, float | None]]:
    """Return active alerts joined with their user and latest price."""
    result = await session.execute(
        select(PriceAlert, User, Security.symbol, Price.last)
        .join(User, PriceAlert.user_id == User.id)
        .join(Security, Security.symbol == PriceAlert.symbol)
        .outerjoin(Price, Price.security_id == Security.id)
        .where(
            and_(
                PriceAlert.is_active.is_(True),
                User.subscription_tier == "pro",
                User.notify_price_enabled.is_(True),
            )
        )
    )
    return [(row[0], row[1], row[2], row[3]) for row in result.all()]


def _unsubscribe_url(user: User) -> str:
    from config import settings
    return f"{settings.app_url.rstrip('/')}/api/auth/unsubscribe?token={user.unsubscribe_token}&type=price"
