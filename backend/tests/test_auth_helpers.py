from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

import jwt
import pytest
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials

import auth
from routers.auth import _validate_password_strength


def test_hash_password_round_trip() -> None:
    hashed = auth.hash_password("strongpassword123")

    assert hashed != "strongpassword123"
    assert auth.verify_password("strongpassword123", hashed) is True


def test_verify_password_rejects_wrong_password() -> None:
    hashed = auth.hash_password("strongpassword123")

    assert auth.verify_password("wrong-password", hashed) is False


def test_create_access_token_contains_expected_claims() -> None:
    user = SimpleNamespace(id=42, email="user@example.com", is_admin=True)

    token, expires_in = auth.create_access_token(user)
    payload = jwt.decode(token, auth.JWT_SECRET, algorithms=[auth.JWT_ALGORITHM])

    assert expires_in == auth.JWT_EXPIRES_SECONDS
    assert payload["sub"] == "42"
    assert payload["email"] == "user@example.com"
    assert payload["is_admin"] is True
    assert payload["typ"] == "access"
    assert payload["exp"] > payload["iat"]


def test_get_optional_current_user_returns_none_without_credentials() -> None:
    resolved = asyncio.run(auth.get_optional_current_user(credentials=None, db=None))

    assert resolved is None


def test_get_current_user_resolves_user_from_valid_token() -> None:
    user = SimpleNamespace(id=7, email="user@example.com", is_admin=False)
    token, _expires_in = auth.create_access_token(user)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    class FakeResult:
        def scalar_one_or_none(self):
            return user

    class FakeDB:
        async def execute(self, _stmt):
            return FakeResult()

    resolved = asyncio.run(auth.get_current_user(credentials=credentials, db=FakeDB()))

    assert resolved is user


def test_get_current_user_accepts_legacy_token_without_typ_claim() -> None:
    now = int(time.time())
    payload = {
        "sub": "7",
        "email": "user@example.com",
        "is_admin": False,
        "iat": now,
        "exp": now + 3600,
    }
    token = jwt.encode(payload, auth.JWT_SECRET, algorithm=auth.JWT_ALGORITHM)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)
    user = SimpleNamespace(id=7, email="user@example.com", is_admin=False)

    class FakeResult:
        def scalar_one_or_none(self):
            return user

    class FakeDB:
        async def execute(self, _stmt):
            return FakeResult()

    resolved = asyncio.run(auth.get_current_user(credentials=credentials, db=FakeDB()))

    assert resolved is user


def test_get_current_user_rejects_email_verification_jwt_used_as_bearer() -> None:
    from auth import create_email_verification_token

    token = create_email_verification_token(user_id=1, email="a@b.com")
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(auth.get_current_user(credentials=credentials, db=None))

    assert exc_info.value.status_code == 401


def test_get_current_user_rejects_non_access_typ_jwt() -> None:
    now = int(time.time())
    payload = {
        "sub": "1",
        "email": "x@y.com",
        "is_admin": False,
        "typ": "refresh",
        "iat": now,
        "exp": now + 3600,
    }
    token = jwt.encode(payload, auth.JWT_SECRET, algorithm=auth.JWT_ALGORITHM)
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials=token)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(auth.get_current_user(credentials=credentials, db=None))

    assert exc_info.value.status_code == 401


def test_get_current_user_rejects_invalid_token() -> None:
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="not-a-real-token")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(auth.get_current_user(credentials=credentials, db=None))

    assert exc_info.value.status_code == 401
    assert exc_info.value.detail == "Invalid or expired token."


def test_validate_password_strength_accepts_strong_password() -> None:
    _validate_password_strength("StrongPass123!")


@pytest.mark.parametrize(
    ("password", "expected_fragment"),
    [
        ("short1A!", "at least 12 characters"),
        ("alllowercase123!", "uppercase"),
        ("ALLUPPERCASE123!", "lowercase"),
        ("NoNumbersHere!!", "number"),
        ("NoSpecial1234", "special"),
    ],
)
def test_validate_password_strength_rejects_weak_passwords(
    password: str,
    expected_fragment: str,
) -> None:
    with pytest.raises(HTTPException) as exc_info:
        _validate_password_strength(password)

    assert exc_info.value.status_code == 400
    assert expected_fragment in exc_info.value.detail
