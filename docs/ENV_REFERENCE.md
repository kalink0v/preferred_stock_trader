# Environment Variable Reference

> Last updated: April 2026 (**Discord:** **`DISCORD_WEBHOOK_REPORTS`** for daily **`generate_pre_market_report`** embed; **`DISCORD_WEBHOOK_ALERTS`** + **`post_discord_alerts`** for high-impact news/SEC (hybrid trigger + 5‑min safety-net; **`discord_post_log`** dedupe; alert embeds include **Analysis** / **Source** / **Filing** link fields when URLs are in the payload); Twitter/X optional vars for **`post_twitter_alerts`** (**one `$` cashtag** per alert tweet; **morning Pre-Market X post is now a 2–6 tweet marketing thread** with deep links to `/calendar`, `/calendar?tab=earnings`, `/etf-holdings`, `/news`, `/pricing` — APP_URL must be set to your public origin for the links to resolve); JWT TTL notes; **`POST /api/auth/refresh`** returns **`subscription_tier`** / **`subscription_valid_until`** for NextAuth JWT sync; frontend refresh remains NextAuth-callback-only)

Every environment variable used by the backend and frontend, with descriptions, required/optional status, and example values.

---

## Backend (`backend/.env`)

Configuration is loaded by `backend/config.py` using Pydantic Settings. The file is read from `backend/.env` automatically.

### Required

These must be set or the application will fail to start.

| Variable | Description | Example |
|----------|-------------|---------|
| `DATABASE_URL` | PostgreSQL connection string (async driver) | `postgresql+asyncpg://postgres:postgres@localhost:5433/pst_db` |
| `JWT_SECRET` | Secret key for signing/verifying JWT tokens | `change-me-to-a-random-64-char-string` |
| `FMP_API_KEY` | Financial Modeling Prep API key for prices, dividends, earnings, news | `your-fmp-api-key` |
| `FRED_API_KEY` | Federal Reserve Economic Data API key for benchmark rates | `your-fred-api-key` |
| `REDIS_URL` | Redis connection string for API response caching | `redis://localhost:6379/0` |

### Optional -- JWT session lifetime

Refresh tokens are **opaque** (stored hashed in PostgreSQL); access tokens are **JWTs** with claim `typ: "access"`. Defaults are suitable for development; production often sets **`JWT_ACCESS_TOKEN_EXPIRES_SECONDS=3600`** (1 hour) to reduce how often the access token must be renewed while keeping refresh rotation reasonable.

| Variable | Default | Description |
|----------|---------|-------------|
| `JWT_ACCESS_TOKEN_EXPIRES_SECONDS` | `900` | Access JWT lifetime (default 15 minutes). Range: 60–86400. Set higher (e.g. `3600`) on the VPS if you want longer-lived bearer tokens between NextAuth-driven refreshes. |
| `JWT_REFRESH_TOKEN_EXPIRES_SECONDS` | `2592000` | Refresh token lifetime (30 days). Range: 3600–31536000. |

### Optional -- Email (Resend)

When these are not set, the email system operates in log-only mode (emails are logged but not delivered). This mirrors the Stripe pattern for convenient local development.

| Variable | Default | Description |
|----------|---------|-------------|
| `RESEND_API_KEY` | *(none)* | Resend API key for sending emails |
| `EMAIL_FROM_ADDRESS` | `alerts@preferredstocktrader.com` | Sender email address |
| `EMAIL_FROM_NAME` | `Preferred Stock Trader` | Sender display name |
| `APP_URL` | `http://localhost:3000` | Public app URL used in email links (unsubscribe, verify, reset), **high-impact X alert** `Analysis:` links (`/news/{id}`, `/sec/{id}`), **Discord alert** embed **Analysis** fields, and the **daily Pre-Market X thread** deep links (`/calendar`, `/calendar?tab=earnings`, `/etf-holdings`, `/news`, `/pricing`). **Must be the public production origin** — the morning thread will otherwise link X readers to `http://localhost:3000`. |

**Contact form (`POST /api/contact`):** Uses the same **`EmailService`** / Resend configuration as auth and alert emails. Submissions are delivered to **`kalinko@preferredstocktrader.com`** with **`Reply-To`** set to the visitor (implemented in `backend/routers/contact.py`). The frontend **`/contact`** page calls this endpoint via **`NEXT_PUBLIC_API_URL`**. Ensure **`email-validator`** is installed (`pip install -r requirements.txt`); it is required for Pydantic **`EmailStr`** validation on the contact request body.

### Optional -- Twitter / X (auto-posting)

When **any** of these are missing or empty, the **`post_twitter_alerts`** scheduler job is **not registered** and no tweets are attempted. All four must be set for posting. Use a Twitter Developer app with **Read and Write** permissions; after changing app permissions, **regenerate** the access token and secret so they inherit the new scope.

