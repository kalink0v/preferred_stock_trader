# Pages Guide

> Last updated: April 2026 (**Calendars:** `/calendar` is **public** — no middleware login redirect and no `PaywallOverlay`; dividend/earnings/economic tabs use unauthenticated `GET /api/calendar/*`. **Stocksorters:** `/stocksorters` is **middleware auth** + `RequireAuth` + Pro `PaywallOverlay` (same pattern as ETF Holdings / yield calculator). UI: category cards (counts + plain-English blurbs), client-side filter on `sorter_family`, single fetch `GET /api/stocksorters?limit=200&offset=0`; backend persists **Phase 2** matches (**behavioral** + **event-driven** + **`new_ipo`**). **Price Activity** cards: **active buying** and **active selling** side-by-side; **abnormal price** and **range / chop** paired below; rows show **last + day % change**, **day position** (intraday placement in today’s range) for directional sorters, **volume ratio** (`volume / avg_volume_10d`), **z-score** for buying/selling and abnormal outliers, **ex-div adj** pill on abnormal rows when applicable, RSI where applicable, **confidence** badges (IPO table omits confidence). List sort: **confidence** (high first), then **absolute % change**. **`unusual_vol_no_news`** is still evaluated server-side but **hidden** on this page. **`new_ipo`** remains full-width with a horizontal-scroll table. Nav: **Stocksorters** (Pro) after SEC Filings. **SEC filings page:** `/sec-filings` global impact feed auto-refetches every **2 minutes** via `useSecImpactFeed` (`refetchInterval: 120_000`) while the tab is open (backend `GET /api/sec-filings/impact-feed` remains `Cache-Control: max-age=60`). The feed is backed by **`sec_filing_classifications`**: one row per SEC **accession** when dedupe is active (FMP + EDGAR Atom paths collapse on **`accession_number`**); **`symbol`** in the API is the parent **common** ticker when **`securities.common_stock_symbol`** is set on the matched issuer, otherwise the preferred/standalone ticker. **Filing excerpt / AI quality:** stored text for `/sec/[id]` comes from the classifier’s SEC fetch, which resolves EDGAR **index** URLs to the primary **`.htm`** document and strips iXBRL preamble with form-specific anchors so summaries are grounded in real filing body text. **Structured facts cards** (when API fields are non-null): **Listing Status** (warning styling for **`unlisted`** / **`delisting_intent`**), **Key Dates**, **Tender Offer Terms** — fed by **`listing_status`**, **`key_dates`**, **`tender_details`** on **`GET /api/sec-filings/{id}`**. **Admin:** **Sync CIK Mappings** card + **`POST /api/admin/sync-cik-mappings`**; SEC Filing Classify card documents FMP catch-up vs EDGAR RSS primary path; Activity Log / scheduler include **`generate_pre_market_report`** (weekdays 7:35 AM ET — **`pre_market_reports`** + optional Discord), **`post_twitter_alerts`** (X auto-post, when `TWITTER_*` env is set) alongside `edgar_rss_poll`, `sync_cik_mappings`, **`run_stocksorters`**, alert-email jobs, etc. **Blog / pre-market reports (Phase 7 UI):** Next.js routes **`/blog`** (listing) and **`/blog/[slug]`** (detail) should call public **`GET /api/blog`** and **`GET /api/blog/{slug}`** (no auth). Backend APIs and **`pre_market_reports`** / **`blog_posts`** are live; add pages under **`frontend/src/app/blog/`** when shipping the UI. **SEC/news detail UX:** `/news/[id]` — **source_name** pill in the meta row; filled-accent **Read original article** button; **`article_content`** may still be populated by **`classify_news`** / **`article_fetcher`** for LLM context but is not rendered as an on-page accordion; **classification method** badge from `classified_by`. `/sec/[id]` — filled-accent **View on SEC EDGAR** button; **`filing_excerpt`** remains available to the classifier but is not shown as an on-page accordion; same classification badge. **Routing:** classified news → `/news/[id]` when `impact_level` is set; SEC rows → `/sec/[id]` when `classification_id` is returned; chart-marker popovers → internal detail pages; **admin:** Enrich News/SEC Summary backfill; **Securities tab:** ticker rename (mixed-case), delete, API error details. Also: **ETF Flows** home widget (`DashboardEtfFlows`, `include_cash` toggle, per-ETF net flow bars, sector rotation, cash strip); **ETF Holdings** (`?mode=holdings|compare|weekly|changelog`, fund summary card, sortable table + weight treemap, **Shares** column = snapshot count only with **Δ Shares** / **Δ %** for deltas, weekly **Load earlier weeks** under **Daily activity** and above **Biggest movers**, changelog infinite scroll with `exclude_cash`); idle session refresh; public `/maps`, `/groups`, `/screener`, `/security`; press-release-only LLM for news — SeekingAlpha/analysis lack `ai_summary`.)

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

