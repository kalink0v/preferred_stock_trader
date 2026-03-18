# Preferred Stock Trader

A full-stack web application for screening, analyzing, and tracking preferred stocks and baby bonds. Provides real-time pricing, yield calculations, SEC filing classification, news sentiment, ETF holdings data, and portfolio management behind a freemium billing model.

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.13, FastAPI, SQLAlchemy 2, APScheduler, Alembic |
| Frontend | Next.js 16, React 18, Tailwind CSS 4, AG Grid, D3, Lightweight Charts |
| Auth | NextAuth 4 (JWT) + backend JWT verification |
| Database | PostgreSQL 16, Redis 7 |
| Billing | Stripe Checkout + Customer Portal |
| Monitoring | Sentry (backend + frontend) |
| Infrastructure | Docker Compose, Nginx, Let's Encrypt |

## Project Status

**Beta** -- billing integration (Stripe) is complete, pre-deployment. Two tiers are active:

- **Free** -- screener, security detail, basic dashboard, news headlines
- **Pro** ($29.99/mo, 7-day trial) -- portfolios, ETF holdings, SEC filings, yield calculator, full news, earnings calendar

## Prerequisites

- Python 3.12+
- Node.js 20+
- Docker & Docker Compose
- Stripe CLI (for local webhook testing)

## Quick Start

### 1. Infrastructure (PostgreSQL + Redis)

```bash
docker compose up -d
```

### 2. Backend

```bash
cd backend
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env   # fill in required values (see docs/ENV_REFERENCE.md)
alembic upgrade head
uvicorn main:app --reload --port 8000
```

### 3. Frontend

```bash
cd frontend
npm install
cp .env.local.example .env.local   # fill in required values
npm run dev
```

The app is now running at **http://localhost:3000** (frontend) and **http://localhost:8000** (backend API).

### 4. Stripe Webhooks (local development)

```bash
stripe listen --forward-to localhost:8000/api/billing/webhook
```

Copy the webhook signing secret into your backend `.env` as `STRIPE_WEBHOOK_SECRET`.

## Documentation

| Document | Description |
|----------|-------------|
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Tech stack, folder structure, system diagrams, design decisions |
| [docs/API_REFERENCE.md](docs/API_REFERENCE.md) | All 92 endpoints with auth requirements, tiers, and parameters |
| [docs/DATA_DICTIONARY.md](docs/DATA_DICTIONARY.md) | All 20+ database models with column definitions |
| [docs/PAGES_GUIDE.md](docs/PAGES_GUIDE.md) | Every frontend page with route, tier, components, and endpoints |
| [docs/BILLING_AND_TIERS.md](docs/BILLING_AND_TIERS.md) | Stripe integration, tier hierarchy, access matrix, webhook flow |
| [docs/JOBS_AND_SERVICES.md](docs/JOBS_AND_SERVICES.md) | All 12 scheduled jobs and 19 services with schedules and dependencies |
| [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) | Docker Compose setup, production deploy, Nginx, HTTPS |
| [docs/ENV_REFERENCE.md](docs/ENV_REFERENCE.md) | Every environment variable for backend and frontend |
| [docs/FORMULAS.md](docs/FORMULAS.md) | Yield-to-call, yield-to-worst, current yield, and other financial formulas |

## Repository Layout

```
README.md
backend/
  main.py                  # FastAPI app with lifespan, middleware, routers
  config.py                # Pydantic Settings (env vars)
  database.py              # SQLAlchemy async engine + session factories
  auth.py                  # JWT verification, tier gating dependencies
  models/                  # SQLAlchemy ORM models
  routers/                 # 14 route modules (dashboard, auth, billing, ...)
  services/                # 19 service modules (FMP, FRED, Stripe, LLM, ...)
  jobs/                    # 12 scheduled jobs + scheduler.py
  calculations/            # Yield math (XIRR, YTC, YTW, YTM, ...)
  alembic/                 # Database migrations
  tests/                   # Pytest test suite
frontend/
  src/
    app/                   # Next.js App Router pages (19 routes)
    components/            # Shared components (Header, PaywallOverlay, ...)
    components/ui/         # Design-system primitives (Button, Card, Table, ...)
    lib/                   # Utility modules (billingClient, etc.)
    auth.ts                # NextAuth configuration
docs/                      # Project documentation
nginx/                     # Nginx config templates
ops/                       # Operational scripts
docker-compose.yml         # Local dev (PostgreSQL + Redis)
docker-compose.prod.yml    # Production (full stack + Nginx + Let's Encrypt)
```
