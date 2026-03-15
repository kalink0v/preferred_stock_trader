from __future__ import annotations

import time
from pathlib import Path

from services.circuit_breaker import CircuitBreaker


def test_fresh_breaker_is_closed_and_attempt_allowed() -> None:
    breaker = CircuitBreaker(name="test_service", failure_threshold=3, cooldown_seconds=60)

    assert breaker.state == "closed"
    assert breaker.should_attempt() is True


def test_breaker_opens_after_failure_threshold() -> None:
    breaker = CircuitBreaker(name="test_service", failure_threshold=3, cooldown_seconds=60)

    breaker.record_failure()
    breaker.record_failure()
    breaker.record_failure()

    assert breaker.state == "open"
    assert breaker.status()["consecutive_failures"] == 3


def test_open_breaker_blocks_attempts_before_cooldown() -> None:
    breaker = CircuitBreaker(name="test_service", failure_threshold=2, cooldown_seconds=60)
    breaker.record_failure()
    breaker.record_failure()

    assert breaker.state == "open"
    assert breaker.should_attempt() is False


def test_breaker_transitions_to_half_open_after_cooldown() -> None:
    breaker = CircuitBreaker(name="test_service", failure_threshold=2, cooldown_seconds=0.01)
    breaker.record_failure()
    breaker.record_failure()
    time.sleep(0.02)

    assert breaker.should_attempt() is True
    assert breaker.state == "half_open"


def test_half_open_success_closes_and_resets_counter() -> None:
    breaker = CircuitBreaker(name="test_service", failure_threshold=2, cooldown_seconds=0.01)
    breaker.record_failure()
    breaker.record_failure()
    time.sleep(0.02)
    assert breaker.should_attempt() is True

    breaker.record_success()

    assert breaker.state == "closed"
    assert breaker.status()["consecutive_failures"] == 0


def test_half_open_failure_reopens_breaker() -> None:
    breaker = CircuitBreaker(name="test_service", failure_threshold=2, cooldown_seconds=0.01)
    breaker.record_failure()
    breaker.record_failure()
    time.sleep(0.02)
    assert breaker.should_attempt() is True

    breaker.record_failure()

    assert breaker.state == "open"


def test_state_files_deleted_one_failure_before_open(tmp_path: Path) -> None:
    state_file = tmp_path / "browser_state.json"
    state_file.write_text("{}", encoding="utf-8")
    breaker = CircuitBreaker(
        name="test_service",
        failure_threshold=3,
        cooldown_seconds=60,
        state_files=[state_file],
    )

    breaker.record_failure()
    assert state_file.exists()
    breaker.record_failure()

    assert not state_file.exists()
    assert breaker.state == "closed"


def test_status_returns_expected_metadata() -> None:
    breaker = CircuitBreaker(name="test_service", failure_threshold=3, cooldown_seconds=60)
    status = breaker.status()

    assert status["name"] == "test_service"
    assert status["state"] == "closed"
    assert status["failure_threshold"] == 3
    assert status["cooldown_seconds"] == 60.0
    assert status["consecutive_failures"] == 0
