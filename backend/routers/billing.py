"""
Billing API router.

Track 7: Stripe integration endpoints.
  POST /api/billing/create-checkout-session — start a Stripe Checkout flow
  GET  /api/billing/portal-session          — open the Stripe Customer Portal
  POST /api/billing/webhook                 — receive and process Stripe webhook events
"""

from __future__ import annotations

import asyncio
import json as _json
import logging
from datetime import datetime, timedelta, timezone

import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import create_access_token, get_current_user
from config import settings
from database import get_db
from models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/billing", tags=["billing"])

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _get_stripe_client() -> stripe.StripeClient:
    secret_key = settings.stripe_secret_key or ""
    if not secret_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing is not configured.",
        )
    return stripe.StripeClient(secret_key)


def _get_frontend_url() -> str:
    origins = settings.allowed_origins
    if origins:
        return origins[0].rstrip("/")
    return "http://localhost:3000"


def _ts_to_datetime(ts: int | None) -> datetime | None:
    if ts is None:
        return None
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def _stripe_subscription_period_end_ts(sub: object) -> int | None:
    """Period end from a Stripe Subscription object.

    StripeObject omits unknown keys; attribute access raises AttributeError.
    Trialing subscriptions sometimes omit ``current_period_end`` until the
    first period is finalized; ``trial_end`` is a usable fallback.
    """
    for attr in ("current_period_end", "trial_end"):
        ts = getattr(sub, attr, None)
        if ts is not None:
            return int(ts)
    return None


def _subscription_dict_period_end_ts(obj: dict) -> int | None:
    """Period end from webhook JSON (e.g. customer.subscription.updated)."""
    for key in ("current_period_end", "trial_end"):
        ts = obj.get(key)
        if ts is not None:
            return int(ts)
    return None


# ---------------------------------------------------------------------------
# Response schemas
# ---------------------------------------------------------------------------

class CheckoutSessionResponse(BaseModel):
    checkout_url: str


class PortalSessionResponse(BaseModel):
    portal_url: str


class ConfirmCheckoutRequest(BaseModel):
    session_id: str


class ConfirmCheckoutResponse(BaseModel):
    subscription_tier: str
    subscription_valid_until: datetime | None
    access_token: str
    expires_in: int


# ---------------------------------------------------------------------------
# POST /api/billing/create-checkout-session
# ---------------------------------------------------------------------------

@router.post(
    "/create-checkout-session",
    response_model=CheckoutSessionResponse,
    summary="Create a Stripe Checkout session for the Pro subscription",
)
async def create_checkout_session(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> CheckoutSessionResponse:
    sc = _get_stripe_client()
    price_id = settings.stripe_pro_price_id or ""
    if not price_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Stripe price ID is not configured.",
        )

    frontend_url = _get_frontend_url()

    # Create or reuse the Stripe customer for this user.
    customer_id = current_user.stripe_customer_id
    if not customer_id:
        customer = sc.customers.create(
            params={
                "email": current_user.email,
                "metadata": {"user_id": str(current_user.id)},
            }
        )
        customer_id = customer.id
        current_user.stripe_customer_id = customer_id
        db.add(current_user)
        await db.commit()

    session = sc.checkout.sessions.create(
        params={
            "mode": "subscription",
            "customer": customer_id,
            "line_items": [{"price": price_id, "quantity": 1}],
            "subscription_data": {"trial_period_days": 7},
            "allow_promotion_codes": True,
            "success_url": (
                f"{frontend_url}/pricing?success=true&session_id={{CHECKOUT_SESSION_ID}}"
            ),
            "cancel_url": f"{frontend_url}/pricing?canceled=true",
        }
    )

    return CheckoutSessionResponse(checkout_url=session.url or "")


# ---------------------------------------------------------------------------
# GET /api/billing/portal-session
# ---------------------------------------------------------------------------

@router.get(
    "/portal-session",
    response_model=PortalSessionResponse,
    summary="Create a Stripe Customer Portal session",
)
async def portal_session(
    current_user: User = Depends(get_current_user),
) -> PortalSessionResponse:
    if not current_user.stripe_customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No billing account found for this user.",
        )

    sc = _get_stripe_client()
    frontend_url = _get_frontend_url()

    session = sc.billing_portal.sessions.create(
        params={
            "customer": current_user.stripe_customer_id,
            "return_url": f"{frontend_url}/profile",
        }
    )

    return PortalSessionResponse(portal_url=session.url)


