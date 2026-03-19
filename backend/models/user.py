"""
User model.

Step 8.9: user accounts for authentication and subscription management.
M40: added notification preference columns.
Email: added email_verified, email_verified_at, unsubscribe_token (Phase 2, Step 2.2).
"""

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import Boolean, DateTime, String, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

GRACE_PERIOD_DAYS = 3


class User(Base):
    """User account. One row per registered user."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    is_admin: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )
    subscription_tier: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="free",
        server_default=text("'free'"),
    )
    stripe_customer_id: Mapped[str | None] = mapped_column(String(50), nullable=True, unique=True)
    stripe_subscription_id: Mapped[str | None] = mapped_column(String(50), nullable=True)
    subscription_valid_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # ---- Email verification & unsubscribe ----
    email_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    unsubscribe_token: Mapped[str] = mapped_column(
        String(36),
        nullable=False,
        default=lambda: str(uuid.uuid4()),
        server_default=text("gen_random_uuid()::text"),
        unique=True,
    )

    # ---- Market-Moving News Alert preferences (M40) ----
    notify_news_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    notify_news_impact_high: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    notify_news_impact_medium: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    notify_news_categories: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )

    # ---- SEC Filing Alert preferences (M40) ----
    notify_sec_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    notify_sec_impact_high: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    notify_sec_impact_medium: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    notify_sec_categories: Mapped[list[str] | None] = mapped_column(
        ARRAY(String), nullable=True
    )

    # ---- Price Alert preferences (M40) ----
    notify_price_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )

    @property
    def effective_tier(self) -> str:
        """Return the active subscription tier, accounting for a grace period.

        If the subscription expired more than GRACE_PERIOD_DAYS ago the user is
        treated as free, otherwise the stored tier is returned unchanged.

        When subscription_valid_until is NULL but tier is pro, we treat the user
        as pro — this covers the brief window after checkout before Stripe sends
        the subscription.updated webhook with the period_end date.
        """
        if self.subscription_tier != "pro":
            return self.subscription_tier
        if self.subscription_valid_until is None:
            return "pro"
        now = datetime.now(timezone.utc)
        expires = self.subscription_valid_until
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if now > expires + timedelta(days=GRACE_PERIOD_DAYS):
            return "free"
        return "pro"
