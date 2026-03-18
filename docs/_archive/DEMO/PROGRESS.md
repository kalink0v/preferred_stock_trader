# Project Progress

> **Purpose of this file**: Master checklist tracking every step across all milestones.
> After completing a step, check the box `[x]`. This lets any agent (or you) see exactly
> where the project stands at a glance.
>
> Related docs: ARCHITECTURE.md, FORMULAS.md, DATA_DICTIONARY.md, API_PLAN.md

---

## Milestone 0: Project Reference Documents (7 steps)

Create `/docs` files so any future agent has full project context.

- [x] **0.1** Create `docs/ARCHITECTURE.md` -- tech stack, folder structure, how pieces connect
- [x] **0.2** Create `docs/FORMULAS.md` -- every yield/financial calculation with exact formulas
- [x] **0.3** Create `docs/DATA_DICTIONARY.md` -- every database column, meaning, data source
- [x] **0.4** Create `docs/API_PLAN.md` -- all planned API endpoints grouped by feature
- [x] **0.5** Create `docs/PROGRESS.md` -- this file (master checklist)
- [x] **0.6** Create `docs/AGENTS_GUIDE.md` -- instructions for new agents joining the project
- [x] **0.7** Create `docs/PAGES_SPEC.md` -- detailed feature spec for every page

---

## Milestone 1: Development Environment (5 steps)

Install Node.js, Python, Git, Docker on Windows.

- [x] **1.1** Install Node.js 20 LTS (`node --version`, `npm --version`)
- [x] **1.2** Install Python 3.12 (`python --version`, `pip --version`)
- [x] **1.3** Install Docker Desktop for Windows (`docker --version`)
- [x] **1.4** Initialize Git repo, create `.gitignore`, make first commit
- [x] **1.5** Create the project folder structure (frontend/, backend/, docs/)

---

## Milestone 2: Hello World Frontend (4 steps)

Get a Next.js app running in the browser.

- [x] **2.1** Create Next.js app inside `frontend/` with TypeScript and App Router
- [x] **2.2** Run it, open `http://localhost:3000`, see the default Next.js page
- [x] **2.3** Add Tailwind CSS, show "Preferred Stock Trader" in styled text
- [x] **2.4** Add dark background with light text (dark theme like Finviz)

---

## Milestone 3: App Shell and Navigation (7 steps)

Build the skeleton that every page lives inside.

- [x] **3.1** Create `<Header>` component with site name and horizontal nav bar
- [x] **3.2** Add nav links: Home, Screener, ETF Holdings, News, SEC Filings, Calendar, Maps, Groups, Yield Calculator, Portfolio
- [x] **3.3** Create placeholder pages for each (centered heading with page name)
- [x] **3.4** Click each nav link, verify correct routing
- [x] **3.5** Add dark/light theme toggle button in the header
- [x] **3.6** Add footer with copyright text
- [x] **3.7** Highlight the currently active nav link

---

## Milestone 4: Hello World Backend (4 steps)

Get Python FastAPI running and responding.

- [x] **4.1** Create Python virtual environment in `backend/`, install FastAPI and Uvicorn
- [x] **4.2** Create `backend/main.py` with `GET /health` returning `{"status": "ok"}`
- [x] **4.3** Open `http://localhost:8000/health` in browser, see JSON response
- [x] **4.4** Open `http://localhost:8000/docs`, see auto-generated Swagger docs

---

## Milestone 5: Connect Frontend to Backend (5 steps)

Frontend fetches data from FastAPI.

- [x] **5.1** Add CORS middleware to FastAPI
- [x] **5.2** Create `GET /api/test` endpoint returning message + timestamp
- [x] **5.3** On Next.js homepage, fetch `/api/test` and display the message
- [x] **5.4** Add `NEXT_PUBLIC_API_URL=http://localhost:8000` env var
- [x] **5.5** Create reusable `apiClient` utility in the frontend

---

## Milestone 6: Database Setup (8 steps)

PostgreSQL in Docker, first table, seed data.

- [x] **6.1** Create `docker-compose.yml` with PostgreSQL 16 service
- [x] **6.2** Run `docker-compose up -d`, verify with `docker ps`
- [x] **6.3** Install SQLAlchemy 2.0 and asyncpg
- [x] **6.4** Create `backend/database.py` -- DB connection config
- [x] **6.5** Create `backend/models/security.py` with 10 basic columns
- [x] **6.6** Install Alembic, init, create first migration
- [x] **6.7** Run migration, verify table exists
- [x] **6.8** Seed script: insert 5 test stocks (ABRpD, ABRpE, ABRpF, ACGLN, ACGLO)

---

## Milestone 7: First Real Feature -- Display Securities (5 steps)

Show data from DB in the browser.

- [x] **7.1** Create `GET /api/securities` endpoint
- [x] **7.2** On Screener page, fetch and display in basic HTML table
- [x] **7.3** Style table with Tailwind (dark rows, hover effects)
- [x] **7.4** Add client-side column sorting
- [x] **7.5** Add text search box (filter by symbol or company name)

---

## Milestone 8: Full Database Schema (11 steps)

All tables from DATA_DICTIONARY.md.

- [x] **8.1** Expand `securities` model to all ~30 static columns
- [x] **8.2** Create `floating_rate_params` model
- [x] **8.3** Create `prices` model
- [x] **8.4** Create `dividends` model
- [x] **8.5** Create `benchmark_rates` model
- [x] **8.6** Create `credit_ratings` model
- [x] **8.7** Create `etf_holdings` model
- [x] **8.8** Create `calculated_metrics` model
- [x] **8.9** Create `users`, `portfolios`, `portfolio_holdings` models
- [x] **8.10** Create `news_articles` and `saved_screeners` models
- [x] **8.11** Generate Alembic migration for all new tables, run it, verify

---

## Milestone 9: Import CSV Data (9 steps)

Load ~700 securities from the Screener CSV.

- [x] **9.1** Write CSV import script for `Screener_fullDB_filled_with_data_24.02.2026.csv`
- [x] **9.2** Parse and map CSV columns to `securities` table
- [x] **9.3** Parse and insert price data into `prices`
- [x] **9.4** Parse and insert dividend data into `dividends`
- [x] **9.5** Parse and insert floating rate params
- [x] **9.6** Parse and insert credit ratings
- [x] **9.7** Parse and insert ETF holdings (14 ETFs)
- [x] **9.8** Run full import, log row counts per table
- [x] **9.9** Update API to return paginated results

---

## Milestone 10: Real Screener Table (10 steps)

AG Grid replaces basic HTML table. Preset views and saved screeners.

- [x] **10.1** Install AG Grid Community in frontend
- [x] **10.2** Replace HTML table with AG Grid (5 columns: Symbol, Last, Change%, Coupon, Sector)
- [x] **10.3** Add 10 more columns (Par, Annual Amount, Security Type, Exchange, etc.)
- [x] **10.4** Add column grouping headers (Price, Fundamentals, ID)
- [x] **10.5** Enable AG Grid built-in filtering
- [x] **10.6** Enable AG Grid built-in sorting
- [x] **10.7** Add server-side filtering (filter params to API, filter in SQL)
- [x] **10.8** Add column visibility toggle panel
- [x] **10.9** Add 5 preset column views (Overview, Yield, Dividend, ETF Exposure, Fundamentals)
- [x] **10.10** Add saved screener functionality (save/load filters, columns, sort per user)
  - Uses localStorage (no auth yet). Migrate to `POST/GET /api/screeners` when auth added.

---

## Milestone 11: First Calculation -- Current Yield (9 steps)

Backend computes CY, frontend displays it.

- [x] **11.1** Create `backend/calculations/current_yield.py` with CY FIXED formula
- [x] **11.2** Unit test: ABRpD CY should be ~9.13%
- [x] **11.3** Batch calculation function, store in `calculated_metrics`
- [x] **11.4** Create `POST /api/calculations/run` endpoint
- [x] **11.5** Add CY column to screener grid
- [x] **11.6** Add CY DIV formula
- [x] **11.7** Add CY selection logic (fixed vs floating)
- [x] **11.8** Write tests for CY DIV and selection logic
- [x] **11.9** Verify CY values match CSV for 5-10 securities

