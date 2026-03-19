"""
Authentication API router.
M40: added password change, profile update, notification preferences endpoints.
Email: welcome email on registration (Phase 2, Step 2.1).
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

import hashlib
import secrets

from auth import (
    create_access_token,
    create_email_verification_token,
    decode_email_verification_token,
    get_current_user,
    hash_password,
    verify_password,
)
from jwt.exceptions import PyJWTError
from database import get_db
from models.email_log import EmailLog
from models.password_reset_token import PasswordResetToken
from models.user import User
from rate_limit import limiter
from services.email_service import EmailMessage, email_service
from services.email_templates import render as render_email

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# ---------------------------------------------------------------------------
# Allowed notification categories (sourced from M39 classification systems)
# ---------------------------------------------------------------------------

ALLOWED_NEWS_CATEGORIES: frozenset[str] = frozenset(
    [
        # keyword_prefilter.py HIGH-impact
        "dividend_action",
        "credit_event",
        "restructuring",
        "tender_exchange",
        "earnings_transcript",
        # keyword_prefilter.py MEDIUM-impact
        "capital_action",
        "earnings_coverage",
        "regulatory",
        # LLM-derived (llm_classifier.py)
        "dividend_suspension",
        "redemption_notice",
        "credit_downgrade",
        "new_issuance",
        "general",
    ]
)

ALLOWED_SEC_CATEGORIES: frozenset[str] = frozenset(
    [
        # _8K_ITEM_RULES HIGH
        "material_agreement_termination",
        "bankruptcy_receivership",
        "default_triggering_event",
        "delisting_notice",
        "rights_modification",
        "financial_restatement",
        "change_in_control",
        # _8K_ITEM_RULES MEDIUM
        "earnings_coverage",
        "auditor_change",
        "management_departure",
        "articles_amendment",
        "bylaws_amendment",
        "shareholder_vote",
        "new_issuance",
        # content classifier additions
        "preferred_conversion",
        "preferred_issuance",
        "delisting",
        # LOW / other (may be used in future)
        "material_agreement_entry",
        "unregistered_equity_sale",
        "regulation_fd",
        "financial_statements",
        "other_events",
        "structured_note",
        "general",
    ]
)

# Full canonical category metadata returned by GET /api/auth/notification-categories
_NEWS_CATEGORY_META: list[dict[str, str]] = [
    {
        "key": "dividend_action",
        "label": "Dividend Actions",
        "impact": "high",
        "description": "Suspensions, cuts, deferrals, resumptions, redemptions",
    },
    {
        "key": "credit_event",
        "label": "Credit Events",
        "impact": "high",
        "description": "Downgrades, upgrades, credit watch changes",
    },
    {
        "key": "restructuring",
        "label": "Restructuring",
        "impact": "high",
        "description": "Bankruptcy, chapter 11, liquidation, impairment, write-downs",
    },
    {
        "key": "tender_exchange",
        "label": "Tender / Exchange Offers",
        "impact": "high",
        "description": "Tender offers, exchange offers, consent solicitations",
    },
    {
        "key": "earnings_transcript",
        "label": "Earnings Transcripts",
        "impact": "high",
        "description": "Quarterly and full-year earnings call transcripts",
    },
    {
        "key": "capital_action",
        "label": "Capital Actions",
        "impact": "medium",
        "description": "New issuances, shelf registrations, ATM offerings",
    },
    {
        "key": "earnings_coverage",
        "label": "Earnings Coverage",
        "impact": "medium",
        "description": "Fixed charge coverage, interest coverage, earnings reports",
    },
    {
        "key": "regulatory",
        "label": "Regulatory",
        "impact": "medium",
        "description": "FDIC actions, OCC enforcement, capital requirements",
    },
    {
        "key": "dividend_suspension",
        "label": "Dividend Suspension",
        "impact": "high",
        "description": "LLM-identified dividend suspension events",
    },
    {
        "key": "redemption_notice",
        "label": "Redemption Notice",
        "impact": "high",
        "description": "LLM-identified call or redemption notices",
    },
    {
        "key": "credit_downgrade",
        "label": "Credit Downgrade",
        "impact": "high",
        "description": "LLM-identified credit rating downgrades",
    },
    {
        "key": "new_issuance",
        "label": "New Issuance",
        "impact": "medium",
        "description": "LLM-identified new preferred stock or baby bond issuances",
    },
]

_SEC_CATEGORY_META: list[dict[str, str]] = [
    {
        "key": "material_agreement_termination",
        "label": "Material Agreement Termination",
        "impact": "high",
        "description": "Termination of agreements affecting debt service or dividend coverage (8-K 1.02)",
    },
    {
        "key": "bankruptcy_receivership",
        "label": "Bankruptcy / Receivership",
        "impact": "high",
        "description": "Filing for bankruptcy or appointment of a receiver (8-K 1.03)",
    },
    {
        "key": "default_triggering_event",
        "label": "Default Triggering Event",
        "impact": "high",
        "description": "Events triggering acceleration or default on obligations (8-K 2.04)",
    },
    {
        "key": "delisting_notice",
        "label": "Delisting Notice",
        "impact": "high",
        "description": "Exchange delisting notifications (8-K 3.01)",
    },
    {
        "key": "rights_modification",
        "label": "Rights Modification",
        "impact": "high",
        "description": "Modification of preferred stockholder rights (8-K 3.03)",
    },
    {
        "key": "financial_restatement",
        "label": "Financial Restatement",
        "impact": "high",
        "description": "Restatement of previously issued financial statements (8-K 4.02)",
    },
    {
        "key": "change_in_control",
        "label": "Change in Control",
        "impact": "high",
        "description": "Merger, acquisition, or change in controlling ownership (8-K 5.01)",
    },
    {
        "key": "earnings_coverage",
        "label": "Earnings Coverage",
        "impact": "medium",
        "description": "Quarterly or annual earnings releases (8-K 2.02)",
    },
    {
        "key": "auditor_change",
        "label": "Auditor Change",
        "impact": "medium",
        "description": "Change in independent auditor (8-K 4.01)",
    },
    {
        "key": "management_departure",
        "label": "Management Departure",
        "impact": "medium",
        "description": "Departure of directors or principal officers (8-K 5.02)",
    },
    {
        "key": "articles_amendment",
        "label": "Articles Amendment",
        "impact": "medium",
        "description": "Amendment to articles of incorporation (8-K 5.03)",
    },
    {
        "key": "bylaws_amendment",
        "label": "Bylaws Amendment",
        "impact": "medium",
        "description": "Amendment to bylaws (8-K 5.04)",
    },
    {
        "key": "shareholder_vote",
        "label": "Shareholder Vote",
        "impact": "medium",
        "description": "Results of shareholder votes (8-K 5.07)",
    },
    {
        "key": "new_issuance",
        "label": "New Issuance",
        "impact": "medium",
        "description": "New preferred stock or baby bond issuance (424B forms)",
    },
]


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class RegisterRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=12, max_length=255)
    display_name: str | None = Field(default=None, max_length=100)


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    password: str = Field(..., min_length=1, max_length=255)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=255)
    new_password: str = Field(..., min_length=12, max_length=255)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=1)
    new_password: str = Field(..., min_length=12, max_length=255)


class NotificationPreferencesUpdate(BaseModel):
    notify_news_enabled: bool | None = None
    notify_news_impact_high: bool | None = None
    notify_news_impact_medium: bool | None = None
    notify_news_categories: list[Annotated[str, Field(max_length=50)]] | None = Field(
        default=None,
        max_length=20,
    )
    notify_sec_enabled: bool | None = None
    notify_sec_impact_high: bool | None = None
    notify_sec_impact_medium: bool | None = None
    notify_sec_categories: list[Annotated[str, Field(max_length=50)]] | None = Field(
        default=None,
        max_length=20,
    )
    notify_price_enabled: bool | None = None


class RegisteredUserResponse(BaseModel):
    id: int
    email: str
    display_name: str | None
    subscription_tier: str


class NotificationPreferencesResponse(BaseModel):
    notify_news_enabled: bool
    notify_news_impact_high: bool
    notify_news_impact_medium: bool
    notify_news_categories: list[str] | None
    notify_sec_enabled: bool
    notify_sec_impact_high: bool
    notify_sec_impact_medium: bool
    notify_sec_categories: list[str] | None
    notify_price_enabled: bool


class AuthenticatedUserResponse(BaseModel):
    id: int
    email: str
    display_name: str | None
    subscription_tier: str
    is_admin: bool
    email_verified: bool = False
    subscription_valid_until: datetime | None = None
    stripe_customer_id_masked: str | None = None
    notify_news_enabled: bool = False
    notify_news_impact_high: bool = True
    notify_news_impact_medium: bool = False
    notify_news_categories: list[str] | None = None
    notify_sec_enabled: bool = False
    notify_sec_impact_high: bool = True
    notify_sec_impact_medium: bool = False
    notify_sec_categories: list[str] | None = None
    notify_price_enabled: bool = False


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthenticatedUserResponse


class NotificationCategoryMeta(BaseModel):
    key: str
    label: str
    impact: str
    description: str


class NotificationCategoriesResponse(BaseModel):
    news_categories: list[NotificationCategoryMeta]
    sec_categories: list[NotificationCategoryMeta]


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------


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


def _mask_stripe_id(customer_id: str | None) -> str | None:
    if not customer_id:
        return None
    if len(customer_id) <= 8:
        return "****"
    return customer_id[:4] + "****" + customer_id[-4:]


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
        email_verified=user.email_verified,
        subscription_valid_until=user.subscription_valid_until,
        stripe_customer_id_masked=_mask_stripe_id(user.stripe_customer_id),
        notify_news_enabled=user.notify_news_enabled,
        notify_news_impact_high=user.notify_news_impact_high,
        notify_news_impact_medium=user.notify_news_impact_medium,
        notify_news_categories=user.notify_news_categories,
        notify_sec_enabled=user.notify_sec_enabled,
        notify_sec_impact_high=user.notify_sec_impact_high,
        notify_sec_impact_medium=user.notify_sec_impact_medium,
        notify_sec_categories=user.notify_sec_categories,
        notify_price_enabled=user.notify_price_enabled,
    )


# ---------------------------------------------------------------------------
# Email helpers (fire-and-forget: never fail the parent request)
# ---------------------------------------------------------------------------


async def _send_welcome_email(user: User, db: AsyncSession) -> None:
    """Send welcome email and log the result. Swallows all exceptions."""
    subject = "Welcome to Preferred Stock Trader!"
    try:
        html, text = render_email("welcome.html", {
            "subject": subject,
            "display_name": user.display_name,
        })
        msg = EmailMessage(
            to=user.email,
            subject=subject,
            html=html,
            text=text,
            tags=["welcome"],
        )
        provider_id = await email_service.send(msg)
        db.add(EmailLog(
            user_id=user.id,
            email_type="welcome",
            subject=subject,
            provider_message_id=provider_id,
            status="sent",
        ))
    except Exception:
        logger.exception("Failed to send welcome email to user %s", user.id)
        db.add(EmailLog(
            user_id=user.id,
            email_type="welcome",
            subject=subject,
            status="failed",
            error_message="Send exception (see logs)",
        ))


async def _send_verification_email(user: User, db: AsyncSession) -> None:
    """Send email verification link. Swallows all exceptions."""
    from config import settings as _settings

    subject = "Verify your email address"
    try:
        token = create_email_verification_token(user.id, user.email)
        verify_url = f"{_settings.app_url.rstrip('/')}/api/auth/verify-email?token={token}"

        html, text = render_email("verify_email.html", {
            "subject": subject,
            "display_name": user.display_name,
            "verify_url": verify_url,
        })
        msg = EmailMessage(
            to=user.email,
            subject=subject,
            html=html,
            text=text,
            tags=["verify"],
        )
        provider_id = await email_service.send(msg)
        db.add(EmailLog(
            user_id=user.id,
            email_type="verify",
            subject=subject,
            provider_message_id=provider_id,
            status="sent",
        ))
    except Exception:
        logger.exception("Failed to send verification email to user %s", user.id)
        db.add(EmailLog(
            user_id=user.id,
            email_type="verify",
            subject=subject,
            status="failed",
            error_message="Send exception (see logs)",
        ))


async def _send_password_reset_email(user: User, reset_url: str, db: AsyncSession) -> None:
    """Send password reset link. Swallows all exceptions."""
    subject = "Reset your password"
    try:
        html, text = render_email("password_reset.html", {
            "subject": subject,
            "reset_url": reset_url,
        })
        msg = EmailMessage(
            to=user.email,
            subject=subject,
            html=html,
            text=text,
            tags=["password_reset"],
        )
        provider_id = await email_service.send(msg)
        db.add(EmailLog(
            user_id=user.id,
            email_type="reset",
            subject=subject,
            provider_message_id=provider_id,
            status="sent",
        ))
    except Exception:
        logger.exception("Failed to send password reset email to user %s", user.id)
        db.add(EmailLog(
            user_id=user.id,
            email_type="reset",
            subject=subject,
            status="failed",
            error_message="Send exception (see logs)",
        ))


async def _send_password_change_confirmation(user: User, db: AsyncSession) -> None:
    """Send password change confirmation email. Swallows all exceptions."""
    subject = "Your password has been changed"
    try:
        html, text = render_email("password_change_confirmation.html", {
            "subject": subject,
        })
        msg = EmailMessage(
            to=user.email,
            subject=subject,
            html=html,
            text=text,
            tags=["password_change"],
        )
        provider_id = await email_service.send(msg)
        db.add(EmailLog(
            user_id=user.id,
            email_type="password_change",
            subject=subject,
            provider_message_id=provider_id,
            status="sent",
        ))
    except Exception:
        logger.exception("Failed to send password change confirmation to user %s", user.id)
        db.add(EmailLog(
            user_id=user.id,
            email_type="password_change",
            subject=subject,
            status="failed",
            error_message="Send exception (see logs)",
        ))


def _hash_reset_token(token: str) -> str:
    """SHA-256 hash a plaintext reset token for storage."""
    return hashlib.sha256(token.encode()).hexdigest()


_RESET_TOKEN_EXPIRY_SECONDS = 60 * 60  # 1 hour


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------


@router.post("/register", response_model=RegisteredUserResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register_user(
    request: Request,
    body: RegisterRequest,
    db: AsyncSession = Depends(get_db),
) -> RegisteredUserResponse:
    """Create a new user account."""
    _ = request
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

    await _send_welcome_email(user, db)
    await _send_verification_email(user, db)

    return _serialize_registered_user(user)


@router.post("/login", response_model=LoginResponse)
@limiter.limit("5/minute")
async def login_user(
    request: Request,
    body: LoginRequest,
    db: AsyncSession = Depends(get_db),
) -> LoginResponse:
    """Authenticate a user and return a JWT."""
    _ = request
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


@router.put("/password", status_code=status.HTTP_200_OK)
async def change_password(
    body: PasswordChangeRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Change the authenticated user's password."""
    if not verify_password(body.current_password, current_user.hashed_password):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")
    _validate_password_strength(body.new_password)
    current_user.hashed_password = hash_password(body.new_password)
    await db.flush()
    await _send_password_change_confirmation(current_user, db)
    return {"message": "Password updated successfully."}


