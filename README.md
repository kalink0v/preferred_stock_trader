# Preferred Stock Trader

A full-stack analytics platform for the US preferred stock and baby bond market: about 700 exchange-listed fixed-income securities that mainstream screeners cover poorly.

It brings pricing, every relevant yield measure, dividends, credit and call features, ETF ownership, news and SEC filings for each security into one place. It was designed and built end to end by [Kalin Kovachki](https://www.linkedin.com/in/kalin-kovachki/), a fixed-income trader.

<!-- Screenshots: add images to docs/images/ and uncomment.
![Screener](docs/images/screener.png)
![Security detail](docs/images/security-detail.png)
-->

## What it does

| Area | Features |
|---|---|
| **Screener** | 700 securities × 150+ columns in AG Grid, with preset views (Overview, Yield, Dividend, ETF Exposure, Fundamentals), filters and saved layouts |
| **Yield engine** | Current yield, yield to call, yield to maturity and yield to worst (simple and XIRR), stripped price, accumulated dividends, and fixed-to-floating and fixed-reset projections against SOFR and Treasury benchmarks |
| **Security pages** | Price chart, key statistics, all yield variants, dividend history, floating-rate terms, credit ratings, ETF exposure, related issues, news and SEC filings |
| **ETF holdings** | Daily snapshots of 14 preferred-stock ETFs (PFF, PGX, FPE, PGF and others), collected from fund-provider sites |
| **Market views** | Dashboard with benchmarks and market breadth, treemap heatmap by industry, group statistics by sector, rating and structure, and dividend and earnings calendars |
| **News and filings** | News and SEC filings filtered for preferred-stock relevance, using a keyword pre-filter followed by an LLM classifier |
| **Users** | Accounts, portfolios with income and P&L tracking, yield calculator and comments |

## Architecture

```
Next.js (App Router, TypeScript)  ──►  FastAPI (async Python)  ──►  PostgreSQL 16
  AG Grid · Lightweight Charts · D3          │                         (SQLAlchemy 2 + Alembic)
                                             ├──► Redis cache
                                             └──► APScheduler jobs: prices, dividends, benchmarks,
                                                  ETF holdings, news and SEC filing classification
External data: Financial Modeling Prep, FRED, SEC EDGAR, ETF provider websites, LLM API
```

- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2 (async), Alembic migrations, APScheduler, Redis, pytest
- **Frontend:** Next.js, TypeScript, Tailwind CSS, AG Grid, TradingView Lightweight Charts, D3.js, NextAuth
- **Infrastructure:** Docker Compose for PostgreSQL and Redis

More detail is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Every financial formula is in [docs/FORMULAS.md](docs/FORMULAS.md), and every database field is in [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md).

## Running locally

Prerequisites: Docker, Python 3.12+ and Node.js 20+.

```bash
# 1. Database and cache
docker compose up -d

# 2. Backend
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env        # then add your API keys
alembic upgrade head
uvicorn main:app --reload   # API docs at http://localhost:8000/docs

# 3. Frontend (in a second terminal)
cd frontend
npm install
npm run dev                 # http://localhost:3000
```

Live data needs API keys for Financial Modeling Prep and FRED. News classification also needs a key for an LLM provider.

## Tests

```bash
cd backend && pytest tests --ignore-glob='tests/TEST_*'
```

The suite covers the yield calculations, data services, routers and caching. Files named `TEST_*` are live checks that call external APIs.

## Status

The hosted version is currently offline. The code is shared as a portfolio project.
