---
name: Track 1 Security Baseline
overview: Detailed, step-by-step execution plan for Track 1 (Security Baseline) of the Beta launch — covering JWT hardening, python-jose migration, global exception handling, rate limiting, CORS configuration, input validation audit, security headers, and password policy alignment. Each step is atomic and independently verifiable.
todos:
  - id: t1-1-1
    content: "T1.1.1: Remove JWT_SECRET fallback in backend/auth.py"
    status: pending
  - id: t1-1-2
    content: "T1.1.2: Remove NEXTAUTH_SECRET fallback in frontend/src/auth.ts"
    status: pending
  - id: t1-1-3
    content: "T1.1.3: Replace python-jose with PyJWT in requirements.txt"
    status: pending
  - id: t1-1-4
    content: "T1.1.4: Rewrite JWT encode/decode calls for PyJWT in auth.py and test_auth_helpers.py"
    status: pending
  - id: t1-2-1
    content: "T1.2.1: Add global exception handler to backend/main.py"
    status: pending
  - id: t1-2-2
    content: "T1.2.2: Add rate limiting (slowapi) — create rate_limit.py, update main.py, auth.py, admin.py, requirements.txt"
    status: pending
  - id: t1-2-3
    content: "T1.2.3: Make CORS origins configurable via ALLOWED_ORIGINS env var in main.py"
    status: pending
  - id: t1-3-1
    content: "T1.3.1: Fix VoteRequest and CreateCommentRequest constraints in comments.py"
    status: pending
  - id: t1-3-2
    content: "T1.3.2: Add Field constraints to portfolios.py and yield_calc.py models"
    status: pending
  - id: t1-3-3
    content: "T1.3.3: Add Field constraints to all admin.py request models"
    status: pending
  - id: t1-3-4
    content: "T1.3.4: Add Field constraints to notification preferences and calculations models"
    status: pending
  - id: t1-3-5
    content: "T1.3.5: Add security headers middleware to main.py"
    status: pending
  - id: t1-3-6
    content: "T1.3.6: Align RegisterRequest/PasswordChangeRequest min_length to 12"
    status: pending
isProject: false
---

# Track 1: Security Baseline — Execution Plan

## Pre-Flight: Current State Summary

- **JWT secret**: Hardcoded fallback `"dev-jwt-secret-change-me"` in both `[backend/auth.py](backend/auth.py)` (line 22) and `[frontend/src/auth.ts](frontend/src/auth.ts)` (line 24)
- **JWT library**: `python-jose[cryptography]` (unmaintained, CVE-2024-33663) in `[backend/requirements.txt](backend/requirements.txt)` (line 37)
- **CORS**: Hardcoded to localhost in `[backend/main.py](backend/main.py)` (lines 88-97)
- **Exception handling**: No global handler; FastAPI default leaks stack traces
- **Rate limiting**: None on any endpoint
- **Input validation**: 20+ request models across 5 routers with missing Field constraints; `VoteRequest` has no bounds at all
- **Security headers**: None
- **Password policy**: Already strong (12+ chars, upper/lower/digit/special) but `RegisterRequest.min_length=8` is inconsistent with the actual validator

---

## Phase 1: Critical Fixes (JWT + python-jose)

These steps MUST be done first. They address the two CRITICAL vulnerabilities.

### T1.1.1 — Remove JWT_SECRET fallback in backend

**Files to modify:**

- `[backend/auth.py](backend/auth.py)`

**What to do:**

1. Replace line 22:

```python
   JWT_SECRET = os.getenv("JWT_SECRET", "dev-jwt-secret-change-me")
   

```

   with:

```python
   JWT_SECRET = os.getenv("JWT_SECRET", "")
   if not JWT_SECRET:
       raise RuntimeError(
           "JWT_SECRET environment variable is required. "
           "Set it in your .env file or environment."
       )
   

```

1. The `RuntimeError` fires at module import time, which happens during FastAPI startup. The app will refuse to start without `JWT_SECRET`.
2. Ensure the project's `.env` file (if present) already has `JWT_SECRET=<some-value>`. If `.env` exists, add a line; if not, create one with at minimum `JWT_SECRET=local-dev-secret-change-in-prod`.

