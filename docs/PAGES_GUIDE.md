# Pages Guide

> Last updated: March 2026

Every frontend page in the Next.js App Router with route, access tier, purpose, key components, and backend endpoints used.

---

## Access Tiers

| Tier | Meaning |
|------|---------|
| **Public** | No authentication required. Visible to everyone. |
| **Auth (middleware)** | Edge middleware redirects to `/login` if no session cookie. |
| **Free** | Authenticated users on any tier (Free or Pro). |
| **Pro** | Authenticated + Pro subscription. Free-tier users see `PaywallOverlay`. |
| **Admin** | Authenticated + `is_admin = true`. Non-admins redirected to `/`. |

---

## Access Matrix

| Route | Middleware Auth | Component Gate | Effective Tier | Pro Paywall |
|-------|----------------|---------------|----------------|-------------|
| `/` | -- | -- | Public (landing) / Free (dashboard) | News section Pro-only |
| `/login` | -- | -- | Public | -- |
| `/register` | -- | -- | Public | -- |
| `/pricing` | -- | -- | Public | -- |
| `/profile` | -- | RequireAuth | Free | -- |
| `/privacy` | -- | -- | Public | -- |
| `/terms` | -- | -- | Public | -- |
| `/screener` | Yes | -- | Free | Row limit + banner for Free |
| `/security/[symbol]` | Yes | -- | Free | News/SEC sections Pro-only |
| `/stock/[symbol]` | Yes | -- | Free | News/SEC sections Pro-only |
| `/maps` | Yes | -- | Free | -- |
| `/groups` | Yes | -- | Free | -- |
| `/news` | Yes | PaywallOverlay | Pro | Full page paywall |
| `/sec-filings` | Yes | PaywallOverlay | Pro | Full page paywall |
| `/calendar` | Yes | PaywallOverlay | Pro | Full page paywall (Calendars) |
| `/etf-holdings` | Yes | RequireAuth + PaywallOverlay | Pro | Full page paywall |
| `/portfolio` | Yes | RequireAuth + PaywallOverlay | Pro | Full page paywall |
| `/yield-calculator` | Yes | RequireAuth + PaywallOverlay | Pro | Full page paywall |
| `/admin` | Yes (admin check) | RequireAdmin | Admin | -- |

---

## Page Details

### `/` -- Home / Landing Page

| | |
|---|---|
| **File** | `frontend/src/app/page.tsx` |
| **Tier** | Public (unauthenticated → landing) / Free (authenticated → dashboard) |
| **Purpose** | Marketing landing page for visitors; interactive dashboard for logged-in users showing market breadth, top movers, upcoming dividends, earnings, benchmarks, and economic calendar. Pro users also see a market-moving news section. |

**Key components:** `LandingPage`, `WelcomeBanner`, `PriceChart`, `Card`, `Badge`, `Table`

**Backend endpoints:**
- `GET /api/securities/breadth`
- `GET /api/securities/top?category=gainers`
- `GET /api/securities/top?category=losers`
- `GET /api/securities/top?category=unusual_volume`
- `GET /api/dividends/upcoming`
- `GET /api/calendar/earnings`
- `GET /api/benchmarks`
- `GET /api/economic-calendar`
- `GET /api/news/market-moving` (Pro only)

---

### `/login` -- Login

| | |
|---|---|
| **File** | `frontend/src/app/login/page.tsx` |
| **Tier** | Public |
| **Purpose** | Email/password login form. Redirects authenticated users to the dashboard. Supports `callbackUrl` query param for post-login redirect. |

**Key components:** `Input`, `Button`, `Card`, `FormField`

**Backend endpoints:** None directly (uses NextAuth `signIn("credentials")` which calls `POST /api/auth/login`)

---

### `/register` -- Registration

| | |
|---|---|
| **File** | `frontend/src/app/register/page.tsx` |
| **Tier** | Public |
| **Purpose** | New account creation form. Auto-signs in after successful registration. |

**Key components:** `Input`, `Button`, `Card`, `FormField`

**Backend endpoints:**
- `POST /api/auth/register`

---

### `/profile` -- User Profile

