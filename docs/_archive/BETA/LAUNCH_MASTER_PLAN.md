# Beta Launch Master Plan

> **Purpose**: High-level coordination document for transitioning the Preferred Stock Trader webapp from prototype to Beta launch (~50-200 users). Each track provides enough context for a separate planning agent to create a detailed execution plan without re-exploring the codebase.
>
> **Constraint**: No new features. This is strictly hardening, security, deployment, billing, UX overhaul, and observability.
>
> **Target**: Single VPS deployment (DigitalOcean Droplet or similar) with Docker Compose. Minimal infrastructure complexity.

---

## Current System State

### What Works

- 16 pages fully functional (Home, Screener, Security Detail, Common Stock, ETF Holdings, News, SEC Filings, Calendar, Maps, Groups, Yield Calculator, Portfolio, Admin, Login, Register, Profile)
- 9 scheduled jobs via APScheduler (prices, dividends, earnings, news, ETF holdings, benchmarks, news classify, SEC filing classify, publisher scout)
- JWT authentication with admin role separation
- Redis caching layer (60s TTL on screener and security lookups)
- ~700 securities with pre-computed yield calculations (CY, YTC, YTM, YTW, XIRR variants)
- LLM-powered news and SEC filing classification with chart markers
- ETF holdings scraped from 5 fund providers (iShares, Invesco, First Trust, plus FMP fallback)
- Separate DB connection pools for web requests vs background jobs
- Admin panel with manual job triggers, classification audit, data quality dashboard

### Tech Stack

| Layer | Technology |
|-------|-----------|
| Frontend | Next.js 16, TypeScript, Tailwind CSS v4, AG Grid, Lightweight Charts, D3.js |
| Backend | Python 3.12, FastAPI, SQLAlchemy 2.0 async, APScheduler, Pydantic v2 |
| Database | PostgreSQL 16, Redis 7 |
| Auth | NextAuth (frontend) + JWT/bcrypt (backend) |
| External APIs | FMP (prices/dividends/news/earnings/filings), FRED (benchmarks), iShares/Invesco/First Trust scrapers |

### Key File Locations

| Category | Path |
|----------|------|
| Backend entry point | `backend/main.py` |
| Database config (two pools) | `backend/database.py` |
| Auth (JWT, password hashing) | `backend/auth.py` |
| Scheduler and all job definitions | `backend/jobs/scheduler.py` |
| Individual job modules | `backend/jobs/*.py` |
| External service integrations | `backend/services/*.py` |
| API routers | `backend/routers/*.py` |
| ORM models | `backend/models/*.py` |
| Financial calculations | `backend/calculations/*.py` |
| Alembic migrations | `backend/alembic/versions/*.py` |
| Frontend pages | `frontend/src/app/*/page.tsx` |
| Shared components | `frontend/src/components/*.tsx` |
| API client | `frontend/src/lib/apiClient.ts` |
| Frontend auth | `frontend/src/auth.ts` |
| Docker services | `docker-compose.yml` (Postgres + Redis only) |
| Python dependencies | `backend/requirements.txt` |
| Prototype documentation | `docs/DEMO/*.md` |

### Incomplete Milestones

| ID | Status | Beta Impact |
|----|--------|-------------|
| M14.8 | Unchecked: verify CY FLOAT values match CSV | Must verify in Track 4 |
| M21D | PSK scraper (SSGA) | Deferred post-beta |
| M20.11 | Collapsible column groups | Cancelled |
| M36 | Stripe subscriptions | Track 7 |
| M37 | Performance and polish | Covered by Tracks 5, 6 |
| M38 | Production deployment | Track 2 |

---

## Track 1: Security Baseline

### Goal

Eliminate all known security vulnerabilities so the application can safely handle real user credentials and sessions in production.

### Why It Matters

The app currently has a hardcoded JWT secret fallback, a deprecated JWT library with known CVEs, no rate limiting, and CORS locked to localhost. Any of these would be a critical vulnerability in production. This track must be completed before any user-facing deployment.

### Current State and Known Issues

**JWT secret fallback (CRITICAL)**:
- `backend/auth.py` line 22: `JWT_SECRET = os.getenv("JWT_SECRET", "dev-jwt-secret-change-me")`
- `frontend/src/auth.ts` line 24: `secret: process.env.NEXTAUTH_SECRET ?? "dev-jwt-secret-change-me"`
- If env vars are missing in production, anyone can forge tokens with the default secret.