**Verification:**

- Remove or comment out `JWT_SECRET` from `.env`, then run `uvicorn main:app`. Expect a `RuntimeError` and the app should not start.
- Restore `JWT_SECRET` in `.env`, run again. App starts normally.
- Run existing test: `pytest backend/tests/test_auth_helpers.py` — all tests pass (they import `auth` which needs the env var; ensure test runner has `JWT_SECRET` set).

**Risks:**

- Every developer and CI environment must set `JWT_SECRET`. Document this in the `.env.example` file or README.
- Existing test `test_auth_helpers.py` imports `auth` at module scope; ensure the test environment sets `JWT_SECRET` (e.g., via `conftest.py` or `.env`).

---

### T1.1.2 — Remove NEXTAUTH_SECRET fallback in frontend

**Files to modify:**

- `[frontend/src/auth.ts](frontend/src/auth.ts)`

**What to do:**

1. Replace line 24:

```typescript
   secret: process.env.NEXTAUTH_SECRET ?? "dev-jwt-secret-change-me",
   

```

   with:

```typescript
   secret: (() => {
     const s = process.env.NEXTAUTH_SECRET;
     if (!s) {
       throw new Error(
         "NEXTAUTH_SECRET environment variable is required. " +
         "Set it in your .env.local file or environment."
       );
     }
     return s;
   })(),
   

```

1. Ensure `frontend/.env.local` (or `.env`) has `NEXTAUTH_SECRET=<some-value>`.

**Verification:**

- Remove `NEXTAUTH_SECRET` from frontend env, run `npm run dev` in `frontend/`. Expect an error at startup.
- Restore the variable, run again. Dev server starts and login works.

**Risks:**

- NextAuth uses this secret for session token encryption. The backend JWT_SECRET and NEXTAUTH_SECRET do NOT need to match (they serve different purposes), but both must be set.

---

### T1.1.3 — Replace python-jose with PyJWT in requirements.txt

**Files to modify:**

- `[backend/requirements.txt](backend/requirements.txt)`

**What to do:**

1. Remove line 37: `python-jose[cryptography]`
2. Add: `PyJWT>=2.8.0`
3. Run `pip install -r requirements.txt` (or `pip install PyJWT && pip uninstall python-jose -y`) to swap the libraries.

**Verification:**

- `pip show PyJWT` shows installed version >= 2.8.0
- `pip show python-jose` shows "not found"
- App will NOT start yet (import errors in `auth.py`) — this is expected and fixed in the next step.

**Risks:**

- If any other file imports from `jose`, it will break. Search the full codebase for `from jose` and `import jose` before proceeding. Known locations: `backend/auth.py` (line 13), `backend/tests/test_auth_helpers.py` (line 9).

---

### T1.1.4 — Rewrite JWT encode/decode calls to use PyJWT

**Files to modify:**

- `[backend/auth.py](backend/auth.py)`
- `[backend/tests/test_auth_helpers.py](backend/tests/test_auth_helpers.py)`

**What to do in `backend/auth.py`:**

1. Replace line 13:

```python
   from jose import JWTError, jwt
   

```

   with:

```python
   import jwt
   from jwt.exceptions import PyJWTError
   

```

1. In `create_access_token` (line 51), `jwt.encode()` call stays the same (PyJWT uses the same signature). However, PyJWT >= 2.0 returns a `str` directly (python-jose also returns `str`), so no change needed.
2. In `_resolve_user_from_credentials` (line 74), replace:

```python
   payload = jwt.decode(
       credentials.credentials,
       JWT_SECRET,
       algorithms=[JWT_ALGORITHM],
   )
   

```

   This stays the same — PyJWT's `jwt.decode()` accepts the same args.
4. On line 80, replace `JWTError` with `PyJWTError`:

```python
   except (PyJWTError, TypeError, ValueError) as exc:
   

```

**What to do in `backend/tests/test_auth_helpers.py`:**

1. Replace line 9:

```python
   from jose import jwt
   

```

   with:

```python
   import jwt
   

```

