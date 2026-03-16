from __future__ import annotations

from uuid import UUID

from fastapi import FastAPI
from fastapi.testclient import TestClient

from middleware.request_id import RequestIDMiddleware, request_id_var


def _create_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestIDMiddleware)

    @app.get("/echo")
    async def echo() -> dict[str, str | None]:
        return {"request_id": request_id_var.get()}

    return app


def test_generates_request_id_when_header_missing() -> None:
    client = TestClient(_create_app())
    response = client.get("/echo")
    rid = response.headers.get("X-Request-ID")

    assert response.status_code == 200
    assert rid is not None
    assert UUID(rid)
    assert response.json()["request_id"] == rid


def test_preserves_request_id_header_when_provided() -> None:
    client = TestClient(_create_app())
    response = client.get("/echo", headers={"X-Request-ID": "my-trace-id"})

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "my-trace-id"
    assert response.json()["request_id"] == "my-trace-id"


def test_rejects_overly_long_request_id_header() -> None:
    client = TestClient(_create_app())
    response = client.get("/echo", headers={"X-Request-ID": "x" * 65})
    rid = response.headers.get("X-Request-ID")

    assert response.status_code == 200
    assert rid is not None
    assert rid != "x" * 65
    assert UUID(rid)
