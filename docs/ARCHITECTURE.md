# Architecture

> Last updated: April 2026 (**Pre-market report:** **`generate_pre_market_report`** (APScheduler Mon–Fri **7:35 AM** ET) upserts **`pre_market_reports`** with JSON + markdown (ex-div today/tomorrow; earnings today/tomorrow + FMP **BMO/AMC** timing when present; unusual volume vs **`avg_volume_10d`**; US **HIGH** economic events; high-impact news & SEC when rows exist), then optionally posts a **Discord** rich embed (**incoming webhook** only — no bot library / Developer Portal bot) via **`DiscordService.post_report_embed`** when **`DISCORD_WEBHOOK_REPORTS`** is set, and optionally **`TwitterService.post_morning_report_tweet`** when all **`TWITTER_*`** credentials are set. **Morning report** X output is now a **2–6 tweet marketing thread** (chained via `in_reply_to_tweet_id`): hook (no link, no cashtag) → Ex-Dividends → **`APP_URL/calendar`**, Earnings → **`APP_URL/calendar?tab=earnings`**, Unusual Volume → **`APP_URL/etf-holdings`**, Catalysts (econ + news) → **`APP_URL/news`**, soft sign-up CTA → **`APP_URL/pricing`**; content tweets skip when their section is empty, every tweet respects the **one `$` cashtag per tweet** rule and the 280-char limit with **t.co URL wrapping counted as 23 chars**, and mid-thread failure stops further replies to avoid orphaned parents. The **daily pre-market** Discord report embed remains URL-free. **High-impact alert** posts include links: X alert tweets add an **`Analysis:`** line with **`APP_URL`** to `/news/{id}` or `/sec/{id}` and use **at most one `$` cashtag** per tweet (X Basic); remaining symbols are plain text. **High-impact** Discord alert embeds add optional inline fields **Analysis** (app), **Source** (original article), and **Filing** (EDGAR) when URLs are present. Public API: **`GET /api/reports`**, **`/api/reports/latest`**, **`/api/reports/{slug}`**, **`GET /api/blog`**, **`GET /api/blog/{slug}`** (`backend/routers/reports.py`); admin **`POST` / `PUT` / `DELETE /api/admin/blog`** for **`blog_posts`** (dormant vs current frontend). **`post_discord_alerts`** runs every **`DISCORD_ALERT_CRON_MINUTE`** (default **`*/5`**) when **`DISCORD_WEBHOOK_ALERTS`** is set — hybrid real-time **`schedule_discord_dispatch`** + safety-net poller with **`discord_post_log`** dedupe, mirroring **`post_twitter_alerts`** for X. **SEC filing latency:** EDGAR Atom **`poll_edgar_rss`** (every 2 min weekdays) is the primary classifier path for new 8-K / 424B5 / 6-K / **S-3** filings; **`sync_cik_mappings`** fills `securities.cik` from SEC `company_tickers.json`. FMP-based **`classify_sec_filings`** remains a 30 min catch-up. **`sec_filing_classifications.accession_number`** (partial unique index) dedupes the same filing whether it was first seen via FMP **`finalLink`** or EDGAR Atom **index** URL, so the LLM runs once and the impact feed stays clean; **`poll_edgar_rss`** stores **`securities.common_stock_symbol`** when set (same effective symbol rule as FMP). One-shot cleanup: **`python -m scripts.dedupe_sec_filings`** from **`backend/`** (see **`JOBS_AND_SERVICES.md`**). News fetch + LLM classify run every **2 min** (staggered); FMP stock-news **`publishedDate`** without a timezone is parsed as **US/Eastern** → UTC, and **`fetch_news`** upsert keeps a stable **`published_at`** when the API only has fetch-time placeholders. **`keyword_prefilter`** short-circuits **earnings date / call scheduling** wire copy to **`impact_level=low`** with **`earnings_date_announcement`** (no LLM). **`classify_sec_filings`** uses semaphore LLM concurrency (3). **AI classification pipeline:** `sec_filing_classifier` resolves EDGAR **index** URLs to the **primary `.htm` document** before text extraction, then strips XBRL boilerplate using form-specific anchors (424B prospectus, S-3, 20-F, plus 8-K/6-K/10-Q); high-impact regex hits are LLM-confirmed; `llm_classifier` enforces canonical `impact_category` sets for SEC and news (news includes **`earnings_date_announcement`** vs **`earnings_coverage`** with stricter **high/medium** = plausible price move), optional category-specific summary prompts (`hint_category`), and up to **8k** chars of article/filing text in prompts; **`classify_news`** fetches wire **`article_content`** via **`article_fetcher`** when the column is **NULL**, persists it, and passes an inferred **`hint_category`** (e.g. **`redemption_notice`**) so stated redemption prices (base + accrued + total) are extracted from the body—not par alone from market context; post-rule summary LLM for high/medium rule-only SEC rows. **SEC structured facts:** before each **`classify_sec_filing`** call the pipeline may run **`_extract_deterministic_flags`** (listing intent, tender dates, tender-offer snippets) and inject a **DETERMINISTIC FLAGS** block into the user prompt; the LLM returns **`listing_status`**, **`key_dates`**, and **`tender_details`** in JSON, with regex values **backstopped** when the model omits them. **`424B3` / `424B4`** prospectuses that match tender/exchange-offer language route to **`tender_offer_preferred`** early in **`_classify_424b_from_content`**. **`scripts/backfill_enhanced_sec_summaries.py`** (from **`backend/`**) can refresh prose + structured fields for recent high/medium rows after deploy (`--dry-run` first). ETF holdings: 5 scrapers-only PFF PGX FPE PGF VRP; **`etf_cash_filter`** classifies cash-equivalent lines; **ETF flows** (`GET /api/dashboard/etf-flows-summary`, optional `include_cash`) and **ETF holdings** (`GET /api/etf-holdings/*`, including `/summary` and paginated `/changelog` with `exclude_cash`) power the Home widget and `/etf-holdings`. **Stocksorters (Pro):** `sorter_results` + **`sorter_engine`** runs **`new_ipo`** (lifecycle), **behavioral** (`active_buying`, `active_selling`, `range_chop`, `abnormal_price`), and **event-driven** (`unusual_vol_news`, `unusual_vol_no_news`, `sec_filing_reaction`). **`run_stocksorters_daily`** Mon–Fri **8:15 AM** ET (after QOL IPO scrape); **`run_stocksorters_market_hours`** Mon–Fri **9:32–16:02** ET when `FMP_API_KEY` is set (+2 min vs `fetch_prices`). **`fetch_prices`** upserts **`price_history`** for **today** with **OHLCV** from the batch quote (plus bid/ask when present) and calls **`run_technical_metrics_batch`** (RSI-14, SMA-20/200, spreads, `avg_bid_ask_spread_5d`, `change_pct_stddev_20d`). Behavioral **active_buying** / **active_selling** use a **hybrid gate**: FMP **`change_pct`** must agree with direction, **volume ≥ 0.7×** `avg_volume_10d`, and the name must pass **either** intraday **position** in today’s dayHigh–dayLow from **`price_history`** (buying: upper **≥ ~70%** of range; selling: lower **≤ ~30%**) **or** a **signed z-score** of today’s **`change_pct`** vs ~**20-day** daily returns (**≥ +1σ** buy, **≤ −1σ** sell). **Ex-div** adds dividend **dollars** back to **`last`** when ex-date is today or within **3** calendar days. Confidence stacks secondary signals (meaningful move, volume spike, spread vs 5d average, SMA-20, extreme intraday placement). **`range_chop`** — last inside a **3-day** intraday band (**≤ 0.75%**), **volume ≤ 1.2×** average, **≥ 2** recent days with **high > low**. **`abnormal_price`** — **≥ 3σ** outlier on **ex-div-adjusted** `change_pct` (prior-day closes only in the return window so today’s intraday snapshot row does not contaminate the baseline); **52w high/low** breaks use **self-derived** max/min of **prior-day** `price_history.close` (≥ **200** trading days required; FMP yearHigh/yearLow is metadata-only), with **signed** move and **min ~0.25%** on break days; **ex-div** yield added back for z-score and 52w-low price compare. **`sorter_engine`** **drops** `active_buying`, `active_selling`, and `abnormal_price` when **`range_chop`** matched; **also** drops **`abnormal_price`** when **`active_buying`** or **`active_selling`** matched **unless** metadata **`reasons`** include **`52w_high_break`** or **`52w_low_break`**. API `GET /api/stocksorters*`. Frontend `/stocksorters`: `RequireAuth` + Pro `PaywallOverlay` (cards sort by confidence; **`unusual_vol_no_news`** hidden in UI). Auth: single-flight refresh via NextAuth JWT callback, SessionProvider `refetchInterval`. **Enhanced LLM summaries:** `article_fetcher` + `security_market_context`, `ai_summary` / trader-action / price-impact fields on news and SEC tables, alert email templates. Public detail pages: prominent **Read original article** / **View on SEC EDGAR** CTAs, news **source** pill, classification method badges (`article_content` / `filing_excerpt` still feed the classifier; not always rendered as on-page accordions). Optional **`post_twitter_alerts`** job (cron **`TWITTER_POST_CRON_MINUTE`**, default **`*/10`** ET; all **`TWITTER_*`** env vars) posts **high**-impact items to X with dedupe in **`twitter_post_log`**. Optional **`post_discord_alerts`** (cron **`DISCORD_ALERT_CRON_MINUTE`**, default **`*/5`** ET; **`DISCORD_WEBHOOK_ALERTS`**) posts **high**-impact news/SEC embeds with dedupe in **`discord_post_log`**; classifiers also fire **`schedule_discord_dispatch`**. **Admin:** `POST /api/admin/sync-cik-mappings`; securities rename via `PUT /api/admin/securities/{symbol}` with mixed-case preserved; `DELETE /api/admin/securities/{symbol}`; duplicate ticker **409**.)