1. The rest of the test file uses `jwt.decode(token, auth.JWT_SECRET, algorithms=[...])` which is compatible with PyJWT.

**Token format compatibility note:** Both python-jose and PyJWT produce standard RFC 7519 JWTs with HS256. Tokens created by python-jose will still decode correctly with PyJWT and vice versa. There is NO breaking change in token format — existing tokens remain valid.

**Verification:**

- Run `pytest backend/tests/test_auth_helpers.py` — all 7 tests pass.
- Start the backend, obtain a token via `/api/auth/login`, then call `/api/auth/me` with that token. Should return user data.
- Verify `rg "from jose|import jose" backend/` returns zero results.

**Risks:**

- If any file was missed that still imports `jose`, it will fail at import time. The grep check above catches this.
- PyJWT raises `jwt.exceptions.ExpiredSignatureError` (a subclass of `PyJWTError`) for expired tokens, which is the same behavior as python-jose's `JWTError`.

---

## Phase 2: Defense in Depth (Exception Handler, Rate Limiting, CORS)

### T1.2.1 — Add global exception handler to backend

**Files to modify:**

- `[backend/main.py](backend/main.py)`

**What to do:**

1. Add imports at top: `from fastapi import Request` and `from fastapi.responses import JSONResponse`
2. After the `app = FastAPI(...)` line (line 86) and before middleware, add:

```python
   @app.exception_handler(Exception)
   async def global_exception_handler(request: Request, exc: Exception):
       logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
       return JSONResponse(
           status_code=500,
           content={"detail": "Internal server error."},
       )
   

```

1. Also add a handler for `RequestValidationError` to return clean 422 responses:

```python
   from fastapi.exceptions import RequestValidationError

   @app.exception_handler(RequestValidationError)
   async def validation_exception_handler(request: Request, exc: RequestValidationError):
       return JSONResponse(
           status_code=422,
           content={"detail": "Validation error.", "errors": exc.errors()},
       )
   

```

**Verification:**

- Create a temporary test endpoint that raises `RuntimeError("test")`. Call it. Expect `{"detail": "Internal server error."}` with status 500. No stack trace in the response body.
- Check server logs — the full traceback should appear in the logs (for debugging), just not in the HTTP response.
- Remove the temporary test endpoint after verifying.

**Risks:**

- The handler must NOT catch `HTTPException` (FastAPI handles those natively with proper status codes). Python's `Exception` handler in FastAPI only catches non-HTTP exceptions. Verify that `HTTPException(404)` still returns 404, not 500.
- The `RequestValidationError` handler still returns the validation errors array (which is useful for the frontend to show field-level errors). This is not a security leak.

---

### T1.2.2 — Add rate limiting middleware

**Files to modify:**

- `[backend/requirements.txt](backend/requirements.txt)`
- `[backend/main.py](backend/main.py)`

**What to do:**

1. Add `slowapi>=0.1.9` to `requirements.txt`.
2. Run `pip install slowapi`.
3. In `main.py`, add the rate limiter setup:

```python
   from slowapi import Limiter, _rate_limit_exceeded_handler
   from slowapi.util import get_remote_address
   from slowapi.errors import RateLimitExceeded

   limiter = Limiter(key_func=get_remote_address, default_limits=["60/minute"])
   app.state.limiter = limiter
   app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
   

```

1. The `default_limits=["60/minute"]` applies to ALL endpoints (the public API 60 req/min requirement).
2. For auth endpoints, apply stricter limits. In `[backend/routers/auth.py](backend/routers/auth.py)`, add decorators to `login_user` and `register_user`:

```python
   from slowapi import Limiter
   from slowapi.util import get_remote_address

   limiter = Limiter(key_func=get_remote_address)

   @router.post("/login", response_model=LoginResponse)
   @limiter.limit("5/minute")
   async def login_user(request: Request, body: LoginRequest, ...):
   

```

   Note: slowapi requires the `request: Request` parameter in the endpoint signature.
6. Apply the same `@limiter.limit("5/minute")` to the `register_user` endpoint.
7. For admin endpoints, apply a higher limit or exempt them. In `[backend/routers/admin.py](backend/routers/admin.py)`, add `@limiter.limit("120/minute")` to the admin router or use `@limiter.exempt` on specific manual-trigger endpoints that the admin panel calls rapidly.