**Idle sessions:** `AuthProvider` wraps `SessionProvider` with **`refetchInterval`** so the NextAuth JWT callback runs periodically and renews tokens before expiry. Each successful refresh also updates **`subscriptionTier`** / **`subscriptionValidUntil`** from the backend so Pro paywalls match the database without requiring re-login. Authenticated API calls use `apiGet` / `apiPost` / etc. from `apiClient.ts`. On **401**, the client runs a **single-flight** `getSession()` so the **JWT callback** is the only code path that calls `POST /api/auth/refresh` (no duplicate refresh from `apiClient`). The request is then retried with the new access token. If refresh still fails after several attempts, callers may receive an error with `authExpired: true`, and `RequireAuth` shows **Session expired** when the session carries `error: "RefreshAccessTokenError"` (user should sign in again).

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
| `/contact` | -- | -- | Public | -- |
| `/screener` | -- | -- | **Public** | 50-row limit + `ScreenerPaywallBanner` for unauthenticated/Free |
| `/security/[symbol]` | -- | -- | **Public** | News/SEC sub-sections Pro-only (paywall/login CTA shown) |
| `/stock/[symbol]` | Yes | -- | Free | News/SEC sections Pro-only |
| `/maps` | -- | -- | **Public** | Full treemap visible to everyone |
| `/groups` | -- | -- | **Public** | Full grouping view visible to everyone |
| `/news` | Yes | PaywallOverlay | Pro | Full page paywall; article ticker chips resolve related issues when tags match parent common **or** preferred symbol |
| `/news/[id]` | -- | -- | **Public** | Single article detail page (SSR, `generateMetadata`); shows only classified articles |
| `/sec-filings` | Yes | PaywallOverlay | Pro | Full page paywall |
| `/stocksorters` | Yes | RequireAuth + PaywallOverlay | Pro | Full page paywall |
| `/sec/[id]` | -- | -- | **Public** | Single SEC filing detail page (SSR, `generateMetadata`) |
| `/calendar` | -- | -- | **Public** | -- |
| `/blog` | -- | -- | **Public** | Phase 7 — listing of daily reports + manual posts (`GET /api/blog`) |
| `/blog/[slug]` | -- | -- | **Public** | Phase 7 — report or post detail (`GET /api/blog/{slug}`); slug is `YYYY-MM-DD` for reports |
| `/etf-holdings` | Yes | RequireAuth + PaywallOverlay | Pro | Full page paywall |
| `/portfolio` | Yes | RequireAuth + PaywallOverlay | Pro | Full page paywall |
| `/yield-calculator` | Yes | RequireAuth + PaywallOverlay | Pro | Full page paywall |
| `/admin` | Yes (admin check) | RequireAdmin | Admin | -- |

---

## Navigation Header

The global `Header` component (`frontend/src/components/Header.tsx`) renders on every page and contains:

- **Logo** — "Preferred Stock Trader" brand mark (always visible)
- **Primary nav** — Desktop link list with tier-locked items (including **Stocksorters** after **SEC Filings** for Pro); sub-menus via `NavDropdown`
- **Global search** — `GlobalSearch` component (desktop only; also in mobile drawer)
- **Account dropdown** — For authenticated users: Profile, **Light/Dark Mode toggle**, and Logout. Admin users also see an Admin link. The theme toggle is located in this dropdown only; it is not available to logged-out users on desktop (they can use the mobile menu theme control).
- **Mobile hamburger** — Opens `MobileMenu` drawer which includes nav links, search, a standalone theme toggle, **Contact Us** (links to `/contact`), and auth controls.
- **Footer** — Copyright plus **Terms of Service**, **Privacy Policy**, and **Contact** (all public routes).

## Page Details

### `/` -- Home / Landing Page

| | |
|---|---|
| **File** | `frontend/src/app/page.tsx` |
| **Tier** | Public (unauthenticated → landing) / Free (authenticated → dashboard) |
| **Purpose** | Marketing landing page for visitors; interactive dashboard for logged-in users showing benchmark charts, market breadth, ETF flows widget, top movers, upcoming dividends, earnings, economic events. Pro users also see market-moving news, latest news, and a Home SEC filings panel. |

**Key components:** `LandingPage`, `WelcomeBanner`, `HomeSecFilingsPanel`, `DashboardEtfFlows`, `Card`, `Badge`, `Table`, `StatDisplay`

**Backend endpoints:**
- `GET /api/securities/breadth`
- `GET /api/securities/top?category=gainers`
- `GET /api/securities/top?category=losers`
- `GET /api/securities/top?category=unusual_volume`
- `GET /api/dividends/upcoming`
- `GET /api/calendar/earnings`
- `GET /api/economic-calendar`
- `GET /api/dashboard/etf-flows-summary` (Auth required; optional `include_cash` — cash excluded from headline aggregates by default)
- `GET /api/sec-filings/impact-feed` (Pro only)
- `GET /api/news/market-moving` (Pro only)

**Dashboard layout:**
- **Row 1** — Three equal-width benchmark cards (`PFF`, `SPY`, `TLT`) with 3-month OHLCV charts and per-day volume bars.
- **Row 2** — `Market Breadth · DB Preferred Universe` takes one-third (left); `ETF Flows` widget takes two-thirds (right). The widget summarizes the latest vs prior snapshot across tracked ETFs: headline activity counts (cash-aware by default), per-ETF net buyer/seller bars, top buys/sells, multi-ETF consensus, sector rotation, and a cash-activity strip; users can toggle **Include cash** to reflow aggregates (`include_cash=true` on `GET /api/dashboard/etf-flows-summary`).
- **Row 3** — Three top-mover cards: gainers, losers, unusual volume.
- **Row 4** — Three equal-width event cards in this order: `Economic Calendar`, `Nearest Ex-Dividend`, `Nearest Earnings`.
- **Row 5** — Pro-only `News & Filings` row: `Market-Moving Alerts`, `SEC Filings`, and `Latest News`.

**Home Economic Calendar:**
- Uses the same data conventions as the Calendars page Economic Calendar tab.
- Displays a compact event feed instead of a wide table so it fits a one-third dashboard card without horizontal scrolling.
- Each item shows date, time, country/currency context, impact, and metrics for `Prev`, `Est`, `Act`, `Vs Est`, and `Vs Est%`.
- US events are visually identifiable via the primary market badge treatment.

