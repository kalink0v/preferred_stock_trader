from __future__ import annotations

import sys

def _load_main_module():
    sys.modules.pop("main", None)
    import main  # noqa: PLC0415

    return main


def test_before_send_adds_request_id_tag_and_returns_event() -> None:
    main = _load_main_module()
    event = {"request": {"headers": {}, "data": {}}}

    token = main.request_id_var.set("rid-xyz")
    try:
        result = main._sentry_before_send(event, {})
    finally:
        main.request_id_var.reset(token)

    assert result is event
    assert event["tags"]["request_id"] == "rid-xyz"


def test_before_send_strips_sensitive_headers() -> None:
    main = _load_main_module()
    event = {
        "request": {
            "headers": {
                "Authorization": "Bearer abc",
                "X-API-Key": "k",
                "X-Secret-Token": "s",
                "Content-Type": "application/json",
            }
        }
    }

    result = main._sentry_before_send(event, {})
    headers = result["request"]["headers"]
    assert "Authorization" not in headers
    assert "X-API-Key" not in headers
    assert "X-Secret-Token" not in headers
    assert headers["Content-Type"] == "application/json"


def test_before_send_strips_sensitive_body_fields() -> None:
    main = _load_main_module()
    event = {
        "request": {
            "data": {
                "password": "p",
                "token": "t",
                "secret": "s",
                "api_key": "k",
                "safe": "ok",
            }
        }
    }

    result = main._sentry_before_send(event, {})
    data = result["request"]["data"]
    assert "password" not in data
    assert "token" not in data
    assert "secret" not in data
    assert "api_key" not in data
    assert data["safe"] == "ok"


def test_before_send_handles_missing_request_payload() -> None:
    main = _load_main_module()
    event = {"message": "no request object"}

    result = main._sentry_before_send(event, {})

    assert result is event