@router.put("/notifications", response_model=NotificationPreferencesResponse)
async def update_notifications(
    body: NotificationPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> NotificationPreferencesResponse:
    """Update notification preferences for the authenticated user."""
    update_data: dict[str, Any] = body.model_dump(exclude_none=True)

    # Validate category arrays against allowed sets
    if "notify_news_categories" in update_data and update_data["notify_news_categories"] is not None:
        invalid = set(update_data["notify_news_categories"]) - ALLOWED_NEWS_CATEGORIES
        if invalid:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid news categories: {sorted(invalid)}. "
                f"Allowed: {sorted(ALLOWED_NEWS_CATEGORIES)}",
            )

    if "notify_sec_categories" in update_data and update_data["notify_sec_categories"] is not None:
        invalid = set(update_data["notify_sec_categories"]) - ALLOWED_SEC_CATEGORIES
        if invalid:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid SEC categories: {sorted(invalid)}. "
                f"Allowed: {sorted(ALLOWED_SEC_CATEGORIES)}",
            )

    for field, value in update_data.items():
        setattr(current_user, field, value)

    await db.flush()
    await db.refresh(current_user)

    return NotificationPreferencesResponse(
        notify_news_enabled=current_user.notify_news_enabled,
        notify_news_impact_high=current_user.notify_news_impact_high,
        notify_news_impact_medium=current_user.notify_news_impact_medium,
        notify_news_categories=current_user.notify_news_categories,
        notify_sec_enabled=current_user.notify_sec_enabled,
        notify_sec_impact_high=current_user.notify_sec_impact_high,
        notify_sec_impact_medium=current_user.notify_sec_impact_medium,
        notify_sec_categories=current_user.notify_sec_categories,
        notify_price_enabled=current_user.notify_price_enabled,
    )


