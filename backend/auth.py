"""
Authentication helpers and FastAPI auth dependencies.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt.exceptions import PyJWTError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from models.user import User

JWT_ALGORITHM = "HS256"
JWT_EXPIRES_SECONDS = settings.jwt_access_token_expires_seconds
JWT_SECRET = settings.jwt_secret

_bearer_scheme = HTTPBearer(auto_error=False)
logger = logging.getLogger(__name__)


def hash_password(password: str) -> str:
    """Hash a password with bcrypt."""
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a bcrypt hash."""
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed_password.encode("utf-8"))
    except ValueError:
        return False


_VERIFY_EMAIL_EXPIRES = 60 * 60 * 24  # 24 hours


def create_access_token(
    user: User,
    expires_seconds: int | None = None,
) -> tuple[str, int]:
    """Create a signed JWT for a user account (access only; typ=access)."""
    sec = expires_seconds if expires_seconds is not None else settings.jwt_access_token_expires_seconds
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(seconds=sec)
    payload = {
        "sub": str(user.id),
        "email": user.email,
        "is_admin": user.is_admin,
        "typ": "access",
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    token = jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)
    return token, sec


def create_email_verification_token(user_id: int, email: str) -> str:
    """Create a short-lived JWT for email verification (24h expiry)."""
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "email": email,
        "purpose": "email_verify",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(seconds=_VERIFY_EMAIL_EXPIRES)).timestamp()),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALGORITHM)


def decode_email_verification_token(token: str) -> dict:
    """Decode and validate an email verification JWT.

    Returns the payload dict. Raises PyJWTError on invalid/expired tokens.
    """
    payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALGORITHM])
    if payload.get("purpose") != "email_verify":
        raise PyJWTError("Token is not an email verification token")
    return payload


def _unauthorized(detail: str = "Authentication required.") -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail=detail,
        headers={"WWW-Authenticate": "Bearer"},
    )


async def _resolve_user_from_credentials(
    db: AsyncSession,
    credentials: HTTPAuthorizationCredentials | None,
) -> User | None:
    if credentials is None:
        return None

    if credentials.scheme.lower() != "bearer":
        raise _unauthorized("Invalid authentication scheme.")

    try:
        payload = jwt.decode(
            credentials.credentials,
            JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
        )
        if "purpose" in payload:
            raise _unauthorized("Invalid or expired token.")
        typ = payload.get("typ")
        if typ is not None and typ != "access":
            raise _unauthorized("Invalid or expired token.")
        user_id = int(payload.get("sub", ""))
    except HTTPException:
        raise
    except (PyJWTError, TypeError, ValueError) as exc:
        raise _unauthorized("Invalid or expired token.") from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise _unauthorized("User not found for supplied token.")

    return user


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User:
    """Require a valid bearer token and return the current user."""
    user = await _resolve_user_from_credentials(db, credentials)
    if user is None:
        raise _unauthorized()
    return user


async def get_optional_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """Return the current user when a bearer token is provided."""
    return await _resolve_user_from_credentials(db, credentials)


_TIER_RANK: dict[str, int] = {"free": 1, "pro": 2}


def require_tier(minimum_tier: str = "pro"):
    """Return a FastAPI dependency that enforces a minimum subscription tier.

    When STRIPE_SECRET_KEY is absent (e.g. local dev without Stripe configured)
    all authenticated users are treated as pro so development is unimpeded.
    """

    async def dependency(user: User = Depends(get_current_user)) -> User:
        if not settings.stripe_secret_key:
            if settings.sentry_environment == "production":
                logger.critical(
                    "STRIPE_SECRET_KEY is not set in production — "
                    "refusing to bypass tier gating"
                )
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail="Billing configuration error.",
                )
            logger.warning(
                "STRIPE_SECRET_KEY not set — bypassing tier check (dev mode)"
            )
            return user

        effective = user.effective_tier
        if _TIER_RANK.get(effective, 0) < _TIER_RANK.get(minimum_tier, 0):
            logger.warning(
                "Tier check DENIED: user_id=%d tier_column=%s valid_until=%s effective=%s required=%s",
                user.id,
                user.subscription_tier,
                user.subscription_valid_until,
                effective,
                minimum_tier,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Subscription required",
            )
        return user

    return dependency