Preferred Stock Trader is a full-stack web application for screening, analyzing, and tracking preferred stocks and baby bonds. This document describes how the system is built and how the pieces fit together.

> **Stripe / session sync:** The billing webhook normalises Stripe **`StripeObject`** payloads to plain dicts before handlers (see `docs/BILLING_AND_TIERS.md`). **`POST /api/auth/refresh`** returns effective **`subscription_tier`** and **`subscription_valid_until`** so the NextAuth JWT callback can refresh paywall state without a full re-login.

---

## Tech Stack

| Layer | Technology | Version |
|-------|-----------|---------|
| **Backend framework** | FastAPI (Python) | Python 3.13, FastAPI 0.100+ |
| **ORM / migrations** | SQLAlchemy 2 (async) + Alembic | asyncpg driver |
| **Background jobs** | APScheduler | In-process cron scheduler |
| **Frontend framework** | Next.js (React) | Next.js 16, React 18 |
| **CSS** | Tailwind CSS 4 | PostCSS plugin, design tokens |
| **Auth** | NextAuth 4 (frontend JWT) + PyJWT (backend verification) | Credentials provider |
| **Database** | PostgreSQL 16 | Async via asyncpg |
| **Cache / broker** | Redis 7 | API response caching |
| **Billing** | Stripe | Checkout, Customer Portal, Webhooks |
| **Data grid** | AG Grid Community | 35.x |
| **Charts** | Lightweight Charts (TradingView), D3 | 5.x, 7.x |
| **Monitoring** | Sentry | Backend + frontend |
| **Reverse proxy** | Nginx 1.27 | TLS termination, Let's Encrypt |
| **Containerization** | Docker Compose | Dev + production configs |