@router.post(
    "/confirm-checkout-session",
    response_model=ConfirmCheckoutResponse,
    summary="Confirm checkout success by session id",
)
async def confirm_checkout_session(
    body: ConfirmCheckoutRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> ConfirmCheckoutResponse:
    sc = _get_stripe_client()
    session = sc.checkout.sessions.retrieve(body.session_id)

    customer_id: str | None = session.customer
    if not customer_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Checkout session has no customer.",
        )

    # Guard against confirming another user's checkout session.
    if current_user.stripe_customer_id:
        if current_user.stripe_customer_id != customer_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Checkout session does not belong to the current user.",
            )
    else:
        customer_obj = sc.customers.retrieve(customer_id)
        metadata_user_id = (customer_obj.metadata or {}).get("user_id")
        if metadata_user_id != str(current_user.id):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Checkout session does not belong to the current user.",
            )

    subscription_id: str | None = session.subscription
    valid_until: datetime | None = None
    cpe_raw: int | None = None
    if subscription_id:
        sub = sc.subscriptions.retrieve(subscription_id)
        period_ts = _stripe_subscription_period_end_ts(sub)
        cpe_raw = getattr(sub, "current_period_end", None)
        sub_status: str = sub.status or ""
        valid_until = _ts_to_datetime(period_ts)
        if sub_status not in ("active", "trialing"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Subscription is not active.",
            )
    else:
        valid_until = None

    logger.info(
        "User %d confirm-checkout: session.subscription=%r sub.current_period_end=%r valid_until=%r",
        current_user.id,
        subscription_id,
        cpe_raw if subscription_id else "N/A",
        valid_until,
    )
    if valid_until is None:
        valid_until = datetime.now(timezone.utc) + timedelta(days=30)
        logger.warning(
            "User %d: subscription_valid_until was None after checkout, "
            "falling back to 30 days from now",
            current_user.id,
        )

    current_user.stripe_customer_id = customer_id
    current_user.subscription_tier = "pro"
    current_user.stripe_subscription_id = subscription_id
    current_user.subscription_valid_until = valid_until
    db.add(current_user)
    await db.commit()

    fresh_token, expires_in = create_access_token(current_user)
    logger.info("User %d confirmed checkout session %s", current_user.id, body.session_id)
    return ConfirmCheckoutResponse(
        subscription_tier=current_user.subscription_tier,
        subscription_valid_until=current_user.subscription_valid_until,
        access_token=fresh_token,
        expires_in=expires_in,
    )


# ---------------------------------------------------------------------------
# POST /api/billing/webhook
# ---------------------------------------------------------------------------

@router.post(
    "/webhook",
    status_code=status.HTTP_200_OK,
    summary="Stripe webhook receiver",
)
async def stripe_webhook(
    request: Request,
    db: AsyncSession = Depends(get_db),
    stripe_signature: str | None = Header(default=None, alias="stripe-signature"),
) -> dict[str, str]:
    webhook_secret = settings.stripe_webhook_secret or ""
    if not webhook_secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook secret not configured.",
        )

    payload = await request.body()

    try:
        event = stripe.Webhook.construct_event(
            payload, stripe_signature or "", webhook_secret
        )
    except stripe.error.SignatureVerificationError as exc:
        logger.warning("Stripe webhook signature verification failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook signature.",
        ) from exc
    except Exception as exc:
        logger.warning("Stripe webhook parse error: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Webhook payload error.",
        ) from exc

    event_type: str = event["type"]
    # Normalize StripeObject → plain dict so all handlers can safely use .get().
    # In stripe-python 5+, construct_event returns typed StripeObject instances
    # that do not expose a .get() method; StripeObject.__str__ serialises to JSON.
    data_object: dict = _json.loads(str(event["data"]["object"]))

    try:
        if event_type == "checkout.session.completed":
            await _handle_checkout_completed(db, data_object)

        elif event_type == "customer.subscription.updated":
            await _handle_subscription_updated(db, data_object)

        elif event_type == "invoice.paid":
            await _handle_invoice_paid(db, data_object)

        elif event_type == "customer.subscription.deleted":
            await _handle_subscription_deleted(db, data_object)

        elif event_type == "invoice.payment_failed":
            # Do NOT downgrade — grace period handled by effective_tier property.
            logger.info(
                "invoice.payment_failed for customer %s — grace period in effect",
                data_object.get("customer"),
            )

        else:
            logger.debug("Unhandled Stripe event type: %s", event_type)

    except Exception as exc:
        # Log the full traceback but still return 200 so Stripe stops retrying.
        # The error is captured by Sentry and visible in structured logs.
        logger.exception(
            "Webhook sub-handler error for event_type=%s event_id=%s: %s",
            event_type,
            event.get("id"),
            exc,
        )

    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Webhook sub-handlers