**Home SEC Filings panel (Pro):**
- Reuses the same `GET /api/sec-filings/impact-feed` source as the `/sec-filings` page.
- Shows only medium/high impact filings in a compact list suitable for dashboard scanning.
- Includes date, ticker, filing type, headline/summary, impact badge, a primary link to `/sec/{classification_id}` (AI analysis), ticker link to issuer-scoped SEC Filings search, and the original SEC document only as a fallback when no `classification_id` is available.

---

### `/login` -- Login

| | |
|---|---|
| **File** | `frontend/src/app/login/page.tsx` |
| **Tier** | Public |
| **Purpose** | Email/password login form. Redirects authenticated users to the dashboard. Supports `callbackUrl` query param for post-login redirect. |

**Key components:** `Input`, `Button`, `Card`, `FormField`

**Backend endpoints:** None directly (uses NextAuth `signIn("credentials")` which calls `POST /api/auth/login`). The login response includes a **refresh token** and access expiry; ongoing renewal goes through the NextAuth JWT callback (including periodic refetch), and `apiClient` on **401** triggers `getSession()` then retries — it does not call the backend refresh endpoint directly.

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
| **Files** | `frontend/src/app/profile/page.tsx` (Server Component: reads `searchParams.tab`, passes `initialTab`) · `frontend/src/app/profile/ProfilePageClient.tsx` (client UI and data loading) · `frontend/src/app/profile/parseProfileTab.ts` (validates `?tab=` values) |
| **Tier** | Free (RequireAuth component) |
| **Purpose** | User settings: view account info, change password, manage notification preferences, view/manage subscription (Stripe Customer Portal), and start checkout for Pro upgrade. Deep links such as `/profile?tab=notifications` open the correct tab (invalid `tab` falls back to Account). In-app tab clicks update the URL via `router.replace`. |

**Key components:** `RequireAuth`, `Card`, `Button`, `Input`, `FormField`, `Badge`

**Backend endpoints:**
- `GET /api/auth/me`
- `GET /api/auth/notification-categories`
- `PUT /api/auth/password`
- `PUT /api/auth/notifications`
- Billing: `startCheckout()`, `openBillingPortal()` (via `billingClient.ts`)

**Notifications:** On the Profile tab, news and SEC category chips are driven by `GET /api/auth/notification-categories` (impact labels and descriptions). SEC categories include an optional **Low impact** section so you can set preferences for classifier keys that are usually low severity; the alert email job still only sends mail for high- and medium-impact classified events.

---

### `/pricing` -- Pricing Page

| | |
|---|---|
| **File** | `frontend/src/app/pricing/page.tsx` |
| **Tier** | Public |
| **Purpose** | Displays Free vs Pro plan comparison. Handles Stripe checkout redirect confirmation (`?success=true&session_id=...`): calls confirm, then `session.update` with tier, validity, **new `accessToken`**, and **`accessTokenExpires`** (from `expires_in`) so the session stays valid for API calls. Shows current plan badge for authenticated users. |

**Key components:** `Card`, `Button`, `Badge`

**Backend endpoints:**
- `POST /api/billing/confirm-checkout-session` (after Stripe redirect — returns fresh access JWT and `expires_in`)
- `startCheckout()` (via `billingClient.ts`)

---

### `/screener` -- Securities Screener

| | |
|---|---|
| **File** | `frontend/src/app/screener/page.tsx` |
| **Tier** | **Public** (no middleware auth); unauthenticated visitors get the 50-row capped view |
| **Purpose** | AG Grid-powered data table of all preferred stocks and baby bonds. Supports sorting, filtering, search, and column customization. Unauthenticated and Free users see a fixed 50-row view with `ScreenerPaywallBanner` and no pagination controls; Pro users get full pagination and a configurable page size of 50, 100, or 200 rows. |

**Key components:** `ScreenerPaywallBanner`, `PaywallOverlay` (unauthenticated fallback), AG Grid (`AgGridReact`)

**Pagination and row limits by tier:**
- **Free / unauthenticated** — Always shows 50 rows. Pagination buttons (Previous / Next) and the row-size selector are hidden. The footer reads "Showing 50 of N+ securities".
- **Pro** — Full pagination with Previous / Next buttons and a compact "Rows: 50 / 100 / 200" selector. Changing the row size resets to page 1 and triggers a new API fetch with the selected limit.

**Table layout notes:**
- Symbol column is pinned left with a fixed width of 105px (min 90px, max 120px) — compact sizing suited to 2–6 character ticker symbols.
- All other columns use `flex`-based sizing with per-column `minWidth` values.
- The currently sorted column renders its cell values in accent blue (`--ds-text-accent` / sky-400) to make the active sort dimension immediately visible.
- Columns are organised into AG Grid column groups: ID, Price, Yield, Dividend, Classification, Fundamentals, Float, Ratings, Earnings, ETF Holdings, ETF % of Issue, ETF MV, ETF Deltas, ETF Aggregate.

**AG Grid + server data (implementation notes):**
- Sorting, column filters, and search are applied **server-side**: the grid’s sort and filter models are mirrored into React state and sent as `sort`, `order`, `search`, and `filter` (JSON) on `GET /api/securities`. Column filter changes are debounced (~300 ms) before updating state so typing in a filter popup does not spam the API.
- **`getRowId`** uses each row’s database `id` so AG Grid can update `rowData` incrementally when a fetch completes. Without stable row ids, the grid treated every response as a full replace, which reset vertical scroll.
- **`defaultColDef`**, **`defaultColGroupDef`**, **`rowClassRules`**, and the external-filter callbacks are **memoized** (`useMemo` / `useCallback`) so their references stay stable across React re-renders. Inline object literals on every render caused AG Grid’s React wrapper to call `updateGridOptions`, which closed open column-filter popups (“flash and dismiss”).
- **Free tier:** displayed rows use a memoized slice (`displayedSecurities`) so the grid does not receive a new array reference on every render when capping at 50 rows.

