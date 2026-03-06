---
name: Preferred Stock Trader Webapp
overview: Full-stack financial webapp for US preferred stocks and baby bonds. Built incrementally in micro-steps for a novice developer. Each step produces a testable result. Reference docs in /docs folder give future agents full context.
todos: []
isProject: false
---

# Preferred Stock Trader - Micro-Step Project Plan

> **Philosophy**: Start tiny, test everything, add complexity one piece at a time.
> Every step ends with something you can see and verify in your browser.
> Reference docs in `/docs` folder give any future agent full project context.

## How This Plan Works

```mermaid
graph LR
  A[Agent codes step] --> B[Agent explains code]
  B --> C[Agent tests it works]
  C --> D[YOU do QA in browser]
  D --> E{Looks good?}
  E -->|Yes| F[Mark step done in PROGRESS.md]
  E -->|No| G[Tell agent what is wrong]
  G --> A
  F --> H[Move to next step]
```



Each **Milestone** contains **numbered steps**. Each step is small enough to complete in one agent session. After each step you should be able to see a result.

---

## Milestone 0: Project Reference Documents

Create files in a `/docs` folder that any future agent can read to understand the entire project. This is the single most important milestone -- it solves the context window problem.

- **Step 0.1**: Create `docs/ARCHITECTURE.md` -- tech stack, folder structure, how frontend/backend/database connect
- **Step 0.2**: Create `docs/FORMULAS.md` -- every yield/financial calculation with exact formulas and edge cases
- **Step 0.3**: Create `docs/DATA_DICTIONARY.md` -- every database column, what it means, where data comes from
- **Step 0.4**: Create `docs/API_PLAN.md` -- all planned API endpoints grouped by feature
- **Step 0.5**: Create `docs/PROGRESS.md` -- master checklist of all milestones and steps with checkboxes
- **Step 0.6**: Create `docs/AGENTS_GUIDE.md` -- instructions for any new agent joining the project (read these files first, here is the coding style, here is how to test)
- **Step 0.7**: Create `docs/PAGES_SPEC.md` -- detailed feature spec for every page (widgets, charts, tables, layout, signals, exact behavior)

**QA**: Open each doc, read through it, confirm it makes sense to you.

---

## Milestone 1: Development Environment

Get all the tools installed on your Windows PC. Nothing to code yet -- just setup.

- **Step 1.1**: Install Node.js 20 LTS (check with `node --version` and `npm --version`)
- **Step 1.2**: Install Python 3.12 (check with `python --version` and `pip --version`)
- **Step 1.3**: Install Docker Desktop for Windows (check with `docker --version`)
- **Step 1.4**: Initialize Git repo, create `.gitignore`, make first commit
- **Step 1.5**: Create the project folder structure (frontend/, backend/, docs/)

**QA**: Run `node --version`, `python --version`, `docker --version`, `git status` -- all should work.

---

## Milestone 2: Hello World Frontend

Get a Next.js app running in your browser. Nothing fancy -- just proof it works.

- **Step 2.1**: Create Next.js 14 app inside `frontend/` with TypeScript and App Router
- **Step 2.2**: Run it, open `http://localhost:3000`, see the default Next.js page
- **Step 2.3**: Add Tailwind CSS, change the homepage to show "Preferred Stock Trader" in styled text
- **Step 2.4**: Add a dark background with light text (the app will have a dark theme like Finviz)

**QA**: Open browser at `localhost:3000`, see your styled title. Try editing the text, see it hot-reload.

---

## Milestone 3: App Shell and Navigation

Build the skeleton that every page will live inside.

- **Step 3.1**: Create a `<Header>` component with the site name and a horizontal navigation bar
- **Step 3.2**: Add navigation links for: Home, Screener, ETF Holdings, News, SEC Filings, Calendar, Maps, Groups, Yield Calculator, Portfolio
- **Step 3.3**: Create placeholder pages for each (just a centered heading saying the page name)
- **Step 3.4**: Click each nav link, verify it routes to the correct page
- **Step 3.5**: Add a dark/light theme toggle button in the header
- **Step 3.6**: Add a footer with copyright text
- **Step 3.7**: Make the navigation highlight the currently active page

**QA**: Click every link in the nav. Toggle dark/light mode. Every page shows its name. Footer is visible.

---

## Milestone 4: Hello World Backend

Get a Python FastAPI server running that responds to requests.

- **Step 4.1**: Create Python virtual environment in `backend/`, install FastAPI and Uvicorn
- **Step 4.2**: Create `backend/main.py` with a single `GET /health` endpoint that returns `{"status": "ok"}`
- **Step 4.3**: Run it, open `http://localhost:8000/health` in browser, see the JSON response
- **Step 4.4**: Open `http://localhost:8000/docs` -- see the auto-generated Swagger API docs

**QA**: Both URLs work in your browser. You understand that FastAPI auto-generates documentation.

---

## Milestone 5: Connect Frontend to Backend

Make the Next.js frontend fetch data from the FastAPI backend.

- **Step 5.1**: Add CORS middleware to FastAPI so the frontend can call it
- **Step 5.2**: Create a `GET /api/test` endpoint that returns `{"message": "Hello from the backend!", "timestamp": "..."}`
- **Step 5.3**: On the Next.js homepage, fetch from `/api/test` and display the message
- **Step 5.4**: Add an environment variable `NEXT_PUBLIC_API_URL=http://localhost:8000` so the URL is not hardcoded
- **Step 5.5**: Create a reusable `apiClient` utility in the frontend for making API calls

**QA**: Homepage shows the message fetched from the backend. Change the backend message, refresh, see the new text.

---

## Milestone 6: Database Setup

Get PostgreSQL running and create your first real table.

