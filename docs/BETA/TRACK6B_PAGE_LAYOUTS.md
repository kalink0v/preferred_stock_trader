# Track 6B: Page Layout Restructuring Execution Plan

> **Scope:** Restructure every page to use Track 6A design system components for visual consistency, proper information hierarchy, and appropriate data density.
> **Prerequisite:** Track 6A (Design System Foundation) must be complete. All imports come from `frontend/src/components/ui/`.
> **Out of scope:** Business logic, data fetching, API calls, state management, AG Grid internals, D3.js treemap rendering, PriceChart internals.

---

## Current State Summary

### Observed Layout Inconsistencies

| Page | Max Width | Padding | Card Style | Heading Style |
|------|-----------|---------|------------|---------------|
| Dashboard | `max-w-[1400px]` | `px-4 py-6` | Local `Card` with `bg-slate-800/60` | `text-xs uppercase tracking-widest text-slate-500` |
| Screener | None | `p-6` | N/A (AG Grid) | `text-2xl font-bold` |
| Security Detail | `max-w-7xl` | `px-4 py-6` | `bg-slate-900` | `text-sm font-semibold text-slate-300` |
| Common Stock | `max-w-7xl` | `px-4 py-6` | `bg-slate-900` | `text-sm font-semibold text-slate-300` |
| Maps | `max-w-7xl` | `px-4 py-6` | Hardcoded `bg-[#0d1117]` on wrapper | `text-3xl font-bold` |
| Login/Register | Centered `max-w-md` | `px-6 py-12` | `bg-white dark:bg-slate-900` | `text-3xl font-bold` |
| Calendar | `max-w-7xl` | `px-4 py-6` | `bg-slate-900/50` | Section-specific |
| Admin | Uses RequireAdmin | Various | Mixed `bg-slate-900`, `bg-slate-800/80` | Mixed |

**Key problems:**
- 3+ different max-width values across pages
- Local `Card` and `Skeleton` components in Dashboard that duplicate 6A primitives
- Hardcoded color values (Maps page `bg-[#0d1117]`)
- Inconsistent section heading patterns (uppercase vs normal, different sizes/colors)
- No shared page shell — each page defines its own padding, width, and structure
- Tables use inline Tailwind everywhere instead of a shared component
- Badge styles vary per page (impact badges, status badges, ticker badges)

---

## Layout Templates

Track 6B defines three standard page layouts. Every page is assigned to exactly one.

### Template A: Dashboard / Grid Layout
**Used by:** Home, News
- Content max-width: `var(--ds-content-wide)` (applied via `ds-page` utility)
- Standard page padding from design tokens
- Multi-column grid sections with consistent gap spacing
- Section headings use `SectionHeading` component

### Template B: Detail / Single-Column Layout
**Used by:** Security Detail, Common Stock, ETF Holdings, Calendar, Maps, Groups, SEC Filings
- Content max-width: `var(--ds-content-max)` (applied via `ds-page` utility)
- Standard page padding from design tokens
- Linear vertical flow with consistent section spacing (`space-y-6`)
- Full-width sections wrapped in `Card` components

### Template C: Tool / Form / Utility Layout
**Used by:** Screener, Yield Calculator, Portfolio, Admin, Login, Register, Profile
- Content max-width: varies — Screener uses full-width for AG Grid; form pages use narrower centered layout
- Screener: `ds-page` with no max-width constraint (grid needs full width)
- Forms (Login, Register): centered card, narrower max-width (`max-w-md`)
- Tool pages (Yield Calculator, Portfolio): `ds-page` standard width

---

## Phase 1: Layout Templates and Page Shell

### T6B.1.1 — Create PageShell layout wrapper component

- **Files to create:** `frontend/src/components/ui/PageShell.tsx`
- **Files to modify:** `frontend/src/components/ui/index.ts`
- **What to do:**
  - Create a `PageShell` component that accepts a `variant` prop: `"dashboard"`, `"detail"`, `"tool"`, `"form"`, `"full-width"`.
  - Each variant applies the appropriate max-width, horizontal padding, and vertical padding from design tokens:
    - `dashboard`: `max-w-[1400px] mx-auto px-[var(--ds-page-px)] py-[var(--ds-page-py)]`
    - `detail`: `max-w-7xl mx-auto px-[var(--ds-page-px)] py-[var(--ds-page-py)]`
    - `tool`: `max-w-7xl mx-auto px-[var(--ds-page-px)] py-[var(--ds-page-py)]`
    - `form`: `flex min-h-[calc(100vh-8rem)] items-center justify-center px-6 py-12`
    - `full-width`: `px-[var(--ds-page-px)] py-[var(--ds-page-py)]` (no max-width, for Screener)
  - Accept `className` prop for per-page overrides.
  - Accept `children` prop.
  - Export from `index.ts`.
- **Verification:**
  - TypeScript compiles (`npm --prefix frontend run build`).
  - Component is exported from `frontend/src/components/ui/index.ts`.