**Preset views** — each preset sets visible columns, default sort, and an optional AG Grid filter model:

| Preset | Target User | Columns | Default Sort | Built-in Filter |
|--------|-------------|---------|-------------|-----------------|
| Overview | All | Price, yield summary, sector, type, exchange, dates | symbol asc | None |
| Income | Income investor | CY, CY Stripped, annual amount, coupon, par, cumulative, ex-date | cy desc | None |
| Yield Analysis | Yield-focused | CY, YTC XIRR, YTM XIRR, YTW, YT30, coupon, par, call/maturity dates | ytw desc | None |
| Call Risk | Event-driven / trader | Price, par, YTC, YTC30, years-to-call, call date, dividends-to-call | years_until_call asc | call_date not blank |
| Discount / Premium | Value / relative value | Price, par, par stripped %, last stripped, CY stripped, YTW, seniority | par_stripped_pct asc | None |
| Dividend Calendar | Calendar / income | Ex-date, days-to-ex, dividend, accumulated dividend, frequency, cumulative | days_to_ex_dividend asc | ex_dividend not blank |
| ETF Exposure | Institutional / passive | Issue size, market cap, PFF/PGX/PFFD/FPE/PFFA shares + % of issue, ETF volume % | etf_pff_pct desc | None |
| Floating Rate | Rate-sensitive / macro | Rate type, benchmark, benchmark rate, fixed rate, ARRC, min/max rate, current annual amount | benchmark_rate desc | rate_type contains "Float" |
| Credit Quality | Credit-focused | S&P/Moody's/Fitch ratings + outlooks, seniority, cumulative, CY, YTW | sp_rating asc | None |
| Baby Bonds | Retail / fixed-income | Par, CY, YTM XIRR, YTW, coupon, maturity date, years-to-maturity, seniority, tax deductible | ytm_xirr desc | fi_type = "ETD" |

**Quick Filters** — chip row above the grid; chips toggle on/off a client-side AG Grid filter model. Selecting a quick filter marks the preset as "Custom" (columns unchanged). Chips:

| Chip | Filter Logic |
|------|-------------|
| Fixed Rate | rate_type contains "Fix" OR "fixed" |
| Floating / FTF | rate_type contains "Float" (OR) |
| Baby Bonds | fi_type = "ETD" (Exchange-Traded Debt) |
| Preferred Stock | security_type contains "Preferred" |
| Callable Now | call_date is not blank AND call_date < today (external filter — ISO string comparison) |
| Near Call (≤1yr) | 0 < years_until_call ≤ 1 |
| Cumulative | is_cumulative = "Yes" |
| NYSE Listed | exchange = "NYSE" OR "XNYS" |
| Nasdaq Listed | exchange = "XNAS" OR "NGS" |
| AMEX Listed | exchange = "XASE" |
| Below Par | last < par (external filter — JS cross-column comparison) |
| Ex-Div This Week | 0 ≤ days_to_ex_dividend < 5 |

**Prebuilt group filters (from Groups page):**
- Clicking a row in the Groups page navigates to `/screener?{dimension}={value}` (e.g. `?sector=Financials`).
- Supported params: `sector`, `gics_industry`, `security_type`, `fi_type`, `rate_type`, `seniority`, `exchange`, `sp_rating_bucket`, `benchmark_type`.
- Active group filters are displayed as dismissible chips below the page header; "Clear" links back to `/screener`.

**Saved screeners:**
- Users can save the current column state + filter model + sort to `localStorage` (key: `preferred_stock_saved_screeners`).
- Saved configs can be loaded or deleted from the "Load Saved" dropdown.

**Backend endpoints:**
- `GET /api/securities?page=...&limit=...&sort=...&order=...&search=...&filter=...`

---

### `/security/[symbol]` -- Security Detail

| | |
|---|---|
| **File** | `frontend/src/app/security/[symbol]/page.tsx` |
| **Tier** | **Public** (no middleware auth). News and SEC Filings sub-sections are Pro-gated (show paywall/login CTA for unauthenticated visitors). |
| **Purpose** | Comprehensive detail page for a single preferred stock or baby bond: price chart, yield metrics, dividend history, credit ratings, floating rate params, related securities, comments, and (Pro) news/SEC filings. |

**Key components:** `PriceChart`, `DetailBreadcrumb`, `PaywallOverlay` (in News/SEC sections), `Card`, `Badge`, `Table`, `StatDisplay`

**Page layout:**
- **Row 1 (Hero + Related)** — Equal-width two-column grid (`lg:grid-cols-2`): left column contains the `HeroSection` card with fundamentals and credit ratings, plus the `PriceAlertButton` below it; right column contains the `RelatedSecuritiesSection` showing all preferred issues and baby bonds from the same parent company.
  - The currently-viewed security is highlighted with a blue-tinted row and blue symbol text in the Related Securities table. The table supports vertical scrolling (max height 400px) but does not show a horizontal scrollbar at normal desktop widths.
