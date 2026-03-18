# Track 6D: Error States & Loading — Execution Plan

> **Scope:** Comprehensive error handling and loading state coverage for all 16 pages of the Preferred Stock Trader webapp.
>
> **Prerequisites (must be complete before execution):**
> - Track 6A: Design System Foundation — `EmptyState` and `Skeleton` components available in `frontend/src/components/ui/`
> - Track 6B: Page Layout Restructuring — `PageShell`, `PageHeader` applied to all pages
> - Track 6C: Navigation — header/footer stable, no pending layout changes
>
> **Out of scope:** Business logic, data-fetching logic, API endpoints, state management patterns. Only the visual layer around existing fetch patterns changes.

---

## Current State Assessment

### What Already Exists (do not duplicate)

| File | What's present |
|------|---------------|
| `frontend/src/components/ErrorBoundary.tsx` | Class component with `componentDidCatch`, Sentry dynamic import, "Try Again" reset button. Already wired into `layout.tsx`. |
| `frontend/src/app/error.tsx` | Next.js App Router client error page with Sentry `captureException` and "Try Again" button. Functional but uses raw hardcoded Tailwind instead of DS tokens. |
| `frontend/src/app/not-found.tsx` | 404 page with "Go Home" link. Functional but uses raw Tailwind, no "Go to Screener" link. |
| `frontend/src/lib/apiClient.ts` | `buildApiError` parses `detail` from JSON or text body. Exposes raw backend detail string to callers. No status-code→friendly-message mapping. |
| `frontend/src/app/page.tsx` (Dashboard) | Per-widget `loading` state using `Skeleton.TableRow` via a local `TableRowsSkeleton` helper. No per-widget error state — failures silently show "Data unavailable". |
| `frontend/src/app/screener/page.tsx` | Full-page `"Loading..."` text while initial data loads; full-page `"Error: {error}"` div on failure. No skeleton. |
| `frontend/src/app/security/[symbol]/page.tsx` | Per-section `loading` + `error` state with inline animate-pulse divs and raw error strings. No Retry buttons in most sections. |
| `frontend/src/app/stock/[symbol]/page.tsx` | Local `SkeletonBlock` helper, no global Skeleton. No Retry on error. |
| `frontend/src/app/news/page.tsx` | Per-section `ArticleSkeleton` + basic error text + `EmptyState`. No Retry buttons. |
| `frontend/src/app/etf-holdings/page.tsx` | `"Loading holdings…"` text + raw error string + Retry button. No skeleton. |
| `frontend/src/app/sec-filings/page.tsx` | Inline animate-pulse rows + raw error string, no Retry. Missing empty-state for no results. |
| `frontend/src/app/calendar/page.tsx` | Loading passed as prop to child, raw error card. No skeleton, no Retry. |
| `frontend/src/app/maps/page.tsx` | Delegates entirely to `CommonStockTreemap` component (which has its own loading/error). |
| `frontend/src/app/groups/page.tsx` | Inline animate-pulse rows + raw error string. No Retry, no empty-state. |
| `frontend/src/app/yield-calculator/page.tsx` | Per-action loading via Button `loading` prop + inline error divs. No initial skeleton. |
| `frontend/src/app/portfolio/page.tsx` | `"Loading portfolios..."` text + `EmptyState` for empty list. Error shown in a card. No skeleton. |
| `frontend/src/app/admin/page.tsx` | Ad-hoc loading/error per section. Inconsistent. |
| `frontend/src/app/login/page.tsx` | Inline form error. Already adequate. |
| `frontend/src/app/register/page.tsx` | Inline form error. Already adequate. |
| `frontend/src/app/profile/page.tsx` | Full-page `"Loading profile…"` text + full-page error text. No skeleton. |

### Gaps to Close

1. **`global-error.tsx`** — does not exist. Must be created.
2. **`error.tsx` and `not-found.tsx`** — exist but use raw Tailwind; should be upgraded to use DS tokens and Button/Card components. `not-found.tsx` missing Screener link.
3. **`ErrorBoundary`** — already solid. Needs minor polish: use DS `Button` component for "Try Again" instead of raw button classes.
4. **`apiClient.ts`** — exposes raw backend `detail` to UI. Must add status-code→friendly-message mapping layer.
5. **Loading states** — Screener, profile, ETF Holdings, groups, calendar, SEC Filings use text or bare animate-pulse instead of DS `Skeleton` component.
6. **Error states** — Most sections show raw error strings; need user-friendly messages and Retry buttons.
7. **Empty states** — Groups has plain text fallback; SEC Filings has no empty state; screener has no empty state.

---

## Phase 1: Global Error Infrastructure

### T6D.1.1 — Upgrade `ErrorBoundary` to use DS `Button` component

- **Files to modify:** `frontend/src/components/ErrorBoundary.tsx`
- **What to do:**
  - Import `Button` from `@/components/ui`.
  - Replace the raw `<button>` element (with hardcoded `bg-blue-600` classes) with `<Button variant="primary" size="md">Try Again</Button>`.
  - Replace raw `border-slate-700 bg-slate-900/80` div with `Card` from `@/components/ui` using `variant="elevated"`.
  - Add a secondary `<Link href="/">Go Home</Link>` anchor below the Try Again button, styled as a ghost link (`text-sm text-[var(--ds-text-secondary)] underline`).
  - Keep Sentry dynamic import logic exactly as-is — do not change error reporting behavior.
  - Keep `"use client"` directive.
- **Verification:**
  - Wrap any page temporarily with a throw and confirm the fallback UI renders with DS Card/Button styling in dark and light themes.
  - Remove the test throw after verification.
- **Dependencies:** T6A.3.2 (Card), T6A.3.3 (Button).

### T6D.1.2 — Upgrade `error.tsx` to use DS components and tokens

