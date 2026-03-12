from contextlib import asynccontextmanager
from datetime import datetime, timezone
import logging
from logging.config import dictConfig

from dotenv import load_dotenv
load_dotenv()  # Load .env before any os.getenv() calls

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from database import engine, get_db, job_engine
from jobs.scheduler import start_scheduler, stop_scheduler, load_scheduler_overrides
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


@asynccontextmanager
async def lifespan(_app: FastAPI):
    start_scheduler()
    await load_scheduler_overrides()
    logger.info("Application startup: scheduler initialization requested.")
    try:
        yield
    finally:
        stop_scheduler()
        await job_engine.dispose()
        await engine.dispose()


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
