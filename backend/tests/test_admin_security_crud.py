"""Error-path tests for admin security rename and delete."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import HTTPException

from models.security import Security
from routers.admin import SecurityUpdateRequest, delete_security, update_security


def _run(coro):
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


def _sample_security() -> Security:
    sec = Security(symbol="TEMP86", company_name="Test Co")
    sec.id = 1
    return sec


def test_update_security_symbol_conflict_raises_409(monkeypatch: pytest.MonkeyPatch) -> None:
    sec = _sample_security()

    async def fake_get(db, sym):
        _ = db, sym
        return sec

    mock_db = AsyncMock()

    async def fake_execute(stmt):
        _ = stmt
        r = MagicMock()
        r.scalar_one_or_none.return_value = 99
        return r

    mock_db.execute = fake_execute
    mock_db.flush = AsyncMock()

    import routers.admin as admin

    monkeypatch.setattr(admin, "_get_security_by_symbol", fake_get)

    body = SecurityUpdateRequest(symbol="TAKEN")

    with pytest.raises(HTTPException) as ei:
        _run(update_security("TEMP86", body, mock_db))
    assert ei.value.status_code == 409
    assert "already in use" in ei.value.detail


def test_delete_security_not_found_propagates_404(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake_get(db, sym):
        _ = db, sym
        raise HTTPException(status_code=404, detail="Security 'NONE' not found.")

    import routers.admin as admin

    monkeypatch.setattr(admin, "_get_security_by_symbol", fake_get)

    with pytest.raises(HTTPException) as ei:
        _run(delete_security("NONE", AsyncMock()))
    assert ei.value.status_code == 404


def test_delete_security_executes_delete(monkeypatch: pytest.MonkeyPatch) -> None:
    sec = _sample_security()

    async def fake_get(db, sym):
        _ = db, sym
        return sec

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=MagicMock())

    import routers.admin as admin

    monkeypatch.setattr(admin, "_get_security_by_symbol", fake_get)

    _run(delete_security("TEMP86", mock_db))

    assert mock_db.execute.called
