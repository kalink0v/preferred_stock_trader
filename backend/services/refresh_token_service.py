"""
Issue, rotate, and revoke opaque refresh tokens (hashed at rest).
"""

from __future__ import annotations

import hashlib
import logging
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from models.refresh_token import RefreshToken
from models.user import User

logger = logging.getLogger(__name__)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue_refresh_token(db: AsyncSession, user: User) -> str:
    raw = secrets.token_urlsafe(48)
    token_hash = hash_refresh_token(raw)
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=settings.jwt_refresh_token_expires_seconds
    )
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        )
    )
    await db.flush()
    return raw


async def revoke_all_refresh_tokens_for_user(db: AsyncSession, user_id: int) -> None:
    now = datetime.now(timezone.utc)
    await db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.user_id == user_id,
            RefreshToken.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )


async def rotate_refresh_token(
    db: AsyncSession,
    raw_token: str,
) -> tuple[User, str] | None:
    """Validate refresh token, rotate it, return (user, new_refresh_plain).

    Returns None when the token is unknown or expired (caller should respond 401).
    On reuse of a revoked token, revokes all refresh tokens for that user and returns None.
    """
    token_hash = hash_refresh_token(raw_token)
    result = await db.execute(
        select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    )
    row = result.scalar_one_or_none()
    if row is None:
        return None

    now = datetime.now(timezone.utc)

    if row.revoked_at is not None:
        logger.warning(
            "Refresh token reuse detected for user_id=%s — revoking all refresh tokens",
            row.user_id,
        )
        await revoke_all_refresh_tokens_for_user(db, row.user_id)
        await db.flush()
        return None

    expires = row.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if now > expires:
        return None

    user_result = await db.execute(select(User).where(User.id == row.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        return None

    row.revoked_at = now
    new_raw = await issue_refresh_token(db, user)
    await db.flush()

    return user, new_raw