| | |
|---|---|
| **File** | `frontend/src/app/profile/page.tsx` |
| **Tier** | Free (RequireAuth component) |
| **Purpose** | User settings: view account info, change password, manage notification preferences, view/manage subscription (Stripe Customer Portal), and start checkout for Pro upgrade. |

**Key components:** `RequireAuth`, `Card`, `Button`, `Input`, `FormField`, `Badge`

**Backend endpoints:**
- `GET /api/auth/me`
- `GET /api/auth/notification-categories`
- `PUT /api/auth/password`
- `PUT /api/auth/notifications`
- Billing: `startCheckout()`, `openBillingPortal()` (via `billingClient.ts`)

---

### `/pricing` -- Pricing Page

| | |
|---|---|
| **File** | `frontend/src/app/pricing/page.tsx` |
| **Tier** | Public |
| **Purpose** | Displays Free vs Pro plan comparison. Handles Stripe checkout redirect confirmation (`?session_id=...`). Shows current plan badge for authenticated users. |

**Key components:** `Card`, `Button`, `Badge`

**Backend endpoints:**
- `POST /api/billing/confirm-checkout-session` (after Stripe redirect)
- `startCheckout()` (via `billingClient.ts`)

---

### `/screener` -- Securities Screener

| | |
|---|---|
| **File** | `frontend/src/app/screener/page.tsx` |
| **Tier** | Free (middleware auth required) |
| **Purpose** | AG Grid-powered data table of all preferred stocks and baby bonds. Supports sorting, filtering, search, and column customization. Free users see 50-row limit with upgrade banner; Pro users see all rows. |

**Key components:** `ScreenerPaywallBanner`, `PaywallOverlay` (unauthenticated fallback), AG Grid (`AgGridReact`)

**Backend endpoints:**
- `GET /api/securities?page=...&limit=...&sort=...&order=...&search=...&filter=...`

---

### `/security/[symbol]` -- Security Detail

| | |
|---|---|
| **File** | `frontend/src/app/security/[symbol]/page.tsx` |
| **Tier** | Free (middleware auth). News and SEC Filings sections are Pro-gated. |
| **Purpose** | Comprehensive detail page for a single preferred stock or baby bond: price chart, yield metrics, dividend history, credit ratings, floating rate params, related securities, comments, and (Pro) news/SEC filings. |

**Key components:** `PriceChart`, `DetailBreadcrumb`, `PaywallOverlay` (in News/SEC sections), `Card`, `Badge`, `Table`, `StatDisplay`

**Backend endpoints:**
- `GET /api/securities/{symbol}`
- `GET /api/dividends/{symbol}`
- `GET /api/securities?common_stock=...` (related securities)
- `GET /api/news?symbol=...` (Pro)
- `GET /api/edgar/filings?symbol=...` (Pro)
- `GET /api/securities/{symbol}/comments`
- `POST /api/securities/{symbol}/comments`
- `POST /api/comments/{id}/vote`
- `DELETE /api/comments/{id}`

---

### `/stock/[symbol]` -- Common Stock Detail

| | |
|---|---|
| **File** | `frontend/src/app/stock/[symbol]/page.tsx` |
| **Tier** | Free (middleware auth) |
| **Purpose** | Detail page for a parent common stock (e.g. JPM, BAC). The top row pairs the hero card with the related preferred issues / baby bonds table, followed by the OHLC chart, Pro-gated News and SEC Filings previews, and a fundamentals grid. |

**Key components:** `PriceChart`, `DetailBreadcrumb`, `IssuerNewsPreviewSection`, `IssuerSecFilingsPreviewSection`, `Card`, `Badge`, `Table`, `StatDisplay`

**Backend endpoints:**
- `GET /api/stocks/{symbol}?full=true`
- `GET /api/news/chart-markers?symbol=...` (Pro marker overlay / badge)
- `GET /api/securities?common_stock=...`
- `GET /api/news?symbol=...` (Pro)
- `GET /api/edgar/filings?symbol=...` (Pro)

---

### `/maps` -- Treemap Heatmap

| | |
|---|---|
| **File** | `frontend/src/app/maps/page.tsx` |
| **Tier** | Free (middleware auth) |
| **Purpose** | Interactive treemap heatmap of parent common stocks sized by market cap and colored by price change. Shows preferred issue counts and average yields on hover. |

