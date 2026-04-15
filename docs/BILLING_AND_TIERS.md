# Billing and Tiers

> Last updated: April 2026 (**Calendars** `/calendar` is available to everyone, including unauthenticated visitors; calendar API routes remain no-auth. **Stocksorters** `/stocksorters` and **`GET /api/stocksorters*`** are Pro-only. **Billing:** Stripe webhook deserialises `data.object` to a plain dict (stripe-python 5+ `StripeObject` has no `.get()`); sub-handler failures are logged (Sentry) and the HTTP response is still **200** so Stripe stops retrying. **`POST /api/auth/refresh`** returns **`subscription_tier`** and **`subscription_valid_until`** so NextAuth can sync Pro/Free UI on each token rotation. Confirm-checkout JWT flow unchanged.)

How the subscription system works, including the tier hierarchy, Stripe integration, access control, grace period logic, and session refresh pattern.

---

## Tier Hierarchy

```
Unauthenticated  →  Free (default on registration)  →  Pro ($29.99/mo, 7-day trial)
```

| Tier | Cost | How to reach |
|------|------|-------------|
| **Unauthenticated** | -- | Not logged in. Can only see public pages (landing, login, register, pricing, privacy, terms, **Calendars** `/calendar`, and other routes documented as public in `PAGES_GUIDE.md`). |
| **Free** | $0 | Register an account. Default tier for all new users. |
| **Pro** | $29.99/mo | Subscribe via Stripe Checkout. First subscription includes a 7-day free trial. Pro features include: full screener, news/SEC filings with AI classification, **Stocksorters** (automated sorter signals / `sorter_results`), real-time email alerts (news, SEC filings, price thresholds), portfolio tracker, watchlist, ETF holdings, and yield calculator. **Calendars** (dividend, earnings, economic) are available on the Free tier and to unauthenticated visitors. |

---

## Access Matrix

### Pages

| Page | Unauthenticated | Free | Pro | Admin |
|------|----------------|------|-----|-------|
| Landing (`/`) | Marketing page | Dashboard | Dashboard + news | Dashboard + news |
| Login / Register | Yes | Redirect to `/` | Redirect to `/` | Redirect to `/` |
| Pricing | Yes | Yes | Yes (shows current plan) | Yes |
| Privacy / Terms | Yes | Yes | Yes | Yes |
| Profile | -- | Yes | Yes | Yes |
| Screener | -- | 50-row limit + banner | Full access | Full access |
| Security detail | -- | Yes (no news/filings) | Full access | Full access |
| Stock detail | -- | Yes | Yes | Yes |
| Maps | -- | Yes | Yes | Yes |
| Groups | -- | Yes | Yes | Yes |
| News | -- | Paywall overlay | Full access | Full access |
| SEC Filings | -- | Paywall overlay | Full access | Full access |
| Stocksorters | -- | Paywall overlay | Full access | Full access |
| Calendars | Yes | Yes | Yes | Yes |
| ETF Holdings | -- | Paywall overlay | Full access | Full access |
| Portfolio | -- | Paywall overlay | Full access | Full access |
| Watchlist (Price Alerts) | -- | Paywall overlay | Full access | Full access |
| Yield Calculator | -- | Paywall overlay | Full access | Full access |
| Forgot / Reset Password | Yes | Yes | Yes | Yes |
| Admin | -- | -- | -- | Full access |

### Backend Endpoints

| Endpoint group | No auth | Free | Pro | Admin |
|---------------|---------|------|-----|-------|
| Dashboard (`/api/securities/breadth`, etc.) | Some | Yes | Yes | Yes |
| Auth (`/api/auth/*`) | register, login, categories | Yes | Yes | Yes |
| Billing (`/api/billing/*`) | webhook only | Yes | Yes | Yes |
| Securities (`/api/securities`) | search | Yes | Yes | Yes |
| Comments | list (optional auth) | Yes | Yes | Yes |
| Maps, Groups | Yes | Yes | Yes | Yes |
| ETF Holdings | -- | -- | Yes | Yes |
| Portfolios | -- | -- | Yes | Yes |
| News | -- | -- | Yes | Yes |
| EDGAR / SEC Filings | -- | -- | Yes | Yes |
| Stocksorters (`/api/stocksorters*`) | -- | -- | Yes | Yes |
| Yield Calculator | -- | -- | Yes | Yes |
| Price Alerts (`/api/price-alerts`) | -- | -- | Yes | Yes |
| Calculations (run) | -- | Yes | Yes | Yes |
| Auth (verify, forgot/reset, unsubscribe) | Yes (forgot/reset/verify/unsub) | Yes | Yes | Yes |
| Admin (`/api/admin/*`) | -- | -- | -- | Yes |

