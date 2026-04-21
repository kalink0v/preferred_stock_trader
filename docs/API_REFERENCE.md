# API Reference

> Last updated: April 2026 (**Pre-market report & blog API:** job **`generate_pre_market_report`** upserts **`pre_market_reports`**; public **`GET /api/reports`**, **`GET /api/reports/latest`**, **`GET /api/reports/{slug}`**, **`GET /api/blog`**, **`GET /api/blog/{slug}`**; admin manual posts **`POST` / `PUT` / `DELETE /api/admin/blog`** — **internal / dormant** for the current product UI (implemented in **`backend/routers/reports.py`**, not `admin.py`). **SEC latency / EDGAR RSS:** `POST /api/admin/sync-cik-mappings` backfills `securities.cik` from SEC `company_tickers.json` for EDGAR RSS filtering; scheduled jobs `poll_edgar_rss_2min` + `sync_cik_mappings_daily` log as `edgar_rss_poll` / `sync_cik_mappings`. **SEC accession dedupe (storage):** `sec_filing_classifications.accession_number` collapses the same filing whether it was ingested via FMP `finalLink` or EDGAR Atom index URL; **`symbol`** on **`GET /api/sec-filings/*`** reflects the merged row (parent common when `securities.common_stock_symbol` is set on the issuer). **`accession_number`** is not returned by these public routes (internal dedupe key). **News impact:** **`keyword_prefilter`** may set **`impact_level=low`** with **`matched_categories`** containing **`earnings_date_announcement`** for wire copy that only schedules an earnings release or call (no LLM); LLM-classified press releases use the same canonical **`impact_category`** with stricter **high/medium** (plausible price move on common and/or preferreds). **Stocksorters (Pro):** `GET /api/stocksorters`, `/families`, `/summary`, `/symbol/{symbol}` — persisted `sorter_results`; sorters include **`new_ipo`**, **behavioral** (`active_buying`, `active_selling`, `range_chop`, `abnormal_price`), and **event-driven** (`unusual_vol_news`, `unusual_vol_no_news`, `sec_filing_reaction`). Engine applies **mutual exclusion:** securities in **`range_chop`** do not retain **`active_buying`**, **`active_selling`**, or **`abnormal_price`** in `sorter_results` (those matches are removed before upsert); **`abnormal_price`** is also removed when **`active_buying`** / **`active_selling`** matched **unless** **`reasons`** include a **52w** break. **`active_buying`** / **`active_selling`** use **`fetch_prices`**-fed **`price_history`** OHLC: **hybrid gate** = intraday position **or** signed **z-score** (**≥ +1σ** buy, **≤ −1σ** sell) vs ~**20-day** returns, plus **volume / avg_volume_10d ≥ 0.7** and **ex-div** dollar adjustment to **`last`** when applicable. **`abnormal_price`** uses **ex-div-adjusted** **`change_pct`**, **≥ 3σ** outliers, and **self-derived** prior-day **52w** breaks (see Stocksorters section below). Jobs: `run_stocksorters_daily` Mon–Fri 8:15 AM ET; `run_stocksorters_market_hours` Mon–Fri when FMP is configured. **SEC structured facts:** `GET /api/sec-filings/{id}` includes optional **`listing_status`** (compact token: e.g. `unlisted`, `listed:NYSE:ABC-J`, `delisting_intent`), **`key_dates`** (JSON array of `{label, date, time?}` for tender expiration, early tender, withdrawal, redemption, etc.), and **`tender_details`** (string-keyed map: tender price, early premium, pro-ration, minimum condition, post-tender listing). Values come from **regex pre-extraction** in `sec_filing_classifier._extract_deterministic_flags` (injected into the LLM prompt and backstopped onto the parsed result) plus the LLM JSON. Alembic revision **`b5c8d1e2f3a4`** adds the backing columns on **`sec_filing_classifications`**. **Manual backfill:** `python scripts/backfill_enhanced_sec_summaries.py` from **`backend/`** (`--dry-run`, `--limit`, `--symbol`, `--days`, `--impact`) re-runs **`classify_sec_filing`** on recent high/medium rows without changing stored **`impact_level`** / **`impact_category`**.

**SEC/news classification improvements:** `GET /api/sec-filings/{id}` includes `filing_excerpt` (truncated `filing_content_cache`); `GET /api/news/{id}` includes `classified_by` and `article_content` (wire body up to ~8k chars; usually populated when **`classify_news`** fetches the wire page—**`fetch_news`** leaves **`article_content` null**); admin enrich-summary endpoints; `classification_id` on `GET /api/edgar/filings` filing items; **admin securities:** `PUT /api/admin/securities/{symbol}` supports ticker rename (mixed-case preserved), duplicate symbol **409**; `DELETE /api/admin/securities/{symbol}` removes a security (child rows cascade); admin **50** routes; **`POST /api/contact`** (public contact form → Resend); total **134** API routes: 131 router + 3 utility; dashboard router has 11 routes; **etf-holdings** router has 7 routes; **reports** router has 8 routes; **ETF flows / holdings:** `GET /api/dashboard/etf-flows-summary` (`include_cash`, cash-aware aggregates + `net_flows` / `sector_rotation` / `cash_activity`); `GET /api/etf-holdings/{etf}/summary`; holdings rows include **`is_cash`** and share deltas; changelog supports **`limit` / `offset` / `exclude_cash` / `has_more`**)

> **Billing / auth:** `POST /api/billing/webhook` normalises Stripe event payloads to plain dicts (stripe-python 5+ `StripeObject`); handler errors log and the route still returns **200**. `POST /api/auth/refresh` includes **`subscription_tier`** and **`subscription_valid_until`** for NextAuth JWT sync.

All backend endpoints are served by FastAPI under the `/api` prefix. This document lists every endpoint grouped by router with auth requirements, tier restrictions, parameters, and response models.

**Auth legend:**

- **None** -- no authentication needed
- **Auth** -- requires a valid Bearer **access** JWT (`get_current_user`; must include claim `typ: "access"` when present; legacy tokens without `typ` still accepted)
- **Optional** -- returns additional data when authenticated (`get_optional_current_user`)
- **Pro** -- requires authentication AND Pro subscription (`require_tier("pro")`)
- **Admin** -- requires authentication AND `is_admin = true` (`require_admin`)

---

## Table of Contents