**Deprecated JWT library (CRITICAL)**:
- `backend/requirements.txt` uses `python-jose[cryptography]` (unpinned)
- python-jose is unmaintained with known CVE-2024-33663 (ECDSA signature bypass)
- Must migrate to `PyJWT` -- affects `backend/auth.py` (encode/decode calls) and `requirements.txt`

**No rate limiting (HIGH)**:
- No middleware or per-endpoint rate limiting anywhere in the backend
- Auth endpoints (`/api/auth/login`, `/api/auth/register`) are brute-forceable
- LLM and FMP services handle external rate limits, but our own API is unprotected

**CORS locked to localhost (HIGH)**:
- `backend/main.py` lines 88-97: `allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"]`
- Production domain must be added; `allow_methods=["*"]` and `allow_headers=["*"]` are overly permissive

**No global exception handler (HIGH)**:
- FastAPI default returns 500 with internal error details for unhandled exceptions
- No `app.add_exception_handler` defined in `main.py`
- Stack traces could leak to users in production

**Input validation gaps (MEDIUM)**:
- `VoteRequest` in `backend/routers/comments.py` line 57: `value: int` has no `Field` constraint
- Some admin endpoints accept raw strings without sanitization

**Password policy (MEDIUM)**:
- `RegisterRequest` has `min_length=6` for password -- may want stronger requirements for production

### Scope

**In scope**: JWT secret validation, python-jose migration, rate limiting on auth + public endpoints, CORS configuration for production, global exception handler, input validation audit, security headers (X-Content-Type-Options, X-Frame-Options, etc.)

**Out of scope**: CSRF (API uses Bearer tokens exclusively, not cookies), OAuth/social login, 2FA, IP allowlisting

### Dependencies

- None. This track has no prerequisites and should be done first.
- Track 2 (Deployment) depends on this track being complete.

### Risks

- Migrating python-jose to PyJWT may change token encoding behavior -- existing tokens in any test databases will be invalidated. This is acceptable for beta but must be noted.
- Rate limiting must not break the admin panel's manual job trigger buttons (they make rapid sequential requests).
- CORS must be configurable via environment variable so the same code works in dev and production.

### Expected Deliverables

- Backend refuses to start if `JWT_SECRET` is not set (no fallback)
- `python-jose` replaced by `PyJWT` in all files
- Rate limiting middleware active on auth and public API endpoints
- CORS origins loaded from environment variable
- Global exception handler returns sanitized 500 responses
- Security headers middleware added
- All Pydantic request models audited for proper Field constraints

---

## Track 2: Deployment Architecture

### Goal

Create a reproducible, single-command production deployment on a single VPS that runs the full stack (frontend, backend, PostgreSQL, Redis, Playwright) behind HTTPS.

### Why It Matters

The app currently has no Dockerfile, no production configuration, and no deployment pipeline. Without this track, there is no way to run the application outside of a developer's local machine.

### Current State and Known Issues

**No backend Dockerfile**:
- The backend runs directly via `uvicorn main:app --reload --port 8000`
- Playwright browsers (Chromium) must be installed for Invesco and First Trust scrapers
- Dependencies in `backend/requirements.txt` have loose version pins (e.g., `fastapi>=0.100.0`)
- `scipy>=1.17.0` is a likely typo (scipy 1.17 does not exist) -- needs verification

**Docker Compose is dev-only**:
- `docker-compose.yml` only runs PostgreSQL and Redis
- `POSTGRES_PASSWORD: postgres` hardcoded
- No volume mount strategy for production data persistence

**No frontend build/deploy config**:
- `frontend/next.config.mjs` is minimal
- Build script: `npm run build` (standard Next.js)
- Planned for Vercel but could also be containerized

**Environment variable handling**:
- `python-dotenv` loads `.env` in `main.py` before other imports
- No validation that required env vars are present at startup
- Production secrets (JWT_SECRET, DATABASE_URL, FMP_API_KEY, etc.) must be injected securely

**Playwright in production**:
- Invesco scraper (`backend/services/invesco_service.py`) uses Playwright headless Chromium
- First Trust scraper (`backend/services/first_trust_service.py`) uses Playwright + BeautifulSoup
- First Trust requires a US/EU exit IP (geo-blocks some regions)
- Playwright needs `playwright install chromium` in the Docker image

**Database migrations**:
- Alembic is configured in `backend/alembic/` with `env.py` using `DATABASE_URL`
- Migrations must run before the app starts in production
- No rollback strategy documented

### Scope

