# Architecture Overview

> **Purpose of this file**: Any agent working on this project should read this file FIRST.
> It describes what the project is, the tech stack, folder structure, how the pieces connect,
> and the key design decisions. For formulas, see FORMULAS.md. For database columns, see DATA_DICTIONARY.md.

## What Is This Project?

**Preferred Stock Trader** is a financial webapp focused exclusively on US preferred stocks and baby bonds.
Think of it as a specialized version of [finviz.com](https://finviz.com/) but for the ~700 preferred
securities traded in the US market.

It is a **public paid SaaS product** with free and paid subscription tiers (via Stripe).

### Pages

| Page | Purpose |
|------|---------|
| **Home** | Dashboard with PFF/SPY/TLT benchmark charts, market breadth indicators, top movers (gainers/losers/unusual volume), upcoming events (ex-dividend/earnings), economic calendar, benchmark rates, latest news |
| **Screener** | AG Grid table with 150+ columns. 5 preset views (Overview, Yield, Dividend, ETF Exposure, Fundamentals). Save/load screener configs. Sortable, filterable, columns togglable. |
| **Security Detail** | Full profile page for a single preferred stock or baby bond: TradingView chart, key stats, all yield variants, dividend history, floating rate params, credit ratings, ETF exposure, related securities, latest news, recent SEC filings, user comments |
| **Common Stock** | Parent company page: common stock chart, fundamentals (P/E, EPS, market cap), list of all preferred issues from this company |
| **ETF Holdings** | Track 14 preferred-stock ETFs (PFF, PGX, FPE, PGF, VRP, PSK, PFXF, PFFD, EPRF, PFFA, PFFV, PFFR, SPFF, PFLD). Daily snapshots scraped from official fund provider websites. Shows all holdings including those not in our securities database. Public page; full data for paid users. |
| **News** | Aggregated financial news filtered for preferred stock relevance |
| **Calendar** | Dividend calendar (weekly timeline of ex-dates) + Earnings calendar (parent company earnings) |
| **Maps** | D3.js treemap heatmap of parent companies (common stocks) grouped by GICS Industry, colored by change% or avg preferred CY, sized by market cap or preferred issue count |
| **Groups** | Aggregate statistics grouped by sector, GICS industry, security type, seniority, rating, benchmark, exchange |
| **Yield Calculator** | Interactive tool: input security params, get all yield metrics with projected cash flow table |
| **Portfolio** | Per-user portfolio creation: track positions, P&L, yield income, upcoming dividends |
| **SEC Filings** | Search EDGAR filings by company |
| **Admin** | Manual data entry for credit ratings, corrections, new securities |

---

## Tech Stack

### Frontend

| Technology | Version | Purpose |
|-----------|---------|---------|
| **Next.js** | 14+ (App Router) | React framework with SSR for SEO, file-based routing, API routes |
| **TypeScript** | 5+ | Type safety across the frontend |
| **Tailwind CSS** | 3+ | Utility-first styling, dark/light theme |
| **AG Grid Community** | Latest | High-performance data table for the Screener (700 rows, 150+ columns) |
| **Lightweight Charts** | Latest (by TradingView) | Price charts on security detail pages |
| **Recharts** | Latest | General-purpose charts (bar charts, line charts for widgets) |
| **D3.js** | 7+ | Treemap heatmap for the Maps page |
| **Auth.js (NextAuth)** | 5+ | User authentication (email/password, JWT) |

**Why Next.js?** SSR is critical for SEO on a public paid site. The React ecosystem has the best
data table (AG Grid) and charting libraries. App Router provides clean file-based routing.

### Backend

| Technology | Version | Purpose |
|-----------|---------|---------|
| **Python** | 3.12+ | All backend logic, calculations, data pipelines |
| **FastAPI** | 0.100+ | Async REST API framework with auto-generated Swagger docs |
| **SQLAlchemy** | 2.0+ (async) | ORM for database models and queries |
| **Alembic** | Latest | Database migration management |
| **Pydantic** | 2+ | Request/response validation, settings management |
| **APScheduler** | 3.10+ | Background job scheduler (price fetching, ETF holdings sync, yield recalculation) |
| **SciPy** | Latest | XIRR solver for YTC/YTM calculations (scipy.optimize.brentq) |
| **NumPy** | Latest | Numerical calculations and array operations |
| **Pandas** | Latest | CSV import, data manipulation |
| **httpx** | Latest | Async HTTP client for external API calls |
| **redis-py** | Latest | Redis client for caching |
| **bcrypt** | Latest | Password hashing |
| **python-jose** | Latest | JWT token creation and validation |

**Why Python over Node.js for backend?** The core value is in financial calculations (XIRR, floating
rate coupons, accumulated dividends with day-count conventions). Python with SciPy/NumPy is the
standard for quantitative finance. Python is also superior for data pipelines and API integrations.

### Database

| Technology | Purpose |
|-----------|---------|
| **PostgreSQL 16** | Primary relational database. Stores securities, prices, dividends, ETF holdings, users, portfolios. |
| **Redis 7** | Caching layer. Caches API responses (60s TTL for prices), rate limiting, session storage. |

**Why PostgreSQL?** Complex screener queries with multi-column filters, time-series ETF data with
proper indexing, JSONB for flexible fields (ETF delta arrays), full-text search for news.

### External Data Sources

| Source | Cost | Data Provided |
|--------|------|---------------|
| **Financial Modeling Prep (FMP)** | ~$149/mo (Ultimate) | **Primary unified data provider.** Base URL: `financialmodelingprep.com`. Real-time stock quotes (batch), historical prices (EOD + intraday), dividends (history + calendar), earnings (reports + calendar), company profiles and fundamentals (P/E, EPS, revenue), SEC filings, financial news, economic calendar, treasury rates. **Not used for ETF holdings.** |
| **iShares / BlackRock website** | Free (scraping) | PFF daily holdings with CUSIP, ISIN, shares, weight, market value. Endpoint: internal JSON API (`/1467271812596.ajax?tab=all&fileType=json`). No key required. |
| **Invesco website** | Free (scraping) | PGX, PGF, VRP daily holdings CSV. Holdings page: `https://www.invesco.com/us/financial-products/etfs/holdings?audienceType=Investor&ticker=PGX`. Direct download URL is Cloudflare-protected — requires **Playwright** (headless Chromium). Uses `sync_playwright` wrapped in `asyncio.to_thread()` to avoid the Windows asyncio `SelectorEventLoop` subprocess limitation. Dismisses country/audience splash modal, clicks "Export data", captures CSV. Browser storage state cached in `.invesco_browser_state.json`. 100% CUSIP coverage. |
| **First Trust website** | Free (scraping) | FPE holdings. URL: `https://www.ftportfolios.com/Retail/Etf/EtfHoldings.aspx?Ticker=FPE`. Likely HTML scraping or AJAX endpoint. |
| **SSGA (State Street) website** | Free (scraping) | PSK holdings. URL: `https://www.ssga.com/us/en/individual/etfs/spdr-ice-preferred-securities-etf-psk`. Download URL pattern TBD. |
| **FRED API** | Free | Benchmark rates: SOFR, Treasury yields (5Y, 10Y, 30Y). Authoritative source for interest rates. |
| **SEC EDGAR** | Free (10 req/sec) | Company filings, prospectus data |
| ~~Finnhub~~ | ~~Free tier~~ | ~~Financial news~~ -- **Replaced by FMP news endpoints** |
| **Stripe** | Transaction fees | Subscription payments |

### Infrastructure

| Component | Purpose |
|-----------|---------|
| **Docker Compose** | Local development: PostgreSQL, Redis, FastAPI, Next.js all containerized |
| **Vercel** (planned) | Frontend deployment (free tier, optimized for Next.js) |
| **DigitalOcean or AWS** (planned) | Backend + database deployment |
| **Cloudflare** (planned) | CDN, DNS, SSL, DDoS protection |
| **Sentry** (planned) | Error monitoring |

---

## Folder Structure

```
Preferred_Stock_Trader_WEBAPP/
│
├── frontend/                     # Next.js 16 application
│   ├── src/
│   │   ├── app/                  # App Router pages
│   │   │   ├── page.tsx          # Homepage
│   │   │   ├── screener/
│   │   │   │   └── page.tsx      # Screener page
│   │   │   ├── etf-holdings/
│   │   │   │   └── page.tsx      # ETF Holdings page
│   │   │   ├── news/
│   │   │   │   └── page.tsx      # News page
│   │   │   ├── calendar/
│   │   │   │   └── page.tsx      # Calendar page
│   │   │   ├── maps/
│   │   │   │   └── page.tsx      # Maps (heatmap) page
│   │   │   ├── groups/
│   │   │   │   └── page.tsx      # Groups page
│   │   │   ├── yield-calculator/
│   │   │   │   └── page.tsx      # Yield Calculator page
│   │   │   ├── portfolio/
│   │   │   │   └── page.tsx      # Portfolio page
│   │   │   ├── security/
│   │   │   │   └── [symbol]/
│   │   │   │       └── page.tsx  # Security Detail page
│   │   │   ├── stock/
│   │   │   │   └── [symbol]/
│   │   │   │       └── page.tsx  # Common Stock page
│   │   │   ├── sec-filings/
│   │   │   │   └── page.tsx      # SEC Filings page
│   │   │   ├── admin/
│   │   │   │   └── page.tsx      # Admin panel
│   │   │   └── layout.tsx        # Root layout (Header, Footer, theme provider)
│   │   │
│   │   ├── components/           # Reusable React components
│   │   │   ├── Header.tsx
│   │   │   ├── Footer.tsx
│   │   │   ├── ThemeToggle.tsx
│   │   │   └── ...
│   │   │
│   │   ├── lib/                  # Utilities
│   │   │   ├── apiClient.ts      # Centralized API call wrapper
│   │   │   └── ...
│   │   │
│   │   └── types/                # TypeScript type definitions
│   │       └── ...
│   │
│   ├── public/                   # Static assets
│   ├── package.json
│   ├── tailwind.config.ts
│   ├── tsconfig.json
│   └── next.config.js
│
├── backend/                      # Python FastAPI application
│   ├── main.py                   # FastAPI app entry point
│   ├── database.py               # DB config: two pools — engine/async_session_maker (web), job_engine/job_session_maker (scheduler jobs)
│   ├── config.py                 # Settings / environment variables
│   │
│   ├── models/                   # SQLAlchemy ORM models
│   │   ├── security.py
│   │   ├── price.py
│   │   ├── dividend.py
│   │   ├── benchmark_rate.py
│   │   ├── credit_rating.py
│   │   ├── etf_holding.py
│   │   ├── calculated_metric.py
│   │   ├── user.py
│   │   ├── portfolio.py
│   │   ├── news_article.py
│   │   └── comment.py
│   │
│   ├── routers/                  # API route handlers (grouped by feature)
│   │   ├── securities.py         # GET /api/securities, GET /api/securities/{symbol}, /breadth
│   │   ├── calculations.py       # POST /api/calculations/run
│   │   ├── etf_holdings.py       # GET /api/etf-holdings/{etf_symbol}
│   │   ├── news.py               # GET /api/news
│   │   ├── calendar.py           # GET /api/calendar/dividends, /api/calendar/earnings, /api/economic-calendar (NOTE: calendar endpoints migrated to dashboard.py in M25)
│   │   ├── portfolio.py          # CRUD /api/portfolios
│   │   ├── auth.py               # POST /api/auth/login, /api/auth/register
│   │   ├── admin.py              # Admin-only routes (bearer token + users.is_admin): securities, credit-ratings, ETF holdings status/fetch, news/fetch, news-publisher-audit
│   │   ├── comments.py           # GET/POST /api/securities/{symbol}/comments, votes
│   │   ├── stocks.py             # GET /api/stocks/{symbol} (common stock data via FMP)
│   │   ├── maps.py               # GET /api/maps/common-stocks
│   │   └── screeners.py          # CRUD /api/screeners (saved screener configs)
│   │
│   ├── calculations/             # Financial calculation engine
│   │   ├── current_yield.py      # CY FIXED, CY DIV, CY FLOAT, CY Stripped
│   │   ├── accumulated_dividend.py
│   │   ├── stripped_price.py
│   │   ├── yield_to_call.py      # YTC Simple, YTC XIRR, YTC30
│   │   ├── yield_to_maturity.py  # YTM Simple, YTM XIRR
│   │   ├── yield_to_worst.py     # YTW = min(all yields)
│   │   ├── floating_rate.py      # Effective coupon, pro rata
│   │   ├── dividends_until_date.py # Project future dividends
│   │   ├── xirr.py               # XIRR solver using scipy
│   │
│   ├── services/                 # External data integrations
│   │   ├── fmp_service.py        # FMP: prices, dividends, earnings, fundamentals, news, SEC filings
│   │   ├── news_classifier.py    # PUBLISHER_SECTION_MAP + classify_publisher(): site → section slug
│   │   ├── ishares_service.py    # iShares/BlackRock scraper: PFF holdings (JSON endpoint, no key)
│   │   ├── invesco_service.py    # Invesco scraper: PGX, PGF, VRP (Playwright CSV download)
│   │   ├── first_trust_service.py# First Trust scraper: FPE holdings [TODO]
│   │   ├── ssga_service.py       # SSGA/SPDR scraper: PSK holdings [TODO]
│   │   ├── fred_service.py       # FRED: SOFR, Treasury rates
│   │
│   ├── jobs/                     # Scheduled background jobs (use job_session_maker; separate DB pool)
│   │   ├── scheduler.py          # APScheduler: staggered crons (price :00, news :01, classify :03, SEC :15/:45)
│   │   ├── fetch_prices.py       # Every 5 min during market hours
│   │   ├── fetch_benchmarks.py   # Daily at 7 AM ET
│   │   ├── fetch_earnings.py     # Daily at 7:00 AM ET — upcoming earnings calendar + eps back-fill (M25.7)
│   │   ├── fetch_dividends.py    # Daily at 7:30 AM ET
│   │   ├── fetch_etf_holdings.py # Daily at 6 AM ET (PFF via iShares scraper; others via Invesco/FT/SSGA scrapers)
│   │   ├── fetch_news.py         # Every 5 min at :01, 7 days/week
│   │   ├── scout_news_publishers.py # 09:00 ET weekdays
│   │   ├── classify_news.py      # Every 5 min at :03 — LLM classification (bounded concurrency, shared httpx client)
│   │   ├── classify_sec_filings.py # :15/:45 Mon–Fri 6AM–6PM ET
│   │   └── recalculate_yields.py # Triggered after price/rate updates
│   │
│   ├── scripts/                  # One-time utility scripts
│   │   ├── seed_test_data.py     # Insert 5 test securities
│   │   └── import_csv.py         # Bulk import from Sentian CSV files
│   │
│   ├── alembic/                  # Database migrations
│   │   ├── versions/
│   │   └── env.py
│   ├── alembic.ini
│   │
│   ├── tests/                    # Unit and integration tests
│   │   ├── test_current_yield.py
│   │   ├── test_ytc.py
│   │   └── ...
│   │
│   ├── requirements.txt          # Python dependencies
│   └── .env                      # Environment variables (not committed)
│
├── docs/                         # Project reference documents
│   ├── ARCHITECTURE.md           # THIS FILE - tech stack, structure, connections
│   ├── FORMULAS.md               # All financial calculation formulas
│   ├── DATA_DICTIONARY.md        # Every database column explained
│   ├── API_PLAN.md               # All planned API endpoints
│   ├── PAGES_SPEC.md             # Detailed feature spec for every page
│   ├── PROGRESS.md               # Master checklist of all milestones/steps
│   └── AGENTS_GUIDE.md           # Instructions for new agents
│
├── Sentian/                      # Original data files from the project owner
│   ├── Screener/
│   │   ├── Screener_fullDB_filled_with_data_24.02.2026.csv
│   │   └── Screener_fullDB_Explanaition.txt
│   ├── ETF Holdings/
│   │   ├── ETF_Holdings_fullDB_with_data_24.02.2026
│   │   └── ETF_Holdings_fullDB_Explanaition.txt
│   └── Page(TOOL) Ideas.txt
│
├── docker-compose.yml            # PostgreSQL + Redis for local development
├── .gitignore
└── README.md
```

---

## How the Pieces Connect

```mermaid
graph TB
  subgraph browser [User Browser]
    NextJS["Next.js Frontend<br/>localhost:3000"]
  end

  subgraph backendServer [Backend Server]
    FastAPI["FastAPI<br/>localhost:8000"]
    CalcEngine["Calculation Engine<br/>(Python modules)"]
    Scheduler["APScheduler<br/>(background jobs)"]
  end

  subgraph dataStores [Data Stores]
    Postgres["PostgreSQL<br/>localhost:5432"]
    Redis["Redis<br/>localhost:6379"]
  end

  subgraph externalAPIs [External APIs]
    FMP["FMP API<br/>(prices, dividends,<br/>earnings, fundamentals, news)"]
    Scrapers["Fund Website Scrapers<br/>(iShares→PFF, Invesco→PGX/PGF/VRP,<br/>First Trust→FPE, SSGA→PSK)"]
    FRED["FRED API"]
    EDGAR["SEC EDGAR"]
  end

  NextJS -->|"HTTP REST calls<br/>GET /api/securities<br/>POST /api/auth/login"| FastAPI
  FastAPI -->|"SQL queries"| Postgres
  FastAPI -->|"Cache read/write"| Redis
  FastAPI --> CalcEngine
  CalcEngine -->|"Read prices, dividends<br/>Write calculated_metrics"| Postgres

  Scheduler -->|"Every 5 min: prices<br/>Every 5 min (7d): news<br/>3x/day weekdays: scout publishers<br/>Daily 7:00AM: earnings<br/>Daily 7:30AM: dividends"| FMP
  Scheduler -->|"Daily 6AM ET: ETF holdings"| Scrapers
  Scheduler -->|"Daily"| FRED
  Scheduler -->|"Weekly"| EDGAR
  Scheduler -->|"Store fetched data"| Postgres
  Scheduler -->|"Trigger after data update"| CalcEngine
```

### Request Flow (Example: User loads Screener page)

1. User navigates to `/screener` in their browser
2. Next.js renders the page shell (header, navigation, empty grid)
3. Frontend calls `GET http://localhost:8000/api/securities?page=1&limit=50&sort=symbol`
4. FastAPI checks Redis cache for this exact query
5. If cache miss: FastAPI queries PostgreSQL, joining `securities`, `prices`, and `calculated_metrics`
6. FastAPI returns JSON array of securities with all computed fields
7. FastAPI stores result in Redis with 60-second TTL
8. Frontend populates AG Grid with the data
9. User interacts (sort, filter) -> new API calls with updated parameters

### Calculation Flow (Example: Prices update)

1. APScheduler triggers `fetch_prices` job every 5 minutes during market hours
2. Job calls FMP API, gets latest prices for all ~700 symbols
3. Job writes updated prices to `prices` table in PostgreSQL
4. Job triggers `recalculate_yields` for any symbols whose price changed
5. Calculation engine reads security data + new prices + dividend data + benchmark rates
6. Engine computes: CY, CY Stripped, YTC (simple + XIRR), YTM (simple + XIRR), YT30, YTW, accumulated dividend, stripped price
7. Engine writes results to `calculated_metrics` table
8. Redis cache for screener queries is invalidated
9. Next time a user loads the screener, they see updated data

---

## Key Design Decisions

### 1. Pre-computed Yields (not on-the-fly)

Yield calculations (especially XIRR) are CPU-intensive. We pre-compute them in batch and store
in the `calculated_metrics` table. The screener reads from this table. Recalculations are triggered
when prices or benchmark rates change.

### 2. Separate prices and calculated_metrics tables

Raw market data (`prices` table) is kept separate from computed values (`calculated_metrics` table).
This makes it clear what came from an API vs. what we computed, and allows recalculating without
losing source data.

### 3. ETF holdings as daily snapshots

Each day's ETF holdings are stored as a separate row per (etf, holding, date). This allows
historical comparison and future delta calculation. Holdings that cannot be matched to a security
in our database are stored with `security_id=NULL` and raw fields (`raw_ticker`, `raw_name`,
`raw_cusip`) so they can still be displayed on the ETF Holdings page.

CUSIP matching (9-digit, leading-zero padded) is the primary match method; ticker alias matching
is the fallback. The `etf_holdings` table will grow by ~450 rows/day per ETF scraped — about
164,000 rows/year per ETF, easily handled by PostgreSQL with the partial unique indexes.

### 4. Credit ratings are manual initially

S&P, Moody's, and Fitch do not offer affordable APIs (institutional pricing starts at $10K+/year).
We enter ratings manually through the Admin panel and explore automated extraction from SEC
filings in a future milestone.

### 5. Authentication: NextAuth on frontend, JWT validated by backend

NextAuth handles the login UI and session on the frontend. It issues JWT tokens that are sent to
FastAPI in the Authorization header. FastAPI validates the JWT signature and extracts the user ID.
This keeps auth logic mostly in Next.js while allowing FastAPI to protect routes.

### 6. Subscription tiers gate features, not data

Free users can see the basic screener with limited columns. Paid users unlock the full screener,
portfolio, alerts, and advanced features. The data itself is the same -- we just control which
columns and features are rendered on the frontend and enforced on the backend.

### 7. Separate DB connection pools for web vs. scheduler jobs

FastAPI request handlers use `engine` / `async_session_maker` (pool_size=10, max_overflow=20).
Background jobs (price fetch, news fetch, news classify, SEC filing classify, ETF holdings, etc.)
use `job_engine` / `job_session_maker` (pool_size=3, max_overflow=5). This prevents long-running
or overlapping jobs from starving web requests of database connections. Scheduler cron triggers
are staggered (e.g. price at :00, news fetch at :01, news classify at :03, SEC at :15/:45) to
reduce concurrent load on the job pool.

---

## Environment Variables

### Frontend (`frontend/.env.local`)

```
NEXT_PUBLIC_API_URL=http://localhost:8000
NEXTAUTH_SECRET=<random-secret>
NEXTAUTH_URL=http://localhost:3000
STRIPE_PUBLISHABLE_KEY=pk_test_...
```

### Backend (`backend/.env`)

```
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db
REDIS_URL=redis://localhost:6379/0
FMP_API_KEY=<your-key>
FRED_API_KEY=<your-key>
JWT_SECRET=<same-as-NEXTAUTH_SECRET>
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
```

---

## Ports (Local Development)

| Service | Port |
|---------|------|
| Next.js frontend | 3000 |
| FastAPI backend | 8000 |
| PostgreSQL | 5432 |
| Redis | 6379 |

---

## Coding Conventions

- **Frontend**: TypeScript strict mode, functional components, Tailwind for styling, no CSS modules
- **Backend**: Type hints on all functions, async/await for database and HTTP calls, Pydantic models for all API request/response schemas
- **Database**: Snake_case for table and column names, integer auto-increment primary keys for all tables
- **API**: RESTful conventions. All endpoints prefixed with `/api/`. JSON responses. HTTP status codes for errors.
- **Testing**: Unit tests for every calculation module. Test files live in `backend/tests/`.
- **Git**: Commit after each completed step. Descriptive commit messages.
- **Classification fields**: Prefer `securities.rate_type` (`Fix`, `Float`, `Fix-Float`, `Fix-Reset`, `Special`) for rate-behavior grouping; this field is imported from `Sentian/rate_type.csv`.
- **Special reset schedules**: For tiered post-call spread symbols, use `rate_reset_schedule`; when no schedule rows exist, calculation falls back to `floating_rate_params`.