---

## Milestone 12: Accumulated Dividend and Stripped Price (8 steps)

Two linked calculations that build on each other.

- [x] **12.1** Create `accumulated_dividend.py` -- days since payment, accrued amount
- [x] **12.2** Handle edge case: no accrual between ex-date and payment date
- [x] **12.3** Write unit tests with known CSV values
- [x] **12.4** Create `stripped_price.py` -- `Last - Accumulated Dividend`
- [x] **12.5** Create Par Stripped % -- `Last Stripped / Par`
- [x] **12.6** Add CY Stripped formula
- [x] **12.7** Add all three new columns to screener
- [x] **12.8** Verify values match CSV for 5-10 securities

---

## Milestone 13: Yield to Call and Yield to Maturity (12 steps)

Most complex calculations.

- [x] **13.1** Create `dividends_until_date.py` -- future dividend dates and amounts
- [x] **13.2** Test dividend date generator with quarterly stock
- [x] **13.3** Create YTC Simple
- [x] **13.4** Test YTC Simple against CSV values
- [x] **13.5** Create XIRR solver using `scipy.optimize.brentq`
- [x] **13.6** Create YTC XIRR -- build cash flows, solve
- [x] **13.7** Test YTC XIRR against CSV values
- [x] **13.8** Create YTC30 (30-day raw return with assumed redemption at par in 30 days)
- [x] **13.9** Create YTM Simple and YTM XIRR
- [x] **13.10** Add DividendsUntilCall, YearsUntilCall, DividendsUntilMaturity, YearsUntilMaturity
- [x] **13.11** Add all YTC/YTM columns to screener
- [x] **13.12** Verify against CSV for 5-10 securities (callable, non-callable, maturity, perpetual)

---

## Milestone 14: Floating Rate Logic (8 steps)

Variable coupon rates tied to benchmarks.

Phase refinement in progress: `Fix-Float` and `Fix-Reset` are now routed by `rate_type` + `call_date` phase (fixed pre-call, variable/reset post-call), including mixed-horizon projection splits for maturity paths. Added support for optional `rate_reset_schedule` tiers (AQNB-style multi-era spreads) with fallback to `floating_rate_params`.

- [x] **14.1** Create `floating_rate.py` -- `clamp(benchmark + spread + ARRC, min, max)`
- [x] **14.2** Seed `benchmark_rates` with current SOFR rate
- [x] **14.3** Test effective rate for ABRpF (SOFR3M benchmark)
- [x] **14.4** Create Current Annual Amount for floaters: `Effective Rate * Par`
- [x] **14.5** Update CY to use CY FLOAT when applicable
- [x] **14.6** Handle pro rata dividend (actual/360 day count)
- [x] **14.7** Update future dividend projections for floaters
- [ ] **14.8** Verify CY FLOAT and YTC/YTM for floaters match CSV

---

## Milestone 15: YTW and Full Yield Suite (8 steps)

Complete the yield calculation engine.

- [x] **15.1** Create YT30 calculation
- [x] **15.2** Create Dividend Until 30 Days
- [x] **15.3** Create YTW: `min(YTC, YTM, YT30, CY)` ignoring nulls
- [x] **15.4** Run full batch calculation for all ~700 securities
- [x] **15.5** Compare values vs CSV for 20+ securities across all types
- [x] **15.6** Fix any discrepancies found
- [x] **15.7** Add YT30, DivUntil30, YTW columns to screener
- [x] **15.8** Create summary report: yield type coverage, nulls

---

## Milestone 16: FRED API -- Live Benchmark Rates (6 steps)

Live rates from the Federal Reserve.

- [x] **16.1** Register for FRED API key (free)
- [x] **16.2** Create `backend/services/fred_service.py` -- fetch SOFR
- [x] **16.3** Test: print current SOFR rate
- [x] **16.4** Add Treasury rate fetching (10Y, 5Y)
- [x] **16.5** Create scheduled job: daily fetch, store in `benchmark_rates`
- [x] **16.6** After fetch, trigger recalculation for all floaters

---

## Milestone 17: FMP API -- Live Price Data (8 steps)

Near-real-time prices from Financial Modeling Prep (FMP).

- [x] **17.1** Sign up for FMP, get API key
- [x] **17.2** Create `backend/services/fmp_service.py` -- fetch price for one symbol
- [x] **17.3** Test: fetch ABR-PD price, print it
- [x] **17.4** Fetch prices for all ~700 symbols in batches
- [x] **17.5** Store fetched prices in `prices` table
- [x] **17.6** After price update, trigger yield recalculations
- [x] **17.7** Add Redis caching (60-second TTL)
- [x] **17.8** Scheduled job: fetch prices every 5 min during market hours

---

## Milestone 19: Dividend Data Pipeline (6 steps)

Automated dividend information.

- [x] **19.1** Fetch dividend history from FMP API
- [x] **19.2** Store in `dividends` table
- [x] **19.3** Scheduled job: check for new declarations daily
- [x] **19.4** Update screener: Ex-Dividend, Days to Ex-Dividend, Dividend columns
- [x] **19.5** Add Distribution Dates and Frequency columns
- [x] **19.6** Recalculate accumulated dividends from live data

---

## Milestone 20: Screener Column Completion (11 steps)

All ~150 columns matching the CSV spec.