**Important implementation detail:** slowapi's `Limiter` instance must be the same across the app. The recommended pattern is to create the limiter in `main.py` and import it in routers, OR use `request.app.state.limiter`. Use the import approach:

- Create a new file `backend/rate_limit.py`:

```python
  from slowapi import Limiter
  from slowapi.util import get_remote_address

  limiter = Limiter(key_func=get_remote_address, default_limits=["60/minute"])
  

```

- Import from this file in both `main.py` and routers.

**Verification:**

- Start the backend. Call `POST /api/auth/login` 6 times within 60 seconds with any body. The 6th request should return HTTP 429 with a "Rate limit exceeded" message.
- Call any public endpoint (e.g., `GET /api/securities`) 61 times in 60 seconds. The 61st should return 429.
- Call admin endpoints rapidly (simulating admin panel button clicks). They should NOT be rate-limited at 5/min.
- Run `pytest backend/tests/` to ensure no existing tests break.

**Risks:**

- slowapi uses in-memory storage by default. For a single-process deployment this is fine. If running multiple Uvicorn workers, switch to Redis storage: `Limiter(key_func=get_remote_address, storage_uri="redis://localhost:6379")`. Document this for Track 2.
- The `request: Request` parameter must be added to any endpoint that uses `@limiter.limit()`. If it's already present, no change; if not, add it as the first parameter (FastAPI handles dependency injection by type, not position).
- Admin panel rapid requests: the admin router should have a generous limit (120/min) or specific trigger endpoints should be exempt. Test this manually from the admin panel.

---

### T1.2.3 — Make CORS origins configurable via environment variable

**Files to modify:**

- `[backend/main.py](backend/main.py)`

**What to do:**

1. Replace the hardcoded CORS origins block (lines 88-97):

```python
   _default_origins = ["http://localhost:3000", "http://127.0.0.1:3000"]
   _env_origins = os.getenv("ALLOWED_ORIGINS", "")
   cors_origins = (
       [o.strip() for o in _env_origins.split(",") if o.strip()]
       if _env_origins
       else _default_origins
   )

   app.add_middleware(
       CORSMiddleware,
       allow_origins=cors_origins,
       allow_credentials=True,
       allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
       allow_headers=["Authorization", "Content-Type"],
   )
   

```

1. This gives sensible defaults for local dev (localhost:3000) while requiring `ALLOWED_ORIGINS` to be set in production (e.g., `ALLOWED_ORIGINS=https://app.preferredstocktrader.com`).
2. Tighten `allow_methods` from `["*"]` to only the HTTP methods actually used.
3. Tighten `allow_headers` from `["*"]` to only `Authorization` and `Content-Type`.
4. Add `import os` if not already present at the top of the file.

**Verification:**

- Without `ALLOWED_ORIGINS` set, start backend and frontend on localhost. Login and page navigation still work (CORS allows localhost:3000).
- Set `ALLOWED_ORIGINS=https://example.com` and restart. Make a request from `http://localhost:3000` — it should be blocked by CORS (browser console shows CORS error).
- Set `ALLOWED_ORIGINS=http://localhost:3000,https://app.example.com` — both origins work.

**Risks:**

- Setting `ALLOWED_ORIGINS` incorrectly in production will block all frontend requests. The deployment runbook (Track 2) must document this.
- If the frontend is served from a different port during development (e.g., 3001), the developer must update `ALLOWED_ORIGINS` or rely on the default which only includes 3000.

---

## Phase 3: Hardening (Input Validation, Security Headers, Password Policy)

### T1.3.1 — Fix VoteRequest and CreateCommentRequest constraints

**Files to modify:**

- `[backend/routers/comments.py](backend/routers/comments.py)`

**What to do:**

1. Replace the `VoteRequest` class (line 56-57):

