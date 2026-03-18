# Track 5: Observability & Monitoring — Execution Plan

> **Goal**: Add production-grade observability so problems are detected automatically before users report them.
>
> **Scope**: Structured JSON logging, request tracing, Sentry error tracking (backend + frontend), React error boundaries, enhanced health checks, uptime monitoring, and stale data alerts.
>
> **Constraints**: No Prometheus/Grafana/ELK/Datadog. Sentry free tier (5K events/month). Solo developer managing a beta product for 50–200 users.

---

## Current State Summary

| Area | Status | Files |
|------|--------|-------|
| Logging | Plain-text `StreamHandler` via `dictConfig`, INFO level | `backend/main.py` lines 38–71 |
| Request tracing | None — no request ID, no correlation between log lines | — |
| Error tracking | None — no Sentry, no frontend error capture | — |
| Health check | `GET /health` returns static `{"status": "ok"}` | `backend/main.py` line 162 |
| Frontend errors | Per-page `useState` error display, no error boundary, no `error.tsx` | `frontend/src/app/layout.tsx`, page components |
| Uptime monitoring | None | — |
| Stale data detection | `backend/services/data_freshness.py` exists (from Track 3) with full freshness logic | `backend/services/data_freshness.py` |
| Alerting | None — no webhook, no email, no Sentry | — |

### Key Files That Will Be Modified

| File | Change |
|------|--------|
| `backend/main.py` | JSON logging, request ID middleware, Sentry init |
| `backend/config.py` | New optional env vars (SENTRY_DSN, LOG_FORMAT, etc.) |
| `backend/requirements.txt` | Add `sentry-sdk[fastapi]` |
| `frontend/src/app/layout.tsx` | Wrap children with ErrorBoundary |
| `frontend/next.config.mjs` | Sentry withSentryConfig wrapper |
| `frontend/package.json` | Add `@sentry/nextjs` |
| `docker-compose.prod.yml` | Add SENTRY_DSN env vars |

---

## Phase 1: Structured Logging and Request Tracing

### T5.1.1 — Add LOG_FORMAT and SENTRY_DSN settings to config.py

**Files to modify**: `backend/config.py`

**What to do**:
Add the following optional fields to the `Settings` class:

```python
log_format: str = Field(default="json", alias="LOG_FORMAT")  # "json" or "text"
sentry_dsn: str | None = Field(default=None, alias="SENTRY_DSN")
sentry_environment: str = Field(default="production", alias="SENTRY_ENVIRONMENT")
app_version: str = Field(default="0.1.0", alias="APP_VERSION")
alert_webhook_url: str | None = Field(default=None, alias="ALERT_WEBHOOK_URL")
```

Add a validator for `log_format` that lowercases the value and raises `ValueError` if it is not `"json"` or `"text"`.

**Verification**: 
- Run the app with no new env vars set → defaults apply, app starts normally.
- Set `LOG_FORMAT=text` → app starts. 
- Set `LOG_FORMAT=invalid` → app fails with validation error at startup.
- Run existing tests → all pass (config defaults are safe).

**Dependencies**: None.

**Risks**: None — all new fields have defaults, so existing deployments are unaffected.

---

### T5.1.2 — Create JSON log formatter module

**Files to create**: `backend/logging_config.py`

**What to do**:
Create a custom `logging.Formatter` subclass called `JSONFormatter` that outputs each log record as a single-line JSON object with these fields:

| Field | Source |
|-------|--------|
| `timestamp` | `datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat()` |
| `level` | `record.levelname` |
| `logger` | `record.name` |
| `message` | `record.getMessage()` |
| `request_id` | Read from `contextvars` context variable (see T5.1.3); omit if None |
| `module` | `record.module` |
| `lineno` | `record.lineno` |

If the record has `exc_info`, include an `"exception"` field with the formatted traceback string.

If the record has extra fields attached via `logger.info("msg", extra={"key": "val"})`, include them under an `"extra"` key.

Also create a `configure_logging(log_format: str)` function that replaces the current `configure_app_logging()` in `main.py`. It should:
- Accept `log_format` parameter (`"json"` or `"text"`).
- If `"json"`: use `JSONFormatter` on the root logger's `StreamHandler`.
- If `"text"`: use the current plain-text format `"%(levelname)s: %(name)s - %(message)s"`.
- Preserve the existing `disable_existing_loggers: False` behavior and the uvicorn logger config.
- Use `dictConfig` internally, same as the current code.

Use only the Python standard library (`logging`, `json`, `traceback`, `datetime`). No third-party logging packages.

**Verification**:
- Unit test: instantiate `JSONFormatter`, create a `LogRecord`, call `format()`, parse the result as JSON, assert all fields are present.
- Unit test: verify that `exc_info` produces an `"exception"` field.
- Unit test: verify that `extra` fields appear under the `"extra"` key.
- Unit test: verify that when `request_id` context var is set, it appears in the JSON output.

**Dependencies**: T5.1.1 (for `settings.log_format`).

**Risks**: 
- Must handle non-serializable extra values gracefully (use `str()` fallback in JSON serialization).
- Must not break if `contextvars` request_id is not set (e.g., during startup or background jobs).

---

### T5.1.3 — Create request ID middleware

**Files to create**: `backend/middleware/request_id.py`

**What to do**:
Create a `contextvars.ContextVar` named `request_id_var` with a default of `None`.

Create a Starlette middleware class `RequestIDMiddleware(BaseHTTPMiddleware)`:
1. On each incoming request, check for an `X-Request-ID` header. If present (and is a valid UUID or reasonable string ≤ 64 chars), use it. Otherwise, generate a new `uuid.uuid4()`.
2. Set `request_id_var` to the request ID value using a `contextvars` token.
3. Call `await call_next(request)`.
4. Add `X-Request-ID: <value>` to the response headers.
5. Reset the context var using the token.

