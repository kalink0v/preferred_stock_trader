"""
Tests for Phase 1, Step 1.1: Email service abstraction.

Covers:
  - Graceful degradation (log-only mode when RESEND_API_KEY is absent)
  - Successful send via mocked Resend client
  - Error handling when Resend raises
  - send_batch processes all messages
  - Unsubscribe headers are injected when provided
"""

from __future__ import annotations

import importlib
import sys
from unittest.mock import MagicMock, patch

import pytest

from config import settings


def _reload_email_service():
    """Force-reload the email_service module to pick up patched settings."""
    sys.modules.pop("services.email_service", None)
    return importlib.import_module("services.email_service")


# ---------------------------------------------------------------------------
# Step 1.1 Test: Graceful degradation (log-only mode)
# ---------------------------------------------------------------------------


class TestLogOnlyMode:
    """When RESEND_API_KEY is absent, emails are logged but not sent."""

    def test_is_live_returns_false_without_api_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "resend_api_key", None)
        mod = _reload_email_service()
        service = mod.EmailService()
        assert service.is_live is False

    def test_is_live_returns_false_for_empty_string(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "resend_api_key", "  ")
        mod = _reload_email_service()
        service = mod.EmailService()
        assert service.is_live is False

    @pytest.mark.asyncio
    async def test_send_returns_none_in_log_only_mode(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "resend_api_key", None)
        mod = _reload_email_service()
        service = mod.EmailService()

        msg = mod.EmailMessage(
            to="user@example.com",
            subject="Test Subject",
            html="<p>Hello</p>",
        )
        result = await service.send(msg)
        assert result is None

    @pytest.mark.asyncio
    async def test_send_batch_returns_all_none_in_log_only(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(settings, "resend_api_key", None)
        mod = _reload_email_service()
        service = mod.EmailService()

        messages = [
            mod.EmailMessage(to="a@example.com", subject="A", html="<p>A</p>"),
            mod.EmailMessage(to="b@example.com", subject="B", html="<p>B</p>"),
        ]
        results = await service.send_batch(messages)
        assert results == [None, None]


# ---------------------------------------------------------------------------
# Step 1.1 Test: Mocked Resend client (live mode)
# ---------------------------------------------------------------------------


class TestResendLiveMode:
    """When RESEND_API_KEY is set, emails are sent via Resend."""

    def _make_service(self, monkeypatch: pytest.MonkeyPatch):
        monkeypatch.setattr(settings, "resend_api_key", "re_test_fake_key")
        monkeypatch.setattr(settings, "email_from_address", "test@example.com")
        monkeypatch.setattr(settings, "email_from_name", "Test App")

        mock_resend = MagicMock()
        mock_resend.Emails.send.return_value = {"id": "msg_abc123"}

        with patch.dict(sys.modules, {"resend": mock_resend}):
            mod = _reload_email_service()
            service = mod.EmailService()
            # Manually inject the mock since reload imported it
            service._resend = mock_resend
            return service, mod, mock_resend

    def test_is_live_returns_true_with_api_key(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service, _, _ = self._make_service(monkeypatch)
        assert service.is_live is True

    @pytest.mark.asyncio
    async def test_send_calls_resend_and_returns_message_id(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service, mod, mock_resend = self._make_service(monkeypatch)

        msg = mod.EmailMessage(
            to="user@example.com",
            subject="Test Email",
            html="<p>Hello</p>",
            text="Hello",
            tags=["welcome"],
        )
        result = await service.send(msg)

        assert result == "msg_abc123"
        mock_resend.Emails.send.assert_called_once()

        call_args = mock_resend.Emails.send.call_args[0][0]
        assert call_args["to"] == ["user@example.com"]
        assert call_args["subject"] == "Test Email"
        assert call_args["html"] == "<p>Hello</p>"
        assert call_args["text"] == "Hello"
        assert "from" in call_args

    @pytest.mark.asyncio
    async def test_send_injects_unsubscribe_headers(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service, mod, mock_resend = self._make_service(monkeypatch)

        msg = mod.EmailMessage(
            to="user@example.com",
            subject="Alert",
            html="<p>Alert</p>",
            unsubscribe_url="https://example.com/unsubscribe?token=abc",
        )
        await service.send(msg)

        call_args = mock_resend.Emails.send.call_args[0][0]
        headers = call_args.get("headers", {})
        assert "List-Unsubscribe" in headers
        assert "https://example.com/unsubscribe?token=abc" in headers["List-Unsubscribe"]
        assert headers["List-Unsubscribe-Post"] == "List-Unsubscribe=One-Click"

    @pytest.mark.asyncio
    async def test_send_raises_on_provider_error(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service, mod, mock_resend = self._make_service(monkeypatch)
        mock_resend.Emails.send.side_effect = RuntimeError("Resend API error")

        msg = mod.EmailMessage(
            to="user@example.com",
            subject="Fail",
            html="<p>Fail</p>",
        )
        with pytest.raises(RuntimeError, match="Resend API error"):
            await service.send(msg)

    @pytest.mark.asyncio
    async def test_send_batch_collects_results(self, monkeypatch: pytest.MonkeyPatch) -> None:
        service, mod, mock_resend = self._make_service(monkeypatch)
        mock_resend.Emails.send.side_effect = [
            {"id": "msg_1"},
            RuntimeError("fail"),
            {"id": "msg_3"},
        ]

        messages = [
            mod.EmailMessage(to="a@example.com", subject="A", html="<p>A</p>"),
            mod.EmailMessage(to="b@example.com", subject="B", html="<p>B</p>"),
            mod.EmailMessage(to="c@example.com", subject="C", html="<p>C</p>"),
        ]
        results = await service.send_batch(messages)

        assert results[0] == "msg_1"
        assert results[1] is None  # failed, caught by send_batch
        assert results[2] == "msg_3"


# ---------------------------------------------------------------------------
# Step 1.1 Test: EmailMessage dataclass
# ---------------------------------------------------------------------------


class TestEmailMessage:
    def test_defaults(self) -> None:
        from services.email_service import EmailMessage

        msg = EmailMessage(to="x@y.com", subject="Hi", html="<p>Hi</p>")
        assert msg.text is None
        assert msg.tags == []
        assert msg.unsubscribe_url is None
        assert msg.headers == {}

    def test_all_fields(self) -> None:
        from services.email_service import EmailMessage

        msg = EmailMessage(
            to="x@y.com",
            subject="Hi",
            html="<p>Hi</p>",
            text="Hi",
            tags=["welcome"],
            unsubscribe_url="https://example.com/unsub",
            headers={"X-Custom": "value"},
        )
        assert msg.text == "Hi"
        assert msg.tags == ["welcome"]
        assert msg.headers == {"X-Custom": "value"}