```python
   class VoteRequest(BaseModel):
       value: int = Field(..., ge=-1, le=1, description="Vote value: 1 (upvote) or -1 (downvote)")
   

```

   Note: `ge=-1, le=1` allows -1, 0, and 1. The endpoint already validates `value not in (-1, 1)`, but the Pydantic constraint provides defense-in-depth at the parsing layer. Alternatively, use `Literal[-1, 1]` for exactness:

```python
   from typing import Literal

   class VoteRequest(BaseModel):
       value: Literal[-1, 1]
   

```

   The `Literal` approach is preferable as it's exact and removes the need for the runtime check in the endpoint handler (line 278-279). If using `Literal`, remove the redundant check.

1. Fix `CreateCommentRequest.parent_comment_id` (line 53):

```python
   parent_comment_id: int | None = Field(default=None, ge=1)
   

```

**Verification:**

- `POST /api/comments/123/vote` with `{"value": 5}` returns 422 validation error.
- `POST /api/comments/123/vote` with `{"value": 1}` succeeds.
- `POST /api/securities/TEST/comments` with `{"body": "test", "parent_comment_id": -5}` returns 422.
- Run `pytest backend/tests/test_comments_schema.py`.

**Risks:**

- If the frontend sends `value: 0` for "unvote", the `Literal[-1, 1]` will reject it. Check the frontend code for comment voting to verify it only sends -1 or 1. The current backend already rejects 0 at line 278, so this is safe.

---

### T1.3.2 — Input validation audit: portfolio and yield_calc routers

**Files to modify:**

- `[backend/routers/portfolios.py](backend/routers/portfolios.py)`
- `[backend/routers/yield_calc.py](backend/routers/yield_calc.py)`

**What to do in `portfolios.py`:**

1. `PortfolioCreateRequest.description`: add `Field(default=None, max_length=500)`
2. `HoldingCreateRequest.notes`: add `Field(default=None, max_length=500)`
3. `HoldingUpdateRequest.notes`: add `Field(default=None, max_length=500)`

**What to do in `yield_calc.py`:**

1. Add `max_length=50` to all string fields: `distribution_dates`, `fi_type`, `rate_type`, `benchmark_type`, `day_count_convention`
2. Add `ge=0` to: `coupon`, `annual_amount`, `benchmark_rate`, `fixed_rate`, `arrc_value`
3. Add `ge=0` to `min_rate`, `max_rate` (rates cannot be negative in this context)

**Verification:**

- `POST /api/yield-calculator/calculate` with a 10,000-character `fi_type` string returns 422.
- `POST /api/portfolios` with a 10,000-character `description` returns 422.
- Run `pytest backend/tests/test_yield_calculator.py backend/tests/test_portfolios_router.py`.

**Risks:**

- Some yield calculations may theoretically accept negative rates (e.g., negative benchmark). Check if SOFR or other benchmarks have ever been negative — they have not for preferred stock contexts, so `ge=0` is safe.
- Portfolio `shares` field has a custom validator that rejects 0 but allows negative (short positions). Do NOT add `ge=0` to shares — short positions are valid.

---

### T1.3.3 — Input validation audit: admin router models

**Files to modify:**

- `[backend/routers/admin.py](backend/routers/admin.py)`

**What to do:**

1. **SecurityUpdateRequest** — add `max_length` to all string fields:
  - `company_name`: `max_length=255`
  - `common_stock_symbol`: `max_length=20`
  - `cusip`: `max_length=9`
  - `sector`, `sic_classification`, `gics_industry`: `max_length=100`
  - `security_type`, `rate_type`, `fi_type`, `seniority`: `max_length=50`
  - `exchange`: `max_length=20`
  - `distribution_dates`: `max_length=100`
  - Add `ge=0` to `par`, `coupon`, `annual_amount`, `market_cap`
  - Add `ge=1, le=12` to `frequency`
  - Add `ge=0` to `issue_size`
2. **SecurityCreateRequest** — add:
  - `symbol`: `Field(..., min_length=1, max_length=20)`
  - `company_name`: `Field(..., min_length=1, max_length=255)`
3. **CreditRatingsUpdateRequest** — add `max_length=20` to all rating/outlook string fields.
4. **EtfFetchRequest** — add:
  - `etf_symbols`: `Field(default=None, max_length=50)` on the list (limit number of items). Add per-item validation via a validator or `Annotated[str, Field(max_length=20)]`.