Export `request_id_var` so the JSON formatter (T5.1.2) and Sentry integration (T5.2.1) can read it.

**Verification**:
- `curl -v http://localhost:8000/health` → response includes `X-Request-ID` header with a UUID.
- `curl -v -H "X-Request-ID: test-123" http://localhost:8000/health` → response `X-Request-ID` is `test-123`.
- Structured logs for the request include `"request_id": "<the-uuid>"`.

**Dependencies**: None (the context var is independent, but the formatter integration comes from T5.1.2).

**Risks**:
- `BaseHTTPMiddleware` creates a new task for each request, which is compatible with `contextvars` — each request gets its own context copy. Verify this works correctly with async SQLAlchemy by testing a DB-hitting endpoint.
- Ensure the middleware is added *after* CORSMiddleware (so CORS preflight responses also get a request ID) but *before* the security headers middleware in the middleware stack (middleware order in FastAPI is reversed — last added runs first).

---

### T5.1.4 — Integrate JSON logging and request ID middleware into main.py

**Files to modify**: `backend/main.py`

**What to do**:
1. Replace the `configure_app_logging()` function call with a call to `configure_logging(settings.log_format)` imported from `backend/logging_config.py`. Remove the old `configure_app_logging()` function definition entirely.
2. Import `RequestIDMiddleware` from `backend/middleware/request_id.py`.
3. Add `app.add_middleware(RequestIDMiddleware)` — add it **after** `SecurityHeadersMiddleware` so it executes **before** security headers (Starlette middleware is LIFO). The execution order should be: RequestID → SecurityHeaders → CORS → route handler.
4. Update the `global_exception_handler` to include request_id in its log message:
   ```python
   from middleware.request_id import request_id_var
   rid = request_id_var.get()
   logger.exception("Unhandled exception on %s %s [request_id=%s]", request.method, request.url.path, rid)
   ```

**Verification**:
- Start the app with `LOG_FORMAT=json` → all log output is JSON (one object per line).
- Start the app with `LOG_FORMAT=text` → log output is the familiar plain-text format.
- `curl http://localhost:8000/api/securities?limit=1` → check log output includes `"request_id"` field.
- Response headers include `X-Request-ID`.
- All existing API endpoints continue to work correctly.

**Dependencies**: T5.1.1, T5.1.2, T5.1.3.

**Risks**: 
- Ensure `configure_logging()` is called before any `logger.getLogger()` calls in module-level code. The current call site (module level in `main.py`, before other imports reference it) is correct.
- The `__init__.py` for `middleware/` package must exist — create `backend/middleware/__init__.py` (empty file).

---

### T5.1.5 — Write unit tests for JSON formatter and request ID middleware

**Files to create**: `backend/tests/test_logging_config.py`, `backend/tests/test_request_id_middleware.py`

**What to do**:

`test_logging_config.py`:
1. Test `JSONFormatter.format()` produces valid JSON with required fields (`timestamp`, `level`, `logger`, `message`).
2. Test that `exc_info` is included as `"exception"` string field.
3. Test that extra fields appear under `"extra"`.
4. Test that `request_id` from `contextvars` appears in output when set.
5. Test that `request_id` is absent (or null) when not set.
6. Test that non-serializable extra values are converted via `str()` fallback.

`test_request_id_middleware.py`:
1. Create a minimal FastAPI test app with the middleware.
2. Use `httpx.AsyncClient` (or `TestClient`) to send a request without `X-Request-ID` → assert response header is a valid UUID.
3. Send a request with `X-Request-ID: my-trace-id` → assert response header is `my-trace-id`.
4. Assert the `request_id_var` context var is set during request handling (use a test endpoint that reads and returns it).

**Verification**: `cd backend && python -m pytest tests/test_logging_config.py tests/test_request_id_middleware.py -v` → all pass.

**Dependencies**: T5.1.2, T5.1.3.

**Risks**: None.

---

## Phase 2: Sentry Integration

### T5.2.1 — Add sentry-sdk to backend dependencies

**Files to modify**: `backend/requirements.txt`

**What to do**:
Add `sentry-sdk[fastapi]>=2.0.0` to `requirements.txt`.

Run `pip install sentry-sdk[fastapi]` to verify it installs cleanly alongside existing dependencies.

**Verification**: `pip install -r requirements.txt` completes without conflicts. `python -c "import sentry_sdk; print(sentry_sdk.VERSION)"` prints a version ≥ 2.0.

**Dependencies**: None.

**Risks**: Verify no dependency conflicts with existing packages (fastapi, starlette, httpx).

---

### T5.2.2 — Initialize Sentry in the backend

**Files to modify**: `backend/main.py`

**What to do**:
Add a `configure_sentry()` function (or inline in `main.py` before the `app` is created) that:

1. Reads `settings.sentry_dsn`. If `None` or empty string, skip initialization entirely (log an INFO message: "Sentry DSN not configured; error tracking disabled").
2. Calls `sentry_sdk.init(...)` with:
   - `dsn=settings.sentry_dsn`
   - `environment=settings.sentry_environment`
   - `release=settings.app_version`
   - `traces_sample_rate=0.1` (10% of transactions for performance monitoring)
   - `profiles_sample_rate=0` (no profiling)
   - `send_default_pii=False`
   - `integrations=[FastApiIntegration(), SqlalchemyIntegration()]` (from `sentry_sdk.integrations.fastapi` and `sentry_sdk.integrations.sqlalchemy`)
   - `before_send=_sentry_before_send` callback function