---

## High-Level Architecture

```mermaid
graph TB
    subgraph Client
        Browser[Browser]
    end

    subgraph "Frontend (Next.js 16)"
        NextApp[App Router Pages]
        NextAuth[NextAuth JWT Session]
        Middleware[Edge Middleware<br/>Auth redirect]
    end

    subgraph "Backend (FastAPI)"
        API[FastAPI Routers<br/>18 modules — see API_REFERENCE.md]
        Auth[JWT Verification<br/>+ Tier Gating]
        Scheduler[APScheduler<br/>~20 cron jobs]
        Services[25+ Service Modules]
    end

    subgraph "Data Stores"
        PG[(PostgreSQL 16<br/>27+ tables)]
        Redis[(Redis 7<br/>API cache)]
    end

    subgraph "External APIs"
        FMP[FMP Cloud]
        FRED[FRED API]
        Stripe[Stripe]
        Resend[Resend Email]
        Yahoo[Yahoo Finance]
        SEC[SEC EDGAR]
        QOL[QuantumOnline]
    end

    Browser --> NextApp
    NextApp --> NextAuth
    NextApp -- "fetch /api/*" --> API
    Middleware -- "redirect unauthenticated" --> NextApp
    API --> Auth
    API --> PG
    API --> Redis
    Scheduler --> Services
    Services --> PG
    Services --> Redis
    Services --> FMP
    Services --> FRED
    Services --> Resend
    Services --> Yahoo
    Services --> SEC
    Services --> QOL
    Stripe -- "webhooks" --> API
    NextApp -- "Checkout redirect" --> Stripe
```

---

## Folder Structure

