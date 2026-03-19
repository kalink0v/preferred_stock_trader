from __future__ import annotations

import asyncio
from datetime import datetime, timezone

import pytest

from models.user import User
from routers import billing


class _DummyDB:
    def __init__(self) -> None:
        self.added: list[User] = []
        self.committed = False

    def add(self, user: User) -> None:
        self.added.append(user)

    async def commit(self) -> None:
        self.committed = True


def test_invoice_paid_keeps_user_pro_and_updates_valid_until(monkeypatch: pytest.MonkeyPatch) -> None:
    user = User(
        email="pro@example.com",
        hashed_password="x",
        subscription_tier="free",
        stripe_customer_id="cus_123",
    )
    db = _DummyDB()

    async def _fake_lookup(_db, customer_id: str) -> User | None:
        assert customer_id == "cus_123"
        return user

    monkeypatch.setattr(billing, "_lookup_user_by_customer", _fake_lookup)

    asyncio.run(
        billing._handle_invoice_paid(
            db,
            {
                "customer": "cus_123",
                "status": "paid",
                "lines": {"data": [{"period": {"end": 1_800_000_000}}]},
            },
        )
    )

    assert user.subscription_tier == "pro"
    assert user.subscription_valid_until == datetime.fromtimestamp(
        1_800_000_000, tz=timezone.utc
    )
    assert db.committed is True
    assert db.added == [user]


def test_subscription_updated_active_sets_user_pro(monkeypatch: pytest.MonkeyPatch) -> None:
    user = User(
        email="trial@example.com",
        hashed_password="x",
        subscription_tier="free",
        stripe_customer_id="cus_456",
    )
    db = _DummyDB()

    async def _fake_lookup(_db, customer_id: str) -> User | None:
        assert customer_id == "cus_456"
        return user

    monkeypatch.setattr(billing, "_lookup_user_by_customer", _fake_lookup)

    asyncio.run(
        billing._handle_subscription_updated(
            db,
            {"customer": "cus_456", "status": "active", "current_period_end": 1_850_000_000},
        )
    )

    assert user.subscription_tier == "pro"
    assert user.subscription_valid_until == datetime.fromtimestamp(
        1_850_000_000, tz=timezone.utc
    )
    assert db.committed is True


def test_subscription_updated_trialing_uses_trial_end_when_period_end_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    user = User(
        email="trial2@example.com",
        hashed_password="x",
        subscription_tier="free",
        stripe_customer_id="cus_789",
    )
    db = _DummyDB()

    async def _fake_lookup(_db, customer_id: str) -> User | None:
        assert customer_id == "cus_789"
        return user

    monkeypatch.setattr(billing, "_lookup_user_by_customer", _fake_lookup)

    asyncio.run(
        billing._handle_subscription_updated(
            db,
            {
                "customer": "cus_789",
                "status": "trialing",
                "trial_end": 1_860_000_000,
            },
        )
    )

    assert user.subscription_tier == "pro"
    assert user.subscription_valid_until == datetime.fromtimestamp(
        1_860_000_000, tz=timezone.utc
    )
    assert db.committed is True
