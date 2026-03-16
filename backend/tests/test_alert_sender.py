from __future__ import annotations

import logging

import httpx
import pytest

from services import alert_sender


class _FakeResponse:
    def raise_for_status(self) -> None:
        return None


class _FakeAsyncClient:
    def __init__(self, *, timeout: float):
        self.timeout = timeout

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, url: str, json: dict[str, str]):
        return _FakeResponse()


@pytest.mark.asyncio
async def test_send_alert_posts_expected_payload(monkeypatch: pytest.MonkeyPatch) -> None:
    captured: dict[str, object] = {}

    class _Client(_FakeAsyncClient):
        async def post(self, url: str, json: dict[str, str]):
            captured["url"] = url
            captured["json"] = json
            return _FakeResponse()

    monkeypatch.setattr(alert_sender.settings, "alert_webhook_url", "https://example.test/hook", raising=False)
    monkeypatch.setattr(alert_sender.httpx, "AsyncClient", _Client)

    await alert_sender.send_alert("Test title", "Hello world")

    assert captured["url"] == "https://example.test/hook"
    assert captured["json"] == {
        "text": "Test title\nHello world",
        "username": "PST Monitor",
        "content": "Test title\nHello world",
    }


@pytest.mark.asyncio
async def test_send_alert_without_webhook_logs_warning(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    monkeypatch.setattr(alert_sender.settings, "alert_webhook_url", None, raising=False)

    with caplog.at_level(logging.WARNING):
        await alert_sender.send_alert("No webhook", "Fallback to logs")

    assert "No webhook" in caplog.text
    assert "Fallback to logs" in caplog.text


@pytest.mark.asyncio
async def test_send_alert_handles_http_error_without_raising(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    class _Client(_FakeAsyncClient):
        async def post(self, url: str, json: dict[str, str]):
            raise httpx.HTTPError("boom")

    monkeypatch.setattr(alert_sender.settings, "alert_webhook_url", "https://example.test/hook", raising=False)
    monkeypatch.setattr(alert_sender.httpx, "AsyncClient", _Client)

    with caplog.at_level(logging.ERROR):
        await alert_sender.send_alert("Failure", "Should not raise")

    assert "Failed to send alert webhook" in caplog.text


@pytest.mark.asyncio
async def test_send_alert_handles_timeout_without_raising(monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture) -> None:
    class _Client(_FakeAsyncClient):
        async def post(self, url: str, json: dict[str, str]):
            raise httpx.TimeoutException("timeout")

    monkeypatch.setattr(alert_sender.settings, "alert_webhook_url", "https://example.test/hook", raising=False)
    monkeypatch.setattr(alert_sender.httpx, "AsyncClient", _Client)

    with caplog.at_level(logging.ERROR):
        await alert_sender.send_alert("Timeout", "Should not raise")

    assert "Failed to send alert webhook" in caplog.text