- **Files to modify:** `frontend/src/app/error.tsx`
- **What to do:**
  - Import `Button`, `Card` from `@/components/ui`.
  - Import `Link` from `next/link`.
  - Replace the raw centered div with a `Card variant="elevated"` centered in a `min-h-[60vh]` flex container.
  - Replace raw `<button>` with `<Button variant="primary" size="md" onClick={reset}>Try Again</Button>`.
  - Add a secondary `<Link href="/">Go Home</Link>` link below the button.
  - Keep `"use client"` directive.
  - Keep `useEffect` with `Sentry.captureException` call exactly as-is.
  - Add a visible error code hint if `error.digest` is present: `<p className="mt-2 text-xs text-[var(--ds-text-muted)]">Error ID: {error.digest}</p>`.
- **Verification:**
  - Navigate to any page and manually trigger the error boundary by temporarily throwing in a page component. Confirm DS Card+Button styling appears.
  - Confirm the "Go Home" link navigates to `/`.
- **Dependencies:** T6A.3.2, T6A.3.3, T6D.1.1.

### T6D.1.3 — Upgrade `not-found.tsx` to use DS components and add Screener link

- **Files to modify:** `frontend/src/app/not-found.tsx`
- **What to do:**
  - Import `Button`, `Card` from `@/components/ui`.
  - Import `Link` from `next/link`.
  - Replace the raw centered div with a `Card variant="elevated"` centered layout.
  - Keep the `404` large heading (`text-5xl font-bold`) and "Page not found" subheading.
  - Replace the raw anchor with two `Button` / `Link` elements in a flex row:
    - `<Link href="/"><Button variant="primary" size="md">Go Home</Button></Link>`
    - `<Link href="/screener"><Button variant="secondary" size="md">Open Screener</Button></Link>`
  - Add subtitle: `"The page you're looking for doesn't exist. Try searching for a security instead."`
- **Verification:**
  - Navigate to `/nonexistent-route` and confirm the 404 page renders with both buttons visible and correct DS styling in dark and light themes.
- **Dependencies:** T6A.3.2, T6A.3.3.

### T6D.1.4 — Create `global-error.tsx`

- **Files to create:** `frontend/src/app/global-error.tsx`
- **What to do:**
  - Create a `"use client"` component that receives `{ error, reset }` props — same signature as `error.tsx`.
  - This file catches errors in the root layout itself. It must include its own `<html>` and `<body>` tags (Next.js App Router requirement — the layout is not rendered).
  - Include a `<meta name="viewport">` and basic inline styles for dark background (`style={{ background: '#0d1117', color: '#f1f5f9', fontFamily: 'system-ui, sans-serif' }}`).
  - Display: full-screen centered div with "Something went wrong" heading, brief message, and a "Try Again" button that calls `reset()`.
  - Include a "Return to Home" anchor (`<a href="/">Return to Home</a>`) with inline style for blue color.
  - Do NOT import DS components here (Tailwind/CSS may not load since layout is broken).
  - Add a `useEffect` that calls `console.error(error)` for debugging.
  - Sentry: import `@sentry/nextjs` dynamically inside a `useEffect`, call `captureException(error)`.
- **Verification:**
  - This is rarely triggered. Verify the file TypeScript-compiles without errors via `npm --prefix frontend run build`.
  - Confirm the file signature matches Next.js 16 App Router `global-error.tsx` conventions (client component, `html`+`body` wrapper, `error`+`reset` props).
- **Dependencies:** None (standalone).

---

## Phase 2: API Error Message Sanitization

### T6D.2.1 — Add user-friendly error message mapper to `apiClient.ts`

- **Files to modify:** `frontend/src/lib/apiClient.ts`
- **What to do:**
  - Add a private function `mapStatusToFriendlyMessage(status: number): string` with these mappings:
    - 401 → `"Please log in to continue."`
    - 403 → `"You don't have permission to access this."`
    - 404 → `"The requested data was not found."`
    - 429 → `"Too many requests. Please wait a moment and try again."`
    - 500 → `"Something went wrong on our end. Please try again."`
    - 502 → `"The server is temporarily unavailable. Please try again."`
    - 503 → `"The service is temporarily unavailable."`
    - default → `"An unexpected error occurred. Please try again."`
  - Modify `buildApiError` to:
    1. Always call `console.error` with the full raw error detail (status code + raw `detail` field) for debugging.
    2. Return a new `Error` using `mapStatusToFriendlyMessage(response.status)` as the message — NOT the raw backend detail.
    3. Attach the raw detail to the error as a non-enumerable property for Sentry: `Object.defineProperty(err, 'rawDetail', { value: rawDetail, enumerable: false })`.
  - **Do not change** the function signatures or any exports — callers pass the caught error's `.message` to UI state, so this change alone sanitizes all UI error messages transparently.
- **Verification:**
  - Stop the backend. Reload the Screener page. The error displayed in the UI should read `"Something went wrong on our end. Please try again."` rather than a raw HTTP status/detail string.
  - Check browser console: the raw backend detail should still appear in `console.error`.
  - All existing TS types remain valid — run `npm --prefix frontend run build`.
- **Dependencies:** None (standalone improvement).

---

## Phase 3: Loading Skeleton Compositions

*These are page-specific skeleton components that compose T6A `Skeleton` primitives (`Skeleton.Card`, `Skeleton.TableRow`, `Skeleton.Stat`). They live in a single file to keep them co-located and easy to reference.*

### T6D.3.1 — Create `ScreenerSkeleton` in screener page