| Variable | Default | Description |
|----------|---------|-------------|
| `TWITTER_API_KEY` | *(none)* | OAuth1.0a consumer key (API Key) |
| `TWITTER_API_SECRET` | *(none)* | OAuth 1.0a consumer secret (API Key Secret) |
| `TWITTER_ACCESS_TOKEN` | *(none)* | OAuth 1.0a access token (user context) |
| `TWITTER_ACCESS_TOKEN_SECRET` | *(none)* | OAuth 1.0a access token secret |
| `TWITTER_DAILY_CAP` | `50` | Soft 24-hour cap on `status='sent'` rows in `twitter_post_log` before the dispatcher refuses the X call. Guards against X API rate-limit blowouts during news storms. `0` disables posting entirely even when credentials are configured. |
| `TWITTER_POST_MAX_LOOKBACK_HOURS` | `24` | Safety-net poller lookback. The poller only considers high-impact rows classified within this many hours. Range 1–168 (1h–7d). Keep ≥ the longest expected outage so the poller can still catch up. |
| `TWITTER_POST_CRON_MINUTE` | `*/10` | APScheduler cron-minute expression for the safety-net poller. Classifier triggers dispatch sub-second in the happy path; this run is the backstop. Use standard cron syntax (`*/N`, `5,15,25,...`). |

**Runtime:** `backend/services/twitter_service.py` builds **`tweepy.Client`** from these values. `post_tweet` wraps the synchronous `create_tweet` call in `asyncio.to_thread` so the dispatcher fired from classifier jobs never stalls the FastAPI event loop. High-impact classified news and SEC rows are deduplicated in **`twitter_post_log`** (unique **`event_type`** + **`event_id`**); the unique constraint also resolves trigger-vs-poller races at commit time. Alert tweets from **`jobs/post_twitter_alerts.py`** format **at most one `$` cashtag** per body (X Basic). The **morning Pre-Market** tweet is now a **2–6 tweet marketing thread** (hook + up to 4 content tweets + soft CTA to `/pricing`) posted via **`TwitterService.post_thread`** using `in_reply_to_tweet_id`; each individual tweet independently respects the one-cashtag and 280-char rules (with t.co URL length counted as 23 chars). Typical weekday = **~5 writes/day (~110/month)**, well under the X Basic 3k/month write quota. See **`docs/JOBS_AND_SERVICES.md`** for the full hybrid dispatcher / poller design.

### Optional -- Discord (pre-market report + high-impact alerts)

**Setup:** No Discord bot or Developer Portal application is required. Create **incoming webhooks** per channel: **Channel settings → Integrations → Webhooks → New Webhook**, then paste the URL into the env vars below.

When a webhook URL is absent or empty, the corresponding **`DiscordService`** method no-ops. The daily **`generate_pre_market_report`** job still upserts **`pre_market_reports`** even if **`DISCORD_WEBHOOK_REPORTS`** is unset (Discord report dispatch is skipped). **`DISCORD_WEBHOOK_ALERTS`** gates **`post_discord_alerts`**: when unset, that job is **not** registered on startup and **`schedule_discord_dispatch`** exits early (no HTTP). Set one or both as needed (same server, different channels = two webhooks).

| Variable | Default | Description |
|----------|---------|-------------|
| `DISCORD_WEBHOOK_REPORTS` | *(none)* | Incoming webhook URL for the **daily pre-market report** rich embed (`backend/services/discord_service.py` → `post_report_embed`). |
| `DISCORD_WEBHOOK_ALERTS` | *(none)* | Incoming webhook URL for **real-time** high-impact news/SEC alerts (`post_alert_embed`). **`post_discord_alerts`** registers on startup only when this is non-empty; classifiers fire **`schedule_discord_dispatch`** in parallel with Twitter **`schedule_dispatch`**. |
| `DISCORD_ALERT_MAX_LOOKBACK_HOURS` | `24` | Safety-net poller lookback for Discord: only considers high-impact rows with `classified_at` within this window and not yet in **`discord_post_log`**. Range 1–168 (1h–7d). |
| `DISCORD_ALERT_CRON_MINUTE` | `*/5` | APScheduler cron-minute expression (Eastern tz) for **`post_discord_alerts`**. Classifier **`schedule_discord_dispatch`** is the real-time path; this run is the backstop. Same syntax as **`TWITTER_POST_CRON_MINUTE`**. |