- **Dependencies:** T6A.2.4 (spacing tokens), T6A.2.5 (utility classes), T6A.3.1 (component folder).

### T6B.1.2 — Create PageHeader component for consistent page titles

- **Files to create:** `frontend/src/components/ui/PageHeader.tsx`
- **Files to modify:** `frontend/src/components/ui/index.ts`
- **What to do:**
  - Create a `PageHeader` component with:
    - Required `title` prop (string)
    - Optional `subtitle` prop (string)
    - Optional `actions` slot (ReactNode, rendered right-aligned)
  - Title renders using the `h1` typography token (e.g., `text-2xl font-bold text-[var(--ds-text-primary)]`).
  - Subtitle renders with muted text token.
  - Consistent bottom margin: `mb-6`.
  - Export from `index.ts`.
- **Verification:**
  - TypeScript compiles.
  - Component is exported.
- **Dependencies:** T6A.2.3 (typography tokens), T6A.3.1.

### T6B.1.3 — Verify root layout compatibility with page shells

- **Files to modify:** None (read-only verification step).
- **What to do:**
  - Confirm that `frontend/src/app/layout.tsx` wraps children in a `flex-1` container (it already does: `<div className="flex-1">`).
  - Confirm Header uses `max-w-7xl` (it does).
  - Confirm Footer uses `max-w-7xl` (it does).
  - No changes needed to root layout — the PageShell component handles per-page width constraints inside the flex-1 container.
- **Verification:**
  - Read `layout.tsx` and confirm the structure is compatible.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6B.1.1.

---

## Phase 2: Dashboard and Detail Pages

### T6B.2.1 — Dashboard: Replace page wrapper with PageShell

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Import `PageShell` from `@/components/ui`.
  - Replace the `<main className="px-4 py-6 space-y-6 max-w-[1400px] mx-auto">` wrapper with `<PageShell variant="dashboard"><div className="space-y-6">...</div></PageShell>`.
  - Keep the `space-y-6` gap between sections.
- **Verification:**
  - Page renders with the same visual layout.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6B.1.1.

### T6B.2.2 — Dashboard: Replace local Card with design system Card

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Import `Card` from `@/components/ui` (the 6A design system Card).
  - Delete the local `Card` function component (lines ~444-466).
  - Update all `<Card title="..." footer={...}>` usages to use the imported Card. The 6A Card supports `header` and `footer` slots — adapt the prop names as needed.
  - Ensure the imported Card's visual appearance (border, background, radius) matches the design system tokens, not the old ad-hoc `bg-slate-800/60`.
- **Verification:**
  - All 9 card instances on the Dashboard render correctly (3 movers, 2 events, 2 market context, 2 news).
  - No visual regressions in dark/light theme.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2 (Card component), T6B.2.1.

### T6B.2.3 — Dashboard: Replace local Skeleton with design system Skeleton

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Import `Skeleton` from `@/components/ui`.
  - Delete the local `Skeleton` function (lines ~432-440).
  - Update all `<Skeleton rows={N} />` calls to use the imported Skeleton component. If the 6A Skeleton API differs (e.g., uses preset variants like `card`, `table-row`, `stat`), adapt the calls accordingly. If the 6A Skeleton supports a `count` or `rows` prop, use that.
- **Verification:**
  - Loading states display properly for all dashboard sections.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.10 (Skeleton component), T6B.2.2.

### T6B.2.4 — Dashboard: Apply SectionHeading to all row headers

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Import `SectionHeading` from `@/components/ui`.
  - Replace the 6 inline `<h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-3">` headings with `<SectionHeading title="..." />`.
  - Current headings:
    1. "Benchmark Charts · 3-Month OHLC"
    2. "Market Breadth · DB Preferred Universe" (inside breadth card — keep inside card if SectionHeading supports in-card usage, otherwise move above card)
    3. "Top Movers · DB Preferred Universe"
    4. "Upcoming Events · DB Preferred Universe"
    5. "Market Context"
    6. "News"
  - Ensure consistent heading treatment using the SectionHeading component's typography tokens.
- **Verification:**
  - All section headings render with consistent styling.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.6 (SectionHeading component), T6B.2.3.

### T6B.2.5 — Dashboard: Apply Badge component to impact badges

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Import `Badge` from `@/components/ui`.
  - In the Market-Moving Alerts widget and Latest News section, replace inline impact badge styling with Badge component usage:
    - `impact_level === "high"` → `<Badge variant="error">` or `<Badge variant="danger">`
    - `impact_level === "medium"` → `<Badge variant="warning">`
  - Replace inline ticker tag badges (`bg-slate-700 text-sky-400`, `bg-violet-900/50 text-violet-300`) with Badge variants:
    - Symbol badges → `<Badge variant="ticker">`
    - Affected ticker badges → `<Badge variant="ticker">`
  - Keep the `ImpactBadge` popover component intact (it has complex click-to-reveal behavior) but update its pill styling classes to use Badge-compatible tokens.