```
├── README.md
├── docker-compose.yml              # Dev: PostgreSQL 16 + Redis 7
├── docker-compose.prod.yml         # Prod: full stack + Nginx + Let's Encrypt + backups
│
├── backend/
│   ├── main.py                     # FastAPI app, lifespan, middleware, router registration
│   ├── config.py                   # Pydantic Settings (all env vars)
│   ├── database.py                 # Async SQLAlchemy engine + two connection pools
│   ├── auth.py                     # Access JWT creation/verification (`typ: "access"`), tier gating dependencies
│   ├── rate_limit.py               # SlowAPI rate limiter (60/min default)
│   ├── logging_config.py           # Structured JSON logging with request ID
│   ├── alembic.ini                 # Migration configuration
│   ├── requirements.txt            # Python dependencies
│   ├── requirements.prod.txt       # Pip-compile lockfile
│   ├── Dockerfile                  # Production container
│   │
│   ├── models/                     # SQLAlchemy ORM models (27+ tables)
│   │   ├── user.py                 # User, subscription fields, Stripe IDs
│   │   ├── security.py             # Security (preferred stock / baby bond)
│   │   ├── price.py                # Live price snapshot
│   │   ├── price_history.py        # Historical OHLCV
│   │   ├── dividend.py             # Dividend records
│   │   ├── portfolio.py            # User portfolios
│   │   ├── portfolio_holding.py    # Portfolio holdings
│   │   ├── comment.py              # Comment + CommentVote
│   │   ├── news_article.py         # Classified news articles
│   │   ├── news_publisher_discovery.py
│   │   ├── sec_filing_classification.py
│   │   ├── benchmark_rate.py       # SOFR, Treasury rates
│   │   ├── credit_rating.py        # S&P, Moody's, Fitch
│   │   ├── calculated_metric.py    # Pre-computed yields, RSI, SMA
│   │   ├── etf_holding.py          # ETF constituent holdings
│   │   ├── floating_rate_param.py  # Floating rate benchmarks
│   │   ├── job_log.py              # Scheduler execution log
│   │   ├── email_log.py            # Email audit log (dedup, rate limiting)
│   │   ├── password_reset_token.py # Hashed one-time reset tokens
│   │   ├── refresh_token.py        # Hashed opaque refresh tokens (rotation; revoked-token reuse → 401 without mass-revocation)
│   │   ├── price_alert.py          # User price threshold alerts
│   │   ├── rate_reset_schedule.py  # Rate reset dates/spreads
│   │   ├── saved_screener.py       # Persisted screener configs
│   │   ├── scheduler_override.py   # Admin job pause/cron overrides
│   │   ├── sorter_result.py        # Stocksorter classifications (active + history)
│   │   ├── pre_market_report.py    # Daily pre-market report (JSONB + markdown)
│   │   ├── blog_post.py            # Manual blog posts (API + future /blog UI)
│   │   └── discord_post_log.py     # Discord alert webhook dedupe audit
│   │
│   ├── routers/                    # API route modules
│   │   ├── dashboard.py            # 11 endpoints: charts, breadth, top movers, benchmarks, calendars, ETF flows summary
│   │   ├── auth.py                 # 13 endpoints: login, refresh, register, profile, password, verify, forgot/reset, unsubscribe
│   │   ├── billing.py              # 4 endpoints: checkout, portal, confirm, webhook
│   │   ├── contact.py              # 1 endpoint: public contact form (Resend → business inbox)
│   │   ├── securities.py           # 6 endpoints: list, detail, search, prices, ex-dividend-dates
│   │   ├── comments.py             # 4 endpoints: CRUD + voting
│   │   ├── calculations.py         # 1 endpoint: batch recalculation trigger
│   │   ├── etf_holdings.py         # 7 endpoints: holdings + summary, dates, compare, changelog, history, cross-ETF (Pro)
│   │   ├── portfolios.py           # 8 endpoints: CRUD + holdings (Pro)
│   │   ├── news.py                 # 4 endpoints: list, chart-markers, market-moving, article detail (Pro/public mix)
│   │   ├── edgar.py                # 1 endpoint: SEC filings search merged with DB (Pro)
│   │   ├── sec_filings.py          # 2 endpoints: impact-feed (Pro), filing detail (public)
│   │   ├── stocksorters.py        # 4 endpoints: list, families, summary, by symbol (Pro)
│   │   ├── yield_calc.py           # 1 endpoint: yield calculator (Pro)
│   │   ├── maps.py                 # 1 endpoint: treemap data (no auth)
│   │   ├── groups.py               # 1 endpoint: grouping data (no auth)
│   │   ├── price_alerts.py         # 4 endpoints: CRUD price alerts (Pro)
│   │   ├── reports.py              # 8 endpoints: pre-market reports + public blog union + admin blog CRUD
│   │   └── admin.py                # 50 endpoints: full admin CRUD + job control + email log + CIK sync
│   │
│   ├── services/                   # Business logic + external API clients
│   │   ├── fmp_service.py          # FMP Cloud: prices, dividends, earnings, news
│   │   ├── fred_service.py         # FRED: benchmark rates (SOFR, Treasury)
│   │   ├── yahoo_service.py        # Yahoo Finance: fallback price data
│   │   ├── sec_filing_classifier.py# SEC EDGAR filing classification (index→primary doc, 50KB fetch, 10K char text)
│   │   ├── llm_classifier.py       # LLM-based news/filing impact classification (rich prompts, market context)
│   │   ├── keyword_prefilter.py    # Keyword scoring before LLM calls
│   │   ├── news_classifier.py      # News article classification orchestration
│   │   ├── article_fetcher.py      # Press-release wire content fetcher (httpx + HTML strip)
│   │   ├── security_market_context.py # Market data builder: prices, par, accrued div, EPS, event benchmarks
│   │   ├── api_cache.py            # Redis-based API response caching
│   │   ├── refresh_token_service.py # Issue, rotate, revoke-all (password change/reset); no mass-revoke on stale refresh reuse
│   │   ├── circuit_breaker.py      # External API circuit breaker
│   │   ├── retry.py                # Retry logic for transient failures
│   │   ├── alert_sender.py         # Webhook alerts for monitoring
│   │   ├── data_freshness.py       # Staleness detection for market data
│   │   ├── health.py               # Health check aggregation
│   │   ├── email_service.py        # Resend-powered email sending (provider abstraction)
│   │   ├── email_templates.py     # Jinja2 email template rendering + plaintext
│   │   ├── twitter_service.py     # Twitter/X API v2 (tweepy); optional credentials
│   │   ├── discord_service.py     # Discord incoming webhooks (httpx); optional URLs
│   │   ├── job_log.py              # Job execution logging
│   │   ├── grouping.py             # Security grouping logic
│   │   ├── invesco_service.py      # Invesco ETF holdings (Playwright)
│   │   ├── ishares_service.py      # iShares ETF holdings (httpx + Playwright fallback)
│   │   ├── first_trust_service.py  # First Trust ETF holdings
│   │   ├── quantumonline_service.py# QuantumOnline IPO data
│   │   ├── sorter_engine.py        # Stocksorter registry + run_all_sorters
│   │   └── sorters/                # Per-family sorter implementations
│   │       ├── lifecycle.py        # new_ipo
│   │       ├── behavioral.py       # hybrid buy/sell gate, range_chop, abnormal_price (ex-div + self-derived 52w)
│   │       └── event_driven.py     # unusual_vol_news/no_news, sec_filing_reaction
│   │
│   ├── jobs/                       # Scheduled background tasks
│   │   ├── scheduler.py            # APScheduler setup, job registration, overrides
│   │   ├── fetch_prices.py         # Every 5 min (market hours)
│   │   ├── fetch_dividends.py      # Daily 7:30 AM ET
│   │   ├── fetch_earnings.py       # Daily 7:00 AM ET
│   │   ├── fetch_news.py           # Every 2 min
│   │   ├── fmp_parent_symbols.py   # COALESCE(common, preferred) FMP symbol list for news/SEC jobs
│   │   ├── poll_edgar_rss.py       # EDGAR Atom RSS poll (2 min weekdays; primary SEC classifier path)
│   │   ├── sync_cik_mappings.py    # SEC company_tickers.json → securities.cik (daily + manual)
│   │   ├── fetch_etf_holdings.py   # Daily 9:00 AM ET (weekdays)
│   │   ├── generate_pre_market_report.py # Daily 7:35 AM ET (weekdays) — pre_market_reports + optional Discord + optional morning X post
│   │   ├── dedupe_pff_etf_holdings.py # PFF duplicate rows per snapshot (weekdays, after holdings fetch)
│   │   ├── fetch_benchmarks.py     # Rates from FRED
│   │   ├── classify_news.py        # Every 2 min (LLM classification)
│   │   ├── classify_sec_filings.py # Every 30 min FMP catch-up (market hours); concurrent LLM
│   │   ├── enrich_summaries.py     # Manual admin: backfill ai_summary on legacy high/medium rows
│   │   ├── scout_news_publishers.py# Daily 9:00 AM ET
│   │   ├── scrape_ipo_listings.py  # Daily 8:00 AM ET
│   │   ├── run_stocksorters.py     # Daily 8:15 AM ET + market-hours (Phase 2: all registered sorters)
│   │   ├── send_alert_emails.py   # Every 5 min at :05 (news/SEC alerts; high/medium rows only, category match vs user prefs)
│   │   ├── send_price_alerts.py   # Every 5 min at :02 (price alerts, market hours)
│   │   ├── post_twitter_alerts.py # Safety-net X posts (TWITTER_* + TWITTER_POST_CRON_MINUTE)
│   │   ├── post_discord_alerts.py # Safety-net Discord alerts (DISCORD_WEBHOOK_ALERTS + cron */5 default)
│   │   ├── backfill_dividends.py   # On-demand backfill
│   │   ├── backfill_price_history.py
│   │   └── monitor_data_freshness.py# Every 15 min (market hours)
│   │
│   ├── calculations/               # Pure financial math (no DB, no HTTP)
│   │   ├── current_yield.py        # CY_FIXED, CY_FLOAT, CY_DIV, CY_STRIPPED
│   │   ├── yield_to_call.py        # YTC via XIRR and simple methods
│   │   ├── yield_to_maturity.py    # YTM via XIRR and simple methods
│   │   ├── yield_to_worst.py       # YTW (min of YTC, YTM)
│   │   ├── yield_to_30.py          # Yield to perpetuity age-30 horizon
│   │   ├── yield_calculator.py     # Interactive what-if calculator
│   │   ├── xirr.py                 # Newton-Raphson XIRR solver
│   │   ├── floating_rate.py        # Floating rate current amount
│   │   ├── stripped_price.py       # Accrued dividend stripping
│   │   ├── accumulated_dividend.py # Ex-anchored accrued dividend (FORMULAS §1)
│   │   ├── dividends_until_date.py # Dividend projection to a date
│   │   ├── dividends_until_30.py   # Dividend projection to age 30
│   │   ├── batch_cy.py             # Batch current yield computation
│   │   └── technical_metrics.py    # RSI, SMA, bid/ask spread, rolling metrics (stocksorters)
│   │
│   ├── middleware/
│   │   └── request_id.py           # X-Request-ID propagation (ContextVar)
│   │
│   ├── alembic/                    # Database migration versions
│   ├── reports/                    # Report generation
│   ├── scripts/                    # Utility scripts (start.sh, imports, reclassify_sample.py)
│   └── tests/                      # Pytest test suite
│
├── frontend/
│   ├── src/
│   │   ├── app/                    # Next.js App Router
│   │   │   ├── layout.tsx          # Root layout: AuthProvider, Header, Footer
│   │   │   ├── page.tsx            # Landing page (unauthenticated) / Dashboard (authenticated)
│   │   │   ├── globals.css         # Tailwind imports + design tokens
│   │   │   ├── login/page.tsx
│   │   │   ├── register/page.tsx
│   │   │   ├── profile/page.tsx
│   │   │   ├── pricing/page.tsx
│   │   │   ├── screener/page.tsx
│   │   │   ├── security/[symbol]/page.tsx
│   │   │   ├── stock/[symbol]/page.tsx
│   │   │   ├── maps/page.tsx
│   │   │   ├── groups/page.tsx
│   │   │   ├── news/page.tsx
│   │   │   ├── sec-filings/page.tsx
│   │   │   ├── stocksorters/page.tsx
│   │   │   ├── calendar/page.tsx
│   │   │   ├── etf-holdings/page.tsx
│   │   │   ├── portfolio/page.tsx
│   │   │   ├── watchlist/page.tsx
│   │   │   ├── forgot-password/page.tsx
│   │   │   ├── reset-password/page.tsx
│   │   │   ├── yield-calculator/page.tsx
│   │   │   ├── admin/page.tsx
│   │   │   ├── contact/page.tsx    # Public contact form (client); layout.tsx sets page metadata
│   │   │   ├── privacy/page.tsx
│   │   │   └── terms/page.tsx
│   │   │
│   │   ├── components/
│   │   │   ├── Header.tsx          # Nav bar with tier-aware links
│   │   │   ├── Footer.tsx
│   │   │   ├── MobileMenu.tsx      # Responsive hamburger menu
│   │   │   ├── AuthProvider.tsx     # NextAuth SessionProvider (refetchInterval for proactive token refresh)
│   │   │   ├── RequireAuth.tsx      # Auth gate with login redirect
│   │   │   ├── RequireAdmin.tsx     # Admin role gate
│   │   │   ├── PaywallOverlay.tsx   # Pro tier upgrade prompt
│   │   │   ├── ScreenerPaywallBanner.tsx
│   │   │   ├── PriceChart.tsx       # TradingView Lightweight Charts
│   │   │   ├── GlobalSearch.tsx     # Command-K search
│   │   │   ├── ThemeToggle.tsx      # Dark/light mode
│   │   │   ├── LandingPage.tsx      # Marketing landing page
│   │   │   ├── WelcomeBanner.tsx
│   │   │   ├── DashboardEtfFlows.tsx  # Home ETF Flows widget (GET /api/dashboard/etf-flows-summary, include_cash)
│   │   │   ├── etf/                # ETF Holdings page modules (tabs, summary, treemap, HoldingsTable — deltas in Δ columns only; WeeklyDigest — load-earlier-weeks below Daily activity)
│   │   │   ├── NavDropdown.tsx
│   │   │   ├── DetailBreadcrumb.tsx
│   │   │   ├── ErrorBoundary.tsx
│   │   │   └── ui/                 # Design-system primitives
│   │   │       ├── Button.tsx, Card.tsx, Table.tsx, Input.tsx
│   │   │       ├── Badge.tsx, Select.tsx, Textarea.tsx
│   │   │       ├── PageHeader.tsx, PageShell.tsx, SectionHeading.tsx
│   │   │       ├── EmptyState.tsx, FormField.tsx, Skeleton.tsx
│   │   │       └── StatDisplay.tsx
│   │   │
│   │   ├── hooks/
│   │   │   ├── useSubscription.ts  # Client-side tier check with grace period
│   │   │   └── useSecImpactFeed.ts # SEC impact feed + optional refetch interval (sec-filings page)
│   │   │
│   │   ├── lib/
│   │   │   ├── apiClient.ts        # Typed fetch wrappers (apiGet, apiPost)
│   │   │   └── billingClient.ts    # Stripe checkout/portal helpers
│   │   │
│   │   ├── styles/
│   │   │   ├── design-tokens.css   # CSS custom properties (--ds-*)
│   │   │   └── design-utilities.css
│   │   │
│   │   └── types/
│   │       └── next-auth.d.ts      # Session/JWT type augmentation
│   │
│   ├── middleware.ts               # Edge middleware: auth redirects
│   ├── next.config.mjs             # Sentry wrapper
│   ├── postcss.config.mjs          # Tailwind 4 PostCSS plugin
│   └── package.json
│
├── nginx/
│   ├── nginx.conf                  # TLS production config
│   └── nginx.http.conf             # ACME bootstrap (HTTP-only)
│
├── ops/
│   └── backup/                     # Automated PostgreSQL backups
│
├── scripts/                        # Deployment and utility scripts
└── docs/                           # Project documentation
```