- **Step 6.1**: Create `docker-compose.yml` with PostgreSQL 16 service (port 5432, username/password/db name)
- **Step 6.2**: Run `docker-compose up -d`, verify Postgres is running with `docker ps`
- **Step 6.3**: Install SQLAlchemy 2.0 and asyncpg in the backend
- **Step 6.4**: Create `backend/database.py` -- database connection configuration
- **Step 6.5**: Create `backend/models/security.py` -- the `securities` SQLAlchemy model with just 10 basic columns: symbol, company_name, par, coupon, annual_amount, security_type, exchange, sector, is_cumulative, frequency
- **Step 6.6**: Install Alembic, initialize it, create first migration to build the securities table
- **Step 6.7**: Run the migration, verify the table exists
- **Step 6.8**: Write a small seed script that inserts 5 test preferred stocks (ABRpD, ABRpE, ABRpF, ACGLN, ACGLO with real data from your CSV)

**QA**: Run `docker ps` to see Postgres. Run the seed script. Check 5 rows exist in the table.

---

## Milestone 7: First Real Feature -- Display Securities

Show actual data from the database in the browser. This is your first "real" feature.

- **Step 7.1**: Create `GET /api/securities` endpoint that queries the database and returns all securities as JSON
- **Step 7.2**: On the Screener page, fetch from this endpoint and display results in a basic HTML table
- **Step 7.3**: Style the table with Tailwind -- dark rows, hover effects, proper column headers
- **Step 7.4**: Add client-side column sorting (click header to sort)
- **Step 7.5**: Add a simple text search box that filters by symbol or company name

**QA**: Go to Screener page. See 5 stocks in a nice table. Click headers to sort. Type in search box to filter.

---

## Milestone 8: Full Database Schema

Expand from 10 columns to the complete schema with all tables.

- **Step 8.1**: Expand the `securities` model to include ALL static fields (identifiers, classification, fundamentals, seniority, IPO, etc.) -- about 30 columns
- **Step 8.2**: Create the `floating_rate_params` model (benchmark_type, fixed_spread, arrc_value, min_rate, max_rate, day_count_convention, is_pro_rata)
- **Step 8.3**: Create the `prices` model (last, close, net, change_pct, volume, avg_volume_10d, bid, ask, high_52w, low_52w)
- **Step 8.4**: Create the `dividends` model (ex_date, declared_date, payment_date, amount, frequency)
- **Step 8.5**: Create the `benchmark_rates` model (benchmark_type, date, rate_value)
- **Step 8.6**: Create the `credit_ratings` model (agency, rating, outlook, date_assigned)
- **Step 8.7**: Create the `etf_holdings` model (etf_symbol, held_symbol, date, shares, weight)
- **Step 8.8**: Create the `calculated_metrics` model (all yield fields, technical indicators, ETF derived fields)
- **Step 8.9**: Create the `users`, `portfolios`, `portfolio_holdings` models
- **Step 8.10**: Create the `news_articles` and `saved_screeners` models
- **Step 8.11**: Generate Alembic migration for all new tables, run it, verify all tables exist

**QA**: Connect to database, list all tables, confirm they all exist with correct columns.

---

## Milestone 9: Import CSV Data

Load your real data so the app has actual content.