- **Verification:**
  - Impact badges render with design-system-consistent colors.
  - Ticker chips are visually consistent.
  - Popover still works on click.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.4 (Badge component), T6B.2.4.

### T6B.2.6 — Dashboard: Apply StatDisplay to BenchmarkCard price/change

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Import `StatDisplay` from `@/components/ui`.
  - In the `BenchmarkCard` component, replace the inline price+change display with `StatDisplay`:
    - Price as the primary value
    - Change% as the delta indicator with trend color
  - In the Benchmark Rates table, consider using `StatDisplay` for rate + change values if the component supports compact table-cell usage.
  - Keep the `CandlestickChart` SVG component as-is (it's custom rendering, not a design system concern).
- **Verification:**
  - Benchmark card prices and change percentages render with consistent typography.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.5 (StatDisplay component), T6B.2.5.

### T6B.2.7 — Dashboard: Apply design system Table to widget tables

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Import `Table` (or its structural wrappers: `TableRoot`, `TableHeader`, `TableBody`, `TableRow`, `TableCell`) from `@/components/ui`.
  - Replace the 7 inline `<table className="w-full text-xs">` instances with design system Table components:
    1. Top Gainers table
    2. Top Losers table
    3. Unusual Volume table
    4. Nearest Ex-Dividend table
    5. Nearest Earnings table
    6. Economic Calendar table
    7. Benchmark Rates table
  - Use the `compact` density option since dashboard tables are small widget tables.
  - Preserve all existing data formatting, color logic, and Link navigation.
- **Verification:**
  - All 7 tables render with consistent header/row/hover styling from the design system.
  - Click navigation (symbols, common stocks) still works.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.7 (Table component), T6B.2.6.

### T6B.2.8 — Security Detail: Replace page wrapper with PageShell

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Import `PageShell` from `@/components/ui`.
  - Replace `<main className="mx-auto max-w-7xl px-4 py-6">` with `<PageShell variant="detail">`.
  - Keep all inner content structure unchanged.
- **Verification:**
  - Page renders with the same layout.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6B.1.1.

### T6B.2.9 — Security Detail: Replace section cards with design system Card

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Import `Card` from `@/components/ui`.
  - Replace the 8 ad-hoc card wrappers with `Card` component:
    1. Hero section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6`) — this is a special card; use `Card variant="elevated"` or keep as custom hero if Card doesn't fit (the hero has unique content density).
    2. Key Stats card (`rounded-xl border border-slate-700 bg-slate-900 px-5 py-4`)
    3. Yield Breakdown card (`rounded-xl border border-slate-700 bg-slate-900 px-5 py-4`)
    4. Dividends section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6`)
    5. Floating Rate section (`rounded-xl border border-blue-900/50 bg-blue-950/20 px-6 py-5 mb-6`) — keep accent border for floater visual distinction
    6. Credit Ratings section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6`)
    7. ETF Exposure section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6`)
    8. Related Securities section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6`)
    9. News section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5`)
    10. SEC Filings section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5`)
    11. Comments section (`rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6`)
  - Use the Card's header slot for section titles where applicable.
  - Preserve the `mb-6` spacing between sections (this should now come from the parent `space-y-6`).
- **Verification:**
  - All sections render with consistent card appearance.
  - Content within each card is unchanged.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2 (Card component), T6B.2.8.

### T6B.2.10 — Security Detail: Apply SectionHeading to all sections

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Import `SectionHeading` from `@/components/ui`.
  - Replace inline section heading `<h2>` elements in each section with `SectionHeading`:
    - "Key Stats"
    - "Yield Breakdown" (with legend slot on the right)
    - "Dividends"
    - "Floating Rate" (with rate_type badge on the right)
    - "Credit Ratings"
    - "ETF Exposure" (with count on the right)
    - "Related Securities" (with "View common stock →" action link)
    - "News" (with filter toggle + "View All →" link)
    - "SEC Filings" (with "View All SEC Filings →" link)
    - "Comments" (with sort buttons)
  - Use the `action` slot of `SectionHeading` for right-side content (links, badges, toggles).
- **Verification:**
  - All section headings render consistently.
  - Action links/buttons still functional.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.6 (SectionHeading), T6B.2.9.

### T6B.2.11 — Security Detail: Apply design system Badge to all badges

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Import `Badge` from `@/components/ui`.
  - Replace inline badge styles in the Hero section:
    - SUSPENDED badge → `<Badge variant="error">`
    - Cumulative badge → `<Badge variant="success">`
    - Non-Cum badge → `<Badge variant="warning">`
    - Sector badge → `<Badge variant="default">`
    - Security type badge → `<Badge variant="info">`
    - Exchange badge → `<Badge variant="default">`
    - FI type badge → `<Badge variant="category">`
    - Rate type badge → `<Badge variant="category">`
  - Replace inline filing impact badges with `<Badge variant="error">` / `<Badge variant="warning">`.
  - Replace ticker tag badges in news/filings sections with `<Badge variant="ticker">`.
- **Verification:**
  - All badges render with design-system-consistent styling.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.4 (Badge component), T6B.2.10.

### T6B.2.12 — Security Detail: Apply StatDisplay to Key Stats and hero stats bar

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Import `StatDisplay` from `@/components/ui`.
  - In the hero section "Quick stats bar" (Par, Coupon, CY, YTW, Call Date, Frequency), replace the inline label+value pairs with `StatDisplay` components.
  - In the `KeyStatsCard`, replace the `StatRow` inline component with `StatDisplay` (or keep `StatRow` if StatDisplay doesn't handle key-value list layout well — in that case, at least ensure StatRow uses design token colors).
  - In the `YieldBreakdownCard`, the rows have special active/ytw highlighting that may not fit StatDisplay. Apply design token colors to the existing layout.
- **Verification:**
  - Stats render with consistent label/value typography from design tokens.
  - Active CY and YTW highlighting still visible.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.5 (StatDisplay), T6B.2.11.

### T6B.2.13 — Security Detail: Apply design system Table to data tables

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Import Table components from `@/components/ui`.
  - Replace inline table markup in:
    1. Dividend history table
    2. ETF Exposure table
    3. Related Securities table
  - Use `compact` density for these tables.
  - Preserve all column formatting, color logic, and click handlers.
- **Verification:**
  - All 3 tables render with design system consistent styling.
  - Row clicks and link navigation still work.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.7 (Table), T6B.2.12.

### T6B.2.14 — Security Detail: Normalize section spacing

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Remove all per-section `mb-6` classes from individual card/section wrappers.
  - Wrap the entire content area (after loading/error checks) in a single `<div className="space-y-6">` to provide consistent vertical rhythm.
  - The grid sections (Key Stats + Yield Breakdown, News + SEC Filings) already use `gap-6` — ensure this matches.
- **Verification:**
  - Vertical spacing between all sections is uniform.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6B.2.13.

### T6B.2.15 — Common Stock: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/stock/[symbol]/page.tsx`
- **What to do:**
  - Import `PageShell`, `Card`, `SectionHeading`, `Badge`, `StatDisplay`, Table components from `@/components/ui`.
  - Replace the page wrapper with `<PageShell variant="detail">`.
  - Replace the hero section card wrapper with `Card`.
  - Replace section headings with `SectionHeading`.
  - Replace the fundamentals grid stat items with `StatDisplay`.
  - Replace the preferred issues table with design system `Table`.
  - Replace inline badge styles (sector, exchange, industry badges) with `Badge`.
  - Wrap content in `<div className="space-y-6">` for consistent section spacing.
