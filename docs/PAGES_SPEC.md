# Page Specifications

> **Purpose of this file**: Detailed feature spec for every page in the application. Covers layout,
> widgets, charts, tables, data sources, interactions, signals (color coding), and exact behavior.
> Any agent building frontend pages (Milestones 3, 22–32) should use this as the authoritative
> reference for what each page looks like and how it behaves.
>
> Related docs: ARCHITECTURE.md (tech stack), API_PLAN.md (endpoint contracts), DATA_DICTIONARY.md
> (field definitions), FORMULAS.md (calculation logic)

---

## Table of Contents

1. [Global UI Conventions](#global-ui-conventions)
2. [Home](#1-home)
3. [Screener](#2-screener)
4. [Security Detail](#3-security-detail)
5. [Common Stock](#4-common-stock)
6. [ETF Holdings](#5-etf-holdings)
7. [News](#6-news)
8. [Calendar](#7-calendar)
9. [Maps](#8-maps)
10. [Groups](#9-groups)
11. [Yield Calculator](#10-yield-calculator)
12. [Portfolio](#11-portfolio)
13. [SEC Filings](#12-sec-filings)
14. [Admin](#13-admin)

---

## Global UI Conventions

These rules apply to every page unless stated otherwise.

### Theme

| Property | Dark Mode (default) | Light Mode |
|----------|-------------------|------------|
| Background | Near-black (e.g., `#0d1117`) | White (`#ffffff`) |
| Surface / cards | Dark gray (e.g., `#161b22`) | Light gray (`#f6f8fa`) |
| Primary text | White / off-white | Near-black |
| Secondary text | Muted gray | Medium gray |
| Accent | Blue (links, active nav) | Blue |
| Positive / gain | Green | Green |
| Negative / loss | Red | Red |
| Border / divider | Subtle dark border | Light border |

Dark mode is the default. A toggle in the header switches between modes. The theme preference
is persisted in `localStorage`.

### Header / Navigation

Flat horizontal nav bar pinned to the top of every page.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Logo] PST   Home  Screener  ETF Holdings  News  SEC Filings  Calendar    │
│        Maps  Groups  Yield Calculator  Portfolio  [🔍 Search...] [Theme]   │
└──────────────────────────────────────────────────────────────────────────────┘
```

- **Left side**: Logo/site name + all navigation links laid out horizontally, including the
  dedicated `SEC Filings` page.
- **Global search bar**: A compact search input always visible in the header (between nav links
  and the right-side controls). Allows searching by security symbol or company name from any
  page. Typing at least 2 characters opens an autocomplete dropdown (from
  `GET /api/securities/search?q={query}&limit=10`). Each suggestion shows:
  - **Symbol** + **type badge** (`PFD` blue / `ETD` violet / `Conv` teal / `Common` amber)
  - **Rate type badge** for non-common results (`Fixed` slate / `Float` cyan / `Fix→Float` orange / `Fix-Reset` yellow / `Special` pink)
  - **CY %** in green (current yield from `calculated_metrics`) — preferred/ETD/CONV only
  - **Company name** (truncated; common stock names are cleaned of coupon/series suffixes)
  - **Sector** tag (right-aligned)
  - Selecting a preferred/ETD/CONV result navigates to `/security/{symbol}`.
  - Selecting a common stock result navigates to `/stock/{symbol}`.
  - Pressing Enter with results showing (none highlighted) navigates to the first result.
  - Pressing Enter with no results navigates to `/screener?search={query}`.
- **Right side**: Dark/light theme toggle button, Login/Register button (or username + dropdown
  when logged in).
- **Active link**: The currently active page link is visually highlighted (underline, bold, or
  accent color).
- **Responsive**: On screens narrower than ~1024px, overflow nav items collapse into a "More"
  dropdown. The search bar shrinks to an icon that expands on click. On mobile (<768px), the
  entire nav collapses into a hamburger menu with the search bar at the top of the menu.
- **Admin link**: Visible only to users with `is_admin = true`. Appears at the far right.

### Footer

Minimal footer at the bottom of every page.

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  © 2026 Preferred Stock Trader. All rights reserved.   About | Contact     │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Loading States

Every data-dependent section displays a **skeleton loader** (animated gray placeholder blocks
matching the shape of the expected content) while data is being fetched. No blank screens,
no raw spinners.

### Error States

If an API call fails:
- Display an inline error message in the section that failed (not a full-page error).
- Show a "Retry" button that re-fetches the data.
- Other sections on the page that loaded successfully remain visible.

### Responsive Design

- **Desktop-first** design. All layouts are optimized for 1280px+ screens.
- **Tablet** (768–1279px): Card grids collapse from multi-column to fewer columns. Tables
  gain horizontal scroll.
- **Mobile** (<768px): Single-column layout. AG Grid tables get pinned first column + horizontal
  scroll. Header becomes hamburger menu.

### Symbol Links

Anywhere a security symbol appears as clickable text (in tables, widgets, badges), clicking it
navigates to `/security/{symbol}`. Symbols are rendered in monospace bold font.

### Number Formatting

| Type | Format | Example |
|------|--------|---------|
| Price (USD) | 2 decimal places, no $ sign in tables | `17.45` |
| Percentage | 2 decimal places + `%` suffix | `9.13%` |
| Volume | Abbreviated with K/M suffix | `10.1K`, `2.5M` |
| Market cap | Abbreviated with M/B suffix | `$230M`, `$4.2B` |
| Dates | `MMM DD, YYYY` in display, `YYYY-MM-DD` in API calls | `Feb 24, 2026` |
| Dollar amounts (dividends) | 4 decimal places | `0.3984` |

### Conditional Color Signals

These color rules apply globally wherever the relevant data appears:

| Condition | Color |
|-----------|-------|
| `change_pct > 0` or any positive change | Green text |
| `change_pct < 0` or any negative change | Red text |
| `change_pct == 0` | Neutral / default text color |
| `is_suspended == true` | Red badge or strikethrough |
| `is_cumulative == true` | Green "Cum" badge |
| `is_cumulative == false` | Orange "Non-Cum" badge |
| Price above par | Subtle yellow/amber background in par-comparison contexts |
| Price below par | Subtle blue background in par-comparison contexts |
| Days to ex-dividend <= 5 | Yellow highlight (imminent) |

### Subscription Gating

Deferred to a later milestone. For MVP, all features are fully unlocked for all users. The spec
describes the complete feature set. Gating rules (Free vs Basic vs Pro) will be defined in a
separate document when Milestone 34 (Stripe Subscriptions) is reached.

---

## 1. Home

**Route**: `/`
**Purpose**: Market dashboard that gives an instant overview of the preferred stock universe with benchmark charts, market breadth indicators, top movers, upcoming events, economic calendar, and news.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Row 1: Benchmark Charts ──────────────────────────────────────────┐  │
│  │  ┌──────────────────┐ ┌──────────────────┐ ┌──────────────────┐     │  │
│  │  │  PFF              │ │  SPY              │ │  TLT              │     │  │
│  │  │  $31.42 +0.15%    │ │  $512.30 +0.30%   │ │  $88.75 -0.22%    │     │  │
│  │  │  ┌──────────────┐ │ │  ┌──────────────┐ │ │  ┌──────────────┐ │     │  │
│  │  │  │  (sparkline)  │ │ │  │  (sparkline)  │ │ │  │  (sparkline)  │ │     │  │
│  │  │  └──────────────┘ │ │  └──────────────┘ │ │  └──────────────┘ │     │  │
│  │  └──────────────────┘ └──────────────────┘ └──────────────────┘     │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌─── Row 2: Market Breadth Indicators ─────────────────────────────────┐  │
│  │  Advance / Decline    [███████████████░░░░░░░░] 420 ▲ / 273 ▼        │  │
│  │  New Highs / Lows     [██░░░░░░░░░░░░░░░░░░░░]  18 H /  42 L        │  │
│  │  Above / Below SMA20  [████████████░░░░░░░░░░] 385 A / 308 B        │  │
│  │  Above / Below SMA200 [██████████████░░░░░░░░] 448 A / 245 B        │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌─── Row 3: Top Movers ───────────────────────────────────────────────┐  │
│  │ ┌─ Top Gainers ──────┐┌─ Top Losers ──────┐┌─ Unusual Volume ────┐ │  │
│  │ │  (10 items)         ││  (10 items)        ││  (10 items)         │ │  │
│  │ │  [View All →]       ││  [View All →]      ││  [View All →]       │ │  │
│  │ └────────────────────┘└────────────────────┘└─────────────────────┘ │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌─── Row 4: Upcoming Events ──────────────────────────────────────────┐  │
│  │ ┌─ Nearest Ex-Dividend ──────────┐ ┌─ Nearest Earnings ──────────┐  │  │
│  │ │  (10 items)                     │ │  (10 items)                  │  │  │
│  │ │  [View Full Calendar →]         │ │  [View Full Calendar →]      │  │  │
│  │ └────────────────────────────────┘ └──────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌─── Row 5: Economic Calendar & Benchmark Rates ──────────────────────┐  │
│  │ ┌─ Economic Calendar ────────────┐ ┌─ Benchmark Rates ───────────┐  │  │
│  │ │  Upcoming macro events         │ │  SOFR     │ 4.31% │ +0.02   │  │  │
│  │ │  (FOMC, CPI, Jobs, etc.)       │ │  SOFR3M   │ 4.32% │ -0.01   │  │  │
│  │ │                                 │ │  T5Y      │ 4.12% │ +0.03   │  │  │
│  │ │                                 │ │  T10Y     │ 4.45% │ -0.01   │  │  │
│  │ │                                 │ │  PRIME    │ 8.50% │  0.00   │  │  │
│  │ └────────────────────────────────┘ └─────────────────────────────┘  │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  ┌─── Row 6: Latest News ──────────────────────────────────────────────┐  │
│  │  (10 headlines)                                                      │  │
│  │  [More News →]                                                       │  │
│  └──────────────────────────────────────────────────────────────────────┘  │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Section | API Endpoint |
|---------|-------------|
| PFF Chart | `GET /api/stocks/PFF` (FMP historical OHLC, 3 months of daily candles) |
| SPY Chart | `GET /api/stocks/SPY` (FMP historical OHLC, 3 months of daily candles) |
| TLT Chart | `GET /api/stocks/TLT` (FMP historical OHLC, 3 months of daily candles) |
| Market Breadth | `GET /api/securities/breadth` (new endpoint, DB tickers only) |
| Top Gainers | `GET /api/securities/top?category=gainers&limit=10` (DB tickers only) |
| Top Losers | `GET /api/securities/top?category=losers&limit=10` (DB tickers only) |
| Unusual Volume | `GET /api/securities/top?category=unusual_volume&limit=10` (DB tickers only) |
| Nearest Ex-Dividend | `GET /api/dividends/upcoming?days_ahead=30&limit=10` (DB tickers only) |
| Nearest Earnings | `GET /api/calendar/earnings?limit=10` (DB parent company commons only) |
| Economic Calendar | `GET /api/economic-calendar` (new endpoint, proxies FMP) |
| Benchmark Rates | `GET /api/benchmarks` |
| Latest News | `GET /api/news?limit=10` (DB parent company commons only) |

### Row 1: Benchmark Charts (PFF, SPY, TLT)

Three equal-width cards displayed side-by-side, each showing a key market benchmark ETF.

| Card | Ticker | Represents |
|------|--------|-----------|
| Left | **PFF** | iShares Preferred & Income Securities ETF -- the primary preferred stock benchmark |
| Center | **SPY** | S&P 500 ETF -- broad equity market health |
| Right | **TLT** | iShares 20+ Year Treasury Bond ETF -- long-duration bond market / interest rate sensitivity |

Each card displays:
- **Ticker symbol** (bold) and **ETF name** (muted, abbreviated)
- **Current price** and **daily change%** (green/red colored)
- **Candlestick chart**: A full OHLC candlestick chart showing the last **3 months** of daily
  bars (approximately 65 trading days). Rendered via a pure SVG candlestick component.
  Green candles for up days, red candles for down days. The chart is ~150px tall, compact
  but readable. Optional hover tooltip showing date, O/H/L/C.

Data for these cards comes from FMP API via `GET /api/stocks/{symbol}`, which returns
current price, change, and 3-month OHLC history for any stock/ETF ticker. The endpoint
fetches from FMP's `/stable/historical-price-eod/full` and returns the last 65 trading days.

### Row 2: Market Breadth Indicators

Four horizontal 100% stacked bar charts (segmented progress bar style) displayed vertically,
one per line. Each bar spans the full width of the content area. These provide a quick
health check of the preferred stock universe **from our database only** (all tickers stored
in our `securities` table -- preferred stocks, ETDs, and convertibles).

| Indicator | Left Segment (green) | Right Segment (red) | Calculation |
|-----------|---------------------|---------------------|-------------|
| **Advance / Decline** | Securities with `change_pct > 0` today | Securities with `change_pct < 0` today | Count of positive vs negative daily changes |
| **Above / Below SMA20** | Securities where `last > sma_20` | Securities where `last <= sma_20` | Requires SMA20 calculation (20-day simple moving average) |
| **Above / Below SMA200** | Securities where `last > sma_200` | Securities where `last <= sma_200` | Requires SMA200 calculation (200-day simple moving average) |

Each bar displays:
- **Label** on the left (e.g., "Advance / Decline")
- **Stacked bar** in the middle: green segment proportional to left count, red segment
  proportional to right count. A thin neutral divider between them.
- **Counts** on the right (e.g., "420 ▲ / 273 ▼")

Securities with zero change or at neither extreme are counted as neutral and excluded from
the bar (or shown as a thin gray sliver in the center).

**New backend requirements**:
- New endpoint `GET /api/securities/breadth` returning:
  ```json
  {
    "advance_decline": { "advancing": 420, "declining": 273, "unchanged": 0 },
    "new_highs_lows": { "new_highs": 18, "new_lows": 42 },
    "sma20": { "above": 385, "below": 308 },
    "sma200": { "above": 448, "below": 245 }
  }
  ```
- SMA20 and SMA200 calculations need to be added to the calculation engine (requires 20 and
  200 days of price history respectively). Store `sma_20` and `sma_200` in `calculated_metrics`
  or compute on the fly for the breadth endpoint.

### Row 3: Top Movers

Three equal-width widget cards displayed side-by-side. **All data is sourced exclusively from
tickers in our `securities` database** (preferred stocks, ETDs, convertibles -- no external
symbols).

| Widget | Items | Columns per Row | Sort |
|--------|-------|----------------|------|
| **Top Gainers** | 10 | Symbol, Last, Change%, Volume | `change_pct DESC` where `change_pct > 0` |
| **Top Losers** | 10 | Symbol, Last, Change%, Volume | `change_pct ASC` where `change_pct < 0` |
| **Unusual Volume** | 10 | Symbol, Volume, Avg Vol, Ratio | `(volume / avg_volume_10d) DESC` where `volume > 3 × avg_volume_10d` |

Each card has:
- **Title** header
- **10 rows** of data in a compact table
- **"View All" link** at the bottom navigating to the Screener with pre-applied sort/filter:
  - Top Gainers → `/screener?sort=change_pct&order=desc`
  - Top Losers → `/screener?sort=change_pct&order=asc`
  - Unusual Volume → `/screener?sort=volume&order=desc`

Change% values are green (positive) or red (negative). Volume uses K/M abbreviations.

### Row 4: Upcoming Events

Two equal-width cards displayed side-by-side.

#### Nearest Ex-Dividend (Left Card)

Shows the next 10 upcoming ex-dividend events. **Data is sourced exclusively from tickers
in our `securities` database** -- only preferred stocks, ETDs, and convertibles that exist
in our `dividends` table are included.

| Column | Description |
|--------|-------------|
| Symbol | Clickable → `/security/{symbol}` |
| Ex-Date | Formatted as `MMM DD` |
| Days Away | Number of days until ex-date. Yellow highlight if <= 5 days |
| Amount | Dividend per share |
| CY | Current yield |

**"View Full Calendar" link** → navigates to `/calendar` (Dividend Calendar tab).

#### Nearest Earnings (Right Card)

Shows the next 10 upcoming parent company earnings announcements. **Only parent companies
(common stocks) whose preferred/ETD/convertible issues exist in our `securities` database
are shown** -- no arbitrary common stocks from external sources.

The `common_stock_symbol` field on `securities` rows is used to identify which parent
companies are relevant. Earnings data is fetched from FMP API for those parent tickers.

| Column | Description |
|--------|-------------|
| Common Stock | Parent company ticker (e.g., "ABR") |
| Company | Company name (truncated) |
| Report Date | Expected date, formatted as `MMM DD` |
| EPS Est. | Consensus EPS estimate (or `—` if unavailable) |
| Preferred | Count of preferred issues (e.g., "3 issues") |

Clicking a row navigates to `/stock/{common_stock_symbol}`.
**"View Full Calendar" link** → navigates to `/calendar` (Earnings Calendar tab).

### Row 5: Economic Calendar and Benchmark Rates

Two cards displayed side-by-side.

#### Economic Calendar (Left Card, wider)

A compact list of upcoming macroeconomic events that are relevant to preferred stock and
fixed-income investors.

| Column | Description |
|--------|-------------|
| Date | Event date, formatted as `MMM DD` |
| Time | Release time (ET) |
| Event | Event name (e.g., "FOMC Rate Decision", "CPI", "Non-Farm Payrolls", "Initial Jobless Claims") |
| Previous | Previous reported value |
| Forecast | Consensus forecast |
| Actual | Actual value (filled in after release, or `—` if upcoming) |

Events are sorted by date ascending (next upcoming first). Show the next ~10 events.
Events happening today are highlighted with a subtle accent background.

**New backend requirements**:
- New endpoint `GET /api/economic-calendar` that fetches upcoming macro events. Data can be
  sourced from FMP's economic calendar endpoint, a free calendar API, or stored manually.
  Returns an array of event objects sorted by date.

#### Benchmark Rates (Right Card, narrower)

A compact table showing the current values of all tracked floating-rate benchmarks.

| Column | Description |
|--------|-------------|
| Benchmark | Rate name (e.g., "SOFR", "SOFR3M", "T5Y", "T10Y", "PRIME") |
| Rate | Current rate value as percentage |
| Change | Daily change in basis points (green if positive, red if negative, gray if zero) |

Data from `GET /api/benchmarks`. Sorted in the order: SOFR, SOFR3M, T5Y, T10Y, PRIME.

### Row 6: Latest News

A full-width section at the bottom showing the 10 most recent news headlines. **News is
fetched only for common stock symbols whose issues exist in our `securities` database.**
The backend derives the list of relevant common stock tickers from distinct `common_stock_symbol`
values in the `securities` table and queries FMP news for those symbols only.

Each headline row shows:
- **Headline text** (truncated to 1 line, full text on hover tooltip)
- **Source name** (e.g., "Reuters") in muted text
- **Time ago** (e.g., "2h ago")
- **Symbol tags** (if any) as clickable badges

Clicking a headline opens the source URL in a new tab.
Clicking a symbol badge navigates to `/security/{symbol}`.
A **"More News"** link at the bottom navigates to `/news`.

### Interactions

| Action | Behavior |
|--------|----------|
| Click any **symbol** in any widget | Navigate to `/security/{symbol}` |
| Click a **common stock symbol** in earnings | Navigate to `/stock/{symbol}` |
| Click **"View All"** on a mover widget | Navigate to Screener with pre-applied sort |
| Click **"View Full Calendar"** | Navigate to `/calendar` with the appropriate tab |
| Click a **news headline** | Open source URL in new tab |
| Click a **news symbol badge** | Navigate to `/security/{symbol}` |
| All data loads on page mount | No auto-refresh (user refreshes the page to update) |

---

## 2. Screener

**Route**: `/screener`
**Purpose**: Full-featured data table for all ~700 preferred stocks with 150+ sortable, filterable, togglable columns.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Toolbar ────────────────────────────────────────────────────────┐     │
│  │ [Search: 🔍 ___________]  [Preset: Overview ▾]  [Columns ⚙]      │     │
│  │ [Filters: Sector ▾  Rate Type ▾  FI Type ▾  Exchange ▾  CY Range ▾  More ▾] │ │
│  │ [Save Screener 💾]  [Load Saved ▾]                                │     │
│  └────────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── AG Grid ───────────────────────────────────────────────────────┐     │
│  │ Symbol │ Last │ Change% │ Volume │ CY │ YTW │ Sector │ ...       │     │
│  │────────│──────│─────────│────────│────│─────│────────│───         │     │
│  │ ABRpD  │17.45 │ -0.17%  │ 2.6K   │9.13│9.14 │MORTGAGE│ ...       │     │
│  │ ABRpE  │17.35 │ -0.29%  │ 1.3K   │9.01│9.00 │MORTGAGE│ ...       │     │
│  │ ...    │...   │ ...     │ ...    │... │...  │...     │ ...       │     │
│  │                                                                   │     │
│  │  [Showing 1-50 of 693]  [◄ Prev]  [Page 1 ▾]  [Next ►]          │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Action | API Endpoint |
|--------|-------------|
| Load table data | `GET /api/securities?page=1&limit=50&sort=symbol&order=asc` |
| Search | `GET /api/securities?search={query}` |
| Filter by field | `GET /api/securities?sector=MORTGAGE&min_cy=8` (etc.) |
| Save screener | `POST /api/screeners` |
| Load saved | `GET /api/screeners` then `GET /api/screeners/{id}` |

### Toolbar

The toolbar sits above the AG Grid and contains:

1. **Search box**: Text input with a search icon. Filters by symbol or company name
   (case-insensitive). Debounced (300ms) -- triggers a new API call with `?search=` param
   as the user types.

2. **Preset selector**: Dropdown or tab bar to switch between the 5 preset column views:

   | Preset | Visible Columns |
   |--------|----------------|
   | **Overview** | Symbol, Company Name, Last, Net, Change%, Volume, CY, YTW, Sector, Security Type, Exchange, Par, Call Date, Maturity Date |
   | **Yield** | Symbol, Last, CY, CY DIV, CY Stripped, YTC Simple, YTC XIRR, YTC30, YTM Simple, YTM XIRR, YT30, YTW, Years Until Call, Years Until Maturity |
   | **Dividend** | Symbol, Last, Ex-Dividend, Days to Ex-Div, Dividend, Accumulated Div, Current Annual Amount, Suspended, Cumulative, Distribution Dates, Frequency |
   | **ETF Exposure** | Symbol, Last, PFF, PGX, FPE, PGF, VRP, PSK, PFXF, PFFD, EPRF, PFFA, PFFV, PFFR, SPFF, PFLD, ETF % Volume |
   | **Fundamentals** | Symbol, Last, Par, Coupon, Annual Amount, Seniority, IPO Date, Years Since IPO, Rate Type, FI Type, Issue Size, Market Cap, S&P, Moody's, Fitch |

   Switching presets changes which columns are visible. The user can further customize from
   any preset using the column toggle panel.

3. **Column toggle panel**: A gear icon that opens a sidebar or dropdown listing all ~150
   columns organized by group (Price, CY, YTC, YTM, 30&W, Dividend, ID, Classification,
   Fundamentals, Float, Technical, Ratings, Earnings, ETF Holdings, ETF %, ETF MV, ETF Deltas).
   Each column has a checkbox. Toggling a checkbox shows/hides that column in the grid.

4. **Filter controls**: Dropdown selectors for commonly-filtered fields:
   - Sector (multi-select)
  - Rate Type (Fix / Float / Fix-Float / Fix-Reset / Special)
  - FI Type (Fixed / Fixed-to-Float / Floating)
   - Exchange (XNYS / XNAS)
   - CY Range (min/max number inputs)
   - YTW Range (min/max number inputs)
   - "More Filters" expands additional options: Cumulative, Suspended, Has Maturity,
     Call Date range

5. **Save / Load Screener**: For logged-in users:
   - "Save" button captures the current filter config, column visibility, column order, and
     sort state as a named screener configuration.
   - "Load Saved" dropdown lists previously saved screeners. Selecting one restores that
     configuration.

### AG Grid Configuration

| Setting | Value |
|---------|-------|
| Row model | Client-side (all ~700 rows loaded; server-side pagination as fallback for slow connections) |
| Virtual scrolling | Enabled (only visible rows rendered in the DOM) |
| Default row height | 32px (compact) |
| Header height | 36px |
| Column resizing | Enabled (drag column borders) |
| Column reordering | Enabled (drag column headers) |
| Multi-sort | Enabled (hold Shift + click to add secondary sort) |
| Row selection | Single-click to highlight row, double-click or click symbol to navigate |
| Pinned columns | Symbol column is always pinned to the left |
| Alternating row colors | Subtle alternating background for readability |
| Hover effect | Row highlight on hover |

### Column Groups

Columns are organized under collapsible group headers:

| Group | Columns |
|-------|---------|
| **Price** | Last, Net, Change%, Volume, Close, Avg Vol, Last Stripped, Par Stripped % |
| **CY** | CY, CY DIV, CY Stripped |
| **YTC** | YTC Simple, YTC XIRR, YTC30, Dividends Until Call, Call Date, Years Until Call |
| **YTM** | YTM Simple, YTM XIRR, Dividends Until Maturity, Maturity Date, Years Until Maturity |
| **30 & W** | YT30, Dividends Until 30 Days, YTW |
| **Dividend** | Ex-Dividend, Days to Ex-Div, Dividend, Declared Date, Furthest Declared, Accumulated Dividend, Suspended, Cumulative, Distribution Dates, Frequency |
| **ID** | Company Name, CIK, Common Stock, CUSIP, SEDOL, FIGI |
| **Classification** | Sector, SIC Classification, GICS Industry |
| **Fundamentals** | Annual Amount, Current Annual Amount, Par, Coupon, Is Tax Deductible, Seniority, IPO, Years Since IPO, Security Type, Rate Type, FI Type, Issue, Market Cap, Exchange |
| **Float** | Benchmark, Benchmark Rate, Fixed Rate, Min Rate, Max Rate, ARRC, Pro Rata |
| **Ratings** | S&P, Moody's, Fitch, S&P Dated, S&P Outlook, Moody's Dated, Moody's Outlook, Fitch Dated, Fitch Outlook |
| **Earnings** | EPS Report Date, EPS, EPS Estimated, EPS Surprise, EPS Fiscal Period, Next Report Date, Next Estimate, Next Fiscal Period |
| **ETF Holdings** | PFF, PGX, FPE, PGF, VRP, PSK, PFXF, PFFD, EPRF, PFFA, PFFV, PFFR, SPFF, PFLD |
| **ETF % of Issue** | PFF %, PGX %, ..., PFLD % |
| **ETF MV** | PFF MV, PGX MV, ..., PFLD MV |
| **ETF Deltas** | PFF Delta, PGX Delta, ..., PFLD Delta (rendered as mini bar charts in cells) |
| **ETF Aggregate** | ETF % Volume |

### Cell Renderers

| Column(s) | Renderer |
|-----------|----------|
| Symbol | Bold monospace, clickable link to `/security/{symbol}` |
| Change% | Green text if positive, red if negative, neutral if zero |
| Net | Green text if positive, red if negative |
| Suspended | Red "Yes" / Green "No" |
| Cumulative | Green "Yes" / Orange "No" |
| CY, YTW, YTC*, YTM*, YT30 | Right-aligned, 2 decimal places, `%` suffix |
| ETF Delta columns | Mini column chart (10 bars) rendered inline. Green bars for positive, red for negative |
| Call Date, Maturity Date | Formatted as `MMM DD, YYYY`. Red text if date is in the past |
| Days to Ex-Div | Yellow highlight if <= 5 days |

### Pagination

- Default 50 rows per page.
- Pagination controls below the grid: "Prev", "Next", page number selector, "Showing X–Y of Z".
- Page, limit, sort, order, and all filter params are reflected in the URL query string so
  the view is shareable/bookmarkable.

### Interactions

| Action | Behavior |
|--------|----------|
| Click symbol cell | Navigate to `/security/{symbol}` |
| Click column header | Sort by that column (toggle asc/desc). Triggers new API call with `?sort=&order=` |
| Shift + click header | Add secondary sort |
| Type in search box | Debounced search, filters results |
| Change filter dropdown | Triggers new API call with filter params |
| Switch preset | Changes visible columns (client-side only, no API call) |
| Toggle column in panel | Show/hide that column (client-side) |
| Click "Save Screener" | Opens a name input modal, saves to backend |
| Click "Load Saved" | Dropdown of saved screeners, selecting restores that view |
| Resize/reorder columns | Persisted in the saved screener config if saved |

---

## 3. Security Detail

**Route**: `/security/{symbol}`
**Purpose**: Full profile page for a single preferred stock or baby bond, with chart, all data sections, related securities, latest news, recent SEC filings, and comments.

This page is reached by clicking any symbol link throughout the app. It is the central
detail view that aggregates data from multiple API endpoints into one comprehensive page.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Hero Section ──────────────────────────────────────────────────┐      │
│  │  ABRpD                                        MORTGAGE │ PFD │ NYSE│      │
│  │  Arbor Realty Trust, Inc. 6.375% Series D...                     │      │
│  │  $17.45   -$0.03 (-0.17%)  ▼                                    │      │
│  └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│  ┌─── Price Chart ───────────────────────────────────────────────────┐     │
│  │  [1D] [1W] [1M] [3M] [6M] [1Y] [5Y] [All]   [Candle │ Line]    │     │
│  │  ┌────────────────────────────────────────────────────────┐      │     │
│  │  │              (Lightweight Charts)                       │      │     │
│  │  └────────────────────────────────────────────────────────┘      │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Key Stats ──────────┐  ┌─── Yield Breakdown ──────────────────┐     │
│  │  CY        9.13%       │  │  CY Fixed    9.13% ◀ active          │     │
│  │  YTW       9.14%       │  │  CY DIV      9.13%                   │     │
│  │  YTC XIRR  317.30%     │  │  CY Float    —                       │     │
│  │  YTM XIRR  —           │  │  CY Stripped  9.19%                  │     │
│  │  Par       $25.00      │  │  YTC Simple   172.92%                │     │
│  │  Coupon    6.375%      │  │  YTC XIRR     317.30%               │     │
│  │  Call Date Jun 02, 2026│  │  YTC30        44.68%                 │     │
│  │  Maturity  —           │  │  YTM Simple   —                      │     │
│  │  Frequency Quarterly   │  │  YTM XIRR     —                      │     │
│  │  Seniority Jr. Sub.    │  │  YT30         543.94%                │     │
│  │  Cumulative Yes ✓      │  │  YTW          9.14% ◀ selected       │     │
│  │  Suspended  No         │  │                                       │     │
│  └────────────────────────┘  └───────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Dividends ──────────────────────┐  ┌─── Floating Rate ──────────┐   │
│  │  Accumulated: $0.1119              │  │  (hidden for fixed-rate     │   │
│  │  Next Expected Ex-Date: ~Apr 15    │  │   securities)               │   │
│  │                                    │  │                             │   │
│  │  Ex-Date     │ Pay Date │ Amount   │  │  Benchmark:  SOFR3M        │   │
│  │  Jan 15 2026 │ Jan 30   │ $0.3984  │  │  Rate:       4.31%         │   │
│  │  Oct 15 2025 │ Oct 30   │ $0.3984  │  │  Spread:     +3.67%        │   │
│  │  Jul 15 2025 │ Jul 30   │ $0.3984  │  │  ARRC:       +0.26%        │   │
│  │  ...                               │  │  Effective:  8.24%          │   │
│  └────────────────────────────────────┘  │  Min / Max:  — / —          │   │
│                                           └────────────────────────────┘   │
│                                                                              │
│  ┌─── Credit Ratings ────────────────────────────────────────────────┐      │
│  │  S&P:    —                                                        │      │
│  │  Moody's: —                                                       │      │
│  │  Fitch:  —                                                        │      │
│  └───────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│  ┌─── ETF Exposure ─────────────────────────────────────────────────┐      │
│  │  ETF   │ Shares   │ Weight%  │ Market Value  │ 10-Day Delta      │      │
│  │  PFF   │ 698,884  │ 7.60%   │ $12,195,526   │ (mini bar chart)  │      │
│  │  PFFV  │  47,118  │ 0.51%   │ $822,209      │ (mini bar chart)  │      │
│  │  PFFR  │  41,850  │ 0.45%   │ $730,283      │ (mini bar chart)  │      │
│  └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│  ┌─── Earnings ───────────┐                                                │
│  │  Last Report: Mar 19   │                                                │
│  │  EPS: —                │                                                │
│  │  Estimated: —          │                                                │
│  │  Surprise: —           │                                                │
│  │  Next Report: —        │                                                │
│  └────────────────────────┘                                                │
│                                                                              │
│  ┌─── Related Securities ────────────────────────────────────────────┐     │
│  │  Other preferred issues from Arbor Realty Trust (ABR):            │     │
│  │                                                                    │     │
│  │  Symbol │ Last  │ CY    │ YTW   │ Call Date    │ Type             │     │
│  │  ABRpD  │ 17.45 │ 9.13% │ 9.14% │ Jun 02 2026 │ PFD (current)   │     │
│  │  ABRpE  │ 17.35 │ 9.01% │ 9.00% │ Aug 11 2026 │ PFD             │     │
│  │  ABRpF  │ 22.18 │ 7.04% │ 7.05% │ Oct 12 2026 │ PFD (F-to-F)   │     │
│  │                                                                    │     │
│  │  [View ABR Common Stock →]                                        │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── News ─────────────────────────┐  ┌─── SEC Filings ──────────────┐   │
│  │  Latest issuer/parent headlines  │  │  8-K     2026-02-15         │   │
│  │  Source • time ago     [Read →]  │  │  Dividend declaration       │   │
│  │  ...                    [Read →] │  │  10-K    2026-02-10         │   │
│  │  [View All News →]               │  │  Annual report     [SEC →]  │   │
│  └──────────────────────────────────┘  │  [View All SEC Filings →]   │   │
│                                         └─────────────────────────────┘   │
│                                                                              │
│  ┌─── Comments ──────────────────────────────────────────────────────┐     │
│  │  Sort: [Newest ▾ | Top Voted]                                     │     │
│  │                                                                    │     │
│  │  [Write a comment... ]                          [Post]            │     │
│  │                                                                    │     │
│  │  ┌─ John  •  2 hours ago  •  ▲ 5  ▼ 1 ─────────────────────┐    │     │
│  │  │ I think ABRpD is undervalued at this price. Good CY.      │    │     │
│  │  │ [Reply]                                                    │    │     │
│  │  │  ┌─ Sarah  •  1 hour ago  •  ▲ 2  ▼ 0 ───────────────┐  │    │     │
│  │  │  │ Agreed, but watch the call date in June.             │  │    │     │
│  │  │  └──────────────────────────────────────────────────────┘  │    │     │
│  │  └────────────────────────────────────────────────────────────┘    │     │
│  │                                                                    │     │
│  │  [Load more comments...]                                          │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Section | API Endpoint |
|---------|-------------|
| Hero + Key Stats + Yield + Float + Ratings + Earnings + ETF | `GET /api/securities/{symbol}` |
| Dividend history | `GET /api/dividends/{symbol}?limit=12` |
| Price chart | FMP API historical price data (proxied through backend) |
| Related securities | `GET /api/securities?search={common_stock_symbol}` (filter by common stock) |
| News preview | `GET /api/news?symbol={symbol}&limit=5` |
| SEC filings preview | `GET /api/edgar/filings?symbol={symbol}&limit=5` |
| Comments | `GET /api/securities/{symbol}/comments` (new endpoint) |

### Hero Section

Displays at the top of the page:
- **Symbol** in large bold text (e.g., "ABRpD")
- **Company Name** in smaller text below
- **Last Price** in large font with Change$ and Change% next to it (green/red colored)
- **Badges** on the right side: Sector (e.g., "MORTGAGE"), Security Type (e.g., "PFD"),
  Exchange (e.g., "NYSE")

### Price Chart

TradingView Lightweight Charts component.

| Feature | Detail |
|---------|--------|
| Library | `lightweight-charts` by TradingView |
| Chart type toggle | Candlestick (default) or Line chart |
| Time range buttons | 1D, 1W, 1M, 3M, 6M, 1Y, 5Y, All |
| Default range | 1Y |
| Tooltip | Date, Open, High, Low, Close, Volume on hover |
| Theme | Matches app dark/light theme |
| Height | ~350px |

Switching time range fetches new data from the backend (which proxies to FMP API).

### Key Stats Grid

Two-column key-value grid displayed to the left of the yield breakdown.

| Stat | Value Format |
|------|-------------|
| CY | `9.13%` |
| YTW | `9.14%` |
| YTC XIRR | `317.30%` or `—` if null |
| YTM XIRR | Value or `—` |
| Par | `$25.00` |
| Coupon | `6.375%` |
| Call Date | `Jun 02, 2026` or `—` |
| Maturity | Date or `—` (perpetual) |
| Frequency | `Quarterly` / `Monthly` / `Semi-Annual` / `Annual` |
| Seniority | Full text |
| Cumulative | Green checkmark or red X |
| Suspended | Green "No" or red "Yes" |

### Yield Breakdown Card

Lists every yield variant with values. The "active" yield (the one selected for CY) is
highlighted with a left-border accent and a label like "active". The YTW value is also
marked as "selected" showing which yield was chosen as the worst.

Null yields display as `—` (em dash) in muted text.

### Dividend Section

- **Accumulated Dividend**: Dollar amount displayed prominently.
- **Next Expected Ex-Date**: Computed from `distribution_dates` and frequency. Displayed
  with days-away count.
- **History table**: Last 12 dividend events. Columns: Ex-Date, Payment Date, Amount,
  Declared Date. Sorted by date descending (most recent first).

### Floating Rate Section

Only rendered when `fi_type` is `"Fixed-to-Float"` or `"Floating"`. Hidden entirely for
fixed-rate securities.

Displays: Benchmark Type, Current Benchmark Rate, Fixed Spread, ARRC, Effective Rate,
Min Rate, Max Rate, Pro Rata flag.

### Credit Ratings Card

Three-column layout for S&P, Moody's, Fitch. Each shows:
- Rating value (e.g., "BB+") or "NR" or "—" if unrated
- Outlook (e.g., "Stable") in muted text
- Date of last rating action

### ETF Exposure Table

Only shows ETFs that actually hold this security (rows where shares > 0).
Columns: ETF Symbol, Shares Held, Weight%, Market Value, 10-Day Delta (mini bar chart).
Sorted by weight% descending.

### Earnings Card

Displays the most recent parent company earnings data and next expected report.
If no earnings data exists, shows "No earnings data available" in muted text.

### Related Securities Section

Queries all securities sharing the same `common_stock_symbol`.

- Table columns: Symbol, Last, CY, YTW, Call Date, Security Type
- The current security is highlighted in the table (different background or "current" label)
- Click any other symbol → navigate to that security's detail page
- **"View Common Stock"** button at the bottom → navigates to `/stock/{common_stock_symbol}`

### News Section

Shows the latest relevant news for the issuer / parent company using the existing news pipeline.

- Loads the most recent 5 articles from `GET /api/news?symbol={symbol}&limit=5`
- Displays: headline, source, relative time, and external **"Read →"** link
- Uses the existing symbol-filter behavior: preferred symbols resolve through stored parent-company
  tags, so filtering still operates on common-stock symbols under the hood
- Footer link: **"View All News"** → navigates to `/news?symbol={symbol}`

### SEC Filings Section

Shows the latest issuer filings as an inline preview of the full SEC Filings page.

- Loads the most recent 5 filings from `GET /api/edgar/filings?symbol={symbol}&limit=5`
- Displays: Filing Type, Filed Date, Description, and SEC link
- SEC links open the filing on the SEC website in a new tab
- Footer link: **"View All SEC Filings"** → navigates to `/sec-filings?symbol={symbol}`

### Comments Section

Threaded comment system at the bottom of the page.

| Feature | Detail |
|---------|--------|
| Authentication | Must be logged in to post a comment. Non-logged-in users see comments read-only with a "Log in to comment" prompt |
| Comment content | Plain text (no markdown, no HTML). Max 2000 characters |
| Threading | 1 level deep. Top-level comments can have replies. Replies cannot have replies |
| Voting | Upvote (▲) and downvote (▼) buttons on each comment. Vote count displayed. One vote per user per comment |
| Sorting | Toggle between "Newest" (by `created_at` DESC) and "Top Voted" (by `upvotes - downvotes` DESC) |
| Pagination | Show 20 comments initially, "Load more" button to fetch the next batch |
| Display | Each comment shows: username, time ago, vote count, comment text. Replies are indented below their parent |
| Moderation | Users can delete their own comments. Admins can delete any comment |

**New backend requirements** (to be added to API_PLAN.md and DATA_DICTIONARY.md in future milestones):

- **Table**: `comments` (id, security_id FK, user_id FK, parent_comment_id nullable FK self-referencing, body TEXT, upvotes INT default 0, downvotes INT default 0, created_at TIMESTAMPTZ, updated_at TIMESTAMPTZ)
- **Table**: `comment_votes` (id, comment_id FK, user_id FK, vote_value SMALLINT +1 or -1, unique constraint on comment_id + user_id)
- **Endpoints**:
  - `GET /api/securities/{symbol}/comments?sort=newest&page=1&limit=20`
  - `POST /api/securities/{symbol}/comments` (body: `{ "body": "text", "parent_comment_id": null }`)
  - `POST /api/comments/{comment_id}/vote` (body: `{ "value": 1 }` or `{ "value": -1 }`)
  - `DELETE /api/comments/{comment_id}` (owner or admin only)

---

## 4. Common Stock

**Route**: `/stock/{symbol}`
**Purpose**: Lightweight page for the parent company's common stock, showing its price chart, fundamental data, and links to all its preferred issues.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Hero ──────────────────────────────────────────────────────────┐      │
│  │  ABR  •  Arbor Realty Trust, Inc.                                 │      │
│  │  $14.52   +$0.18 (+1.25%)  ▲                                     │      │
│  └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│  ┌─── Price Chart ───────────────────────────────────────────────────┐     │
│  │  [1D] [1W] [1M] [3M] [6M] [1Y] [5Y] [All]   [Candle │ Line]    │     │
│  │  ┌────────────────────────────────────────────────────────┐      │     │
│  │  │              (Lightweight Charts)                       │      │     │
│  │  └────────────────────────────────────────────────────────┘      │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Fundamentals ────────────────────────────────────────────────┐       │
│  │  Market Cap     │ P/E Ratio  │ EPS       │ Dividend Yield       │       │
│  │  $1.8B          │ 8.5        │ $1.71     │ 3.2%                 │       │
│  │                 │            │           │                      │       │
│  │  Revenue (TTM)  │ Net Income │ Shares Out│ 52W Range            │       │
│  │  $1.4B          │ $320M      │ 124M      │ $10.50 - $16.20      │       │
│  └─────────────────────────────────────────────────────────────────┘       │
│                                                                              │
│  ┌─── Preferred Issues ─────────────────────────────────────────────┐      │
│  │  Preferred stocks and baby bonds issued by Arbor Realty Trust:    │      │
│  │                                                                    │      │
│  │  Symbol │ Last  │ CY    │ YTW   │ Call Date    │ Maturity │ Type  │      │
│  │  ABRpD  │ 17.45 │ 9.13% │ 9.14% │ Jun 02 2026 │ —        │ PFD   │      │
│  │  ABRpE  │ 17.35 │ 9.01% │ 9.00% │ Aug 11 2026 │ —        │ PFD   │      │
│  │  ABRpF  │ 22.18 │ 7.04% │ 7.05% │ Oct 12 2026 │ —        │ PFD   │      │
│  └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Section | API Endpoint |
|---------|-------------|
| Hero + Chart + Fundamentals | `GET /api/stocks/{symbol}` (new endpoint, proxies FMP API) |
| Preferred Issues table | `GET /api/securities?common_stock={symbol}` (new query param) |

### Hero Section

Displays the common stock symbol, full company name, current price, and daily change with
green/red coloring. Simpler than the Security Detail hero (no badges).

### Price Chart

Same TradingView Lightweight Charts component as the Security Detail page. Same time ranges
(1D, 1W, 1M, 3M, 6M, 1Y, 5Y, All), same candlestick/line toggle.

### Fundamentals Grid

Key financial metrics displayed in a clean grid layout:

| Metric | Source |
|--------|--------|
| Market Cap | FMP API |
| P/E Ratio | FMP API |
| EPS (TTM) | FMP API |
| Dividend Yield | FMP API |
| Revenue (TTM) | FMP API |
| Net Income | FMP API |
| Shares Outstanding | FMP API |
| 52-Week Range | FMP API |

If any metric is unavailable, display `—` instead.

### Preferred Issues Table

Lists all preferred stocks and baby bonds from the `securities` table that share this
`common_stock_symbol`. Columns: Symbol, Last, CY, YTW, Call Date, Maturity Date, Security Type.
Clicking a symbol navigates to `/security/{symbol}`.

**New backend requirements**:
- New endpoint `GET /api/stocks/{symbol}` that fetches common stock data from FMP API
  (price, fundamentals) and returns it in a normalized JSON response.
- New query parameter on `GET /api/securities`: `common_stock={symbol}` to filter by parent
  company common stock ticker.

---

## 5. ETF Holdings

**Route**: `/etf-holdings`
**Purpose**: Explore the full composition of the tracked preferred stock ETFs. Daily snapshots scraped from official fund provider websites. Shows ALL holdings including those not yet in our securities database.
**Auth**: Public page. Full ETF holdings data requires Basic+ subscription. Free-tier users see the page with a banner prompting them to upgrade for full access.

**Current status**: PFF, PGX, PGF, VRP live (iShares + Invesco scrapers). FPE, PSK scrapers planned (Milestone 21C–21D).

### Data Source

ETF holdings are scraped directly from each fund provider's official website — no third-party API involved. The scraper runs daily at 6 AM ET. The snapshot date is taken from the fund provider's own report (always the *previous* weekday — providers publish yesterday's holdings). On backend startup, a check verifies whether all scraper ETFs have data for the expected date; if any are missing, a fetch is automatically triggered.

Holdings matching against the `securities` table uses 9-digit CUSIP as the primary key. Unmatched holdings (foreign preferreds, cash, trust certificates not in our DB) are stored with `security_id=NULL` and displayed using raw ticker/name from the fund provider. The `matched` flag in the API response differentiates these.

| ETF | Provider | Scraper | Status |
|-----|----------|---------|--------|
| PFF | BlackRock/iShares | `ishares_service.py` | ✅ Live |
| PGX | Invesco | `invesco_service.py` | ✅ Live (Playwright, 95% match) |
| FPE | First Trust | `first_trust_service.py` | 🔲 Planned |
| PGF | Invesco | `invesco_service.py` | ✅ Live (Playwright, 97% match) |
| VRP | Invesco | `invesco_service.py` | ✅ Live (Playwright, 25% match — VRP holds bond-CUSIPs outside our preferred DB) |
| PSK | SSGA/SPDR | `ssga_service.py` | 🔲 Planned |
| PFXF–PFLD (8 others) | VanEck, Global X, etc. | TBD | 🔲 Future |

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Controls ──────────────────────────────────────────────────────┐     │
│  │  ETF: [PFF - iShares Preferred ▾]    Date: [2026-03-02 ▾]        │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Holdings Table ────────────────────────────────────────────────┐     │
│  │  Symbol │ Company      │ Sector   │ Shares  │ Weight%│ MV   │Last│CY  │  │
│  │─────────│──────────────│──────────│─────────│────────│──────│────│────│  │
│  │  ABRpD  │ Arbor Realty │ MORTGAGE │ 698,884 │ 7.60%  │$12.2M│25.1│7.2%│  │
│  │  AHL    │ AHL (unmatch)│  —       │ 123,456 │ 0.80%  │ $1.2M│ —  │ — │  │
│  │  ...                                                               │     │
│  │                                                                    │     │
│  │  Snapshot: 2026-03-02 · Total holdings: 459 · Total AUM: $XX.XB  │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### API Endpoints

| Action | API Endpoint |
|--------|-------------|
| Load holdings | `GET /api/etf-holdings/{etf_symbol}?date=2026-03-02` |
| Available dates | `GET /api/etf-holdings/{etf_symbol}/dates` |
| Compare dates (future) | `GET /api/etf-holdings/{etf_symbol}/compare?date_from=X&date_to=Y` |

### Controls

- **ETF selector**: Dropdown listing all 14 ETFs. Format: `"PFF – iShares Preferred & Income Securities ETF"`.
  Default selection: PFF (largest by AUM, only one with live data currently).
- **Date selector**: Dropdown populated with available snapshot dates from the API. Default:
  most recent date. Disabled when no dates exist for the selected ETF.
- **Compare mode toggle** (future): Checkbox that reveals two date pickers.

### Holdings Table (Normal Mode)

| Column | Description | Notes |
|--------|-------------|-------|
| Symbol | Security ticker (clickable → `/security/{symbol}`) | For unmatched rows, shows raw ticker from fund provider (not clickable) |
| Company Name | Truncated to ~50 chars | For unmatched rows, shows raw name from fund provider |
| Sector | Sector badge | Empty for unmatched rows |
| Shares | Number of shares held, formatted with commas | From fund provider |
| Weight% | Percentage weight in the ETF | From fund provider |
| Market Value | USD market value of this position | From fund provider |
| Last Price | Current price from our price feed | Empty for unmatched rows |
| CY | Current yield | Empty for unmatched rows |

**Default sort**: Weight% descending (largest holdings first).
**Summary row**: Total holdings count and total market value.
**Delta 10D**: Removed for now; will be re-added once multiple snapshots accumulate.

### Unmatched Holdings

Holdings where `matched=false` are displayed with dimmed styling to indicate they are not in our
securities database. These are typically:
- Foreign-domiciled preferreds (Canadian trust certificates, etc.)
- Cash or cash-equivalent positions
- Securities issued after our last database refresh

Default behavior: unmatched rows are shown at the bottom of the table (after matched rows at the same weight level). A future filter to hide/show unmatched rows may be added.

### Holdings Table (Compare Mode) — Planned

When compare mode is active, the table shows the diff between two dates:

| Column | Description |
|--------|-------------|
| Symbol | Security ticker |
| Status | "Added" (green), "Removed" (red), or "Changed" (yellow) |
| Shares (From) | Shares on the earlier date |
| Shares (To) | Shares on the later date |
| Shares Delta | Difference (green if positive, red if negative) |
| Weight (From) | Weight% on earlier date |
| Weight (To) | Weight% on later date |

### Holdings Table (Compare Mode)

When compare mode is active, the table shows the diff between two dates:

| Column | Description |
|--------|-------------|
| Symbol | Security ticker |
| Status | "Added" (green), "Removed" (red), or "Changed" (yellow) |
| Shares (From) | Shares on the earlier date |
| Shares (To) | Shares on the later date |
| Shares Delta | Difference (green if positive, red if negative) |
| Weight (From) | Weight% on earlier date |
| Weight (To) | Weight% on later date |
| Weight Delta | Difference |

Added securities (not present on the earlier date) are grouped at the top with green background.
Removed securities are grouped next with red background.
Changed securities follow, sorted by absolute shares delta descending.

### Interactions

| Action | Behavior |
|--------|----------|
| Change ETF dropdown | Fetches new holdings for selected ETF |
| Change date dropdown | Fetches holdings for selected date |
| Toggle compare mode | Shows/hides date range pickers, switches table layout |
| Click symbol | Navigate to `/security/{symbol}` |
| Click column header | Sort by that column |

---

## 6. News

**Route**: `/news`
**Purpose**: Aggregated financial news for preferred stock parent companies, organized into publisher-based sections. All content comes from the FMP stock news feed filtered by the `site` field. Articles are fetched every 5 minutes and stored in the `news_articles` DB table. The API returns `related_securities` (preferred/ETD/convertible tickers from `securities` via `common_stock_symbol`) so each article shows associated tickers with PFD/ETD/CONV chips.

### Publisher Sections

Live data (confirmed from FMP feed) maps to 5 sections:

| Section | Publishers |
|---------|------------|
| **All News** | Everything — shown in a full-width card at the bottom of the overview |
| **SeekingAlpha** | `seekingalpha.com` — articles + conference transcripts |
| **Press Releases** | `businesswire.com`, `prnewswire.com`, `globenewswire.com` |
| **Market Analysis** | `zacks.com`, `fool.com`, `barrons.com`, `benzinga.com`, `feeds.benzinga.com`, `marketwatch.com`, `reuters.com`, `finance.yahoo.com` |
| **YouTube** | `youtube.com` — financial video content |

Unclassified publishers appear in All News only. **Overview** shows section cards in a grid (SeekingAlpha + Press Releases, then Market Analysis + YouTube, then All News). Clicking "View All" or a section pill opens a full-section view with pagination.

### Layout

**Overview (default):**
```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│  News    [Filter by symbol: ___]                                            │
│  [All News] [SeekingAlpha] [Press Releases] [Market Analysis] [YouTube]     │
│  [← Overview]                                                                │
│                                                                              │
│  ┌─── Publisher Sections ──────────────────────────────────────────────┐   │
│  │  SeekingAlpha              │  Press Releases                          │   │
│  │  (latest 10)               │  (latest 10)              [View All →]   │   │
│  └────────────────────────────┴────────────────────────────────────────┘   │
│  ┌─── Market Analysis ────────┐  ┌─── YouTube ─────────────────────────┐   │
│  │  (latest 10) [View All →]  │  │  (latest 10) [View All →]            │   │
│  └────────────────────────────┘  └──────────────────────────────────────┘   │
│  ┌─── All News (full width) ───────────────────────────────────────────┐   │
│  │  (latest 10)                                            [View All →] │   │
│  └─────────────────────────────────────────────────────────────────────┘   │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

**Full-section view (e.g. after "View All"):**
```
│  [← Back]  SeekingAlpha                                    N articles       │
│  ┌─── Article ───────────────────────────────────────────────────────┐     │
│  │  Arbor Realty Trust Declares Preferred Stock Dividends             │     │
│  │  globenewswire.com  •  11 days ago                         [Read →] │     │
│  │  [PFD ABRpD] [PFD ABRpE] [PFD ABRpF]                              │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│  [◄ Prev]  Page 1 of 13  [Next ►]                                          │
```

### Data Sources

| Action | API Endpoint |
|--------|-------------|
| Load section (overview or full) | `GET /api/news?page=1&limit=20` (or `limit=10` for cards) |
| Load by section | `GET /api/news?section=seekingalpha&page=1&limit=20` |
| Filter by symbol | `GET /api/news?symbol=ABR` (filters on `tagged_symbols`; common stock from FMP) |
| Combined | `GET /api/news?section=press_releases&symbol=JPM&page=1` |

### Query Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `page` | integer | `1` | Page number |
| `limit` | integer | `20` | Articles per page (max 100) |
| `section` | string | — | Section slug: `seekingalpha`, `press_releases`, `analysis`, `youtube`, `other`. Omit for All News. |
| `symbol` | string | — | Filter to articles whose `tagged_symbols` (common stock) contain this symbol |

### Filters

- **Symbol filter**: Text input, debounced ~350ms, auto-uppercased. Filters to articles tagged with that common stock symbol (or use a preferred symbol; backend resolves via DB).
- **Section pills**: Click to open full-section view; "← Overview" returns to the section grid.

### Article Cards

Each article row shows (no summary text):
- **Headline**: Clickable (opens source URL in new tab)
- **Publisher badge** (in full-section view when section is "All News"): e.g. `[SeekingAlpha]`, `[Press Release]`
- **Source + relative time**: e.g. `globenewswire.com · 11 days ago`
- **Ticker chips**: From `related_securities` — PFD (violet), ETD (amber), CONV (green), with symbol; click → `/security/{symbol}`. Expandable "+N more" when many tickers.
- **"Read →"** link: Opens source URL in new tab

### Pagination

Full-section view: Previous, Next, "X–Y of Z articles", page indicator. 20 articles per page.

---

## 7. Calendar

**Route**: `/calendar`
**Purpose**: Chronological timeline of upcoming dividend ex-dates and parent company earnings dates.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Tabs ──────────────────────────────────────────────────────────┐     │
│  │  [Dividend Calendar]  [Earnings Calendar]                         │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Month Header ──────────────────────────────────────────────────┐     │
│  │  March 2026                            201 ex-dividend events     │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│  (month navigation arrows added in step 25.3)                              │
│                                                                              │
│  ┌─── Day accordion row (collapsed) ────────────────────────────────┐     │
│  │  ▸  Friday, March 13      [Today]          54 securities   ▾     │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│  ┌─── Day accordion row (expanded) ─────────────────────────────────┐     │
│  │  ▾  Monday, March 16                       33 securities   ▴     │     │
│  │  ┌─ Symbol ─┬─ Amount ──┬─ CY ────┬─ Frequency ──────────────┐  │     │
│  │  │ ABRpD    │ $0.3984   │  9.13%  │ Quarterly                │  │     │
│  │  │ ABRpE    │ $0.3906   │  9.00%  │ Quarterly                │  │     │
│  │  │ ...      │           │         │                           │  │     │
│  │  └──────────┴───────────┴─────────┴──────────────────────────┘  │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Design rationale

Some months have 200+ ex-dividend events, with single days containing 30–54 securities.
A flat list or a 5-column week grid would produce extremely tall pages. The accordion
pattern solves this: the page is always compact (one row per active day), and users
expand only the day(s) they care about.

### Data Sources

| Tab | API Endpoint |
|-----|-------------|
| Dividend Calendar | `GET /api/calendar/dividends?year=2026&month=3` |
| Earnings Calendar | `GET /api/calendar/earnings/month?year=2026&month=3` |

### Dividend Calendar Tab

A collapsible accordion list — one row per day that has events.
Days with zero events are hidden entirely.
**Today and tomorrow auto-expand** on load; all other days start collapsed.

Each **accordion header** (always visible) shows:
- Full date with weekday (e.g. "Friday, March 13")
- Color badge for today / tomorrow
- Event count ("54 securities")
- Chevron toggle

When **expanded**, a dense table appears under the header with columns:

| Symbol | Amount | CY | Frequency |
|--------|--------|----|-----------|
| ABRpD  | $0.3984 | 9.13% | Quarterly |

**Symbol** is a link → `/security/{symbol}`.

**Color signals**:
- **Today**: amber left border + "Today" badge, amber-tinted header row.
- **Tomorrow**: lighter amber treatment + "Tomorrow" badge.
- **Past dates**: muted header (reduced opacity, gray border accent).
- **Future dates**: sky-blue left border accent, normal text.

**Month navigation**: Arrow buttons to go to previous/next month (step 25.3).
The current month and total event count are shown in the header row.

### Earnings Calendar Tab

Same accordion layout but for parent company earnings announcements (step 25.6). Data is fetched
daily from FMP's earnings calendar API and stored in `securities.next_report_date` /
`securities.next_eps_estimated` (step 25.7).

Each **accordion header** shows:
- Report date with weekday
- Number of issuers reporting that day

When **expanded**, each issuer card shows:
- **Common Stock Symbol** + **Company Name** (cleaned of preferred-stock suffixes) + **Sector badge**
- **GICS Industry** and preferred issue count (e.g., "3 preferred issues")
- **EPS Estimate** / **Last EPS** / **EPS Surprise** (color-coded green/red)
- **Preferred symbol badges**: clickable → `/security/{symbol}`

**Color signals** (same day-tier system as Dividend Calendar):
- Amber background — today or tomorrow
- Subtle amber tint — within 5 days
- Muted gray — past dates
- Default white/neutral — future dates beyond 5 days

---

## 8. Maps

**Route**: `/maps`
**Purpose**: D3.js treemap heatmap visualization of the parent companies (common stocks) whose preferred stocks and baby bonds are traded. Each tile represents a unique common stock, grouped by GICS Industry.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Controls ──────────────────────────────────────────────────────┐     │
│  │  Color by: [Change% ▾ | Avg Preferred CY]                        │     │
│  │  Size by:  [Market Cap ▾ | Preferred Issue Count]                 │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Treemap ───────────────────────────────────────────────────────┐     │
│  │  ┌────────────────────────┐┌──────────┐┌─────────────────┐       │     │
│  │  │   REIT - Mortgage      ││Banks -   ││ Utilities        │       │     │
│  │  │  ┌──────┐┌────┐┌────┐ ││Regional  ││ ┌─────┐┌──────┐ │       │     │
│  │  │  │ ABR  ││NLY ││AGNC│ ││┌───┐┌──┐ ││ │ NEE ││ DUK  │ │       │     │
│  │  │  │+1.2% ││-0.5││+0.3│ │││WFC││BAC│ ││ │-0.5%││+0.1% │ │       │     │
│  │  │  └──────┘└────┘└────┘ ││└───┘└──┘ ││ └─────┘└──────┘ │       │     │
│  │  └────────────────────────┘└──────────┘└─────────────────┘       │     │
│  │  ┌──────────┐┌──────────────────────────┐                        │     │
│  │  │Insurance ││  Real Estate (other)      │                        │     │
│  │  │ ...      ││  ...                      │                        │     │
│  │  └──────────┘└──────────────────────────┘                        │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Action | API Endpoint |
|--------|-------------|
| Load common stock map data | `GET /api/maps/common-stocks` (new endpoint) |

The treemap needs one tile per unique `common_stock_symbol`. The backend aggregates preferred
stock data per parent company. For each common stock, the API returns:
- `common_stock_symbol` (e.g., "ABR")
- `company_name` (e.g., "Arbor Realty Trust, Inc.")
- `gics_industry` (e.g., "REIT - Mortgage")
- `common_stock_price` and `common_stock_change_pct` (from FMP API)
- `market_cap` (common stock market cap from FMP API)
- `preferred_count` (number of preferred issues for this company)
- `avg_preferred_cy` (average CY across all its preferred issues)
- `avg_preferred_ytw` (average YTW across all its preferred issues)

### Treemap Configuration

| Setting | Value |
|---------|-------|
| Library | D3.js v7+ |
| Tiles | One tile per unique **common stock** (parent company), NOT per preferred issue |
| Grouping | By `gics_industry` (each GICS industry is a parent rectangle containing its common stocks) |
| Tile layout | D3's `treemapSquarify` for aesthetically pleasing rectangles |
| Tile gaps | 2px gap between tiles within a group, 4px gap between groups |
| Tile corners | 3px border-radius for a modern look |
| Animation | Smooth transition (500ms) when switching color/size modes |
| Min tile size | Tiles too small to display text show only the color. Tooltip still works on hover |

### Color Modes

| Mode | Gradient | Midpoint |
|------|----------|----------|
| **Change%** (default) | Deep red (-3%) → Neutral gray (0%) → Deep green (+3%) | 0% change. Uses the common stock's daily `change_pct` |
| **Avg Preferred CY** | Light blue (0%) → Deep blue (15%+) | Continuous, no midpoint. Uses the average CY across the company's preferred issues |

Companies with null values for the selected color metric are rendered in neutral gray.

### Size Modes

| Mode | Tile Area Proportional To |
|------|--------------------------|
| **Market Cap** (default) | Common stock `market_cap` (from FMP API) |
| **Preferred Issue Count** | Number of preferred stock / baby bond issues for this company |

Companies with null/zero size values get a minimum tile size so they remain visible.

### Tile Content

Each tile displays (space permitting):
- **Common stock symbol** (bold, e.g., "ABR")
- **Value** (change% or avg preferred CY depending on color mode)

Tiles too small for text show nothing but still respond to hover.

### Tooltip on Hover

A floating tooltip appears near the cursor showing:
- Common Stock Symbol
- Company Name (truncated)
- Common Stock Price + Change%
- Preferred Issue Count (e.g., "3 preferred issues")
- Avg Preferred CY
- Avg Preferred YTW
- GICS Industry

### Interactions

| Action | Behavior |
|--------|----------|
| Hover over tile | Show tooltip |
| Click tile | Navigate to `/stock/{common_stock_symbol}` (the common stock page, which lists all its preferreds) |
| Change color dropdown | Re-color all tiles with smooth transition |
| Change size dropdown | Re-layout the treemap with smooth transition |

### New Backend Requirements

- New endpoint `GET /api/maps/common-stocks` that:
  1. Groups all securities by `common_stock_symbol`
  2. For each unique common stock, aggregates preferred data (count, avg CY, avg YTW)
  3. Fetches common stock price and market cap from FMP API (can be cached)
  4. Returns the array sorted by GICS industry for treemap grouping

---

## 9. Groups

**Route**: `/groups`
**Purpose**: Aggregate statistics for all preferred stocks grouped by a chosen dimension.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Controls ──────────────────────────────────────────────────────┐     │
│  │  Group by: [Sector ▾]                                              │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Groups Table ──────────────────────────────────────────────────┐     │
│  │  Group       │ Count │ Avg CY │ Avg YTW │ Avg Price │ Market Cap  │     │
│  │──────────────│───────│────────│─────────│───────────│─────────────│     │
│  │  MORTGAGE    │  87   │ 8.92%  │ 9.15%   │ $21.40    │ $4.2B       │     │
│  │  BANKING     │ 142   │ 6.75%  │ 7.10%   │ $23.80    │ $12.6B      │     │
│  │  UTILITIES   │  65   │ 5.80%  │ 6.20%   │ $24.10    │ $8.3B       │     │
│  │  INSURANCE   │  48   │ 7.10%  │ 7.55%   │ $22.50    │ $3.1B       │     │
│  │  REAL ESTATE │  52   │ 7.40%  │ 7.80%   │ $22.00    │ $5.6B       │     │
│  │  ...                                                               │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Action | API Endpoint |
|--------|-------------|
| Load groups | `GET /api/groups?by=sector` |
| Change dimension | `GET /api/groups?by={dimension}` |

### Dimension Selector

Dropdown with the following grouping dimensions:

| Dimension | Groups By | Example Values |
|-----------|-----------|---------------|
| Sector | `sector` | MORTGAGE, BANKING, UTILITIES, INSURANCE, REAL ESTATE |
| GICS Industry | `gics_industry` | REIT - Mortgage, Banks - Regional, Electric Utilities, Insurance - Life |
| Security Type | `security_type` | Traditional Preferred Stock (PFD), Exchange-Traded Debt (ETD), Baby Bond |
| FI Type | `fi_type` | Fixed, Fixed-to-Float, Floating |
| Rate Type | `rate_type` | Fix, Float, Fix-Float, Fix-Reset, Special |
| Seniority | `seniority` | Senior, Senior Subordinated, Subordinated, Junior Subordinated |
| Exchange | `exchange` | XNYS (NYSE), XNAS (NASDAQ) |
| S&P Rating Bucket | Derived from `sp_rating` | Investment Grade, Speculative Grade, Not Rated |
| Benchmark Type | `benchmark_type` | SOFR3M, SOFR, T5Y, T10Y, PRIME, None (fixed-rate) |

### Groups Table

| Column | Description |
|--------|-------------|
| Group | The group value (e.g., "MORTGAGE") |
| Count | Number of securities in this group |
| Avg CY | Average current yield across the group |
| Avg YTW | Average yield to worst |
| Avg Last Price | Average last traded price |
| Avg Par Stripped% | Average par stripped percentage |
| Total Market Cap | Sum of market caps |

Default sort: Count descending (largest groups first).
All columns are sortable (click header to toggle asc/desc).

### Interactions

| Action | Behavior |
|--------|----------|
| Change dimension dropdown | Fetches new grouped data from API |
| Click column header | Sort the table by that column |
| Click a group row | Navigate to Screener with that filter: `/screener?{dimension}={value}` |

For example, clicking the "MORTGAGE" row when grouped by Sector navigates to
`/screener?sector=MORTGAGE`.

---

## 10. Yield Calculator

**Route**: `/yield-calculator`
**Purpose**: Interactive tool where users input security parameters and see all yield metrics calculated in real time, with a projected cash flow table.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Load from Symbol ─────────────────────────────────────────────┐      │
│  │  [🔍 Search by symbol... ▾]   [Load]                              │      │
│  └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│  ┌─── Input Form ─────────────┐  ┌─── Results ─────────────────────┐      │
│  │                             │  │                                  │      │
│  │  Purchase Price: [17.45  ]  │  │  CY:          9.13%             │      │
│  │  Par Value:      [25.00  ]  │  │  CY Stripped:  9.19%            │      │
│  │  Coupon Rate:    [6.375 %]  │  │  YTC Simple:   172.92%          │      │
│  │  Annual Amount:  [1.5938 ]  │  │  YTC XIRR:     317.30%          │      │
│  │  Frequency:      [Quarterly]│  │  YTM Simple:   —                │      │
│  │  Distribution Dates:        │  │  YTM XIRR:     —                │      │
│  │    [1/30, 4/30, 7/30, 10/30]│  │  YT30:         543.94%          │      │
│  │  Call Date:      [2026-06-02]│  │  YTW:          9.14%            │      │
│  │  Maturity Date:  [        ] │  │                                  │      │
│  │                             │  │  Accumulated Div: $0.1119       │      │
│  │  ── Floating Rate ────────  │  │  Last Stripped:    $17.3381      │      │
│  │  Benchmark:   [None      ▾] │  │  Par Stripped%:    69.35%        │      │
│  │  Spread:      [        %]   │  │                                  │      │
│  │  ARRC:        [        %]   │  │                                  │      │
│  │  Floor:       [        %]   │  │                                  │      │
│  │  Cap:         [        %]   │  │                                  │      │
│  │  Pro Rata:    [☐]           │  │                                  │      │
│  └─────────────────────────────┘  └──────────────────────────────────┘     │
│                                                                              │
│  ┌─── Projected Cash Flows ──────────────────────────────────────────┐     │
│  │  Date         │ Amount    │ Type        │ Running Total            │     │
│  │───────────────│───────────│─────────────│──────────────────────────│     │
│  │  Today        │ -$17.45   │ Purchase    │ -$17.45                  │     │
│  │  Apr 30, 2026 │ +$0.3984  │ Dividend    │ -$17.05                  │     │
│  │  Jun 02, 2026 │ +$25.00   │ Redemption  │ +$7.95                   │     │
│  │               │           │             │                          │     │
│  │  Total Cash Flows: +$7.9468   Net Return: +45.5%                  │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Action | API Endpoint |
|--------|-------------|
| Calculate yields | `POST /api/yield-calculator/calculate` |
| Symbol search | `GET /api/securities/search?q={query}` |
| Load security data | `GET /api/securities/{symbol}` |

### Load from Symbol

An autocomplete search input at the top of the page.
- Type at least 2 characters to see suggestions (from `GET /api/securities/search`).
- Selecting a security and clicking "Load" auto-fills all input fields with that security's data.
- If the page is reached via `/yield-calculator?symbol=ABRpD`, auto-load that security on mount.

### Input Form

| Field | Type | Default | Notes |
|-------|------|---------|-------|
| Purchase Price | Number | Empty | The price at which the user is buying/bought |
| Par Value | Number | `25.00` | Liquidation preference |
| Coupon Rate | Number (%) | Empty | Stated coupon rate |
| Annual Amount | Number ($) | Auto-computed | `par × coupon / 100`. Editable for override |
| Frequency | Dropdown | Quarterly | Options: Monthly (12), Quarterly (4), Semi-Annual (2), Annual (1) |
| Distribution Dates | Text | Empty | Format: `1/30, 4/30, 7/30 & 10/30` |
| Call Date | Date picker | Empty | Leave empty if not callable |
| Maturity Date | Date picker | Empty | Leave empty if perpetual |
| Benchmark | Dropdown | None | Options: None, SOFR3M, SOFR, T5Y, T10Y, PRIME |
| Spread | Number (%) | Empty | Only enabled when benchmark is not None |
| ARRC | Number (%) | Empty | Only enabled when benchmark is not None |
| Floor | Number (%) | Empty | Min rate |
| Cap | Number (%) | Empty | Max rate |
| Pro Rata | Checkbox | Unchecked | Actual/360 day count |

The floating rate fields section is visually collapsed/dimmed when Benchmark is "None".

### Results Panel

Updates live as the user changes inputs. Each keystroke triggers a debounced (500ms) API call
to `POST /api/yield-calculator/calculate` with the current form values. Results display on the
right side in a clean key-value layout.

Null results show `—` (em dash).

### Cash Flow Table

A table showing the complete projected cash flow series returned by the API:

| Column | Description |
|--------|-------------|
| Date | The date of each cash flow |
| Amount | Dollar amount (negative for purchase, positive for dividends/redemption) |
| Type | "Purchase", "Dividend", or "Redemption" |
| Running Total | Cumulative sum of all cash flows to this point |

The table also shows a summary row: total cash flows and net return percentage.

Purchase amount is colored red. Dividend and redemption amounts are colored green.

---

## 11. Portfolio

**Route**: `/portfolio`
**Purpose**: Per-user portfolio creation and tracking with P&L, yield income, and upcoming dividends.

**Authentication**: Required. Non-logged-in users see a prompt to log in or register.

### Layout (Portfolio List)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  My Portfolios                                      [+ Create Portfolio]    │
│                                                                              │
│  ┌─── Portfolio Card ────────────────────────────────────────────────┐     │
│  │  Income Portfolio                                                  │     │
│  │  12 holdings  │  Value: $54,320  │  Annual Income: $4,815         │     │
│  │  Unrealized P&L: +$3,320 (+6.5%)                                  │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Portfolio Card ────────────────────────────────────────────────┐     │
│  │  High Yield Picks                                                  │     │
│  │  5 holdings  │  Value: $12,800  │  Annual Income: $1,200          │     │
│  │  Unrealized P&L: -$400 (-3.0%)                                    │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Layout (Portfolio Detail)

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  [← Back to Portfolios]  Income Portfolio   [Edit ✏] [Delete 🗑] [CSV ↓]   │
│                                                                              │
│  ┌─── Summary ───────────────────────────────────────────────────────┐     │
│  │  Total Value: $54,320  │  Total Cost: $51,000  │  Avg CY: 8.86%  │     │
│  │  Unrealized P&L: +$3,320 (+6.5%)   │  Annual Income: $4,815      │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [+ Add Position]                                                           │
│                                                                              │
│  ┌─── Holdings Table ────────────────────────────────────────────────┐     │
│  │  Symbol │ Shares│ Cost/Share│ Price │ Value   │ P&L     │ P&L%   │     │
│  │─────────│───────│──────────│───────│─────────│─────────│────────│     │
│  │  ABRpD  │  200  │ $17.20   │$17.45 │$3,490   │ +$50    │ +1.5%  │     │
│  │  ABRpE  │  300  │ $17.50   │$17.35 │$5,205   │ -$45    │ -0.9%  │     │
│  │  ...                                                               │     │
│  │─────────│───────│──────────│───────│─────────│─────────│────────│     │
│  │  TOTAL  │       │          │       │$54,320  │+$3,320  │ +6.5%  │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  ┌─── Upcoming Dividends (Next 30 Days) ─────────────────────────────┐     │
│  │  Symbol │ Ex-Date      │ Amount/Share │ Shares │ Total Income      │     │
│  │  ABRpD  │ Apr 15, 2026 │ $0.3984      │ 200    │ $79.68           │     │
│  │  ABRpE  │ Apr 15, 2026 │ $0.3906      │ 300    │ $117.18          │     │
│  │                                                                    │     │
│  │  Total upcoming income: $196.86                                    │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Action | API Endpoint |
|--------|-------------|
| List portfolios | `GET /api/portfolios` |
| Portfolio detail | `GET /api/portfolios/{id}` |
| Create portfolio | `POST /api/portfolios` |
| Add position | `POST /api/portfolios/{id}/holdings` |
| Edit position | `PUT /api/portfolios/{id}/holdings/{holding_id}` |
| Remove position | `DELETE /api/portfolios/{id}/holdings/{holding_id}` |
| Delete portfolio | `DELETE /api/portfolios/{id}` |
| Export CSV | `GET /api/portfolios/{id}/export` |
| Symbol search | `GET /api/securities/search?q={query}` |

### Portfolio List View

Displayed when the user first visits `/portfolio`. Shows all portfolios as cards.

Each card shows:
- Portfolio name
- Holding count
- Total current value
- Annual income
- Unrealized P&L (dollar and percentage, green/red colored)

Clicking a card navigates to the portfolio detail view.

**"Create Portfolio"** button opens a modal with:
- Name (required, text input)
- Description (optional, text area)

### Portfolio Detail View

#### Summary Bar

A horizontal summary at the top showing key aggregated metrics:
- Total Value (sum of all holdings' current values)
- Total Cost (sum of all holdings' cost basis)
- Unrealized P&L (dollar + percentage, green/red)
- Weighted Average CY
- Total Annual Income

#### Holdings Table

| Column | Description |
|--------|-------------|
| Symbol | Clickable → `/security/{symbol}` |
| Shares | Number of shares |
| Cost/Share | Average cost basis per share |
| Current Price | Latest price |
| Current Value | `shares × current_price` |
| Unrealized P&L | `(current_price - cost_basis) × shares` (green/red) |
| P&L % | Percentage gain/loss (green/red) |
| Annual Income | `shares × current_annual_amount` |
| CY | Current yield |
| Actions | Edit (pencil icon), Remove (trash icon) |

A **totals row** at the bottom sums: Value, P&L, Annual Income.

#### Add Position

Clicking "+ Add Position" opens a form:
- **Symbol**: Autocomplete search input (from `GET /api/securities/search`)
- **Shares**: Number input
- **Cost Basis per Share**: Number input
- **Notes**: Optional text input

#### Edit Position

Clicking the edit icon opens a pre-filled form with shares, cost basis, and notes editable.

#### Remove Position

Clicking the trash icon shows a confirmation prompt. Confirming deletes the holding.

#### Delete Portfolio

Button in the header area. Shows a modal: "Are you sure you want to delete 'Income Portfolio'
and all its holdings? This cannot be undone." Confirm → deletes and returns to portfolio list.

#### CSV Export

Downloads a CSV file with columns: Symbol, Shares, Cost Basis/Share, Current Price,
Current Value, P&L, P&L%, Annual Income.

#### Upcoming Dividends

A section below the holdings table showing expected dividend payments in the next 30 days
for all held securities.

| Column | Description |
|--------|-------------|
| Symbol | Clickable |
| Ex-Date | Expected ex-dividend date |
| Amount/Share | Dividend per share |
| Shares | Number of shares held |
| Total Income | `amount × shares` |

Summary line: total expected income over the next 30 days.

---

## 12. SEC Filings

**Route**: `/sec-filings`
**Purpose**: Search and browse SEC EDGAR filings by symbol / issuer.

### Layout

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  [Header / Nav Bar]                                                         │
├──────────────────────────────────────────────────────────────────────────────┤
│                                                                              │
│  ┌─── Search ────────────────────────────────────────────────────────┐     │
│  │  [🔍 Search by symbol... ]                   Type: [All ▾]       │     │
│  └───────────────────────────────────────────────────────────────────┘     │
│                                                                              │
│  Arbor Realty Trust Inc (CIK: 1253986)                                     │
│                                                                              │
│  ┌─── Filings Table ────────────────────────────────────────────────┐      │
│  │  Type │ Filed       │ Description                    │ Action    │      │
│  │───────│─────────────│────────────────────────────────│───────────│      │
│  │  8-K  │ Feb 15 2026 │ Dividend declaration            │ [View →] │      │
│  │  10-K │ Mar 01 2025 │ Annual report                   │ [View →] │      │
│  │  8-K  │ Dec 10 2025 │ Other events                    │ [View →] │      │
│  │  ...                                                              │      │
│  └──────────────────────────────────────────────────────────────────┘      │
│                                                                              │
│  [Footer]                                                                    │
└──────────────────────────────────────────────────────────────────────────────┘
```

### Data Sources

| Action | API Endpoint |
|--------|-------------|
| Search filings | `GET /api/edgar/filings?symbol=ABRpD&limit=20` |
| Filter by type | `GET /api/edgar/filings?symbol=ABRpD&type=8-K` |

### Search

- Text input for preferred or common-stock symbol. The backend resolves preferred symbols to the
  issuer / parent-company symbol automatically.
- If the page is reached via `/sec-filings?symbol=ABRpD`, auto-search on page load.

### Filing Type Filter

Dropdown with options:
- All
- 8-K (Current Reports)
- 10-K (Annual Reports)
- 10-Q (Quarterly Reports)
- S-3 (Registration Statements)

### Filings Table

| Column | Description |
|--------|-------------|
| Type | Filing type (e.g., "8-K") |
| Filed | Date filed, formatted as `MMM DD, YYYY` |
| Description | Filing description/title |
| Action | "View" link that opens the SEC EDGAR URL in a new tab |

Results are sorted by filed date descending (most recent first).
The company name and CIK are displayed above the table as context.

---

## 13. Admin

**Route**: `/admin`
**Purpose**: Administrative panel for manual data entry, data quality monitoring, and operational controls (manual ETF fetch).

**Authentication**: Protected for authenticated admin accounts only. The `/admin` route is gated in the frontend, and all `/api/admin/*` requests require a valid bearer token for a user with `is_admin = true`.

### Sections

| Section | Status | Purpose |
|---------|--------|---------|
| **Load Security** | ✅ Live | Type-ahead search; loads a security's fields into the edit forms |
| **Security Field Corrections** | ✅ Live | Edit 20 fields + 3 booleans for any security; `PUT /api/admin/securities/{symbol}` |
| **Credit Ratings** | ✅ Live | Enter/update S&P, Moody's, Fitch ratings + outlook + date; `PUT /api/admin/credit-ratings/{symbol}` |
| **ETF Holdings Data** | ✅ Live | Status table for all scraper ETFs; manual fetch trigger |
| **News Fetch** | ✅ Live | "Run News Fetch" button runs `POST /api/admin/news/fetch` (same as scheduled job). Result panel shows symbols_queried, articles_fetched, new, updated, skipped, errors. Only one run at a time (409 if already running). |
| **News Publisher Audit** | ✅ Live | Table of all rows from `news_publisher_discoveries` (site, first_seen, last_seen, article_count, is_classified, example_headline); use to add unclassified sites to `news_classifier.py` |
| **Bulk CSV Upload** | ✅ Live | Upload a UTF-8 CSV of credit ratings for batch import; `POST /api/admin/credit-ratings/bulk` |
| **New Security Entry** | ✅ Live | Add a newly listed preferred stock and auto-load it into the edit forms; `POST /api/admin/securities` |
| **Data Quality Dashboard** | ✅ Live | Counts + symbol lists for missing prices, ratings, dividends, dates, and stale calculations; `GET /api/admin/data-quality` |

### ETF Holdings Data Section

Displays a live status table for every scraper-sourced ETF (PFF, PGX, PGF, VRP).

**Expected date logic**: Fund providers always publish the *previous* weekday's data. "Up to date" means `latest_date == expected_date` (yesterday's weekday), not today's date. If today is Monday, the expected date is the prior Friday.

| Column | Description |
|--------|-------------|
| ETF | Ticker symbol |
| Source | `ishares` / `invesco` |
| Latest Date | Most recent `snapshot_date` in DB |
| Rows | Row count for `expected_date` |
| Status | Green "Up to date" / Red "Missing YYYY-MM-DD" / Yellow pulsing "Running" |
| Action | "Fetch Now" button (per ETF) |

Buttons:
- **Refresh Status** — re-queries `GET /api/admin/etf-holdings/status`
- **Fetch All Now** — calls `POST /api/admin/etf-holdings/fetch` with no body
- **Fetch Now** (per row) — calls `POST /api/admin/etf-holdings/fetch` with `{ etf_symbols: ["PGX"] }`

Fetch requests are fire-and-forget (`asyncio.create_task`). The frontend polls status every 4 s while any ETF shows `is_running: true`.

### News Fetch Section

Manual trigger for the news fetch job (same as the scheduler’s every-5-min run). **Run News Fetch** button calls `POST /api/admin/news/fetch`; the request blocks until the job finishes. Result panel shows: symbols queried, articles fetched, new (inserted), updated, skipped, error count; if there are errors, a scrollable list of the first 10 messages. Button is disabled while a run is in progress; only one run at a time (API returns 409 if already running).

### News Publisher Audit Section

Displays all rows from `news_publisher_discoveries` (populated by the `scout_news_publishers` job 3×/day). Table columns: Site, First Seen, Last Seen, Articles (count), Classified (Yes/No badge), Example Headline. Use to identify unclassified publishers and add them to `PUBLISHER_SECTION_MAP` in `backend/services/news_classifier.py`. **Refresh** re-queries `GET /api/admin/news-publisher-audit`.

### Admin API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `GET /api/admin/securities/search?q=` | GET | Type-ahead security search |
| `GET /api/admin/securities/{symbol}` | GET | Load full security + credit ratings |
| `PUT /api/admin/securities/{symbol}` | PUT | Update security fields |
| `POST /api/admin/securities` | POST | Create a new security |
| `PUT /api/admin/credit-ratings/{symbol}` | PUT | Upsert credit ratings |
| `POST /api/admin/credit-ratings/bulk` | POST | Bulk import ratings from CSV upload |
| `GET /api/admin/data-quality` | GET | Data-completeness summary with counts + symbol samples |
| `GET /api/admin/etf-holdings/status` | GET | Per-ETF status: `is_current`, `expected_date`, `latest_date`, `row_count`, `is_running` |
| `POST /api/admin/etf-holdings/fetch` | POST | Trigger background fetch for `etf_symbols` (or all scraper ETFs if omitted) |
| `POST /api/admin/news/fetch` | POST | Run news fetch job once; returns symbols_queried, articles_fetched, articles_inserted, articles_updated, articles_skipped, errors, message. 409 if already running. |
| `GET /api/admin/news-publisher-audit` | GET | All rows from `news_publisher_discoveries` (entries + total) for publisher analysis |

---

## New Backend Requirements Summary

The following new backend work is required to support pages introduced in this spec. These
should be incorporated into the relevant milestones when they are reached.

### New Database Tables

| Table | Purpose | Milestone |
|-------|---------|-----------|
| `comments` | User comments on security detail pages | New (add to M29 or after) |
| `comment_votes` | Upvote/downvote tracking per user per comment | New (add to M29 or after) |

### New API Endpoints

| Endpoint | Method | Purpose | Milestone |
|----------|--------|---------|-----------|
| `GET /api/securities/{symbol}/comments` | GET | List comments for a security | New |
| `POST /api/securities/{symbol}/comments` | POST | Create a comment or reply | New |
| `POST /api/comments/{comment_id}/vote` | POST | Upvote or downvote a comment | New |
| `DELETE /api/comments/{comment_id}` | DELETE | Delete own comment or admin delete | New |
| `GET /api/stocks/{symbol}` | GET | Common stock data from FMP API (price, fundamentals, sparkline) | New |
| `GET /api/securities/breadth` | GET | Market breadth indicators (advance/decline, highs/lows, SMA20/200) | New (Home page) |
| `GET /api/economic-calendar` | GET | Upcoming macroeconomic events (FOMC, CPI, etc.) | New (Home page) |
| `GET /api/maps/common-stocks` | GET | Aggregated common stock data for the treemap (per parent company) | New (Maps page) |
| `GET /api/securities?common_stock={symbol}` | GET | Filter securities by parent company | Extend existing |

### New Query Parameters on Existing Endpoints

| Endpoint | New Param | Purpose |
|----------|-----------|---------|
| `GET /api/securities` | `common_stock` | Filter by parent company common stock symbol |

### New Calculated Metrics

| Metric | Purpose | Used By |
|--------|---------|---------|
| `sma_20` | 20-day simple moving average of closing price | Home page breadth indicator (Above/Below SMA20) |
| `sma_200` | 200-day simple moving average of closing price | Home page breadth indicator (Above/Below SMA200) |

---

## Page Summary Table

| # | Page | Route | Auth | Key Components |
|---|------|-------|------|---------------|
| 1 | Home | `/` | Public | PFF/SPY/TLT charts, 4 breadth bars, top movers (10 each), upcoming ex-div + earnings, economic calendar, benchmark rates, news (10) |
| 2 | Screener | `/screener` | Public | AG Grid, 5 presets, filters, save/load, 150+ columns |
| 3 | Security Detail | `/security/{symbol}` | Public (comments require auth) | Chart, stats, yields, dividends, ratings, ETFs, related, news, SEC filings, comments |
| 4 | Common Stock | `/stock/{symbol}` | Public | Chart, fundamentals, preferred issues list |
| 5 | ETF Holdings | `/etf-holdings` | Auth | ETF selector, date selector, holdings table, compare mode |
| 6 | News | `/news` | Public | Paginated news feed, symbol/category filters |
| 7 | Calendar | `/calendar` | Public | Dividend + Earnings tabs, list/timeline view |
| 8 | Maps | `/maps` | Public | D3 treemap of common stocks by GICS Industry, color/size toggles, click-through to /stock |
| 9 | Groups | `/groups` | Public | 8 dimensions (incl. GICS Industry), summary table, click-through to screener |
| 10 | Yield Calculator | `/yield-calculator` | Auth | Input form, live results, cash flow table, load from symbol |
| 11 | Portfolio | `/portfolio` | Auth | Portfolio CRUD, holdings table, P&L, upcoming dividends |
| 12 | SEC Filings | `/sec-filings` | Public | Search, filing type filter, results table with SEC links |
| 13 | Admin | `/admin` | Admin | Ratings entry, CSV upload, data correction, quality dashboard |