3. The `_sentry_before_send(event, hint)` callback should:
   - Read `request_id_var.get()` and set it as a tag: `event.setdefault("tags", {})["request_id"] = rid`
   - Strip sensitive headers from the request data: remove `Authorization`, any header containing `key` or `secret` (case-insensitive) from `event.get("request", {}).get("headers", {})`
   - Strip sensitive body fields: remove keys named `password`, `token`, `secret`, `api_key` from request body data if present
   - Return the event (or `None` to drop it)
4. Call `configure_sentry()` after `configure_logging()` but before creating the `app` object.

Do NOT configure Sentry to capture log messages via `LoggingIntegration`. Only unhandled exceptions and explicit `sentry_sdk.capture_exception()` calls should create Sentry events.

**Verification**:
- Start app without `SENTRY_DSN` → app starts normally, log says "Sentry DSN not configured".
- Set `SENTRY_DSN=https://examplePublicKey@o0.ingest.sentry.io/0` (dummy) → `sentry_sdk.init()` is called (no crash even with invalid DSN — Sentry SDK handles this gracefully).
- To test with a real Sentry project: trigger `GET /api/test-sentry-error` (a temporary test endpoint that raises an exception) → verify the event appears in the Sentry dashboard with `request_id` tag, no `Authorization` header leaked.
- Remove the test endpoint after verification.

**Dependencies**: T5.1.1, T5.1.3, T5.2.1.

**Risks**:
- The Sentry SDK's FastAPI integration automatically captures unhandled exceptions. This should work alongside the existing `global_exception_handler` in `main.py` — Sentry hooks into the ASGI layer *before* the exception handler runs. Verify that both the Sentry event and the 500 JSON response are produced.
- Ensure the `SqlalchemyIntegration` is compatible with async SQLAlchemy (`asyncpg`). The Sentry SDK v2+ supports this.

---

### T5.2.3 — Add @sentry/nextjs to the frontend

**Files to modify**: `frontend/package.json`

**What to do**:
Install the Sentry Next.js SDK:
```bash
cd frontend && npm install @sentry/nextjs
```

This adds `@sentry/nextjs` to `dependencies` in `package.json`.

**Verification**: `npm ls @sentry/nextjs` shows the installed version. `npm run build` completes without errors.

**Dependencies**: None.

**Risks**: `@sentry/nextjs` instruments the Next.js build pipeline. Ensure it works with Next.js 16 (check Sentry docs for compatibility). If Next.js 16 is too new, pin to the latest compatible `@sentry/nextjs` version.

---

### T5.2.4 — Configure Sentry in the Next.js frontend

**Files to create**:
- `frontend/sentry.client.config.ts`
- `frontend/sentry.server.config.ts`
- `frontend/sentry.edge.config.ts`
- `frontend/src/instrumentation-client.ts` (if needed by Next.js 16 App Router)

**Files to modify**:
- `frontend/next.config.mjs`

**What to do**:

1. Create `sentry.client.config.ts`:
```typescript
import * as Sentry from "@sentry/nextjs";

Sentry.init({
  dsn: process.env.NEXT_PUBLIC_SENTRY_DSN || "",
  environment: process.env.NEXT_PUBLIC_SENTRY_ENVIRONMENT || "production",
  release: process.env.NEXT_PUBLIC_APP_VERSION || "0.1.0",
  tracesSampleRate: 0.1,
  replaysSessionSampleRate: 0,
  replaysOnErrorSampleRate: 0,
  enabled: !!process.env.NEXT_PUBLIC_SENTRY_DSN,
});
```

2. Create `sentry.server.config.ts` and `sentry.edge.config.ts` with identical content (same `init` call, using `SENTRY_DSN` instead of `NEXT_PUBLIC_SENTRY_DSN` for server-side, but both work since Next.js inlines `NEXT_PUBLIC_` vars at build time).

3. Update `next.config.mjs` to wrap with Sentry:
```javascript
import { withSentryConfig } from "@sentry/nextjs";

const nextConfig = {};

export default withSentryConfig(nextConfig, {
  silent: true,
  org: "", // Set via SENTRY_ORG env var if using source maps
  project: "", // Set via SENTRY_PROJECT env var
});
```

If `withSentryConfig` requires org/project and those are not available, use the minimal config that just wraps the config without source map uploads. Check the latest `@sentry/nextjs` docs for the correct Next.js 16 App Router integration pattern — the SDK may require `instrumentation-client.ts` instead of the config files.

4. Add to `frontend/.env.local.example` (or document):
```
NEXT_PUBLIC_SENTRY_DSN=
NEXT_PUBLIC_SENTRY_ENVIRONMENT=development
NEXT_PUBLIC_APP_VERSION=0.1.0
```

**Verification**:
- `npm run build` succeeds with Sentry config in place but no DSN set → Sentry is disabled, no errors.
- Set a valid `NEXT_PUBLIC_SENTRY_DSN` → Sentry initializes on page load (check browser console for Sentry breadcrumbs).
- Throw an unhandled error in a component → event appears in Sentry dashboard.

**Dependencies**: T5.2.3.

**Risks**:
- `@sentry/nextjs` build integration may increase build time. The `silent: true` option suppresses verbose output.
- If the Sentry webpack plugin fails to connect (no auth token), the build should still succeed — verify this.
- Next.js 16 may have changed the Sentry integration pattern. Consult the `@sentry/nextjs` README for the exact setup matching the installed Next.js version. The plan provides the general pattern — the implementing agent should verify against current docs.

---