---

## Request Flows

### Authentication Flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant FE as Next.js Frontend
    participant MW as Edge Middleware
    participant NA as NextAuth API Route
    participant BE as FastAPI Backend

    B->>FE: POST /login (email, password)
    FE->>NA: NextAuth signIn("credentials")
    NA->>BE: POST /api/auth/login
    BE-->>NA: { access_token, refresh_token, expires_in, user: { id, email, subscription_tier, is_admin, ... } }
    NA-->>FE: Set JWT session cookie
    FE-->>B: Redirect to dashboard

    Note over MW: On subsequent requests
    B->>MW: GET /screener
    MW->>MW: getToken() from cookie
    alt No token
        MW-->>B: Redirect to /login?callbackUrl=/screener
    else Has token
        MW-->>FE: Allow through
    end

    FE->>BE: GET /api/securities (Authorization: Bearer <token>)
    BE->>BE: Decode JWT, load User, check tier
    BE-->>FE: 200 JSON response
```

**Key points:**
- Login returns a **short-lived access JWT** and an **opaque refresh token**; both are stored in the NextAuth JWT session cookie (encrypted/signed by NextAuth).
- The access JWT includes `typ: "access"`; email-verification JWTs and other non-access payloads are rejected when sent as `Authorization: Bearer` on API routes.
- **Refresh (single code path):** Only the **NextAuth JWT callback** (`frontend/src/auth.ts`) calls `POST /api/auth/refresh`. The refresh response includes **`subscription_tier`** and **`subscription_valid_until`** (from `User.effective_tier` / DB) so the encrypted session cookie stays in sync with Stripe-driven DB changes on every rotation — not only after checkout **`session.update`**. `SessionProvider` uses **`refetchInterval`** (every 5 minutes) so tokens are renewed before expiry while the tab is open; window focus also refetches the session. On **401**, **`apiClient`** does **not** call the backend refresh endpoint directly — it triggers `getSession()` (single-flight), which runs the JWT callback and then retries the request with the new access token. This avoids two clients racing with the same rotating refresh token. Refresh tokens rotate on each use and are stored hashed in PostgreSQL (`refresh_tokens` table). Presenting an already-revoked refresh token returns **401** without revoking other sessions (mass-revocation is reserved for **password change** / **password reset**).
- The JWT callback allows several consecutive refresh failures before surfacing `RefreshAccessTokenError` (transient errors are less likely to strand users).
- Edge middleware enforces authentication for protected routes (redirects to `/login`).
- The backend `get_current_user` dependency decodes the access JWT and loads the `User` from PostgreSQL.
- The `require_tier("pro")` dependency additionally checks the user's effective subscription tier.
- **Password change** or **password reset** revokes all refresh tokens for that user.

### Billing / Checkout Flow

```mermaid
sequenceDiagram
    participant B as Browser
    participant FE as Frontend
    participant BE as Backend
    participant S as Stripe

    B->>FE: Click "Start free trial" / "Upgrade to Pro"
    FE->>BE: POST /api/billing/create-checkout-session
    BE->>S: stripe.checkout.Session.create()
    S-->>BE: { checkout_url }
    BE-->>FE: { checkout_url }
    FE->>S: Redirect to Stripe Checkout

    S-->>B: User completes payment
    S->>BE: POST /api/billing/webhook (checkout.session.completed)
    BE->>BE: Update user: tier=pro, stripe_customer_id, subscription_valid_until

    S-->>B: Redirect to /pricing?success=true&session_id=cs_xxx
    B->>FE: GET /pricing?success=true&session_id=cs_xxx
    FE->>BE: POST /api/billing/confirm-checkout-session
    BE-->>FE: { subscription_tier, subscription_valid_until, access_token, expires_in }
    FE->>FE: NextAuth session.update({ subscriptionTier, subscriptionValidUntil, accessToken, accessTokenExpires })
