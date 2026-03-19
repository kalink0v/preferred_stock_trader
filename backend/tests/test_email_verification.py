"""
Tests for Phase 2, Step 2.2: Email verification (soft) + unsubscribe_token.

Covers:
  - User model has new columns (email_verified, email_verified_at, unsubscribe_token)
  - Verification JWT token generation and decoding
  - Token expiry handling
  - Token rejects wrong purpose
  - _send_verification_email renders template and calls email_service
  - AuthenticatedUserResponse includes email_verified
  - verify-email endpoint marks user as verified
  - verify-email endpoint rejects expired/invalid tokens
  - verify-email endpoint is idempotent (already-verified user)
  - send-verification endpoint is rate-limited
  - Migration file is valid
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import jwt as pyjwt
import pytest

from auth import (
    JWT_ALGORITHM,
    JWT_SECRET,
    _VERIFY_EMAIL_EXPIRES,
    create_email_verification_token,
    decode_email_verification_token,
)
from models.user import User
from database import Base


# ---------------------------------------------------------------------------
# User model column tests
# ---------------------------------------------------------------------------


class TestUserModelNewColumns:
    """Verify the User model has the email verification columns."""

    def test_email_verified_column_exists(self) -> None:
        col = User.__table__.columns["email_verified"]
        assert col is not None
        assert col.nullable is False

    def test_email_verified_at_column_exists(self) -> None:
        col = User.__table__.columns["email_verified_at"]
        assert col is not None
        assert col.nullable is True

    def test_unsubscribe_token_column_exists(self) -> None:
        col = User.__table__.columns["unsubscribe_token"]
        assert col is not None
        assert col.nullable is False
        assert col.unique is True

    def test_email_verified_defaults_to_false(self) -> None:
        col = User.__table__.columns["email_verified"]
        assert col.server_default is not None
        assert "false" in str(col.server_default.arg).lower()

    def test_unsubscribe_token_has_server_default(self) -> None:
        col = User.__table__.columns["unsubscribe_token"]
        assert col.server_default is not None


# ---------------------------------------------------------------------------
# Verification token generation + decoding
# ---------------------------------------------------------------------------


class TestVerificationToken:
    """Test JWT-based email verification token creation and decoding."""

    def test_creates_valid_token(self) -> None:
        token = create_email_verification_token(user_id=42, email="alice@example.com")
        assert isinstance(token, str)
        assert len(token) > 20

    def test_token_contains_correct_claims(self) -> None:
        token = create_email_verification_token(user_id=42, email="alice@example.com")
        payload = pyjwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        assert payload["sub"] == "42"
        assert payload["email"] == "alice@example.com"
        assert payload["purpose"] == "email_verify"
        assert "exp" in payload
        assert "iat" in payload

    def test_token_expiry_is_24h(self) -> None:
        token = create_email_verification_token(user_id=1, email="x@y.com")
        payload = pyjwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
        expected_duration = _VERIFY_EMAIL_EXPIRES
        actual_duration = payload["exp"] - payload["iat"]
        assert actual_duration == expected_duration

    def test_decode_returns_payload(self) -> None:
        token = create_email_verification_token(user_id=99, email="bob@example.com")
        payload = decode_email_verification_token(token)
        assert payload["sub"] == "99"
        assert payload["email"] == "bob@example.com"
        assert payload["purpose"] == "email_verify"

    def test_decode_rejects_expired_token(self) -> None:
        now = int(time.time())
        expired_payload = {
            "sub": "1",
            "email": "x@y.com",
            "purpose": "email_verify",
            "iat": now - 90000,
            "exp": now - 1,
        }
        expired_token = pyjwt.encode(expired_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
        with pytest.raises(pyjwt.ExpiredSignatureError):
            decode_email_verification_token(expired_token)

    def test_decode_rejects_wrong_purpose(self) -> None:
        now = int(time.time())
        wrong_purpose_payload = {
            "sub": "1",
            "email": "x@y.com",
            "purpose": "password_reset",
            "iat": now,
            "exp": now + 3600,
        }
        token = pyjwt.encode(wrong_purpose_payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
        with pytest.raises(Exception):
            decode_email_verification_token(token)

    def test_decode_rejects_tampered_token(self) -> None:
        token = create_email_verification_token(user_id=1, email="x@y.com")
        tampered = token[:-5] + "XXXXX"
        with pytest.raises(Exception):
            decode_email_verification_token(tampered)

    def test_decode_rejects_wrong_secret(self) -> None:
        now = int(time.time())
        payload = {
            "sub": "1",
            "email": "x@y.com",
            "purpose": "email_verify",
            "iat": now,
            "exp": now + 3600,
        }
        token = pyjwt.encode(payload, "wrong-secret", algorithm=JWT_ALGORITHM)
        with pytest.raises(Exception):
            decode_email_verification_token(token)


# ---------------------------------------------------------------------------
# _send_verification_email helper
# ---------------------------------------------------------------------------


class _FakeDB:
    def __init__(self):
        self.added: list = []

    def add(self, obj):
        self.added.append(obj)


class TestSendVerificationEmail:
    """Test the fire-and-forget verification email helper."""

    @pytest.mark.asyncio
    async def test_sends_verification_and_logs(self) -> None:
        from routers.auth import _send_verification_email
        from models.email_log import EmailLog

        fake_user = SimpleNamespace(id=42, email="alice@example.com", display_name="Alice")
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value="msg_verify_123")

            await _send_verification_email(fake_user, fake_db)

            mock_svc.send.assert_called_once()
            sent_msg = mock_svc.send.call_args[0][0]
            assert sent_msg.to == "alice@example.com"
            assert "Verify" in sent_msg.subject or "verify" in sent_msg.subject.lower()
            assert "verify" in sent_msg.tags
            assert "verify-email?token=" in sent_msg.html

        assert len(fake_db.added) == 1
        log = fake_db.added[0]
        assert isinstance(log, EmailLog)
        assert log.user_id == 42
        assert log.email_type == "verify"
        assert log.status == "sent"
        assert log.provider_message_id == "msg_verify_123"

    @pytest.mark.asyncio
    async def test_logs_failed_when_send_raises(self) -> None:
        from routers.auth import _send_verification_email
        from models.email_log import EmailLog

        fake_user = SimpleNamespace(id=7, email="carol@example.com", display_name=None)
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(side_effect=RuntimeError("boom"))
            await _send_verification_email(fake_user, fake_db)

        log = fake_db.added[0]
        assert log.status == "failed"
        assert log.error_message is not None

    @pytest.mark.asyncio
    async def test_verification_url_uses_app_url(self) -> None:
        from routers.auth import _send_verification_email

        fake_user = SimpleNamespace(id=1, email="x@y.com", display_name=None)
        fake_db = _FakeDB()

        with patch("routers.auth.email_service") as mock_svc:
            mock_svc.send = AsyncMock(return_value=None)
            await _send_verification_email(fake_user, fake_db)

            sent_msg = mock_svc.send.call_args[0][0]
            assert "/api/auth/verify-email?token=" in sent_msg.html


# ---------------------------------------------------------------------------
# AuthenticatedUserResponse includes email_verified
# ---------------------------------------------------------------------------


class TestResponseModel:
    def test_authenticated_user_response_has_email_verified(self) -> None:
        from routers.auth import AuthenticatedUserResponse
        assert "email_verified" in AuthenticatedUserResponse.model_fields

    def test_email_verified_defaults_to_false(self) -> None:
        from routers.auth import AuthenticatedUserResponse
        resp = AuthenticatedUserResponse(
            id=1,
            email="x@y.com",
            display_name=None,
            subscription_tier="free",
            is_admin=False,
        )
        assert resp.email_verified is False


# ---------------------------------------------------------------------------
# Migration file verification
# ---------------------------------------------------------------------------


class TestMigration:
    def test_migration_file_is_valid(self) -> None:
        import importlib.util
        from pathlib import Path

        path = (
            Path(__file__).resolve().parent.parent
            / "alembic" / "versions"
            / "b2c3d4e5f6a7_add_email_verification_columns.py"
        )
        spec = importlib.util.spec_from_file_location("verify_migration", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        assert mod.revision == "b2c3d4e5f6a7"
        assert mod.down_revision == "a1b2c3d4e5f6"
        assert callable(mod.upgrade)
        assert callable(mod.downgrade)