- **Verification:**
  - Page renders correctly with all data intact.
  - Links to `/security/{symbol}` from preferred issues table still work.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.7 (all DS components), T6B.1.1.

---

## Phase 3: Data Pages

### T6B.3.1 — Screener: Apply PageShell and standardize toolbar

- **Files to modify:** `frontend/src/app/screener/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Button`, `Badge` from `@/components/ui`.
  - Replace `<main className="p-6">` with `<PageShell variant="full-width">`.
  - Replace `<h1 className="mb-6 text-2xl font-bold">Screener</h1>` with `<PageHeader title="Screener" />`.
  - Replace the group prefilter banner's inline styles with Card + Badge components:
    - The filter info box (`rounded-lg border border-sky-800 bg-sky-950/30`) → use a Card variant or a styled div with design tokens.
    - Prefilter labels (`rounded border border-sky-700 bg-sky-900/40`) → use `Badge variant="info"`.
  - Replace toolbar buttons (Preset dropdown, Save Screener, Load Saved, Columns) with `Button variant="secondary"`.
  - Replace the search input styling with design system Input (if reasonable), or at minimum ensure it uses design token border/background colors.
  - Do NOT touch the AG Grid configuration, theme, column defs, or data handling.
  - Replace pagination buttons with `Button variant="ghost"`.
- **Verification:**
  - Toolbar renders with consistent button styling.
  - All dropdowns (preset, load, column panel) still open and function.
  - Search debounce still works.
  - Pagination still works.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.3 (Button), T6A.3.4 (Badge), T6A.3.8 (Input), T6B.1.1, T6B.1.2.

### T6B.3.2 — ETF Holdings: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/etf-holdings/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `SectionHeading`, `Select`, `Button`, `Badge`, Table components from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="detail">` (the RequireAuth wrapper stays as the outermost).
  - Add `<PageHeader title="ETF Holdings" subtitle="Daily snapshots from fund providers" />`.
  - Replace the ETF selector dropdown with design system `Select`.
  - Replace the date picker dropdown with design system `Select`.
  - Replace the holdings table with design system `Table`.
  - Replace the comparison mode summary badges and delta indicators with `Badge`.
  - Replace action buttons (comparison toggle, etc.) with `Button`.