### T5.2.5 — Add SENTRY_DSN env vars to docker-compose.prod.yml

**Files to modify**: `docker-compose.prod.yml`

**What to do**:
Add to the `backend` service environment block:
```yaml
SENTRY_DSN: ${SENTRY_DSN:-}
SENTRY_ENVIRONMENT: ${SENTRY_ENVIRONMENT:-production}
APP_VERSION: ${APP_VERSION:-0.1.0}
LOG_FORMAT: ${LOG_FORMAT:-json}
ALERT_WEBHOOK_URL: ${ALERT_WEBHOOK_URL:-}
```

Add to the `frontend` service environment block:
```yaml
NEXT_PUBLIC_SENTRY_DSN: ${NEXT_PUBLIC_SENTRY_DSN:-}
NEXT_PUBLIC_SENTRY_ENVIRONMENT: ${SENTRY_ENVIRONMENT:-production}
NEXT_PUBLIC_APP_VERSION: ${APP_VERSION:-0.1.0}
```

Also add `NEXT_PUBLIC_SENTRY_DSN` to the frontend build `args` so it is available at build time:
```yaml
args:
  NEXT_PUBLIC_API_URL: ${NEXT_PUBLIC_API_URL}
  NEXT_PUBLIC_SENTRY_DSN: ${NEXT_PUBLIC_SENTRY_DSN:-}
```

**Verification**: `docker compose -f docker-compose.prod.yml config` shows the new env vars with defaults. No syntax errors.

**Dependencies**: T5.2.2, T5.2.4.

**Risks**: None — all values default to empty string, which disables the integrations.

---

### T5.2.6 — Write test for Sentry before_send callback

**Files to create**: `backend/tests/test_sentry_config.py`

**What to do**:
Test the `_sentry_before_send` function in isolation (import it directly, do not require Sentry SDK initialization):

1. Test that `request_id` tag is added when `request_id_var` is set.
2. Test that `Authorization` header is stripped from event request data.
3. Test that `password` field is stripped from request body.
4. Test that the function returns the event (not `None`).
5. Test that with no request data, the function still succeeds.

**Verification**: `cd backend && python -m pytest tests/test_sentry_config.py -v` → all pass.

**Dependencies**: T5.2.2.

**Risks**: None.

---

## Phase 3: Error Boundaries and Error Pages

### T5.3.1 — Create React ErrorBoundary component

**Files to create**: `frontend/src/components/ErrorBoundary.tsx`

**What to do**:
Create a class component `ErrorBoundary` that:

1. Extends `React.Component<{ children: React.ReactNode }, { hasError: boolean; error: Error | null }>`.
2. Implements `static getDerivedStateFromError(error)` → returns `{ hasError: true, error }`.
3. Implements `componentDidCatch(error, errorInfo)`:
   - If `@sentry/nextjs` is available and initialized, call `Sentry.captureException(error, { extra: { componentStack: errorInfo.componentStack } })`.
   - Use dynamic import or try/catch so this doesn't crash if Sentry is not installed.
4. Renders a fallback UI when `hasError` is `true`:
   - Dark-themed card (matching existing `dark:bg-slate-950` palette).
   - Heading: "Something went wrong"
   - Subtext: "An unexpected error occurred. Please try refreshing the page."
   - "Try Again" button that calls `this.setState({ hasError: false, error: null })`.
   - Style with Tailwind classes consistent with the existing app theme.
5. When `hasError` is `false`, renders `this.props.children`.

Mark the file with `"use client"` at the top since class components with state must be client components.

**Verification**:
- Create a test component that throws during render. Wrap it in `ErrorBoundary`. The fallback UI displays.
- Click "Try Again" → error state resets (component re-renders, may throw again if bug is persistent, but the boundary handles it).
- Visual inspection: the fallback card matches the dark theme.

**Dependencies**: T5.2.3 (Sentry SDK installed, but ErrorBoundary works without it too).

**Risks**: 
- React class components are less common in modern React but are the only way to implement error boundaries (no hook equivalent as of React 18).
- The `"use client"` directive is required.

---

### T5.3.2 — Create Next.js App Router error.tsx

**Files to create**: `frontend/src/app/error.tsx`

**What to do**:
Create the App Router error boundary file. This is Next.js's built-in error handling for route segments.

```typescript
"use client";

import * as Sentry from "@sentry/nextjs";
import { useEffect } from "react";

export default function Error({
  error,
  reset,
}: {
  error: Error & { digest?: string };
  reset: () => void;
}) {
  useEffect(() => {
    Sentry.captureException(error);
  }, [error]);

  return (
    <div className="flex min-h-[60vh] items-center justify-center px-4">
      <div className="max-w-md text-center">
        <h2 className="mb-4 text-2xl font-bold text-slate-100">
          Something went wrong
        </h2>
        <p className="mb-6 text-slate-400">
          An unexpected error occurred. Please try again.
        </p>
        <button
          onClick={reset}
          className="rounded-lg bg-blue-600 px-6 py-2 text-sm font-medium text-white hover:bg-blue-500 transition-colors"
        >
          Try Again
        </button>
      </div>
    </div>
  );
}
```

Handle the case where Sentry is not initialized by wrapping the `captureException` call in a try/catch or checking if the DSN is set.

**Verification**:
- Deliberately throw in a page component → the `error.tsx` UI appears instead of a blank screen.
- Click "Try Again" → page re-renders.
- If Sentry is configured, the error event appears in the Sentry dashboard.

**Dependencies**: T5.2.4 (Sentry config, but works without it).

**Risks**: None.

---

### T5.3.3 — Create Next.js not-found.tsx

