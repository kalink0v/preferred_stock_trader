"""
Authentication API router.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import create_access_token, get_current_user, hash_password, verify_password
from database import get_db
from models.user import User

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=8, max_length=255)
    display_name: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=255)


class RegisteredUserResponse(BaseModel):
    id: int
    email: str
    display_name: str | None
    subscription_tier: str


class AuthenticatedUserResponse(BaseModel):
    id: int
    email: str
    display_name: str | None
    subscription_tier: str
    is_admin: bool
    subscription_valid_until: datetime | None = None


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthenticatedUserResponse


def _normalize_email(email: str) -> str:
    return email.strip().lower()


def _validate_email(email: str) -> None:
    local_part, separator, domain = email.partition("@")
    if not separator or not local_part or "." not in domain:
        raise HTTPException(status_code=400, detail="Enter a valid email address.")


def _clean_display_name(display_name: str | None) -> str | None:
    if display_name is None:
        return None
    cleaned = display_name.strip()
    return cleaned or None


def _validate_password_strength(password: str) -> None:
    if len(password) < 12:
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 12 characters long.",
        )

    has_upper = any(char.isupper() for char in password)
    has_lower = any(char.islower() for char in password)
    has_digit = any(char.isdigit() for char in password)
    has_special = any(not char.isalnum() for char in password)

    if not has_upper:
        raise HTTPException(
            status_code=400,
            detail="Password must include at least one uppercase letter.",
        )

    if not has_lower:
        raise HTTPException(
            status_code=400,
            detail="Password must include at least one lowercase letter.",
        )

    if not has_digit:
        raise HTTPException(
            status_code=400,
            detail="Password must include at least one number.",
        )

    if not has_special:
        raise HTTPException(
            status_code=400,
            detail="Password must include at least one special character.",
        )


def _serialize_registered_user(user: User) -> RegisteredUserResponse:
    return RegisteredUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        subscription_tier=user.subscription_tier,
    )


def _serialize_authenticated_user(user: User) -> AuthenticatedUserResponse:
    return AuthenticatedUserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        subscription_tier=user.subscription_tier,
        is_admin=user.is_admin,
        subscription_valid_until=user.subscription_valid_until,
    )


@router.post("/register", response_model=RegisteredUserResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> RegisteredUserResponse:
    """Create a new user account."""
    email = _normalize_email(body.email)
    _validate_email(email)
    _validate_password_strength(body.password)
    display_name = _clean_display_name(body.display_name)

    existing_user = (
        await db.execute(select(User.id).where(func.lower(User.email) == email))
    ).scalar_one_or_none()
    if existing_user is not None:
        raise HTTPException(status_code=400, detail="An account with that email already exists.")

    user = User(
        email=email,
        hashed_password=hash_password(body.password),
        display_name=display_name,
    )
    db.add(user)
    await db.flush()
    await db.refresh(user)

    return _serialize_registered_user(user)


@router.post("/login", response_model=LoginResponse)
async def login_user(
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Authenticate a user and return a JWT."""
    email = _normalize_email(body.email)
    result = await db.execute(select(User).where(func.lower(User.email) == email))
    user = result.scalar_one_or_none()

    if user is None or not verify_password(body.password, user.hashed_password):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    user.last_login_at = datetime.now(timezone.utc)
    token, expires_in = create_access_token(user)
    await db.flush()

    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=_serialize_authenticated_user(user),
    )


@router.get("/me", response_model=AuthenticatedUserResponse)
async def get_me(current_user: User = Depends(get_current_user)) -> AuthenticatedUserResponse:
    """Return the currently authenticated user's profile."""
    return _serialize_authenticated_user(current_user)