---

## Stripe Integration

### Environment Variables

| Variable | Purpose |
|----------|---------|
| `STRIPE_SECRET_KEY` | Server-side API calls. When absent, billing is disabled and all authenticated users are treated as Pro. |
| `STRIPE_PUBLISHABLE_KEY` | Stored in config for reference (not currently used client-side). |
| `STRIPE_WEBHOOK_SECRET` | Validates incoming webhook signatures (`whsec_...`). |
| `STRIPE_PRO_PRICE_ID` | The Stripe Price ID for the Pro subscription (`price_...`). |

### Checkout Flow

```mermaid
sequenceDiagram
    participant U as User (Browser)
    participant FE as Frontend
    participant BE as Backend
    participant S as Stripe

    U->>FE: Click "Start 7-day free trial" or "Upgrade to Pro"
    FE->>BE: POST /api/billing/create-checkout-session
    Note over BE: Creates Stripe Customer if needed<br/>(stores stripe_customer_id on User)
    BE->>S: stripe.checkout.sessions.create()<br/>mode=subscription, trial=7 days,<br/>allow_promotion_codes=true
    S-->>BE: { url: "https://checkout.stripe.com/..." }
    BE-->>FE: { checkout_url: "..." }
    FE->>U: window.location.href = checkout_url

    U->>S: Complete payment on Stripe Checkout
    S-->>U: Redirect to /pricing?success=true&session_id=cs_xxx

    par Webhook (async)
        S->>BE: POST /api/billing/webhook<br/>event: checkout.session.completed
        BE->>BE: Lookup user by stripe_customer_id<br/>Set tier=pro, store subscription_id, valid_until
    end

    U->>FE: /pricing?session_id=cs_xxx
    FE->>BE: POST /api/billing/confirm-checkout-session { session_id }
    BE->>S: Retrieve checkout session + subscription
    BE->>BE: Update user tier=pro, valid_until
    BE-->>FE: { subscription_tier, subscription_valid_until, access_token }
    FE->>FE: session.update({ subscriptionTier, accessToken })
    Note over FE: NextAuth JWT updated —<br/>UI immediately reflects Pro
```

**Key details:**
- The checkout session uses `subscription_data.trial_period_days = 7` for first-time subscribers.
- `allow_promotion_codes = true` enables discount codes at checkout.
- Success URL includes `{CHECKOUT_SESSION_ID}` template for the confirm flow.
- Cancel URL redirects back to `/pricing?canceled=true`.
- The Stripe Customer is created lazily on first checkout and reused for subsequent checkouts.

### Customer Portal

Users manage their subscription (cancel, update payment method, view invoices) via the Stripe Customer Portal:

1. User clicks "Manage subscription" on `/profile`
2. Frontend calls `GET /api/billing/portal-session`
3. Backend creates a portal session with `return_url = /profile`
4. Frontend redirects to the portal URL
5. User returns to `/profile` after changes
6. Subsequent webhook events sync any changes to the database

### Webhook Events

The webhook endpoint (`POST /api/billing/webhook`) validates the `stripe-signature` header and handles these events:

| Event | Action |
|-------|--------|
| `checkout.session.completed` | Set user to Pro, store `stripe_subscription_id` and `subscription_valid_until` |
| `customer.subscription.updated` | Sync tier based on subscription status: `active`/`trialing` → Pro, anything else → Free. Update `subscription_valid_until`. |
| `invoice.paid` | Keep user at Pro, update `subscription_valid_until` from invoice line period end |
| `customer.subscription.deleted` | Downgrade to Free, clear `stripe_subscription_id` and `subscription_valid_until` |
| `invoice.payment_failed` | **No downgrade** -- logged only. Grace period handles continued access. |

