from __future__ import annotations

from datetime import datetime, timedelta, timezone
import logging

try:
    import sentry_sdk  # type: ignore
except ImportError:  # pragma: no cover
    sentry_sdk = None

from services.alert_sender import send_alert
from services.data_freshness import FreshnessCheck, FreshnessReport, check_data_freshness

logger = logging.getLogger(__name__)

_ALERT_COOLDOWN = timedelta(minutes=30)
_last_alert_times: dict[str, datetime] = {}


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _is_alert_eligible(source: str, now: datetime) -> bool:
    last_sent = _last_alert_times.get(source)
    if last_sent is None:
        return True
    return (now - last_sent) > _ALERT_COOLDOWN


def _format_source_line(check: FreshnessCheck) -> str:
    last_updated = check.last_updated.isoformat() if check.last_updated else "unknown"
    return f"- {check.source}: last_updated={last_updated}, threshold={check.threshold_description}"


async def run_freshness_monitor() -> FreshnessReport:
    report = await check_data_freshness()
    stale_checks = [check for check in report.checks if not check.is_fresh]

    for check in stale_checks:
        logger.warning(
            "STALE DATA: %s — last updated %s, threshold: %s",
            check.source,
            check.last_updated.isoformat() if check.last_updated else "unknown",
            check.threshold_description,
        )

    if not stale_checks:
        logger.debug("All data sources are fresh.")
        return report

    now = _utcnow()
    alertable = [check for check in stale_checks if _is_alert_eligible(check.source, now)]

    if not alertable:
        logger.debug("Stale data detected, but alerts suppressed by cooldown window.")
        return report

    message = "\n".join(_format_source_line(check) for check in alertable)
    await send_alert("⚠ Stale Data Alert", message, level="warning")

    stale_sources = ", ".join(check.source for check in alertable)
    if sentry_sdk is not None:
        try:
            sentry_sdk.capture_message(f"Stale data detected: {stale_sources}", level="warning")
        except Exception:
            logger.debug("Failed to capture stale data warning in Sentry.", exc_info=True)

    for check in alertable:
        _last_alert_times[check.source] = now

    return report