**Files to create**: `frontend/src/app/not-found.tsx`

**What to do**:
Create a 404 page for the App Router:

```typescript
import Link from "next/link";

export default function NotFound() {
  return (
    <div className="flex min-h-[60vh] items-center justify-center px-4">
      <div className="max-w-md text-center">
        <h1 className="mb-2 text-6xl font-bold text-slate-100">404</h1>
        <h2 className="mb-4 text-xl font-medium text-slate-300">
          Page not found
        </h2>
        <p className="mb-6 text-slate-400">
          The page you're looking for doesn't exist or has been moved.
        </p>
        <Link
          href="/"
          className="inline-block rounded-lg bg-blue-600 px-6 py-2 text-sm font-medium text-white hover:bg-blue-500 transition-colors"
        >
          Go Home
        </Link>
      </div>
    </div>
  );
}
```

Style must match the dark theme (`dark:bg-slate-950` background from layout, light text).

**Verification**: Navigate to `http://localhost:3000/nonexistent-page` → the 404 page renders with the "Go Home" link that works.

**Dependencies**: None.

**Risks**: None.

---

### T5.3.4 — Wrap root layout with ErrorBoundary

**Files to modify**: `frontend/src/app/layout.tsx`

**What to do**:
Import the `ErrorBoundary` component and wrap the `{children}` slot:

```tsx
import ErrorBoundary from "@/components/ErrorBoundary";

// In the JSX, replace:
//   <div className="flex-1">{children}</div>
// with:
//   <div className="flex-1"><ErrorBoundary>{children}</ErrorBoundary></div>
```

This catches render errors in any page component. The `error.tsx` file (T5.3.2) handles route-level errors via Next.js's built-in mechanism; the `ErrorBoundary` is a defense-in-depth layer.