- **Row 2** — Full-width price chart (`PriceChart`). Ex-dividend date markers (emerald circle, `belowBar`) are overlaid on the price chart from `GET /api/securities/{symbol}/ex-dividend-dates`. Past and upcoming ex-dates are shown. Clicking a marker opens an `ExDivPopover` with the date and per-share amount. Pro overlays also include news and SEC event markers from `GET /api/news/chart-markers`; **news** chart dots are limited to press-release wire services (`publisher_section = 'press_releases'`), so analysis and opinion sources do not appear on the chart. News/SEC popover links navigate in-app to `/news/{article_id}` and `/sec/{id}` (for SEC markers, `article_id` in the API is negative — the UI uses `abs(article_id)` as the filing classification id).
- **Row 3** — Two-column grid: `IssuerNewsPreviewSection` and `IssuerSecFilingsPreviewSection` (both Pro-gated).
- **Row 4** — Two-column grid: `YieldBreakdownCard` and `DividendSection`.
- **Row 5** — Full-width `EtfExposureTable`.
- **Row 6** — Full-width `CommentsSection`.

**Backend endpoints:**
- `GET /api/securities/{symbol}`
- `GET /api/securities/{symbol}/ex-dividend-dates` (ex-div chart markers)
- `GET /api/news/chart-markers?symbol=...` (Pro — news/SEC event markers on chart; news limited to wire press releases)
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

The chart uses the same `PriceChart` component, which fetches ex-div markers via `GET /api/securities/{symbol}/ex-dividend-dates`; common stocks are not in the `dividends` table, so no ex-div markers appear. News and SEC event markers use `GET /api/news/chart-markers`; news markers on the chart are restricted to press-release wire services (`publisher_section = 'press_releases'`), not analysis or opinion sites.

**Key components:** `PriceChart`, `DetailBreadcrumb`, `IssuerNewsPreviewSection`, `IssuerSecFilingsPreviewSection`, `Card`, `Badge`, `Table`, `StatDisplay`

**Backend endpoints:**
- `GET /api/stocks/{symbol}?full=true`
- `GET /api/news/chart-markers?symbol=...` (Pro — news/SEC chart markers; news limited to wire press releases)
- `GET /api/securities?common_stock=...`
- `GET /api/news?symbol=...` (Pro)
- `GET /api/edgar/filings?symbol=...` (Pro)

---

### `/maps` -- Treemap Heatmap

| | |
|---|---|
| **File** | `frontend/src/app/maps/page.tsx` |
| **Tier** | **Public** (no middleware auth) |
| **Purpose** | Interactive treemap heatmap of parent common stocks sized by market cap and colored by price change. Shows preferred issue counts and average yields on hover. |

**Key components:** `CommonStockTreemap` (D3-based), `PageShell`, `PageHeader`, `Card`

**Backend endpoints:**
- `GET /api/maps/common-stocks` (called inside `CommonStockTreemap`)

---

### `/groups` -- Group Analytics

| | |
|---|---|
| **File** | `frontend/src/app/groups/page.tsx` |
| **Tier** | **Public** (no middleware auth) |
| **Purpose** | Aggregate statistics (count, avg CY, avg YTW, avg price, total market cap) grouped by a selectable dimension: sector, fi_type, rate_type, seniority, exchange, etc. |

**Key components:** `Card`, `Table`, `Select`, `PageShell`, `PageHeader`

**Backend endpoints:**
- `GET /api/groups?by={dimension}`

---

### `/blog` -- Pre-Market Reports & Blog Listing

| | |
|---|---|
| **Files** | *Phase 7:* `frontend/src/app/blog/page.tsx` (and optional `layout.tsx` for metadata) |
| **Tier** | **Public** (no middleware auth) |
| **Purpose** | Card list of published daily pre-market reports (`pre_market_reports`) merged with published manual posts (`blog_posts`), newest first. Each card links to `/blog/{slug}`. |

**Backend endpoints:**
- `GET /api/blog?limit=…&offset=…`

---

### `/blog/[slug]` -- Report or Manual Post Detail

| | |
|---|---|
| **Files** | *Phase 7:* `frontend/src/app/blog/[slug]/page.tsx` |
| **Tier** | **Public** |
| **Purpose** | Full body for a single slug. **`type=report`** in the JSON: render from **`report_data`** (structured sections — ex-div, earnings, unusual volume, US high-impact economic events, combined high-impact news & SEC when present) and/or the server-rendered markdown in **`content`**. **`type=post`:** render **`content`** as markdown (e.g. `react-markdown`). Use `generateMetadata` for title/description (manual posts: **`meta_description`** when set). |

**Backend endpoints:**
- `GET /api/blog/{slug}`

**Note:** Report slugs are normally ISO dates (`2026-04-16`). Manual post slugs are chosen in admin (`POST /api/admin/blog`).

---

### `/news` -- News Feed

| | |
|---|---|
| **File** | `frontend/src/app/news/page.tsx` |
| **Tier** | Pro (middleware auth + PaywallOverlay) |
| **Purpose** | Full news feed with tabs for market-moving and all news. The page groups publisher coverage into color-coded section cards (SeekingAlpha, Press Releases, Market Analysis, YouTube), surfaces a prominent market-moving toggle, and keeps a dedicated symbol filter control above the section grid. Paginated. **Low-impact** rows include routine items such as **earnings date / conference-call scheduling** wire releases (pre-filter **`earnings_date_announcement`**); **high/medium** are reserved for events with plausible price impact on common and/or preferreds. |

The header includes a link to **Profile → Notifications** (`/profile?tab=notifications`) for email alert settings.

**Key components:** `PaywallOverlay`, `PageHeader`, `ProfileNotificationSettingsLink`, `Card`, `Badge`, `Button`, `Input`, `EmptyState`

