from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from logging.config import dictConfig
import traceback
from typing import Any

from middleware.request_id import request_id_var


_STANDARD_RECORD_FIELDS = set(logging.makeLogRecord({}).__dict__.keys())


def _coerce_json_value(value: Any) -> Any:
    try:
        json.dumps(value)
        return value
    except TypeError:
        return str(value)


class JSONFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "lineno": record.lineno,
        }

        request_id = request_id_var.get()
        if request_id is not None:
            payload["request_id"] = request_id

        if record.exc_info:
            payload["exception"] = "".join(traceback.format_exception(*record.exc_info)).strip()

        extra_fields: dict[str, Any] = {}
        for key, value in record.__dict__.items():
            if key in _STANDARD_RECORD_FIELDS or key.startswith("_"):
                continue
            extra_fields[key] = _coerce_json_value(value)
        if extra_fields:
            payload["extra"] = extra_fields

        return json.dumps(payload, separators=(",", ":"))


def configure_logging(log_format: str) -> None:
    normalized = log_format.strip().lower()
    if normalized not in {"json", "text"}:
        raise ValueError("Unsupported log format. Expected 'json' or 'text'.")

    formatters: dict[str, dict[str, Any]] = {
        "json": {"()": f"{__name__}.JSONFormatter"},
        "text": {"format": "%(levelname)s: %(name)s - %(message)s"},
    }

    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "formatters": formatters,
            "handlers": {
                "default": {
                    "class": "logging.StreamHandler",
                    "formatter": normalized,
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