**Key components:** `CommonStockTreemap` (D3-based), `PageShell`, `PageHeader`, `Card`

**Backend endpoints:**
- `GET /api/maps/common-stocks` (called inside `CommonStockTreemap`)

---

### `/groups` -- Group Analytics

| | |
|---|---|
| **File** | `frontend/src/app/groups/page.tsx` |
| **Tier** | Free (middleware auth) |
| **Purpose** | Aggregate statistics (count, avg CY, avg YTW, avg price, total market cap) grouped by a selectable dimension: sector, fi_type, rate_type, seniority, exchange, etc. |

**Key components:** `Card`, `Table`, `Select`, `PageShell`, `PageHeader`

**Backend endpoints:**
- `GET /api/groups?by={dimension}`

---

### `/news` -- News Feed

| | |
|---|---|
| **File** | `frontend/src/app/news/page.tsx` |
| **Tier** | Pro (middleware auth + PaywallOverlay) |
| **Purpose** | Full news feed with tabs for market-moving and all news. The page groups publisher coverage into color-coded section cards (SeekingAlpha, Press Releases, Market Analysis, YouTube), surfaces a prominent market-moving toggle, and keeps a dedicated symbol filter control above the section grid. Paginated. |

**Key components:** `PaywallOverlay`, `PageHeader`, `Card`, `Badge`, `Button`, `Input`, `EmptyState`

**Page structure:**
- **Top control bar** — elevated control cluster with the Market-Moving toggle and `FILTER BY SYMBOL` input; active filters render as dismissible summary chips below.
- **Publisher section grid** — overview cards for SeekingAlpha, Press Releases, Market Analysis, and YouTube with restored section-specific header accents (orange, blue, white, red) plus All News and Market-Moving feeds.
- **Section detail view** — selecting a section opens a paginated full-feed card that preserves the section accent treatment and optionally shows the Market-Moving state badge.

**Backend endpoints:**
- `GET /api/news/market-moving?page=...&limit=...&symbol=...`
- `GET /api/news?page=...&limit=...&section=...&symbol=...&impact=...`

---

### `/sec-filings` -- SEC Filings

| | |
|---|---|
| **File** | `frontend/src/app/sec-filings/page.tsx` |
| **Tier** | Pro (middleware auth + PaywallOverlay) |
| **Purpose** | Two-part SEC filings page: (1) a global "Latest High & Medium Impact Filings" feed showing the newest classified medium/high impact filings across all issuers from the DB, and (2) the existing issuer-specific search section for recent filings by ticker and form type. Both sections show impact classification metadata, affected tickers, and links to EDGAR. |

**Key components:** `PaywallOverlay`, `SecFilingsTable`, `Card`, `Badge`, `Table`, `Input`, `Select`, `Button`, `EmptyState`

**Page structure:**
- **Market impact feed** — global latest medium/high impact filings, newest first
- **Company search** — existing issuer-specific lookup by ticker and optional form type

**Backend endpoints:**
- `GET /api/sec-filings/impact-feed?limit=...&offset=...`
- `GET /api/edgar/filings?symbol=...&cik=...&type=...&limit=...`

---

### `/calendar` -- Calendars (Dividend, Earnings, Economic)

| | |
|---|---|
| **File** | `frontend/src/app/calendar/page.tsx` |
| **Tier** | Pro (middleware auth + PaywallOverlay) |
| **Purpose** | Three-tab calendar page: (1) Dividend Calendar — monthly view of ex-dividend dates with month navigation; (2) Earnings Calendar — earnings report dates for parent companies of preferred issuers; (3) Economic Calendar — monthly macro economic events from FMP rendered in the same expandable calendar-grid pattern, with US events prioritized within each day. |

**Key components:** `PaywallOverlay`, `Card`, `Badge`, `Table`, `Button`

**Tab structure:**
- **Dividend Calendar** — 5-column weekday grid, accordion per date with symbol, amount, CY, pay date, frequency
- **Earnings Calendar** — Same grid layout; events show company name, sector, EPS metrics, preferred symbols
- **Economic Calendar** — Same grid layout; day expansion shows time, event, country, currency, impact, previous, estimate, actual, and surprise metrics vs estimate. US events are shown first, with other countries treated as secondary events.