**Page structure:**
- **Top control bar** — elevated control cluster with the Market-Moving toggle and `FILTER BY SYMBOL` input; active filters render as dismissible summary chips below.
- **Publisher section grid** — overview cards for SeekingAlpha, Press Releases (wire services including BusinessWire, PRNewswire, GlobeNewswire, AccessWire, AccessNewsWire via `accessnewswire.com`, TheNewsWire, EINPresswire, and other mapped domains), Market Analysis, and YouTube with restored section-specific header accents (orange, blue, white, red) plus All News and Market-Moving feeds.
- **Section detail view** — selecting a section opens a paginated full-feed card that preserves the section accent treatment and optionally shows the Market-Moving state badge.

**Link behavior:** Headlines and “Read →” use in-app routes to `/news/{id}` when the article is classified (`impact_level` set). Unclassified rows continue to open the publisher `source_url` in a new tab.

**Backend endpoints:**
- `GET /api/news/market-moving?page=...&limit=...&symbol=...`
- `GET /api/news?page=...&limit=...&section=...&symbol=...&impact=...`

---

### `/news/[id]` -- News Article Detail

| | |
|---|---|
| **File** | `frontend/src/app/news/[id]/page.tsx` |
| **Tier** | **Public** (no auth required) |
| **Purpose** | Shareable SSR detail page for a single classified news article. Includes AI summary card (present only for press-release wire articles that were **LLM-classified**; SeekingAlpha and analysis articles are not LLM-classified and will not have an ai_summary; **keyword-only low** rows such as **earnings date announcements** also omit AI fields), trader action chip (SELL/HOLD/WATCH/BUY), common/preferred price impact one-liners, affected preferred ticker chips (linked to security detail pages), a **classification method** pill in the meta row (**AI Analysis** vs **Rule-Based**, derived from `classified_by`), collapsible **Press Release Content** when `article_content` is present (stored wire text up to ~**8000** characters—saved when **`classify_news`** fetches the publisher URL before the LLM; **`fetch_news`** does not store bodies; UI may still truncate display for very long bodies), a sign-up CTA for unauthenticated visitors, and a link to the original article. Returns 404 for unclassified articles (`impact_level` is null). |

**Key components:** Server Component — uses `generateMetadata` for OG tags. No `"use client"` wrapper.

**Backend endpoints:**
- `GET /api/news/{id}` (public, no auth — includes `article_content`, `classified_by`)

---

### `/sec/[id]` -- SEC Filing Detail

| | |
|---|---|
| **File** | `frontend/src/app/sec/[id]/page.tsx` |
| **Tier** | **Public** (no auth required) |
| **Purpose** | Shareable SSR detail page for a single classified SEC filing. Shows form type, **classification method** pill (AI vs rule-based from `classified_by`), AI summary, optional **Listing Status** / **Key Dates** / **Tender Offer Terms** cards (from `listing_status`, `key_dates`, `tender_details`), trader action chip, price impact fields, matched 8-K items, affected preferred ticker chips, collapsible **Filing Excerpt** when `filing_excerpt` is returned (truncated server-side excerpt of stored filing text), and a "View on SEC EDGAR" link. Returns 404 if filing not found. |

**Key components:** Server Component — uses `generateMetadata` for OG tags. No `"use client"` wrapper.

**Backend endpoints:**
- `GET /api/sec-filings/{id}` (public, no auth — includes `filing_excerpt`)

---

### `/sec-filings` -- SEC Filings

| | |
|---|---|
| **File** | `frontend/src/app/sec-filings/page.tsx` |
| **Tier** | Pro (middleware auth + PaywallOverlay) |
| **Purpose** | Two-part SEC filings page: (1) a global "Latest High & Medium Impact Filings" feed showing the newest classified medium/high impact filings across all issuers from the DB, and (2) the existing issuer-specific search section for recent filings by ticker and form type. Both sections show impact classification metadata, affected tickers, and links — in-app to `/sec/{classification_id}` when `classification_id` is present (`GET /api/sec-filings/impact-feed` always includes it; `GET /api/edgar/filings` includes it when a DB classification matches the filing URL). Otherwise the UI falls back to an external EDGAR URL. |

The header includes a link to **Profile → Notifications** (`/profile?tab=notifications`) for email alert settings.

**Key components:** `PaywallOverlay`, `PageHeader`, `ProfileNotificationSettingsLink`, `SecFilingsTable`, `useSecImpactFeed` (impact feed with **120s refetch interval**), `Card`, `Badge`, `Table`, `Input`, `Select`, `Button`, `EmptyState`

**Page structure:**
- **Market impact feed** — global latest medium/high impact filings, newest first; **polls every 2 minutes** in the browser so new classifications appear without a manual refresh (aligned with backend RSS + cache TTL).
- **Company search** — existing issuer-specific lookup by ticker and optional form type

**Backend endpoints:**
- `GET /api/sec-filings/impact-feed?limit=...&offset=...`
- `GET /api/edgar/filings?symbol=...&cik=...&type=...&limit=...`

---

### `/stocksorters` -- Stocksorters (Phase 2)

| | |
|---|---|
| **File** | `frontend/src/app/stocksorters/page.tsx` |
| **Tier** | Pro (middleware auth + `RequireAuth` + `PaywallOverlay`) |
| **Purpose** | Pro dashboard of **stocksorter** matches from `sorter_results`: lifecycle (**`new_ipo`**), **price activity** (behavioral: buying/selling pressure, range/chop, abnormal price), and **news & filings** (unusual volume with news, SEC filing reaction). Data is a single paginated pull (`limit=200`) with client-side grouping by `sorter_family`. |