- **Verification:**
  - ETF selection, date selection, and comparison mode all still work.
  - Holdings data displays correctly.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.8 (DS components), T6B.1.1, T6B.1.2.

### T6B.3.3 — Calendar: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/calendar/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `Badge`, `Button`, Table components from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="detail">`.
  - Add `<PageHeader title="Calendar" />`.
  - Replace the tab bar (Dividend Calendar / Earnings Calendar) buttons with `Button` variants:
    - Active tab: `Button variant="primary" size="sm"`
    - Inactive tab: `Button variant="ghost" size="sm"`
  - Replace month navigation buttons (prev/next month) with `Button variant="ghost"`.
  - Replace accordion day headers with consistent styling using design tokens (use `SectionHeading` or a styled heading with the day date).
  - Replace dividend event rows with design system Table rows.
  - Replace earnings event rows similarly.
  - Replace the CY values with design-token-consistent coloring.
  - Replace symbol links' styling to be consistent with other pages.
- **Verification:**
  - Tab switching between Dividend and Earnings still works.
  - Month navigation still works.
  - All links to `/security/{symbol}` and `/stock/{symbol}` still work.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.7 (DS components), T6B.1.1, T6B.1.2.

### T6B.3.4 — Maps: Remove hardcoded colors and apply PageShell

- **Files to modify:** `frontend/src/app/maps/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card` from `@/components/ui`.
  - Remove the hardcoded `bg-[#0d1117]` and `text-slate-100` from the page wrapper `<div>`. These colors should come from the design token system via the root layout.
  - Replace `<div className="min-h-screen bg-[#0d1117] text-slate-100"><main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">` with `<PageShell variant="detail">`.
  - Replace the description card (`rounded-xl border border-slate-700 bg-slate-900 px-5 py-5`) with design system `Card`.
  - Replace the heading (`text-3xl font-bold`) with `<PageHeader title="Maps" subtitle="..." />`.
  - The `CommonStockTreemap` component (D3.js) is imported — do NOT modify it. Only ensure its container Card uses design system styling.
- **Verification:**
  - Page no longer has hardcoded background color.
  - Page respects dark/light theme toggle.
  - D3.js treemap still renders and is interactive.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2 (Card), T6B.1.1, T6B.1.2.

### T6B.3.5 — Groups: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/groups/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `Select`, Table components from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="detail">`.
  - Add `<PageHeader title="Groups" subtitle="Aggregate statistics by dimension" />`.
  - Replace the dimension dropdown with design system `Select`.
  - Replace the stats table with design system `Table`.
  - Replace sort indicator styling with design-token-consistent colors.
  - Replace the "View in Screener →" links' styling with consistent link colors from design tokens.
- **Verification:**
  - Dimension switching still works.
  - Table sorting still works.
  - Links to screener with group pre-filters still work.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2, T6A.3.7, T6A.3.8 (Select), T6B.1.1, T6B.1.2.

---

## Phase 4: Tool and Form Pages

### T6B.4.1 — Yield Calculator: Apply PageShell and design system form elements

- **Files to modify:** `frontend/src/app/yield-calculator/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `FormField`, `Input`, `Select`, `Button`, `StatDisplay`, Table components from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="tool">`.
  - Add `<PageHeader title="Yield Calculator" />`.
  - Replace the "Load from Symbol" search section with design system form elements:
    - Search input → `Input` with search icon
    - Load button → `Button variant="primary"`
  - Replace all input fields in the calculator form with `FormField` + `Input` or `Select`:
    - Last Price, Par, Coupon, Annual Amount, Frequency, etc.
    - Date inputs (Call Date, Maturity Date, Next Ex-Date)
    - Select dropdowns (FI Type, Rate Type, Benchmark Type, Day Count)
  - Wrap the results section in `Card`.
  - Replace the yield result values with `StatDisplay` components.
  - Replace the cash flow table with design system `Table`.
  - Replace the Calculate button with `Button variant="primary"`.
  - Replace the Reset/Clear button with `Button variant="secondary"`.
- **Verification:**
  - All form inputs accept values correctly.
  - Load-from-symbol functionality still works.
  - Calculate produces results.
  - Cash flow table renders correctly.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.8 (all DS components), T6B.1.1, T6B.1.2.

### T6B.4.2 — Portfolio: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/portfolio/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `Button`, `Badge`, `StatDisplay`, `EmptyState`, `FormField`, `Input`, `Select`, `Textarea`, Table components from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="tool">` (inside RequireAuth).
  - Add `<PageHeader title="Portfolio" />`.
  - Replace the "no portfolios" empty state with `EmptyState` component.
  - Replace portfolio summary cards with `Card` + `StatDisplay` for P&L metrics.
  - Replace the portfolio list/detail layout with `Card`-wrapped sections.
  - Replace the Add Portfolio / Add Position forms with `FormField` + `Input` / `Select` / `Textarea`.
  - Replace action buttons (Create, Delete, Export CSV, Add Position) with `Button` variants.
  - Replace the holdings table with design system `Table`.
  - Replace the upcoming dividends table with design system `Table`.
  - Replace P&L gain/loss indicators with `Badge` or design-token-consistent colors.