```

**Key points:**
- Checkout creates a Stripe session with a 7-day trial and returns the hosted checkout URL.
- The webhook handler (`checkout.session.completed`, `customer.subscription.updated`, `invoice.paid`, `customer.subscription.deleted`) keeps the DB in sync with Stripe. Incoming event **`data.object`** values are converted to plain **`dict`** before handlers (stripe-python 5+ **`StripeObject`** is not dict-like). Sub-handler failures are logged (e.g. Sentry) but the route still returns **HTTP 200** so Stripe does not retry forever.
- After redirect, the frontend calls `confirm-checkout-session`; the backend returns a **fresh access JWT** (`access_token`), **`expires_in`**, and subscription fields so API calls immediately use Pro tier without re-login.
- Subscription period end is read safely from Stripe (`current_period_end` with `trial_end` fallback); see `docs/BILLING_AND_TIERS.md`.
- A 3-day grace period prevents instant downgrade on payment failures (`effective_tier` property on `User` model + `useSubscription` hook).

### Data Pipeline Flow

```mermaid
graph LR
    subgraph "External APIs"
        FMP[FMP Cloud]
        FRED[FRED]
        SEC[SEC EDGAR]
        QOL[QuantumOnline]
        Scrapers[ETF Provider Sites<br/>iShares · Invesco · First Trust]
    end

    subgraph "Scheduler Jobs"
        FP[fetch_prices<br/>5 min]
        FD[fetch_dividends<br/>daily]
        FN[fetch_news<br/>2 min]
        CN[classify_news<br/>2 min]
        RSS[poll_edgar_rss<br/>2 min]
        CF[classify_sec_filings<br/>30 min FMP]
        FE2[fetch_etf_holdings<br/>daily]
        FB[fetch_benchmarks<br/>via FRED]
    end

    subgraph "Database Tables"
        Prices[(prices)]
        Dividends[(dividends)]
        News[(news_articles)]
        Filings[(sec_filing_classifications)]
        ETF[(etf_holdings)]
        Rates[(benchmark_rates)]
        Metrics[(calculated_metrics)]
    end

    FMP --> FP --> Prices
    FMP --> FD --> Dividends
    FMP --> FN --> News
    News --> CN --> News
    SEC --> RSS --> Filings
    SEC --> CF --> Filings
    Scrapers --> FE2 --> ETF
    FRED --> FB --> Rates
    Prices --> Metrics
    Dividends --> Metrics
