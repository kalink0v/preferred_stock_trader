import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from logging.config import dictConfig

from dotenv import load_dotenv
load_dotenv()  # Load .env before any os.getenv() calls

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from jobs.scheduler import start_scheduler, stop_scheduler
from routers import (
    admin,
    auth,
    calculations,
    comments,
    dashboard,
    edgar,
    etf_holdings,
    groups,
    maps,
    news,
    portfolios,
    securities,
    yield_calc,
)


def configure_app_logging() -> None:
    """
    Ensure application loggers are visible when running under Uvicorn.

    Uvicorn configures its own loggers; this adds app logger visibility without
    disabling existing Uvicorn logger behavior.
    """
    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": {
                "default": {
                    "format": "%(levelname)s: %(name)s - %(message)s",
                }
            },
            "handlers": {
                "default": {
                    "class": "logging.StreamHandler",
                    "formatter": "default",
                }
            },
            "root": {
                "level": "INFO",
                "handlers": ["default"],
            },
            "loggers": {
                "uvicorn": {"level": "INFO"},
                "uvicorn.error": {"level": "INFO"},
                "uvicorn.access": {"level": "INFO"},
                "jobs.scheduler": {"level": "INFO", "propagate": True},
            },
        }
    )


configure_app_logging()
logger = logging.getLogger(__name__)


async def _startup_etf_holdings_check() -> None:
    """
    Auto-fetch ETF holdings on startup if the most recent weekday's data is missing.

    Fund providers always publish the *previous* weekday's holdings, so we check
    whether we have data for that date rather than for today.

    Runs a few seconds after startup to let the DB connection pool warm up.
    Skips weekends (no new data is published on weekends).
    """
    from datetime import date, timedelta

    await asyncio.sleep(5)

    today = date.today()
    if today.weekday() >= 5:  # Saturday=5, Sunday=6
        logger.info("Startup ETF check: today is a weekend — skipping auto-fetch.")
        return

    # Expected data date: most recent weekday before today
    expected = today - timedelta(days=1)
    while expected.weekday() >= 5:
        expected -= timedelta(days=1)

    try:
        from database import async_session_maker
        from jobs.fetch_etf_holdings import ISHARES_ETF_SYMBOLS, INVESCO_ETF_SYMBOLS, FIRST_TRUST_ETF_SYMBOLS
        from models.etf_holding import EtfHolding

        scraper_etfs = sorted(ISHARES_ETF_SYMBOLS | INVESCO_ETF_SYMBOLS | FIRST_TRUST_ETF_SYMBOLS)

        async with async_session_maker() as db:
            result = await db.execute(
                select(EtfHolding.etf_symbol)
                .where(
                    EtfHolding.etf_symbol.in_(scraper_etfs),
                    EtfHolding.snapshot_date == expected,
                )
                .distinct()
            )
            etfs_with_data = {row[0] for row in result.all()}

        missing = [s for s in scraper_etfs if s not in etfs_with_data]

        if not missing:
            logger.info(
                "Startup ETF check: all scraper ETFs have data for %s — no auto-fetch needed.",
                expected,
            )
            return

        logger.info(
            "Startup ETF check: missing holdings for %s (expected date %s) — triggering auto-fetch.",
            missing,
            expected,
        )
        from jobs.scheduler import run_scheduled_etf_holdings_fetch
        await run_scheduled_etf_holdings_fetch()

    except Exception:
        logger.exception("Startup ETF holdings check failed — continuing normally.")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_scheduler()
    logger.info("Application startup: scheduler initialization requested.")
    asyncio.create_task(_startup_etf_holdings_check())
    try:
        yield
    finally:
        stop_scheduler()


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard.router)   # must come before securities to avoid {symbol} wildcard swallowing static paths
app.include_router(auth.router)
app.include_router(securities.router)
app.include_router(comments.router)
app.include_router(calculations.router)
app.include_router(etf_holdings.router)
app.include_router(portfolios.router)
app.include_router(admin.router)
app.include_router(news.router)
app.include_router(edgar.router)
app.include_router(maps.router)
app.include_router(groups.router)
app.include_router(yield_calc.router)


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/test")
async def api_test() -> dict[str, str]:
    return {
        "message": "Backend API connection successful",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/db-check")
async def db_check(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Verify database connection. Requires PostgreSQL running (docker-compose up -d)."""
    result = await db.execute(text("SELECT 1"))
    result.scalar()
    return {"status": "ok", "database": "connected"}
