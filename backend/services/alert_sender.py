from __future__ import annotations

import logging

import httpx

from config import settings

logger = logging.getLogger(__name__)

_WEBHOOK_TIMEOUT_SECONDS = 10.0


async def send_alert(title: str, message: str, *, level: str = "warning") -> None:
    combined = f"{title}\n{message}"
    webhook_url = (settings.alert_webhook_url or "").strip()

    if not webhook_url:
        if level == "error":
            logger.error("%s", combined)
        else:
            logger.warning("%s", combined)
        return

    payload = {
        "text": combined,
        "username": "PST Monitor",
        "content": combined,
    }

    try:
        async with httpx.AsyncClient(timeout=_WEBHOOK_TIMEOUT_SECONDS) as client:
            response = await client.post(webhook_url, json=payload)
            response.raise_for_status()
        logger.debug("Alert sent to webhook.")
    except Exception:
        logger.exception("Failed to send alert webhook.")