**In scope**: Backend Dockerfile (multi-stage, includes Playwright), production docker-compose.yml, Nginx reverse proxy with SSL (Let's Encrypt), env var validation at startup, Alembic migration on deploy, automated database backups (pg_dump cron), frontend deployment (Vercel or containerized), basic CI/CD (GitHub Actions: lint + build + deploy on push to main), domain and DNS setup

**Out of scope**: Kubernetes, multi-region, auto-scaling, blue-green deployments (all overkill for 50-200 users)

### Architecture Target

```
[Cloudflare DNS/CDN]
        |
   [VPS (DigitalOcean Droplet)]
        |
   [Nginx reverse proxy + SSL]
       / \
[Next.js]  [FastAPI + Uvicorn]
              |         |
         [PostgreSQL]  [Redis]
              |
      [Daily pg_dump backup -> object storage]
```

Single machine, Docker Compose orchestration, Nginx handles TLS termination and proxies to the frontend and backend containers.

### Dependencies

- Track 1 (Security Baseline) should be complete so the Dockerfile includes hardened auth, rate limiting, and proper CORS.

### Risks

- Playwright inside Docker significantly increases image size (~400MB for Chromium). Consider a separate lightweight scraper container or installing only Chromium (not Firefox/WebKit).
- First Trust scraper geo-blocking may require testing from the VPS region before committing to a provider.
- Database backups must be tested by restoring to a fresh instance -- untested backups are not backups.
- `requirements.txt` loose version pins could cause build failures if a dependency releases a breaking change. Pin exact versions in the production requirements file.

### Expected Deliverables

- `Dockerfile` for backend (multi-stage, includes Playwright Chromium)
- `Dockerfile` for frontend (or Vercel deployment config)
- `docker-compose.prod.yml` with all services, proper secrets handling, health checks
- `nginx.conf` with SSL termination, reverse proxy rules
- Startup script that runs Alembic migrations then starts Uvicorn
- `backend/config.py` with Pydantic `BaseSettings` that validates all required env vars at import time
- Database backup cron job (daily pg_dump to DigitalOcean Spaces or S3)
- GitHub Actions workflow: lint, build, deploy
- Deployment runbook document (`docs/BETA/DEPLOY_RUNBOOK.md`)

---

## Track 3: Scheduler and Job Reliability

### Goal

Ensure all 9 scheduled jobs run reliably in production, recover from transient failures, and report problems before users notice stale data.

### Why It Matters

The scheduler is the engine that keeps data fresh. If price fetching silently fails for a day, every yield calculation on the site becomes stale and potentially misleading. At 50-200 users, manual monitoring is not scalable.

### Current State and Known Issues

**Job definitions** (`backend/jobs/scheduler.py`):

| Job | Schedule | Key dependency |
|-----|----------|---------------|
| `fetch_etf_holdings_daily` | Mon-Fri 6:00 AM ET | iShares (HTTP), Invesco (Playwright), First Trust (Playwright) |
| `fetch_prices_market_hours` | Mon-Fri every 5 min 9:30-16:00 ET | FMP API key |
| `fetch_earnings_daily` | Mon-Fri 7:00 AM ET | FMP API key |
| `fetch_dividends_daily` | Mon-Fri 7:30 AM ET | FMP API key |
| `fetch_news_5min` | Every 5 min (7 days) | FMP API key |
| `scout_news_publishers_daily` | Mon-Fri 9:00 AM ET | FMP API key |
| `classify_sec_filings_30min` | Mon-Fri :15/:45, 6-18 ET | FMP + LLM API key |
| `classify_news_5min` | Every 5 min | LLM API key |
| `purge_job_logs_daily` | Daily 2:00 AM ET | None |

**No retry logic**: If a job fails, it waits for the next cron interval. A 6 AM ETF fetch failure means no ETF data until the next business day.

**Job logging**: `backend/services/job_log.py` records to PostgreSQL with status, duration, error message. But log persistence itself catches and swallows exceptions (line 58), so a DB connection failure during logging is silently lost.

**Concurrency guards**: All jobs use `max_instances=1` and `coalesce=True`. Manual triggers in admin panel use in-memory flags (`_running_fetches`, etc.) to prevent double-runs.

**Playwright fragility**: Invesco and First Trust scrapers depend on website HTML structure. A layout change breaks the scraper silently. Browser state caching (`.invesco_browser_state.json`, `.first_trust_browser_state.json`) can go stale.

**LLM classifier**: Uses `asyncio.Semaphore(3)` for bounded concurrency. Retries up to 3 times with exponential backoff on 429/timeout. `LLMTransientError` leaves articles unclassified for next run (good pattern).

**Separate DB pool**: Jobs use `job_engine` / `job_session_maker` (pool_size=3, max_overflow=5), isolated from web pool. Staggered cron times reduce contention.

### Scope

**In scope**: Retry logic for FMP/FRED API failures, circuit breaker pattern for Playwright scrapers, stale data detection (alert if prices older than X hours during market hours), job health endpoint for monitoring, improved job log resilience, scraper self-healing (clear browser state and retry on failure)

**Out of scope**: Rewriting the scheduler to use Celery/Redis Queue (APScheduler is adequate for this scale), adding new data sources

### Dependencies

- Track 2 (Deployment) should be in progress so jobs can be tested in a production-like environment.
- Track 5 (Observability) will consume the alerts this track produces.

### Risks

- Adding retry logic to Playwright scrapers can cause long-running jobs that overlap with other scheduled work. Respect `max_instances=1` and add timeout limits.
- Stale browser state files (`.invesco_browser_state.json`) may cause repeated failures in production. The circuit breaker should delete state files and retry with a fresh browser context.
- FMP API rate limits vary by plan. The current FMP plan (Ultimate, ~$149/mo) allows generous batch requests, but retry logic should include backoff to avoid hitting limits.

### Expected Deliverables

- Configurable retry decorator for API-dependent jobs (max retries, backoff)
- Circuit breaker for Playwright scrapers (fail threshold, reset timeout, state file cleanup)
- `GET /api/admin/scheduler/health` endpoint returning per-job last-success time and staleness flag
- Stale data check: if `prices.fetched_at` is older than 30 minutes during market hours, log a warning
- Job log fallback: if DB write fails, write to a local file as fallback
- All existing job tests still pass

---

## Track 4: Data Correctness Verification

### Goal

Verify that all financial calculations produce correct results and establish automated regression checks that prevent future data corruption.

### Why It Matters

This is a financial research tool. If Current Yield shows 9% when the real value is 6%, users make bad trading decisions. Trust in the data is the core product value. One visibly wrong number destroys credibility.

### Current State and Known Issues

**Calculation engine** (`backend/calculations/`):
- `current_yield.py` -- CY Fixed, CY Div, CY Float, CY Stripped
- `accumulated_dividend.py` -- days since payment, accrued amount
- `stripped_price.py` -- Last - Accumulated Dividend, Par Stripped %
- `yield_to_call.py` -- YTC Simple, YTC XIRR, YTC30
- `yield_to_maturity.py` -- YTM Simple, YTM XIRR
- `yield_to_worst.py` -- YTW = min(all yields)
- `floating_rate.py` -- effective coupon with benchmark + spread + ARRC, floor/cap
- `dividends_until_date.py` -- future dividend projection
- `xirr.py` -- XIRR solver using scipy.optimize.brentq

**Existing tests** (`backend/tests/`):
- `test_current_yield.py`, `test_accumulated_dividend.py` and a few others exist
- Coverage is incomplete -- no tests for floating rate CY, YTC/YTM edge cases, or YTW selection logic
- M14.8 (verify CY FLOAT against CSV) is still unchecked

**Known reference data**: `Sentian/Screener/Screener_fullDB_filled_with_data_24.02.2026.csv` contains known-good values for all calculations. Tolerance: 0.01 for percentages.

**Data freshness**: No automated check that prices, dividends, or benchmark rates are current. If FRED API fails silently, floating rate calculations use stale SOFR.

**Batch recalculation**: `POST /api/admin/calculations/run` triggers `run_cy_batch()` for all or specified symbols. Recalculations are also triggered after price/benchmark updates.

### Scope

**In scope**: Complete the M14.8 verification (CY FLOAT vs CSV), expand test coverage for all calculation modules, add automated regression test suite comparing computed values against CSV reference data, add data freshness checks (benchmark rates, prices, dividends), add a data integrity endpoint for the admin panel

**Out of scope**: Changing any calculation formulas, adding new calculation types

### Dependencies

- None for the verification work. Can run in parallel with other tracks.
- Track 3 (Scheduler Reliability) ensures data stays fresh going forward.

### Risks

- CY FLOAT discrepancies may reveal bugs in `floating_rate.py` or incorrect benchmark mappings. Fix calculation bugs but do not change the formula methodology without developer approval.
- CSV reference data is from 2026-02-24. Prices and benchmarks have changed since then. Tests should use the CSV's point-in-time snapshot data, not live data.
- Some securities have edge cases (suspended dividends, special rate types, missing data) that may legitimately produce NULL yields. Do not force calculations where data is insufficient.

### Expected Deliverables

- M14.8 completed: CY FLOAT verified for all floaters against CSV
- Test coverage for every function in `backend/calculations/` with at least 3 test cases each
- Regression test script that compares all ~700 securities' calculated metrics against the CSV reference (within tolerance)
- `GET /api/admin/data-quality/freshness` endpoint showing age of latest price, dividend, benchmark data
- Report documenting any discrepancies found and how they were resolved

---

## Track 5: Observability and Monitoring

### Goal

Add structured logging, error tracking, uptime monitoring, and alerting so problems are detected before users report them.

### Why It Matters

In production, you cannot SSH into the server and tail logs every time something seems wrong. With 50-200 users, you need automated detection of errors, stale data, and degraded performance. Without observability, you are flying blind.

### Current State and Known Issues

**Logging**:
- `backend/main.py` lines 32-66: `dictConfig` with `StreamHandler`, INFO level
- Loggers used across scheduler, services, routers
- No structured logging (JSON format) -- logs are plain text, difficult to search in production
- No request ID / correlation ID for tracing a request across log lines

**Error tracking**:
- No Sentry or equivalent. Planned in M37.8 but not implemented.
- Unhandled exceptions return raw 500s (fixed in Track 1's global exception handler)

**Metrics**:
- No application metrics (request latency, error rate, job duration histograms)
- Job log records duration_ms per job run, but this is only queryable via admin panel

**Health checks**:
- `GET /health` returns `{"status": "ok"}` -- does not check DB or Redis connectivity
- No readiness/liveness probes for container orchestration

**Frontend error tracking**:
- No error boundaries (React)
- No Sentry or equivalent on the frontend
- Console errors are the only signal

### Scope

**In scope**: Structured JSON logging (backend), Sentry integration (backend + frontend), enhanced health endpoint (checks DB + Redis), request ID middleware, uptime monitoring setup (UptimeRobot or similar, free tier), frontend error boundary wrapper, stale data alert (email or webhook when prices/benchmarks are outdated)

**Out of scope**: Custom metrics dashboards (Grafana/Prometheus), distributed tracing, log aggregation service (ELK stack) -- all overkill for this scale

### Dependencies

- Track 1 (Security) should be done so the global exception handler feeds into Sentry.
- Track 2 (Deployment) should be done so monitoring can be configured for the production environment.
- Track 3 (Scheduler Reliability) produces the stale data signals this track surfaces.

### Risks

- Sentry free tier has a 5K events/month limit. Noisy logging (e.g., every 5-min job success) will burn through the quota. Only send errors and warnings to Sentry; keep info/debug in structured logs.
- Adding middleware for request IDs and structured logging must not measurably impact response latency.

### Expected Deliverables

- Backend logs in JSON format with timestamp, level, logger, request_id, message
- Sentry SDK integrated in backend (`sentry-sdk[fastapi]`) and frontend (`@sentry/nextjs`)
- `GET /health` checks DB connectivity and Redis connectivity, returns degraded status if either fails
- Request ID middleware that generates UUID per request and includes it in all log lines and response headers
- Frontend React error boundary that catches render errors and reports to Sentry
- UptimeRobot (or equivalent) monitoring the `/health` endpoint with email alerts
- Stale data alert: if prices are older than 1 hour during market hours, send alert via webhook or email

---

## Track 6: UX Overhaul

### Goal

Redesign the user experience across all pages to achieve a polished, professional product suitable for paying users -- covering layout, visual consistency, data density, navigation, theming, error handling, and new user onboarding.

### Why It Matters

The current UI was built feature-by-feature during the prototype phase. Each page works individually but the overall experience lacks visual coherence, consistent information hierarchy, and the kind of polish that paying users expect from a financial research tool. This is the largest track and the one most visible to users.

### Current State and Known Issues

**Pages and their current implementation**:

| Page | File | Current State |
|------|------|--------------|
| Home (Dashboard) | `frontend/src/app/page.tsx` | 6 rows of widgets (benchmarks, breadth, movers, events, rates, news). Functional but dense. |
| Screener | `frontend/src/app/screener/page.tsx` | AG Grid with 150+ columns, 5 preset views, saved screeners. Core functionality solid. |
| Security Detail | `frontend/src/app/security/[symbol]/page.tsx` | Hero + chart + stats + dividends + float + ratings + ETF + news + filings + comments. Long page. |
| Common Stock | `frontend/src/app/stock/[symbol]/page.tsx` | Hero + chart + fundamentals + preferred issues list. |
| ETF Holdings | `frontend/src/app/etf-holdings/page.tsx` | Dropdown + date picker + holdings table + comparison mode. |
| News | `frontend/src/app/news/page.tsx` | Section cards (SeekingAlpha, Press Releases, Analysis, YouTube) + All News. Market-moving toggle. |
| SEC Filings | `frontend/src/app/sec-filings/page.tsx` | Search box + results table with impact badges. |
| Calendar | `frontend/src/app/calendar/page.tsx` | Accordion layout per day. Dividend + Earnings tabs. |
| Maps | `frontend/src/app/maps/page.tsx` | D3 treemap. Color/size toggles. |
| Groups | `frontend/src/app/groups/page.tsx` | Dropdown for grouping dimension + stats table. |
| Yield Calculator | `frontend/src/app/yield-calculator/page.tsx` | Full calculator with load-from-symbol, cash flow table. |
| Portfolio | `frontend/src/app/portfolio/page.tsx` | CRUD portfolios + positions + P&L + CSV export. |
| Admin | `frontend/src/app/admin/page.tsx` | Large page with many sections for data management. |
| Profile | `frontend/src/app/profile/page.tsx` | Account + Billing (placeholder) + Notifications + Plan tabs. |
| Login / Register | `frontend/src/app/login/page.tsx`, `register/page.tsx` | Basic forms. |

**Shared components**: `Header.tsx`, `Footer.tsx`, `ThemeToggle.tsx`, `GlobalSearch.tsx`, `AuthProvider.tsx`, `RequireAuth.tsx`, `PriceChart.tsx`

**Styling**: Tailwind CSS v4 utility classes. Dark theme is default. No design system or shared component library (no consistent card, button, badge, or table styles across pages).

**Error handling in UI**:
- Per-page `useState<string | null>` for errors
- Inline error display with "Retry" in some pages
- No error boundaries (React)
- No 404 or 500 error pages
- No loading skeletons (pages show nothing or a spinner while data loads)

**Navigation**: Horizontal nav bar in header with all page links. `GlobalSearch` component between nav and auth controls. Active link highlighted.

**Responsive design**: Not implemented. No hamburger menu. Screener and data-heavy pages will be unusable on mobile/tablet.

### Scope

This track is broken into sub-areas. The planning agent for this track should create detailed plans for each:

**6A: Design System Foundation**
- Establish shared Tailwind component patterns (card, button variants, badge, table, stat display, section heading). Primary button color: Tailwind blue-600/500 (see TRACK6A_COMPONENT_REFERENCE.md and TRACK6A_COLOR_MAPPING.md).
- Define consistent spacing scale, border radius, shadow levels
- Dark/light theme color tokens (ensure all pages use the same palette, not ad-hoc colors)
- Typography scale (headings, body, captions, data values)

**6B: Page Layout Restructuring**
- Review information hierarchy on each page
- Improve widget arrangement on the Dashboard
- Improve data density vs whitespace balance
- Consistent card/section patterns across pages
- Consistent header/hero patterns for detail pages (Security Detail, Common Stock)

**6C: Navigation and User Flow**
- Evaluate the horizontal nav bar (does it scale with all these pages?)
- Improve cross-page linking (e.g., from screener row to security detail, from news article to affected securities)
- Breadcrumb or back-navigation patterns for detail pages

**6D: Error States and Loading**
- React error boundary wrapper component
- 404 page (route not found)
- 500 page (unexpected error)
- Loading skeleton components for each page type (table skeleton, card skeleton, chart skeleton)
- Empty state designs (no data, no results, no portfolio)

**6E: Dark/Light Theme Consistency**
- Audit all pages for theme consistency
- Fix any hardcoded colors that don't respect theme
- Ensure sufficient contrast ratios (WCAG AA)
- Charts and visualizations must work in both themes

**6F: New User Onboarding**
- Landing page for unauthenticated users (what is this product, why should they sign up)
- First-login experience (what to do first, how to use the screener)
- This does NOT need to be elaborate -- a clean landing page and a brief "getting started" guide is sufficient for beta

**6G: Mobile / Responsive Basics**
- Hamburger menu for mobile header
- Responsive layout for non-table pages (Dashboard, News, Calendar, etc.)
- Screener: horizontal scroll with pinned symbol column on mobile
- Minimum viable mobile experience -- full responsive polish can be post-beta

### Dependencies

- This track can start immediately (no dependency on other tracks).
- The design system foundation (6A) should be done first within this track, then applied to all other sub-areas.
- Track 1 (Security) and Track 2 (Deployment) are independent and can run in parallel.

### Risks

- UX work is subjective and can expand indefinitely. Each sub-area must have a clear "done" definition in its detailed plan.
- Changing page layouts may break existing functionality. Each page change should be visually verified before and after.
- AG Grid customization (screener) is constrained by the Community edition -- row grouping and advanced features require Enterprise.
- The landing page / onboarding must not promise features that don't exist yet (e.g., don't show "Alerts" or "Watchlists" if those aren't built).

### Expected Deliverables

- Shared Tailwind component patterns documented and applied across all pages
- All 16 pages updated with consistent visual language
- Error boundary, 404 page, 500 page, loading skeletons functional
- Dark/light theme working correctly on every page
- Landing page for unauthenticated visitors
- Basic mobile responsiveness (hamburger menu, responsive non-table pages)

---

## Track 7: Billing Integration

### Goal

Integrate Stripe to support Free, Basic, and Pro subscription tiers, gate features by tier, and provide self-service subscription management.

### Why It Matters

This is a paid SaaS product. Without billing, there is no revenue. The DB schema already has Stripe columns (`stripe_customer_id`, `stripe_subscription_id`, `subscription_valid_until` on the `users` table) but no integration exists. The Profile page has placeholder billing UI with "Stripe portal coming soon" tooltips.

### Current State and Known Issues

**Database schema ready**:
- `users` table has `stripe_customer_id` (varchar, nullable), `stripe_subscription_id` (varchar, nullable), `subscription_valid_until` (timestamptz, nullable)
- These columns exist in the ORM model but are never written to

**Planned tiers** (from `docs/DEMO/ARCHITECTURE.md`):
- Free: basic screener with limited columns
- Basic ($9.99/mo): full screener, portfolio, yield calculator
- Pro ($29.99/mo): everything including alerts, advanced features

**Frontend placeholders**:
- `frontend/src/app/profile/page.tsx` has a Billing tab with "Manage Subscription" and "Upgrade" buttons that show tooltips saying "Stripe portal coming soon"
- No pricing page exists

**Environment variables documented but unused**:
- `STRIPE_PUBLISHABLE_KEY`, `STRIPE_SECRET_KEY`, `STRIPE_WEBHOOK_SECRET` listed in docs

**Feature gating design decision** (from `docs/DEMO/ARCHITECTURE.md`):
- "Subscription tiers gate features, not data" -- free users see limited columns, paid users see everything
- Frontend controls which columns/features render; backend enforces on protected endpoints

### Scope

**In scope**: Stripe account setup, product/price creation, checkout flow (Stripe Checkout redirect), webhook handler for subscription lifecycle events (created, updated, cancelled, payment failed), feature gating middleware (backend + frontend), subscription management via Stripe Customer Portal, pricing page

**Out of scope**: Annual billing (monthly only for beta), team/enterprise plans, invoicing, tax calculation, coupon codes

**Fallback for beta launch**: If Stripe is not ready, the app can launch with manual access grants (admin sets `subscription_valid_until` directly in the DB). This is acceptable for the first 50 users but not sustainable.

### Dependencies

- Track 1 (Security) must be done -- payment flows require proper auth and HTTPS
- Track 2 (Deployment) must be done -- Stripe webhooks need a publicly accessible HTTPS endpoint
- Track 6 (UX) should establish the design system before building the pricing page and billing UI

### Risks

- Stripe webhook delivery requires a publicly accessible endpoint with proper signature verification. Test webhooks using Stripe CLI locally before production.
- Subscription status must be checked on every request to gated features. Cache the subscription status (e.g., in JWT claims or Redis) to avoid a DB query per request.
- Trial periods, grace periods after payment failure, and plan downgrades all have edge cases. Keep the initial implementation simple: active subscription = access, everything else = free tier.
- Do not store full card numbers or sensitive payment data in your database. Stripe handles all PCI compliance.

### Expected Deliverables

- Stripe Products and Prices created (Free, Basic $9.99/mo, Pro $29.99/mo)
- `POST /api/billing/create-checkout-session` endpoint
- `POST /api/billing/webhook` endpoint handling subscription events
- `GET /api/billing/portal-session` endpoint for Stripe Customer Portal redirect
- Backend middleware that reads user subscription tier and passes it to route handlers
- Frontend pricing page with plan comparison and checkout buttons
- Profile billing tab wired to real subscription data and portal link
- Feature gating applied to screener columns, portfolio, yield calculator per tier definition
- Stripe test mode end-to-end verified with test credit cards

---

## Execution Order

### Recommended Sequence

```
Phase 1 (Foundation) -- do first, in parallel:
  Track 1: Security Baseline
  Track 6A: Design System Foundation (can start immediately)
  Track 4: Data Correctness Verification (independent, can run in parallel)

Phase 2 (Infrastructure) -- after Track 1:
  Track 2: Deployment Architecture

Phase 3 (Reliability) -- after Track 2:
  Track 3: Scheduler & Job Reliability
  Track 5: Observability & Monitoring

Phase 4 (Product) -- after design system, after deployment:
  Track 6B-6G: UX Overhaul (remaining sub-areas)
  Track 7: Billing Integration

Phase 5 (Final):
  Integration testing across all tracks
  Smoke test on production
  Beta launch
```

### Parallelism

| Can run in parallel | Reason |
|-------------------|--------|
| Track 1 + Track 4 + Track 6A | No file conflicts, independent concerns |
| Track 3 + Track 5 | Both modify backend infrastructure but different files |
| Track 6B-6G + Track 7 | Frontend pages vs billing backend, minimal overlap |

### What blocks what

| Blocked track | Waiting for |
|--------------|------------|
| Track 2 (Deployment) | Track 1 (Security) |
| Track 3 (Scheduler) | Track 2 (Deployment) partially -- needs production-like env for testing |
| Track 5 (Observability) | Track 1 (Security) for global exception handler, Track 2 for production env |
| Track 7 (Billing) | Track 1 (Security), Track 2 (Deployment) for webhooks |

---

## Definition of "Beta Launch Ready"

The application is Beta Launch Ready when ALL of the following are true:

1. **Security**: No hardcoded secrets, no deprecated libraries with known CVEs, rate limiting active, CORS configured for production domain, global exception handler in place
2. **Deployed**: Application running on a production server behind HTTPS, accessible via a real domain
3. **Data pipeline**: All 9 scheduled jobs running reliably with retry logic, stale data detection active
4. **Data correct**: All calculation modules tested, CY FLOAT verified, no known incorrect values displayed to users
5. **Observable**: Sentry capturing errors, health endpoint monitored, structured logs in production
6. **Usable**: All pages visually consistent, error pages exist, loading states exist, basic mobile support
7. **Billable**: Stripe integrated with working checkout and subscription management, OR manual access grants as temporary fallback
8. **Backed up**: Automated daily database backups verified by test restore

---

## Launch Blocker Checklist

Items that MUST be complete before inviting beta users. If any is unchecked, do not launch.

- [ ] JWT_SECRET has no fallback default; app refuses to start without it
- [ ] python-jose replaced with PyJWT
- [ ] Rate limiting active on auth endpoints
- [ ] CORS configured for production domain
- [ ] Global exception handler prevents stack trace leakage
- [ ] Application deployed and accessible via HTTPS on production domain
- [ ] Database backups automated and verified by test restore
- [ ] All scheduled jobs running in production with retry logic
- [ ] Stale data detection active (prices, benchmarks)
- [ ] CY FLOAT values verified against reference CSV
- [ ] Calculation test suite passing with >90% function coverage
- [ ] Sentry integrated and receiving error events
- [ ] Health endpoint monitored with alerting
- [ ] All pages have loading states (skeletons or spinners)
- [ ] 404 and 500 error pages exist
- [ ] Dark/light theme consistent across all pages
- [ ] Landing page exists for unauthenticated visitors
- [ ] Stripe checkout working OR manual access grant process documented
- [ ] Privacy policy and terms of service pages exist (legal requirement for paid service)

---

## Deferred to Post-Beta

These items are explicitly out of scope for the beta launch:

- PSK (SSGA/State Street) ETF scraper (M21D) -- 5 ETFs already scraped, sufficient for beta
- OAuth / social login -- email/password is sufficient for beta
- 2FA -- not needed at this user scale
- Full mobile responsive screener with advanced AG Grid mobile features
- Annual billing plans
- Team/enterprise plans
- Kubernetes / auto-scaling -- single VPS handles 50-200 users
- Custom analytics dashboards (Grafana/Prometheus)
- Automated SEC filing extraction for credit ratings
- Email notifications / alerts system
- Watchlist feature
