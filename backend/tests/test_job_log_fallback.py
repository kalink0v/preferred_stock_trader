from __future__ import annotations

import json
from pathlib import Path

import pytest

import services.job_log as job_log_module
from services.job_log import JobActivityLog


class _OkSession:
    def add(self, _entry):
        return None

    async def commit(self):
        return None


class _OkSessionContext:
    async def __aenter__(self):
        return _OkSession()

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FailingSessionContext:
    async def __aenter__(self):
        raise RuntimeError("db unavailable")

    async def __aexit__(self, exc_type, exc, tb):
        return False


def _ok_session_maker():
    return _OkSessionContext()


def _failing_session_maker():
    return _FailingSessionContext()


@pytest.mark.asyncio
async def test_record_success_does_not_create_fallback_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fallback_path = tmp_path / "job_log_fallback.jsonl"
    logger = JobActivityLog()
    monkeypatch.setattr(job_log_module, "_FALLBACK_LOG_PATH", fallback_path)
    monkeypatch.setattr(job_log_module, "job_session_maker", _ok_session_maker)

    await logger.record("news_fetch", "scheduled", "ok", {"rows": 1})

    assert not fallback_path.exists()


@pytest.mark.asyncio
async def test_record_db_failure_creates_fallback_jsonl(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fallback_path = tmp_path / "job_log_fallback.jsonl"
    logger = JobActivityLog()
    monkeypatch.setattr(job_log_module, "_FALLBACK_LOG_PATH", fallback_path)
    monkeypatch.setattr(job_log_module, "job_session_maker", _failing_session_maker)

    await logger.record(
        "price_fetch",
        "scheduled",
        "error",
        {"errors": 1},
        duration_ms=123,
        error_message="upstream timeout",
    )

    assert fallback_path.exists()
    lines = fallback_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    payload = json.loads(lines[0])
    assert payload["job_name"] == "price_fetch"
    assert payload["status"] == "error"
    assert payload["duration_ms"] == 123
    assert payload["error_message"] == "upstream timeout"
    assert payload["fallback"] is True


def test_fallback_truncates_to_max_lines(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    fallback_path = tmp_path / "job_log_fallback.jsonl"
    logger = JobActivityLog()
    monkeypatch.setattr(job_log_module, "_FALLBACK_LOG_PATH", fallback_path)
    monkeypatch.setattr(job_log_module, "_FALLBACK_MAX_LINES", 1000)

    for i in range(1100):
        logger._write_fallback(
            job_name=f"job_{i}",
            trigger="scheduled",
            status="error",
            summary={"i": i},
            duration_ms=None,
            error_message=None,
        )

    lines = fallback_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1000
    first = json.loads(lines[0])
    last = json.loads(lines[-1])
    assert first["job_name"] == "job_100"
    assert last["job_name"] == "job_1099"


@pytest.mark.asyncio
async def test_record_gracefully_handles_db_and_file_failures(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
):
    fallback_path = tmp_path / "job_log_fallback.jsonl"
    logger = JobActivityLog()
    monkeypatch.setattr(job_log_module, "_FALLBACK_LOG_PATH", fallback_path)
    monkeypatch.setattr(job_log_module, "job_session_maker", _failing_session_maker)

    def _raising_open(self, *args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(Path, "open", _raising_open, raising=True)

    await logger.record("news_fetch", "scheduled", "error", {"rows": 0})

    assert not fallback_path.exists()
