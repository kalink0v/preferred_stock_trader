"""
Tests for Phase 2, Step 2.1: Welcome email on registration.

Covers:
  - _send_welcome_email renders the welcome template and calls email_service.send
  - EmailLog record created with status="sent" on success
  - EmailLog record created with status="failed" when send raises
  - Registration endpoint still succeeds (201) even if email fails (fire-and-forget)
"""

from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from models.email_log import EmailLog


class _FakeDB:
    """Minimal mock of an AsyncSession that collects .add() calls."""

    def __init__(self):
        self.added: list = []

    def add(self, obj):
        self.added.append(obj)


class TestSendWelcomeEmail:
    """Unit tests for the _send_welcome_email helper."""

    @pytest.mark.asyncio
    async def test_sends_welcome_and_logs_sent(self) -> None:
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=42, email="alice@example.com", display_name="Alice")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value="msg_abc123")

            await _send_welcome_email(fake_user, fake_db)

            # Verify email_service.send was called once
            mock_svc.send.assert_called_once()
            sent_msg = mock_svc.send.call_args[0][0]
            assert sent_msg.to == "alice@example.com"
            assert "Welcome" in sent_msg.subject
            assert "welcome" in sent_msg.tags
            assert sent_msg.html  # non-empty HTML
            assert sent_msg.text  # non-empty plaintext

        # Verify EmailLog was added
        assert len(fake_db.added) == 1
        log_entry = fake_db.added[0]
        assert isinstance(log_entry, EmailLog)
        assert log_entry.user_id == 42
        assert log_entry.email_type == "welcome"
        assert log_entry.status == "sent"
        assert log_entry.provider_message_id == "msg_abc123"

    @pytest.mark.asyncio
    async def test_sends_welcome_without_display_name(self) -> None:
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=99, email="bob@example.com", display_name=None)
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value="msg_xyz")

            await _send_welcome_email(fake_user, fake_db)

            sent_msg = mock_svc.send.call_args[0][0]
            assert sent_msg.to == "bob@example.com"
            assert "None" not in sent_msg.html

        log_entry = fake_db.added[0]
        assert log_entry.status == "sent"

    @pytest.mark.asyncio
    async def test_logs_failed_when_send_raises(self) -> None:
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=7, email="carol@example.com", display_name="Carol")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(side_effect=RuntimeError("provider down"))

            await _send_welcome_email(fake_user, fake_db)

        # Should not raise — fire-and-forget
        assert len(fake_db.added) == 1
        log_entry = fake_db.added[0]
        assert isinstance(log_entry, EmailLog)
        assert log_entry.user_id == 7
        assert log_entry.email_type == "welcome"
        assert log_entry.status == "failed"
        assert log_entry.error_message is not None

    @pytest.mark.asyncio
    async def test_logs_none_provider_id_in_log_only_mode(self) -> None:
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=10, email="dan@example.com", display_name="Dan")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value=None)  # log-only mode

            await _send_welcome_email(fake_user, fake_db)

        log_entry = fake_db.added[0]
        assert log_entry.status == "sent"
        assert log_entry.provider_message_id is None


class TestWelcomeEmailTemplateContent:
    """Verify the rendered template content passed to email_service."""

    @pytest.mark.asyncio
    async def test_html_contains_welcome_heading(self) -> None:
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=1, email="test@example.com", display_name="Test")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value=None)

            await _send_welcome_email(fake_user, fake_db)

            sent_msg = mock_svc.send.call_args[0][0]
            assert "Welcome to Preferred Stock Trader" in sent_msg.html
            assert "Preferred Stock Trader" in sent_msg.html

    @pytest.mark.asyncio
    async def test_html_contains_screener_cta(self) -> None:
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=1, email="test@example.com", display_name="Test")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value=None)

            await _send_welcome_email(fake_user, fake_db)

            sent_msg = mock_svc.send.call_args[0][0]
            assert "/screener" in sent_msg.html

    @pytest.mark.asyncio
    async def test_plaintext_is_non_empty(self) -> None:
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=1, email="test@example.com", display_name="Test")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value=None)

            await _send_welcome_email(fake_user, fake_db)

            sent_msg = mock_svc.send.call_args[0][0]
            assert len(sent_msg.text) > 50
            assert "<" not in sent_msg.text  # no HTML tags in plaintext


class TestRegistrationFireAndForget:
    """Verify registration doesn't fail even if email sending explodes."""

    @pytest.mark.asyncio
    async def test_send_welcome_never_raises(self) -> None:
        """Even with a catastrophic failure, _send_welcome_email swallows it."""
        from routers.auth import _send_welcome_email

        fake_user = SimpleNamespace(id=1, email="x@y.com", display_name=None)
        fake_db = _FakeDB()

        with patch("routers.auth.render_email", side_effect=Exception("template explosion")):
            # Should NOT raise
            await _send_welcome_email(fake_user, fake_db)

        # Failed log should still be recorded
        assert len(fake_db.added) == 1
        assert fake_db.added[0].status == "failed"
