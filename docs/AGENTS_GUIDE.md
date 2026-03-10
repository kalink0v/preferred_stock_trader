# Agent Guide

> **Read this file first if you are a new agent joining the project.**
> It tells you which docs to read, how the code is organized, what conventions to follow,
> and how to verify your work. Following these instructions closely will prevent you from
> breaking existing functionality or contradicting design decisions.

---

## Step 1: Read the Reference Docs (in this order)

Before writing any code, read these files completely. They are the single source of truth.

| Order | File | What You Learn |
|-------|------|----------------|
| 1 | `docs/ARCHITECTURE.md` | What the project is, tech stack, folder structure, how the pieces connect, external APIs, environment variables, ports |
| 2 | `docs/PROGRESS.md` | Which milestones/steps are done, which are in progress, what to work on next |
| 3 | `docs/DATA_DICTIONARY.md` | Every database table and column: types, constraints, CSV mapping, relationships |
| 4 | `docs/FORMULAS.md` | Every financial calculation with exact formulas, edge cases, and worked examples |
| 5 | `docs/API_PLAN.md` | Every API endpoint: URL, method, auth level, request/response shapes, caching strategy |
| 6 | `docs/PAGES_SPEC.md` | Detailed page-level specs: layout, widgets, charts, tables, signals, behavior |
| 7 | This file | Coding style, testing strategy, how to verify your work |

If any two docs disagree, ask the project owner before proceeding. The usual priority is:
DATA_DICTIONARY.md > FORMULAS.md > API_PLAN.md > ARCHITECTURE.md (specifics override generals).

---

## Step 2: Understand the Project

