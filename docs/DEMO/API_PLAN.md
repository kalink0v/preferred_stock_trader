# API Plan

> **Purpose of this file**: Complete reference for every planned FastAPI endpoint.
> Any agent implementing or extending `backend/routers/` should use this as the
> authoritative specification. Includes request parameters, response shape, auth
> requirements, caching strategy, and which milestone each endpoint is built in.
>
> Related docs: ARCHITECTURE.md (system overview), DATA_DICTIONARY.md (field definitions)

---

## Table of Contents

1. [Conventions](#conventions)
2. [Health](#1-health)
3. [Securities](#2-securities)
4. [Calculations](#3-calculations)
5. [ETF Holdings](#4-etf-holdings)
6. [Benchmarks](#5-benchmarks)
7. [Dividends](#6-dividends)
8. [News](#7-news)
9. [Calendar](#8-calendar)
10. [Groups](#9-groups)
11. [Yield Calculator](#10-yield-calculator)
12. [Auth](#11-auth)
13. [Portfolios](#12-portfolios)
14. [Saved Screeners](#13-saved-screeners)
15. [SEC Filings](#14-sec-filings)
16. [Admin](#15-admin)
17. [Comments](#16-comments)
18. [Common Stock](#17-common-stock)
19. [Market Breadth](#18-market-breadth)
20. [Economic Calendar](#19-economic-calendar)
21. [Maps](#20-maps)
22. [Jobs (Internal)](#21-jobs-internal)

---

## Conventions

### Base URL

All endpoints are prefixed with `/api/`. FastAPI runs on `http://localhost:8000` in development.

### Authentication

| Level | Meaning | How |
|-------|---------|-----|
| **Public** | No auth required | Any client can call |
| **Auth** | Logged-in user required | `Authorization: Bearer <jwt>` header |
| **Admin** | Admin role required | `Authorization: Bearer <jwt>` + `users.is_admin = true` |

### Common Query Parameters (Screener-style endpoints)

| Parameter | Type | Description |
|-----------|------|-------------|
| `page` | integer | Page number (1-based). Default `1`. |
| `limit` | integer | Rows per page. Default `50`, max `200`. |
| `sort` | string | Column name to sort by (e.g., `cy`, `symbol`). |
| `order` | string | `"asc"` or `"desc"`. Default `"asc"`. |
| `search` | string | Filter by symbol or company name (case-insensitive contains). |

### Standard Error Responses

```json
{ "detail": "Human-readable error message" }
```

| HTTP Status | When |
|-------------|------|
| 400 | Bad request (invalid parameters) |
| 401 | Missing or invalid JWT |
| 403 | Authenticated but insufficient permissions |
| 404 | Resource not found |
| 422 | Request validation error (Pydantic) |
| 500 | Unexpected server error |

### Caching Strategy

Responses that are expensive to compute and don't change per-user are cached in Redis.
Cache keys follow the pattern `api:<endpoint>:<hash-of-params>`.

| Endpoint | TTL | Invalidated When |
|----------|-----|-----------------|
| `GET /api/securities` | 60 seconds | After price update or yield recalculation |
| `GET /api/securities/top` | 60 seconds | After price update or yield recalculation |
| `GET /api/securities/{symbol}` | 60 seconds | After price update for that symbol |
| `GET /api/etf-holdings/{etf_symbol}` | 300 seconds | After daily ETF holdings job runs |
| `GET /api/benchmarks` | 3600 seconds | After daily FRED fetch |
| `GET /api/news` | 900 seconds | After news fetch job runs |

### Router File Locations

```
backend/routers/
  health.py         # Step 4.2
  securities.py     # Steps 7.1, 9.9, 10.7, 23.x
  calculations.py   # Step 11.4
  etf_holdings.py   # Step 22.x
  benchmarks.py     # Step 16.x
  dividends.py      # Step 19.x
  news.py           # Step 24.x
  calendar.py       # Step 25.x
  groups.py         # Step 27.x
  yield_calc.py     # Step 28.x
  auth.py           # Step 31.x
  portfolios.py     # Step 32.x
  screeners.py      # Step 10.x
  edgar.py          # Step 33.x
  admin.py          # Step 34.x
  comments.py       # GET/POST /api/securities/{symbol}/comments, votes, delete
  stocks.py         # GET /api/stocks/{symbol} (common stock data via FMP)
  maps.py           # GET /api/maps/common-stocks
```

---

## 1. Health

**Router**: `backend/routers/health.py` | **Milestone**: 4

### `GET /health`

System health check. Used by Docker, load balancers, and developers to verify the server is running.

- **Auth**: Public
- **Cache**: None

**Response** `200 OK`:
```json
{
  "status": "ok",
  "version": "1.0.0",
  "timestamp": "2026-02-26T14:30:00Z"
}
```

---

### `GET /api/test`

Development-only endpoint. Returns a simple message and timestamp to verify frontend-backend connectivity.

- **Auth**: Public
- **Cache**: None
- **Built in**: Step 5.2

**Response** `200 OK`:
```json
{
  "message": "Hello from the backend!",
  "timestamp": "2026-02-26T14:30:00Z"
}
```

---

## 2. Securities

**Router**: `backend/routers/securities.py` | **Milestone**: 7+

The core data endpoints. Returns securities joined with their latest prices and calculated metrics.

---

### `GET /api/securities/top`

Returns ranked lists for the homepage dashboard widgets (Top Gainers, Top Losers, Highest Yield, Unusual Volume).

- **Auth**: Public
- **Cache**: Redis, 60s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `category` | string | Required. One of: `"gainers"`, `"losers"`, `"highest_yield"`, `"unusual_volume"`. |
| `limit` | integer | Max results. Default `5`. |

**Response** `200 OK`:
```json
{
  "category": "gainers",
  "data": [
    { "symbol": "ABRpD", "company_name": "...", "last": 17.45, "change_pct": 3.25, "cy": 9.13, "volume": 25000, "avg_volume_10d": 10000 }
  ]
}
```

**Category logic**:

| Category | Sort | Filter |
|----------|------|--------|
| `gainers` | `change_pct DESC` | `change_pct > 0` |
| `losers` | `change_pct ASC` | `change_pct < 0` |
| `highest_yield` | `cy DESC` | `cy > 0` |
| `unusual_volume` | `volume / avg_volume_10d DESC` | `volume > 3 × avg_volume_10d` |

---

### `GET /api/securities`

Paginated list of all securities with price and yield data. Powers the Screener page AG Grid.

- **Auth**: Public (Free users see limited columns. Column gating is handled on the frontend.)
- **Cache**: Redis, 60s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `page` | integer | Page number (1-based). Default `1`. |
| `limit` | integer | Rows per page. Default `50`, max `200`. |
| `sort` | string | Column to sort by. Any field in the response object is valid. Default `symbol`. |
| `order` | string | `"asc"` or `"desc"`. Default `"asc"`. |
| `search` | string | Filter by symbol or company name. |
| `sector` | string | Filter by exact sector value (e.g., `"MORTGAGE"`). |
| `security_type` | string | Filter by security type (e.g., `"Traditional Preferred Stock, PFD"`). |
| `rate_type` | string | Filter by canonical rate category (`"Fix"`, `"Float"`, `"Fix-Float"`, `"Fix-Reset"`, `"Special"`). |
| `fi_type` | string | Filter by `"Fixed"`, `"Fixed-to-Float"`, or `"Floating"`. |
| `exchange` | string | Filter by `"XNYS"` or `"XNAS"`. |
| `min_cy` | float | Minimum current yield (%). |
| `max_cy` | float | Maximum current yield (%). |
| `min_ytw` | float | Minimum yield to worst (%). |
| `is_cumulative` | boolean | Filter cumulative/non-cumulative. |
| `is_suspended` | boolean | Filter by dividend suspension status. |
| `call_date_before` | date | Filter: call date on or before this date (`YYYY-MM-DD`). |
| `call_date_after` | date | Filter: call date on or after this date. |
| `has_maturity` | boolean | `true` = only securities with a maturity date (baby bonds, ETDs). |
| `common_stock` | string | Filter securities by parent company common stock symbol (e.g., `"ABR"`). |

**Response** `200 OK`:
```json
{
  "total": 693,
  "page": 1,
  "limit": 50,
  "pages": 14,
  "data": [
    {
      "symbol": "ABRpD",
      "company_name": "Arbor Realty Trust, Inc. 6.375% Series D...",
      "sector": "MORTGAGE",
      "security_type": "Traditional Preferred Stock, PFD",
      "rate_type": "Fix",
      "fi_type": "Fixed",
      "exchange": "XNYS",
      "par": 25.0,
      "coupon": 6.375,
      "annual_amount": 1.5938,
      "frequency": 4,
      "call_date": "2026-06-02",
      "maturity_date": null,
      "is_cumulative": true,
      "is_suspended": false,
      "seniority": "Junior Subordinated",
      "ipo_date": "2021-05-25",
      "last": 17.45,
      "net_change": -0.03,
      "change_pct": -0.1716,
      "volume": 2579,
      "close": 17.48,
      "avg_volume_10d": 10079.74,
      "accumulated_dividend": 0.1119,
      "last_stripped": 17.3381,
      "par_stripped_pct": 69.35,
      "cy": 9.1335,
      "cy_div": 9.1324,
      "cy_stripped": 9.1925,
      "current_annual_amount": 1.5938,
      "ytc_simple": 172.9221,
      "ytc_xirr": 317.3047,
      "ytc30": 44.6774,
      "dividends_until_call": 0.5429,
      "years_until_call": 0.2682,
      "ytm_simple": null,
      "ytm_xirr": null,
      "dividends_until_maturity": null,
      "years_until_maturity": null,
      "yt30": 543.9376,
      "dividends_until_30": 0.2462,
      "ytw": 9.1398,
      "etf_volume_pct": null
    }
  ]
}
```

---

### `GET /api/securities/{symbol}`

Full detail record for a single security. Returns all fields including ETF holdings, credit ratings, and dividend history.

- **Auth**: Public
- **Cache**: Redis, 60s TTL

**Path Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `symbol` | string | Security ticker (e.g., `ABRpD`). Case-insensitive. |

**Response** `200 OK`:
```json
{
  "symbol": "ABRpD",
  "company_name": "...",
  "cik": "1253986",
  "common_stock_symbol": "ABR",
  "cusip": "38923876",
  "figi": "BBG0116Z9JS1",
  "sector": "MORTGAGE",
  "sic_classification": "Real Estate",
  "gics_industry": "REIT - Mortgage",
  "par": 25.0,
  "coupon": 6.375,
  "annual_amount": 1.5938,
  "is_tax_deductible": false,
  "seniority": "Junior Subordinated",
  "ipo_date": "2021-05-25",
  "security_type": "Traditional Preferred Stock, PFD",
  "fi_type": "Fixed",
  "issue_size": 9200000,
  "exchange": "XNYS",
  "call_date": "2026-06-02",
  "maturity_date": null,
  "is_cumulative": true,
  "is_suspended": false,
  "distribution_dates": "1/30, 4/30, 7/30 & 10/30",
  "frequency": 4,
  "price": { "last": 17.45, "close": 17.48, "net_change": -0.03, "change_pct": -0.1716, "volume": 2579, "avg_volume_10d": 10079.74, "bid": 17.44, "ask": 17.52, "high_52w": 20.50, "low_52w": 16.10, "fetched_at": "2026-02-26T14:00:00Z" },
  "calculated": { "cy": 9.1335, "ytw": 9.1398, "ytc_xirr": 317.3047, "ytm_xirr": null, "accumulated_dividend": 0.1119, "last_stripped": 17.3381 },
  "floating_rate_params": null,
  "credit_ratings": { "sp_rating": null, "moodys_rating": null, "fitch_rating": null },
  "recent_dividends": [
    { "ex_date": "2026-01-15", "payment_date": "2026-01-30", "amount": 0.3984, "declared_date": null }
  ],
  "etf_holdings": [
    { "etf_symbol": "PFF", "shares": 698884, "weight_pct": 7.5966, "market_value": 12195525.80, "delta_10d": null, "snapshot_date": "2026-02-24" }
  ],
  "earnings": { "eps_report_date": "2024-03-19", "eps": null, "eps_estimated": null, "eps_surprise": null, "next_report_date": null }
}
```

**Response** `404 Not Found` if symbol does not exist.

---

### `GET /api/securities/search`

Lightweight symbol/name search for the global header search bar and autocomplete inputs (e.g., Portfolio "Add Position", Yield Calculator "Load from Symbol"). Returns both preferred/ETD/CONV securities **and** common stock parent tickers in a single ranked list.

- **Auth**: Public
- **Cache**: None (fast query, no cache needed)

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `q` | string | Search term. Matches symbol prefix or company name (contains). Min 2 characters. |
| `limit` | integer | Max results. Default `10`, max `20`. |

**Response** `200 OK`:
```json
[
  {
    "symbol": "ABRpD",
    "company_name": "Arbor Realty Trust, Inc. 6.375% Series D...",
    "sector": "MORTGAGE",
    "result_type": "preferred",
    "fi_type": "PFD",
    "rate_type": "Fix",
    "cy": 7.23,
    "is_suspended": false
  },
  {
    "symbol": "ABR",
    "company_name": "Arbor Realty Trust",
    "sector": "MORTGAGE",
    "result_type": "common",
    "fi_type": null,
    "rate_type": null,
    "cy": null,
    "is_suspended": false
  }
]
```

**`result_type`** values:
- `"preferred"` — preferred stock, baby bond, or convertible security from the `securities` table
- `"common"` — parent company common stock ticker (derived from `securities.common_stock_symbol`)

**`fi_type`** values (preferred only): `"PFD"` · `"ETD"` · `"CONV"` · `null`

**`rate_type`** values (preferred only): `"Fix"` · `"Float"` · `"Fix-Float"` · `"Fix-Reset"` · `"Special"` · `null`

**`is_suspended`**: `true` when the security's dividend is suspended. The frontend renders the CY in red with strikethrough and shows a "Suspended" badge.

**Sorting**: Symbol-prefix matches rank first; within the same rank, preferred securities sort before common stocks, then alphabetically by symbol. Common stock company names are cleaned of coupon/series suffixes (e.g. "Arbor Realty Trust 6.375% Series D…" → "Arbor Realty Trust").

---

## 3. Calculations

**Router**: `backend/routers/calculations.py` | **Milestone**: 11+

Triggers batch yield recalculations. Not called by users directly — called by scheduled jobs and the admin panel.

---

### `POST /api/calculations/run`

Trigger a full recalculation of all yield metrics for all (or specified) securities. Writes results to `calculated_metrics`.

- **Auth**: Admin
- **Cache**: Invalidates all screener caches after completion

**Request Body**:
```json
{
  "symbols": ["ABRpD", "ABRpE"],
  "force": false
}
```

| Field | Type | Required | Description |
|-------|------|----------|-------------|
| `symbols` | array of strings | No | If provided, recalculate only these symbols. If omitted, recalculate all. |
| `force` | boolean | No | If `true`, recalculate even if data hasn't changed since last run. Default `false`. |

**Response** `200 OK`:
```json
{
  "status": "completed",
  "symbols_processed": 693,
  "symbols_failed": 0,
  "elapsed_seconds": 14.2,
  "calculated_at": "2026-02-26T14:35:00Z"
}
```

---

### `GET /api/calculations/status`

Check the status of the last calculation run.

- **Auth**: Admin
- **Cache**: None

**Response** `200 OK`:
```json
{
  "last_run_at": "2026-02-26T14:35:00Z",
  "symbols_total": 693,
  "symbols_with_stale_calculations": 12,
  "oldest_calculation": "2026-02-26T08:00:00Z"
}
```

---

## 4. ETF Holdings

**Router**: `backend/routers/etf_holdings.py` | **Milestone**: 22

---

### `GET /api/etf-holdings/{etf_symbol}`

Holdings list for a specific ETF on a given date. Powers the ETF Holdings page.

- **Auth**: Public (page visible to all; full data requires Basic+ subscription. Free users see a message prompting upgrade.)
- **Cache**: Redis, 300s TTL

**Path Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `etf_symbol` | string | One of the 14 ETF tickers (e.g., `PFF`). Case-insensitive. |

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `date` | date | Snapshot date (`YYYY-MM-DD`). Defaults to most recent available. |
| `sort` | string | Column to sort by. Default `weight_pct`. |
| `order` | string | `"asc"` or `"desc"`. Default `"desc"`. |

**Response** `200 OK`:
```json
{
  "etf_symbol": "PFF",
  "snapshot_date": "2026-02-24",
  "total_holdings": 448,
  "data": [
    {
      "symbol": "ABRpD",
      "company_name": "Arbor Realty Trust, Inc. 6.375% Series D...",
      "sector": "MORTGAGE",
      "shares": 698884,
      "weight_pct": 7.5966,
      "market_value": 12195525.80,
      "delta_10d": null,
      "last": 17.45,
      "cy": 9.1335
    }
  ]
}
```

**Response** `404 Not Found` if ETF symbol is not one of the 14 tracked ETFs.

---

### `GET /api/etf-holdings/{etf_symbol}/dates`

List available snapshot dates for an ETF (for the date picker on the ETF Holdings page).

- **Auth**: Public (same gating as above)
- **Cache**: Redis, 3600s TTL

**Response** `200 OK`:
```json
{
  "etf_symbol": "PFF",
  "available_dates": ["2026-02-24", "2026-02-21", "2026-02-20", "..."]
}
```

---

### `GET /api/etf-holdings/{etf_symbol}/compare`

Compare holdings between two dates. Returns securities that were added, removed, or changed in weight.

- **Auth**: Public (same gating as above)
- **Cache**: None

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `date_from` | date | Earlier date (`YYYY-MM-DD`). Required. |
| `date_to` | date | Later date (`YYYY-MM-DD`). Required. |

**Response** `200 OK`:
```json
{
  "etf_symbol": "PFF",
  "date_from": "2026-01-01",
  "date_to": "2026-02-24",
  "added": [{ "symbol": "XYZpA", "shares": 50000, "weight_pct": 0.12 }],
  "removed": [{ "symbol": "OLDpB", "last_shares": 30000 }],
  "changed": [
    { "symbol": "ABRpD", "shares_from": 650000, "shares_to": 698884, "shares_delta": 48884, "weight_delta": 0.52 }
  ]
}
```

---

## 5. Benchmarks

**Router**: `backend/routers/benchmarks.py` | **Milestone**: 16

---

### `GET /api/benchmarks`

Current values of all tracked benchmark rates. Used in Screener (Benchmark Rate column) and floating-rate calculations.

- **Auth**: Public
- **Cache**: Redis, 3600s TTL

**Response** `200 OK`:
```json
{
  "fetched_at": "2026-02-26T07:05:00Z",
  "rates": [
    { "benchmark_type": "SOFR3M", "rate_value": 4.3168, "rate_date": "2026-02-25" },
    { "benchmark_type": "SOFR", "rate_value": 4.3050, "rate_date": "2026-02-25" },
    { "benchmark_type": "T5Y", "rate_value": 4.1200, "rate_date": "2026-02-25" },
    { "benchmark_type": "T10Y", "rate_value": 4.4500, "rate_date": "2026-02-25" }
  ]
}
```

---

### `GET /api/benchmarks/{benchmark_type}/history`

Historical rate values for charting on the homepage dashboard.

- **Auth**: Public
- **Cache**: Redis, 3600s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `days` | integer | How many days of history to return. Default `90`, max `365`. |

**Response** `200 OK`:
```json
{
  "benchmark_type": "SOFR3M",
  "data": [
    { "date": "2026-02-25", "rate_value": 4.3168 },
    { "date": "2026-02-24", "rate_value": 4.3200 }
  ]
}
```

---

## 6. Dividends

**Router**: `backend/routers/dividends.py` | **Milestone**: 19

---

### `GET /api/dividends/{symbol}`

Dividend history for a single security.

- **Auth**: Public
- **Cache**: Redis, 300s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `limit` | integer | Number of recent dividend events to return. Default `12`. |

**Response** `200 OK`:
```json
{
  "symbol": "ABRpD",
  "frequency": 4,
  "annual_amount": 1.5938,
  "dividends": [
    { "ex_date": "2026-01-15", "payment_date": "2026-01-30", "amount": 0.3984, "declared_date": null },
    { "ex_date": "2025-10-15", "payment_date": "2025-10-30", "amount": 0.3984, "declared_date": null }
  ]
}
```

---

### `GET /api/dividends/upcoming`

All upcoming ex-dividend events within a date range. Powers the homepage "Nearest Ex-Dividend" widget and Calendar page.

- **Auth**: Public
- **Cache**: Redis, 300s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `days_ahead` | integer | Look ahead this many days. Default `30`. |
| `limit` | integer | Max results. Default `50`. |

**Response** `200 OK`:
```json
{
  "data": [
    { "symbol": "ABRpD", "company_name": "...", "ex_date": "2026-04-15", "days_to_ex": 48, "amount": 0.3984, "cy": 9.13 }
  ]
}
```

---

## 7. News

**Router**: `backend/routers/news.py` | **Milestone**: 24

---

### `GET /api/news`

Paginated list of financial news articles served from the `news_articles` DB table. Used by both the full News page and the inline news preview on the Security Detail page. Articles are fetched from FMP every 5 minutes and classified by publisher section. Each article includes `related_securities`: preferred/ETD/convertible tickers whose parent company (`common_stock_symbol`) matches one of the article's `tagged_symbols` (common stock symbols from FMP).

- **Auth**: Public
- **Cache**: Redis, 300s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `page` | integer | Page number. Default `1`. |
| `limit` | integer | Articles per page. Default `20`. Max `100`. |
| `section` | string | Publisher section slug: `seekingalpha`, `press_releases`, `analysis`, `youtube`, `other`. Omit for all. |
| `symbol` | string | Filter to articles whose `tagged_symbols` array contains this symbol (common or preferred; filter is on stored common-stock tags). |

**Response** `200 OK`:
```json
{
  "total": 245,
  "page": 1,
  "limit": 20,
  "pages": 13,
  "data": [
    {
      "id": 1,
      "headline": "Arbor Realty Trust Declares Preferred Stock Dividends",
      "summary": "Arbor Realty Trust announced quarterly dividends...",
      "source_name": "globenewswire.com",
      "source_url": "https://...",
      "published_at": "2026-02-15T12:00:00Z",
      "tagged_symbols": ["ABR"],
      "publisher_section": "press_releases",
      "related_securities": [
        { "symbol": "ABRpD", "company_name": "Arbor Realty Trust Inc", "security_type": "Traditional Preferred Stock", "fi_type": "PFD" },
        { "symbol": "ABRpE", "company_name": "Arbor Realty Trust Inc", "security_type": "Traditional Preferred Stock", "fi_type": "PFD" }
      ]
    }
  ]
}
```

- `tagged_symbols`: common stock symbols from FMP (one per article from FMP's `symbol` field).
- `related_securities`: joined from `securities` where `common_stock_symbol` is in `tagged_symbols`; used by the UI to show PFD/ETD/CONV chips.
- Security Detail preview usage: `GET /api/news?symbol={symbol}&limit=5`.

**Publisher section slugs**:

| Slug | Publishers |
|------|-----------|
| `seekingalpha` | `seekingalpha.com` |
| `press_releases` | `businesswire.com`, `prnewswire.com`, `globenewswire.com` |
| `analysis` | `zacks.com`, `fool.com`, `barrons.com`, `benzinga.com`, `feeds.benzinga.com`, `marketwatch.com`, `reuters.com`, `finance.yahoo.com` |
| `youtube` | `youtube.com` |
| `other` | Everything else (shown in All News only) |

**Impact classification fields** (added in Milestone 39):

| Field | Type | Description |
|-------|------|-------------|
| `impact_level` | string\|null | `"high"`, `"medium"`, `"low"`, or `null` (unclassified) |
| `impact_category` | string\|null | e.g. `dividend_suspension`, `redemption_notice`, `credit_downgrade`, `earnings_coverage` |
| `impact_reason` | string\|null | One-sentence LLM explanation |
| `affected_preferred_tickers` | string[] | Validated preferred/ETD tickers mentioned |
| `expected_price_move` | string\|null | e.g. `"-3-5%"`, `"neutral"`, `"unknown"` |

Additional query parameters for impact filtering:

| Parameter | Type | Description |
|-----------|------|-------------|
| `impact` | string | Filter by level(s): `"high"`, `"medium"`, `"low"`, `"high,medium"` |
| `market_moving` | boolean | Shortcut for `impact=high,medium` |

---

### `GET /api/news/market-moving`

Returns only high and medium impact articles, most recent first. Used by homepage and Security Detail page Market-Moving widgets. (Milestone 39.16)

- **Auth**: Public
- **Cache**: 60s

| Parameter | Type | Description |
|-----------|------|-------------|
| `page` | integer | Default `1` |
| `limit` | integer | Default `20`, max `100` |
| `symbol` | string | Filter by preferred or common-stock ticker |

---

### `GET /api/news/chart-markers`

Returns high-impact + earnings-coverage event markers for a symbol, formatted for overlaying on Lightweight Charts price charts. Combines news articles and SEC filing classifications into a single sorted list. (Milestone 39.27, extended 39.40)

- **Auth**: Public
- **Cache**: `Cache-Control: max-age=120`

| Parameter | Type | Description |
|-----------|------|-------------|
| `symbol` | string | **Required.** Preferred or common-stock ticker |
| `from_date` | string | ISO date lower bound (YYYY-MM-DD), inclusive |
| `to_date` | string | ISO date upper bound (YYYY-MM-DD), inclusive |

**Response** `200 OK`:
```json
{
  "markers": [
    {
      "date": "2026-02-19",
      "impact_level": "medium",
      "impact_category": "earnings_coverage",
      "headline": "10-K: Earnings Coverage",
      "reason": "Annual report — review for dividend coverage and payout ratios.",
      "expected_price_move": "unknown",
      "source_url": "https://www.sec.gov/...",
      "source_name": "SEC EDGAR",
      "article_id": -1444,
      "affected_tickers": [],
      "source_type": "sec_filing",
      "form_type": "10-K"
    },
    {
      "date": "2026-02-20",
      "impact_level": "medium",
      "impact_category": "earnings_coverage",
      "headline": "AGM Q4 2025 Earnings Call Transcript",
      "reason": "Earnings call transcript covering Q4 2025 results.",
      "expected_price_move": "unknown",
      "source_url": "https://seekingalpha.com/...",
      "source_name": "seekingalpha.com",
      "article_id": 12345,
      "affected_tickers": [],
      "source_type": "news",
      "form_type": null
    }
  ]
}
```

- `source_type`: `"news"` or `"sec_filing"`
- `article_id`: positive for news articles, negative (= `-id`) for SEC filing classification rows to avoid collision
- Includes: `impact_level = "high"` events of any category, plus `impact_level = "medium"` events where category is `earnings_coverage` or `earnings_transcript`

---

## 8. Calendar

**Router**: `backend/routers/dashboard.py` (shared with dashboard; calendar endpoints added in Milestone 25)
**Milestone**: 25

---

### `GET /api/calendar/dividends`

All ex-dividend events within a calendar month. Powers the Dividend Calendar accordion tab.

- **Auth**: Public
- **Cache**: Redis, 300s TTL (planned)

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `year` | integer | Year (e.g., `2026`). Required. |
| `month` | integer | Month 1–12. Required. |

**Response** `200 OK`:
```json
{
  "year": 2026,
  "month": 4,
  "events": {
    "2026-04-15": [
      { "symbol": "ABRpD", "amount": 0.3984, "cy": 9.13, "frequency": "Quarterly" },
      { "symbol": "ABRpE", "amount": 0.3906, "cy": 9.00, "frequency": "Quarterly" }
    ],
    "2026-04-01": [
      { "symbol": "ACGLN", "amount": 0.5000, "cy": 6.25, "frequency": "Monthly" }
    ]
  }
}
```

Notes:
- Only dates that have at least one event appear as keys.
- `frequency` is mapped from the DB integer: `1`→Annual, `2`→Semi-Annual, `4`→Quarterly, `12`→Monthly.

---

### `GET /api/calendar/earnings/month`

Parent company earnings events within a calendar month. Powers the Earnings Calendar accordion tab.

- **Auth**: Public
- **Cache**: Redis, 3600s TTL (planned)

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `year` | integer | Year. Required. |
| `month` | integer | Month 1–12. Required. |

**Response** `200 OK`:
```json
{
  "year": 2026,
  "month": 4,
  "events": {
    "2026-04-22": [
      {
        "common_stock_symbol": "ABR",
        "company_name": "Arbor Realty Trust",
        "sector": "MORTGAGE",
        "gics_industry": "Mortgage Real Estate Investment Trusts (REITs)",
        "next_eps_estimated": 0.42,
        "last_eps": 0.38,
        "eps_surprise": -3.21,
        "preferred_count": 3,
        "preferred_symbols": ["ABRpD", "ABRpE", "ABRpF"]
      }
    ]
  }
}
```

Notes:
- `company_name` is cleaned of preferred-stock suffixes (e.g. "9.00% Series A Cumulative Redeemable...") via regex.
- `sector` and `gics_industry` come from the `securities` table; may be `null` if not populated.
- `last_eps` / `eps_surprise` come from `securities.eps` / `securities.eps_surprise`; `null` if not available.
- `eps_surprise` is expressed as a percentage: `((actual − estimated) / |estimated|) × 100`.
- `preferred_count` is the number of preferred/ETD issues in our DB for this common stock.
- Only dates with at least one event appear as keys.

---

### `GET /api/calendar/earnings` *(dashboard widget — unchanged)*

Upcoming earnings for the homepage widget (limit-based, not month-scoped). See dashboard section.

---

## 9. Groups

**Router**: `backend/routers/groups.py` | **Milestone**: 27

---

### `GET /api/groups`

Aggregate statistics for all securities grouped by a dimension.

- **Auth**: Public
- **Cache**: Redis, 120s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `by` | string | Grouping dimension. Required. One of: `"sector"`, `"gics_industry"`, `"security_type"`, `"fi_type"`, `"seniority"`, `"exchange"`, `"sp_rating_bucket"`, `"benchmark_type"`. |

**Response** `200 OK` (example: `by=sector`):
```json
{
  "group_by": "sector",
  "data": [
    {
      "group_value": "MORTGAGE",
      "count": 87,
      "avg_cy": 8.92,
      "avg_ytw": 9.15,
      "avg_last": 21.40,
      "avg_par_stripped_pct": 85.6,
      "total_market_cap": 4200000000
    },
    {
      "group_value": "BANKING",
      "count": 142,
      "avg_cy": 6.75,
      "avg_ytw": 7.10,
      "avg_last": 23.80,
      "avg_par_stripped_pct": 95.2,
      "total_market_cap": 12600000000
    }
  ]
}
```

---

## 10. Yield Calculator

**Router**: `backend/routers/yield_calc.py` | **Milestone**: 28

Stateless calculation endpoint. Takes raw security parameters and returns all yield metrics. Does not read from or write to the database.

---

### `POST /api/yield-calculator/calculate`

Calculate all yield metrics for given inputs. Used by the interactive Yield Calculator page.

- **Auth**: Auth (basic tier+)
- **Cache**: None (user input, no caching)

**Request Body**:
```json
{
  "last_price": 17.45,
  "par": 25.0,
  "annual_amount": 1.5938,
  "frequency": 4,
  "fi_type": "Fixed",
  "call_date": "2026-06-02",
  "maturity_date": null,
  "distribution_dates": "1/30, 4/30, 7/30 & 10/30",
  "benchmark_type": null,
  "benchmark_spread": null,
  "arrc_value": null,
  "min_rate": null,
  "max_rate": null,
  "is_pro_rata": false
}
```

**Response** `200 OK`:
```json
{
  "cy": 9.1335,
  "cy_stripped": 9.1925,
  "accumulated_dividend": 0.1119,
  "last_stripped": 17.3381,
  "par_stripped_pct": 69.35,
  "ytc_simple": 172.9221,
  "ytc_xirr": 317.3047,
  "ytc30": 44.6774,
  "dividends_until_call": 0.5429,
  "years_until_call": 0.2682,
  "ytm_simple": null,
  "ytm_xirr": null,
  "yt30": 543.9376,
  "ytw": 9.1398,
  "cash_flows": [
    { "date": "2026-04-30", "amount": 0.3984, "type": "dividend" },
    { "date": "2026-06-02", "amount": 25.0, "type": "redemption" }
  ]
}
```

---

## 11. Auth

**Router**: `backend/routers/auth.py` | **Milestone**: 31

---

### `POST /api/auth/register`

Create a new user account.

- **Auth**: Public
- **Cache**: None

**Request Body**:
```json
{
  "email": "user@example.com",
  "password": "strongpassword123",
  "display_name": "John"
}
```

**Response** `201 Created`:
```json
{
  "id": 42,
  "email": "user@example.com",
  "display_name": "John",
  "subscription_tier": "free"
}
```

**Response** `400 Bad Request` if email already exists.

---

### `POST /api/auth/login`

Authenticate a user and return a JWT.

- **Auth**: Public
- **Cache**: None

**Request Body**:
```json
{
  "email": "user@example.com",
  "password": "strongpassword123"
}
```

**Response** `200 OK`:
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": {
    "id": 42,
    "email": "user@example.com",
    "display_name": "John",
    "subscription_tier": "free",
    "is_admin": false
  }
}
```

**Response** `401 Unauthorized` if credentials are wrong.

---

### `GET /api/auth/me`

Get the currently authenticated user's profile.

- **Auth**: Auth

**Response** `200 OK`:
```json
{
  "id": 42,
  "email": "user@example.com",
  "display_name": "John",
  "subscription_tier": "basic",
  "is_admin": false,
  "subscription_valid_until": "2027-02-26T00:00:00Z"
}
```

---

## 12. Portfolios

**Router**: `backend/routers/portfolios.py` | **Milestone**: 32

All portfolio endpoints require authentication. Users can only access their own portfolios.

---

### `GET /api/portfolios`

List all portfolios for the authenticated user.

- **Auth**: Auth

**Response** `200 OK`:
```json
[
  { "id": 1, "name": "Income Portfolio", "description": "High yield picks", "holding_count": 12, "total_value": 54320.00, "total_annual_income": 4815.00, "created_at": "2026-01-01T00:00:00Z" }
]
```

---

### `POST /api/portfolios`

Create a new portfolio.

- **Auth**: Auth

**Request Body**:
```json
{ "name": "Income Portfolio", "description": "High yield picks" }
```

**Response** `201 Created`:
```json
{ "id": 1, "name": "Income Portfolio", "description": "High yield picks", "created_at": "2026-02-26T14:00:00Z" }
```

---

### `GET /api/portfolios/{portfolio_id}`

Get full portfolio detail with all holdings and computed metrics.

- **Auth**: Auth (must own portfolio)

**Response** `200 OK`:
```json
{
  "id": 1,
  "name": "Income Portfolio",
  "total_value": 54320.00,
  "total_cost": 51000.00,
  "unrealized_pnl": 3320.00,
  "unrealized_pnl_pct": 6.51,
  "total_annual_income": 4815.00,
  "weighted_avg_cy": 8.86,
  "holdings": [
    {
      "symbol": "ABRpD",
      "company_name": "...",
      "shares": 200,
      "cost_basis_per_share": 17.20,
      "current_price": 17.45,
      "current_value": 3490.00,
      "unrealized_pnl": 50.00,
      "unrealized_pnl_pct": 1.45,
      "annual_income": 318.76,
      "cy": 9.13
    }
  ]
}
```

---

### `POST /api/portfolios/{portfolio_id}/holdings`

Add a position to a portfolio.

- **Auth**: Auth

**Request Body**:
```json
{ "symbol": "ABRpD", "shares": 200, "cost_basis_per_share": 17.20, "notes": "Bought on dip" }
```

**Response** `201 Created`: Returns the created holding object.

---

### `PUT /api/portfolios/{portfolio_id}/holdings/{holding_id}`

Update a position (shares or cost basis).

- **Auth**: Auth

**Request Body**:
```json
{ "shares": 250, "cost_basis_per_share": 17.10 }
```

**Response** `200 OK`: Returns the updated holding object.

---

### `DELETE /api/portfolios/{portfolio_id}/holdings/{holding_id}`

Remove a position from a portfolio.

- **Auth**: Auth

**Response** `204 No Content`

---

### `DELETE /api/portfolios/{portfolio_id}`

Delete an entire portfolio and all its holdings.

- **Auth**: Auth

**Response** `204 No Content`

---

### `GET /api/portfolios/{portfolio_id}/export`

Export portfolio holdings as a CSV file.

- **Auth**: Auth

**Response** `200 OK` with `Content-Type: text/csv` and `Content-Disposition: attachment; filename="portfolio.csv"`.

---

## 13. Saved Screeners

**Router**: `backend/routers/screeners.py` | **Milestone**: 10+

Users can save and reload screener configurations (filters, column visibility, sort order).

---

### `GET /api/screeners`

List all saved screeners for the authenticated user.

- **Auth**: Auth

**Response** `200 OK`:
```json
[
  { "id": 1, "name": "High Yield BBs", "created_at": "2026-02-01T00:00:00Z", "updated_at": "2026-02-15T00:00:00Z" }
]
```

---

### `POST /api/screeners`

Save a new screener configuration.

- **Auth**: Auth

**Request Body**:
```json
{
  "name": "High Yield BBs",
  "filter_config": { "cy": { "filterType": "number", "type": "greaterThan", "filter": 8 } },
  "column_config": [{ "colId": "symbol", "width": 100, "hide": false }],
  "sort_config": [{ "colId": "cy", "sort": "desc" }]
}
```

**Response** `201 Created`: Returns the created screener object with `id`.

---

### `PUT /api/screeners/{screener_id}`

Update an existing saved screener.

- **Auth**: Auth (must own screener)

**Request Body**: Same shape as POST (partial updates accepted).

**Response** `200 OK`: Returns the updated screener object.

---

### `DELETE /api/screeners/{screener_id}`

Delete a saved screener.

- **Auth**: Auth (must own screener)

**Response** `204 No Content`

---

## 14. SEC Filings

**Router**: `backend/routers/edgar.py` | **Milestone**: 33

---

### `GET /api/edgar/filings`

Search SEC EDGAR filings by company symbol or CIK. Used by both the full SEC Filings page and the inline filings preview on the Security Detail page.

- **Auth**: Public
- **Cache**: Redis, 3600s TTL (filings don't change often)

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `symbol` | string | Security or common stock symbol. Will resolve CIK automatically. |
| `cik` | string | Direct CIK lookup (alternative to symbol). |
| `type` | string | Filter by filing type (e.g., `"8-K"`, `"10-K"`, `"10-Q"`, `"S-3"`). |
| `limit` | integer | Max results. Default `20`. |

**Response** `200 OK`:
```json
{
  "query_symbol": "ABRpD",
  "resolved_symbol": "ABR",
  "company_name": "Arbor Realty Trust Inc",
  "cik": "1253986",
  "filings": [
    {
      "filing_type": "8-K",
      "filed_at": "2026-02-15",
      "accepted_at": "2026-02-15T09:01:40Z",
      "description": "Dividend declaration",
      "edgar_url": "https://www.sec.gov/Archives/edgar/data/1253986/..."
    }
  ]
}
```

- Security Detail preview usage: `GET /api/edgar/filings?symbol={symbol}&limit=5`.

---

## 15. Admin

**Router**: `backend/routers/admin.py` | **Milestone**: 34

Admin endpoints are protected by authenticated bearer-token auth and `users.is_admin = true`. Requests without a valid token receive `401 Unauthorized`; authenticated non-admin users receive `403 Forbidden`.

---

### `GET /api/admin/etf-holdings/status`

Returns holdings status for every scraper-sourced ETF (PFF, PGX, PGF, VRP, etc.): expected date, latest date, row count, and whether a fetch is currently running.

- **Auth**: Admin bearer token

**Response** `200 OK`: `{ "today", "expected_date", "etfs": [ { "etf_symbol", "source", "is_current", "expected_date", "latest_date", "row_count", "is_running" }, ... ] }`

---

### `POST /api/admin/etf-holdings/fetch`

Trigger a background ETF holdings fetch for the requested symbols (or all scraper ETFs if body omitted).

- **Auth**: Admin bearer token
- **Request Body**: `{ "etf_symbols": ["PFF", "PGX"] }` (optional)

**Response** `200 OK`: `{ "triggered", "already_running", "message" }`

---

### `GET /api/admin/news-publisher-audit`

Returns all rows from `news_publisher_discoveries` for admin analysis. Populated by the `scout_news_publishers` job (3×/day). Use to identify classified vs unclassified publishers and add new sites to `news_classifier.py` `PUBLISHER_SECTION_MAP`.

- **Auth**: Admin bearer token

**Response** `200 OK`:
```json
{
  "entries": [
    {
      "id": 1,
      "site": "businesswire.com",
      "first_seen": "2026-02-01T09:00:00Z",
      "last_seen": "2026-03-04T17:00:00Z",
      "article_count": 1240,
      "example_headline": "JPMorgan Chase Announces...",
      "is_classified": true
    }
  ],
  "total": 42
}
```

---

### `POST /api/admin/news/fetch`

Run the news fetch job once: fetch FMP stock news for all DB common-stock symbols and upsert into `news_articles`. Same logic as the scheduled job (every 5 min). Blocks until complete. Returns 409 if a run is already in progress.

- **Auth**: Admin bearer token
- **Request Body**: None

**Response** `200 OK`:
```json
{
  "symbols_queried": 293,
  "articles_fetched": 300,
  "articles_inserted": 221,
  "articles_updated": 79,
  "articles_skipped": 0,
  "errors": [],
  "message": "Fetched 300 articles | new=221 | updated=79"
}
```

---

### `POST /api/admin/news/scout`

Run the news publisher scout job once: fetch a large FMP article batch, tally publishers, and upsert into `news_publisher_discoveries`. Blocks until complete. Returns 409 if already running.

- **Auth**: Admin bearer token
- **Request Body**: None

**Response** `200 OK`:
```json
{
  "symbols_queried": 293,
  "articles_fetched": 200,
  "sites_seen": 18,
  "sites_classified": 15,
  "sites_unclassified": 3,
  "upserted": 18,
  "error_count": 0,
  "message": "Fetched 200 articles, sites=18 (classified=15, unclassified=3), upserted=18"
}
```

---

### `POST /api/admin/prices/fetch`

Fetch latest quotes for all securities from FMP and upsert into the `prices` table. Also triggers CY recalculation for all stored symbols. Blocks until complete. Returns 409 if already running.

- **Auth**: Admin bearer token
- **Request Body**: None

**Response** `200 OK`:
```json
{
  "requested_symbols": 693,
  "fetched_quotes": 690,
  "inserted_prices": 0,
  "updated_prices": 690,
  "stored_quotes": 690,
  "missing_count": 3,
  "error_count": 0,
  "recalculation_symbols": 690,
  "message": "Fetched 690 quotes, stored 690 (new=0, updated=690), missing=3, errors=0"
}
```

---

### `POST /api/admin/dividends/fetch`

Run the daily dividend fetch job: fetch recent dividend history for every symbol from FMP and upsert into `dividends`. Triggers CY recalculation for changed symbols. Blocks until complete. Returns 409 if already running.

- **Auth**: Admin bearer token
- **Request Body**: None

**Response** `200 OK`:
```json
{
  "requested_symbols": 693,
  "processed_symbols": 690,
  "failed_symbols": 1,
  "empty_symbols": 12,
  "inserted_rows": 45,
  "updated_rows": 230,
  "recalculation_symbols": 42,
  "error_count": 1,
  "message": "Processed 690/693 symbols, inserted=45, updated=230, recalculated=42"
}
```

---

### `POST /api/admin/dividends/backfill`

Full dividend history backfill from FMP for all symbols. Use to initially populate or repair the `dividends` table. Blocks until complete. Returns 409 if already running.

- **Auth**: Admin bearer token
- **Request Body**: None

**Response** `200 OK`: Same shape as `/api/admin/dividends/fetch` minus `recalculation_symbols`.

---

### `POST /api/admin/price-history/backfill`

Backfill 52-week (or custom date range) daily OHLC history from FMP for all symbols. Blocks until complete. Returns 409 if already running.

- **Auth**: Admin bearer token
- **Request Body** (optional):
```json
{ "from_date": "2025-01-01", "to_date": "2025-12-31" }
```

**Response** `200 OK`:
```json
{
  "requested_symbols": 693,
  "processed_symbols": 691,
  "failed_symbols": 2,
  "empty_symbols": 5,
  "inserted_rows": 120450,
  "updated_rows": 5200,
  "from_date": "2025-03-05",
  "to_date": "2026-03-05",
  "error_count": 2,
  "message": "Range 2025-03-05 → 2026-03-05: processed=691/693, inserted=120450, updated=5200, failed=2"
}
```

---

### `POST /api/admin/benchmarks/fetch`

Fetch SOFR, T5Y, and T10Y rates from FRED and upsert into `benchmark_rates`. Triggers CY recalculation for all floating-rate securities. Blocks until complete. Returns 409 if already running.

- **Auth**: Admin bearer token
- **Request Body**: None

**Response** `200 OK`:
```json
{
  "inserted": 0,
  "updated": 3,
  "failed": 0,
  "recalculation_symbols": 87,
  "error_count": 0,
  "rates": ["SOFR=4.30 (2026-03-04)", "T5Y=4.11 (2026-03-04)", "T10Y=4.32 (2026-03-04)"],
  "message": "Fetched 3 rates (inserted=0, updated=3, failed=0), recalculated 87 floaters"
}
```

---

### `POST /api/admin/calculations/run`

Run batch CY (current yield) recalculation for all or specified securities. Blocks until complete. Returns 409 if already running.

- **Auth**: Admin bearer token
- **Request Body**:
```json
{ "symbols": ["ABRpD", "ABRpF"] }
```
Omit `symbols` or set to `null` to recalculate all securities.

**Response** `200 OK`:
```json
{
  "processed": 693,
  "updated": 690,
  "created": 0,
  "skipped": 3,
  "message": "Ran CY calculations for all securities: processed=693, updated=690, created=0, skipped=3"
}
```

---

### `POST /api/admin/earnings/fetch`

Run the earnings calendar fetch job once. Pulls upcoming earnings from FMP and updates `next_report_date` / `eps` fields. Same as the scheduled job (Mon–Fri 7:00 AM ET). Blocks until complete; 409 if already running.

- **Auth**: Admin bearer token

**Response** `200 OK`:
```json
{
  "calendar_rows_fetched": 120,
  "symbols_matched": 47,
  "securities_updated": 45,
  "eps_backfilled": 12,
  "error_count": 0,
  "message": "Fetched 120 calendar rows, matched=47, updated=45, eps_backfilled=12"
}
```

---

### `GET /api/admin/job-log`

Return the most recent job run entries from the in-memory activity log (newest first). Includes both scheduled and manually-triggered runs. Resets on server restart.

- **Auth**: Admin bearer token
- **Query params**: `limit` (int, 1–200, default 50)

**Response** `200 OK` — array of entries:
```json
[
  {
    "job_name": "price_fetch",
    "trigger": "scheduled",
    "status": "ok",
    "summary": { "requested": 693, "fetched": 690, "stored": 690, "missing": 3, "recalculated": 687, "errors": 0 },
    "timestamp": "2026-03-10T14:35:00.000000+00:00",
    "duration_ms": 4200,
    "error_message": null
  }
]
```

Possible `status` values: `ok`, `error`, `skipped`.
Possible `trigger` values: `scheduled`, `manual`.

---

### `DELETE /api/admin/job-log`

Clear all entries from the in-memory job activity log.

- **Auth**: Admin bearer token

**Response** `200 OK`:
```json
{ "cleared": true }
```

---

### `PUT /api/admin/securities/{symbol}`

Update any field on a security record (data correction).

- **Auth**: Admin

**Request Body**: Partial object with fields to update.
```json
{ "call_date": "2026-09-15", "seniority": "Senior" }
```

**Response** `200 OK`: Returns full updated security object.

---

### `POST /api/admin/securities`

Add a new security (newly listed preferred stock).

- **Auth**: Admin

**Request Body**: New security payload (symbol + the same core admin-editable fields used by the correction form).

**Response** `201 Created`: Returns created security object.

---

### `PUT /api/admin/credit-ratings/{symbol}`

Update credit ratings for a security.

- **Auth**: Admin

**Request Body**:
```json
{
  "sp_rating": "BB+",
  "sp_outlook": "Stable",
  "sp_date": "2025-06-01",
  "moodys_rating": "Ba1",
  "moodys_outlook": "Negative",
  "moodys_date": "2025-03-15"
}
```

**Response** `200 OK`: Returns updated credit rating object.

---

### `POST /api/admin/credit-ratings/bulk`

Bulk import credit ratings from a CSV upload.

- **Auth**: Admin

**Request**: `multipart/form-data` with a `file` field (CSV).

**CSV Format**:
```
symbol,sp_rating,sp_outlook,sp_date,moodys_rating,moodys_outlook,moodys_date,fitch_rating,fitch_outlook,fitch_date
ABRpD,BB+,Stable,2025-06-01,,,,,
```

**Response** `200 OK`:
```json
{ "rows_processed": 25, "rows_updated": 23, "rows_skipped": 2, "errors": [] }
```

---

### `GET /api/admin/data-quality`

Dashboard showing data completeness: which securities are missing ratings, dividends, prices, etc.

- **Auth**: Admin

**Response** `200 OK`:
```json
{
  "total_securities": 693,
  "missing_prices": 4,
  "missing_credit_ratings": 512,
  "missing_dividends_last_90d": 8,
  "suspended_dividends": 6,
  "stale_calculations": 0,
  "missing_call_date": 220,
  "missing_maturity_date": 580,
  "missing_prices_details": {
    "count": 4,
    "symbols": [{ "symbol": "ABRPD", "company_name": "Arbor Realty Trust" }]
  }
}
```

---

## 16. Comments

**Router**: `backend/routers/comments.py` | **Milestone**: 30

---

### `GET /api/securities/{symbol}/comments`

List comments for a specific security.

- **Auth**: Public (read-only). Auth required to post.
- **Cache**: None

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `sort` | string | `"newest"` or `"top"`. Default `"newest"`. |
| `page` | integer | Page number. Default `1`. |
| `limit` | integer | Comments per page. Default `20`. |

**Response** `200 OK`:
```json
{
  "total": 15,
  "page": 1,
  "data": [
    {
      "id": 1,
      "user_display_name": "John",
      "body": "I think ABRpD is undervalued at this price.",
      "upvotes": 5,
      "downvotes": 1,
      "created_at": "2026-02-20T10:00:00Z",
      "replies": [
        { "id": 2, "user_display_name": "Sarah", "body": "Agreed, but watch the call date.", "upvotes": 2, "downvotes": 0, "created_at": "2026-02-20T11:00:00Z" }
      ]
    }
  ]
}
```

---

### `POST /api/securities/{symbol}/comments`

Create a comment or reply on a security.

- **Auth**: Auth
- **Cache**: None

**Request Body**:
```json
{ "body": "Comment text here", "parent_comment_id": null }
```

Set `parent_comment_id` to a comment ID to reply (1 level deep only).

**Response** `201 Created`: Returns the created comment object.

---

### `POST /api/comments/{comment_id}/vote`

Upvote or downvote a comment.

- **Auth**: Auth

**Request Body**:
```json
{ "value": 1 }
```

`value` must be `1` (upvote) or `-1` (downvote). Voting again with the same value removes the vote. Voting with opposite value changes the vote.

**Response** `200 OK`:
```json
{ "upvotes": 6, "downvotes": 1 }
```

---

### `DELETE /api/comments/{comment_id}`

Delete a comment. Only the comment owner or an admin can delete.

- **Auth**: Auth (own comment) or Admin

**Response** `204 No Content`

---

## 17. Common Stock

**Router**: `backend/routers/stocks.py` | **Milestone**: 23+

---

### `GET /api/stocks/{symbol}`

Fetch common stock data (price, fundamentals, sparkline) from FMP API. Used by the Common Stock page and the homepage benchmark charts (PFF, SPY, TLT).

- **Auth**: Public
- **Cache**: Redis, 300s TTL

**Path Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `symbol` | string | Common stock ticker (e.g., `ABR`, `PFF`, `SPY`). |

**Response** `200 OK`:
```json
{
  "symbol": "ABR",
  "company_name": "Arbor Realty Trust, Inc.",
  "last": 14.52,
  "change_pct": 1.25,
  "net_change": 0.18,
  "market_cap": 1800000000,
  "pe_ratio": 8.5,
  "eps": 1.71,
  "dividend_yield": 3.2,
  "revenue_ttm": 1400000000,
  "net_income": 320000000,
  "shares_outstanding": 124000000,
  "high_52w": 16.20,
  "low_52w": 10.50,
  "sparkline_30d": [14.10, 14.25, 14.30, 14.18, 14.52]
}
```

---

## 18. Market Breadth

**Router**: `backend/routers/securities.py` | **Milestone**: 23

---

### `GET /api/securities/breadth`

Market breadth indicators for the preferred stock universe. Powers the homepage breadth bars.

- **Auth**: Public
- **Cache**: Redis, 60s TTL

**Response** `200 OK`:
```json
{
  "advance_decline": { "advancing": 420, "declining": 273, "unchanged": 0 },
  "new_highs_lows": { "new_highs": 18, "new_lows": 42 },
  "sma20": { "above": 385, "below": 308 },
  "sma200": { "above": 448, "below": 245 }
}
```

---

## 19. Economic Calendar

**Router**: `backend/routers/calendar.py` | **Milestone**: 23

---

### `GET /api/economic-calendar`

Upcoming macroeconomic events relevant to fixed-income investors (FOMC, CPI, jobs, etc.).

- **Auth**: Public
- **Cache**: Redis, 3600s TTL

**Query Parameters**:

| Parameter | Type | Description |
|-----------|------|-------------|
| `limit` | integer | Max events. Default `10`. |

**Response** `200 OK`:
```json
{
  "data": [
    {
      "date": "2026-03-18",
      "time": "14:00 ET",
      "event": "FOMC Rate Decision",
      "previous": "4.50%",
      "forecast": "4.50%",
      "actual": null
    }
  ]
}
```

---

## 20. Maps

**Router**: `backend/routers/maps.py` | **Milestone**: 26

---

### `GET /api/maps/common-stocks`

Aggregated data for the treemap heatmap. Returns one entry per unique parent company (common stock), with preferred stock aggregates and common stock market data.

- **Auth**: Public
- **Cache**: Redis, 120s TTL

**Response** `200 OK`:
```json
{
  "data": [
    {
      "common_stock_symbol": "ABR",
      "company_name": "Arbor Realty Trust, Inc.",
      "gics_industry": "REIT - Mortgage",
      "common_stock_price": 14.52,
      "common_stock_change_pct": 1.25,
      "market_cap": 1800000000,
      "preferred_count": 3,
      "avg_preferred_cy": 8.39,
      "avg_preferred_ytw": 8.40
    }
  ]
}
```

---

## 21. Jobs (Internal)

These are not HTTP endpoints called by the frontend. They are internal functions invoked by APScheduler.
Documented here for completeness so agents know which code file handles each data update.

| Job | File | Schedule | What it Does |
|-----|------|----------|--------------|
| Fetch Prices | `backend/jobs/fetch_prices.py` | Every 5 min Mon–Fri (market hours guarded) | Calls FMP API, updates `prices` table, triggers yield recalc for changed symbols |
| Fetch Benchmarks | `backend/jobs/fetch_benchmarks.py` | Manual only (no schedule) | Calls FRED API, updates `benchmark_rates` table, triggers yield recalc for all floaters |
| Fetch Dividends | `backend/jobs/fetch_dividends.py` | Mon–Fri 7:30 AM ET | Calls FMP API, updates `dividends` table, recalculates accumulated dividends |
| Fetch Earnings | `backend/jobs/fetch_earnings.py` | Mon–Fri 7:00 AM ET | Calls FMP earnings calendar, updates `next_report_date` / eps fields on securities |
| Fetch ETF Holdings | `backend/jobs/fetch_etf_holdings.py` | Mon–Fri 6:00 AM ET | Scrapes iShares/Invesco/First Trust ETF pages + FMP, inserts snapshot rows into `etf_holdings` |
| Fetch News | `backend/jobs/fetch_news.py` | Every 5 min, 7 days/week | Fetches FMP stock news for all DB `common_stock_symbol` values, upserts into `news_articles` |
| Scout News Publishers | `backend/jobs/scout_news_publishers.py` | Mon–Fri 9:00 AM ET (once daily) | Audits FMP publisher landscape, upserts frequency data into `news_publisher_discoveries` |
| Classify News | `backend/jobs/classify_news.py` | Every 5 min offset+2, 7 days/week (requires LLM_API_KEY) | LLM-classifies unprocessed articles with keyword_score ≥ 3 |
| Classify SEC Filings | `backend/jobs/classify_sec_filings.py` | Every 30 min Mon–Fri 6 AM–6 PM ET | Fetches and classifies recent 8-K/424B5/6-K filings for all DB symbols (2-day lookback; 30-day for manual admin runs). FMP fetch phase runs 20 symbols concurrently via `asyncio.to_thread`. Typical run time: ~30s (was 438s sequential). |
| Recalculate Yields | `backend/jobs/recalculate_yields.py` | Triggered (not scheduled) | Reads updated prices/rates, computes all yield fields, writes to `calculated_metrics` |

---

## Endpoint Summary Table

| Endpoint | Method | Auth | Milestone |
|----------|--------|------|-----------|
| `/health` | GET | Public | 4 |
| `/api/test` | GET | Public | 5 |
| `/api/securities` | GET | Public | 7 |
| `/api/securities/top` | GET | Public | 23 |
| `/api/securities/search` | GET | Public | 7 |
| `/api/securities/{symbol}` | GET | Public | 7 |
| `/api/calculations/run` | POST | Admin | 11 |
| `/api/calculations/status` | GET | Admin | 11 |
| `/api/etf-holdings/{etf_symbol}` | GET | Public | 22 |
| `/api/etf-holdings/{etf_symbol}/dates` | GET | Public | 22 |
| `/api/etf-holdings/{etf_symbol}/compare` | GET | Public | 22 |
| `/api/benchmarks` | GET | Public | 16 |
| `/api/benchmarks/{benchmark_type}/history` | GET | Public | 16 |
| `/api/dividends/{symbol}` | GET | Public | 19 |
| `/api/dividends/upcoming` | GET | Public | 19 |
| `/api/news` | GET | Public | 24 |
| `/api/news/market-moving` | GET | Public | 39 |
| `/api/news/chart-markers` | GET | Public | 39 |
| `/api/calendar/dividends` | GET | Public | 25 |
| `/api/calendar/earnings` | GET | Public | 25 |
| `/api/groups` | GET | Public | 27 |
| `/api/yield-calculator/calculate` | POST | Auth | 28 |
| `/api/auth/register` | POST | Public | 31 |
| `/api/auth/login` | POST | Public | 31 |
| `/api/auth/me` | GET | Auth | 31 |
| `/api/portfolios` | GET | Auth | 32 |
| `/api/portfolios` | POST | Auth | 32 |
| `/api/portfolios/{portfolio_id}` | GET | Auth | 32 |
| `/api/portfolios/{portfolio_id}/holdings` | POST | Auth | 32 |
| `/api/portfolios/{portfolio_id}/holdings/{holding_id}` | PUT | Auth | 32 |
| `/api/portfolios/{portfolio_id}/holdings/{holding_id}` | DELETE | Auth | 32 |
| `/api/portfolios/{portfolio_id}` | DELETE | Auth | 32 |
| `/api/portfolios/{portfolio_id}/export` | GET | Auth | 32 |
| `/api/screeners` | GET | Auth | 10 |
| `/api/screeners` | POST | Auth | 10 |
| `/api/screeners/{screener_id}` | PUT | Auth | 10 |
| `/api/screeners/{screener_id}` | DELETE | Auth | 10 |
| `/api/edgar/filings` | GET | Public | 33 |
| `/api/admin/securities/{symbol}` | PUT | Admin | 34 |
| `/api/admin/securities` | POST | Admin | 34 |
| `/api/admin/credit-ratings/{symbol}` | PUT | Admin | 34 |
| `/api/admin/credit-ratings/bulk` | POST | Admin | 34 |
| `/api/admin/etf-holdings/status` | GET | Admin | 34 |
| `/api/admin/etf-holdings/fetch` | POST | Admin | 34 |
| `/api/admin/news-publisher-audit` | GET | Admin | 34 |
| `/api/admin/news/fetch` | POST | Admin | 34 |
| `/api/admin/news/scout` | POST | Admin | 34 |
| `/api/admin/news/classify` | POST | Admin | 39 |
| `/api/admin/news/reset-noise` | POST | Admin | 39 |
| `/api/admin/news/classification-stats` | GET | Admin | 39 |
| `/api/admin/news/override` | POST | Admin | 39 |
| `/api/admin/news/reclassify/{id}` | POST | Admin | 39 |
| `/api/admin/news/classification-audit` | GET | Admin | 39 | `limit`, `offset`, `impact`, `classified_by`, `search` (headline substring) |
| `/api/admin/sec-filings/classify` | POST | Admin | 39 |
| `/api/admin/sec-filings/classification-stats` | GET | Admin | 39 |
| `/api/admin/sec-filings/override` | POST | Admin | 39 |
| `/api/admin/sec-filings/reclassify/{id}` | POST | Admin | 39 |
| `/api/admin/sec-filings/classification-audit` | GET | Admin | 39 | `limit`, `offset`, `impact`, `classified_by`, `form_type`, `search` (symbol substring) |
| `/api/admin/prices/fetch` | POST | Admin | 34 |
| `/api/admin/dividends/fetch` | POST | Admin | 34 |
| `/api/admin/dividends/backfill` | POST | Admin | 34 |
| `/api/admin/price-history/backfill` | POST | Admin | 34 |
| `/api/admin/benchmarks/fetch` | POST | Admin | 34 |
| `/api/admin/calculations/run` | POST | Admin | 34 |
| `/api/admin/earnings/fetch` | POST | Admin | 34 |
| `/api/admin/job-log` | GET | Admin | 34 |
| `/api/admin/job-log` | DELETE | Admin | 34 |
| `/api/securities/breadth` | GET | Public | 23 |
| `/api/securities/{symbol}/comments` | GET | Public | 30 |
| `/api/securities/{symbol}/comments` | POST | Auth | 30 |
| `/api/comments/{comment_id}/vote` | POST | Auth | 30 |
| `/api/comments/{comment_id}` | DELETE | Auth | 30 |
| `/api/stocks/{symbol}` | GET | Public | 23+ |
| `/api/economic-calendar` | GET | Public | 23 |
| `/api/maps/common-stocks` | GET | Public | 26 |
| `/api/admin/data-quality` | GET | Admin | 34 |