**Layout / UX notes:**
- **New IPOs** — full-width table (ticker, days since IPO, par, coupon, seniority, frequency); no confidence chip.
- **Price activity** — grid arranges **active buying** | **active selling** on one row, **abnormal price** | **range / chop** on the next; buying/selling rows show **day position** (intraday placement in today’s range), **volume ratio**, **z-score**, signal pills, and confidence. **Abnormal price** trigger pills include **52W HIGH** / **52W LOW** (self-derived in the engine) and **Z=…σ** outliers; an **ex-div adj** pill appears when the backend backed out a mechanical ex-div drop before scoring.
- **Range / chop** card copy reflects the **3-day** intraday band rule (**≤ 0.75%** width, low volume vs average) and notes that range-bound names are **excluded** from the other price-activity sorters in the engine; directional **`abnormal_price`** rows are also dropped when buying/selling matched unless the abnormal match is a **52w** break.
- **News & filings** — **unusual volume + news** and **SEC filing reaction** are shown; **`unusual_vol_no_news`** is not rendered (backend may still produce rows for API consumers).
- Table rows sort by **confidence** (high → low) then by **absolute today % change**.

**Backend endpoints:**
- `GET /api/stocksorters?limit=200&offset=0` (optional `family`, `sorter_id`, `symbol`, `confidence`)
- `GET /api/stocksorters/families` (catalog)
- `GET /api/stocksorters/summary` (optional; not required for main page)

---

### `/calendar` -- Calendars (Dividend, Earnings, Economic)

| | |
|---|---|
| **File** | `frontend/src/app/calendar/page.tsx` |
| **Tier** | **Public** (no middleware auth; no subscription gate on this page) |
| **Purpose** | Three-tab calendar page: (1) Dividend Calendar — monthly view of ex-dividend dates with month navigation; (2) Earnings Calendar — earnings report dates for parent companies of preferred issuers; (3) Economic Calendar — monthly macro economic events from FMP rendered in the same expandable calendar-grid pattern, with US events prioritized within each day. |

**Key components:** `Card`, `Badge`, `Table`, `Button`

**Tab structure:**
- **Dividend Calendar** — 5-column weekday grid, accordion per date with symbol, amount, CY, pay date, frequency
- **Earnings Calendar** — Same grid layout; events show company name, sector, EPS metrics, preferred symbols
- **Economic Calendar** — Same grid layout; day expansion shows time, event, country, currency, impact, previous, estimate, actual, and surprise metrics vs estimate. US events are shown first, with other countries treated as secondary events.

**Backend endpoints:**
- `GET /api/calendar/dividends?year=...&month=...`
- `GET /api/calendar/earnings/month?year=...&month=...`
- `GET /api/calendar/economic?year=...&month=...`

**Note:** Earnings rows link to `/stock/{symbol}`, which remains **middleware auth**–required; unauthenticated users are redirected to `/login` when following those links. Dividend rows link to `/security/{symbol}` (public).

---

### `/etf-holdings` -- ETF Holdings

| | |
|---|---|
| **File** | `frontend/src/app/etf-holdings/page.tsx` |
| **Tier** | Pro (middleware auth + RequireAuth + PaywallOverlay) |
| **Purpose** | Browse holdings for 5 tracked preferred-stock ETFs (PFF, PGX, FPE, PGF, VRP). Modes are selected via tabs and **`?mode=`** (`holdings`, `compare`, `weekly`, `changelog`). Holdings mode adds a fund **summary** card (preferred vs cash, sectors, top movers), a **weight treemap** (click scrolls to the table row), sortable columns (**Shares** = snapshot count only; **Δ Shares** and **Δ %** hold period-over-period deltas), filter chips (e.g. accumulating/distributing), and optional **hide cash**. Compare supports **hide cash** and a **Δ%** column. **Weekly** tab: digest + **Daily activity** bars, then **Load earlier weeks** (when more data exists), then **Biggest movers (loaded window)**; **Changelog** tab uses paginated API with **Load more** (`limit`/`offset`/`has_more`/`exclude_cash`). Rows include chart (time-series) and cross-ETF actions. |

**Key components:** `RequireAuth`, `PaywallOverlay`, `EtfTabs`, `FundSummaryCard`, `HoldingsTable`, `HoldingsTreemap`, `WeeklyDigest`, `ChangelogView`, `HoldingTimeSeriesChart`, `CrossEtfView`, `Card`, `Table`, `Input`, `Select`, `Badge`, `Button`

**Page modes (`?mode=`):**
- **Holdings** — `GET /api/etf-holdings/{etf}` with optional `search` (debounced), `sort`/`order`, fund summary via `GET /api/etf-holdings/{etf}/summary?date=...`, treemap + table with `is_cash` badges, row anchors for treemap scroll; **Shares** cell does not repeat the delta (use **Δ Shares** / **Δ %**).
- **Compare** — two dates, `GET .../compare`, change-type chips, optional hide cash (client filter), Δ shares and Δ%.
- **Weekly** — rolling digest backed by changelog entries (`exclude_cash` on fetch): KPI strip, optional net-activity spark, per-day stacked **Daily activity** bars, **Load earlier weeks** directly under that block, then **Biggest movers** for the loaded window.
- **Changelog** — collapsible days, **Hide cash** maps to `exclude_cash=true`, load more pages via offset.

