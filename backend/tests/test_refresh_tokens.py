"""Tests for refresh token model, hashing, and rotation service."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from database import Base
from models.refresh_token import RefreshToken
from services.refresh_token_service import (
    hash_refresh_token,
    revoke_all_refresh_tokens_for_user,
    rotate_refresh_token,
)


class TestRefreshTokenModel:
    def test_table_name(self) -> None:
        assert RefreshToken.__tablename__ == "refresh_tokens"

    def test_columns(self) -> None:
        cols = {c.name for c in RefreshToken.__table__.columns}
        assert cols == {"id", "user_id", "token_hash", "expires_at", "revoked_at", "created_at"}

    def test_token_hash_unique(self) -> None:
        assert RefreshToken.__table__.columns["token_hash"].unique is True

    def test_in_metadata(self) -> None:
        assert "refresh_tokens" in Base.metadata.tables

    def test_exported_from_models_package(self) -> None:
        from models import RefreshToken as R2

        assert R2 is RefreshToken
        import models

        assert "RefreshToken" in models.__all__


def test_hash_refresh_token_sha256_hex() -> None:
    import hashlib

    raw = "some-refresh-token"
    assert hash_refresh_token(raw) == hashlib.sha256(raw.encode()).hexdigest()
    assert len(hash_refresh_token(raw)) == 64


@pytest.mark.asyncio
async def test_rotate_refresh_token_unknown_returns_none() -> None:
    class Empty:
        def scalar_one_or_none(self):
            return None

    class FakeDB:
        async def execute(self, _stmt):
            return Empty()

    out = await rotate_refresh_token(FakeDB(), "nope")
    assert out is None


@pytest.mark.asyncio
async def test_rotate_refresh_token_expired_returns_none() -> None:
    now = datetime.now(timezone.utc)
    raw = "raw-token"
    row = SimpleNamespace(
        user_id=1,
        token_hash=hash_refresh_token(raw),
        expires_at=now - timedelta(seconds=1),
        revoked_at=None,
    )

    class R1:
        def scalar_one_or_none(self):
            return row

    class FakeDB:
        async def execute(self, _stmt):
            return R1()

    out = await rotate_refresh_token(FakeDB(), raw)
    assert out is None


@pytest.mark.asyncio
async def test_rotate_refresh_token_success_rotates() -> None:
    now = datetime.now(timezone.utc)
    raw = "valid-refresh-token"
    row = SimpleNamespace(
        user_id=42,
        token_hash=hash_refresh_token(raw),
        expires_at=now + timedelta(days=7),
        revoked_at=None,
    )
    user = SimpleNamespace(id=42)
    added: list = []
    exec_calls: list = []

    class RToken:
        def scalar_one_or_none(self):
            return row

    class RUser:
        def scalar_one_or_none(self):
            return user

    class FakeDB:
        async def execute(self, stmt):
            exec_calls.append(stmt)
            if len(exec_calls) == 1:
                return RToken()
            return RUser()

        def add(self, obj):
            added.append(obj)

        async def flush(self):
            return None

    out = await rotate_refresh_token(FakeDB(), raw)
    assert out is not None
    u, new_raw = out
    assert u.id == 42
    assert new_raw != raw
    assert len(new_raw) > 20
    assert row.revoked_at is not None
    assert len(added) == 1
    assert isinstance(added[0], RefreshToken)
    assert added[0].user_id == 42


@pytest.mark.asyncio
async def test_rotate_refresh_token_reuse_returns_none_and_revokes() -> None:
    now = datetime.now(timezone.utc)
    raw = "reused"
    row = SimpleNamespace(
        user_id=3,
        token_hash=hash_refresh_token(raw),
        expires_at=now + timedelta(days=1),
        revoked_at=now,
    )
    exec_calls: list = []

    class RToken:
        def scalar_one_or_none(self):
            return row

    class FakeDB:
        async def execute(self, stmt):
            exec_calls.append(stmt)
            if len(exec_calls) == 1:
                return RToken()
            return SimpleNamespace()

        async def flush(self):
            return None

    out = await rotate_refresh_token(FakeDB(), raw)
    assert out is None
    assert len(exec_calls) == 2


@pytest.mark.asyncio
async def test_revoke_all_refresh_tokens_executes_update() -> None:
    statements: list = []

    class FakeDB:
        async def execute(self, stmt):
            statements.append(stmt)
            return None

    await revoke_all_refresh_tokens_for_user(FakeDB(), user_id=8)
    assert len(statements) == 1