**Backend endpoints:**
- `GET /api/calendar/dividends?year=...&month=...`
- `GET /api/calendar/earnings/month?year=...&month=...`
- `GET /api/calendar/economic?year=...&month=...`

---

### `/etf-holdings` -- ETF Holdings

| | |
|---|---|
| **File** | `frontend/src/app/etf-holdings/page.tsx` |
| **Tier** | Pro (middleware auth + RequireAuth + PaywallOverlay) |
| **Purpose** | Browse holdings for 14 tracked preferred-stock ETFs. Supports date selection and a compare mode that highlights share-count changes between two snapshots. |

**Key components:** `RequireAuth`, `PaywallOverlay`, `Card`, `Table`, `Select`, `Badge`, `Button`

**Backend endpoints:**
- `GET /api/etf-holdings/{etf_symbol}?date=...&sort=...&order=...`
- `GET /api/etf-holdings/{etf_symbol}/dates`
- `GET /api/etf-holdings/{etf_symbol}/compare?date_a=...&date_b=...`

---

### `/portfolio` -- Portfolio Manager

| | |
|---|---|
| **File** | `frontend/src/app/portfolio/page.tsx` |
| **Tier** | Pro (middleware auth + RequireAuth + PaywallOverlay) |
| **Purpose** | Full portfolio management: create/delete portfolios, add/edit/remove holdings with security search, view live prices and yield metrics, export to CSV. |

**Key components:** `RequireAuth`, `PaywallOverlay`, `Card`, `Table`, `StatDisplay`, `EmptyState`, `FormField`, `Input`, `Textarea`, `Button`, `Badge`

**Backend endpoints:**
- `GET /api/portfolios`
- `POST /api/portfolios`
- `GET /api/portfolios/{id}`
- `POST /api/portfolios/{id}/holdings`
- `PUT /api/portfolios/{id}/holdings/{holding_id}`
- `DELETE /api/portfolios/{id}/holdings/{holding_id}`
- `DELETE /api/portfolios/{id}`
- `GET /api/portfolios/{id}/export`
- `GET /api/securities/search?q=...&limit=8`

---

### `/yield-calculator` -- Yield Calculator

| | |
|---|---|
| **File** | `frontend/src/app/yield-calculator/page.tsx` |
| **Tier** | Pro (middleware auth + RequireAuth + PaywallOverlay) |
| **Purpose** | Interactive what-if yield calculator. Load a security's parameters or enter custom values, compute all yield metrics (CY, YTC, YTM, YTW, YT30), and view projected cash flow table. |

**Key components:** `RequireAuth`, `PaywallOverlay`, `Card`, `FormField`, `Input`, `Select`, `StatDisplay`, `Table`, `Button`

**Backend endpoints:**
- `POST /api/yield-calculator/calculate`
- `GET /api/securities/{symbol}` (pre-fill from security)
- `GET /api/securities/search?q=...&limit=8` (symbol autocomplete)

---

### `/admin` -- Admin Panel

| | |
|---|---|
| **File** | `frontend/src/app/admin/page.tsx` |
| **Tier** | Admin (middleware + RequireAdmin component) |
| **Purpose** | Tabbed admin interface for managing securities, credit ratings, data quality, ETF holdings, news classification, SEC filing classification, job triggers, scheduler control, job logs, and user management. |

**Key components:** `RequireAdmin`, `AdminTabBar`, `Card`, `Table`, `Button`, `Input`, `Select`, `Textarea`, `Badge`, `SectionHeading`

**Backend endpoints:** Extensive use of `/api/admin/*` endpoints (43 endpoints). See [API Reference](API_REFERENCE.md#admin).

---

### `/privacy` -- Privacy Policy

| | |
|---|---|
| **File** | `frontend/src/app/privacy/page.tsx` |
| **Tier** | Public |
| **Purpose** | Static privacy policy page. Server component (no client-side JS). |

**Key components:** `PageShell`, `PageHeader`, `Card`

**Backend endpoints:** None

---

### `/terms` -- Terms of Service

| | |
|---|---|
| **File** | `frontend/src/app/terms/page.tsx` |
| **Tier** | Public |
| **Purpose** | Static terms of service page. Server component (no client-side JS). |

**Key components:** `PageShell`, `PageHeader`, `Card`

**Backend endpoints:** None
