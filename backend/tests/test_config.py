from __future__ import annotations

import importlib
from pathlib import Path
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


def test_log_format_defaults_to_json(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_env(monkeypatch)
    monkeypatch.delenv("LOG_FORMAT", raising=False)

    config = _load_config_module()
    assert config.settings.log_format == "json"


def test_log_format_accepts_text_case_insensitive(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_env(monkeypatch)
    monkeypatch.setenv("LOG_FORMAT", "TeXt")

    config = _load_config_module()
    assert config.settings.log_format == "text"


def test_log_format_rejects_invalid_values(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_env(monkeypatch)
    monkeypatch.setenv("LOG_FORMAT", "xml")

    with pytest.raises(Exception) as exc_info:
        _load_config_module()

    assert "LOG_FORMAT" in str(exc_info.value)


def test_env_file_is_resolved_from_backend_directory(monkeypatch: pytest.MonkeyPatch) -> None:
    _set_required_env(monkeypatch)
    config = _load_config_module()

    env_file = config.Settings.model_config.get("env_file")
    assert env_file is not None

    env_file_path = Path(str(env_file))
    assert env_file_path.is_absolute()
    assert env_file_path.name == ".env"
    assert env_file_path.parent.name == "backend"