- **Verification:**
  - CRUD operations (create/edit/delete portfolio, add/remove position) all work.
  - CSV export still works.
  - P&L calculations display correctly.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.10 (all DS components), T6B.1.1, T6B.1.2.

### T6B.4.3 — SEC Filings: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/sec-filings/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `Input`, `Select`, `Button`, `Badge`, Table components from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="detail">`.
  - Add `<PageHeader title="SEC Filings" />`.
  - Replace the search form (symbol input + form type select + search button) with design system form elements:
    - Symbol input → `Input`
    - Filing type dropdown → `Select`
    - Search button → `Button variant="primary"`
  - Replace the results table with design system `Table`.
  - Replace impact badges (high/medium) with `Badge` component:
    - High impact → `<Badge variant="error">`
    - Medium impact → `<Badge variant="warning">`
  - Replace filing type badges (`8-K`, `10-K`, etc.) with `<Badge variant="info">`.
  - Keep the `ImpactBadge` tooltip component but update its styling to use design tokens.
  - Replace ticker link badges with `<Badge variant="ticker">`.
- **Verification:**
  - Search form submits correctly.
  - Filing results display with impact classification.
  - Impact badge tooltips still work.
  - Links to EDGAR and `/security/{symbol}` still work.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.8 (DS components), T6B.1.1, T6B.1.2.

### T6B.4.4 — News: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/news/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `Badge`, `Button`, `EmptyState` from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="dashboard">`.
  - Add `<PageHeader title="News" />`.
  - Replace section cards (SeekingAlpha, Press Releases, Analysis, YouTube, All News) with design system `Card`.
  - Replace the section tab/filter buttons with `Button` variants.
  - Replace the market-moving toggle button with `Button` (styled for active/inactive states).
  - Replace article cards' inline badge styling:
    - Impact badges → `Badge` (keep popover behavior)
    - Source badges → `Badge variant="default"`
    - Section badges → `Badge` with appropriate variant
    - Ticker chips → `Badge variant="ticker"`
  - Replace the "No articles" state with `EmptyState`.
  - Replace pagination buttons with `Button variant="ghost"`.
- **Verification:**
  - Section filtering still works.
  - Market-moving toggle still works.
  - Pagination still works.
  - All links to articles and securities still work.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.9 (DS components), T6B.1.1, T6B.1.2.

---

## Phase 5: Utility Pages

**Button color (for agents):** All `<Button variant="primary">` buttons use **Tailwind blue**: `bg-blue-600` / `hover:bg-blue-500` (same as Login "Log In" and Register "Create Account"). This is defined in `frontend/src/components/ui/Button.tsx`; do not use `--ds-text-accent` for primary button fills. See `docs/BETA/TRACK6A_COMPONENT_REFERENCE.md` and `docs/BETA/TRACK6A_COLOR_MAPPING.md`.

### T6B.5.1 — Admin: Apply basic design system components

- **Files to modify:** `frontend/src/app/admin/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `SectionHeading`, `Button`, `Input`, `Select`, `Textarea`, Table components, `Badge` from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="tool">` (inside RequireAdmin).
  - Add `<PageHeader title="Admin Panel" />`.
  - Replace the admin tab bar buttons with `Button` variants (active vs inactive).
  - For each admin section (the admin page has many sections across tabs), apply:
    - Section wrappers → `Card`
    - Section titles → `SectionHeading`
    - Action/trigger buttons (Run Fetch, Classify, etc.) → `Button variant="primary"` or `Button variant="secondary"`
    - Input fields → `Input`
    - Dropdowns → `Select`
    - Text areas → `Textarea`
    - Result tables → design system `Table`
    - Status badges → `Badge`
  - Do NOT change any admin functionality, data handling, or API calls.
  - Keep changes pragmatic — the admin page is internal-facing. Focus on Card wrapping for sections, Button consistency for triggers, and basic Table styling. Do not over-polish.
- **Verification:**
  - All admin tabs still render and switch correctly.
  - All trigger buttons still fire API calls.
  - All forms still submit correctly.
  - Result panels still display data.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.8 (DS components), T6B.1.1, T6B.1.2.

### T6B.5.2 — Login page: Apply PageShell and design system form elements