- **Step 9.1**: Write a CSV import script that reads `Screener_fullDB_filled_with_data_24.02.2026.csv`
- **Step 9.2**: Parse and map CSV columns to the `securities` table fields (handle the column name mapping)
- **Step 9.3**: Parse and insert price data into the `prices` table
- **Step 9.4**: Parse and insert dividend data into the `dividends` table
- **Step 9.5**: Parse and insert floating rate params where applicable
- **Step 9.6**: Parse and insert credit ratings
- **Step 9.7**: Parse and insert ETF holdings data (shares for each of the 14 ETFs)
- **Step 9.8**: Run the full import, log how many rows were inserted per table
- **Step 9.9**: Update the API to return paginated results (don't send all 700 rows at once)

**QA**: Run the import. API returns real data. Screener page shows real preferred stocks. Pagination works.

---

## Milestone 10: Real Screener Table

Replace the basic HTML table with a proper data grid.

- **Step 10.1**: Install AG Grid Community in the frontend
- **Step 10.2**: Replace the HTML table on the Screener page with AG Grid showing 5 columns: Symbol, Last Price, Change%, Coupon, Sector
- **Step 10.3**: Add 10 more columns: Par, Annual Amount, Security Type, Exchange, Frequency, Is Cumulative, Call Date, Maturity Date, Seniority, Company Name
- **Step 10.4**: Add column grouping headers (Price group, Fundamentals group, ID group)
- **Step 10.5**: Enable AG Grid built-in filtering (text filter, number filter)
- **Step 10.6**: Enable AG Grid built-in sorting
- **Step 10.7**: Add server-side filtering -- pass filter params to the API, filter in SQL
- **Step 10.8**: Add column visibility toggle panel -- user can show/hide columns
- **Step 10.9**: Add 5 preset column views (Overview, Yield, Dividend, ETF Exposure, Fundamentals)
- **Step 10.10**: Add saved screener functionality -- save/load screener configuration (filters, columns, sort) per user

**QA**: Screener shows ~700 stocks in a fast grid. Sort, filter, hide columns. Preset views switch columns. Save/load screener configs. Feels responsive.

---

## Milestone 11: First Calculation -- Current Yield

The first financial calculation. Backend computes CY, frontend displays it.

- **Step 11.1**: Create `backend/calculations/current_yield.py` with the CY FIXED formula: `Annual Amount / Last Price`
- **Step 11.2**: Write a unit test: given ABRpD (annual_amount=1.5938, last_price=17.45), CY should be ~9.13%
- **Step 11.3**: Create a batch calculation function that computes CY for all securities and stores in `calculated_metrics`
- **Step 11.4**: Create an API endpoint `POST /api/calculations/run` that triggers the batch calculation
- **Step 11.5**: Add CY column to the screener grid, populated from `calculated_metrics`
- **Step 11.6**: Add the CY DIV formula: `(Dividend * Frequency) / Last Price`
- **Step 11.7**: Add the CY selection logic: use CY FIXED for fixed-rate, CY DIV for floating with declared dividend
- **Step 11.8**: Write tests for CY DIV and the selection logic
- **Step 11.9**: Verify CY values match your CSV data for 5-10 securities

**QA**: Screener shows CY column. Values match your existing CSV data. Tests pass.

---

## Milestone 12: Accumulated Dividend and Stripped Price

Two linked calculations that build on each other.

- **Step 12.1**: Create `backend/calculations/accumulated_dividend.py` -- compute days since last payment, days in period, accrued amount
- **Step 12.2**: Handle the edge case: no accrual between ex-date and payment date
- **Step 12.3**: Write unit tests with known values from your CSV
- **Step 12.4**: Create `backend/calculations/stripped_price.py` -- `Last Price - Accumulated Dividend`
- **Step 12.5**: Create Par Stripped % -- `Last Stripped / Par`
- **Step 12.6**: Add CY Stripped formula -- `(Annual Amount - Accumulated Dividend) / Last Stripped`
- **Step 12.7**: Add all three new columns to the screener
- **Step 12.8**: Verify values match CSV for 5-10 securities

**QA**: Screener shows Accumulated Dividend, Last Stripped, Par Stripped %, CY Stripped. Values match CSV.

---

## Milestone 13: Yield to Call and Yield to Maturity

The most complex calculations. We split into sub-steps.

- **Step 13.1**: Create `backend/calculations/dividends_until_date.py` -- generate the list of future dividend payment dates and amounts between now and a target date
- **Step 13.2**: Test the dividend date generator with a quarterly stock (known dates)
- **Step 13.3**: Create YTC Simple: `((Par - Last + DivUntilCall) / YearsUntilCall) / Last`
- **Step 13.4**: Test YTC Simple against CSV values
- **Step 13.5**: Create the XIRR solver using scipy.optimize.brentq -- compute NPV of cash flows, find rate where NPV=0
- **Step 13.6**: Create YTC XIRR -- build cash flow series (purchase, dividends, redemption at par), solve
- **Step 13.7**: Test YTC XIRR against CSV values
- **Step 13.8**: Create YTC30 -- same as YTC but assumes redemption 30 days from today when call date has passed or is absent
- **Step 13.9**: Create YTM Simple and YTM XIRR (same pattern as YTC but using maturity date)
- **Step 13.10**: Add DividendsUntilCall, YearsUntilCall, DividendsUntilMaturity, YearsUntilMaturity
- **Step 13.11**: Add all YTC/YTM columns to the screener
- **Step 13.12**: Verify against CSV for 5-10 securities across different types (callable, non-callable, has maturity, perpetual)

**QA**: All yield columns appear in screener. Spot-check values against your CSV for multiple stocks.

---

## Milestone 14: Floating Rate Logic

Handle securities that have variable coupon rates tied to benchmarks.

- **Step 14.1**: Create `backend/calculations/floating_rate.py` -- compute effective rate: `clamp(benchmark + spread + ARRC, min, max)`
- **Step 14.2**: Seed the `benchmark_rates` table with current SOFR rate (manually, from FRED data)
- **Step 14.3**: Test effective rate calculation for a known floating-rate stock (e.g., ABRpF with SOFR3M benchmark)
- **Step 14.4**: Create Current Annual Amount for floaters: `Effective Rate * Par`
- **Step 14.5**: Update CY calculation to use CY FLOAT: `(Benchmark + Spread) * Par / Last Price` when applicable
- **Step 14.6**: Handle pro rata dividend calculation with actual/360 day count for SOFR-linked floaters
- **Step 14.7**: Update future dividend projections (for YTC/YTM) to use current indicated annual dividend for floaters
- **Step 14.8**: Verify CY FLOAT and updated YTC/YTM for floating-rate securities match CSV
- **Step 14.x (refinement)**: Add optional `rate_reset_schedule` support for Special tiered-reset symbols (e.g., AQNB), with safe fallback to `floating_rate_params` when no schedule rows exist

**QA**: Floating rate stocks now show correct CY, YTC, YTM. Check ABRpF and other known floaters.

---

## Milestone 15: YTW and Full Yield Suite

Complete the yield calculation engine.

- **Step 15.1**: Create YT30 calculation (redemption assumed 30 days from today)
- **Step 15.2**: Create Dividend Until 30 Days
- **Step 15.3**: Create YTW: `min(YTC, YTM, YT30, CY)` ignoring nulls
- **Step 15.4**: Run full batch calculation for all ~700 securities
- **Step 15.5**: Compare calculated values vs CSV for 20+ securities across all security types
- **Step 15.6**: Fix any discrepancies found
- **Step 15.7**: Add all remaining yield columns to screener (YT30, DivUntil30, YTW)
- **Step 15.8**: Create a summary report: how many securities have each yield type populated, any nulls

**QA**: Full yield suite works. Random-sample 20 stocks, compare every yield column to your CSV.

---

## Milestone 16: FRED API -- Live Benchmark Rates

Replace manual benchmark data with live data from the Federal Reserve.

- **Step 16.1**: Register for FRED API key (free)
- **Step 16.2**: Create `backend/services/fred_service.py` -- fetch SOFR rate from FRED
- **Step 16.3**: Test: call the service, print the current SOFR rate
- **Step 16.4**: Add Treasury rate fetching (10Y, 5Y, etc.)
- **Step 16.5**: Create a scheduled job that fetches rates daily and stores in `benchmark_rates`
- **Step 16.6**: After rate fetch, trigger recalculation of all floating-rate securities

**QA**: Run the job. Check `benchmark_rates` table has today's rate. Floating stock yields updated.

---

## Milestone 17: FMP API -- Live Price Data

Replace static CSV prices with near-real-time data from Financial Modeling Prep (FMP, financialmodelingprep.com).

- **Step 17.1**: Sign up for FMP, get API key (~$149/mo Ultimate plan)
- **Step 17.2**: Create `backend/services/fmp_service.py` -- fetch last price for one symbol
- **Step 17.3**: Test: fetch price for ABRpD, print it
- **Step 17.4**: Fetch prices for all ~700 symbols in batches (respect rate limits)
- **Step 17.5**: Store fetched prices in the `prices` table
- **Step 17.6**: After price update, trigger yield recalculations
- **Step 17.7**: Add Redis caching -- cache prices with 60-second TTL
- **Step 17.8**: Create a scheduled job that fetches prices every 5 minutes during market hours

**QA**: Screener shows live-ish prices. Refresh after 5 min, see prices change. Yields recalculate.

---

## Milestone 18: Technical Indicators

Calculate RSI, VWAP, 52W range from price history.

- **Step 18.1**: Fetch 52-week price history from FMP API for all symbols (one-time backfill)
- **Step 18.2**: Create RSI-14 calculation from price history
- **Step 18.3**: Create VWAP-30 calculation
- **Step 18.4**: Create 52W HL% calculation: `(Last - 52W Low) / (52W High - 52W Low)`
- **Step 18.5**: Spread = Ask - Bid (from live price data)
- **Step 18.6**: Add all four columns to the screener
- **Step 18.7**: Verify against CSV values

**QA**: Screener shows RSI, VWAP 30, 52W HL%, Spread columns with reasonable values.

---

## Milestone 19: Dividend Data Pipeline

Fetch and maintain dividend information automatically.

- **Step 19.1**: Fetch dividend history from FMP API for all symbols
- **Step 19.2**: Store in `dividends` table (ex_date, declared_date, payment_date, amount)
- **Step 19.3**: Create scheduled job to check for new dividend declarations daily
- **Step 19.4**: Update the screener: Ex-Dividend, Days to Ex-Dividend, Dividend columns from live data
- **Step 19.5**: Add Distribution Dates and Frequency columns
- **Step 19.6**: Recalculate accumulated dividends using live dividend data

**QA**: Dividend columns populate. Ex-Dividend dates match reality. Days to Ex-Dividend counts down.

---

## Milestone 20: Screener Column Completion

Add all remaining columns to match the full CSV specification.

- **Step 20.1**: Add Classification columns (Sector, SIC, GICS Industry, Rate Type from `Sentian/rate_type.csv`)
- **Step 20.2**: Add Fundamentals columns (Par, Coupon, Tax Deductible, Seniority, IPO, Years Since IPO, Security Type, Rate Type, FI Type, Issue, Market Cap, Exchange)
- **Step 20.3**: Add Float columns (Benchmark, Benchmark Rate, Fixed Rate, Min/Max Rate, ARRC, Pro Rata)
- **Step 20.4**: Add Ratings columns (S&P, Moody's, Fitch with dates and outlook) -- initially empty, manual entry
- **Step 20.5**: Add Earnings columns (EPS, Estimated, Surprise, Next Report Date)
- **Step 20.6**: Add ETF Holdings columns for all 14 ETFs (shares held)
- **Step 20.7**: Add ETF % of Issue columns
- **Step 20.8**: Add ETF Market Value columns
- **Step 20.9**: Add ETF 10-Day Delta columns (as mini bar charts in cells)
- **Step 20.10**: Add ETF % Volume column
- **Step 20.11**: Organize all columns into collapsible groups matching the CSV structure

**QA**: Screener now has all 150+ columns. Toggle groups on/off. Scroll horizontally through all data.

---

## Milestone 21: ETF Holdings via Official Website Scrapers

Scrape daily ETF holdings directly from each fund provider's official website. No API key required.
Holdings are matched to our `securities` table via CUSIP; unmatched holdings are stored with raw
fields so they can still be displayed. The iShares scraper (PFF) is complete and live.

### 21A: PFF — iShares/BlackRock ✅ COMPLETE

- **Step 21A.1**: Discover iShares internal JSON endpoint (provides CUSIP + ISIN per holding)
- **Step 21A.2**: Create `backend/services/ishares_service.py` (JSON primary, CSV fallback)
- **Step 21A.3**: Normalize CUSIPs in `securities` table: pad 8-digit to 9-digit with leading zeros
- **Step 21A.4**: Schema migration: nullable `security_id`, add `raw_ticker/name/cusip`, partial unique indexes
- **Step 21A.5**: Update fetch job to route PFF through iShares scraper; store `source="ishares"`
- **Step 21A.6**: Update ETF Holdings page router: outerjoin Security, COALESCE for unmatched rows

**QA**: Run `scripts/test_ishares_store_pff.py`. Verify 459 holdings (431 matched, 28 unmatched). ETF Holdings page shows all rows with source = "ishares".

### 21B: PGX, PGF, VRP — Invesco ✅ COMPLETE

Invesco's direct download URL is protected by Cloudflare. Holdings are fetched via **Playwright**
(headless Chromium) by navigating the holdings page, dismissing the country/audience splash modal,
and clicking "Export data" to capture a CSV download. Uses `sync_playwright` wrapped in
`asyncio.to_thread()` to avoid the Windows `SelectorEventLoop` subprocess limitation under uvicorn.
The CSV has columns `Ticker | Company | Share/ Par | % TNA | CUSIP | Market value`
with a `# as of YYYY-MM-DD` comment at the bottom (daily data, 100% CUSIP coverage for all three ETFs).

- **Step 21B.1**: ✅ Probe Invesco via Playwright — confirmed CSV format, 100% CUSIP, daily as-of date (`scripts/_probe_invesco_all.py`)
- **Step 21B.2**: ✅ Create `backend/services/invesco_service.py` — sync Playwright download in thread, CSV parser, `InvescoHolding` dataclass, browser storage-state caching
- **Step 21B.3**: ✅ Update `fetch_etf_holdings.py` — define `INVESCO_ETF_SYMBOLS`, make `_fetch_holdings_for_etf` async, route PGX/PGF/VRP through `fetch_invesco_holdings`
- **Step 21B.4**: ✅ Test + store: PGX 262 rows (95% match), PGF 100 rows (97% match), VRP 178 rows (25% match — expected, VRP holds bond-CUSIPs outside our preferred-stock DB)

### 21C: FPE — First Trust

- **Step 21C.1**: Investigate ftportfolios.com for AJAX/JSON endpoint or HTML parsing approach
- **Step 21C.2**: Create `backend/services/first_trust_service.py`
- **Step 21C.3**: Register FPE, test, verify match rate

### 21D: PSK — SSGA/SPDR

- **Step 21D.1**: Investigate ssga.com for programmatic download URL
- **Step 21D.2**: Create `backend/services/ssga_service.py`
- **Step 21D.3**: Register PSK, test, verify match rate

**QA (full)**: All 6 priority ETFs (PFF, PGX, FPE, PGF, VRP, PSK) store holdings daily at 6 AM ET. ETF Holdings page shows data for each. Unmatched rows display with raw ticker/name.

---

## Milestone 22: ETF Holdings Page ✅ MOSTLY COMPLETE

The dedicated page for exploring ETF composition.

- **Step 22.1**: ✅ ETF Holdings page layout — dropdown to select one of 14 ETFs
- **Step 22.2**: ✅ Holdings table: Symbol, Company, Sector, Shares, Weight %, Market Value, Last Price, CY
- **Step 22.3**: ✅ Date selector for historical snapshots
- **Step 22.4**: ✅ Unmatched holdings shown with raw ticker/name (`matched` flag in API response)
- **Step 22.5**: Add delta highlighting (once ≥2 snapshots exist: green = increase, red = decrease)
- **Step 22.6**: Add date-range comparison (pick two dates, see what changed)

**QA**: Select PFF from dropdown. See all 459 holdings with matched/unmatched distinction. Switch dates when multiple available.

---

## Milestone 23: Homepage Dashboard

Build the Finviz-inspired landing page with benchmark charts, breadth indicators, top movers, upcoming events, economic calendar, and news.

- **Step 23.1**: Create Row 1: PFF, SPY, TLT benchmark chart cards with sparklines (30-day price history from FMP API via `GET /api/stocks/{symbol}`)
- **Step 23.2**: Create Row 2: Market breadth indicators -- 4 horizontal stacked bars (Advance/Decline, New Highs/Lows, Above/Below SMA20, Above/Below SMA200) via `GET /api/securities/breadth`
- **Step 23.3**: Create Row 3: "Top Gainers" widget (top 10 by daily change%)
- **Step 23.4**: Create Row 3: "Top Losers" widget (top 10)
- **Step 23.5**: Create Row 3: "Unusual Volume" widget (top 10, volume > 3x average)
- **Step 23.6**: Create Row 4: "Nearest Ex-Dividend" widget (next 10 upcoming ex-dates)
- **Step 23.7**: Create Row 4: "Nearest Earnings" widget (next 10 parent company earnings dates)
- **Step 23.8**: Create Row 5: Economic Calendar card (upcoming FOMC, CPI, jobs data via `GET /api/economic-calendar`)
- **Step 23.9**: Create Row 5: Benchmark Rates card (SOFR, SOFR3M, T5Y, T10Y, PRIME from `GET /api/benchmarks`)
- **Step 23.10**: Create Row 6: Latest News section (10 headlines from `GET /api/news?limit=10`)
- **Step 23.11**: Style everything -- polished cards, colors, spacing, dark theme

**QA**: Homepage shows PFF/SPY/TLT charts, breadth bars, 3 mover widgets (10 items each), upcoming events, economic calendar, benchmark rates, and news. All data loads.

---

## Milestone 24: News Page ✅ COMPLETE (9 steps + enhancements)

Tabbed news page with 5 publisher-based sections (All News, SeekingAlpha, Press Releases, Market Analysis, YouTube). FMP stock news filtered by `site`; stored in `news_articles`; served from DB. Scheduler: fetch every 5 min (7d/week), scout publishers 3×/day (09:00, 13:00, 17:00 ET weekdays).

- **Step 24.1**: ✅ Create `news_classifier.py` — `PUBLISHER_SECTION_MAP` + `classify_publisher(site)` → section slugs
- **Step 24.2**: ✅ `NewsArticle` model: `publisher_section`, `summary`; `NewsPublisherDiscovery` model + migration
- **Step 24.3**: ✅ `fetch_news.py` — fetch FMP for all DB `common_stock_symbol`s, upsert into `news_articles` (batched by 50 symbols per request to avoid long URLs; 300 articles per run)
- **Step 24.4**: ✅ `scout_news_publishers.py` — tally publishers, upsert `news_publisher_discoveries`, log unclassified sites
- **Step 24.5**: ✅ Scheduler: `fetch_news` every 5 min, `scout_news_publishers` 09:00/13:00/17:00 ET weekdays
- **Step 24.6**: ✅ `GET /api/news` — paginated, `section`, `symbol`; response includes `related_securities` (PFD/ETD/CONV from `securities` via `common_stock_symbol`); Cache-Control 60s
- **Step 24.7**: ✅ Wire news router; remove live FMP from dashboard
- **Step 24.8**: ✅ News page: homepage-style section cards (2×2 grid + All News at bottom); article rows show title, source, time, PFD/ETD/CONV chips (no summary text); symbol filter; full-section view with pagination
- **Step 24.9**: ✅ Homepage Latest News uses same `GET /api/news?limit=10` from DB

**Post-24**: FMP singular `symbol` → `tagged_symbols`; symbol filter uses `.contains()`; admin **News Publisher Audit** (`GET /api/admin/news-publisher-audit`) and **News Fetch** (`POST /api/admin/news/fetch` + result panel: symbols_queried, fetched, new, updated, skipped, errors). Fetch job logs new vs updated; WARNING when FMP returns 0; FMP service hints DNS/network on gaierror.

**QA**: News page shows section cards and articles with ticker chips. Homepage shows latest. Admin: view publisher audit table; run news fetch, see result.

---

## Milestone 25: Calendar Page

- **Step 25.1**: Create Calendar page with Dividend Calendar and Earnings Calendar tabs
- **Step 25.2**: Create Dividend Calendar tab -- chronological list grouped by week, showing ex-dates, amounts, CY, frequency
- **Step 25.3**: Add month navigation (previous/next month arrows)
- **Step 25.4**: Add color signals: today/tomorrow = highlighted, past events = muted, upcoming = normal
- **Step 25.5**: Click a date to see all ex-dividend events. Yellow highlight for events within 5 days.
- **Step 25.6**: Create Earnings Calendar tab -- timeline of parent company earnings dates with EPS estimates
- **Step 25.7**: Fetch earnings dates from FMP API

**QA**: Dividend Calendar shows upcoming ex-dates in a weekly timeline. Earnings tab shows parent company dates. Navigate months. Color coding works.

---

## Milestone 26: Maps Page (Heatmap)

D3.js treemap of parent companies (common stocks) grouped by GICS Industry.

- **Step 26.1**: Install D3.js in the frontend
- **Step 26.2**: Create `GET /api/maps/common-stocks` backend endpoint (aggregate preferred data per parent company, fetch common stock price/market cap from FMP API)
- **Step 26.3**: Create treemap with test data (5 rectangles with labels)
- **Step 26.4**: Feed real data: one tile per unique common stock, grouped by GICS Industry
- **Step 26.5**: Color tiles by common stock daily change% (deep red -3% → gray 0% → deep green +3%)
- **Step 26.6**: Add tooltip on hover (common stock symbol, company name, price, change%, preferred count, avg preferred CY, avg preferred YTW)
- **Step 26.7**: Add color toggle: change% vs. average preferred CY
- **Step 26.8**: Add size toggle: market cap vs. preferred issue count
- **Step 26.9**: Make tiles clickable (navigate to `/stock/{common_stock_symbol}`)

**QA**: Maps page shows a colorful treemap grouped by GICS industry. Tiles represent parent companies. Hover shows tooltips. Color/size toggles work. Click navigates to common stock page.

---

## Milestone 27: Groups Page

- **Step 27.1**: Create Groups page layout -- dropdown to select grouping dimension
- **Step 27.2**: Group by Sector: show count, avg CY, avg YTW, total market cap per sector
- **Step 27.3**: Group by Security Type (Traditional Preferred, ETD, Baby Bond)
- **Step 27.4**: Group by Seniority (Senior, Subordinated, Junior Subordinated)
- **Step 27.5**: Group by Credit Rating bucket (AAA-AA, A, BBB, BB, B, below B, unrated)
- **Step 27.6**: Group by Benchmark Type (Fixed, SOFR, Treasury, etc.)
- **Step 27.7**: Group by Exchange (NYSE, NASDAQ)
- **Step 27.8**: Click a group row to see all securities in that group (link to filtered screener)

**QA**: Select each grouping dimension. Numbers look reasonable. Click a group, screener filters correctly.

---

## Milestone 28: Yield Calculator Tool

- **Step 28.1**: Create Yield Calculator page with input form: purchase price, par, coupon, frequency, call date, maturity date
- **Step 28.2**: Wire up CY calculation -- as user types, CY updates live
- **Step 28.3**: Add YTC Simple and YTM Simple live calculation
- **Step 28.4**: Add XIRR-based YTC and YTM
- **Step 28.5**: Add floating rate inputs (benchmark, spread, ARRC, floor, cap)
- **Step 28.6**: Show a cash flow table -- all projected dividends and redemption
- **Step 28.7**: Add "Load from Symbol" button -- auto-fill all fields from a selected security
- **Step 28.8**: Add YTW display

**QA**: Enter values manually, see yields calculate. Load a real stock, compare yields to screener. Cash flows make sense.

---

## Milestone 29: Security Detail Page

Full profile page for a single preferred stock or baby bond.

- **Step 29.1**: Create `/security/{symbol}` page with hero section (symbol, name, price, change, badges)
- **Step 29.2**: Add TradingView Lightweight Charts price chart with time range buttons (1D to All)
- **Step 29.3**: Add Key Stats grid and Yield Breakdown card (all yield variants with active/selected indicators)
- **Step 29.4**: Add Dividend section (accumulated dividend, next expected ex-date, history table)
- **Step 29.5**: Add Floating Rate section (only shown for floaters: benchmark, spread, ARRC, effective rate)
- **Step 29.6**: Add Credit Ratings card (S&P, Moody's, Fitch with outlook and dates)
- **Step 29.7**: Add Technical Indicators card (RSI, 52W HL%, VWAP 30, Spread)
- **Step 29.8**: Add ETF Exposure table (ETFs holding this security, with shares, weight, market value, deltas)
- **Step 29.9**: Add Related Securities section (other preferreds from same parent company)
- **Step 29.10**: Add News section and SEC Filings section (inline previews with links to full pages)
- **Step 29.11**: Create `comments` and `comment_votes` database tables
- **Step 29.12**: Create comment API endpoints (list, create, vote, delete)
- **Step 29.13**: Add Comments section to Security Detail page (threaded, votable, sorted by newest/top)
- **Step 29.14**: Add comment moderation (users delete own, admins delete any)

**QA**: Click any symbol anywhere in the app. See a full profile with chart, stats, yields, dividends, ratings, ETF holdings, related securities, and a working comments section.

---

## Milestone 30: Common Stock Page

Parent company page.

- **Step 30.1**: Create `/stock/{symbol}` page with hero section (common stock symbol, name, price, change)
- **Step 30.2**: Add Lightweight Charts price chart (same as security detail)
- **Step 30.3**: Add Fundamentals grid (market cap, P/E, EPS, dividend yield, revenue, net income, shares outstanding, 52W range)
- **Step 30.4**: Create `GET /api/stocks/{symbol}` backend endpoint (proxy FMP API for common stock data)
- **Step 30.5**: Add Preferred Issues table (list all preferreds sharing this common stock)
- **Step 30.6**: Add `common_stock` query param to `GET /api/securities` for filtering by parent company

**QA**: Navigate to a common stock page from a security or the maps treemap. See chart, fundamentals, and preferred issues list.

---

## Milestone 31: User Authentication

- **Step 31.1**: Install NextAuth.js in the frontend
- **Step 31.2**: Create registration page (email + password)
- **Step 31.3**: Create login page
- **Step 31.4**: Create user table in DB with hashed passwords (bcrypt)
- **Step 31.5**: Issue JWT tokens on login, validate in FastAPI
- **Step 31.6**: Add "Login / Register" buttons to the header (replace with username when logged in)
- **Step 31.7**: Protect certain API routes (require auth)
- **Step 31.8**: Add logout functionality

**QA**: Register a new account. Log in. See your name in header. Log out. Protected pages redirect to login.

---

## Milestone 32: Portfolio Feature

- **Step 32.1**: Create "My Portfolios" page -- list user's portfolios
- **Step 32.2**: Add "Create Portfolio" form (just a name)
- **Step 32.3**: Inside a portfolio, add "Add Position" form (symbol search, shares, cost basis)
- **Step 32.4**: Display positions in a table (symbol, shares, cost basis, current price, P&L)
- **Step 32.5**: Calculate total portfolio value and unrealized P&L
- **Step 32.6**: Calculate weighted average yield for the portfolio
- **Step 32.7**: Show upcoming dividends for portfolio holdings
- **Step 32.8**: Add "Remove Position" and "Edit Position" functionality
- **Step 32.9**: Add "Delete Portfolio" with confirmation
- **Step 32.10**: Add CSV export of portfolio

**QA**: Create portfolio, add 3-4 stocks, see P&L, see upcoming dividends, export to CSV. Delete and confirm.

---

## Milestone 33: SEC Filings Page

- **Step 33.1**: Create `backend/routers/edgar.py` backed by `FMPService.fetch_sec_filings()` -- search issuer filings by symbol or CIK
- **Step 33.2**: Create SEC Filings page with a search box (search by symbol or company name)
- **Step 33.3**: Display filing results (filing type, date, description, link to SEC)
- **Step 33.4**: Filter by filing type (8-K, 10-K, 10-Q, S-3, etc.)
- **Step 33.5**: Link from Security Detail to the full SEC Filings page; screener symbol clicks continue to open `/security/{symbol}`

**QA**: Search for a company. See filings listed. Click a filing, opens SEC website. Filter by type works.

---

## Milestone 34: Admin Panel for Manual Data ✅ PARTIALLY COMPLETE (17 steps)

- **Step 34.1**: ✅ Create `/admin` route protected by `X-Admin-Key` header (`ADMIN_API_KEY` env var)
- **Step 34.2**: ✅ Credit Ratings entry form: select symbol, enter S&P/Moody's/Fitch rating + outlook + date
- **Step 34.3**: Bulk CSV upload for ratings
- **Step 34.4**: ✅ Security data correction form: edit any field on a security (20 fields + 3 booleans)
- **Step 34.5**: New security entry form: add a newly issued preferred stock
- **Step 34.6**: Data quality dashboard: show which securities are missing ratings, dividends, etc.
- **Step 34.7**: ✅ **ETF Holdings control panel** — `GET /api/admin/etf-holdings/status`, `POST /api/admin/etf-holdings/fetch`; per-ETF status table; "Fetch Now" / "Fetch All Now"; frontend polls every 4 s while running
- **Step 34.8**: ✅ **Startup auto-fetch** — on backend start, if any scraper ETF missing expected date, trigger ETF holdings fetch (5 s delay; skips weekends)
- **Step 34.9**: ✅ **News Publisher Audit** — `GET /api/admin/news-publisher-audit` returns all `news_publisher_discoveries` rows; admin section shows table (site, first_seen, last_seen, article_count, is_classified, example_headline)
- **Step 34.10**: ✅ **News Fetch** — `POST /api/admin/news/fetch` runs `fetch_and_store_news()` once (blocks until done; 409 if already running). Admin section: "Run News Fetch" button + result panel (symbols_queried, articles_fetched, new, updated, skipped, errors list)
- **Step 34.11**: ✅ **Prices Fetch** — `POST /api/admin/prices/fetch` triggers `fetch_and_store_prices_for_universe()`; upserts latest quotes into `prices`, triggers CY recalculation. Result panel shows all counts.
- **Step 34.12**: ✅ **Dividends Fetch** — `POST /api/admin/dividends/fetch` triggers `fetch_and_store_dividends_daily()`; upserts recent dividend history, triggers CY recalculation for changed symbols.
- **Step 34.13**: ✅ **Dividends Backfill** — `POST /api/admin/dividends/backfill` triggers `backfill_dividend_history()` (full FMP history for all symbols).
- **Step 34.14**: ✅ **Price History Backfill** — `POST /api/admin/price-history/backfill` triggers `backfill_price_history_52w()` with optional `from_date`/`to_date` inputs.
- **Step 34.15**: ✅ **Benchmark Rates Fetch** — `POST /api/admin/benchmarks/fetch` triggers `fetch_and_store_benchmark_rates()` (SOFR, T5Y, T10Y from FRED), triggers CY recalculation for all floaters.
- **Step 34.16**: ✅ **News Publisher Scout** — `POST /api/admin/news/scout` triggers `scout_news_publishers()` once.
- **Step 34.17**: ✅ **CY Calculations** — `POST /api/admin/calculations/run` triggers `run_cy_batch()` for all or specified symbols (comma/space-separated input).

**QA**: Admin: credit ratings, security edit, ETF status/fetch, news publisher audit table, run news fetch and see result. All job-runner sections: click run button, see live result panel with counts.

---

## Milestone 35: Redis Caching Layer

- **Step 35.1**: Add Redis service to `docker-compose.yml`
- **Step 35.2**: Install redis-py in the backend
- **Step 35.3**: Cache the full screener query result in Redis (TTL = 60 seconds)
- **Step 35.4**: Cache individual security lookups
- **Step 35.5**: Invalidate cache when prices or calculations update
- **Step 35.6**: Measure response time before and after caching

**QA**: First screener load might be slow. Second load should be noticeably faster. Check response times.

---

## Milestone 36: Stripe Subscriptions

- **Step 36.1**: Create Stripe account, get test API keys
- **Step 36.2**: Define tiers: Free (basic screener, 5 columns), Basic $9.99/mo (full screener), Pro $29.99/mo (portfolio + alerts)
- **Step 36.3**: Create Stripe Products and Prices in Stripe dashboard
- **Step 36.4**: Create pricing page in frontend
- **Step 36.5**: Create checkout flow (redirect to Stripe Checkout)
- **Step 36.6**: Handle Stripe webhooks (subscription created, cancelled, payment failed)
- **Step 36.7**: Gate features based on subscription tier
- **Step 36.8**: Test with Stripe test credit cards

**QA**: See pricing page. Click subscribe. Complete test checkout. Features unlock. Cancel subscription. Features lock.

---

## Milestone 37: Performance and Polish

- **Step 37.1**: Add loading skeletons to all pages (show grey boxes while data loads)
- **Step 37.2**: Add error boundaries and error pages (404, 500)
- **Step 37.3**: Optimize screener query (add database indexes on frequently filtered columns)
- **Step 37.4**: Mobile responsive header (hamburger menu)
- **Step 37.5**: Mobile responsive screener (horizontal scroll, key columns pinned)
- **Step 37.6**: Add SEO meta tags to all pages
- **Step 37.7**: Add sitemap.xml generation
- **Step 37.8**: Add Sentry error monitoring
- **Step 37.9**: Final visual polish pass -- consistent spacing, colors, typography

**QA**: Test on mobile (or browser dev tools). All pages look good. No console errors. Loading states work.

---

## Milestone 38: Production Deployment

- **Step 38.1**: Create production Docker images (multi-stage builds)
- **Step 38.2**: Set up production PostgreSQL (managed database on DigitalOcean or AWS RDS)
- **Step 38.3**: Set up production Redis
- **Step 38.4**: Deploy backend to cloud (DigitalOcean App Platform or AWS ECS)
- **Step 38.5**: Deploy frontend to Vercel (free tier, built for Next.js)
- **Step 38.6**: Set up Cloudflare DNS and CDN
- **Step 38.7**: Set up SSL certificates
- **Step 38.8**: Configure environment variables for production
- **Step 38.9**: Run smoke tests on production
- **Step 38.10**: Set up automated backups for the database

**QA**: Visit your real domain. Everything works. HTTPS is active. Data loads. Sign up and log in.

---

## Total Step Count


| Milestone             | Steps          | What You Get                                     |
| --------------------- | -------------- | ------------------------------------------------ |
| M0: Reference Docs    | 7              | Context files for all agents                     |
| M1: Dev Environment   | 5              | Tools installed                                  |
| M2: Hello Frontend    | 4              | Next.js running in browser                       |
| M3: App Shell         | 7              | Navigation + all page routes                     |
| M4: Hello Backend     | 4              | FastAPI running                                  |
| M5: Connect           | 5              | Frontend talks to backend                        |
| M6: Database          | 8              | PostgreSQL + first table + test data             |
| M7: Display Data      | 5              | Real data visible in browser                     |
| M8: Full Schema       | 11             | All database tables                              |
| M9: CSV Import        | 9              | All 700 securities loaded                        |
| M10: AG Grid          | 10             | Professional screener table                      |
| M11: CY Calc          | 9              | First yield calculation                          |
| M12: Accum/Stripped   | 8              | Stripped prices + accrued div                    |
| M13: YTC/YTM          | 12             | Most complex yield calcs                         |
| M14: Float Logic      | 8              | Floating rate support                            |
| M15: YTW Suite        | 8              | Complete yield engine                            |
| M16: FRED API         | 6              | Live benchmark rates                             |
| M17: FMP API          | 8              | Live stock prices                                |
| M18: Technicals       | 7              | RSI, VWAP, etc.                                  |
| M19: Dividends        | 6              | Live dividend data                               |
| M20: All Columns      | 11             | Full 150+ column screener                        |
| M21: ETF Holdings API | 8              | Automated ETF data via FMP                       |
| M22: ETF Page         | 6              | ETF Holdings page                                |
| M23: Homepage         | 11             | Dashboard with widgets                           |
| M24: News             | 9              | News page + sections + audit + fetch             |
| M25: Calendar         | 7              | Dividend + earnings calendar                     |
| M26: Maps             | 9              | Treemap heatmap                                  |
| M27: Groups           | 8              | Group statistics page                            |
| M28: Yield Calc       | 8              | Interactive calculator                           |
| M29: Security Detail  | 14             | Full security profile page                       |
| M30: Common Stock     | 6              | Parent company page                              |
| M31: Auth             | 8              | User login/register                              |
| M32: Portfolio        | 10             | Portfolio tracking                               |
| M33: SEC Filings      | 5              | SEC filings page                                 |
| M34: Admin            | 17             | Admin data entry + ETF + news audit + job runners |
| M35: Redis            | 6              | Caching layer                                    |
| M36: Stripe           | 8              | Paid subscriptions                               |
| M37: Polish           | 9              | Mobile, SEO, error handling                      |
| M38: Deploy           | 10             | Live on the internet                             |
| **TOTAL**             | **~312 steps** | **Complete product**                             |