- [x] **20.1** Add Classification columns (Sector, SIC, GICS Industry)
- [x] **20.2** Add Fundamentals columns (Par, Coupon, Tax Deductible, Seniority, IPO, Rate Type, etc.)
- [x] **20.3** Add Float columns (Benchmark, Rate, Spread, Min/Max, ARRC, Pro Rata)
- [x] **20.4** Add Ratings columns (S&P, Moody's, Fitch with dates and outlook)
- [x] **20.5** Add Earnings columns (EPS, Estimated, Surprise, Next Report Date)
- [x] **20.6** Add ETF Holdings columns (shares for all 14 ETFs)
- [x] **20.7** Add ETF % of Issue columns
- [x] **20.8** Add ETF Market Value columns
- [x] **20.9** Add ETF 10-Day Delta columns (mini bar charts)
- [x] **20.10** Add ETF % Volume column
- [ ] **20.11** Organize all columns into collapsible groups

---

## Milestone 21: ETF Holdings via Official Website Scrapers

**Approach changed**: FMP does not provide reliable CUSIP data for preferred ETF holdings, so we
scrape holdings directly from each fund provider's official website. No API key required for any
of these scrapers. PFF is live; the other 5 priority ETFs are next.

### 21A: PFF (iShares / BlackRock) ✅ COMPLETE

- [x] **21A.1** Discover iShares internal JSON endpoint (`/1467271812596.ajax?tab=all&fileType=json`) — provides CUSIP + ISIN
- [x] **21A.2** Create `backend/services/ishares_service.py` — fetch + parse PFF holdings (JSON primary, CSV fallback)
- [x] **21A.3** Test: fetch PFF holdings, verify CUSIP coverage (`scripts/test_ishares_pff.py`)
- [x] **21A.4** CUSIP normalization: pad all 8-digit CUSIPs in `securities` table to 9-digit with leading zeros (`scripts/_fix_cusip_padding.py`)
- [x] **21A.5** CUSIP matching test: 431/459 matched (94%), 28 unmatched (foreign preferreds, cash) (`scripts/test_ishares_cusip_match.py`)
- [x] **21A.6** Schema migration: `security_id` nullable, add `raw_ticker` / `raw_name` / `raw_cusip` columns, partial unique indexes (`alembic/versions/d1e2f3a4b5c6_etf_holdings_unmatched_rows.py`)
- [x] **21A.7** Store ALL holdings (matched + unmatched): matched rows linked to `security_id`, unmatched stored with `security_id=NULL` and raw fields (`jobs/fetch_etf_holdings.py`)
- [x] **21A.8** Route PFF through iShares scraper in `fetch_and_store_etf_holdings_snapshot`; use iShares-reported snapshot date; store `source="ishares"` (`jobs/fetch_etf_holdings.py`)
- [x] **21A.9** Scheduler: `fetch_etf_holdings_daily` registered unconditionally (no FMP key needed for iShares ETFs); FMP ETFs skipped gracefully when key absent
- [x] **21A.10** ETF Holdings router: `outerjoin` Security, COALESCE symbol/name/sector from Security or raw fields, `matched` flag in API response
- [x] **21A.11** Remove `delta_10d` from API response, frontend table, and fetch logic (column kept in DB for future re-implementation)

### 21B: PGX, PGF, VRP (Invesco) ✅ COMPLETE

Invesco's direct download URL is blocked by Cloudflare. Holdings are downloaded via
Playwright (headless Chromium) by navigating the holdings page, dismissing the
country-audience splash modal, and clicking "Export data". The CSV has columns:
`Ticker | Company | Share/ Par | % TNA | CUSIP | Market value`
with a `# as of YYYY-MM-DD` comment in the last line. CUSIP coverage is 100%.

- [x] **21B.1** Probe Invesco website for PGX/PGF/VRP — confirmed CSV format, 100% CUSIP coverage, daily "as of" date via Playwright (`scripts/_probe_invesco_all.py`)
- [x] **21B.2** Create `backend/services/invesco_service.py` — async Playwright download, CSV parser, `InvescoHolding` dataclass, browser storage-state caching to avoid repeat splash modal
- [x] **21B.3** Update `fetch_etf_holdings.py` — define `INVESCO_ETF_SYMBOLS`, make `_fetch_holdings_for_etf` async, route PGX/PGF/VRP through `fetch_invesco_holdings`
- [x] **21B.4** Test: `scripts/test_invesco_service.py PGX PGF VRP` — PGX 267 holdings (100% CUSIP), PGF 100 holdings (100% CUSIP), VRP 335 holdings (100% CUSIP), all dated 2026-03-03 ✅
- [x] **21B.5** Store test (`scripts/test_invesco_store.py`): PGX 262 rows inserted (95% match), PGF 100 rows (97% match), VRP 178 rows inserted (25% match — expected: VRP holds floating-rate bonds under common-stock tickers whose CUSIPs are absent from our preferreds DB; all unmatched stored with `security_id=NULL`) ✅
- [x] **21B.6** Match rate confirmed: PGX 95%, PGF 97%, VRP 25% (data coverage gap, not a bug — VRP's bond CUSIPs are outside the preferred-stock universe in our DB) ✅

### 21C: FPE (First Trust) ✅ COMPLETE

First Trust hosts holdings at `https://www.ftportfolios.com/Retail/Etf/EtfHoldings.aspx?Ticker=FPE`.
The page is server-rendered ASP.NET HTML (no AJAX/JSON endpoint). All holding data is embedded
directly in the HTML table, so Playwright + BeautifulSoup parsing is sufficient — no download
button needed.

**⚠️ VPN required**: ftportfolios.com geo-blocks direct connections from certain regions
(confirmed blocked without VPN from Bulgaria). A VPN with a US/EU exit node is required for the
Playwright fetch to succeed. See Milestone 38 (`38.6`) for the production deployment note.

The holdings table has 6 columns: `Security Name | Identifier | CUSIP | Shares/Quantity | Market Value | Weighting`.
Bond-only rows (no exchange listing) use the CUSIP as the Identifier; listed preferreds have both.
`beautifulsoup4` added to `requirements.txt` for HTML parsing.

- [x] **21C.1** Probe ftportfolios.com: confirmed server-rendered HTML, no AJAX endpoint; Playwright required due to geo-blocking
- [x] **21C.2** Create `backend/services/first_trust_service.py` — Playwright fetch + BeautifulSoup HTML table parser; handles bond-only (CUSIP-as-identifier) and listed-preferred rows; `$USD` cash row skipped
- [x] **21C.3** Add FPE to `FIRST_TRUST_ETF_CATALOG`; integrate into `fetch_etf_holdings.py`, `admin.py`, `main.py`
- [x] **21C.4** Test script (`scripts/test_first_trust_service.py`) + live match rate: 256 holdings fetched, 98% CUSIP coverage, stored successfully via admin panel "Fetch Now"

### 21D: PSK (SPDR / State Street) — TODO

State Street (SSGA) hosts PSK at `https://www.ssga.com/us/en/individual/etfs/spdr-ice-preferred-securities-etf-psk`.
SSGA's holdings download patterns need investigation.

- [ ] **21D.1** Probe SSGA website: find direct holdings download URL or AJAX endpoint for PSK
- [ ] **21D.2** Create `backend/services/ssga_service.py` — fetch + parse PSK holdings
- [ ] **21D.3** Add PSK to `ETF_SCRAPER_CATALOG`
- [ ] **21D.4** Test script + match rate verification

---

## Milestone 22: ETF Holdings Page

Dedicated page for exploring ETF composition.

- [x] **22.1** Create ETF Holdings page layout -- dropdown for 14 ETFs
- [x] **22.2** Display holdings table: Symbol, Company, Sector, Shares, Weight %, Market Value, Last Price, CY
- [x] **22.3** Date selector for historical snapshots
- [x] **22.4** Unmatched holdings shown with raw ticker/name and `matched=false` flag
- [x] **22.5** Add delta highlighting: when multiple dates exist, color-code share changes (green = increase, red = decrease)
- [x] **22.6** Add date-range comparison (pick two dates, see what changed)

---

## Milestone 23: Homepage Dashboard (11 steps)

Dashboard with benchmark charts, breadth indicators, top movers, upcoming events, economic calendar, and news.

- [x] **23.1** Row 1: PFF, SPY, TLT benchmark chart cards with **candlestick OHLC charts** (3 months of daily bars) via `GET /api/stocks/{symbol}`
- [x] **23.2** Row 2: Market breadth indicators -- 4 stacked bars (Advance/Decline, Highs/Lows, SMA20, SMA200) via `GET /api/securities/breadth` (**DB tickers only**)
- [x] **23.3** Row 3: "Top Gainers" widget (top 10 by daily change%, **DB tickers only**)
- [x] **23.4** Row 3: "Top Losers" widget (top 10, **DB tickers only**)
- [x] **23.5** Row 3: "Unusual Volume" widget (top 10, volume > 3x average, **DB tickers only**)
- [x] **23.6** Row 4: "Nearest Ex-Dividend" widget (next 10 upcoming, **DB tickers only**)
- [x] **23.7** Row 4: "Nearest Earnings" widget (next 10 parent company earnings, **commons from DB only**)
- [x] **23.8** Row 5: Economic Calendar card (upcoming FOMC, CPI, jobs via `GET /api/economic-calendar`)
- [x] **23.9** Row 5: Benchmark Rates card (SOFR, SOFR3M, T5Y, T10Y, PRIME)
- [x] **23.10** Row 6: Latest News section (10 headlines via `GET /api/news?limit=10`, **commons from DB only**)
- [x] **23.11** Style: polished cards, colors, spacing, dark theme

---

## Milestone 24: News Page ✅ (9/9 steps)

Tabbed news page with 5 publisher-based sections, driven by the FMP stock news feed filtered on the `site` field. Live data confirms SeekingAlpha, YouTube, BusinessWire/PRNewswire/GlobeNewswire, Zacks/Barrons/Fool/Benzinga all arrive through the existing `/stable/news/stock` endpoint. News is stored in DB and served from there; homepage Latest News section gains speed with no UI changes.

- [x] **24.1** Create `backend/services/news_classifier.py`: `PUBLISHER_SECTION_MAP` dict + `classify_publisher()` function mapping `site` strings to section slugs (`seekingalpha`, `press_releases`, `analysis`, `youtube`, `other`)
- [x] **24.2** Update `NewsArticle` DB model: add `publisher_section` (`VARCHAR(50)`) and `summary` (`TEXT`) columns + indexes; add `NewsPublisherDiscovery` model (`news_publisher_discoveries` table); Alembic migration
- [x] **24.3** Create `backend/jobs/fetch_news.py`: fetch stock news for all DB `common_stock_symbol` values, classify `publisher_section`, upsert into `news_articles` (dedup by `source_url`)
- [x] **24.4** Create `backend/jobs/scout_news_publishers.py`: tallies publisher frequency from latest FMP batch, upserts into `news_publisher_discoveries`, logs WARNING for any `site` not yet in classifier map
- [x] **24.5** Update `backend/jobs/scheduler.py`: add `fetch_news` every 5 min 7 days/week + `scout_news_publishers` at 09:00/13:00/17:00 ET weekdays (both FMP-key-guarded)
- [x] **24.6** Create `backend/routers/news.py`: `GET /api/news` with `page`, `limit`, `section`, `symbol` params reading from `news_articles` DB table; replace live-FMP endpoint in `dashboard.py`
- [x] **24.7** Wire `news` router in `backend/main.py`; remove old `GET /api/news` from `dashboard.py`
- [x] **24.8** Build `frontend/src/app/news/page.tsx`: tab bar (All News | SeekingAlpha | Press Releases | Market Analysis | YouTube), paginated article cards (headline link, publisher badge, relative date, 200-char summary, symbol tags)
- [x] **24.9** Homepage Latest News: no UI changes required — `GET /api/news?limit=10` now reads from DB instead of live FMP fetch (automatic speed improvement)

**Post-24 enhancements:** News page restructured into homepage-style section cards (SeekingAlpha, Press Releases, Market Analysis, YouTube in a 2×2 grid; All News full-width at bottom). Article cards show title, source, time, and associated tickers only (summary text removed). Backend: FMP returns singular `symbol` per article — `fmp_service` now reads it so `tagged_symbols` is populated; symbol filter uses `.contains()` for `varchar[]`. API response enriched with `related_securities` (preferred/ETD/convertible tickers from `securities` via `common_stock_symbol`); frontend shows PFD/ETD/CONV chips linking to `/security/{symbol}`. Fetch job: symbols batched (50 per FMP request) to avoid long URLs; 300 articles per run; logging reports new vs updated; WARNING when FMP returns 0; `GET /api/news` sends Cache-Control 60s; FMP service appends DNS/network hint on gaierror. Admin: **News Publisher Audit** (`GET /api/admin/news-publisher-audit`); **News Fetch** (`POST /api/admin/news/fetch`, "Run News Fetch" button + result panel).

---

## Milestone 25: Calendar Page (7 steps)

Dividend + earnings calendar. Uses a collapsible **accordion** layout (one row per day that has
events). Today/tomorrow auto-expand on load; all other days start collapsed. This handles months
with 200+ events and days with 50+ securities without producing an unscrollable page.
Backend endpoints live in `backend/routers/dashboard.py` (shared with dashboard router).

- [x] **25.1** Create Calendar page with Dividend Calendar and Earnings Calendar tabs
- [x] **25.2** Dividend Calendar tab -- accordion per day (auto-expands today/tomorrow); table shows Symbol (link), Amount, CY, Frequency; color signals: amber=today/tomorrow, muted=past, sky=future
- [x] **25.3** Add month navigation (previous/next month arrows)
- [x] **25.4** Color signals already implemented in 25.2 (today/tomorrow/past/future)
- [x] **25.5** Yellow highlight for events within 5 days — "In X days" amber badge + subtle amber tint for days 2–5 from today
- [x] **25.6** Earnings Calendar tab -- same accordion layout, parent company earnings with EPS estimates and preferred-symbol badges
- [x] **25.7** Fetch earnings dates from FMP API

---

## Milestone 26: Maps Page -- Heatmap (9 steps)

D3.js treemap of parent companies (common stocks) grouped by GICS Industry.

- [x] **26.1** Install D3.js in frontend
- [x] **26.2** Create `GET /api/maps/common-stocks` backend endpoint
- [x] **26.3** Create treemap with test data (5 rectangles with labels)
- [x] **26.4** Feed real data: one tile per unique common stock, grouped by GICS Industry
- [x] **26.5** Color tiles by common stock daily change% (red → gray → green)
- [x] **26.6** Add tooltip on hover (symbol, company, price, change%, preferred count, avg CY, avg YTW)
- [x] **26.7** Add color toggle: change% vs average preferred CY
- [x] **26.8** Add size toggle: market cap vs preferred issue count
- [x] **26.9** Make tiles clickable (navigate to `/stock/{common_stock_symbol}`)

---

## Milestone 27: Groups Page (8 steps)

Aggregate statistics by dimension.

- [x] **27.1** Create Groups page layout -- dropdown for grouping dimension
- [x] **27.2** Group by Sector (count, avg CY, avg YTW, total market cap)
- [x] **27.3** Group by Security Type
- [x] **27.4** Group by Seniority
- [x] **27.5** Group by Credit Rating bucket
- [x] **27.6** Group by Benchmark Type
- [x] **27.7** Group by Exchange
- [x] **27.8** Click a group row -> link to filtered screener

---

## Milestone 28: Yield Calculator Tool (8 steps)

Interactive yield calculator page.

- [ ] **28.1** Create input form (purchase price, par, coupon, frequency, call date, maturity date)
- [ ] **28.2** Wire CY -- live update as user types
- [ ] **28.3** Add YTC Simple and YTM Simple live
- [ ] **28.4** Add XIRR-based YTC and YTM
- [ ] **28.5** Add floating rate inputs (benchmark, spread, ARRC, floor, cap)
- [ ] **28.6** Show projected cash flow table
- [ ] **28.7** "Load from Symbol" button -- auto-fill from selected security
- [ ] **28.8** Add YTW display

---

## Milestone 29: Security Detail Page (13 steps)

Full profile page for a single preferred stock or baby bond.

- [x] **29.1** Create `/security/{symbol}` page with hero section (symbol, name, price, change, badges)
- [x] **29.2** Add TradingView Lightweight Charts price chart with time range buttons (1D to All)
- [x] **29.3** Add Key Stats grid and Yield Breakdown card (all yield variants with active/selected indicators)
- [x] **29.4** Add Dividend section (accumulated dividend, next expected ex-date, history table)
- [x] **29.5** Add Floating Rate section (only shown for floaters: benchmark, spread, ARRC, effective rate)
  - **Post-29.5 data fixes**: Imported `Sentian_Floater-FIX-2026-03-06.csv` to populate `floating_rate_params.fixed_rate` (spread after conversion) for all 112 floaters. Added `SOFR3M` (`SOFR90DAYAVG`) and `TB3M` (`DTB3`) to FRED daily fetch job. Renamed `fixed_spread`→`fixed_rate` throughout codebase (DB column, model, calculations, routers, frontend). Renamed `T5Y`→`TY5Y`, `T10Y`→`TY10Y` in `benchmark_rates` and `floating_rate_params` tables, FRED service, batch calculations, and frontend — now matching CSV naming convention. Fixed route collision: `dashboard.router` moved before `securities.router` in `main.py` so static paths (`/securities/breadth`, `/securities/top`, `/dividends/upcoming`) are not captured by `{symbol}` wildcard. Script: `backend/scripts/fix_floater_params.py`.
- [x] **29.6** Add Credit Ratings card (S&P, Moody's, Fitch with outlook and dates)
- [x] **29.8** Add ETF Exposure table (ETFs holding this security, with shares, weight, MV, deltas)
- [x] **29.9** Add Related Securities section (other preferreds from same parent company)
- [x] **29.10** Add News section and SEC Filings section (inline previews with links to full pages)
- [x] **29.11** Create `comments` and `comment_votes` database tables
- [x] **29.12** Create comment API endpoints (list, create, vote, delete)
- [x] **29.13** Add Comments section to Security Detail page (threaded, votable, sorted by newest/top)
- [x] **29.14** Add comment moderation (users delete own, admins delete any)

---

## Milestone 30: Common Stock Page (6 steps)

Parent company page.

- [x] **30.1** Create `/stock/{symbol}` page with hero section (common stock symbol, name, price, change)
- [x] **30.2** Add Lightweight Charts price chart (same as security detail)
- [x] **30.3** Add Fundamentals grid (market cap, P/E, EPS, dividend yield, revenue, net income, shares outstanding, 52W range)
- [x] **30.4** Create `GET /api/stocks/{symbol}` backend endpoint (proxy FMP API for common stock data)
- [x] **30.5** Add Preferred Issues table (list all preferreds sharing this common stock)
- [x] **30.6** Add `common_stock` query param to `GET /api/securities` for filtering by parent company

---

## Milestone 31: User Authentication (8 steps)

Login, register, JWT.

- [x] **31.1** Install NextAuth.js in frontend
- [x] **31.2** Create registration page (email + password)
- [x] **31.3** Create login page
- [x] **31.4** Create user table in DB with hashed passwords (bcrypt)
- [x] **31.5** Issue JWT tokens on login, validate in FastAPI
- [x] **31.6** Add Login/Register buttons to header (show username when logged in)
- [x] **31.7** Protect certain API routes (require auth)
- [x] **31.8** Add logout functionality

---

## Milestone 32: Portfolio Feature (10 steps)

Per-user portfolio tracking.

- [x] **32.1** Create "My Portfolios" page -- list portfolios
- [x] **32.2** "Create Portfolio" form (name)
- [x] **32.3** "Add Position" form (symbol search, shares, cost basis)
- [x] **32.4** Display positions table (symbol, shares, cost basis, current price, P&L)
- [x] **32.5** Calculate total portfolio value and unrealized P&L
- [x] **32.6** Calculate weighted average yield
- [x] **32.7** Show upcoming dividends for holdings
- [x] **32.8** "Remove Position" and "Edit Position" functionality
- [x] **32.9** "Delete Portfolio" with confirmation
- [x] **32.10** CSV export of portfolio

---

## Milestone 33: SEC Filings Page (5 steps)

Search EDGAR filings.

- [x] **33.1** Create `backend/routers/edgar.py` backed by `FMPService.fetch_sec_filings()` -- search issuer filings by symbol or CIK
- [x] **33.2** Create SEC Filings page with search box
- [x] **33.3** Display results (type, date, description, link to SEC)
- [x] **33.4** Filter by filing type (8-K, 10-K, 10-Q, S-3)
- [x] **33.5** Link from Security Detail to the full SEC Filings page; screener symbol clicks continue to open `/security/{symbol}`

---

## Milestone 34: Admin Panel (10 steps + job runner extensions)

Manual data entry for ratings, corrections, new securities, and operational ETF/news/data-pipeline controls.

- [x] **34.1** Create `/admin` route protected for authenticated admin accounts
- [x] **34.2** Credit Ratings entry form (S&P, Moody's, Fitch + outlook + date)
- [x] **34.3** Bulk CSV upload for ratings
- [x] **34.4** Security data correction form (edit any field — 20 fields + 3 booleans)
- [x] **34.5** New security entry form
- [x] **34.6** Data quality dashboard (missing ratings, dividends, etc.)
- [x] **34.7** ETF Holdings control panel: `GET /api/admin/etf-holdings/status` + `POST /api/admin/etf-holdings/fetch`; per-ETF status table with "Up to date" / "Missing YYYY-MM-DD" / "Running" badges; "Fetch Now" per ETF + "Fetch All Now"; auto-polls every 4 s while running. Expected-date logic: fund providers publish the *previous* weekday's data — "up to date" = `latest_date == expected_date`, not today.
- [x] **34.8** Startup auto-fetch (`backend/main.py`): on every backend start, checks if all scraper ETFs have data for the expected date; triggers `run_scheduled_etf_holdings_fetch()` automatically if any are missing (5 s delay, skips weekends)
- [x] **34.9** News Publisher Audit section in Admin: `GET /api/admin/news-publisher-audit` returns all `news_publisher_discoveries` rows; table shows site, first_seen, last_seen, article_count, is_classified, example_headline for analysis and classifier updates
- [x] **34.10** News Fetch section in Admin: `POST /api/admin/news/fetch` runs `fetch_and_store_news()` once (blocks until complete; 409 if already running). "Run News Fetch" button and result panel (symbols_queried, articles_fetched, new, updated, skipped, errors).

**Job Runner Extensions (added post-34.10):** All jobs that fetch or update data are now manually triggerable from the Admin panel. Each has a dedicated backend endpoint (all `POST`, all admin-authenticated, all return 409 if already running) and a corresponding UI section with a run button and a live results panel.

- [x] **34.11** **Prices Fetch** — `POST /api/admin/prices/fetch`: runs `fetch_and_store_prices_for_universe()`, upserts latest quotes into `prices` table, triggers CY recalculation. Result panel shows: requested_symbols, fetched_quotes, inserted, updated, missing, errors, recalculation_symbols.
- [x] **34.12** **Dividends Fetch (daily)** — `POST /api/admin/dividends/fetch`: runs `fetch_and_store_dividends_daily()`, upserts recent dividend history, triggers CY recalculation for changed symbols. Result panel shows: requested, processed, inserted, updated, empty, failed, errors, recalculated.
- [x] **34.13** **Dividends Backfill** — `POST /api/admin/dividends/backfill`: runs `backfill_dividend_history()` (full historical backfill from FMP for all symbols). Result panel shows same counts as daily fetch.
- [x] **34.14** **Price History Backfill** — `POST /api/admin/price-history/backfill`: runs `backfill_price_history_52w()` with optional `from_date` / `to_date` inputs (defaults to last 52 weeks). Result panel shows range, processed, inserted, updated, failed.
- [x] **34.15** **Benchmark Rates Fetch** — `POST /api/admin/benchmarks/fetch`: runs `fetch_and_store_benchmark_rates()` (SOFR, T5Y, T10Y from FRED), triggers CY recalculation for all floaters. Result panel shows rates fetched, inserted/updated/failed, floaters recalculated.
- [x] **34.16** **News Publisher Scout** — `POST /api/admin/news/scout`: runs `scout_news_publishers()` once. Result panel shows symbols_queried, articles_fetched, sites_seen, classified, unclassified, upserted.
- [x] **34.17** **CY Calculations** — `POST /api/admin/calculations/run`: runs `run_cy_batch()` for all or specified symbols (comma/space-separated symbols input, blank = all). Result panel shows processed, updated, created, skipped.

**Post-34 tooling update:** Frontend linting migrated to the current `Next.js 16` / `ESLint 9` setup. Replaced legacy `frontend/.eslintrc.json` + `next lint` with flat config in `frontend/eslint.config.mjs` and direct ESLint CLI via `npm run lint` (`eslint .`).

**Post-34 admin auth hardening:** Admin access now uses authenticated user roles end-to-end. `/admin` is middleware-protected for admin accounts, the Admin link remains hidden for non-admin users, and backend `/api/admin/*` endpoints now require a valid bearer token with `users.is_admin = true` instead of a browser-entered shared `X-Admin-Key`.

**Scheduler & Admin Panel Cleanup (post-34):**

- Removed `_startup_etf_holdings_check()` from `backend/main.py` — ETF holdings no longer auto-fetch on every backend restart (too aggressive during development; admin panel button is the right trigger).
- Re-enabled the ETF holdings **daily scheduled job** (`fetch_etf_holdings_daily`, Mon–Fri 6:00 AM ET) in `backend/jobs/scheduler.py`.
- Reduced news publisher scout from 3× per day to **once daily at 9:00 AM ET** (job ID renamed `scout_news_publishers_daily`).
- Added `POST /api/admin/earnings/fetch` endpoint and **Earnings Fetch** section in the admin panel UI. Runs `fetch_and_store_earnings()` (same as the 7:00 AM scheduled job). Result panel shows calendar_rows_fetched, symbols_matched, securities_updated, eps_backfilled, errors.
- Added **in-memory job activity log** (`backend/services/job_log.py`): thread-safe ring buffer (200 entries) storing every scheduled and manual job run with timestamp, trigger type (scheduled/manual), status (ok/error/skipped), key summary stats, duration_ms, and error_message.
  - All `run_scheduled_*` functions in `backend/jobs/scheduler.py` now record to `job_log` with timing.
  - All manual job endpoints in `backend/routers/admin.py` now record to `job_log` with timing.
  - `GET /api/admin/job-log?limit=N` — returns newest-first entries (max 200).
  - `DELETE /api/admin/job-log` — clears the log.
- Added **Activity Log** section at the bottom of the admin panel UI (`frontend/src/app/admin/page.tsx`): table showing time, job name, trigger, status, duration, and summary/error for every run. Loads on page open; refreshed automatically after every manual run button click. Refresh + Clear buttons.

---

## Milestone 35: Redis Caching Layer (6 steps)

Cache expensive API responses.

- [x] **35.1** Add Redis service to `docker-compose.yml`
- [x] **35.2** Install redis-py in backend
- [x] **35.3** Cache screener query result (TTL = 60s)
- [x] **35.4** Cache individual security lookups
- [x] **35.5** Invalidate cache on price/calculation updates
- [x] **35.6** Measure response time before and after caching

**Post-35 implementation note:** Added shared Redis API cache helpers in `backend/services/api_cache.py`, 60-second caching for `GET /api/securities` and `GET /api/securities/{symbol}`, invalidation hooks in price/dividend/benchmark/calculation update flows, and `backend/scripts/measure_m35_cache.py` for timing verification. Live measurement after QA: `/api/securities` improved from `130.15 ms` MISS to `21.74 ms` HIT (~83% faster); `/api/securities/ABRpD` improved from `80.19 ms` MISS to `5.61 ms` HIT (~93% faster).

---

## Milestone 36: Stripe Subscriptions (8 steps)

Paid subscription tiers.

- [ ] **36.1** Create Stripe account, get test API keys
- [ ] **36.2** Define tiers: Free, Basic ($9.99/mo), Pro ($29.99/mo)
- [ ] **36.3** Create Stripe Products and Prices in dashboard
- [ ] **36.4** Create pricing page in frontend
- [ ] **36.5** Create checkout flow (redirect to Stripe Checkout)
- [ ] **36.6** Handle Stripe webhooks (created, cancelled, payment failed)
- [ ] **36.7** Gate features based on subscription tier
- [ ] **36.8** Test with Stripe test credit cards

---

## Milestone 37: Performance and Polish (9 steps)

Mobile, SEO, error handling, visual polish.

- [ ] **37.1** Add loading skeletons to all pages
- [ ] **37.2** Add error boundaries and error pages (404, 500)
- [ ] **37.3** Optimize screener query (add DB indexes)
- [ ] **37.4** Mobile responsive header (hamburger menu)
- [ ] **37.5** Mobile responsive screener (horizontal scroll, pinned columns)
- [ ] **37.6** Add SEO meta tags to all pages
- [ ] **37.7** Add sitemap.xml generation
- [ ] **37.8** Add Sentry error monitoring
- [ ] **37.9** Final visual polish pass

---

## Milestone 38: Production Deployment (10 steps)

Go live on the internet.

> **⚠️ VPN / proxy required for First Trust (FPE) scraper**: `ftportfolios.com` geo-blocks
> direct connections from certain regions. The production server must either be hosted in an
> unblocked region (US/EU datacenter typically works) or routed through a proxy/VPN for the
> FPE Playwright fetch. Verify connectivity to `https://www.ftportfolios.com` from the chosen
> cloud provider's region before deploying. If blocked, add a residential proxy service
> (e.g. Oxylabs, Bright Data) and configure it in `first_trust_service.py`.

- [ ] **38.1** Create production Docker images (multi-stage builds)
- [ ] **38.2** Set up production PostgreSQL (DigitalOcean or AWS RDS)
- [ ] **38.3** Set up production Redis
- [ ] **38.4** Deploy backend to cloud (DigitalOcean App Platform or AWS ECS)
- [ ] **38.5** Deploy frontend to Vercel
- [ ] **38.6** Set up Cloudflare DNS and CDN; verify `ftportfolios.com` is reachable from the production server region (FPE scraper requires unblocked access — see note above)
- [ ] **38.7** Set up SSL certificates
- [ ] **38.8** Configure environment variables for production
- [ ] **38.9** Run smoke tests on production
- [ ] **38.10** Set up automated backups for the database

---

## Milestone 39: Market-Moving News Filter ✅ COMPLETE (Phases 1–13)

LLM-powered classification pipeline that tags news articles and SEC filings with High/Medium/Low impact levels for preferred stock, baby bond, and ETD traders. Full end-to-end system: keyword pre-filter → LLM classification → chart markers → admin monitoring.

### Phase 1–6: Core Pipeline, DB, LLM, API, Frontend (Steps 39.1–39.24) ✅
- [x] **39.1–39.3** Keyword pre-filter engine (`keyword_prefilter.py`): 9 keyword categories (3-pt high-impact: dividend_action, credit_event, restructuring, tender_exchange, earnings_transcript; 2-pt medium: capital_action, earnings_coverage, regulatory; 1-pt edge: series_specific). Noise blocklist (15 patterns) immediately filters class action notices and law firm ads. Score ≥ 3 → LLM queue; else → low.
- [x] **39.4–39.6** DB schema: 9 new columns on `news_articles` (`impact_level`, `impact_category`, `impact_reason`, `affected_preferred_tickers`, `expected_price_move`, `keyword_score`, `matched_categories`, `classified_at`, `classified_by`). Alembic migration. `fetch_news.py` stores keyword results.
- [x] **39.7–39.10** LLM classifier (`llm_classifier.py`): multi-provider support (Groq/DeepSeek/Together/OpenAI), `LLMTransientError` on API failures (leaves `impact_level=NULL` for scheduler retry), explicit prompt guidance for class actions (→ low), earnings transcripts (→ medium earnings_coverage). JSON parsing with fallback.
- [x] **39.11–39.14** Classification pipeline job (`classify_news.py`): batches of 10, ticker validation against securities table, `LLMTransientError` handling preserves NULL for retry, admin trigger `POST /api/admin/news/classify`.
- [x] **39.15–39.18** API enhancements: `GET /api/news?impact=high,medium&market_moving=true`, `GET /api/news/market-moving`, impact fields in `NewsItemResponse`.
- [x] **39.19–39.24** News page frontend: Market-Moving toggle, color-coded impact badges (red=high, amber=medium), "Why Flagged?" popover (reason, expected move, affected tickers), Market-Moving section card.

### Phase 7–9: Security Detail, Chart Markers, Homepage (Steps 39.25–39.34) ✅
- [x] **39.25–39.26** Security detail page: Market-Moving News subsection, fallback to general news if no flagged events.
- [x] **39.27–39.32** Price chart event markers (`PriceChart.tsx`): `GET /api/news/chart-markers` endpoint, `createSeriesMarkers()` v5 API, category→shape/color/label mapping, click-to-reveal `MarkerPopover`, weekend/holiday date snapping, multi-event same-date handling.
- [x] **39.33–39.34** Homepage: Market-Moving Alerts widget (top 5 high-impact, fallback to medium), impact badges on Latest News.

### Phase 10: SEC Filing Classification (Steps 39.35–39.39) ✅
- [x] **39.35** `sec_filing_classifier.py`: 3-layer pipeline — big-bank MTN blocklist (zero cost), SEC content fetch + keyword rules (~85% of cases), LLM fallback (~15%). 8-K item-number rule map, 424B* content rules, 6-K event rules, 10-K/10-Q (always `medium/earnings_coverage`), 28 noise form types skipped.
- [x] **39.36** `sec_filing_classifications` table and Alembic migration.
- [x] **39.37** `classify_sec_filings.py` job + scheduler (daily 8:00 AM ET). Admin trigger `POST /api/admin/sec-filings/classify`.
- [x] **39.38** `GET /api/edgar/filings` returns 7 new classification fields joined from `sec_filing_classifications`.
- [x] **39.39** SEC Filings page and Security Detail page: impact badges, click-to-expand tooltip, affected ticker chips, admin per-category breakdown table.

### Phase 10b: Classification Quality Fixes ✅
- [x] **39.54** Noise blocklist (15 patterns) in `keyword_prefilter.py`: class action notices, law firm ads (Faruqi, Rosen Law, Pomerantz, etc.) → `low/noise_blocked` before scoring.
- [x] **39.55** `earnings_transcript` keyword category (3 pts): `earnings call transcript`, `q[1-4] 20XX earnings call`, etc. — ensures earnings transcripts always reach the LLM.
- [x] **39.56** `LLMTransientError`: API/network failures re-raise instead of returning fallback; `classify_news.py` leaves `impact_level=NULL` for automatic retry.
- [x] **39.57** Admin `POST /api/admin/news/reset-noise`: retroactive cleanup of noise-misclassified and error articles; "Reset Noise Articles" button in Admin panel.

### Phase 11: SEC Filing Chart Markers (Steps 39.40–39.43) ✅
- [x] **39.40** `GET /api/news/chart-markers` extended: queries both `news_articles` (high + earnings medium) and `sec_filing_classifications` (high + earnings medium), merges and sorts by date. `source_type: "news"|"sec_filing"`, `form_type` field, negative `article_id` for SEC filings (avoids collision).
- [x] **39.41** `ChartNewsMarker` type extended with `source_type` and `form_type`. SEC filing category-to-style mappings: squares distinguish SEC from news circles (material_agreement_termination=8K, delisting=DEL↓, rights_modification=MOD, financial_restatement=RST, preferred_issuance=NEW, preferred_conversion=CVT, earnings_coverage=ERN, all-other-SEC=gray SEC).
- [x] **39.42** `MarkerPopover` distinguishes news vs SEC entries: SEC entries show form_type badge, "View on SEC ↗" + "View all filings →" links; when both types on same date, grouped under "NEWS EVENTS" / "SEC FILINGS" section dividers.
- [x] **39.43** Chart bug fix: `symbol.strip().upper()` was converting `CHMIpA` → `CHMIPA`, breaking FMP's `_primary_fmp_symbol()` preferred-ticker regex. Now passes original casing to FMP while using uppercased symbol only for the DB fallback.

### Phase 12: Common Stock Chart Markers (Steps 39.44–39.47) ✅
- [x] **39.44** `GET /api/news/chart-markers` already works for common stock symbols (FMP news tagged to common symbol, SEC filings stored by common symbol). Verified working.
- [x] **39.45** `MarkerPopover` `isCommonStock` prop: when symbol has no lowercase `p`, affected tickers label reads "Preferred Issues Affected:" instead of "Affected:".
- [x] **39.46** Market Events hero badge on `/stock/{symbol}` page: fetches last 30 days of markers on mount, shows pulsing red badge ("N market-moving events") inline with price if count > 0. Clicking scrolls to `#price-chart`.
- [x] **39.47** Earnings coverage fix: 10-K/10-Q filings now always `medium/earnings_coverage` (was `low/routine_report`). Chart markers include medium `earnings_coverage`/`earnings_transcript` events. 60 existing DB rows migrated.

### Phase 13: Admin Tools and Monitoring (Steps 39.48–39.50) ✅
- [x] **39.48** `GET /api/admin/news/classification-stats`: total/today/this-week classified, breakdown by impact_level and classified_by, awaiting-LLM count, last classified_at. Admin UI: "News Classification Stats" card with Load Stats button, color-coded bars.
- [x] **39.49** `POST /api/admin/news/override`: manually set impact_level/category/reason, sets `classified_by='manual'`. `POST /api/admin/news/reclassify/{id}`: resets to NULL for LLM re-queue. Admin UI: two-panel "Manual Classification Override" section.
- [x] **39.50** `GET /api/admin/news/classification-audit?limit&offset&impact&classified_by&search`: paginated classified articles for LLM accuracy review. Admin UI: headline search input, `«‹ Page X/Y ›»` pagination controls, range indicator ("Showing 1–50 of N"), and Re-queue buttons that auto-fill the reclassify ID field.

### Phase 13b: Post-Launch Fixes and Enhancements ✅

**SEC Filing Admin Tools** (mirrors Phase 13 news tools)
- [x] `GET /api/admin/sec-filings/classification-stats`: total/today/this-week, by impact_level, classified_by, form_type, last classified_at.
- [x] `POST /api/admin/sec-filings/override`: manually set impact_level/category/reason on a filing row, `classified_by='manual'`.
- [x] `POST /api/admin/sec-filings/reclassify/{id}`: deletes the row so filing is re-fetched and re-classified on the next 30-min run.
- [x] `GET /api/admin/sec-filings/classification-audit?limit&offset&impact&classified_by&form_type&search`: paginated filterable audit log with symbol search, `«‹ Page X/Y ›»` pagination controls, SEC ↗ links, and per-row Re-queue buttons.
- [x] Admin UI: three new sections between SEC Filing Classification (run button) and News Publisher Audit.

**Audit Log Pagination & Search** — both Classification Audit Log (news) and SEC Filing Classification Audit Log now support full pagination (`limit`/`offset`) and search (headline substring for news; symbol substring for SEC). Admin UI shows page-range indicator ("Showing 1–50 of N") and `«‹ Page X/Y ›»` navigation. Previously fixed at 50 rows with no navigation.

**8-K content-escalation fix** — `sec_filing_classifier.py`: 8-K filings whose item-number rule yields `low` or `medium` now also fetch the filing content and run `_classify_event_from_content()`. If a high-impact pattern fires (e.g. dividend suspension buried inside a 7.01 Regulation FD attachment), the result is escalated to `high` and `classified_by` is set to `8k_rule+content_escalation`. Zero LLM cost — pure regex. No-op for the ~90%+ of filings that contain no high-impact language.

**AHT dividend suspension backfill** — Jan 13 2026 8-K (`aht-20260113.htm`) pre-dated the historical backfill window and had never been ingested. Manually re-classified via one-off script: `high/dividend_suspension` via `8k_rule+content_escalation`, stored as id 1826. Confirms the content-escalation fix works end-to-end on a real filing.

**Scheduler tuning** — SEC filing classification changed from once-daily (8:00 AM ET) to every 30 minutes Mon–Fri 6 AM–6 PM ET (`classify_sec_filings_30min`). Max detection lag for new 8-K/424B filings: 30 minutes. Default lookback reduced from 7 days to 2 days.

**Big-bank MTN blocklist fix** — `_is_big_bank_mtn()` guard was `form == "424B2"` only; JPM/BAC/WFC/GS/MS/C also file 424B3/B5/B7 for structured notes. Removed the form-type restriction — CIK check now blocks all 424B\* variants. 7 existing misclassified rows corrected.

**Earnings coverage on charts** — `GET /api/news/chart-markers` now includes `medium` events where `impact_category` is `earnings_coverage` or `earnings_transcript`. 10-K/10-Q filings always classify as `medium/earnings_coverage` (never `low/routine_report`). 60 existing rows migrated.

**Chart bug fix** — Preferred ticker `CHMIpA` was uppercased to `CHMIPA` before FMP call, breaking `_primary_fmp_symbol()` regex. Now passes original casing to FMP, uppercase only for DB fallback.

**SEC filings page cache fix** — `Cache-Control` on `GET /api/edgar/filings` reduced from `max-age=300, swr=300` to `max-age=60, swr=30`. Admin overrides visible within 60 seconds.

**SEC classifier performance fix (438s → ~30s)** — Root cause: `classify_recent_sec_filings()` called `fmp.fetch_sec_filings()` sequentially for 293 symbols × 3 form types = 879 blocking `urllib` calls. At ~0.5s/call this caused 438-second run times observed in production, blocking the scheduler and making the webapp lag. Fix: FMP fetch phase now uses `asyncio.gather` + `asyncio.to_thread` with batches of 20 symbols in parallel. Classification phase (SEC HTTP + LLM) stays sequential. Also reduced `_SEC_FETCH_TIMEOUT` from 10s to 4s. Verified: 10 symbols + 66 filings in 2.0s (was ~15s); full 293-symbol run expected ~30s (was 438s).

### Phase 13c: Scheduler / News Classify Performance (Fix Blocking Webapp)

**Problem**: The scheduled news-classify job (`run_scheduled_news_classify`) ran on the same asyncio event loop and shared the same DB connection pool as the FastAPI web server. When the job ran (~every 5 min), it could block the webapp for minutes (e.g. 240s with 0 articles processed) because of pool starvation and sequential processing.

**Fixes implemented**:
- [x] **Separate DB pool for jobs** — `backend/database.py`: added `job_engine` and `job_session_maker` (pool_size=3, max_overflow=5) for all scheduler jobs. Web requests use `engine` / `async_session_maker` only. All job modules (`classify_news`, `classify_sec_filings`, `fetch_news`, `fetch_prices`, `fetch_dividends`, `fetch_earnings`, `fetch_etf_holdings`, `scout_news_publishers`, `fetch_benchmarks`, `backfill_price_history`, `backfill_dividends`) now import and use `job_session_maker` by default.
- [x] **Web pool tuning** — Main engine: `pool_size=10`, `max_overflow=20`, `pool_pre_ping=True`, `pool_recycle=3600`.
- [x] **Concurrent news classification** — `backend/jobs/classify_news.py`: replaced sequential per-article loop with `asyncio.Semaphore(3)`-bounded concurrency; batch DB commits per batch instead of per-article; single shared `httpx.AsyncClient` per run.
- [x] **Reuse httpx client in LLM service** — `backend/services/llm_classifier.py`: `_call_llm()`, `classify_article()`, and `classify_sec_filing()` accept optional `client: httpx.AsyncClient`; when provided, the client is reused (no per-call TCP/TLS handshake).
- [x] **Staggered scheduler schedules** — `backend/jobs/scheduler.py`: price_fetch at `:00` (unchanged), news_fetch at `:01` (was `:00`), news_classify at `:03` (was `:02`), SEC filings classify at `:15`/`:45` (was `:00`/`:30`) to avoid overlapping heavy jobs and DB pool contention.
- [x] **Lifespan cleanup** — `backend/main.py`: on shutdown, both `job_engine` and `engine` are disposed after stopping the scheduler.

---

## Global Header Search Bar ✅

### Phase 1: Initial Implementation
- [x] **S1.1** `GlobalSearch` component (`frontend/src/components/GlobalSearch.tsx`): compact search input in the header between nav links and auth controls. Debounced 250ms, min 2 characters to trigger.
- [x] **S1.2** Autocomplete dropdown: queries `GET /api/securities/search?q={query}&limit=10`. Keyboard navigation (↑/↓ arrows, Enter to select, Escape to close). Click-outside closes dropdown.
- [x] **S1.3** Enter key behaviour: navigates to the highlighted result, or if none highlighted goes to the first result, or falls back to `/screener?search={query}` when no results.

### Phase 2: Common Stocks + FI Type Badges
- [x] **S2.1** Backend: `GET /api/securities/search` extended with `UNION`-style query — preferred/ETD/CONV from `securities` table **plus** parent common stock tickers from `common_stock_symbol`. Returns `result_type: "preferred" | "common"`.
- [x] **S2.2** Common stock company names cleaned of coupon/series suffixes using `_clean_company_name()` (same regex as calendar earnings). Deduplication: one entry per `common_stock_symbol`, shortest cleaned name wins.
- [x] **S2.3** Navigation: preferred/ETD/CONV → `/security/{symbol}`; common stocks → `/stock/{symbol}`.
- [x] **S2.4** Type badges: `PFD` (blue) · `ETD` (violet) · `Conv` (teal) · `Common` (amber).

### Phase 3: Rate Type + CY Badges
- [x] **S3.1** Backend: `SecuritySummary` extended with `fi_type`, `rate_type`, and `cy`. Preferred query joins `calculated_metrics` for live CY. Common stock rows return `null` for all three.
- [x] **S3.2** Rate type badges (preferred/ETD/CONV only): `Fixed` (slate) · `Float` (cyan) · `Fix→Float` (orange) · `Fix-Reset` (yellow) · `Special` (pink). Exact match against DB values (`Fix`, `Float`, `Fix-Float`, `Fix-Reset`, `Special`).
- [x] **S3.3** CY displayed in green (e.g. `6.54%`) in the right column of each dropdown row. Hidden for common stocks and securities with no calculated yield.
- [x] **S3.4** Screener `ALL_COLUMNS` duplicate `fixed_rate` entry removed (was causing React key warning).
- [x] **S3.5** `is_suspended` added to `SecuritySummary` and search query. CY displayed with red strikethrough + "Suspended" badge when dividend is suspended; green when active.

---

## Milestone Summary Update

The summary table at the bottom of this file should show M39 as Complete.

---


| Milestone | Steps | Status |
|-----------|-------|--------|
| M0: Reference Docs | 7/7 | Complete |
| M1: Dev Environment | 5/5 | Complete |
| M2: Hello Frontend | 4/4 | Complete |
| M3: App Shell | 7/7 | Complete |
| M4: Hello Backend | 4/4 | Complete |
| M5: Connect | 5/5 | Complete |
| M6: Database | 8/8 | Complete |
| M7: Display Data | 5/5 | Complete |
| M8: Full Schema | 11/11 | Complete |
| M9: CSV Import | 9/9 | Complete |
| M10: AG Grid + Screener | 10/10 | Complete |
| M11: CY Calc | 9/9 | Complete |
| M12: Accum/Stripped | 8/8 | Complete |
| M13: YTC/YTM | 12/12 | Complete |
| M14: Float Logic | 7/8 | In Progress |
| M15: YTW Suite | 8/8 | Complete |
| M16: FRED API | 6/6 | Complete |
| M17: FMP API | 8/8 | Complete |
| M19: Dividends | 6/6 | Complete |
| M20: All Columns | 10/11 | In Progress |
| M21A: PFF Scraper (iShares) | 11/11 | Complete |
| M21B: Invesco Scrapers (PGX/PGF/VRP) | 6/6 | Complete |
| M21C: First Trust Scraper (FPE) | 4/4 | Complete |
| M21D: SSGA Scraper (PSK) | 0/4 | Not Started |
| M22: ETF Page | 6/6 | Complete |
| M23: Homepage | 11/11 | Complete |
| M24: News | 9/9 | Complete |
| M25: Calendar | 7/7 | Complete |
| M26: Maps | 9/9 | Complete |
| M27: Groups | 8/8 | Complete |
| M28: Yield Calc | 0/8 | Not Started |
| M29: Security Detail | 13/13 | Complete |
| M30: Common Stock | 6/6 | Complete |
| M31: Auth | 8/8 | Complete |
| M32: Portfolio | 10/10 | Complete |
| M33: SEC Filings | 5/5 | Complete |
| M34: Admin | 17/17 | Complete |
| M35: Redis | 6/6 | Complete |
| M36: Stripe | 0/8 | Not Started |
| M37: Polish | 0/9 | Not Started |
| M38: Deploy | 0/10 | Not Started |
| M39: Market-Moving News Filter | 50/50 | **Complete** |
| **TOTAL** | **~280/~330** | **~85% complete** |