# ---------------------------------------------------------------------------

async def _lookup_user_by_customer(
    db: AsyncSession, customer_id: str
) -> User | None:
    result = await db.execute(
        select(User).where(User.stripe_customer_id == customer_id)
    )
    return result.scalar_one_or_none()


async def _handle_checkout_completed(db: AsyncSession, session_obj: dict) -> None:
    customer_id: str | None = session_obj.get("customer")
    subscription_id: str | None = session_obj.get("subscription")

    if not customer_id:
        return

    user = await _lookup_user_by_customer(db, customer_id)
    if not user:
        logger.warning("checkout.session.completed: no user for customer %s", customer_id)
        return

    # Retrieve the subscription to get current_period_end.
    # Use asyncio.to_thread to avoid blocking the event loop with a sync HTTP call.
    valid_until: datetime | None = None
    if subscription_id:
        secret_key = settings.stripe_secret_key or ""
        sc = stripe.StripeClient(secret_key)
        try:
            sub = await asyncio.to_thread(sc.subscriptions.retrieve, subscription_id)
            period_ts = _stripe_subscription_period_end_ts(sub)
            valid_until = _ts_to_datetime(period_ts)
        except Exception as exc:
            logger.warning("Could not retrieve subscription %s: %s", subscription_id, exc)

    if valid_until is None:
        valid_until = datetime.now(timezone.utc) + timedelta(days=30)
        logger.warning(
            "User %d: subscription_valid_until was None after checkout webhook, "
            "falling back to 30 days from now",
            user.id,
        )

    user.subscription_tier = "pro"
    user.stripe_subscription_id = subscription_id
    user.subscription_valid_until = valid_until
    db.add(user)
    await db.commit()
    logger.info("User %d upgraded to pro via checkout", user.id)


async def _handle_subscription_updated(db: AsyncSession, obj: dict) -> None:
    customer_id: str | None = obj.get("customer")
    if not customer_id:
        return

    user = await _lookup_user_by_customer(db, customer_id)
    if not user:
        return

    sub_status: str = obj.get("status", "")
    period_ts = _subscription_dict_period_end_ts(obj)
    valid_until = _ts_to_datetime(period_ts)

    if sub_status in ("active", "trialing"):
        user.subscription_tier = "pro"
    else:
        user.subscription_tier = "free"

    user.subscription_valid_until = valid_until
    db.add(user)
    await db.commit()
    logger.info(
        "User %d subscription updated: status=%s valid_until=%s",
        user.id, sub_status, valid_until,
    )


async def _handle_subscription_deleted(db: AsyncSession, obj: dict) -> None:
    customer_id: str | None = obj.get("customer")
    if not customer_id:
        return

    user = await _lookup_user_by_customer(db, customer_id)
    if not user:
        return

    user.subscription_tier = "free"
    user.stripe_subscription_id = None
    user.subscription_valid_until = None
    db.add(user)
    await db.commit()
    logger.info("User %d downgraded to free (subscription deleted)", user.id)


async def _handle_invoice_paid(db: AsyncSession, obj: dict) -> None:
    customer_id: str | None = obj.get("customer")
    if not customer_id:
        return

    user = await _lookup_user_by_customer(db, customer_id)
    if not user:
        return

    # invoice.paid indicates the subscription is in good standing; never downgrade here.
    user.subscription_tier = "pro"

    lines = obj.get("lines", {})
    data = lines.get("data") if isinstance(lines, dict) else None
    if isinstance(data, list) and data:
        first_line = data[0]
        if isinstance(first_line, dict):
            period = first_line.get("period")
            if isinstance(period, dict):
                user.subscription_valid_until = _ts_to_datetime(period.get("end"))

    db.add(user)
    await db.commit()
    logger.info("User %d invoice paid processed", user.id)
