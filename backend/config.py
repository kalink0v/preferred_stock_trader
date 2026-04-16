"""
Centralized runtime configuration loaded from environment variables.

ALLOWED_ORIGINS accepts a comma-separated string (recommended), for example:
ALLOWED_ORIGINS=http://localhost:3000,https://app.example.com
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_ENV_FILE = Path(__file__).resolve().with_name(".env")


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )

    database_url: str = Field(..., alias="DATABASE_URL")
    jwt_secret: str = Field(..., alias="JWT_SECRET")
    jwt_access_token_expires_seconds: int = Field(
        default=900,
        alias="JWT_ACCESS_TOKEN_EXPIRES_SECONDS",
        ge=60,
        le=86400,
    )
    jwt_refresh_token_expires_seconds: int = Field(
        default=60 * 60 * 24 * 30,
        alias="JWT_REFRESH_TOKEN_EXPIRES_SECONDS",
        ge=3600,
        le=60 * 60 * 24 * 365,
    )
    fmp_api_key: str = Field(..., alias="FMP_API_KEY")
    fred_api_key: str = Field(..., alias="FRED_API_KEY")
    redis_url: str = Field(..., alias="REDIS_URL")

    qol_username: str | None = Field(default=None, alias="QOL_USERNAME")
    qol_password: str | None = Field(default=None, alias="QOL_PASSWORD")

    llm_api_key: str | None = Field(default=None, alias="LLM_API_KEY")
    llm_provider: str = Field(default="openai", alias="LLM_PROVIDER")
    llm_model: str = Field(default="gpt-4o-mini", alias="LLM_MODEL")
    log_format: str = Field(default="json", alias="LOG_FORMAT")
    sentry_dsn: str | None = Field(default=None, alias="SENTRY_DSN")
    sentry_environment: str = Field(default="production", alias="SENTRY_ENVIRONMENT")
    app_version: str = Field(default="0.1.0", alias="APP_VERSION")
    alert_webhook_url: str | None = Field(default=None, alias="ALERT_WEBHOOK_URL")

    stripe_secret_key: str | None = Field(default=None, alias="STRIPE_SECRET_KEY")
    stripe_publishable_key: str | None = Field(default=None, alias="STRIPE_PUBLISHABLE_KEY")
    stripe_webhook_secret: str | None = Field(default=None, alias="STRIPE_WEBHOOK_SECRET")
    stripe_pro_price_id: str | None = Field(default=None, alias="STRIPE_PRO_PRICE_ID")

    ishares_proxy_url: str | None = Field(default=None, alias="ISHARES_PROXY_URL")
    ishares_proxy_mode: str = Field(default="off", alias="ISHARES_PROXY_MODE")

    resend_api_key: str | None = Field(default=None, alias="RESEND_API_KEY")

    twitter_api_key: str | None = Field(default=None, alias="TWITTER_API_KEY")
    twitter_api_secret: str | None = Field(default=None, alias="TWITTER_API_SECRET")
    twitter_access_token: str | None = Field(default=None, alias="TWITTER_ACCESS_TOKEN")
    twitter_access_token_secret: str | None = Field(default=None, alias="TWITTER_ACCESS_TOKEN_SECRET")
    twitter_daily_cap: int = Field(default=50, alias="TWITTER_DAILY_CAP", ge=0)
    twitter_post_max_lookback_hours: int = Field(
        default=24, alias="TWITTER_POST_MAX_LOOKBACK_HOURS", ge=1, le=168
    )
    twitter_post_cron_minute: str = Field(
        default="*/10", alias="TWITTER_POST_CRON_MINUTE"
    )

    discord_webhook_reports: str | None = Field(default=None, alias="DISCORD_WEBHOOK_REPORTS")
    discord_webhook_alerts: str | None = Field(default=None, alias="DISCORD_WEBHOOK_ALERTS")
    discord_alert_max_lookback_hours: int = Field(
        default=24, alias="DISCORD_ALERT_MAX_LOOKBACK_HOURS", ge=1, le=168
    )
    discord_alert_cron_minute: str = Field(
        default="*/5", alias="DISCORD_ALERT_CRON_MINUTE"
    )
    email_from_address: str = Field(
        default="alerts@preferredstocktrader.com", alias="EMAIL_FROM_ADDRESS"
    )
    email_from_name: str = Field(
        default="Preferred Stock Trader", alias="EMAIL_FROM_NAME"
    )
    app_url: str = Field(default="http://localhost:3000", alias="APP_URL")
    allowed_origins_raw: str = Field(
        default="http://localhost:3000,http://127.0.0.1:3000",
        alias="ALLOWED_ORIGINS",
    )

    @field_validator(
        "database_url",
        "jwt_secret",
        "fmp_api_key",
        "fred_api_key",
        "redis_url",
        "llm_provider",
        "llm_model",
        mode="before",
    )
    @classmethod
    def _strip_required_strings(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator(
        "database_url",
        "jwt_secret",
        "fmp_api_key",
        "fred_api_key",
        "redis_url",
        mode="after",
    )
    @classmethod
    def _ensure_required_non_empty(cls, value: str) -> str:
        if not value:
            raise ValueError("required environment variable must not be empty")
        return value

    @field_validator("llm_api_key", mode="before")
    @classmethod
    def _normalize_llm_api_key(cls, value: Any) -> str | None:
        if value is None:
            return None
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return str(value).strip() or None

    @field_validator("ishares_proxy_mode", mode="before")
    @classmethod
    def _normalize_ishares_proxy_mode(cls, value: Any) -> str:
        normalized = str(value).strip().lower() if value is not None else "off"
        if normalized not in {"off", "fallback", "always"}:
            raise ValueError("ISHARES_PROXY_MODE must be one of: off, fallback, always")
        return normalized

    @field_validator("log_format", mode="before")
    @classmethod
    def _normalize_log_format(cls, value: Any) -> str:
        normalized = str(value).strip().lower() if value is not None else "json"
        if normalized not in {"json", "text"}:
            raise ValueError("LOG_FORMAT must be either 'json' or 'text'.")
        return normalized

    @property
    def allowed_origins(self) -> list[str]:
        raw = (self.allowed_origins_raw or "").strip()
        if not raw:
            return ["http://localhost:3000", "http://127.0.0.1:3000"]
        if raw.startswith("["):
            parsed = json.loads(raw)
            if not isinstance(parsed, list):
                raise ValueError("ALLOWED_ORIGINS JSON value must be a list.")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [origin.strip() for origin in raw.split(",") if origin.strip()]


settings = Settings()