@router.get("/notification-categories", response_model=NotificationCategoriesResponse)
async def get_notification_categories() -> NotificationCategoriesResponse:
    """Return the canonical list of available notification categories (public endpoint)."""
    return NotificationCategoriesResponse(
        news_categories=[NotificationCategoryMeta(**c) for c in _NEWS_CATEGORY_META],
        sec_categories=[NotificationCategoryMeta(**c) for c in _SEC_CATEGORY_META],
    )


# ---------------------------------------------------------------------------
# Email verification endpoints
# ---------------------------------------------------------------------------


@router.post("/send-verification", status_code=status.HTTP_200_OK)
@limiter.limit("3/minute")
async def send_verification_email(
    request: Request,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Send (or resend) an email verification link."""
    _ = request
    if current_user.email_verified:
        return {"message": "Email is already verified."}

    await _send_verification_email(current_user, db)
    return {"message": "Verification email sent."}


@router.get("/verify-email", status_code=status.HTTP_200_OK)
async def verify_email(
    token: str,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Verify email address using a signed token."""
    try:
        payload = decode_email_verification_token(token)
    except (PyJWTError, Exception):
        raise HTTPException(status_code=400, detail="Invalid or expired verification link.")

    user_id = int(payload["sub"])
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=400, detail="Invalid verification link.")

    if user.email_verified:
        return {"message": "Email is already verified."}

    if user.email != payload.get("email"):
        raise HTTPException(status_code=400, detail="Verification link does not match current email.")

    user.email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)
    await db.flush()

    return {"message": "Email verified successfully."}