```

**Scheduled jobs — pre-market report and Discord alerts**

- **`generate_pre_market_report`** — Mon–Fri **7:35 AM** America/New_York. Reads ex-div, earnings, unusual volume, FMP economic calendar (US **HIGH** today), and high-impact news/SEC from the DB + FMP, builds the payload, upserts **`pre_market_reports`**, then (when configured) posts the daily report embed to **`DISCORD_WEBHOOK_REPORTS`** and a single summary tweet via **`TwitterService`** (no trailing blog/detail URLs).
- **`post_discord_alerts`** — Cron from **`DISCORD_ALERT_CRON_MINUTE`** (default every **5** minutes) when **`DISCORD_WEBHOOK_ALERTS`** is set. Mirrors the **`post_twitter_alerts`** hybrid model: classifiers call **`schedule_discord_dispatch`** for near-real-time posts; the poller catches missed rows; **`discord_post_log`** dedupes. Integration is **webhook URLs only** (`httpx` POST of embed JSON).

---

## Key Design Decisions

### Dual Connection Pools

The database module maintains two separate SQLAlchemy async connection pools:

- **Web pool** (`engine` / `async_session_maker`): pool_size=10, max_overflow=20. Used by FastAPI route handlers via the `get_db()` dependency.
- **Job pool** (`job_engine` / `job_session_maker`): pool_size=3, max_overflow=5. Used exclusively by APScheduler background jobs.

This prevents long-running data-fetch jobs from starving web requests of database connections.

### Tier Gating

Access control uses a layered approach:

1. **Edge middleware** (`frontend/middleware.ts`): Redirects unauthenticated users from protected routes to `/login`. Does not check tiers.
2. **Backend auth dependencies** (`backend/auth.py`):
   - `get_current_user`: Requires a valid JWT. Returns `User` or 401.
   - `get_optional_current_user`: Returns `User | None`. For endpoints accessible with or without auth.
   - `require_tier("pro")`: Requires authentication AND Pro subscription. Returns 403 if insufficient tier.
3. **Frontend components**:
   - `PaywallOverlay`: Shown on Pro-only pages for free-tier users. Offers checkout or trial.
   - `ScreenerPaywallBanner`: Inline banner on the screener for upgrade prompts.
   - `useSubscription()` hook: Client-side tier detection with 3-day grace period mirror.

When `STRIPE_SECRET_KEY` is not set (local development), `require_tier` passes all authenticated users as Pro to avoid blocking development.

### Grace Period

When a Pro subscription expires (cancellation or payment failure), both the backend `User.effective_tier` property and the frontend `useSubscription()` hook grant a 3-day grace period before downgrading to free. This prevents accidental lockouts during brief payment issues.

### Calculations as Pure Functions

All financial math lives in `backend/calculations/` as pure Python functions with no database or network dependencies. They take typed inputs (price, par, dates, amounts) and return `Optional[float]`. This makes them independently testable and allows the formulas to be documented in `docs/FORMULAS.md` with exact mathematical definitions.

### Design Token System

The frontend uses CSS custom properties prefixed with `--ds-*` (design system) defined in `frontend/src/styles/design-tokens.css`. All colors, spacing, and visual properties reference these tokens rather than raw Tailwind colors. This enables consistent dark/light theming and makes visual changes propagate globally.

### Screener grid (AG Grid + server-backed rows)

The `/screener` page uses AG Grid Community with **client-side UI** (filters, sort indicators) wired to **server-side** data: `GET /api/securities` receives sort, search, and a serialized filter model. The React layer uses **`getRowId`** keyed by security `id` and **stable memoized grid options** (`defaultColDef`, `rowClassRules`, external-filter callbacks) so routine re-renders and data refreshes do not reset scroll position or dismiss open filter popups. See `docs/PAGES_GUIDE.md` (Screener section) for the full behavioral notes.

### Structured Logging

The backend uses a custom `JSONFormatter` that outputs structured JSON logs with:
- Timestamp, level, logger name, message
- `request_id` from the `RequestIDMiddleware` (via ContextVar)
- Exception tracebacks when present
- Extra fields from `logger.info("msg", extra={...})`

In development, `LOG_FORMAT=text` switches to a simple text format.

### Security Headers

Every response from the backend includes security headers via `SecurityHeadersMiddleware`:
- `X-Content-Type-Options: nosniff`
- `X-Frame-Options: DENY`
- `Referrer-Policy: strict-origin-when-cross-origin`
- `Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()`
- `X-XSS-Protection: 1; mode=block`

In production, Nginx adds `Strict-Transport-Security` (HSTS) on top.

The `RequestIDMiddleware` validates incoming `X-Request-ID` headers, accepting only UUIDs and safe alphanumeric strings (max 64 characters). Invalid or missing request IDs are replaced with a generated UUID to prevent log injection.

---

## Infrastructure

### Local Development

```
docker-compose.yml spins up:
  - PostgreSQL 16 on port 5433
  - Redis 7 on port 6379