All other event types are logged at debug level and ignored.

**Handler implementation:** After signature verification, the webhook converts `event["data"]["object"]` to a Python **`dict`** (`json.loads(str(...))`) before calling sub-handlers. That avoids **`AttributeError: get`** on **`StripeObject`** instances returned by **`stripe.Webhook.construct_event`** in stripe-python 5+. Each sub-handler invocation is wrapped so unexpected errors are **`logger.exception`**’d (and appear in Sentry) while the HTTP response remains **`{"status":"ok"}`** with status **200** — Stripe treats the delivery as successful and does not spin on retries. For `checkout.session.completed`, subscription retrieval from Stripe runs in **`asyncio.to_thread`** so the sync HTTP client does not block the FastAPI event loop.

### Subscription period end (`current_period_end` vs `trial_end`)

Stripe subscription objects do not always include `current_period_end` when the subscription is **trialing** or when the Python Stripe SDK returns a **minimal** object (missing keys raise `AttributeError` on access). The backend therefore:

1. Reads period end safely (no bare `sub.current_period_end` on SDK objects).
2. Uses **`current_period_end` first**, then falls back to **`trial_end`** when building `subscription_valid_until` (confirm route, webhooks, and `customer.subscription.updated` payloads).
3. If the period end is still unknown when upgrading to Pro (e.g. retrieve error), sets **`subscription_valid_until` to now + 30 days** and logs a warning so the column is never left `NULL` for a Pro row while Stripe data is catching up.

This matches production behavior where trialing checkouts could previously 500 on `confirm-checkout-session` if `current_period_end` was absent.

---

## Grace Period

When a Pro subscription expires (cancellation or payment failure), users are not immediately downgraded. A **3-day grace period** allows continued Pro access.

### Backend Implementation (`User.effective_tier`)

```python
GRACE_PERIOD_DAYS = 3

@property
def effective_tier(self) -> str:
    if self.subscription_tier != "pro":
        return self.subscription_tier
    # Pro with no end date yet (e.g. checkout race) — treat as Pro until a date exists.
    if self.subscription_valid_until is None:
        return "pro"
    now = datetime.now(timezone.utc)
    expires = self.subscription_valid_until
    if now > expires + timedelta(days=GRACE_PERIOD_DAYS):
        return "free"
    return "pro"
```

The `require_tier("pro")` dependency in `auth.py` uses `user.effective_tier`, not `user.subscription_tier`. When a Pro request is denied for insufficient tier, the backend logs a **warning** with stored tier, `subscription_valid_until`, effective tier, and required tier (useful when debugging 403s in production).

### Frontend Implementation (`useSubscription`)

```typescript
const GRACE_PERIOD_MS = 3 * 24 * 60 * 60 * 1000; // 3 days

if (effectiveTier === "pro" && validUntilRaw) {
    const expiresAt = new Date(validUntilRaw).getTime();
    if (Date.now() > expiresAt + GRACE_PERIOD_MS) {
        effectiveTier = "free";
    }
}
```

Both sides apply the same 3-day window so the UI and API agree on access.

---

## Session Refresh Pattern

After a successful Stripe Checkout, the user's session needs to reflect their new Pro tier immediately. This happens through a two-step confirm flow:

1. **Stripe redirects** to `/pricing?success=true&session_id=cs_xxx`
2. **Frontend calls** `POST /api/billing/confirm-checkout-session` with the session ID
3. **Backend retrieves** the Stripe session and subscription, updates the user's tier in the database, and returns **`subscription_tier`**, **`subscription_valid_until`**, and a **fresh `access_token`** (JWT) reflecting the new subscription fields
4. **Frontend calls** `session.update({ subscriptionTier, subscriptionValidUntil, accessToken })` which triggers NextAuth's `jwt` callback with `trigger === "update"`
5. **NextAuth updates** the session cookie with the new tier and bearer token, which propagates to all components via `useSession()`

This avoids requiring a full page reload or re-login after purchase.