5. **NewsOverrideRequest / SecFilingOverrideRequest** — add:
  - `article_id` / `filing_id`: `Field(..., ge=1)`
  - `impact_level`: `Field(..., max_length=20)`
  - `impact_category`: `Field(default=None, max_length=50)`
  - `reason`: `Field(default=None, max_length=500)`
6. **PriceHistoryBackfillRequest** — change `from_date` and `to_date` from `str | None` to `date | None` (use `datetime.date`). This provides automatic date format validation.
7. **CalculationsRunRequest** — add per-item `max_length=20` and list limit.
8. **ScheduleUpdateRequest** — add `Field(..., min_length=5, max_length=100)` to `cron_expression`.

**Verification:**

- `POST /api/admin/securities` with a 10,000-character `symbol` returns 422.
- `PUT /api/admin/securities/TEST` with `cusip` longer than 9 chars returns 422.
- `POST /api/admin/news/override` with `article_id: -1` returns 422.
- Run `pytest backend/tests/test_admin_router.py`.

**Risks:**

- Admin endpoints are already gated behind `is_admin` auth check, so these validations are defense-in-depth. However, they protect against accidental misuse and overly long strings hitting the database.
- Changing `from_date`/`to_date` from `str` to `date` in PriceHistoryBackfillRequest may require frontend/admin panel changes if it sends dates as non-ISO strings. Check the admin panel component that calls this endpoint.

---

### T1.3.4 — Input validation audit: notification preferences and calculations

**Files to modify:**

- `[backend/routers/auth.py](backend/routers/auth.py)`
- `[backend/routers/calculations.py](backend/routers/calculations.py)`

**What to do in `auth.py`:**

1. `NotificationPreferencesUpdate.notify_news_categories`: add a max list length:

```python
   notify_news_categories: list[Annotated[str, Field(max_length=50)]] | None = Field(default=None, max_length=50)
   

```

   Or use a Pydantic `field_validator` to limit list length to 20 items.
2. Same for `notify_sec_categories`.
3. Note: category values are already validated against `ALLOWED_NEWS_CATEGORIES` and `ALLOWED_SEC_CATEGORIES` in the endpoint. The `max_length` on strings adds defense at the parsing layer.

**What to do in `calculations.py`:**

1. `RunCalculationsRequest.symbols`: limit per-item `max_length=20` and list to max 100 items.

**Verification:**

- `PUT /api/auth/notifications` with a list of 1000 categories returns 422 (list too long) or 400 (invalid categories).
- `POST /api/calculations/run` with 200 symbols returns 422.

**Risks:**

- Minimal. These are all additive constraints. The existing frontend sends well-formed payloads.

---

### T1.3.5 — Add security headers middleware

**Files to modify:**

- `[backend/main.py](backend/main.py)`

**What to do:**

1. Add a custom middleware after the CORS middleware:

```python
   from starlette.middleware.base import BaseHTTPMiddleware

   class SecurityHeadersMiddleware(BaseHTTPMiddleware):
       async def dispatch(self, request, call_next):
           response = await call_next(request)
           response.headers["X-Content-Type-Options"] = "nosniff"
           response.headers["X-Frame-Options"] = "DENY"
           response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
           response.headers["Permissions-Policy"] = (
               "camera=(), microphone=(), geolocation=(), payment=()"
           )
           response.headers["X-XSS-Protection"] = "1; mode=block"
           return response

   app.add_middleware(SecurityHeadersMiddleware)
   

```

1. Place this AFTER the CORS middleware addition (middleware is executed in reverse order of registration in Starlette, so this middleware will run after CORS headers are set).

**Verification:**

- `curl -I http://localhost:8000/health` — response headers include all five security headers.
- Verify CORS still works: make a request from the frontend. The `Access-Control-Allow-Origin` header should still be present alongside the security headers.
- Run `pytest backend/tests/` to ensure no tests break.

**Risks:**