# ---------------------------------------------------------------------------
# Forgot / Reset password endpoints
# ---------------------------------------------------------------------------


@router.post("/forgot-password", status_code=status.HTTP_200_OK)
@limiter.limit("3/minute")
async def forgot_password(
    request: Request,
    body: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Request a password reset email. Always returns 200 to avoid leaking user existence."""
    _ = request
    from config import settings as _settings

    email = _normalize_email(body.email)
    result = await db.execute(select(User).where(func.lower(User.email) == email))
    user = result.scalar_one_or_none()

    if user is not None:
        raw_token = secrets.token_urlsafe(48)
        token_hash = _hash_reset_token(raw_token)
        expires_at = datetime.now(timezone.utc) + timedelta(seconds=_RESET_TOKEN_EXPIRY_SECONDS)

        db.add(PasswordResetToken(
            user_id=user.id,
            token_hash=token_hash,
            expires_at=expires_at,
        ))

        reset_url = f"{_settings.app_url.rstrip('/')}/reset-password?token={raw_token}"
        await _send_password_reset_email(user, reset_url, db)

    return {"message": "If an account with that email exists, a reset link has been sent."}


@router.post("/reset-password", status_code=status.HTTP_200_OK)
@limiter.limit("5/minute")
async def reset_password(
    request: Request,
    body: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    """Reset a user's password using a one-time token."""
    _ = request
    _validate_password_strength(body.new_password)

    token_hash = _hash_reset_token(body.token)
    result = await db.execute(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == token_hash)
    )
    reset_token = result.scalar_one_or_none()

    if reset_token is None:
        raise HTTPException(status_code=400, detail="Invalid or expired reset link.")

    now = datetime.now(timezone.utc)

    if reset_token.used_at is not None:
        raise HTTPException(status_code=400, detail="This reset link has already been used.")

    expires = reset_token.expires_at
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=timezone.utc)
    if now > expires:
        raise HTTPException(status_code=400, detail="This reset link has expired.")

    user_result = await db.execute(select(User).where(User.id == reset_token.user_id))
    user = user_result.scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=400, detail="Invalid reset link.")

    user.hashed_password = hash_password(body.new_password)
    reset_token.used_at = now
    await db.flush()

    await _send_password_change_confirmation(user, db)

    return {"message": "Password has been reset successfully."}