**Ongoing browser sessions (not Stripe):** Day-to-day access-token and refresh-token renewal for logged-in users is described in **`docs/ARCHITECTURE.md`** (Authentication Flow) and **`docs/ENV_REFERENCE.md`** (`JWT_*` variables). On each successful **`POST /api/auth/refresh`**, the backend returns **`subscription_tier`** (effective tier, including grace period) and **`subscription_valid_until`**; the NextAuth JWT callback in **`frontend/src/auth.ts`** writes those into the encrypted session cookie so **`useSubscription()`** and paywalls stay aligned with the database even if the user never hits **`confirm-checkout-session`** (e.g. webhook-only upgrade) or **`session.update`** missed a race. Users can still sign out and back in to force a full resync immediately.

The `confirm-checkout-session` endpoint validates ownership by checking the Stripe Customer's `metadata.user_id` field. This prevents one user from confirming another user's checkout session. If the user already has a `stripe_customer_id`, it must match the session's customer directly.

---

## Local Development Without Stripe

When `STRIPE_SECRET_KEY` is not set (or empty), the billing system degrades gracefully:

- `require_tier("pro")` passes all authenticated users as Pro
- Billing API endpoints return 503 ("Billing is not configured")
- The `useSubscription()` hook uses the tier from the session (which stays `free` since no upgrade can happen)
- Free-tier users see paywall overlays on Pro pages, but the backend doesn't enforce tier gating

**Production safety:** When `SENTRY_ENVIRONMENT=production` and `STRIPE_SECRET_KEY` is not set, Pro endpoints return 503 instead of bypassing the paywall. This prevents accidental free access in production.

This allows full Pro feature development without Stripe credentials. To test the billing flow locally:

1. Set `STRIPE_SECRET_KEY`, `STRIPE_PUBLISHABLE_KEY`, `STRIPE_WEBHOOK_SECRET`, and `STRIPE_PRO_PRICE_ID` in `backend/.env`
2. Run `stripe listen --forward-to localhost:8000/api/billing/webhook`
3. Copy the webhook signing secret to `STRIPE_WEBHOOK_SECRET`
4. Use Stripe test card `4242 4242 4242 4242` for checkout

---

## Admin Override

Admins can override any user's subscription tier via:

```
PUT /api/admin/users/{user_id}/subscription
{ "subscription_tier": "pro", "subscription_valid_until": "2027-01-01T00:00:00Z" }
```

This directly sets the tier and validity date in the database, bypassing Stripe. Useful for granting complimentary Pro access or debugging.

---

## Database Fields

The subscription state is stored on the `users` table:

| Column | Type | Purpose |
|--------|------|---------|
| `subscription_tier` | String(20) | Stored tier: `free` or `pro` |
| `stripe_customer_id` | String(50), unique | Stripe Customer ID (`cus_...`). Created on first checkout. One-to-one with users. |
| `stripe_subscription_id` | String(50) | Stripe Subscription ID (`sub_...`). Cleared on deletion. |
| `subscription_valid_until` | DateTime(tz) | Current period end from Stripe. Used for grace period calculation. |

The `effective_tier` property (not a column) combines `subscription_tier` and `subscription_valid_until` with the grace period logic.

---

## Frontend Components

| Component | File | Purpose |
|-----------|------|---------|
| `useSubscription()` | `frontend/src/hooks/useSubscription.ts` | Hook returning `{ tier, isPro, isFree, isAuthenticated }` with grace period |
| `PaywallOverlay` | `frontend/src/components/PaywallOverlay.tsx` | Full-page overlay prompting upgrade or registration |
| `ScreenerPaywallBanner` | `frontend/src/components/ScreenerPaywallBanner.tsx` | Inline banner on screener for free-tier upgrade prompt |
| `billingClient.ts` | `frontend/src/lib/billingClient.ts` | `startCheckout()`, `openBillingPortal()`, `confirmCheckoutSession()` |
| Header nav | `frontend/src/components/Header.tsx` | Pro-only nav links shown with lock icon for free users |

The `PaywallOverlay` component detects whether the user has used their trial (past `subscriptionValidUntil`) and shows either "Start 7-day free trial" or "Upgrade to Pro" accordingly.