**Runtime:** `httpx.AsyncClient` POSTs JSON `{"embeds": […]}` to Discord. High-impact alert embeds include **Analysis** (in-app detail) and **Source** / **Filing** (external) link fields when **`APP_URL`** and row URLs are present (`backend/jobs/post_discord_alerts.py` → **`discord_service.post_alert_embed`**). Treat webhook URLs as secrets (full write access to the channel). Dedupe and trigger-vs-poller races are handled by **`discord_post_log`** (`UniqueConstraint` on **`event_type`** + **`event_id`**, same pattern as **`twitter_post_log`**). See **`docs/JOBS_AND_SERVICES.md`** for schedules and hybrid dispatcher design.

### Optional -- Stripe Billing

When these are not set, the billing system is disabled and all authenticated users are treated as Pro tier (convenient for local development without Stripe).

**Production:** Changing billing logic in `backend/routers/billing.py` (or any Python) requires **rebuilding and restarting the backend container** — see `docs/DEPLOYMENT.md`.

| Variable | Description | Example |
|----------|-------------|---------|
| `STRIPE_SECRET_KEY` | Stripe secret API key | `sk_test_...` |
| `STRIPE_PUBLISHABLE_KEY` | Stripe publishable API key (returned to frontend for reference) | `pk_test_...` |
| `STRIPE_WEBHOOK_SECRET` | Stripe webhook endpoint signing secret | `whsec_...` |
| `STRIPE_PRO_PRICE_ID` | Stripe Price ID for the Pro subscription plan | `price_...` |

### Optional -- LLM Classification

Used by the news and SEC filing classification jobs. When `LLM_API_KEY` is not set, classification jobs are skipped.

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_API_KEY` | *(none)* | API key for the LLM provider (OpenAI, Groq, etc.) |
| `LLM_PROVIDER` | `openai` | LLM provider identifier (`openai`, `groq`, etc.) |
| `LLM_MODEL` | `gpt-4o-mini` | Model name to use for classification |

### Optional -- iShares / PFF Proxy (Webshare)

Used by the iShares PFF holdings scraper. VPS/datacenter IPs are often blocked (HTTP 403) by iShares. Configure a static residential proxy (e.g. Webshare) to bypass this. When `ISHARES_PROXY_MODE=off` (the default), no proxy is used and behavior is unchanged.

| Variable | Default | Description |
|----------|---------|-------------|
| `ISHARES_PROXY_URL` | *(none)* | Full proxy URL including credentials: `http://user:pass@host:port`. Required when mode is `always` or `fallback`. |
| `ISHARES_PROXY_MODE` | `off` | Proxy routing mode. `off` = direct only; `always` = always route PFF fetch via proxy; `fallback` = try direct first, retry via proxy only if fetch returns no holdings and has errors. |

> **Password safety:** The proxy password is never written to logs. Log lines show `http://user:***@host:port`.

### Optional -- QuantumOnline Scraping

Used by the IPO listings scraper job. When not set, the job is not registered.

| Variable | Description | Example |
|----------|-------------|---------|
| `QOL_USERNAME` | QuantumOnline login username | `your-username` |
| `QOL_PASSWORD` | QuantumOnline login password | `your-password` |

### Optional -- Observability & Operations

| Variable | Default | Description |
|----------|---------|-------------|
| `LOG_FORMAT` | `json` | Log output format: `json` (structured) or `text` (human-readable) |
| `SENTRY_DSN` | *(none)* | Sentry DSN for error tracking. When empty, Sentry is disabled. |
| `SENTRY_ENVIRONMENT` | `production` | Sentry environment tag (`production`, `staging`, `development`) |
| `APP_VERSION` | `0.1.0` | Application version reported to Sentry |
| `ALERT_WEBHOOK_URL` | *(none)* | Webhook URL for operational alerts (data freshness, job failures) |

### Optional -- CORS

| Variable | Default | Description |
|----------|---------|-------------|
| `ALLOWED_ORIGINS` | `http://localhost:3000,http://127.0.0.1:3000` | Comma-separated list of allowed CORS origins. Also accepts JSON array format. |

---

## Frontend (`frontend/.env.local`)

These are read by Next.js at build time (prefixed `NEXT_PUBLIC_`) or server-side at runtime.

### Required

| Variable | Description | Example |
|----------|-------------|---------|
| `NEXTAUTH_SECRET` | Secret key for NextAuth JWT session encryption. Must be set. | `change-me-to-a-random-64-char-string` |

### Required for Backend Communication

| Variable | Default | Description |
|----------|---------|-------------|
| `NEXT_PUBLIC_API_URL` | `http://localhost:8000` | Backend API base URL. Used by `auth.ts` and `apiClient.ts` for all API calls. |