- **Files to modify:** `frontend/src/app/login/page.tsx`
- **What to do:**
  - Import `PageShell`, `Card`, `FormField`, `Input`, `Button` from `@/components/ui`.
  - Replace `<main className="flex min-h-screen items-center justify-center px-6 py-12">` with `<PageShell variant="form">`.
  - Replace the outer `<div className="w-full max-w-md rounded-2xl border ...">` with `<Card className="w-full max-w-md">`.
  - Replace the heading with design-token-consistent typography (keep as inline `<h1>` but use `var(--ds-text-primary)` for color).
  - Replace email and password inputs with `FormField` + `Input`:
    - `<FormField label="Email"><Input type="email" ... /></FormField>`
    - `<FormField label="Password"><Input type="password" ... /></FormField>`
  - Replace the error display with a styled div using design token error colors.
  - Replace the submit button with `<Button variant="primary" className="w-full">Log In</Button>`.
  - Preserve all auth logic (signIn, callbackUrl, etc.).
- **Verification:**
  - Login form renders centered on the page.
  - Form submission works (test with valid/invalid credentials).
  - Error message displays correctly.
  - Redirect after login works.
  - Looks correct in both dark and light themes.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2 (Card), T6A.3.3 (Button), T6A.3.8 (FormField, Input), T6B.1.1.

### T6B.5.3 — Register page: Apply PageShell and design system form elements

- **Files to modify:** `frontend/src/app/register/page.tsx`
- **What to do:**
  - Import `PageShell`, `Card`, `FormField`, `Input`, `Button` from `@/components/ui`.
  - Apply the same pattern as T6B.5.2:
    - `<PageShell variant="form">` wrapper.
    - `<Card className="w-full max-w-md">` for the form container.
    - `FormField` + `Input` for Email, Display Name, Password, Confirm Password fields.
    - Password hint text styled with design token muted text color.
    - `<Button variant="primary" className="w-full">Create Account</Button>`.
    - Error display with design token error colors.
  - Preserve all validation logic (password strength, confirm match).
- **Verification:**
  - Register form renders centered.
  - Password validation still works.
  - Account creation flow works.
  - Looks correct in both dark and light themes.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.8 (DS components), T6B.1.1.

### T6B.5.4 — Profile page: Apply PageShell and design system components

- **Files to modify:** `frontend/src/app/profile/page.tsx`
- **What to do:**
  - Import `PageShell`, `PageHeader`, `Card`, `Button`, `FormField`, `Input`, `Badge`, `SectionHeading` from `@/components/ui`.
  - Replace page wrapper with `<PageShell variant="tool">` (inside RequireAuth).
  - Add `<PageHeader title="Profile" />`.
  - Replace tab buttons (Account, Billing, Notifications, Plan) with `Button` variants (active/inactive).
  - For each tab panel:
    - **Account tab**: Replace form fields with `FormField` + `Input`. Replace save button with `Button variant="primary"`.
    - **Billing tab**: Replace placeholder buttons with `Button`. Replace tier badges with `Badge`.
    - **Notifications tab**: Replace section headings with `SectionHeading`. Replace toggle switches' styling with design-token-consistent colors. Replace category impact badges with `Badge`.
    - **Plan tab**: Replace tier comparison with `Card` components. Replace tier badges with `Badge`.
  - Replace the Toast component's styling with design-token-consistent success/error colors.
- **Verification:**
  - All tabs switch correctly.
  - Account form saves correctly.
  - Notification toggles work.
  - Looks correct in both dark and light themes.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.3.2-3.8 (DS components), T6B.1.1, T6B.1.2.

---

## Phase 6: Cross-Cutting Cleanup

### T6B.6.1 — Remove duplicate local components from Dashboard ✅

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - Verify that no local `Card`, `Skeleton`, or `StatRow` component definitions remain in the Dashboard after Phases 2 applied design system equivalents.
  - If any local component was kept as a fallback during Phase 2, remove it now and ensure the design system import is used instead.
  - Clean up unused imports.
- **Verification:**
  - No local component definitions duplicate 6A primitives.
  - `npm --prefix frontend run build` passes.
  - `npm --prefix frontend run lint` passes.
- **Dependencies:** T6B.2.1 through T6B.2.7.
- **Done:** Verified 2026-03-16. Dashboard uses only design system `Card`, `Skeleton`, `StatDisplay`, `Table` from `@/components/ui`; no local Card/Skeleton/StatRow definitions; no unused imports in `page.tsx`. Build and lint pass.

### T6B.6.2 — Verify all pages use design token colors (no hardcoded hex/slate) ✅