- **Files to modify:** `frontend/src/app/screener/page.tsx`
- **What to do:**
  - Import `Skeleton` from `@/components/ui`.
  - Add a local `ScreenerSkeleton` function component above the main page component:
    - A header row with two `Skeleton.Stat` blocks (representing filter bar area), width roughly matching the real controls area.
    - Below that, a `Skeleton.TableRow` × 12 in a card-like container (`border rounded-lg overflow-hidden`), each row with 6 columns.
  - In the main component, replace the current early-return loading state:
    ```tsx
    if (loading && securities.length === 0)
      return <PageShell variant="full-width"><div className="p-6 text-slate-300">Loading...</div></PageShell>;
    ```
    with:
    ```tsx
    if (loading && securities.length === 0)
      return <PageShell variant="full-width"><ScreenerSkeleton /></PageShell>;
    ```
  - Do not change the `loading && securities.length > 0` path (that's a refetch, existing behavior is fine).
- **Verification:**
  - Simulate slow network (Chrome DevTools → Network → Slow 3G). Reload `/screener`. Confirm skeleton rows appear briefly before data loads.
- **Dependencies:** T6A.3.10 (Skeleton).

### T6D.3.2 — Create `ProfileSkeleton` in profile page

- **Files to modify:** `frontend/src/app/profile/page.tsx`
- **What to do:**
  - Import `Skeleton`, `Card`, `PageShell` from `@/components/ui`.
  - Add a local `ProfileSkeleton` function component:
    - A `PageShell variant="tool"` wrapper.
    - A `PageHeader` skeleton: one `Skeleton.Stat` block for the title area.
    - Below, tab navigation placeholder: a row of 4 `Skeleton.Stat` blocks (representing tab pills).
    - Below, a `Card` with `Skeleton.Card` (representing the active tab content area, approximately 300px tall).
  - Replace the current loading state:
    ```tsx
    if (loadingProfile) {
      return (
        <div className="flex justify-center py-20">
          <p className="text-sm text-[var(--ds-text-muted)]">Loading profile…</p>
        </div>
      );
    }
    ```
    with:
    ```tsx
    if (loadingProfile) return <ProfileSkeleton />;
    ```
- **Verification:**
  - Simulate slow network and load `/profile`. Confirm skeleton renders matching the approximate tab+content shape.
- **Dependencies:** T6A.3.10.

### T6D.3.3 — Create `ETFHoldingsSkeleton` in ETF Holdings page

- **Files to modify:** `frontend/src/app/etf-holdings/page.tsx`
- **What to do:**
  - Import `Skeleton` from `@/components/ui`.
  - Add a local `ETFHoldingsSkeleton` function component:
    - A `Skeleton.TableRow` × 10 with 5 columns each, inside a Card container.
  - Replace the current loading indicator inside the Card:
    ```tsx
    {loading && (
      <div className="p-8 text-center text-slate-500 dark:text-slate-400">
        Loading holdings…
      </div>
    )}
    ```
    with:
    ```tsx
    {loading && <ETFHoldingsSkeleton />}
    ```
  - The ETF/date selector controls above must remain visible and interactive while data loads — do NOT wrap them in the loading condition.
- **Verification:**
  - Select an ETF. Confirm the holdings card shows skeleton rows while fetching.
- **Dependencies:** T6A.3.10.

### T6D.3.4 — Create `GroupsSkeleton` in Groups page

- **Files to modify:** `frontend/src/app/groups/page.tsx`
- **What to do:**
  - Import `Skeleton` from `@/components/ui`.
  - Add a local `GroupsSkeleton` function component: `Skeleton.TableRow` × 8 with 6 columns each, in a Card.
  - Replace the current loading block:
    ```tsx
    {loading && (
      <Card className="p-6">
        <div className="animate-pulse space-y-3">
          {Array.from({ length: 8 }).map((_, idx) => (
            <div key={idx} className="h-10 rounded bg-[var(--ds-bg-card-elevated)]" />
          ))}
        </div>
      </Card>
    )}
    ```
    with:
    ```tsx
    {loading && <GroupsSkeleton />}
    ```
  - The dimension dropdown above must remain visible and interactive during loading.
- **Verification:**
  - Switch group dimensions. Confirm skeleton replaces stale data briefly during fetch.
- **Dependencies:** T6A.3.10.

### T6D.3.5 — Create `CalendarSkeleton` in Calendar page

- **Files to modify:** `frontend/src/app/calendar/page.tsx`
- **What to do:**
  - Import `Skeleton` from `@/components/ui`.
  - Add a local `CalendarSkeleton` function component: 5 `Skeleton.Card` blocks stacked vertically (each ~80px tall, representing day accordion rows), inside a Card wrapper.
  - The Calendar page has two tabs (Dividends / Earnings) each with their own loading state. Add `CalendarSkeleton` for both tabs' loading render path, replacing any inline animate-pulse or "loading" text that may exist in child components.
  - Review the child component that receives `loading` as prop (around lines 415–465 of `calendar/page.tsx`). Add a `{loading && <CalendarSkeleton />}` branch in the section that currently shows nothing or a spinner while `dividendsLoading` / `earningsLoading` is true.
  - Month navigation controls (prev/next arrows, month label) must remain visible during loading — they are already guarded by `disabled={loading}` which is correct.
- **Verification:**
  - Navigate to `/calendar`. Click the next-month arrow. Confirm skeleton briefly replaces previous data while the new month loads.
- **Dependencies:** T6A.3.10.

### T6D.3.6 — Create `SecFilingsSkeleton` in SEC Filings page

- **Files to modify:** `frontend/src/app/sec-filings/page.tsx`
- **What to do:**
  - Import `Skeleton` from `@/components/ui`.
  - Add a local `SecFilingsSkeleton` function component: `Skeleton.TableRow` × 6 with 4 columns each, in a Card container.
  - Replace the current loading block:
    ```tsx
    {loading && (
      <Card className="px-6 py-5">
        <div className="animate-pulse space-y-3">
          {Array.from({ length: 6 }).map((_, idx) => (
            <div key={idx} className="h-12 rounded bg-[var(--ds-bg-card-elevated)]" />
          ))}
        </div>
      </Card>
    )}
    ```
    with:
    ```tsx
    {loading && <SecFilingsSkeleton />}
    ```
- **Verification:**
  - Enter a valid symbol and submit the SEC Filings search. Confirm the skeleton rows appear before results load.
- **Dependencies:** T6A.3.10.

---

## Phase 4: Error State Improvements

### T6D.4.1 — Create shared `InlineError` helper component

- **Files to create:** `frontend/src/components/ui/InlineError.tsx`
- **Files to modify:** `frontend/src/components/ui/index.ts`
- **What to do:**
  - Create a small functional component `InlineError` with these props:
    ```ts
    type InlineErrorProps = {
      message: string;
      onRetry?: () => void;
      className?: string;
    };
    ```
  - Render: a `Card` with `border-[var(--ds-status-error)] bg-red-950/20` styling containing:
    - An error icon (`⚠`) and the `message` text in `text-sm text-[var(--ds-status-error)]`.
    - If `onRetry` is provided: a `<Button variant="secondary" size="sm" onClick={onRetry}>Retry</Button>` to the right of the message.
  - Export from `frontend/src/components/ui/index.ts`.
  - This component is used across all pages in Phase 4 and 5 steps — creating it once prevents duplication.
- **Verification:**
  - Run `npm --prefix frontend run build`. Confirm `InlineError` is exported from the ui index.
- **Dependencies:** T6A.3.2 (Card), T6A.3.3 (Button).

### T6D.4.2 — Apply `InlineError` to Screener error state

- **Files to modify:** `frontend/src/app/screener/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - Replace:
    ```tsx
    if (error)
      return <PageShell variant="full-width"><div className="p-6 text-red-400">Error: {error}</div></PageShell>;
    ```
    with a non-early-return inline error that keeps controls visible. Move the error condition into the JSX body below the filter controls:
    ```tsx
    {error && <InlineError message={error} onRetry={() => fetchData()} />}
    ```
  - `fetchData` should be the existing data fetch function (already defined in the component; wrap in a callback if needed).
  - Ensure the filter controls, preset buttons, and search input remain rendered when `error` is set.
- **Verification:**
  - Stop backend. Load `/screener`. Confirm the filter/search controls are visible above an inline error card with a "Retry" button. Click Retry after restarting backend — data loads.
- **Dependencies:** T6D.2.1, T6D.3.1, T6D.4.1.

### T6D.4.3 — Apply `InlineError` + Retry to Security Detail page

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - Find each section that has an inline error string: dividend history section (around line 535), ETF ownership section (around line 737), news section (around line 1137), filings section (around line 1187).
  - For each section, replace raw `<p className="text-sm text-[var(--ds-status-error)]">Failed to load...: {error}</p>` with:
    ```tsx
    <InlineError message={error} onRetry={() => { /* re-call the section's fetch function */ }} />
    ```
  - Each section already has its own `useEffect` fetch. Extract the fetch logic into a named `const fetchXxx = useCallback(...)` so it can be called both in `useEffect` and in the `onRetry` handler.
  - The main page-level security fetch (hero/price data) already silently shows "Data unavailable" on error — add a top-level `InlineError` for this section too.
  - Do not change the structure of other sections that load successfully.
- **Verification:**
  - Stop backend, navigate to `/security/USB-PA`. Confirm the hero section shows an inline error with Retry button, while the rest of the page structure remains visible. Restart backend, click Retry — data loads.
- **Dependencies:** T6D.4.1.

### T6D.4.4 — Apply `InlineError` + Retry to Common Stock page

- **Files to modify:** `frontend/src/app/stock/[symbol]/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - Find each section that currently uses ad-hoc error display (around line 215 where `error` state is set). Replace with `<InlineError message={error} onRetry={fetchData} />`.
  - For the `FundamentalsGrid` component, if the parent load fails, show `InlineError` in place of the grid.
  - The preferred issues list section: if that fetch fails, show `InlineError` in that section only — the hero/chart above should stay visible.
- **Verification:**
  - Stop backend, load `/stock/USB`. Confirm each failing section shows an inline error with Retry, and other loaded sections remain visible.
- **Dependencies:** T6D.4.1.

### T6D.4.5 — Apply Retry to ETF Holdings error state

- **Files to modify:** `frontend/src/app/etf-holdings/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - The page already has a Retry button but renders the raw error string. Replace:
    ```tsx
    {error && (
      <div className="p-6 text-red-600 dark:text-red-400">
        {error}
        <Button ... onClick={() => fetchHoldings(selectedEtf)} ...>Retry</Button>
      </div>
    )}
    ```
    with:
    ```tsx
    {error && <InlineError message={error} onRetry={() => fetchHoldings(selectedEtf)} />}
    ```
  - This ensures the error message text is already sanitized (after T6D.2.1) and the layout matches other pages.
- **Verification:**
  - Stop backend. Select an ETF. Confirm the error card uses DS styling and Retry button reloads data.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.6 — Apply `InlineError` + Retry to Groups page

- **Files to modify:** `frontend/src/app/groups/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - Replace:
    ```tsx
    {!loading && error && (
      <Card className="border-[var(--ds-status-error)] bg-red-950/30 p-6">
        <p className="text-sm text-[var(--ds-status-error)]">Failed to load groups: {error}</p>
      </Card>
    )}
    ```
    with:
    ```tsx
    {!loading && error && (
      <InlineError message={error} onRetry={fetchGroups} />
    )}
    ```
  - Extract the existing fetch logic into a named `fetchGroups` function (if not already named) so it can be called from `onRetry`.
- **Verification:**
  - Stop backend, load `/groups`. Confirm inline error with Retry. Click Retry after restart — data loads.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.7 — Apply `InlineError` + Retry to Calendar error states

- **Files to modify:** `frontend/src/app/calendar/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - Find the two error cards (dividends error around line 697, earnings error around line 733):
    ```tsx
    <Card className="border-[var(--ds-status-error)] bg-red-950/20 px-4 py-3">
      <p className="text-sm text-[var(--ds-status-error)]">Failed to load dividend calendar.</p>
    </Card>
    ```
  - Replace both with `<InlineError message={error} onRetry={fetchDividends} />` and `<InlineError message={error} onRetry={fetchEarnings} />` respectively.
  - Extract fetch logic into named callback functions for `onRetry`.
- **Verification:**
  - Stop backend, load `/calendar`. Both tab error states show InlineError with Retry. Restart backend, click Retry — data reloads for that tab.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.8 — Apply `InlineError` + Retry to SEC Filings error state

- **Files to modify:** `frontend/src/app/sec-filings/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - Replace:
    ```tsx
    {!loading && error && (
      <Card className="border-[var(--ds-status-error)] bg-red-950/30 px-6 py-5">
        <p className="text-sm text-[var(--ds-status-error)]">Failed to load filings: {error}</p>
      </Card>
    )}
    ```
    with:
    ```tsx
    {!loading && error && (
      <InlineError message={error} onRetry={handleSearch} />
    )}
    ```
  - `handleSearch` is the existing search submit function. Passing it as `onRetry` re-triggers the last search.
- **Verification:**
  - Enter a symbol, stop backend, submit search. Confirm InlineError with Retry appears. Restart, click Retry — results load.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.9 — Apply `InlineError` to News page section errors

- **Files to modify:** `frontend/src/app/news/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - Find the two section error states (market-moving section around line 515, and regular section around line 588):
    ```tsx
    ) : error ? (
      <div className="flex items-center justify-center h-24 text-xs text-[var(--ds-status-error)]">
        ...
      </div>
    ```
  - Replace both with `<InlineError message="Failed to load articles. Please try again." onRetry={fetchSection} />`.
  - Note: the News page's fetch functions are already named (they use `setLoading`/`setError` closures). Expose them as named callbacks for the `onRetry` prop.
- **Verification:**
  - Stop backend. Load `/news`. Both sections show InlineError with Retry. Restart, click Retry — articles load.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.10 — Apply `InlineError` to Profile page error state

- **Files to modify:** `frontend/src/app/profile/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - The current error state is a full-page centered text block (around lines 725–733). Replace:
    ```tsx
    if (profileError || !profile) {
      return (
        <div className="py-20 text-center">
          <p className="text-sm text-[var(--ds-status-error)]">
            {profileError ?? "Failed to load profile."}
          </p>
        </div>
      );
    }
    ```
    with:
    ```tsx
    if (profileError || !profile) {
      return (
        <PageShell variant="tool" className="mx-auto max-w-4xl">
          <InlineError
            message={profileError ?? "Failed to load profile."}
            onRetry={fetchProfile}
            className="mt-8"
          />
        </PageShell>
      );
    }
    ```
  - Extract the fetch logic into a named `fetchProfile` function (if not already named).
- **Verification:**
  - Stop backend. Load `/profile`. Confirm InlineError with Retry renders inside the page shell (header + footer visible). Restart, click Retry — profile loads.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.11 — Apply `InlineError` to Maps / CommonStockTreemap error state

- **Files to modify:** `frontend/src/components/maps/CommonStockTreemap.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - The component currently shows a raw error string inline around line 391:
    ```tsx
    {error && (
      <div ...>{error}</div>
    )}
    ```
  - Replace with `<InlineError message={error} onRetry={fetchData} />` where `fetchData` is the existing named fetch function.
  - Note: the component shows demo data when the live API fails — the error banner can appear above the demo treemap with a "Retry" button to attempt a live reload, which is already the intended behavior.
- **Verification:**
  - Stop backend, load `/maps`. Confirm InlineError with Retry appears above the demo treemap. Restart, click Retry — live treemap loads.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.12 — Upgrade Dashboard `BenchmarkCard` error handling

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - In `BenchmarkCard` (around line 378), the current error path silently shows:
    ```tsx
    <div className="h-[140px] flex items-center justify-center text-xs text-slate-500">
      Data unavailable
    </div>
    ```
  - This is shown when data is `null` after a fetch (the catch silently sets data to null). Update the component:
    - Add a separate `const [fetchError, setFetchError] = useState(false)` state.
    - In the `.catch()` handler: set `setFetchError(true)` in addition to (or instead of) `setData(null)`.
    - In the render: show `<InlineError message="Chart unavailable" onRetry={refetch} />` when `fetchError` is true.
    - `refetch` resets `fetchError` to `false` and re-calls `apiGet`.
  - Import `InlineError` from `@/components/ui`.
- **Verification:**
  - Stop backend. Load `/` (Dashboard). Confirm BenchmarkCard widgets show InlineError with Retry instead of silent "Data unavailable". Restart, click Retry — charts reload.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.13 — Upgrade Dashboard widget error handling (non-benchmark sections)

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  - The Dashboard has these widget sections with loading state but no error state: breadth, movers (gainers/losers/volume), upcoming dividends, upcoming earnings, economic events, benchmark rates, market-moving news.
  - For each section managed by the `loading` object (around lines 477–535), add a corresponding `errors` object: `const [errors, setErrors] = useState({ breadth: null, movers: null, events: null, rates: null, econ: null, news: null, marketMoving: null })`.
  - In each `.catch()` handler, set the appropriate `errors` key (e.g., `.catch((e: Error) => setErrors(p => ({ ...p, breadth: e.message })))`).
  - In each section's JSX, add after the skeleton block:
    ```tsx
    {errors.breadth && !loading.breadth && (
      <InlineError message={errors.breadth} onRetry={() => fetchBreadth()} />
    )}
    ```
  - Each retry callback re-fetches only that section's data (not the entire page).
  - Keep other sections rendering normally when one section fails.
  - Import `InlineError` from `@/components/ui`.
- **Verification:**
  - Stop backend. Load `/`. Confirm each widget independently shows InlineError. Other widgets that somehow cached data still render. Restart, click Retry on one widget — only that widget reloads.
- **Dependencies:** T6D.2.1, T6D.4.1.

### T6D.4.14 — Apply `InlineError` to Portfolio page load error

- **Files to modify:** `frontend/src/app/portfolio/page.tsx`
- **What to do:**
  - Import `InlineError` from `@/components/ui`.
  - The portfolio page already shows errors in a Card (around lines 521–524). Replace:
    ```tsx
    {error ? (
      <Card className="border-[var(--ds-status-error)] bg-red-950/20 px-4 py-3">
        <p className="text-sm text-[var(--ds-status-error)]">{error}</p>
      </Card>
    ) : null}
    ```
    with:
    ```tsx
    {error ? (
      <InlineError message={error} />
    ) : null}
    ```
  - Note: portfolio errors are set by CRUD mutations (create, delete, add position) — these do not have a simple retry action (the action already happened and failed). Omit `onRetry` for mutation errors. The initial load error (`isListLoading` path) can have a retry to `fetchPortfolios`.
  - Distinguish between load errors and mutation errors: if `error` is set during initial load (`isListLoading` was true), include `onRetry={fetchPortfolios}`; for mutation errors, omit `onRetry`.
- **Verification:**
  - Stop backend. Load `/portfolio`. Confirm initial load shows InlineError with Retry. Restart, click Retry — portfolio list loads.
- **Dependencies:** T6D.2.1, T6D.4.1.

---

## Phase 5: Empty State Improvements

### T6D.5.1 — Add empty state to Screener (no results)

- **Files to modify:** `frontend/src/app/screener/page.tsx`
- **What to do:**
  - Import `EmptyState` from `@/components/ui`.
  - After the AG Grid renders, find the condition where `securities.length === 0` and `!loading` and `!error`. Currently no empty state exists for this case.
  - Add:
    ```tsx
    {!loading && !error && securities.length === 0 && (
      <EmptyState
        heading="No securities match your filters"
        message="Try adjusting your search query or clearing some filters."
        action={
          <Button variant="secondary" size="sm" onClick={clearAllFilters}>
            Clear Filters
          </Button>
        }
      />
    )}
    ```
  - `clearAllFilters` should reset the search input and any active filter state (check the existing filter state management for the correct reset function).
- **Verification:**
  - In the Screener, type a nonsense symbol string (e.g., `ZZZZZ99`) that matches nothing. Confirm the EmptyState renders with the "Clear Filters" button. Clicking it clears the search and shows all securities.
- **Dependencies:** T6A.3.9 (EmptyState), T6A.3.3 (Button).

### T6D.5.2 — Add empty state to SEC Filings (no results)

- **Files to modify:** `frontend/src/app/sec-filings/page.tsx`
- **What to do:**
  - Import `EmptyState` from `@/components/ui`.
  - After the results table, find the condition where `response` exists but `response.filings.length === 0` (or equivalent empty array check). Currently nothing is shown for empty results.
  - Add:
    ```tsx
    {!loading && !error && response && response.filings.length === 0 && (
      <EmptyState
        heading="No filings found"
        message="No SEC filings were found for this symbol or CIK. Try a different ticker (e.g. 'USB', 'C', 'BAC')."
      />
    )}
    ```
- **Verification:**
  - Enter an invalid CIK or an obscure ticker that has no filings. Confirm EmptyState appears instead of a blank result area.
- **Dependencies:** T6A.3.9.

### T6D.5.3 — Add empty state to ETF Holdings (no holdings data)

- **Files to modify:** `frontend/src/app/etf-holdings/page.tsx`
- **What to do:**
  - Import `EmptyState` from `@/components/ui`.
  - Find the condition where `holdings` is returned but has no rows (check the holdings data structure — likely `holdings.holdings.length === 0`).
  - Add:
    ```tsx
    {!loading && !error && holdings && holdings.holdings.length === 0 && (
      <EmptyState
        heading="No holdings data available"
        message="No holdings data is available for this ETF on the selected date. Try a different date."
      />
    )}
    ```
- **Verification:**
  - Select a date far in the future (e.g., 2030-01-01) where no data exists. Confirm EmptyState renders.
- **Dependencies:** T6A.3.9.

### T6D.5.4 — Add empty state to Calendar (no events this month)

- **Files to modify:** `frontend/src/app/calendar/page.tsx`
- **What to do:**
  - Import `EmptyState` from `@/components/ui`.
  - The calendar likely already renders "nothing" when there are no events for a month. Find where events are rendered (the accordion day sections).
  - Add a top-level empty state when `!loading && !error && totalEvents === 0`:
    ```tsx
    {!dividendsLoading && !dividendsError && dividendEvents.length === 0 && (
      <EmptyState
        heading="No dividend events this month"
        message="There are no upcoming ex-dividend dates in this month."
      />
    )}
    ```
  - Same pattern for earnings tab.
- **Verification:**
  - Navigate to a month far in the future (e.g., Jan 2035). Confirm EmptyState renders for both tabs.
- **Dependencies:** T6A.3.9.

### T6D.5.5 — Add empty state to Groups (no groups for dimension)

- **Files to modify:** `frontend/src/app/groups/page.tsx`
- **What to do:**
  - Import `EmptyState` from `@/components/ui`.
  - The page currently shows `<p className="text-sm ...">No grouped data found for the selected dimension.</p>` when `sortedRows.length === 0` (around line 207).
  - Replace with:
    ```tsx
    {sortedRows.length === 0 && (
      <EmptyState
        heading="No data for this grouping"
        message="No grouped data is available for the selected dimension. Try a different group."
      />
    )}
    ```
- **Verification:**
  - Select a dimension. If results are empty, confirm EmptyState renders inside the table card.
- **Dependencies:** T6A.3.9.

### T6D.5.6 — Add empty state to News page (no articles for section)

- **Files to modify:** `frontend/src/app/news/page.tsx`
- **What to do:**
  - The News page already uses `EmptyState` in some sections. Verify consistency:
    - Market-moving section (around line 520): already uses `<EmptyState ...>`. Confirm it matches the T6A EmptyState API (`heading`, `message` props). Update if API has changed since it was written.
    - Regular article sections (around line 593): already uses `<EmptyState heading="No articles" ...>`. Confirm props are correct.
  - If already correct, this step is a no-op verification step.
  - If the EmptyState props or usage is inconsistent with T6A's API, update to match.
- **Verification:**
  - Load `/news`. Toggle "Market Moving" filter to show only market-moving articles. If none exist, confirm EmptyState renders with correct heading/message.
- **Dependencies:** T6A.3.9.

### T6D.5.7 — Add empty state to Portfolio (no holdings in a portfolio)

- **Files to modify:** `frontend/src/app/portfolio/page.tsx`
- **What to do:**
  - The portfolio page already has an EmptyState for no portfolios (around line 533). Verify this matches T6A's EmptyState API.
  - Add a separate EmptyState for the case where a portfolio is selected but has no holdings. Find where the holdings list is rendered (when `selectedPortfolioId != null` but `holdings.length === 0`).
  - Add:
    ```tsx
    {holdings.length === 0 && !isDetailLoading && (
      <EmptyState
        heading="This portfolio is empty"
        message="Add your first position to start tracking this portfolio's performance."
        action={
          <Button variant="primary" size="md" onClick={() => setShowAddPositionModal(true)}>
            Add Position
          </Button>
        }
      />
    )}
    ```
  - Confirm the existing "No portfolios yet" EmptyState uses the correct T6A API. Update if needed.
- **Verification:**
  - Create a new empty portfolio. Open it. Confirm EmptyState with "Add Position" button renders. Click "Add Position" — confirm the add position UI opens.
- **Dependencies:** T6A.3.9, T6A.3.3.

---

## Phase 6: Final Polish and Verification

### T6D.6.1 — Add `global-error.tsx` to the build (compile verification)

- **Files:** `frontend/src/app/global-error.tsx` (from T6D.1.4)
- **What to do:**
  - Run `npm --prefix frontend run build`. Confirm `global-error.tsx` is included in the build output without TypeScript errors.
  - Run `npm --prefix frontend run lint`. Fix any lint errors in all files modified during T6D.
- **Verification:**
  - Both commands exit with code 0. No new lint errors introduced by Track 6D changes.
- **Dependencies:** All Phase 1–5 steps.

### T6D.6.2 — Cross-page verification: backend-down scenario

- **What to do (manual test):**
  1. Stop the backend (`Ctrl+C` the uvicorn process).
  2. Visit each of these pages and confirm:
     - `/` (Dashboard) — each widget independently shows `InlineError` with Retry, no white screen.
     - `/screener` — `ScreenerSkeleton` briefly shows, then `InlineError` with Retry appears; filter controls stay visible.
     - `/security/USB-PA` — each section independently shows `InlineError`, other sections that loaded from cache remain.
     - `/news` — each section shows `InlineError`, page shell (header + footer) visible.
     - `/calendar` — both tabs show `InlineError` with Retry; month nav controls still visible.
     - `/maps` — demo treemap shows with `InlineError` above it.
     - `/groups` — `InlineError` with Retry, dimension dropdown still visible.
     - `/etf-holdings` — `InlineError` with Retry, ETF/date selector still visible.
     - `/sec-filings` — Enter a ticker, submit. `InlineError` with Retry appears, search controls still visible.
     - `/profile` — `InlineError` with Retry inside PageShell (header/footer visible).
     - `/portfolio` — `InlineError` with Retry (for list load failure).
  3. Restart the backend.
  4. Click "Retry" on each page — confirm data loads successfully.
- **Verification:** All pages pass the above checks. No white screens, no raw error strings, no broken layouts.
- **Dependencies:** All Phase 1–5 steps.

### T6D.6.3 — Cross-page verification: empty and loading states

- **What to do (manual test):**
  1. With backend running, visit each page with Chrome DevTools → Network → Slow 3G:
     - `/screener` — `ScreenerSkeleton` visible during load.
     - `/profile` — `ProfileSkeleton` visible during load.
     - `/etf-holdings` — `ETFHoldingsSkeleton` visible in holdings area while selecting ETF.
     - `/groups` — `GroupsSkeleton` visible while dimension changes.
     - `/calendar` — `CalendarSkeleton` visible when changing months.
     - `/sec-filings` — `SecFilingsSkeleton` visible after submitting search.
  2. Empty state tests:
     - Screener: type `ZZZZZ99` → EmptyState with "Clear Filters" appears.
     - SEC Filings: search for `ZZZZZ99` → EmptyState "No filings found".
     - Portfolio: open an empty portfolio → EmptyState "This portfolio is empty" with "Add Position" button.
     - Calendar: navigate to a future month with no data → EmptyState per tab.
  3. 404 test: navigate to `/nonexistent-route` → polished 404 page with "Go Home" + "Open Screener" buttons.
- **Verification:** All states render as described. No layout shifts or missing UI elements.
- **Dependencies:** All Phase 1–5 steps.

### T6D.6.4 — Theme verification: dark and light modes

- **What to do (manual test):**
  - Toggle to light mode using the header theme switch.
  - Verify all error and loading states look correct in light mode:
    - `InlineError` card readable with light background.
    - `Skeleton` animation visible on light background.
    - `EmptyState` readable with light theme.
    - `ErrorBoundary` fallback readable in light mode.
    - `error.tsx` and `not-found.tsx` readable in light mode.
  - Toggle back to dark mode and confirm same.
- **Verification:** No hardcoded dark-only colors remain in any modified file. All error/loading states pass a basic readability check in both themes.
- **Dependencies:** All Phase 1–5 steps, Track 6E (Dark/Light Theme Consistency) if available.

### T6D.6.5 — Export `InlineError` and confirm ui/index.ts completeness

- **Files to modify:** `frontend/src/components/ui/index.ts`
- **What to do:**
  - Confirm `InlineError` is exported from `frontend/src/components/ui/index.ts`.
  - Ensure no other Track 6D components are missing from exports.
  - Run `npm --prefix frontend run build` one final time to confirm clean build.
- **Verification:** `npm --prefix frontend run build` exits 0. `npm --prefix frontend run lint` exits 0.
- **Dependencies:** T6D.4.1, all other steps.

---

## Verification Matrix

After all steps are complete, confirm:

| Test | Expected Result |
|------|----------------|
| Navigate to `/nonexistent-route` | Polished 404 page, "Go Home" + "Open Screener" buttons |
| Stop backend, reload any page | Loading skeleton briefly, then `InlineError` with "Retry" — no white screen |
| Start backend, click "Retry" | Data loads normally |
| Dashboard: one widget API times out | Other widgets load; failed widget shows `InlineError` |
| Security Detail: news section fails | Chart, stats, dividends still show; news section shows `InlineError` |
| Screener: search for `ZZZZZ99` | `EmptyState` with "Clear Filters" button |
| Portfolio: empty portfolio | `EmptyState` with "Add Position" button |
| `/screener` initial load (slow network) | `ScreenerSkeleton` appears, then data fills in |
| `/profile` initial load (slow network) | `ProfileSkeleton` appears, then tabs fill in |
| Theme toggle to light mode | All error/loading states readable and styled correctly |
| `npm --prefix frontend run build` | Exits 0 with no TypeScript errors |
| `npm --prefix frontend run lint` | Exits 0 with no new lint errors |

---

## Step Dependency Graph

```
T6D.1.1 (ErrorBoundary upgrade)
T6D.1.2 (error.tsx upgrade) ← T6D.1.1
T6D.1.3 (not-found.tsx upgrade)
T6D.1.4 (global-error.tsx) [standalone]

T6D.2.1 (apiClient sanitization) [standalone]

T6D.3.1 (ScreenerSkeleton)   ← T6A Skeleton
T6D.3.2 (ProfileSkeleton)    ← T6A Skeleton
T6D.3.3 (ETFHoldingsSkeleton)← T6A Skeleton
T6D.3.4 (GroupsSkeleton)     ← T6A Skeleton
T6D.3.5 (CalendarSkeleton)   ← T6A Skeleton
T6D.3.6 (SecFilingsSkeleton) ← T6A Skeleton

T6D.4.1 (InlineError component) ← T6A Card, Button
T6D.4.2 (Screener error)   ← T6D.2.1, T6D.3.1, T6D.4.1
T6D.4.3 (Security Detail)  ← T6D.4.1
T6D.4.4 (Common Stock)     ← T6D.4.1
T6D.4.5 (ETF Holdings)     ← T6D.2.1, T6D.4.1
T6D.4.6 (Groups)           ← T6D.2.1, T6D.4.1
T6D.4.7 (Calendar)         ← T6D.2.1, T6D.4.1
T6D.4.8 (SEC Filings)      ← T6D.2.1, T6D.4.1
T6D.4.9 (News)             ← T6D.2.1, T6D.4.1
T6D.4.10 (Profile)         ← T6D.2.1, T6D.4.1
T6D.4.11 (Maps/Treemap)    ← T6D.2.1, T6D.4.1
T6D.4.12 (Dashboard BenchmarkCard) ← T6D.2.1, T6D.4.1
T6D.4.13 (Dashboard widgets)       ← T6D.2.1, T6D.4.1
T6D.4.14 (Portfolio)       ← T6D.2.1, T6D.4.1

T6D.5.1 (Screener empty)   ← T6A EmptyState
T6D.5.2 (SEC Filings empty)← T6A EmptyState
T6D.5.3 (ETF Holdings empty)← T6A EmptyState
T6D.5.4 (Calendar empty)   ← T6A EmptyState
T6D.5.5 (Groups empty)     ← T6A EmptyState
T6D.5.6 (News empty)       ← T6A EmptyState [verify existing usage]
T6D.5.7 (Portfolio empty)  ← T6A EmptyState

T6D.6.1 (build verification) ← all
T6D.6.2 (backend-down test)  ← all Phase 4
T6D.6.3 (empty+loading test) ← all Phase 3+5
T6D.6.4 (theme verification) ← all
T6D.6.5 (index.ts export)    ← T6D.4.1, all
```

---

## Pages NOT Requiring Phase 3/4/5 Changes

| Page | Reason |
|------|--------|
| `login/page.tsx` | Form error already inline near submit button — correct pattern. No initial data fetch. No skeleton needed. |
| `register/page.tsx` | Same as login. |
| `yield-calculator/page.tsx` | Uses `Button loading` prop + inline error divs correctly. Form-driven, no initial data fetch. EmptyState not applicable (results are always computed, not empty). |
| `admin/page.tsx` | Internal tool. Basic error/loading patterns are adequate. Systematic InlineError/Skeleton upgrade deferred — effort disproportionate to user-facing value. If admin errors are a pain point, apply InlineError selectively to the most-used sections. |

---

## Notes for Execution Agents

1. **Phase 2 first** — Complete T6D.2.1 (apiClient sanitization) before any Phase 4 error state work. All `InlineError` messages will show already-sanitized strings from `apiClient.ts`, so the UI components just pass `error` through without additional mapping.

2. **Do not change data-fetching logic** — Only touch the rendering layer. The `useEffect`/`apiGet` call patterns remain identical; you are only changing what is rendered based on the state values.

3. **T6D.4.1 is a blocker for all Phase 4 steps** — Create `InlineError` before starting any per-page error state work. All Phase 4 steps import from it.

4. **Skeleton shapes are approximate** — The goal is to prevent white screens and reduce layout shift. Pixel-perfect skeleton matching is not required. Close enough is good enough.

5. **Retry callbacks** — Each `onRetry` must reset the relevant `error` state to `null` before re-fetching (otherwise the error state persists during the retry fetch). Pattern:
   ```ts
   const fetchData = useCallback(() => {
     setLoading(true);
     setError(null);
     apiGet(...)
       .then(setData)
       .catch((e: Error) => setError(e.message))
       .finally(() => setLoading(false));
   }, [/* deps */]);
   ```

6. **Security Detail page (T6D.4.3)** — This page has many sections. Apply InlineError to all sections that set error state; do not skip any. The key principle is: failing sections show InlineError with Retry; passing sections are unaffected.

7. **Admin page** — Apply only the minimum: replace raw `text-red-400` error strings with `InlineError` in the most visible sections (job trigger output, data quality section). Do not invest in skeleton loading for admin.

8. **No new business logic** — `InlineError`'s `onRetry` callback only calls the existing fetch function. It does not add new API calls, new state, or new business logic.