**Verification**:
- App loads normally on all pages.
- Force a render error in a page → `ErrorBoundary` fallback UI appears.
- Header and footer remain visible (they're outside the ErrorBoundary).

**Dependencies**: T5.3.1.

**Risks**: The ErrorBoundary must be a client component (`"use client"`), which is fine since `layout.tsx` itself can remain a server component — the ErrorBoundary is imported as a client component island.

---

## Phase 4: Health Checks and Uptime Monitoring

### T5.4.1 — Create health check service module

**Files to create**: `backend/services/health.py`

**What to do**:
Create an async function `check_health()` that:

1. Checks PostgreSQL: run `SELECT 1` using a fresh connection from the web pool (`engine`). Wrap in `asyncio.wait_for(..., timeout=5.0)`. On success, return `"ok"`. On any exception (connection error, timeout), return `"error"` and capture the error message.

2. Checks Redis: import the `redis` client from `api_cache` (or create a fresh connection from `settings.redis_url`). Run `PING`. Wrap in a 5-second timeout. On success, return `"ok"`. On any exception, return `"error"` and capture the error message.

3. Return a dict:
```python
{
    "status": "healthy" if both ok else "degraded",
    "postgres": "ok" | "error",
    "redis": "ok" | "error",
    "details": "<error message if any>",  # only present when degraded
}
```

Use `asyncio.gather()` to run both checks concurrently (not sequentially) so the endpoint completes faster.

**Verification**: Unit test with mocked DB/Redis → test all four combinations (both ok, pg fail, redis fail, both fail).

**Dependencies**: None.

**Risks**:
- Must use a fresh connection or the existing pool — do NOT hold a session open. Use `engine.connect()` with a context manager that closes immediately.
- The Redis check must handle the case where `redis` is not installed (optional dependency in `api_cache.py`). Return `"ok"` with a note if Redis is not configured, or `"error"` if configured but unreachable.

---

### T5.4.2 — Upgrade the /health endpoint

**Files to modify**: `backend/main.py`

**What to do**:
Replace the existing `/health` endpoint:

```python
@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}
```

With:

```python
from services.health import check_health

@app.get("/health")
async def health(response: Response):
    result = await check_health()
    if result["status"] != "healthy":
        response.status_code = 503
    return result
```

Import `Response` from `fastapi`.

This endpoint:
- Returns `200` with `{"status": "healthy", "postgres": "ok", "redis": "ok"}` when all checks pass.
- Returns `503` with `{"status": "degraded", "postgres": "ok|error", "redis": "ok|error", "details": "..."}` when any check fails.
- Does NOT require authentication (no `Depends(get_current_user)`).
- Completes within 5 seconds (individual check timeouts enforce this).

**Verification**:
- `curl http://localhost:8000/health` → `200` with healthy status (when DB and Redis are running).
- Stop Redis → `curl http://localhost:8000/health` → `503` with `"redis": "error"`.
- Stop PostgreSQL → `curl http://localhost:8000/health` → `503` with `"postgres": "error"`.
- Docker health check in `docker-compose.prod.yml` continues to work (it hits `/health` and expects a 200).

**Dependencies**: T5.4.1.

**Risks**: 
- The Docker health check in `docker-compose.prod.yml` currently expects a successful HTTP response from `/health`. With this change, if Postgres or Redis is down, the backend health check will return 503, causing Docker to mark the backend as unhealthy. This is actually the *correct* behavior — the backend IS unhealthy if it can't reach its dependencies. However, ensure the `start_period` in the Docker health check is long enough for Postgres and Redis to start first (currently 45s, which should be fine given `depends_on: condition: service_healthy`).

---

### T5.4.3 — Write tests for health check service

**Files to create**: `backend/tests/test_health_service.py`

**What to do**:
Test the `check_health()` function:

1. Mock `engine.connect()` to succeed and `redis.ping()` to succeed → assert `{"status": "healthy", "postgres": "ok", "redis": "ok"}`.
2. Mock `engine.connect()` to raise `Exception("connection refused")` → assert `{"status": "degraded", "postgres": "error", ...}`.
3. Mock `redis.ping()` to raise `Exception("connection refused")` → assert `{"status": "degraded", "redis": "error", ...}`.
4. Mock both to fail → assert `{"status": "degraded", "postgres": "error", "redis": "error", ...}`.
5. Mock `engine.connect()` to hang (simulate with `asyncio.sleep(10)`) → assert the function returns within 6 seconds with `"postgres": "error"` (timeout hit).

**Verification**: `cd backend && python -m pytest tests/test_health_service.py -v` → all pass.

**Dependencies**: T5.4.1.

**Risks**: None.

---

### T5.4.4 — Document UptimeRobot setup for /health monitoring

**Files to create**: `docs/BETA/UPTIME_MONITORING.md`

**What to do**:
Write a configuration guide (not code) that documents how to set up external uptime monitoring. Include:

1. **Service**: UptimeRobot (free tier — 50 monitors, 5-minute checks).
2. **Monitor type**: HTTP(S) — Keyword.
3. **URL**: `https://<your-domain>/health`
4. **Method**: GET
5. **Expected keyword**: `"healthy"` (the response body contains this string when all checks pass).
6. **Check interval**: 5 minutes.
7. **Timeout**: 30 seconds.
8. **Alert contacts**: Add your email address.
9. **What triggers an alert**: 
   - HTTP status code is not 200 (the endpoint returns 503 when degraded).
   - Response body does not contain `"healthy"`.
   - Request times out after 30 seconds.
10. **Setup steps**: 
    - Sign up at uptimerobot.com (free).
    - Create a new monitor with the settings above.
    - Add an alert contact (email).
    - Optionally add a status page for public uptime visibility.
11. **Alternative services**: Mention Better Uptime (betteruptime.com) and Hetrix Tools (hetrixtools.com) as alternatives with similar free tiers.

**Verification**: The document is complete, accurate, and contains all the information needed for someone to set up the monitor in 5 minutes.

**Dependencies**: T5.4.2 (the enhanced `/health` endpoint must exist).

**Risks**: None — this is documentation only.

---

## Phase 5: Stale Data Alerts

### T5.5.1 — Create webhook alert sender service

**Files to create**: `backend/services/alert_sender.py`

**What to do**:
Create an async function `send_alert(title: str, message: str, *, level: str = "warning")` that:

1. Reads `settings.alert_webhook_url`. If `None` or empty, log the alert at WARNING level and return (alerts go to logs only).
2. If the URL is set, send an HTTP POST with `httpx.AsyncClient` to the webhook URL with a JSON body:
   ```json
   {
     "text": "<title>\n<message>",
     "username": "PST Monitor",
     "content": "<title>\n<message>"
   }
   ```
   This format is compatible with both Discord webhooks (`content` field) and Slack webhooks (`text` field). For generic HTTP webhooks, both fields are present.
3. Set a 10-second timeout on the HTTP request.
4. On failure (HTTP error, timeout, connection error), log an ERROR but do NOT raise — alert sending should never crash the caller.
5. Log a DEBUG message on successful delivery.

**Verification**:
- Unit test: mock `httpx.AsyncClient.post` → assert the correct URL and payload are sent.
- Unit test: mock the POST to raise `httpx.TimeoutException` → assert the function returns without raising, and an error is logged.
- Unit test: `ALERT_WEBHOOK_URL` is `None` → assert no HTTP call is made, warning is logged.
- Integration test (manual): set `ALERT_WEBHOOK_URL` to a Discord webhook URL, call `send_alert("Test", "Hello from PST")` → message appears in Discord channel.

**Dependencies**: T5.1.1 (for `settings.alert_webhook_url`).

**Risks**: 
- Webhook URLs should not be logged (they contain auth tokens). The alert sender should log "Alert sent to webhook" but NOT log the URL itself.

---

### T5.5.2 — Create stale data monitoring job

**Files to create**: `backend/jobs/monitor_data_freshness.py`

**What to do**:
Create an async function `run_freshness_monitor()` that:

1. Calls `check_data_freshness()` from `backend/services/data_freshness.py` (this already exists and returns a `FreshnessReport` with per-source staleness info).
2. For each check in the report where `is_fresh` is `False`:
   - Log a WARNING: `"STALE DATA: %s — last updated %s, threshold: %s"`.
   - Collect the stale sources into a list.
3. If there are any stale sources:
   - Call `send_alert()` with a title like `"⚠ Stale Data Alert"` and a message listing all stale sources, their last update time, and the threshold description.
   - If Sentry is initialized, call `sentry_sdk.capture_message("Stale data detected: <sources>", level="warning")`.
4. If all sources are fresh, log at DEBUG level: `"All data sources are fresh."`.
5. Return the report (for testability).

Create a **rate limiter** to avoid alert fatigue:
- Use a module-level dict `_last_alert_times: dict[str, datetime]` tracking when each source last triggered an alert.
- Only send an alert for a source if the last alert for that source was >30 minutes ago.
- This prevents sending the same stale data alert every 15 minutes.

**Verification**:
- Unit test: mock `check_data_freshness()` to return a report with one stale source → assert `send_alert()` is called with the correct message.
- Unit test: mock all sources as fresh → assert `send_alert()` is NOT called.
- Unit test: call twice within 30 minutes with same stale source → assert `send_alert()` is called only once.
- Unit test: call with different stale sources → assert both trigger alerts.

**Dependencies**: T5.5.1, and the existing `backend/services/data_freshness.py`.

**Risks**:
- `data_freshness.py` already exists and handles all the DB queries. This job is a thin wrapper that adds alerting on top of it. If Track 3 is not yet complete, `data_freshness.py` may not exist — in that case, this step must be deferred or `data_freshness.py` must be created first. However, per the git status, `data_freshness.py` already exists in the working tree.

---

### T5.5.3 — Register the freshness monitor in the scheduler

**Files to modify**: `backend/jobs/scheduler.py`

**What to do**:
1. Import `run_freshness_monitor` from `backend/jobs/monitor_data_freshness.py`.
2. Add a scheduler wrapper function `run_scheduled_freshness_monitor()` following the existing pattern (timing, job_log recording, timeout):
   ```python
   async def run_scheduled_freshness_monitor() -> None:
       t0 = _time.monotonic()
       try:
           report = await _with_timeout(run_freshness_monitor(), "freshness_monitor")
       except asyncio.TimeoutError:
           await job_log.record("freshness_monitor", "scheduled", "error", {}, error_message="Job timed out")
           return
       except Exception as exc:
           await job_log.record("freshness_monitor", "scheduled", "error", {}, error_message=str(exc))
           raise
       duration_ms = int((_time.monotonic() - t0) * 1000)
       stale = [c.source for c in report.checks if not c.is_fresh]
       await job_log.record(
           "freshness_monitor", "scheduled",
           "warning" if stale else "ok",
           {"stale_sources": stale, "total_checks": len(report.checks)},
           duration_ms=duration_ms,
       )
   ```
3. Add to `_JOB_TIMEOUTS`: `"freshness_monitor": 30.0`.
4. Register the job in `start_scheduler()` with two cron triggers using APScheduler's `OrTrigger` or two separate jobs:
   - **Market hours** (Mon–Fri 9:30–16:00 ET): every 15 minutes.
   - **Off hours** (all other times): every 60 minutes.
   
   The simplest approach: register a single job that runs every 15 minutes 24/7, and inside `run_freshness_monitor()`, check if it's market hours — if outside market hours, skip unless 60 minutes have passed since last run (track with a module-level `_last_off_hours_run` datetime). Alternatively, register two separate APScheduler jobs with different cron triggers. The two-job approach is cleaner:
   
   ```python
   # Freshness monitor: every 15 min during market hours
   _scheduler.add_job(
       run_scheduled_freshness_monitor,
       trigger=CronTrigger(day_of_week="mon-fri", hour="9-16", minute="*/15", timezone=EASTERN_TZ),
       id="freshness_monitor_market",
       replace_existing=True, coalesce=True, max_instances=1, misfire_grace_time=300,
   )
   # Freshness monitor: every 60 min outside market hours (evenings, weekends)
   _scheduler.add_job(
       run_scheduled_freshness_monitor,
       trigger=CronTrigger(minute=0, timezone=EASTERN_TZ),  # Every hour on the hour
       id="freshness_monitor_hourly",
       replace_existing=True, coalesce=True, max_instances=1, misfire_grace_time=600,
   )
   ```
   
   The hourly job also fires during market hours, but since `max_instances=1` and the 15-minute job covers that window, this is fine — the staleness check is idempotent and the alert rate limiter (T5.5.2) prevents duplicates.

**Verification**:
- Start the app → scheduler log includes `freshness_monitor_market` and `freshness_monitor_hourly` jobs.
- Wait for the job to fire (or trigger manually via admin panel if available) → job log entry created with status `ok` or `warning`.
- If `ALERT_WEBHOOK_URL` is set and data is stale → webhook fires.

**Dependencies**: T5.5.2.

**Risks**:
- Adding two more scheduled jobs increases the total to 11. This is well within APScheduler's capacity.
- The freshness monitor job must use `job_session_maker` (background job pool), not the web pool. The existing `data_freshness.py` already uses `job_session_maker` by default.

---

### T5.5.4 — Write tests for stale data alert system

**Files to create**: `backend/tests/test_alert_sender.py`, `backend/tests/test_freshness_monitor.py`

**What to do**:

`test_alert_sender.py`:
1. Test successful webhook POST: mock httpx → assert correct payload and URL.
2. Test webhook URL is None → no HTTP call, warning logged.
3. Test HTTP error → no exception raised, error logged.
4. Test timeout → no exception raised, error logged.

`test_freshness_monitor.py`:
1. Mock `check_data_freshness()` with all-fresh report → assert no alert sent.
2. Mock with one stale source → assert alert sent with correct message.
3. Mock with multiple stale sources → assert single alert with all sources listed.
4. Test rate limiter: two calls within 30 minutes → alert sent only once.
5. Test rate limiter: call after 30 minutes → alert sent again.

**Verification**: `cd backend && python -m pytest tests/test_alert_sender.py tests/test_freshness_monitor.py -v` → all pass.

**Dependencies**: T5.5.1, T5.5.2.

**Risks**: None.

---

## Dependency Graph

```
T5.1.1 (config)
  ↓
T5.1.2 (JSON formatter) ──→ T5.1.4 (integrate into main.py) ──→ T5.1.5 (tests)
  ↓                              ↑
T5.1.3 (request ID middleware) ──┘

T5.2.1 (sentry-sdk dep) ──→ T5.2.2 (backend Sentry init) ──→ T5.2.6 (tests)
                                                    ↓
T5.2.3 (frontend @sentry/nextjs) ──→ T5.2.4 (frontend Sentry config) ──→ T5.2.5 (docker-compose)

T5.3.1 (ErrorBoundary component) ──→ T5.3.4 (wrap layout)
T5.3.2 (error.tsx) ─── independent
T5.3.3 (not-found.tsx) ─── independent

T5.4.1 (health service) ──→ T5.4.2 (upgrade /health) ──→ T5.4.3 (tests)
                                                            ↓
                                                       T5.4.4 (UptimeRobot docs)

T5.5.1 (alert sender) ──→ T5.5.2 (freshness monitor job) ──→ T5.5.3 (scheduler registration)
                                                                ↓
                                                           T5.5.4 (tests)
```

### Parallel Execution Opportunities

These groups can be worked on in parallel (no file conflicts):

| Group A (Backend logging) | Group B (Frontend Sentry) | Group C (Frontend error pages) |
|--------------------------|--------------------------|-------------------------------|
| T5.1.1–T5.1.5 | T5.2.3–T5.2.4 | T5.3.1–T5.3.4 |
| T5.2.1–T5.2.2, T5.2.6 | | T5.3.2, T5.3.3 |

After Phase 1–3 are complete:

| Group D (Health checks) | Group E (Stale data alerts) |
|------------------------|---------------------------|
| T5.4.1–T5.4.4 | T5.5.1–T5.5.4 |

---

## New Files Summary

| File | Purpose |
|------|---------|
| `backend/logging_config.py` | JSON formatter and `configure_logging()` function |
| `backend/middleware/__init__.py` | Package init (empty) |
| `backend/middleware/request_id.py` | Request ID context var + middleware |
| `backend/services/health.py` | PostgreSQL + Redis health check logic |
| `backend/services/alert_sender.py` | Webhook alert sender |
| `backend/jobs/monitor_data_freshness.py` | Stale data monitoring job |
| `backend/tests/test_logging_config.py` | JSON formatter tests |
| `backend/tests/test_request_id_middleware.py` | Request ID middleware tests |
| `backend/tests/test_sentry_config.py` | Sentry before_send callback tests |
| `backend/tests/test_health_service.py` | Health check service tests |
| `backend/tests/test_alert_sender.py` | Alert sender tests |
| `backend/tests/test_freshness_monitor.py` | Freshness monitor tests |
| `frontend/src/components/ErrorBoundary.tsx` | React error boundary component |
| `frontend/src/app/error.tsx` | Next.js App Router error page |
| `frontend/src/app/not-found.tsx` | 404 page |
| `frontend/sentry.client.config.ts` | Sentry client-side initialization |
| `frontend/sentry.server.config.ts` | Sentry server-side initialization |
| `frontend/sentry.edge.config.ts` | Sentry edge runtime initialization |
| `docs/BETA/UPTIME_MONITORING.md` | UptimeRobot setup guide |

## Modified Files Summary

| File | Changes |
|------|---------|
| `backend/config.py` | Add LOG_FORMAT, SENTRY_DSN, SENTRY_ENVIRONMENT, APP_VERSION, ALERT_WEBHOOK_URL fields |
| `backend/main.py` | Replace logging setup, add request ID middleware, add Sentry init, upgrade /health endpoint |
| `backend/requirements.txt` | Add `sentry-sdk[fastapi]` |
| `backend/jobs/scheduler.py` | Register freshness monitor jobs |
| `frontend/package.json` | Add `@sentry/nextjs` |
| `frontend/next.config.mjs` | Wrap with `withSentryConfig` |
| `frontend/src/app/layout.tsx` | Wrap children with ErrorBoundary |
| `docker-compose.prod.yml` | Add Sentry, logging, and alert env vars |

---

## Estimated Effort

| Phase | Steps | Estimated Time |
|-------|-------|---------------|
| Phase 1: Structured logging + request tracing | T5.1.1–T5.1.5 | 2–3 hours |
| Phase 2: Sentry integration | T5.2.1–T5.2.6 | 2–3 hours |
| Phase 3: Error boundaries + error pages | T5.3.1–T5.3.4 | 1–2 hours |
| Phase 4: Health checks + uptime docs | T5.4.1–T5.4.4 | 1–2 hours |
| Phase 5: Stale data alerts | T5.5.1–T5.5.4 | 2–3 hours |
| **Total** | **19 steps** | **8–13 hours** |

---

## Post-Completion Checklist

After all steps are complete, verify end-to-end:

- [ ] `LOG_FORMAT=json` → all backend logs are valid JSON
- [ ] `LOG_FORMAT=text` → logs are human-readable (dev mode)
- [ ] Every HTTP response includes `X-Request-ID` header
- [ ] Log lines include `request_id` field matching the response header
- [ ] `SENTRY_DSN` not set → app starts normally, no errors
- [ ] `SENTRY_DSN` set → Sentry receives error events (trigger a test error)
- [ ] Sentry events include `request_id` tag
- [ ] Sentry events do NOT include `Authorization` header or password fields
- [ ] Frontend Sentry captures unhandled JS errors (verify in Sentry dashboard)
- [ ] React ErrorBoundary catches render errors and shows fallback UI
- [ ] `error.tsx` displays for route-level errors
- [ ] `not-found.tsx` displays for 404 routes
- [ ] `GET /health` returns 200 with `"healthy"` when DB + Redis are up
- [ ] `GET /health` returns 503 with `"degraded"` when DB or Redis is down
- [ ] Docker health check still works with the enhanced `/health` endpoint
- [ ] Freshness monitor job runs on schedule
- [ ] Stale data triggers a webhook alert (if `ALERT_WEBHOOK_URL` is set)
- [ ] All new tests pass: `cd backend && python -m pytest tests/ -v`
- [ ] All existing tests still pass
- [ ] No business logic, calculations, or data transformation code was changed
