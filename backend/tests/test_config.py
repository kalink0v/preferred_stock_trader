from __future__ import annotations

import importlib
import sys

import pytest


def _load_config_module():
    sys.modules.pop("config", None)
    return importlib.import_module("config")


def _set_required_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql+asyncpg://postgres:postgres@localhost:5432/pst_db")
    monkeypatch.setenv("JWT_SECRET", "test-jwt-secret")
    monkeypatch.setenv("FMP_API_KEY", "test-fmp-key")
    monkeypatch.setenv("FRED_API_KEY", "test-fred-key")
    monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")


def test_allowed_origins_parses_comma_separated_env(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_env(monkeypatch)
    monkeypatch.setenv("ALLOWED_ORIGINS", "https://app.example.com, https://www.example.com")

    config = _load_config_module()

    assert config.settings.allowed_origins == ["https://app.example.com", "https://www.example.com"]


def test_missing_required_env_fails_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_env(monkeypatch)
    monkeypatch.setenv("JWT_SECRET", " ")

    with pytest.raises(Exception) as exc_info:
        _load_config_module()

    assert "JWT_SECRET" in str(exc_info.value)