**Backend endpoints:**
- `GET /api/etf-holdings/{etf_symbol}?date=...&sort=...&order=...&search=...`
- `GET /api/etf-holdings/{etf_symbol}/summary?date=...`
- `GET /api/etf-holdings/{etf_symbol}/dates`
- `GET /api/etf-holdings/{etf_symbol}/compare?date_a=...&date_b=...`
- `GET /api/etf-holdings/{etf_symbol}/holding-history/{symbol}` (chart panel)
- `GET /api/etf-holdings/security/{symbol}` (cross-ETF panel)
- `GET /api/etf-holdings/{etf_symbol}/changelog?limit=...&offset=...&exclude_cash=...` (weekly + changelog; `days` remains an alias for `limit`)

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

### `/watchlist` -- Watchlist (Price Alerts)

| | |
|---|---|
| **File** | `frontend/src/app/watchlist/page.tsx` |
| **Tier** | Pro (middleware auth + RequireAuth + PaywallOverlay) |
| **Purpose** | Manage price threshold alerts across all securities. Create, toggle active/paused, and delete alerts. Accessible via Portfolio dropdown in nav. |

**Key components:** `RequireAuth`, `PaywallOverlay`, `Card`, `Button`, `Badge`, `Input`, `Select`, `FormField`, `EmptyState`, `PageShell`, `PageHeader`

**Backend endpoints:**
- `GET /api/price-alerts`
- `POST /api/price-alerts`
- `PUT /api/price-alerts/{id}`
- `DELETE /api/price-alerts/{id}`
- `GET /api/securities/search?q=...&limit=8` (symbol autocomplete)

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
| **Purpose** | Tabbed admin interface for managing securities, credit ratings, data quality, ETF holdings, news classification, SEC filing classification (including **Sync CIK Mappings** from SEC `company_tickers.json`, **Enrich News Summaries** and **Enrich SEC Summaries** backfill jobs for legacy rows missing `ai_summary`), job triggers, scheduler control, job logs, and user management. |

**System Overview tab:** Table of all APScheduler jobs (cron, next run, last job-log result, Pause / Run Now / Edit schedule). Job `dedupe_pff_etf_holdings_weekdays` includes an extra **Run (sync)** action that calls `POST /api/admin/etf-holdings/dedupe-pff` and shows row counts inline. Jobs include **`poll_edgar_rss_2min`**, **`sync_cik_mappings_daily`**, **`run_stocksorters_daily`** (see `JOBS_AND_SERVICES.md`).

**Key components:** `RequireAdmin`, `AdminTabBar`, `Card`, `Table`, `Button`, `Input`, `Select`, `Textarea`, `Badge`, `SectionHeading`

**Backend endpoints:** Extensive use of `/api/admin/*` — see [API Reference](API_REFERENCE.md#admin) for the current list (**50** admin endpoints).

**Securities tab (order on page):** **Create Security** (new row) → **Load Security** (search/load active symbol; load input uppercases for quick entry) → **Security Field Corrections** (includes **Symbol (Ticker)** for rename; **mixed-case preserved**, e.g. `NEEpV`, so downstream price/chart providers match the stored ticker) → **Data Quality Dashboard**. **Danger zone** under Load Security: **Delete Security** (confirmation, then `DELETE /api/admin/securities/{symbol}`; cascades). Save errors surface the API `detail` text when present (e.g. duplicate symbol rename → `Symbol 'TICKER' is already in use.`).

---

### `/forgot-password` -- Forgot Password

| | |
|---|---|
| **File** | `frontend/src/app/forgot-password/page.tsx` |
| **Tier** | Public |
| **Purpose** | Request a password reset email. Enter email address, receive a one-time reset link (valid for 1 hour). Always shows success to avoid leaking whether the email exists. |

**Key components:** `PageShell`, `Card`, `FormField`, `Input`, `Button`

**Backend endpoints:**
- `POST /api/auth/forgot-password`

---

### `/reset-password` -- Reset Password

| | |
|---|---|
| **File** | `frontend/src/app/reset-password/page.tsx` |
| **Tier** | Public |
| **Purpose** | Set a new password using a one-time token from the reset email. Token is validated server-side. Shows success message with login link on completion. |

**Key components:** `PageShell`, `Card`, `FormField`, `Input`, `Button` (wrapped in `Suspense` for `useSearchParams`)

**Backend endpoints:**
- `POST /api/auth/reset-password`

---

### `/privacy` -- Privacy Policy

| | |
|---|---|
| **File** | `frontend/src/app/privacy/page.tsx` |
| **Tier** | Public |
| **Purpose** | Privacy policy. Server component. Third-party section describes providers generically (no vendor names in the public legal copy). Contact / data-deletion instructions link to **`/contact`**. |

**Key components:** `PageShell`, `PageHeader`, `next/link` for in-policy contact links

**Backend endpoints:** None

---

### `/terms` -- Terms of Service

| | |
|---|---|
| **File** | `frontend/src/app/terms/page.tsx` |
| **Tier** | Public |
| **Purpose** | Terms of service. Server component. Contact section links to **`/contact`**. |

**Key components:** `PageShell`, `PageHeader`, `next/link` for in-policy contact link

**Backend endpoints:** None

---

### `/contact` -- Contact Us

| | |
|---|---|
| **Files** | `frontend/src/app/contact/page.tsx` (client form) · `frontend/src/app/contact/layout.tsx` (exports document `metadata` — do not export `metadata` from a `"use client"` page) |
| **Tier** | Public |
| **Purpose** | Contact form: name, email, subject (select), message. Submits to the backend; success shows a confirmation state. Direct **`mailto:`** fallback to **`kalinko@preferredstocktrader.com`** is shown in the UI. |

**Key components:** `PageShell`, `PageHeader`, `Card`, `FormField`, `Input`, `Select`, `Textarea`, `Button`; `apiPost` from `@/lib/apiClient`

**Backend endpoints:**

- `POST /api/contact`