- `X-Frame-Options: DENY` prevents the app from being embedded in iframes. This is desired (no iframe embedding needed for a financial research tool).
- If in the future an iframe embed is needed (e.g., for Stripe checkout), `X-Frame-Options` can be relaxed to `SAMEORIGIN`.

---

### T1.3.6 — Align password policy: fix RegisterRequest min_length

**Files to modify:**

- `[backend/routers/auth.py](backend/routers/auth.py)`

**What to do:**

1. Change `RegisterRequest.password` (line 251) from `min_length=8` to `min_length=12` to match the actual `_validate_password_strength` function which enforces 12 characters.
2. Change `PasswordChangeRequest.new_password` (line 261) from `min_length=8` to `min_length=12` for the same reason.
3. The `_validate_password_strength` function itself is already strong (12+ chars, upper, lower, digit, special). No changes needed to the function.

**Verification:**

- `POST /api/auth/register` with an 8-character password (e.g., `"Ab1!Ab1!"`) should now return 422 at the Pydantic layer (before even reaching `_validate_password_strength`).
- `POST /api/auth/register` with `"StrongPass123!"` (14 chars) should succeed.
- Run `pytest backend/tests/test_auth_helpers.py` — password strength tests still pass.

**Risks:**

- None. The actual enforced minimum was already 12 via `_validate_password_strength`. This just aligns the Pydantic schema so API documentation (Swagger/OpenAPI) shows the correct minimum.
- Existing users with passwords shorter than 12 characters can still log in (password length is only checked at registration and password change time, not login time).

---

## Summary of All Files Modified


| Phase   | Step   | Files Modified                                                                                          |
| ------- | ------ | ------------------------------------------------------------------------------------------------------- |
| Phase 1 | T1.1.1 | `backend/auth.py`, `.env`                                                                               |
| Phase 1 | T1.1.2 | `frontend/src/auth.ts`, `frontend/.env.local`                                                           |
| Phase 1 | T1.1.3 | `backend/requirements.txt`                                                                              |
| Phase 1 | T1.1.4 | `backend/auth.py`, `backend/tests/test_auth_helpers.py`                                                 |
| Phase 2 | T1.2.1 | `backend/main.py`                                                                                       |
| Phase 2 | T1.2.2 | `backend/requirements.txt`, `backend/main.py`, `backend/routers/auth.py`, `backend/rate_limit.py` (new) |
| Phase 2 | T1.2.3 | `backend/main.py`                                                                                       |
| Phase 3 | T1.3.1 | `backend/routers/comments.py`                                                                           |
| Phase 3 | T1.3.2 | `backend/routers/portfolios.py`, `backend/routers/yield_calc.py`                                        |
| Phase 3 | T1.3.3 | `backend/routers/admin.py`                                                                              |
| Phase 3 | T1.3.4 | `backend/routers/auth.py`, `backend/routers/calculations.py`                                            |
| Phase 3 | T1.3.5 | `backend/main.py`                                                                                       |
| Phase 3 | T1.3.6 | `backend/routers/auth.py`                                                                               |


## Final Validation Checklist

After all steps are complete, verify the following (maps to the Launch Blocker Checklist):

- `JWT_SECRET` has no fallback default; app refuses to start without it
- `NEXTAUTH_SECRET` has no fallback default; frontend refuses to start without it
- `python-jose` is fully removed; `PyJWT` is installed and all imports updated
- No `from jose` or `import jose` anywhere in the codebase
- Unhandled exceptions return `{"detail": "Internal server error."}` (no stack traces)
- Auth endpoints rate-limited at 5 req/min per IP
- Public API endpoints rate-limited at 60 req/min per IP
- Admin endpoints have generous limits (120 req/min) and are not blocked during rapid use
- CORS origins loaded from `ALLOWED_ORIGINS` env var; defaults to localhost for dev
- `allow_methods` and `allow_headers` are explicit (not `["*"]`)
- All Pydantic request models have `max_length` on string fields
- `VoteRequest.value` is constrained to `Literal[-1, 1]`
- Security headers present on all responses
- `RegisterRequest.password.min_length` is 12 (matches actual policy)
- All existing tests pass: `pytest backend/tests/`
- Frontend login/register/navigation still works end-to-end

