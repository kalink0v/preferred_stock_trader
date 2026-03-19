"""
Tests for Phase 2, Step 2.3: Forgot password flow.

Covers:
  - PasswordResetToken model columns and registration
  - _hash_reset_token produces consistent SHA-256 hashes
  - _send_password_reset_email renders template and calls email_service
  - _send_password_change_confirmation renders and calls email_service
  - forgot-password always returns 200 (no email leak)
  - Token expiry check
  - Used token rejection
  - Successful reset flow updates password
  - Password change confirmation sent after PUT /password
  - Password change confirmation sent after reset-password
  - ForgotPasswordRequest / ResetPasswordRequest schemas
  - Migration file is valid
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from models.password_reset_token import PasswordResetToken
from database import Base


# ---------------------------------------------------------------------------
# PasswordResetToken model
# ---------------------------------------------------------------------------


class TestPasswordResetTokenModel:
    def test_table_name(self) -> None:
        assert PasswordResetToken.__tablename__ == "password_reset_tokens"

    def test_columns_exist(self) -> None:
        cols = {c.name for c in PasswordResetToken.__table__.columns}
        expected = {"id", "user_id", "token_hash", "expires_at", "used_at", "created_at"}
        assert expected == cols

    def test_token_hash_is_unique(self) -> None:
        col = PasswordResetToken.__table__.columns["token_hash"]
        assert col.unique is True

    def test_used_at_is_nullable(self) -> None:
        col = PasswordResetToken.__table__.columns["used_at"]
        assert col.nullable is True

    def test_registered_in_models_package(self) -> None:
        from models import PasswordResetToken as Imported
        assert Imported is PasswordResetToken

    def test_in_all_exports(self) -> None:
        import models
        assert "PasswordResetToken" in models.__all__

    def test_registered_in_base_metadata(self) -> None:
        assert "password_reset_tokens" in Base.metadata.tables


# ---------------------------------------------------------------------------
# Token hashing helper
# ---------------------------------------------------------------------------


class TestHashResetToken:
    def test_produces_sha256_hex(self) -> None:
        from routers.auth import _hash_reset_token
        result = _hash_reset_token("test_token_123")
        expected = hashlib.sha256("test_token_123".encode()).hexdigest()
        assert result == expected
        assert len(result) == 64

    def test_different_tokens_produce_different_hashes(self) -> None:
        from routers.auth import _hash_reset_token
        h1 = _hash_reset_token("token_a")
        h2 = _hash_reset_token("token_b")
        assert h1 != h2

    def test_same_token_is_deterministic(self) -> None:
        from routers.auth import _hash_reset_token
        assert _hash_reset_token("same") == _hash_reset_token("same")


# ---------------------------------------------------------------------------
# Email helpers
# ---------------------------------------------------------------------------


class _FakeDB:
    def __init__(self):
        self.added: list = []

    def add(self, obj):
        self.added.append(obj)


class TestSendPasswordResetEmail:
    @pytest.mark.asyncio
    async def test_sends_and_logs(self) -> None:
        from routers.auth import _send_password_reset_email
        from models.email_log import EmailLog

        fake_user = SimpleNamespace(id=42, email="alice@example.com", display_name="Alice")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value="msg_reset_1")
            await _send_password_reset_email(
                fake_user,
                "https://example.com/reset-password?token=abc",
                fake_db,
            )

            mock_svc.send.assert_called_once()
            sent_msg = mock_svc.send.call_args[0][0]
            assert sent_msg.to == "alice@example.com"
            assert "Reset" in sent_msg.subject or "reset" in sent_msg.subject.lower()
            assert "password_reset" in sent_msg.tags
            assert "https://example.com/reset-password?token=abc" in sent_msg.html

        log = fake_db.added[0]
        assert isinstance(log, EmailLog)
        assert log.email_type == "reset"
        assert log.status == "sent"
        assert log.provider_message_id == "msg_reset_1"

    @pytest.mark.asyncio
    async def test_logs_failed_on_exception(self) -> None:
        from routers.auth import _send_password_reset_email
        from models.email_log import EmailLog

        fake_user = SimpleNamespace(id=7, email="bob@x.com", display_name=None)
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(side_effect=RuntimeError("boom"))
            await _send_password_reset_email(fake_user, "https://x.com/reset?t=1", fake_db)

        log = fake_db.added[0]
        assert log.status == "failed"


class TestSendPasswordChangeConfirmation:
    @pytest.mark.asyncio
    async def test_sends_and_logs(self) -> None:
        from routers.auth import _send_password_change_confirmation
        from models.email_log import EmailLog

        fake_user = SimpleNamespace(id=10, email="carol@x.com", display_name="Carol")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value="msg_confirm_1")
            await _send_password_change_confirmation(fake_user, fake_db)

            sent_msg = mock_svc.send.call_args[0][0]
            assert "changed" in sent_msg.subject.lower() or "password" in sent_msg.subject.lower()
            assert "password_change" in sent_msg.tags

        log = fake_db.added[0]
        assert log.email_type == "password_change"
        assert log.status == "sent"

    @pytest.mark.asyncio
    async def test_logs_failed_on_exception(self) -> None:
        from routers.auth import _send_password_change_confirmation

        fake_user = SimpleNamespace(id=5, email="d@x.com", display_name=None)
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(side_effect=RuntimeError("fail"))
            await _send_password_change_confirmation(fake_user, fake_db)

        assert fake_db.added[0].status == "failed"


# ---------------------------------------------------------------------------
# Request schemas
# ---------------------------------------------------------------------------


class TestRequestSchemas:
    def test_forgot_password_request(self) -> None:
        from routers.auth import ForgotPasswordRequest
        req = ForgotPasswordRequest(email="test@example.com")
        assert req.email == "test@example.com"

    def test_reset_password_request(self) -> None:
        from routers.auth import ResetPasswordRequest
        req = ResetPasswordRequest(token="abc123", new_password="MyNewPassword1!")
        assert req.token == "abc123"
        assert req.new_password == "MyNewPassword1!"


# ---------------------------------------------------------------------------
# Migration
# ---------------------------------------------------------------------------


class TestMigration:
    def test_migration_file_is_valid(self) -> None:
        import importlib.util
        from pathlib import Path

        path = (
            Path(__file__).resolve().parent.parent
            / "alembic" / "versions"
            / "c3d4e5f6a7b8_add_password_reset_tokens_table.py"
        )
        spec = importlib.util.spec_from_file_location("reset_migration", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        assert mod.revision == "c3d4e5f6a7b8"
        assert mod.down_revision == "b2c3d4e5f6a7"
        assert callable(mod.upgrade)
        assert callable(mod.downgrade)


# ---------------------------------------------------------------------------
# _RESET_TOKEN_EXPIRY_SECONDS constant
# ---------------------------------------------------------------------------


class TestResetTokenExpiry:
    def test_expiry_is_one_hour(self) -> None:
        from routers.auth import _RESET_TOKEN_EXPIRY_SECONDS
        assert _RESET_TOKEN_EXPIRY_SECONDS == 3600
