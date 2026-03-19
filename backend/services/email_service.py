"""
Provider-abstracted email sending service.

When RESEND_API_KEY is absent, emails are logged but not delivered
(same graceful-degradation pattern as Stripe billing).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from config import settings

logger = logging.getLogger(__name__)


@dataclass
class EmailMessage:
    """Single email payload for send / send_batch."""

    to: str
    subject: str
    html: str
    text: str | None = None
    tags: list[str] = field(default_factory=list)
    unsubscribe_url: str | None = None
    headers: dict[str, str] = field(default_factory=dict)


class EmailService:
    """Thin wrapper around the configured email provider."""

    def __init__(self) -> None:
        self._api_key = (settings.resend_api_key or "").strip() or None
        self._from_address = settings.email_from_address
        self._from_name = settings.email_from_name

        if self._api_key:
            import resend as _resend_mod

            _resend_mod.api_key = self._api_key
            self._resend = _resend_mod
            logger.info("EmailService initialised with Resend provider.")
        else:
            self._resend = None
            logger.info("EmailService running in log-only mode (RESEND_API_KEY not set).")

    @property
    def is_live(self) -> bool:
        return self._resend is not None

    async def send(self, message: EmailMessage) -> str | None:
        """Send a single email. Returns the provider message ID or None in log-only mode."""
        headers = dict(message.headers)
        if message.unsubscribe_url:
            headers["List-Unsubscribe"] = f"<{message.unsubscribe_url}>"
            headers["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

        if not self.is_live:
            logger.info(
                "EMAIL [log-only] to=%s subject=%r tags=%s",
                message.to,
                message.subject,
                message.tags,
            )
            return None

        try:
            params: dict = {
                "from": f"{self._from_name} <{self._from_address}>",
                "to": [message.to],
                "subject": message.subject,
                "html": message.html,
            }
            if message.text:
                params["text"] = message.text
            if message.tags:
                params["tags"] = [{"name": t, "value": "true"} for t in message.tags]
            if headers:
                params["headers"] = headers

            result = self._resend.Emails.send(params)
            msg_id = result.get("id") if isinstance(result, dict) else getattr(result, "id", None)
            logger.info(
                "EMAIL sent to=%s subject=%r provider_id=%s",
                message.to,
                message.subject,
                msg_id,
            )
            return msg_id
        except Exception:
            logger.exception("EMAIL send failed to=%s subject=%r", message.to, message.subject)
            raise

    async def send_batch(self, messages: list[EmailMessage]) -> list[str | None]:
        """Send multiple emails. Returns list of provider message IDs."""
        results: list[str | None] = []
        for msg in messages:
            try:
                result = await self.send(msg)
                results.append(result)
            except Exception:
                results.append(None)
        return results


email_service = EmailService()
