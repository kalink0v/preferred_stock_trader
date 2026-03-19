from __future__ import annotations

from contextvars import ContextVar
import re
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request


request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

_UUID_RE = re.compile(
    r"^[0-9a-fA-F]{8}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{12}$"
)
_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9\-]+$")


def _is_valid_request_id(value: str) -> bool:
    stripped = value.strip()
    if not stripped or len(stripped) > 64:
        return False
    if _UUID_RE.match(stripped):
        return True
    return bool(_SAFE_ID_RE.match(stripped))


class RequestIDMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        incoming = request.headers.get("X-Request-ID", "")
        request_id = incoming.strip() if _is_valid_request_id(incoming) else str(uuid4())
        token = request_id_var.set(request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            request_id_var.reset(token)