The frontend uses NextAuth JWT session fields for `accessToken`, `refreshToken`, and `accessTokenExpires`, plus **`subscriptionTier`** / **`subscriptionValidUntil`** copied from the login response and refreshed from **`POST /api/auth/refresh`** on each rotation. **`POST /api/auth/refresh` is only invoked from the NextAuth JWT callback** (`frontend/src/auth.ts`). `SessionProvider` uses a **refetch interval** so the callback runs periodically; on **401**, `apiClient` triggers `getSession()` (not a direct backend refresh) so the same path renews tokens. No extra `NEXT_PUBLIC_*` env vars are required for refresh.

### Optional -- Sentry

| Variable | Default | Description |
|----------|---------|-------------|
| `NEXT_PUBLIC_SENTRY_DSN` | *(none)* | Sentry DSN for frontend error tracking. When empty, Sentry is disabled. |
| `NEXT_PUBLIC_SENTRY_ENVIRONMENT` | `production` | Sentry environment tag |
| `NEXT_PUBLIC_APP_VERSION` | `0.1.0` | App version reported to Sentry releases |

**Build behavior:** Production `npm run build` wraps [`frontend/next.config.mjs`](../frontend/next.config.mjs) with `@sentry/nextjs` `withSentryConfig`. Local `npm run dev` uses the plain Next config (no Sentry wrapper) to keep the dev server lighter; env vars above still apply when Sentry client code initializes.

---

## Production-Only Variables (`docker-compose.prod.yml`)

These are used by the production Docker Compose file and are typically set in a `.env.prod` file at the repository root.

| Variable | Description | Example |
|----------|-------------|---------|
| `POSTGRES_USER` | PostgreSQL superuser name | `postgres` |
| `POSTGRES_PASSWORD` | PostgreSQL superuser password | `strong-random-password` |
| `POSTGRES_DB` | PostgreSQL database name | `pst_db` |
| `DOMAIN_NAME` | Public domain for TLS certificate | `app.example.com` |
| `LETSENCRYPT_EMAIL` | Email for Let's Encrypt notifications | `ops@example.com` |
| `BACKUP_REMOTE_PATH` | rclone remote path for database backups | `r2:pst-backups` |
| `BACKUP_PREFIX` | Filename prefix for backup archives | `pst_db` |
| `BACKUP_RETENTION_DAYS` | Days to retain backups | `30` |
| `BACKUP_KEEP_COUNT` | Maximum number of backups to keep | `30` |
| `BACKUP_CRON_SCHEDULE` | Cron expression for backup timing | `0 3 * * *` |
| `BACKUP_TIMEZONE` | Timezone for backup schedule | `UTC` |
| `TWITTER_API_KEY` | OAuth1.0a consumer key (optional; see Backend Twitter section) | *(from Developer Portal)* |
| `TWITTER_API_SECRET` | OAuth 1.0a consumer secret | *(from Developer Portal)* |
| `TWITTER_ACCESS_TOKEN` | OAuth 1.0a access token (user context, Read+Write) | *(regenerate after enabling write)* |
| `TWITTER_ACCESS_TOKEN_SECRET` | OAuth 1.0a access token secret | *(regenerate after enabling write)* |
| `DISCORD_WEBHOOK_REPORTS` | Optional; daily pre-market embed (see Backend Discord section) | *(incoming webhook URL)* |
| `DISCORD_WEBHOOK_ALERTS` | Optional; high-impact news/SEC alerts + **`post_discord_alerts`** job | *(incoming webhook URL)* |
| `DISCORD_ALERT_MAX_LOOKBACK_HOURS` | Optional; Discord poller lookback (default `24`) | `24` |
| `DISCORD_ALERT_CRON_MINUTE` | Optional; Discord poller cadence (default `*/5`) | `*/5` |

Set the four Twitter variables in **`.env.prod`** at the repo root; `docker-compose.prod.yml` passes them into the **backend** service. Omit all four to keep auto-posting disabled. For Discord, set **`DISCORD_WEBHOOK_REPORTS`** / **`DISCORD_WEBHOOK_ALERTS`** (and optional **`DISCORD_ALERT_MAX_LOOKBACK_HOURS`**, **`DISCORD_ALERT_CRON_MINUTE`**) in **`.env.prod`**; **`docker-compose.prod.yml`** forwards those keys to the backend container.

---

## Notes

- **Secret generation**: For `JWT_SECRET` and `NEXTAUTH_SECRET`, generate a random string: `openssl rand -hex 32`
- **Stripe test mode**: Use `sk_test_` / `pk_test_` keys during development. Run `stripe listen --forward-to localhost:8000/api/billing/webhook` to forward webhooks locally.
- **Local dev shortcut**: When `STRIPE_SECRET_KEY` is not set, `require_tier("pro")` passes all authenticated users as Pro, so you can develop Pro features without Stripe configured.
- **`NEXT_PUBLIC_` prefix**: Variables prefixed with `NEXT_PUBLIC_` are embedded into the client bundle at build time. Changing them requires a rebuild.
