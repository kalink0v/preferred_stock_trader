from contextlib import asynccontextmanager
from datetime import datetime, timezone
import asyncio
import logging
from typing import Any

from fastapi import Depends, FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import sentry_sdk
from sentry_sdk.integrations.fastapi import FastApiIntegration
from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.middleware.base import BaseHTTPMiddleware

from config import settings
from database import engine, get_db, job_engine
from jobs.scheduler import force_stop_scheduler, load_scheduler_overrides, start_scheduler, stop_scheduler
from logging_config import configure_logging
from middleware.request_id import RequestIDMiddleware, request_id_var
from rate_limit import limiter
from routers import (
    admin,
    auth,
    billing,
    calculations,
    comments,
    contact,
    dashboard,
    edgar,
    etf_holdings,
    groups,
    maps,
    news,
    portfolios,
    price_alerts,
    reports,
    sec_filings,
    securities,
    stocksorters,
    yield_calc,
)
from services.health import check_health


configure_logging(settings.log_format)
logger = logging.getLogger(__name__)

_SENSITIVE_BODY_FIELDS = {"password", "token", "secret", "api_key"}


def _sentry_before_send(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    _ = hint
    rid = request_id_var.get()
    if rid:
        event.setdefault("tags", {})["request_id"] = rid

    request_data = event.get("request")
    if not isinstance(request_data, dict):
        return event

    headers = request_data.get("headers")
    if isinstance(headers, dict):
        for header_name in list(headers.keys()):
            lowered = str(header_name).lower()
            if lowered == "authorization" or "key" in lowered or "secret" in lowered:
                headers.pop(header_name, None)

    body_data = request_data.get("data")
    if isinstance(body_data, dict):
        for field in list(body_data.keys()):
            if str(field).lower() in _SENSITIVE_BODY_FIELDS:
                body_data.pop(field, None)

    return event


def configure_sentry() -> None:
    sentry_dsn = (settings.sentry_dsn or "").strip()
    if not sentry_dsn:
        logger.info("Sentry DSN not configured; error tracking disabled")
        return

    sentry_sdk.init(
        dsn=sentry_dsn,
        environment=settings.sentry_environment,
        release=settings.app_version,
        traces_sample_rate=0.1,
        profiles_sample_rate=0,
        send_default_pii=False,
        integrations=[FastApiIntegration(), SqlalchemyIntegration()],
        before_send=_sentry_before_send,
    )
    logger.info("Sentry initialized for environment '%s'.", settings.sentry_environment)


configure_sentry()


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
    rid = request_id_var.get()
    logger.exception(
        "Unhandled exception on %s %s [request_id=%s]",
        request.method,
        request.url.path,
        rid,
    )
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
app.add_middleware(RequestIDMiddleware)

app.include_router(dashboard.router)   # must come before securities to avoid {symbol} wildcard swallowing static paths
app.include_router(auth.router)
app.include_router(billing.router)
app.include_router(contact.router)
app.include_router(securities.router)
app.include_router(comments.router)
app.include_router(calculations.router)
app.include_router(etf_holdings.router)
app.include_router(portfolios.router)
app.include_router(admin.router)
app.include_router(news.router)
app.include_router(edgar.router)
app.include_router(sec_filings.router)
app.include_router(maps.router)
app.include_router(groups.router)
app.include_router(yield_calc.router)
app.include_router(price_alerts.router)
app.include_router(stocksorters.router)
app.include_router(reports.router)


@app.get("/health")
async def health(response: Response) -> dict[str, object]:
    result = await check_health()
    if result["status"] != "healthy":
        response.status_code = 503
    return result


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