1. [Dashboard (11 endpoints)](#dashboard)
2. [Auth (13 endpoints)](#auth)
3. [Billing (4 endpoints)](#billing)
4. [Contact (1 endpoint)](#contact)
5. [Securities (6 endpoints)](#securities)
6. [Comments (4 endpoints)](#comments)
7. [Calculations (1 endpoint)](#calculations)
8. [ETF Holdings (7 endpoints)](#etf-holdings)
9. [Portfolios (8 endpoints)](#portfolios)
10. [Price Alerts (4 endpoints)](#price-alerts)
11. [News (4 endpoints)](#news)
12. [EDGAR / SEC Filings (3 endpoints)](#edgar)
13. [Stocksorters (4 endpoints)](#stocksorters)
14. [Yield Calculator (1 endpoint)](#yield-calculator)
15. [Maps (1 endpoint)](#maps)
16. [Groups (1 endpoint)](#groups)
17. [Reports & Blog (8 endpoints)](#reports--blog)
18. [Admin (50 endpoints)](#admin)
19. [Utility (3 endpoints)](#utility)

**Total: 134 endpoints** (131 router + 3 utility)

---

## Dashboard

Router prefix: `/api` | Tag: `dashboard` | File: `backend/routers/dashboard.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/stocks/{symbol}` | None | OHLCV chart + current quote for benchmark symbols (PFF, SPY, TLT) |
| GET | `/api/securities/breadth` | None | Market breadth: advance/decline ratio, 52-week highs/lows, SMA20/200 |
| GET | `/api/securities/top` | None | Top movers: gainers, losers, or unusual volume |
| GET | `/api/dividends/upcoming` | None | Nearest upcoming ex-dividend dates |
| GET | `/api/calendar/dividends` | None | Monthly dividend calendar |
| GET | `/api/calendar/earnings` | None | Nearest upcoming earnings reports for parent companies |
| GET | `/api/calendar/earnings/month` | None | Monthly earnings calendar |
| GET | `/api/calendar/economic` | None | Monthly economic calendar grouped by date for Calendars page |
| GET | `/api/benchmarks` | None | Latest benchmark rates in dashboard order (SOFR, SOFR3M, TY5Y, TY10Y, PRIME when present) |
| GET | `/api/economic-calendar` | None | Upcoming macro economic events for the Home dashboard widget |
| GET | `/api/dashboard/etf-flows-summary` | Auth | Cross-ETF activity summary for the ETF Flows home widget |

### Parameters

**GET /api/stocks/{symbol}**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `symbol` | path | required | Ticker symbol (e.g. PFF, SPY, TLT) |
| `full` | query bool | `false` | If true, return extended history |

When `full=false`, the response is cached briefly for dashboard benchmark cards. `candles` include per-day `volume` alongside OHLC data, which is used by the Home page benchmark volume overlay.

**GET /api/securities/top**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `category` | query string | `"gainers"` | One of: `gainers`, `losers`, `unusual_volume` |
| `limit` | query int | `10` | 1--50 |

**GET /api/dividends/upcoming**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `days_ahead` | query int | `30` | 1--365 |
| `limit` | query int | `10` | 1--50 |

**GET /api/calendar/dividends**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `year` | query int | required | 2000--2100 |
| `month` | query int | required | 1--12 |

**GET /api/calendar/earnings**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | query int | `10` | 1--50 |

**GET /api/calendar/earnings/month**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `year` | query int | required | 2000--2100 |
| `month` | query int | required | 1--12 |

**GET /api/calendar/economic**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `year` | query int | required | 2000--2100 |
| `month` | query int | required | 1--12 |

Returns monthly macro economic events grouped by date. Powers the Calendars page Economic Calendar tab. Response shape: `{ year, month, events }` where `events` is a map of `YYYY-MM-DD` to arrays of event objects with `time`, `event`, `country`, `currency`, `previous`, `estimate`, `actual`, `change`, `impact`, and `change_percentage`. Within each day, US events are sorted first, and `change` / `change_percentage` are derived from `actual` vs `estimate` when both values are present.

**GET /api/economic-calendar**

No parameters.

Returns the upcoming Home dashboard economic feed. Response shape: `EconomicEventItem[]` where each item includes `date`, `time`, `event`, `country`, `currency`, `previous`, `estimate`, `actual`, `change`, `impact`, and `change_percentage`. The feed prioritizes US events, keeps only near-term relevant events, and is cached briefly for dashboard performance.

**GET /api/dashboard/etf-flows-summary**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `include_cash` | query bool | `false` | When `false`, cash-equivalent holdings are excluded from headline counts, consensus, `top_movers`, `net_flows`, and `sector_rotation`; `cash_activity` still surfaces per-ETF cash ticker moves. When `true`, cash is included in those aggregates. |

Cross-ETF activity comparing the **latest two** snapshot dates found in `etf_holdings` (across **PFF, PGX, FPE, PGF, VRP**). Response shape:

- `report_date`, `prev_date` — ISO date strings for the latest snapshot and the prior snapshot (or `null` if only one snapshot exists).
- `net_activity`: `added`, `removed`, `increased`, `decreased` (counts of securities), `increased_shares`, `decreased_shares` (total share volumes for increased/decreased lines).
- `top_movers`: `{ symbol, company_name, etf_symbol, shares_delta, direction }` with `direction` ∈ `increased` \| `decreased`.
- `consensus`: `{ symbol, company_name, accumulating_etfs, reducing_etfs, net_direction }` with `net_direction` ∈ `accumulating` \| `reducing`.
- `net_flows`: per-ETF `{ etf_symbol, net_flow_usd, accumulated_usd, distributed_usd, net_direction }` with `net_direction` ∈ `net_buyer` \| `net_seller` \| `flat`.
- `sector_rotation`: up to five sectors — `{ sector, net_shares_delta, net_flow_usd }`.
- `cash_activity`: cash-equivalent rows when present — `{ etf_symbol, ticker, name, shares_delta, direction }`.

---

## Auth

Router prefix: `/api/auth` | Tag: `auth` | File: `backend/routers/auth.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/auth/register` | None | Create a new account. Rate limited: 5/min. |
| POST | `/api/auth/login` | None | Authenticate with email/password. Rate limited: 5/min. Returns access JWT, **opaque refresh token**, and `expires_in` (seconds). |
| POST | `/api/auth/refresh` | None | Exchange a valid refresh token for a **new** access JWT and **rotated** refresh token. Response also includes **`subscription_tier`** and **`subscription_valid_until`** (from `User.effective_tier` / DB) so the NextAuth JWT callback can sync paywall state on each rotation without re-login. Rate limited: 30/min. Returns 401 if unknown, expired, or **already rotated** (presenting a revoked refresh token does **not** revoke other active refresh tokens for that user; mass revocation is only on password change/reset). |
| GET | `/api/auth/me` | Auth | Return the current user's profile. |
| PUT | `/api/auth/password` | Auth | Change the current user's password. |
| PUT | `/api/auth/notifications` | Auth | Update notification preferences. |
| GET | `/api/auth/notification-categories` | None | List available notification categories. |

### Request Bodies

**POST /api/auth/register**

```json
{ "email": "user@example.com", "password": "...", "display_name": "..." }
```

**POST /api/auth/login**

```json
{ "email": "user@example.com", "password": "..." }
```

**200 response** — body includes `access_token`, `refresh_token`, `token_type` (`"bearer"`), `expires_in` (access token lifetime in seconds), and `user` (same shape as `GET /api/auth/me`).

**POST /api/auth/refresh**

```json
{ "refresh_token": "<opaque string from login or previous refresh>" }
```

**200 response** — `{ "access_token", "refresh_token", "token_type", "expires_in", "subscription_tier", "subscription_valid_until" }`. `subscription_tier` is the **effective** tier (`free` or `pro`, including grace-period logic). `subscription_valid_until` is an ISO 8601 datetime or `null`. The previous refresh token is invalidated (rotation); clients must store the new `refresh_token`.

**401** — `{ "detail": "Invalid or expired refresh token." }` (unknown hash, expired row, or presentation of an **already-rotated** refresh token). Other sessions for the same user are unaffected.

**PUT /api/auth/password**

```json
{ "current_password": "...", "new_password": "..." }
```

Successful password change **revokes all refresh tokens** for the user (and the same applies after **POST /api/auth/reset-password**). Other sessions keep working until the short-lived access JWT expires, then must sign in again.

**PUT /api/auth/notifications**

Category arrays must use **classifier keys** exactly as returned by `GET /api/auth/notification-categories` (for example `dividend_action`, `redemption_notice`, `delisting_notice` — not form types like `8-K` or vague labels like `earnings`). Up to 64 keys per list.

Email alerts are only sent for articles and filings classified **high** or **medium** impact; the job still filters by your selected category keys when those rows match.

```json
{
  "notify_news_enabled": true,
  "notify_news_impact_high": true,
  "notify_news_impact_medium": false,
  "notify_news_categories": ["dividend_action", "credit_event", "regulatory"],
  "notify_sec_enabled": true,
  "notify_sec_impact_high": true,
  "notify_sec_impact_medium": false,
  "notify_sec_categories": ["redemption_notice", "earnings_coverage", "listed_notes"],
  "notify_price_enabled": false
}
```

### Email Verification & Password Reset

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `POST` | `/api/auth/send-verification` | Auth | Send (or resend) email verification link. Rate-limited 3/min. |
| `GET` | `/api/auth/verify-email?token=...` | None | Verify email address using a signed JWT token (24h expiry). |
| `POST` | `/api/auth/forgot-password` | None | Request a password reset email. Always returns 200 (no email leak). Rate-limited 3/min. |
| `POST` | `/api/auth/reset-password` | None | Reset password using a one-time token (1h expiry). Rate-limited 5/min. |
| `GET` | `/api/auth/unsubscribe?token=...&type=all\|news\|sec\|price` | None | One-click unsubscribe. Validates `unsubscribe_token`, updates notification preferences. Returns HTML confirmation page. |
| `POST` | `/api/auth/unsubscribe?token=...&type=...` | None | RFC 8058 one-click unsubscribe (POST variant for Gmail/Yahoo). |

---

## Billing

Router prefix: `/api/billing` | Tag: `billing` | File: `backend/routers/billing.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/billing/create-checkout-session` | Auth | Start Stripe Checkout for Pro subscription. Returns `{ checkout_url }`. |
| GET | `/api/billing/portal-session` | Auth | Generate Stripe Customer Portal URL. Returns `{ portal_url }`. |
| POST | `/api/billing/confirm-checkout-session` | Auth | Confirm a completed checkout: updates DB, returns tier + validity + **new access JWT** + `expires_in` for immediate Pro API access. |
| POST | `/api/billing/webhook` | None* | Stripe webhook receiver. Validates `stripe-signature` header. Always returns **HTTP 200** with `{"status":"ok"}` after signature verification; sub-handler failures are logged (e.g. Sentry) but do not return 5xx so Stripe does not retry indefinitely. |

*The webhook endpoint does not use JWT auth; it authenticates via the Stripe signature header.

### Request Bodies

**POST /api/billing/confirm-checkout-session**

```json
{ "session_id": "cs_test_..." }
```

**200 response** — body includes:

| Field | Type | Description |
|-------|------|-------------|
| `subscription_tier` | string | Usually `"pro"` after successful checkout. |
| `subscription_valid_until` | string \| null | ISO 8601 end of current period (from Stripe `current_period_end` or `trial_end`, or a short fallback window if still unknown). |
| `access_token` | string | New access JWT — client should pass this (and `expires_in` for expiry tracking) to NextAuth `session.update` so subsequent `Authorization` headers match the upgraded user row. |
| `expires_in` | int | Access token lifetime in seconds (matches `JWT_ACCESS_TOKEN_EXPIRES_SECONDS`); use with `session.update` to set `accessTokenExpires` on the client. |

**Errors:** 400 if the checkout session is invalid or subscription not `active`/`trialing`; 403 if the Stripe customer on the session does not match the logged-in user. Implementation details (period-end fallbacks, logging) are documented in `docs/BILLING_AND_TIERS.md`.

### Webhook Events Handled

- `checkout.session.completed` -- upgrade user to Pro
- `customer.subscription.updated` -- sync tier and validity dates
- `invoice.paid` -- extend subscription validity
- `customer.subscription.deleted` -- downgrade to free
- `invoice.payment_failed` -- logged (grace period, no immediate downgrade)

**Implementation notes (`backend/routers/billing.py`):** After `stripe.Webhook.construct_event`, the event’s `data.object` is converted to a plain Python **`dict`** via `json.loads(str(...))`. In **stripe-python 5+**, that payload is a **`StripeObject`**, which does not support **`.get()`**; normalising once avoids handler crashes. Subscription retrieval inside `checkout.session.completed` uses **`asyncio.to_thread`** so the sync Stripe client does not block the async event loop.

---

## Contact

Router prefix: `/api/contact` | Tag: `contact` | File: `backend/routers/contact.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/contact` | None | Submit the public contact form. Sends an email to the business inbox via **`EmailService`** (Resend). Subject to global rate limiting (SlowAPI). |

### Request body

**POST /api/contact**

```json
{
  "name": "Jane Doe",
  "email": "jane@example.com",
  "subject": "General Inquiry",
  "message": "Message text (10–3000 characters)."
}
```

| Field | Constraints |
|-------|-------------|
| `name` | 1–100 characters |
| `email` | Valid email (`EmailStr`; requires **`email-validator`** in the backend environment — see `requirements.txt`) |
| `subject` | 1–150 characters |
| `message` | 10–3000 characters |

**200 response** — `{ "status": "success", "message": "Thank you. Your message has been received." }`

**422** — Pydantic validation errors (invalid email, message too short, etc.).

**500** — Email send failure (logged); body includes a user-safe `detail` string.

**Behaviour:** The outbound message is addressed to **`kalinko@preferredstocktrader.com`** with **`Reply-To`** set to the submitter’s name and email. When **`RESEND_API_KEY`** is unset, **`EmailService`** logs only (same pattern as other transactional email) — useful for local dev without delivery.

---

## Securities

Router prefix: `/api` | Tag: `securities` | File: `backend/routers/securities.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/securities` | Optional | Paginated securities list with sorting, search, and filtering. |
| GET | `/api/securities/search` | None | Quick search by symbol or company name (min 2 chars). |
| GET | `/api/securities/{symbol}` | None | Full detail for a single security (price, metrics, ratings, dividends). |
| GET | `/api/securities/{symbol}/chart` | None | OHLC price history for chart rendering. |
| GET | `/api/securities/{symbol}/ex-dividend-dates` | None | Ex-dividend date history for chart markers. |
| GET | `/api/dividends/{symbol}` | None | Dividend payment history for a security. |

### Parameters

**GET /api/securities**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `page` | query int | `1` | Page number (1-based) |
| `limit` | query int | `50` | Rows per page (1--200) |
| `sort` | query string | `"symbol"` | Column to sort by |
| `order` | query string | `"asc"` | `asc` or `desc` |
| `search` | query string | -- | Filter by symbol or company name |
| `common_stock` | query string | -- | Filter by parent common stock symbol |
| `sector` | query string | -- | Filter by sector |
| `gics_industry` | query string | -- | Filter by GICS industry |
| `security_type` | query string | -- | Filter by security type |
| `fi_type` | query string | -- | Filter by FI type |
| `rate_type` | query string | -- | Filter by rate type |
| `seniority` | query string | -- | Filter by seniority |
| `exchange` | query string | -- | Filter by exchange |
| `sp_rating_bucket` | query string | -- | Filter by derived S&P rating bucket |
| `benchmark_type` | query string | -- | Filter by floating rate benchmark type |
| `filter` | query string | -- | AG Grid filter model as JSON string (built by the screener from the grid’s column filter model; updates are debounced in the UI before fetching) |

`GET /api/securities` accepts anonymous requests as an optional-auth endpoint. When no Pro user is resolved, the response is capped to 50 rows and includes `X-Tier-Limited: true`; this is the path used by common-stock detail pages when loading related preferred issues.

**GET /api/securities/search**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `q` | query string | required | Search query (min 2 chars) |
| `limit` | query int | `10` | 1--20 |

**GET /api/securities/{symbol}/chart**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `range` | query string | `"1Y"` | Time range: `1D`, `1W`, `1M`, `3M`, `6M`, `1Y`, `5Y`, `All` |

**GET /api/securities/{symbol}/ex-dividend-dates**

| Param       | Type         | Default         | Description                                    |
|-------------|--------------|-----------------|------------------------------------------------|
| `from_date` | query string | none            | ISO date lower bound (inclusive, YYYY-MM-DD)   |
| `to_date`   | query string | today + 365 days | ISO date upper bound (inclusive, YYYY-MM-DD)  |

Returns `{ symbol, dates }` where each item in `dates` has `date` (YYYY-MM-DD string),
`amount` (float or null), and `is_suspended` (bool). Includes both historical and
future declared ex-dates within the range. Returns an empty `dates` list for symbols
not in the securities table (e.g. common stocks).

**GET /api/dividends/{symbol}**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | query int | `12` | 1--100 |

---

## Comments

Router prefix: `/api` | Tag: `comments` | File: `backend/routers/comments.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/securities/{symbol}/comments` | Optional | List comments for a security (threaded). |
| POST | `/api/securities/{symbol}/comments` | Auth | Create a comment or reply. |
| POST | `/api/comments/{comment_id}/vote` | Auth | Upvote or downvote a comment. |
| DELETE | `/api/comments/{comment_id}` | Auth | Delete own comment (author or admin). Returns 204. |

### Parameters

**GET /api/securities/{symbol}/comments**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `sort` | query string | `"newest"` | `newest` or `top` |
| `page` | query int | `1` | Page number |
| `limit` | query int | `20` | Comments per page |

### Request Bodies

**POST /api/securities/{symbol}/comments**

```json
{ "body": "Comment text", "parent_comment_id": null }
```

**POST /api/comments/{comment_id}/vote**

```json
{ "value": 1 }
```

`value`: `1` (upvote) or `-1` (downvote).

---

## Calculations

Router prefix: `/api` | Tag: `calculations` | File: `backend/routers/calculations.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/calculations/run` | Auth | Trigger batch yield calculation for all or specific securities. |

### Request Body

```json
{ "symbols": ["PFF-A", "PFF-B"], "force": false }
```

`symbols`: list of tickers (null = all). `force`: recalculate even if fresh.

---

## ETF Holdings

Router prefix: `/api/etf-holdings` | Tag: `etf-holdings` | File: `backend/routers/etf_holdings.py`

Tracked ETFs: **PFF, PGX, FPE, PGF, VRP** (official-site scrapers only — iShares, Invesco, First Trust)

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/etf-holdings/{etf_symbol}` | Pro | Holdings list for a snapshot date. Optional `search`; rows include prior-snapshot deltas and `is_cash`. |
| GET | `/api/etf-holdings/{etf_symbol}/summary` | Pro | Fund snapshot metrics: preferred vs cash, sector mix, top accumulations/distributions, add/remove counts, optional `net_flow_usd`. |
| GET | `/api/etf-holdings/{etf_symbol}/dates` | Pro | Available snapshot dates for an ETF. |
| GET | `/api/etf-holdings/{etf_symbol}/compare` | Pro | Compare holdings between two snapshot dates. |
| GET | `/api/etf-holdings/{etf_symbol}/holding-history/{symbol}` | Pro | Time-series of shares/weight/market_value for one security within one ETF. |
| GET | `/api/etf-holdings/security/{symbol}` | Pro | Cross-ETF view: position of a security across all 5 tracked ETFs. |
| GET | `/api/etf-holdings/{etf_symbol}/changelog` | Pro | Daily changelog (paginated): adds, removes, top increases/decreases per day; optional cash exclusion. |

### Parameters

**GET /api/etf-holdings/{etf_symbol}**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `date` | query date | latest | Snapshot date (YYYY-MM-DD) |
| `sort` | query string | `"weight_pct"` | One of: `weight_pct`, `shares`, `symbol`, `market_value`, `company_name`, `shares_delta`, `shares_delta_pct`, `last`, `cy`, `sector` |
| `order` | query string | `"desc"` | `asc` or `desc` |
| `search` | query string | — | Filter by symbol or company name (case-insensitive) |

Each **holding** row includes: `symbol`, `company_name`, `sector`, `shares`, `weight_pct`, `market_value`, `last`, `cy`, `matched`, `shares_prev`, `shares_delta`, `shares_delta_pct`, and `is_cash` (cash-equivalent classification via `services/etf_cash_filter.py`).

**GET /api/etf-holdings/{etf_symbol}/summary**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `date` | query date | latest | Snapshot date (YYYY-MM-DD) |

Returns fund-level aggregates for that snapshot and prior snapshot when available: `preferred_count`, `cash_count`, market values, `cash_pct`, `sector_breakdown`, `top_accumulations` / `top_distributions` (each a list of holding rows), `added_count` / `removed_count` vs prior snapshot, and `net_flow_usd` (preferred names only, when prices exist).

**GET /api/etf-holdings/{etf_symbol}/holding-history/{symbol}**

Returns `{ etf_symbol, security_symbol, data: [{ date, shares, weight_pct, market_value }] }` ordered oldest-first. The symbol lookup is case-insensitive (`func.upper`), supporting preferred-stock tickers like `BApA`, `WFCpL`. When multiple rows exist for the same date (matched + legacy unmatched), the matched row (`security_id IS NOT NULL`) takes priority — duplicates are eliminated before returning.

**GET /api/etf-holdings/security/{symbol}**

Returns `{ security_symbol, company_name, etfs: [{ etf_symbol, etf_name, shares, weight_pct, shares_prev, shares_delta, latest_date }] }`.

**GET /api/etf-holdings/{etf_symbol}/changelog**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | query int | `10` | Number of **day entries** (consecutive snapshot pairs) to return (1–30). |
| `offset` | query int | `0` | Skip this many day entries from the **newest** (cursor for “load more / earlier weeks”). |
| `days` | query int | — | **Alias for `limit`** (back-compat). If set, overrides `limit`. |
| `exclude_cash` | query bool | `true` | When `true`, cash-equivalent names are omitted from adds/removes and delta lists. |

Returns `{ etf_symbol, entries, has_more }`. Each `entries[]` item has `date`, `prev_date`, `added`, `removed`, `top_increases`, `top_decreases`, and `summary` (`added_count`, `removed_count`, `increased_count`, `decreased_count`, `increased_shares`, `decreased_shares`). `has_more` indicates whether additional day entries exist beyond this page.

---

## Portfolios

Router prefix: `/api/portfolios` | Tag: `portfolios` | File: `backend/routers/portfolios.py`

All endpoints require Pro tier.

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/portfolios` | Pro | List all portfolios for the current user. |
| POST | `/api/portfolios` | Pro | Create a new portfolio. |
| GET | `/api/portfolios/{portfolio_id}` | Pro | Get portfolio detail with holdings and live prices. |
| POST | `/api/portfolios/{portfolio_id}/holdings` | Pro | Add a holding to a portfolio. |
| PUT | `/api/portfolios/{portfolio_id}/holdings/{holding_id}` | Pro | Update a holding (shares, cost basis, notes). |
| DELETE | `/api/portfolios/{portfolio_id}/holdings/{holding_id}` | Pro | Remove a holding. |
| DELETE | `/api/portfolios/{portfolio_id}` | Pro | Delete a portfolio. |
| GET | `/api/portfolios/{portfolio_id}/export` | Pro | Export portfolio as CSV. |

---

## Price Alerts

Router prefix: `/api/price-alerts` | Tag: `price-alerts` | File: `backend/routers/price_alerts.py`

All endpoints require **Pro** tier.

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| `GET` | `/api/price-alerts` | Pro | List all of the current user's price alerts. |
| `POST` | `/api/price-alerts` | Pro | Create a new price alert. Max 20 per user. Body: `{ symbol, direction: "above"|"below", threshold_price }`. |
| `PUT` | `/api/price-alerts/{id}` | Pro | Update threshold price or toggle `is_active`. Body: `{ threshold_price?, is_active? }`. |
| `DELETE` | `/api/price-alerts/{id}` | Pro | Delete a price alert. Returns 204. |

---

## News

Router prefix: `/api/news` | Tag: `news` | File: `backend/routers/news.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/news/market-moving` | Pro | High and medium impact articles, most recent first. |
| GET | `/api/news/chart-markers` | Pro | High-impact press-release and SEC filing markers for price charts (news limited to wire services; see below). |
| GET | `/api/news/{id}` | **None** | Public detail for a single classified article; 404 if unclassified. |
| GET | `/api/news` | Pro | Full news feed with filtering by section, symbol, and impact. |

Each article includes **`related_securities`**: preferred/ETD rows from `securities` whose **`common_stock_symbol`** or **`symbol`** matches a value in the article’s **`tagged_symbols`** (so preferred-only issuers still get chips when FMP tags the preferred ticker).

**`published_at`:** ISO timestamp in UTC. Ingest maps FMP **`publishedDate`** (offset-aware → UTC; **naive** strings → **America/New_York** wall clock, then UTC). When FMP has no wire time, the job may use **`fetched_at`** initially; recurring upserts **do not** replace that placeholder with a newer fetch time until FMP supplies a real distinct publish time.

**`impact_category` (news):** Canonical values come from `llm_classifier.NEWS_CANONICAL_CATEGORIES`, including **`earnings_date_announcement`** (earnings *date* or conference-call scheduling only; **low** impact) and **`earnings_coverage`** (reported results, transcripts, or coverage metrics; **medium** when material). Rows classified only by the keyword pre-filter may have **`impact_category` null** while **`matched_categories`** still indicates **`earnings_date_announcement`** or **`noise_blocked`**.

**GET /api/news/{id}** (public detail) returns, when the article exists and `impact_level` is set: `headline`, `summary`, `source_name`, `source_url`, `published_at`, `tagged_symbols`, `publisher_section`, `related_securities`, impact fields, `ai_summary`, `trader_action`, `common_price_impact`, `preferred_price_impact`, **`article_content`** (full wire text after **`classify_news`** (or a backfill) ran **`article_fetcher`**—up to ~**8000** chars; **usually null before** the first successful classify for that row because **`fetch_news`** does not download article bodies), and **`classified_by`** (e.g. `llm_groq` — indicates whether analysis was LLM vs keyword-only). Returns **404** if the article is missing or not yet classified.

### Parameters

**GET /api/news/market-moving**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `page` | query int | `1` | Page number |
| `limit` | query int | `20` | Articles per page |
| `symbol` | query string | -- | Filter by preferred or common-stock ticker |

**GET /api/news/chart-markers**

Returns high-impact press-release and SEC filing markers for the given symbol. **News** markers are restricted to `publisher_section = 'press_releases'` (wire services such as BusinessWire, PRNewswire, GlobeNewswire, AccessWire, AccessNewsWire, TheNewsWire, EINPresswire, and other domains mapped to that section). **SEC filing** markers are included regardless of publisher. Analysis and opinion sites (e.g. Zacks, SeekingAlpha, Motley Fool) are excluded from news markers.

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `symbol` | query string | required | Preferred or common-stock ticker |
| `from_date` | query string | -- | ISO date lower bound (inclusive) |
| `to_date` | query string | -- | ISO date upper bound (inclusive) |

**GET /api/news**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `page` | query int | `1` | Page number |
| `limit` | query int | `20` | Articles per page |
| `section` | query string | -- | Publisher section: `seekingalpha`, `press_releases`, `analysis`, `youtube`, `other` |
| `symbol` | query string | -- | Filter by tagged ticker |
| `impact` | query string | -- | Comma-separated: `high`, `medium`, `low` |
| `market_moving` | query bool | `false` | Shortcut for `impact=high,medium` |

---

## EDGAR

Router prefixes: `/api/edgar`, `/api/sec-filings` | Tags: `edgar`, `sec-filings` | Files: `backend/routers/edgar.py`, `backend/routers/sec_filings.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/edgar/filings` | Pro | Search classified SEC filings (FMP results merged with DB classifications). |
| GET | `/api/sec-filings/impact-feed` | Pro | DB-backed latest medium/high impact SEC filings feed. |
| GET | `/api/sec-filings/{id}` | **None** | Public detail for a single classified SEC filing; 404 if not found. |

**Impact feed cardinality:** Under normal operation the DB holds **at most one** `sec_filing_classifications` row per SEC accession (when the URL parses to an accession). Duplicate legacy rows are cleaned with **`python -m scripts.dedupe_sec_filings`** from **`backend/`** (see **`JOBS_AND_SERVICES.md`** / **`DATA_DICTIONARY.md`**).

Each filing object from **GET /api/edgar/filings** includes `classification_id` (integer or null): the `sec_filing_classifications.id` when a classification row exists. The frontend uses this to link to `/sec/{id}`; when null, clients fall back to `edgar_url` (external SEC).

Each filing object from **GET /api/sec-filings/impact-feed** includes `classification_id` (integer, always set): it is the same primary key as `sec_filing_classifications.id` for that row. Clients should link to `/sec/{classification_id}` for the in-app AI summary page; `edgar_url` remains available for a secondary “view on SEC” action.

**GET /api/sec-filings/{id}** (public detail) returns the full classification row for `sec_filing_classifications.id`, including `ai_summary`, `trader_action`, price-impact fields, **`listing_status`**, **`key_dates`**, **`tender_details`** (all optional / nullable when not applicable), `matched_8k_items`, `classified_by`, `related_securities`, and **`filing_excerpt`**: up to **2000** characters of `filing_content_cache` (cleaned filing text used for rules/LLM) so clients can show a “Filing Excerpt” without returning the full cache. Field is null when no excerpt was stored.

### Parameters

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `symbol` | query string | -- | Security or common-stock ticker |
| `cik` | query string | -- | Issuer CIK |
| `type` | query string | -- | Filing form type (e.g. `8-K`, `10-K`) |
| `limit` | query int | `20` | 1--100 |

**GET /api/sec-filings/impact-feed**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | query int | `50` | Maximum filings to return, 1--100 |
| `offset` | query int | `0` | Number of filings to skip for pagination |

Returns `{ total, limit, offset, filings }` where each filing includes:
- `classification_id` (integer; `sec_filing_classifications.id`)
- `symbol`
- `company_name`
- `filing_type`
- `title`
- `summary`
- `filing_date`
- `impact` (explicit medium/high value)
- `impact_level`
- `impact_category`
- `impact_reason`
- `edgar_url`
- `affected_preferred_tickers`
- `expected_price_move`
- `matched_8k_items`
- `classified_by`

The impact feed is served entirely from the `sec_filing_classifications` table and does not trigger any external SEC/FMP fetch.

**Caching / UX:** Responses include `Cache-Control: max-age=60, stale-while-revalidate=30`. The Pro **SEC Filings** page (`/sec-filings`) also **refetches this endpoint every 120 seconds** client-side via `useSecImpactFeed` so new classifications appear shortly after the EDGAR RSS poller writes rows.

---

## Stocksorters

Router prefix: `/api/stocksorters` | Tag: `stocksorters` | File: `backend/routers/stocksorters.py`

All endpoints require **Pro** tier (`require_tier("pro")`). Data is read from the `sorter_results` table (active rows: `is_active = true`). **Evaluated sorters (current):** **`new_ipo`** (30-day `ipo_date` window); **behavioral** — `active_buying`, `active_selling`, `range_chop`, `abnormal_price`. **Buying / selling** use a **hybrid gate**: direction from FMP **`change_pct`**, **volume / avg_volume_10d ≥ 0.7**, and **either** **intraday position** in today’s dayHigh–dayLow from `price_history` **or** a **signed z-score** vs ~20-day daily returns (**≥ +1σ** buy, **≤ −1σ** sell), with **ex-div dollar adjustment** to **`last`** when ex-date is today or within the prior **3** calendar days. **`metadata`** includes **`gate`**, **`intraday_pos`**, day range fields, **`z_score`**, **`volume_ratio`**, **`signals`**, **`change_pct`**. **`abnormal_price`** metadata may include **`reasons`** (`statistical_outlier`, `52w_high_break`, `52w_low_break`), **`z_score`**, **`our_52w_high` / `our_52w_low`**, optional FMP 52w mirrors, and when applicable **`ex_div_adjusted`**, **`adjusted_change_pct`**, **`div_yield_pct`**. **`range_chop`** uses a **≤ 0.75%** 3-day intraday band and **volume ≤ 1.2×** average (see `metadata_json`); the engine **does not persist** `active_buying`, `active_selling`, or `abnormal_price` for the same security when `range_chop` matched that run, and **drops redundant `abnormal_price`** when `active_buying` / `active_selling` matched **unless** the abnormal match is a **52w** break. **Event-driven** — `unusual_vol_news`, `unusual_vol_no_news`, `sec_filing_reaction`. **`GET /api/stocksorters/families`** returns the full catalog (including planned Phase 3+ sorters as documentation-only entries where applicable).

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/stocksorters` | Pro | Paginated list of active sorter matches with optional filters. |
| GET | `/api/stocksorters/families` | Pro | Static catalog of sorter families and sorter definitions (labels, descriptions). |
| GET | `/api/stocksorters/summary` | Pro | Dashboard-style aggregates: match counts and sample symbols per `sorter_id` (non-expired active rows only). |
| GET | `/api/stocksorters/symbol/{symbol}` | Pro | All active matches for one security; **404** if symbol not in `securities`. |

### Parameters

**GET /api/stocksorters**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `family` | query string | -- | Exact `sorter_family` (e.g. `lifecycle`, `behavioral`) |
| `sorter_id` | query string | -- | Exact sorter id (e.g. `new_ipo`, `active_buying`, `unusual_vol_news`) |
| `symbol` | query string | -- | Security ticker (case-insensitive) |
| `confidence` | query string | -- | `high`, `medium`, or `low` |
| `limit` | query int | `50` | 1--200 |
| `offset` | query int | `0` | Pagination offset |

**List response** shape: `{ total, limit, offset, results }` where each result includes `id`, `security_id`, `symbol`, `company_name`, `sorter_id`, `sorter_family`, `sorter_label`, `confidence`, `metadata` (JSON from `metadata_json`), `detected_at`, `expires_at`, plus **`last_price`** and **`change_pct_today`** from the live `prices` row when joined.

**Caching:** List, summary, and symbol responses include `Cache-Control: max-age=60, stale-while-revalidate=30`.

---

## Yield Calculator

Router prefix: `/api/yield-calculator` | Tag: `yield-calculator` | File: `backend/routers/yield_calc.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/yield-calculator/calculate` | Pro | Compute yield metrics and projected cash flows for given inputs. |

### Request Body

```json
{
  "last_price": 24.50,
  "par": 25.00,
  "coupon": 6.5,
  "annual_amount": 1.625,
  "frequency": 4,
  "distribution_dates": "1/15, 4/15, 7/15, 10/15",
  "call_date": "2028-06-15",
  "maturity_date": null,
  "next_ex_date": "2026-04-01",
  "fi_type": "Preferred",
  "rate_type": "Fixed",
  "benchmark_type": null,
  "benchmark_rate": null,
  "fixed_rate": null,
  "arrc_value": null,
  "min_rate": null,
  "max_rate": null,
  "is_pro_rata": false,
  "day_count_convention": null
}
```

### Response

Returns computed yield metrics (CY, YTC, YTM, YTW, YT30, etc.) plus a `cash_flows` array of projected dividend payments and par return.

---

## Maps

Router prefix: `/api/maps` | Tag: `maps` | File: `backend/routers/maps.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/maps/common-stocks` | None | Aggregated parent common-stock data for the treemap heatmap. |

Returns one record per unique parent common stock with preferred issue count, average CY/YTW, and live common-stock quote data from FMP. Response is cached for 120 seconds.

---

## Groups

Router prefix: `/api/groups` | Tag: `groups` | File: `backend/routers/groups.py`

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/groups` | None | Aggregate statistics grouped by a chosen dimension. |

### Parameters

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `by` | query string | required | Grouping dimension (e.g. `sector`, `fi_type`, `rate_type`, `seniority`, `exchange`, `gics_industry`, `security_type`, `sp_rating_bucket`, `benchmark_type`) |

---

## Reports & Blog

Router tags: `reports` | File: `backend/routers/reports.py`

Public endpoints surface published rows from **`pre_market_reports`** and **`blog_posts`**. The unified blog list merges both sources by publication date (ISO date string sort). **`GET /api/blog/{slug}`** resolves **`pre_market_reports`** first (date slugs such as `2026-04-16`), then **`blog_posts`**.

Manual blog CRUD under **`/api/admin/blog`** is implemented in this router (same **`require_admin`** pattern as `admin.py`: Bearer JWT + **`users.is_admin`**). It remains **internal / unused by the shipped frontend**; the **`blog_posts`** table and these routes are dormant infrastructure for a future blog UI.

### Public — Pre-market reports

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/reports` | None | Paginated list of published reports (`total`, `limit`, `offset`, `reports[]`: `slug`, `report_date`, `title`, `excerpt`, `created_at`). Ordered by **`report_date`** descending. |
| GET | `/api/reports/latest` | None | Most recent published report: full **`report_data`** (JSON) + **`markdown_content`**, `slug`, `report_date`, `title`, `created_at`. **404** if none published. |
| GET | `/api/reports/{slug}` | None | Single published report by slug (typically `YYYY-MM-DD`). **404** if missing or unpublished. |

**Query parameters — GET /api/reports**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | int | `20` | 1–100 |
| `offset` | int | `0` | ≥ 0 |

### Public — Unified blog listing & detail

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/api/blog` | None | Paginated union of published reports + published manual posts (`total`, `limit`, `offset`, `posts[]` with `type` **`report`** \| **`post`**, `slug`, `title`, `excerpt`, `published_at`, optional `tags` on manual posts). |
| GET | `/api/blog/{slug}` | None | Single item: for **`type=report`**, body includes **`report_data`** and markdown in **`content`**; for **`type=post`**, **`content`** is the markdown body and **`meta_description`** / **`tags`** may be set. **404** if not found or unpublished. |

**Query parameters — GET /api/blog**

| Param | Type | Default | Description |
|-------|------|---------|-------------|
| `limit` | int | `20` | 1–100 |
| `offset` | int | `0` | ≥ 0 |

### Admin — Manual blog posts

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/admin/blog` | Admin | Create **`blog_posts`** row. Body: `title` (required), optional `slug` (auto-derived from title if omitted), `content`, `excerpt`, `meta_description`, `tags`, `is_published`, `published_at`. **409** if slug already exists. **201** + `BlogPostResponse`. |
| PUT | `/api/admin/blog/{post_id}` | Admin | Partial update. **404** if id missing. **409** if new slug conflicts. |
| DELETE | `/api/admin/blog/{post_id}` | Admin | **204** — hard delete. **404** if missing. |

---

## Admin

Router prefix: `/api/admin` | Tag: `admin` | File: `backend/routers/admin.py`

All endpoints in **this file** require admin role. Manual blog post CRUD lives under **`/api/admin/blog`** in **`backend/routers/reports.py`** (see [Reports & Blog](#reports--blog)). Organized by functional area.

### Securities Management (5 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/securities/search` | Search securities (admin view). `q`, `limit` params. |
| GET | `/api/admin/securities/{symbol}` | Get full security detail (admin view). |
| PUT | `/api/admin/securities/{symbol}` | Update security fields. Optional **symbol** renames the ticker; **mixed-case is preserved** (e.g. NEEpV). Duplicate symbol (case-insensitive) returns **409** with JSON detail: Symbol 'TICKER' is already in use. |
| POST | `/api/admin/securities` | Create a new security. |
| DELETE | `/api/admin/securities/{symbol}` | **204** — delete the security row. Related rows (prices, dividends, holdings, classifications, etc.) cascade via foreign keys. |

### Credit Ratings (2 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| PUT | `/api/admin/credit-ratings/{symbol}` | Update credit ratings for a security. |
| POST | `/api/admin/credit-ratings/bulk` | Bulk upload credit ratings from CSV/Excel file. |

### Data Quality (1 endpoint)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/data-quality` | Data quality dashboard: missing fields, stale prices, etc. |

### CIK mappings (1 endpoint)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/admin/sync-cik-mappings` | Download SEC [`company_tickers.json`](https://www.sec.gov/files/company_tickers.json) and update `securities.cik` for every row with a `common_stock_symbol` that matches a ticker in the file. Idempotent for rows already correct. Blocks until complete; **409** if a sync is already running; **200** with `tickers_in_sec_file`, `symbols_checked`, `symbols_updated`, `symbols_already_set`, `symbols_not_found`, `errors`, `message`. Logs to `job_logs` as `sync_cik_mappings` / `manual`. Run once after deploy if CIKs are empty; also scheduled weekdays (see `JOBS_AND_SERVICES.md`). |

### ETF Holdings Admin (3 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/etf-holdings/status` | ETF holdings fetch status per ETF. |
| POST | `/api/admin/etf-holdings/fetch` | Trigger ETF holdings fetch for specific ETFs. |
| POST | `/api/admin/etf-holdings/dedupe-pff` | Repair duplicate PFF holding rows (same preferred ticker per snapshot). Blocks until complete; returns counts. Same logic as scheduled job `dedupe_pff_etf_holdings_weekdays`. |

### News Admin (8 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/admin/news/fetch` | Trigger news fetch job. |
| POST | `/api/admin/news/classify` | Trigger news classification job. |
| POST | `/api/admin/news/enrich-summaries` | Backfill `ai_summary`, `trader_action`, `expected_price_move` on the latest high/medium articles with `ai_summary` null. Query: `limit` (default 20, max 200). Blocks until complete; 409 if already running; 503 if `LLM_API_KEY` unset. Response: `enriched`, `skipped`, `errors`, `duration_ms`. Logs `news_enrich_summaries` in job log. |
| POST | `/api/admin/news/reset-noise` | Reset low-impact articles to unclassified. |
| GET | `/api/admin/news/classification-stats` | News classification statistics. |
| POST | `/api/admin/news/override` | Override classification for an article. |
| POST | `/api/admin/news/reclassify/{article_id}` | Re-run LLM classification on a single article. |
| GET | `/api/admin/news/classification-audit` | Paginated audit log of news classifications. `limit`, `offset`, `impact`, `classified_by`, `search` params. |

### SEC Filings Admin (6 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/admin/sec-filings/classify` | Trigger SEC filing classification. `lookback_days` param. |
| POST | `/api/admin/sec-filings/enrich-summaries` | Backfill `ai_summary`, `trader_action`, `expected_price_move` on the latest high/medium `sec_filing_classifications` rows with `ai_summary` null. Does **not** write `listing_status` / `key_dates` / `tender_details` — use **`python scripts/backfill_enhanced_sec_summaries.py`** (from **`backend/`**) for structured facts and full summary refresh. Query: `limit` (default 20, max 200). Blocks until complete; 409 if already running; 503 if `LLM_API_KEY` unset. Response: `enriched`, `skipped`, `errors`, `duration_ms`. Logs `sec_enrich_summaries` in job log. |
| GET | `/api/admin/sec-filings/classification-stats` | SEC filing classification statistics. |
| POST | `/api/admin/sec-filings/override` | Override classification for a filing. |
| POST | `/api/admin/sec-filings/reclassify/{filing_id}` | Re-run LLM classification on a single filing. |
| GET | `/api/admin/sec-filings/classification-audit` | Paginated audit log of filing classifications. `limit`, `offset`, `impact`, `classified_by`, `form_type`, `search` params. |

### News Publisher Audit (1 endpoint)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/news-publisher-audit` | List discovered news publishers and classification status. |

### Job Triggers (9 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/admin/prices/fetch` | Trigger price fetch job. |
| POST | `/api/admin/dividends/fetch` | Trigger dividend fetch job. |
| POST | `/api/admin/dividends/backfill` | Trigger dividend backfill job. |
| POST | `/api/admin/price-history/backfill` | Trigger price history backfill. Body: `{ symbols, lookback_days }`. |
| POST | `/api/admin/benchmarks/fetch` | Trigger benchmark rate fetch job. |
| POST | `/api/admin/news/scout` | Trigger news publisher scout job. |
| POST | `/api/admin/calculations/run` | Trigger batch calculations. Body: `{ symbols, force }`. |
| POST | `/api/admin/earnings/fetch` | Trigger earnings fetch job. |
| POST | `/api/admin/ipo-scraper/run` | Trigger IPO scraper job. |

### IPO Scraper Status (1 endpoint)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/ipo-scraper/status` | Get IPO scraper status and latest results. |

### Job Log (3 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/job-log` | Paginated job execution log. `job_name`, `status`, `from_date`, `to_date`, `limit`, `offset` params. **`job_name`** examples include **`post_twitter_alerts`** (X auto-post wrapper), **`send_alert_emails`**, **`edgar_rss_poll`** — see **`JOBS_AND_SERVICES.md`**. |
| GET | `/api/admin/job-log/stats` | Aggregated job statistics. `from_date`, `to_date` params. |
| DELETE | `/api/admin/job-log` | Purge job log entries. `before_date` param. |

### Scheduler Control (5 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/scheduler/health` | Scheduler health status. |
| GET | `/api/admin/scheduler/jobs` | List all registered scheduler jobs with next run times. |
| POST | `/api/admin/scheduler/jobs/{job_id}/pause` | Pause a scheduled job. |
| POST | `/api/admin/scheduler/jobs/{job_id}/resume` | Resume a paused job. |
| POST | `/api/admin/scheduler/jobs/{job_id}/trigger` | Immediately trigger a job. **`job_id`** must match APScheduler registration (e.g. **`post_twitter_alerts`**, **`send_alert_emails_5min`**). Jobs gated by missing credentials are absent from **`GET /scheduler/jobs`** until env is fixed and the process restarts. |

### Scheduler Reschedule (1 endpoint)

| Method | Path | Description |
|--------|------|-------------|
| PUT | `/api/admin/scheduler/jobs/{job_id}/schedule` | Update the cron schedule for a job. |

### User Management (2 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/users` | List users. `q`, `limit`, `offset` params. |
| PUT | `/api/admin/users/{user_id}/subscription` | Override a user's subscription tier. |

---

### Email Log (2 endpoints)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/admin/email-log` | Paginated email log. Filter by `email_type`, `status`, `user_id`. |
| GET | `/api/admin/email-log/stats` | Aggregate email stats: total sent/failed/skipped, counts by type. |

---

## Utility

Defined directly in `backend/main.py` (no router prefix).

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health` | None | Health check (returns 503 if degraded). Used by Docker healthchecks and monitoring. |
| GET | `/api/test` | None | Simple connectivity test. Returns `{ message, timestamp }`. |
| GET | `/api/db-check` | None | Verify database connectivity. Returns `{ status, database }`. |

---

## Rate Limiting

Global default: **60 requests/minute** per IP (via SlowAPI).

Additional limits:
- `POST /api/auth/register`: 5/minute
- `POST /api/auth/login`: 5/minute
- `POST /api/auth/refresh`: 30/minute

---

## Error Responses

All endpoints return standard JSON error responses:

| Status | Meaning | Body |
|--------|---------|------|
| 401 | Authentication required or invalid/expired **access** token | `{ "detail": "Authentication required." }` or `{ "detail": "Invalid or expired token." }` |
| 403 | Insufficient subscription tier | `{ "detail": "Subscription required" }` |
| 404 | Resource not found | `{ "detail": "..." }` |
| 409 | Conflict (e.g. duplicate symbol on admin security rename/create, or job already running) | `{ "detail": "..." }` — e.g. `Symbol 'TICKER' is already in use.` |
| 422 | Request validation error | `{ "detail": "Validation error.", "errors": [...] }` |
| 429 | Rate limit exceeded | `{ "detail": "Rate limit exceeded" }` |
| 500 | Internal server error | `{ "detail": "Internal server error." }` |
