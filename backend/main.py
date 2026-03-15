from contextlib import asynccontextmanager
from datetime import datetime, timezone
import asyncio
import logging
from logging.config import dictConfig

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings
from database import engine, get_db, job_engine
from jobs.scheduler import force_stop_scheduler, load_scheduler_overrides, start_scheduler, stop_scheduler
from rate_limit import limiter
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
        try:
            await asyncio.wait_for(
                asyncio.to_thread(stop_scheduler),
                timeout=30.0,
            )
        except asyncio.TimeoutError:
            logger.warning("Scheduler shutdown timed out after 30s - forcing stop.")
            force_stop_scheduler()
        await job_engine.dispose()
        await engine.dispose()


app = FastAPI(lifespan=lifespan)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    _ = request
    return JSONResponse(
        status_code=422,
        content={"detail": "Validation error.", "errors": exc.errors()},
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error."},
    )


cors_origins = settings.allowed_origins


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = (
            "camera=(), microphone=(), geolocation=(), payment=()"
        )
        response.headers["X-XSS-Protection"] = "1; mode=block"
        return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.add_middleware(SecurityHeadersMiddleware)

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