Backend: uvicorn on port 8000 (direct)
Frontend: npm run dev (webpack) on port 3000 (direct)
Optional: npm run dev:turbo for Turbopack testing; npm run dev:mem for Turbopack with higher Node heap
Sentry Next plugin: applied in production builds only (see frontend/next.config.mjs)
```

### Production

```
docker-compose.prod.yml spins up:
  - PostgreSQL 16 (internal, with healthcheck)
  - Redis 7 Alpine (internal, AOF persistence)
  - Backend container (FastAPI + Uvicorn)
  - Frontend container (Next.js standalone)
  - Nginx 1.27 (TLS termination, reverse proxy)
  - Certbot (Let's Encrypt auto-renewal)
  - Backup container (scheduled pg_dump to remote storage)

Nginx routes:
  /api/*   → backend:8000
  /health  → backend:8000/health
  /*       → frontend:3000
```

TLS bootstrap uses a two-phase approach: `nginx_bootstrap` (HTTP-only profile) serves ACME challenges for initial certificate issuance, then the `nginx` service (TLS profile) takes over with full HTTPS.

---

## API Organization

The backend exposes router endpoints across **19** routers, all under the `/api` prefix (see `docs/API_REFERENCE.md` for the exact count and paths; current total **133** including utility routes):

| Router | Endpoints | Auth | Tier | Purpose |
|--------|-----------|------|------|---------|
| `dashboard` | 11 | Mixed | Free | Charts, breadth, top movers, benchmarks, calendars, ETF flows summary |
| `auth` | 13 | None/Auth | -- | Login, refresh, register, profile, password, notifications, verify, forgot/reset, unsubscribe |
| `billing` | 4 | Auth | -- | Stripe checkout, portal, webhook |
| `contact` | 1 | None | -- | Public contact form; forwards to business email via Resend (`EmailService`) |
| `securities` | 6 | Auth | Free | Security list, detail, search, chart, ex-dividend dates, dividends |
| `comments` | 4 | Auth | Free | CRUD + voting on security comments |
| `calculations` | 1 | Admin | -- | Trigger batch recalculation |
| `etf_holdings` | 6 | Auth | Pro | ETF holdings, changelog, flows, history |
| `portfolios` | 8 | Auth | Pro | Portfolio CRUD + holdings |
| `news` | 4 | Mixed | Pro / public | News list, chart markers, market-moving, article detail |
| `edgar` | 1 | Auth | Pro | SEC filing search (FMP + DB merge; `classification_id` on items) |
| `sec-filings` | 2 | Mixed | Pro / public | Impact feed, filing detail |
| `stocksorters` | 4 | Auth | Pro | Sorter results, catalog, summary, per-symbol |
| `yield_calc` | 1 | Auth | Pro | Interactive yield calculator |
| `maps` | 1 | None | -- | Treemap visualization data |
| `groups` | 1 | None | -- | Security grouping data |
| `price_alerts` | 4 | Auth | Pro | Price alert CRUD |
| `reports` | 8 | Mixed | -- | Pre-market report list/detail, public blog union + detail, admin manual **`blog_posts`** CRUD (`/api/admin/blog`) |
| `admin` | 50 | Admin | -- | Full admin CRUD (incl. security rename/delete), job control, overrides |

Plus 3 utility endpoints on the app root: `/health`, `/api/test`, `/api/db-check`. The authoritative per-route list is `docs/API_REFERENCE.md` (**133** total).
