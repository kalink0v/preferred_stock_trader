from __future__ import annotations

import json
import logging
import sys

import pytest


def _reset_modules() -> None:
    sys.modules.pop("logging_config", None)
    sys.modules.pop("middleware.request_id", None)


def _make_record(**kwargs: object) -> logging.LogRecord:
    return logging.LogRecord(
        name=str(kwargs.get("name", "test.logger")),
        level=int(kwargs.get("level", logging.INFO)),
        pathname=str(kwargs.get("pathname", __file__)),
        lineno=int(kwargs.get("lineno", 42)),
        msg=str(kwargs.get("msg", "hello")),
        args=(),
        exc_info=kwargs.get("exc_info"),
    )


def test_json_formatter_includes_required_fields() -> None:
    _reset_modules()
    from logging_config import JSONFormatter

    formatter = JSONFormatter()
    payload = json.loads(formatter.format(_make_record()))

    assert {"timestamp", "level", "logger", "message", "module", "lineno"} <= set(payload.keys())
    assert payload["level"] == "INFO"
    assert payload["logger"] == "test.logger"
    assert payload["message"] == "hello"


def test_json_formatter_includes_exception_when_present() -> None:
    _reset_modules()
    from logging_config import JSONFormatter

    try:
        raise RuntimeError("boom")
    except RuntimeError:
        record = _make_record(exc_info=sys.exc_info())

    payload = json.loads(JSONFormatter().format(record))
    assert "exception" in payload
    assert "RuntimeError: boom" in payload["exception"]


def test_json_formatter_includes_extra_fields_under_extra_key() -> None:
    _reset_modules()
    from logging_config import JSONFormatter

    record = _make_record()
    record.symbol = "AAPL"
    record.job = "fetch_prices"

    payload = json.loads(JSONFormatter().format(record))
    assert payload["extra"] == {"symbol": "AAPL", "job": "fetch_prices"}


def test_json_formatter_includes_request_id_when_context_set() -> None:
    _reset_modules()
    from logging_config import JSONFormatter
    from middleware.request_id import request_id_var

    token = request_id_var.set("rid-123")
    try:
        payload = json.loads(JSONFormatter().format(_make_record()))
    finally:
        request_id_var.reset(token)

    assert payload["request_id"] == "rid-123"


def test_json_formatter_omits_request_id_when_not_set() -> None:
    _reset_modules()
    from logging_config import JSONFormatter

    payload = json.loads(JSONFormatter().format(_make_record()))
    assert "request_id" not in payload


def test_json_formatter_stringifies_non_serializable_extra_values() -> None:
    _reset_modules()
    from logging_config import JSONFormatter

    record = _make_record()
    record.raw = object()

    payload = json.loads(JSONFormatter().format(record))
    assert isinstance(payload["extra"]["raw"], str)


def test_configure_logging_rejects_unsupported_format() -> None:
    _reset_modules()
    from logging_config import configure_logging

    with pytest.raises(ValueError, match="Unsupported log format"):
        configure_logging("xml")