**Preferred Stock Trader** is a financial webapp for US preferred stocks and baby bonds (~700 securities). Think of it as a specialized [finviz.com](https://finviz.com/) for preferred equities.

Key concepts you must understand:
- **Preferred stock**: A fixed-income equity security that pays a stated dividend. Has a par value (usually $25), a coupon rate, and may be callable or have a maturity date.
- **Baby bond**: Exchange-traded debt, similar to preferred stock but legally a bond. Always has a maturity date.
- **Current Yield (CY)**: Annual dividend / price. The most basic yield metric.
- **Yield to Call (YTC)**: Annualized return assuming the issuer calls the security on the call date.
- **Yield to Maturity (YTM)**: Annualized return assuming the security is held to maturity.
- **Yield to Worst (YTW)**: The minimum of all available yields — the most conservative estimate.
- **XIRR**: Internal rate of return using exact dates (more accurate than simple yield formulas).
- **Floating rate**: Some securities have coupons tied to a benchmark (SOFR, Treasury) plus a spread.
- **Rate type (`rate_type`)**: Canonical classification imported from `Sentian/rate_type.csv` with values `Fix`, `Float`, `Fix-Float`, `Fix-Reset`, `Special`. Use this for classification/filtering when `fi_type` is inconsistent.

If these are unfamiliar, read `docs/FORMULAS.md` thoroughly — it has worked examples with real data.

---

## Step 3: Coding Conventions

### Frontend (Next.js + TypeScript)

- **Language**: TypeScript in strict mode. No `any` types unless absolutely unavoidable (and add a comment explaining why).
- **Framework**: Next.js 16 with App Router. Pages live in `frontend/src/app/`.
- **Styling**: Tailwind CSS only. No CSS modules, no styled-components, no inline style objects.
- **Components**: Functional components only (no class components). Use React hooks.
- **State management**: React state + context for now. No Redux or Zustand unless the project owner requests it.
- **Data fetching**: Use the `apiClient` utility in `frontend/src/lib/apiClient.ts`. Do not use raw `fetch()` directly in components.
- **Linting**: Frontend linting uses ESLint 9 flat config in `frontend/eslint.config.mjs`. Run `npm run lint` from `frontend/` (it calls `eslint .`).
- **File naming**: `PascalCase` for components (`Header.tsx`), `camelCase` for utilities (`apiClient.ts`), `kebab-case` for route folders (`etf-holdings/`).

### Backend (Python + FastAPI)

- **Language**: Python 3.12+. Type hints on every function signature (parameters and return type).
- **Framework**: FastAPI with async endpoints. All database and HTTP operations use `async/await`.
- **ORM**: SQLAlchemy 2.0 async. Models in `backend/models/`. One file per table.
- **Validation**: Pydantic v2 models for all request bodies and response schemas. Define them alongside the router or in a shared schemas file.
- **Routers**: One file per feature in `backend/routers/`. Register each router in `backend/main.py` with the appropriate prefix.
- **Calculations**: Pure functions in `backend/calculations/`. Each file handles one calculation type. No database access inside calculation functions — pass data in as arguments.
- **Services**: External API integrations in `backend/services/`. One file per API provider.
- **Jobs**: Background scheduled tasks in `backend/jobs/`. One file per job. **Use `job_session_maker` from `database` (not `async_session_maker`)** so jobs do not share the web request connection pool.
- **File naming**: `snake_case` for everything (`current_yield.py`, `fmp_service.py`).

### Database

- **Table and column names**: `snake_case` (e.g., `calculated_metrics`, `annual_amount`).
- **Primary keys**: Integer auto-increment for all tables.
- **Timestamps**: `TIMESTAMPTZ` (with timezone), stored in UTC. Convert to local time only for display.
- **NULLs**: Use `NULL` for "not applicable" (e.g., no maturity date for perpetual preferred). Use `0` only when zero is a meaningful value.
- **Migrations**: Alembic. Never modify a migration after it has been applied. Create a new migration instead.

### API

- **URL prefix**: All endpoints under `/api/` (except `/health`).
- **Method conventions**: `GET` for reads, `POST` for creates and actions, `PUT` for updates, `DELETE` for deletes.
- **Pagination**: Use `page` (1-based) and `limit` (default 50, max 200). Return `total`, `page`, `limit`, `pages` in the response.
- **Errors**: Return `{"detail": "Human-readable message"}` with the appropriate HTTP status code.
- **Naming**: Kebab-case for URL paths (`/api/etf-holdings`), snake_case for query params and JSON keys (`min_cy`, `change_pct`).

### Git

- **Commit after each step**. If Step 7.3 is "Style the table with Tailwind", commit when that step is complete.
- **Commit messages**: Descriptive, referencing the step. Example: `"M7.3: Style securities table with dark rows and hover effects"`.
- **Do not commit**: `.env` files, `node_modules/`, `__pycache__/`, `.venv/`, database files.

---

## Step 4: How to Run the Project

### Prerequisites

- Node.js 20 LTS
- Python 3.12+
- Docker Desktop (for PostgreSQL and Redis)

### Start Everything

```bash
# 1. Start databases
docker-compose up -d

# 2. Start backend
cd backend
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# 3. Start frontend (new terminal)
cd frontend
npm install
npm run dev
```

### Verify

- Frontend: http://localhost:3000
- Backend health: http://localhost:8000/health
- Backend Swagger docs: http://localhost:8000/docs
- Database: `docker exec -it <postgres-container> psql -U postgres -d pst_db`

---

## Step 5: How to Test Your Work

### Backend Unit Tests

Every calculation module must have tests in `backend/tests/`.

```bash
cd backend
python -m pytest tests/ -v
```

Test naming: `test_<module>_<scenario>`. Example:

```python
def test_current_yield_fixed_rate_abr_d():
    result = calculate_cy_fixed(annual_amount=1.5938, last_price=17.45)
    assert abs(result - 9.1335) < 0.01

def test_ytc_simple_no_call_date_returns_none():
    result = calculate_ytc_simple(par=25, last=17.45, divs=0, years=None)
    assert result is None
```

### Verifying Against CSV Data

The project includes CSV files with known-good values from the existing system:
- `Sentian/Screener/Screener_fullDB_filled_with_data_24.02.2026.csv`

When you implement a calculation, pick 5-10 securities from the CSV and verify your computed values match. Acceptable tolerance: 0.01 (for yields expressed as percentages).

### API Testing

Use the Swagger UI at `http://localhost:8000/docs` to test endpoints interactively. You can also use:

```bash
# Quick curl test
curl http://localhost:8000/health
curl http://localhost:8000/api/securities?limit=5
```

### Frontend Visual QA

After each frontend step, open the browser and verify:
1. The page renders without console errors
2. Data loads and displays correctly
3. Interactive elements work (sorting, filtering, clicking)
4. Dark/light theme still works
5. Navigation to other pages still works

---

## Step 6: Common Pitfalls

### Financial Calculations

- **NULL vs 0**: A `NULL` yield means the calculation cannot be performed (no call date, no maturity). A `0` yield means 0%. Never confuse them.
- **Perpetual preferreds have no maturity**: `ytm_simple = NULL`, `ytm_xirr = NULL`. Do not default to 0.
- **YTC30 semantics**: Treat YTC30 as a non-annualized 30-day raw return using an assumed redemption at par in 30 days.
- **Floating rate CY**: Use `(benchmark + spread) * par / price`, not the stated coupon.
- **Pro rata day count**: Some SOFR floaters use actual/360. Check `is_pro_rata` before calculating.
- **Between ex-date and payment date**: Accumulated dividend = 0. Don't accrue during this window.

### API Design

- **Do not break existing endpoints**. If you need to add fields to a response, add them — do not remove or rename existing fields.
- **Pagination is mandatory** for list endpoints returning more than 50 rows. Never return all 700 securities in one response without pagination.
- **Cache invalidation**: After writing to `prices`, `calculated_metrics`, or `benchmark_rates`, invalidate the relevant Redis cache keys.

### Database

- **Never modify an applied migration**. Always create a new one.
- **The CSV column "Is Tax Deductable" has a typo**. The database column is `is_tax_deductible` (correct spelling). The importer must handle this mapping.
- **ETF Delta columns in the CSV contain `[object Object]`**. These are not usable. Delta data must be recomputed from two daily snapshots.

### Frontend

- **AG Grid Community edition** — do not use Enterprise-only features (row grouping, server-side row model, etc.).
- **The Screener is the most performance-critical page**. 700 rows × 150+ columns. Use AG Grid's virtual scrolling; do not render all columns at once.
- **Dark theme is the default**. Test everything in dark mode first.

---

## Step 7: When You Are Done

After completing your assigned step(s):

1. **Run tests**: `python -m pytest tests/ -v` — all must pass
2. **Check the browser**: Verify visually that everything works
3. **Update PROGRESS.md**: Check the box `[x]` for the step you completed, update the summary table counts
4. **Commit**: `git add . && git commit -m "M<milestone>.<step>: <description>"`
5. **Leave notes**: If you discovered anything unexpected, add a comment in PROGRESS.md or tell the project owner

---

## Quick Reference: Key Files

| What You Need | Where to Find It |
|---------------|-----------------|
| Full project overview | `docs/ARCHITECTURE.md` |
| Database schema | `docs/DATA_DICTIONARY.md` |
| Yield formulas | `docs/FORMULAS.md` |
| API endpoint specs | `docs/API_PLAN.md` |
| Page-level feature specs | `docs/PAGES_SPEC.md` |
| Current progress | `docs/PROGRESS.md` |
| Source CSV data | `Sentian/Screener/Screener_fullDB_filled_with_data_24.02.2026.csv` |
| Backend entry point | `backend/main.py` |
| Frontend entry point | `frontend/src/app/layout.tsx` |
| DB connection config (two pools: web + jobs) | `backend/database.py` |
| Environment variables | `backend/.env` and `frontend/.env.local` |
| Docker services | `docker-compose.yml` |