- **Files to modify:** Any pages where hardcoded colors remain after Phase 2-5 changes.
- **What to do:**
  - Run the token audit script from T6A.1.1 (`npm --prefix frontend run audit:design-tokens`) on all modified page files.
  - Identify any remaining hardcoded color classes that should use semantic tokens:
    - `bg-slate-900` → should use card surface token
    - `border-slate-700` → should use border token
    - `text-slate-500` → should use muted text token
    - `text-emerald-400` → should use financial gain token
    - `text-red-400` → should use financial loss token
    - `bg-[#0d1117]` → must be eliminated (Maps page, already addressed in T6B.3.4)
  - Update remaining ad-hoc color classes to use design token utilities where the mapping is clear and safe.
  - Do NOT change colors that are contextually specific and intentional (e.g., custom impact badge background gradients can remain if they follow the design system's status color tokens).
- **Verification:**
  - Token audit script shows reduced ad-hoc color usage.
  - All pages render correctly in both dark and light themes.
  - `npm --prefix frontend run build` passes.
- **Dependencies:** T6A.1.1 (audit script), T6B.2.1 through T6B.5.4.
- **Done:** 2026-03-16. Dashboard (`page.tsx`), Security Detail (`security/[symbol]/page.tsx`), and Common Stock (`stock/[symbol]/page.tsx`) updated to use design tokens for: financial gain/loss/neutral (`--ds-financial-*`), text primary/secondary/muted (`--ds-text-*`), borders and card backgrounds where clear. Impact/alert-specific styling (e.g. Market-Moving Alerts, impact badges) left as-is per task. Build passes.

### T6B.6.3 — Final build and lint verification ✅

- **Files to modify:** None (verification only).
- **What to do:**
  - Run `npm --prefix frontend run lint` and fix any lint errors introduced by Track 6B changes.
  - Run `npm --prefix frontend run build` and confirm zero errors.
  - Visually check 3 key pages in both dark and light themes:
    1. Dashboard (Home)
    2. Security Detail (any symbol)
    3. Login page
  - Confirm no functional regressions (data loads, links work, forms submit).
- **Verification:**
  - `npm --prefix frontend run lint` returns zero errors.
  - `npm --prefix frontend run build` returns zero errors.
  - Visual spot-check confirms consistent styling.
- **Dependencies:** T6B.6.2.
- **Done:** 2026-03-16. Lint: 0 errors (13 existing warnings in other files, none from Track 6B). Build: success. Visual spot-check and functional regression check remain for you to run in the browser (Dashboard, Security Detail, Login in dark + light).

---

## Verification Matrix

Run after each phase completion:

1. `npm --prefix frontend run lint` — zero errors
2. `npm --prefix frontend run build` — zero errors
3. Visual check in dark theme (default)
4. Visual check in light theme (toggle)
5. Spot-check data loading on modified pages
6. Spot-check navigation links on modified pages

---

## Dependency Graph

```
T6A (complete) ──┬── T6B.1.1 (PageShell) ──┬── T6B.2.1 (Dashboard shell)
                  │                          ├── T6B.2.8 (Security Detail shell)
                  │                          ├── T6B.2.15 (Common Stock)
                  │                          ├── T6B.3.1-3.5 (Data pages)
                  │                          ├── T6B.4.1-4.4 (Tool/form pages)
                  │                          └── T6B.5.1-5.4 (Utility pages)
                  │
                  ├── T6B.1.2 (PageHeader) ──── (used by most pages)
                  │
                  └── T6B.1.3 (Layout verify) ── (gate for all pages)

Within each page, steps are sequential:
  Shell → Card → SectionHeading → Badge → StatDisplay → Table → Spacing cleanup
```

---

## Risk Mitigation

| Risk | Mitigation |
|------|------------|
| 6A Card API doesn't match page needs | The Card component has `header`/`footer` slots. If the slot API doesn't fit a specific page's card usage, use `Card` as a visual container and put custom content inside. |
| Design system Table doesn't support all column formatting | Keep inline `valueFormatter` and `cellClass` logic. The DS Table provides structure/styling; data formatting stays in page code. |
| AG Grid visual mismatch with DS | Only the toolbar/pagination chrome is changed. AG Grid's internal theme (`ag-theme-quartz`) is untouched. |
| Large admin page changes introduce bugs | Admin page gets basic DS treatment only (Card, Button, SectionHeading). No deep restructuring. |
| Light theme regressions | Every step's verification includes "check in both themes." The design tokens from T6A define both `:root` and `.dark` variants. |

---

## Completion Criteria for Track 6B

Track 6B is complete when ALL of the following are true:

1. **PageShell used on every page** — all 16 pages use the `PageShell` wrapper with an appropriate variant.
2. **No local Card/Skeleton duplicates** — Dashboard and other pages import from `@/components/ui/` only.
3. **Consistent section headings** — all pages use `SectionHeading` for section titles.
4. **Design system components adopted** — Card, Button, Badge, Table, FormField, Input, Select, StatDisplay, EmptyState are used where applicable across all pages.
5. **No hardcoded hex colors** — the `bg-[#0d1117]` on Maps page and similar hardcoded values are eliminated.
6. **Consistent spacing** — all pages use token-derived padding and section gaps.
7. **Both themes work** — every page renders correctly in dark (default) and light mode.
8. **Zero lint errors** — `npm --prefix frontend run lint` passes.
9. **Zero build errors** — `npm --prefix frontend run build` passes.
10. **No functional regressions** — all data fetching, navigation, forms, and interactions work identically to pre-6B state.