# ---------------------------------------------------------------------------
# One-click unsubscribe (RFC 8058)
# ---------------------------------------------------------------------------

_UNSUB_VALID_TYPES = {"all", "news", "sec", "price"}

_UNSUB_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Unsubscribed</title>
<style>body{{font-family:sans-serif;display:flex;justify-content:center;padding:60px 20px;background:#f4f4f7;color:#333}}
.card{{max-width:480px;background:#fff;border-radius:8px;padding:32px;box-shadow:0 1px 3px rgba(0,0,0,.08);text-align:center}}
h1{{font-size:20px;margin:0 0 12px}}p{{font-size:14px;color:#666;margin:0 0 20px}}
a{{color:#4f46e5;text-decoration:none}}</style></head>
<body><div class="card"><h1>Unsubscribed</h1>
<p>{message}</p>
<p><a href="{app_url}/profile">Manage notification preferences</a></p>
</div></body></html>"""


async def _handle_unsubscribe(token: str, unsub_type: str, db: AsyncSession) -> str:
    """Core unsubscribe logic shared by GET and POST handlers. Returns HTML."""
    from config import settings as _settings

    if unsub_type not in _UNSUB_VALID_TYPES:
        unsub_type = "all"

    result = await db.execute(
        select(User).where(User.unsubscribe_token == token)
    )
    user = result.scalar_one_or_none()

    if user is None:
        return _UNSUB_HTML.format(
            message="Invalid unsubscribe link.",
            app_url=_settings.app_url.rstrip("/"),
        )

    if unsub_type == "all":
        user.notify_news_enabled = False
        user.notify_sec_enabled = False
        user.notify_price_enabled = False
        msg = "You have been unsubscribed from all email alerts."
    elif unsub_type == "news":
        user.notify_news_enabled = False
        msg = "You have been unsubscribed from news email alerts."
    elif unsub_type == "sec":
        user.notify_sec_enabled = False
        msg = "You have been unsubscribed from SEC filing email alerts."
    elif unsub_type == "price":
        user.notify_price_enabled = False
        msg = "You have been unsubscribed from price threshold email alerts."
    else:
        msg = "Unsubscribe type not recognized."

    await db.flush()

    return _UNSUB_HTML.format(
        message=msg,
        app_url=_settings.app_url.rstrip("/"),
    )


@router.get("/unsubscribe", response_class=HTMLResponse)
async def unsubscribe_get(
    token: str,
    type: str = "all",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """One-click unsubscribe via link in email footer."""
    html = await _handle_unsubscribe(token, type, db)
    return HTMLResponse(content=html)


@router.post("/unsubscribe", response_class=HTMLResponse)
async def unsubscribe_post(
    token: str,
    type: str = "all",
    db: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """RFC 8058 one-click unsubscribe (POST from Gmail/Yahoo)."""
    html = await _handle_unsubscribe(token, type, db)
    return HTMLResponse(content=html)
