# Track 6C: Navigation & User Flow Execution Plan

> **Scope:** Restructure navigation for clarity, give the search bar prominent space, group secondary
> pages under primary nav items, add parent-context links to detail pages, audit all cross-page links,
> standardize link styling, and add active-state indicators.
>
> **Prerequisites:** Track 6A (Design System Foundation) and Track 6B (Page Layout Restructuring)
> must be complete. All new UI uses components from `frontend/src/components/ui/`.
>
> **Out of scope:** Mobile hamburger menu (Track 6G). Business logic, data fetching, API calls,
> state management. What data is displayed on any page. AG Grid column behavior. D3 treemap internals.

---

## Architecture Decisions

### Navigation Structure

The header after this track will have **exactly this layout**:

```
[Logo: "PST"]  Home  Screener▾  ETF Holdings  News  SEC Filings  Calendar  Portfolio▾
               [─────────────── Search symbol or name… ───────────────]  [☀] [Account▾]
```

- **7 primary nav items** (always visible, never collapse): Home, Screener▾, ETF Holdings, News,
  SEC Filings, Calendar, Portfolio▾.
- **Screener dropdown** (on click of "Screener ▾"): links to Screener, Maps, Groups.
- **Portfolio dropdown** (on click of "Portfolio ▾"): links to Portfolio, Yield Calculator.
- **Admin link** moves into the user Account dropdown (visible only to admin users), replacing the
  current top-level nav position.
- **Search bar** is a flex-1 centered element with a guaranteed min-width of 320px (grows to fill
  available space between nav and right-side controls). The input itself starts at 340px and expands
  to 420px on focus.
- **Right side:** theme toggle + user Account dropdown (Profile, Admin if admin, Logout) or
  Login / Register buttons.

### Grouping Pattern: Click-to-open Dropdown (hybrid approach chosen)

Each parent item ("Screener ▾", "Portfolio ▾") is:
- A **primary link** that navigates directly to the parent page on click.
- Has a **small chevron indicator** that also opens the dropdown (click on chevron area only toggles
  dropdown; click on label area navigates).
- Dropdown opens on click (not hover — avoids accidental activations).
- Dropdown auto-closes on outside click, Escape key, or route change.

Rationale: Hover dropdowns fire accidentally during normal mouse movement across a tight header.
A click-to-open pattern is reliable and consistent with the existing user Account dropdown already
implemented in the header.

### Breadcrumb / Context Navigation

**Chosen approach: Parent company context link** (option b from the spec).

On Security Detail (`/security/[symbol]`):
```
← Back   [ABRpD]   ABR (Arbor Realty Trust) →   Screener
```
- A "← Back" button uses `router.back()` (browser history). Hidden if no history.
- The parent company name is a link to `/stock/{common_stock_symbol}`.
- A small "Screener" pill links to `/screener` as a reliable fallback entry point.

On Common Stock (`/stock/[symbol]`):
```
← Back   {N} Preferred Issues Below   Screener
```
- A "← Back" button and a "Screener" breadcrumb anchor.

No multi-level breadcrumbs. This app's users are traders who navigate non-linearly; a simple back
button + parent link addresses the real need.

---

## Component Inventory: New Components Required

| Component | File | Purpose |
|-----------|------|---------|
| `NavDropdown` | `frontend/src/components/NavDropdown.tsx` | Reusable click-to-open dropdown nav item with chevron and sub-links |
| `DetailBreadcrumb` | `frontend/src/components/DetailBreadcrumb.tsx` | Back button + parent context + screener anchor for detail pages |

These are **navigation-specific** components, not design-system primitives, so they live in
`frontend/src/components/` (not `ui/`).

---

## Phase 1: Header Navigation Restructuring

### T6C.1.1 — Define nav config data structure

- **Files to modify:** `frontend/src/components/Header.tsx`
- **What to do:**
  Replace the current flat `navigationLinks` array with a typed config that supports optional
  sub-items. Use this exact structure:

  ```typescript
  type NavSubItem = { href: string; label: string };
  type NavItem = {
    href: string;
    label: string;
    subItems?: NavSubItem[];
    adminOnly?: boolean;
  };

  const NAV_CONFIG: NavItem[] = [
    { href: "/", label: "Home" },
    {
      href: "/screener",
      label: "Screener",
      subItems: [
        { href: "/screener", label: "Screener" },
        { href: "/maps", label: "Maps" },
        { href: "/groups", label: "Groups" },
      ],
    },
    { href: "/etf-holdings", label: "ETF Holdings" },
    { href: "/news", label: "News" },
    { href: "/sec-filings", label: "SEC Filings" },
    { href: "/calendar", label: "Calendar" },
    {
      href: "/portfolio",
      label: "Portfolio",
      subItems: [
        { href: "/portfolio", label: "Portfolio" },
        { href: "/yield-calculator", label: "Yield Calculator" },
      ],
    },
  ];
  ```

  - Remove `/maps`, `/groups`, `/yield-calculator`, and `/admin` from the flat list (they are now
    grouped or moved to user menu).
  - Export `NAV_CONFIG` (or a de-admin-filtered version) from the file so Track 6G can import it
    for the mobile hamburger without re-defining it. Mark it `export const NAV_CONFIG`.
  - The admin-only filter stays as runtime logic (not baked into the config).

- **Verification:**
  - `npm --prefix frontend run build` passes with no TypeScript errors.
  - `NAV_CONFIG` is exported and importable from another file.
  - Console log of `NAV_CONFIG` shows 7 items, two with `subItems`.
- **Dependencies:** None (this is data restructuring only, no rendering changes yet).

---

### T6C.1.2 — Create NavDropdown component

- **Files to create:** `frontend/src/components/NavDropdown.tsx`
- **What to do:**
  Create a `NavDropdown` component. Props:

  ```typescript
  interface NavDropdownProps {
    label: string;
    href: string;           // primary link destination
    subItems: NavSubItem[]; // list of sub-links
    isActive: boolean;      // true when current path matches href or any subItem href
  }
  ```

  Behavior:
  - Renders a `<div>` with two clickable zones:
    1. **Label zone** (`<Link href={href}>`): clicking navigates to the primary page.
    2. **Chevron zone** (`<button>`): clicking toggles the dropdown open/closed.
  - The chevron is a small `▾` / `▴` SVG (same as the existing user Account dropdown chevron in
    `Header.tsx`). It has a hit area of at least 24×24px with appropriate padding.
  - Dropdown panel: `absolute`, `z-50`, `top-full`, `mt-1`, rounded, border, shadow — matching
    the existing user Account dropdown style: `rounded-xl border border-slate-200 bg-white shadow-lg
    dark:border-slate-700 dark:bg-slate-900`. Min-width `10rem`.
  - Each sub-item is a `<Link>` with `flex items-center gap-2 px-4 py-2.5 text-sm` and
    hover background matching the existing dropdown style.
  - Auto-close on: click outside (via `useEffect` + `mousedown` listener on `document`), `Escape`
    key, and route change (`useEffect` on `pathname`).
  - Active state on primary link: same style as other active nav links (see T6C.1.3).
  - Active state on sub-item: bold text when `pathname === subItem.href`.
  - The component uses `useRef<HTMLDivElement>` for the container (same pattern as `Header.tsx`).
  - No state is lifted to the parent — each `NavDropdown` manages its own open state.

- **Verification:**
  - TypeScript compiles.
  - In isolation (manually import into a test page), the component renders a label + chevron.
  - Clicking the label navigates without opening the dropdown.
  - Clicking the chevron toggles the panel.
  - Pressing Escape closes the panel.
  - Clicking outside closes the panel.
- **Dependencies:** T6C.1.1 (for `NavSubItem` type).

---

### T6C.1.3 — Restructure Header layout: nav left, search center-flex, controls right

- **Files to modify:** `frontend/src/components/Header.tsx`
- **What to do:**
  Rewrite the header's flex layout to give the search bar prominent, guaranteed space. The header
  currently uses a single `flex items-center justify-between` row with `gap-6`. Replace with this
  three-zone layout:

  ```
  [Logo] [Nav items]   [flex-1 min-w-[320px] Search]   [ThemeToggle] [Auth]
  ```

  Specific changes:
  1. **Outer wrapper:** Keep `border-b` and background. Change inner `div` to:
     `"flex items-center gap-4 px-6 py-3"` (reduce py-4 → py-3 to recover 2px vertical space).
  2. **Logo:** `shrink-0` — never collapses.
  3. **Nav zone:** `flex items-center gap-x-5 text-sm shrink-0` — renders primary nav items.
     - Plain `<Link>` for items without `subItems`.
     - `<NavDropdown>` for items with `subItems`.
     - Admin link is **removed** from this zone (moves to user dropdown in T6C.1.4).
  4. **Search zone:** `flex-1 flex justify-center min-w-[320px]`. This zone grows to fill
     available space. `GlobalSearch` renders inside it — see T6C.1.5 for sizing changes.
  5. **Controls zone:** `flex items-center gap-2 shrink-0` — `ThemeToggle` + auth controls.

  Active link style (for plain `<Link>` items):
  ```
  isActive: "font-semibold text-slate-950 underline underline-offset-4 dark:text-slate-50"
  non-active: "text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-slate-100 transition-colors"
  ```

  `isLinkActive` logic: keep existing implementation (`pathname === href` for Home,
  `pathname.startsWith(href)` for all others). Extend to also return `true` for a Screener item
  when `pathname` is `/maps` or `/groups`, and for a Portfolio item when `pathname` is
  `/yield-calculator`. This handles active-state promotion for sub-pages (see T6C.4.1).

- **Verification:**
  - `npm --prefix frontend run build` passes.
  - Open any page. Header shows: Logo | Home Screener▾ ETF Holdings News SEC Filings Calendar
    Portfolio▾ | [Search grows to fill space] | [☀] [Account or Login/Register].
  - Search bar is visibly wider than before and not squished between nav links.
  - No nav items wrap to a second line on a 1280px viewport.
- **Dependencies:** T6C.1.1, T6C.1.2.

---

### T6C.1.4 — Move Admin link into user Account dropdown

- **Files to modify:** `frontend/src/components/Header.tsx`
- **What to do:**
  - In the authenticated user dropdown panel, add an "Admin" link **above** the Profile link,
    conditionally rendered when `session?.user?.isAdmin === true`.
  - Admin link styling: same as the Profile link, but with an admin icon (grid/dashboard SVG or
    a simple shield icon `M9 12l2 2 4-4m5.618-4.016...`).
  - Insert a separator `<div className="border-t border-slate-100 dark:border-slate-800" />`
    between Admin and Profile.
  - Layout of the dropdown when admin:
    ```
    Admin
    ─────
    Profile
    ─────
    Logout
    ```
  - When not admin, dropdown is unchanged: Profile → Logout.
  - Remove any remaining reference to the admin nav link in the main nav config.

- **Verification:**
  - Log in as a non-admin user: confirm "Admin" is not visible in the dropdown.
  - Log in as an admin user: confirm "Admin" appears at the top of the dropdown and navigates to
    `/admin`.
  - Clicking Admin closes the dropdown and navigates correctly.
- **Dependencies:** T6C.1.3 (admin link already removed from nav zone in previous step).

---

### T6C.1.5 — Update GlobalSearch sizing for the new header layout

- **Files to modify:** `frontend/src/components/GlobalSearch.tsx`
- **What to do:**
  The search input currently has `className` with `w-48`, `focus:w-60`, `lg:w-52`, `lg:focus:w-72`.
  These fixed widths fight against the new flex-1 container. Replace with:

  ```
  w-full min-w-[340px] max-w-[520px] focus:min-w-[380px]
  ```

  The outer `<div ref={containerRef}>` should be `"relative w-full"` so it fills the flex-1 zone.

  Also update the dropdown panel to match the container width instead of a fixed `w-72`:
  - Change `className` on the `<ul>` from `w-72` to `min-w-[280px] w-full max-w-[520px]`.

  Add a "no results" state: currently when `results.length === 0` the dropdown is not rendered.
  After debounced query fires (when `debouncedQuery.length >= 2`), if `results.length === 0` and
  `!loading`, render the dropdown with a single informational row:

  ```tsx
  {isOpen === false && debouncedQuery.length >= 2 && !loading && results.length === 0 && (
    <ul className="absolute left-0 top-full z-50 mt-1 min-w-[280px] w-full max-w-[520px] rounded-lg border
                   border-slate-200 bg-white py-2 shadow-lg dark:border-slate-700 dark:bg-slate-800">
      <li className="px-3 py-2 text-sm text-slate-500 dark:text-slate-400">
        No matching securities found. Press Enter to search the screener.
      </li>
    </ul>
  )}
  ```

  To support this, add state `const [hasSearched, setHasSearched] = useState(false)` and set it
  to `true` after `fetchResults` completes (regardless of result count). Reset on query clear.
  Show the "no results" panel when `hasSearched && results.length === 0 && debouncedQuery.length >= 2`.
  The current `setIsOpen(data.length > 0)` logic already controls the results list; the no-results
  panel is a separate conditional that doesn't interfere with `isOpen`.

- **Verification:**
  - Build passes.
  - Search bar is visibly wider in the new header (approximately fills center third of header).
  - Type "zzzzz" (no matching symbol): a "No matching securities found" message appears below the
    input.
  - Type "ABR": autocomplete results appear as before.
  - Press Enter with no results: navigates to `/screener?search=zzzzz`.
  - Existing keyboard navigation (Arrow, Enter, Escape) still works.
- **Dependencies:** T6C.1.3.

---

### T6C.1.6 — Verify Screener active state for Maps and Groups

- **Files to modify:** `frontend/src/components/Header.tsx`
- **What to do:**
  The `isLinkActive` function in `Header.tsx` currently uses `pathname.startsWith(href)`. This
  already handles `/screener` being active on `/screener/anything` but does NOT handle `/maps` or
  `/groups` making the Screener item active.

  Update `isLinkActive` to handle secondary-page-to-parent promotion:

  ```typescript
  const SECONDARY_PAGE_PARENTS: Record<string, string> = {
    "/maps": "/screener",
    "/groups": "/screener",
    "/yield-calculator": "/portfolio",
  };

  const isLinkActive = (href: string): boolean => {
    if (href === "/") return pathname === "/";
    if (pathname === href || pathname.startsWith(`${href}/`)) return true;
    // Promote parent active state when on a secondary page
    const parent = SECONDARY_PAGE_PARENTS[pathname];
    if (parent && parent === href) return true;
    return false;
  };
  ```

  This function is also used by `NavDropdown` (the `isActive` prop is derived from it in
  the `Header.tsx` render). Make sure `NavDropdown` receives the result of `isLinkActive(item.href)`
  as its `isActive` prop.

- **Verification:**
  - Navigate to `/maps`: the "Screener" nav item (and its dropdown trigger) shows the active style.
  - Navigate to `/groups`: same.
  - Navigate to `/yield-calculator`: the "Portfolio" nav item shows the active style.
  - Navigate to `/screener`: "Screener" is active, "Portfolio" is not.
  - Navigate to `/security/ABRpA`: no primary nav item is highlighted.
- **Dependencies:** T6C.1.3.

---

### T6C.1.7 — Smoke-test full header in browser (Phase 1 sign-off)

- **Files to modify:** None.
- **What to do:**
  After T6C.1.1 through T6C.1.6 are complete, perform a full click-through of the header:
  1. Open app at `http://localhost:3000`. Confirm 7 nav items visible, search bar is wide.
  2. Click "Screener ▾" label text: navigates to `/screener`. Dropdown does NOT open.
  3. Click the chevron on "Screener ▾": dropdown opens showing Screener, Maps, Groups.
  4. Click "Maps" in dropdown: navigates to `/maps`. "Screener" nav item is active (underlined).
  5. Click "Portfolio ▾" chevron: dropdown shows Portfolio, Yield Calculator.
  6. Click "Yield Calculator": navigates to `/yield-calculator`. "Portfolio" nav item is active.
  7. Log in as admin: user dropdown shows Admin → Profile → Logout (in that order).
  8. Log in as non-admin: user dropdown shows Profile → Logout.
  9. Type in search bar: autocomplete works. Bar is at least 340px wide.
  10. Both dark and light themes: header looks correct, no text overflow.
- **Verification:**
  All 10 checks pass.
- **Dependencies:** T6C.1.1 through T6C.1.6 complete.

---

## Phase 2: Breadcrumb / Back-Navigation for Detail Pages

### T6C.2.1 — Create DetailBreadcrumb component

- **Files to create:** `frontend/src/components/DetailBreadcrumb.tsx`
- **What to do:**
  Create a `DetailBreadcrumb` component. Props:

  ```typescript
  interface DetailBreadcrumbProps {
    parentLabel?: string;      // e.g. "ABR – Arbor Realty Trust"
    parentHref?: string;       // e.g. "/stock/ABR"
    screenerHref?: string;     // defaults to "/screener"
    className?: string;
  }
  ```

  Layout:

  ```
  ← Back   ABR – Arbor Realty Trust   Screener
  ```

  - **Back button:** `<button onClick={() => router.back()}>← Back</button>`.
    Use `useRouter` from `next/navigation`. Only show if `window.history.length > 1` (use a client
    `useEffect` to detect this and set a `canGoBack` state — default `true` to avoid flash).
  - **Parent link** (optional, shown only when `parentLabel` and `parentHref` are provided):
    - Separator: a `"/"` or `"·"` in muted color between Back and the parent link.
    - `<Link href={parentHref}>{parentLabel}</Link>` styled as an in-content link
      (blue, hover underline).
  - **Screener pill** (always shown):
    - Separator + `<Link href={screenerHref ?? "/screener"}>Screener</Link>` styled as a subtle
      muted-text link.

  Styling: the whole component is a single `<nav aria-label="breadcrumb">` with
  `flex items-center gap-2 text-sm text-[var(--ds-text-muted)] mb-4`.
  Active/hover links use `text-[var(--ds-text-accent)] hover:underline`.
  Back button: `hover:text-[var(--ds-text-primary)] transition-colors cursor-pointer`.
  Separators: `text-[var(--ds-text-muted)]`.

  This component is a client component (`"use client"`) because it uses `useRouter`.

- **Verification:**
  - TypeScript compiles.
  - Render the component in isolation (e.g., temporarily add to a test page): "← Back", a parent
    link, and "Screener" appear in a single horizontal row.
  - In dark theme, text is readable. In light theme, text is readable.
- **Dependencies:** T6A design token CSS variables must be in place (T6A.2.1 deliverable).

---

### T6C.2.2 — Add DetailBreadcrumb to Security Detail page

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  Import `DetailBreadcrumb` and add it immediately after `<PageShell>` opens and before the hero
  section. Pass it:
  - `parentLabel`: `sec.common_stock_symbol ? `${sec.common_stock_symbol}` + company name from
    the `SecurityDetail` data. Specifically:
    ```tsx
    parentLabel={sec.common_stock_symbol
      ? `${sec.common_stock_symbol}${sec.company_name ? ` – ${sec.company_name.split(" ")[0]}` : ""}`
      : undefined}
    ```
    Wait — the company name on the preferred is the issuer name, not the common stock company name.
    The cleanest label is just the common stock symbol: `parentLabel={sec.common_stock_symbol ?? undefined}`.
    If the security has a company_name, use: `parentLabel={sec.common_stock_symbol
      ? `${sec.common_stock_symbol}` : undefined}`.
    The parent link shows the common stock symbol. Keep it simple: just the ticker symbol is enough
    for traders to recognize the parent.
  - `parentHref`: `sec.common_stock_symbol ? `/stock/${sec.common_stock_symbol}` : undefined`
  - `screenerHref`: `"/screener"`

  Place it inside the existing render, after the `PageShell` open and before the hero `<div>` or
  first `<Card>`. Look for where the hero section begins (around the `HeroSection` function call or
  the first main `<div>` block inside the page return).

  Do **not** remove the existing "common stock" link at line 264 (`{sec.common_stock_symbol} common →`)
  or the "View {common} common stock →" link at line 725 — those are in-content links and remain.
  The breadcrumb is additive navigation context at the top of the page.

- **Verification:**
  - Navigate to any security detail page (e.g., `/security/ABRpA`): a breadcrumb row appears at
    the top reading `← Back  ABR  Screener`.
  - Click "ABR": navigates to `/stock/ABR`.
  - Click "Screener": navigates to `/screener`.
  - Click "← Back": returns to previous page (if arrived from screener, goes back to screener).
  - For a security with no `common_stock_symbol`: breadcrumb shows `← Back  Screener` (no parent link).
- **Dependencies:** T6C.2.1.

---

### T6C.2.3 — Add DetailBreadcrumb to Common Stock page

- **Files to modify:** `frontend/src/app/stock/[symbol]/page.tsx`
- **What to do:**
  Import `DetailBreadcrumb` and add it at the top of the page content (after `PageShell` opens),
  before the hero section. Since the Common Stock page has no "parent" above it (it IS the parent),
  only pass `screenerHref`:

  ```tsx
  <DetailBreadcrumb screenerHref="/screener" />
  ```

  This renders: `← Back   Screener`

  The existing preferred issues table at the bottom of the page already links to individual
  `/security/{symbol}` pages. No changes needed there.

- **Verification:**
  - Navigate to any common stock page (e.g., `/stock/ABR`): a breadcrumb row appears at the
    top reading `← Back  Screener`.
  - Click "← Back": returns to previous page.
  - Click "Screener": navigates to `/screener`.
- **Dependencies:** T6C.2.1.

---

## Phase 3: Cross-Page Linking Audit and Fixes

> For each page, the audit verifies that every navigable element (symbol click, "view all" link,
> ticker chip) is a proper `<Link>` or `<a>` with the correct `href`, correct hover state, and
> correct target. Fixes are made where links are missing, broken, or inconsistent.

### T6C.3.1 — Screener: verify symbol column links to Security Detail

- **Files to modify:** `frontend/src/app/screener/page.tsx`
- **What to do:**
  Currently the `symbol` column in the AG Grid has no `cellRenderer` — it's plain text. Users
  likely do not know they can click a symbol to navigate. Add a custom `cellRenderer` to the symbol
  column definition:

  ```typescript
  {
    colId: "symbol",
    field: "symbol" as const,
    headerName: "Symbol",
    flex: 1,
    minWidth: 90,
    cellClass: (p: CellClassParams<Security>) =>
      p.data?.price_stale ? "text-red-400 font-semibold" : "font-semibold",
    cellRenderer: (params: { value: string }) => {
      if (!params.value) return params.value;
      return `<a href="/security/${params.value}"
                 class="hover:underline cursor-pointer text-blue-600 dark:text-blue-400"
                 onclick="event.stopPropagation()">${params.value}</a>`;
    },
  }
  ```

  Use an HTML string renderer (not a React component renderer) to avoid AG Grid Community edition
  limitations. The `onclick="event.stopPropagation()"` prevents the grid row selection from
  interfering.

  Note: AG Grid Community renders `cellRenderer` strings as innerHTML. This is safe for symbol
  values (which are known uppercase alphanumeric strings from the API).

- **Verification:**
  - Open Screener. Symbol column cells show symbols in blue/underline-on-hover style.
  - Click any symbol: navigates to `/security/{symbol}`.
  - Click works in both dark and light themes (blue color is visible in both).
  - Price-stale rows still show red text (the `text-red-400` class takes precedence in `cellClass`).
- **Dependencies:** T6A design token CSS for `--ds-text-accent` (used as reference; actual class
  is Tailwind blue).

---

### T6C.3.2 — Dashboard: audit and verify all cross-page links

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  Audit every link in the Dashboard page. Based on the source code review, the following links
  already exist and need only style verification:
  - Top movers (gainers, losers, volume): `href="/security/{symbol}"` ✓
  - Upcoming dividends: `href="/security/{symbol}"` ✓
  - Earnings items: `href="/stock/{common_stock}"` ✓
  - Market-moving news ticker chips: `href="/security/{t}"` ✓
  - News section: `href="/security/{sym}"` for tickers ✓
  - "View all" links: `href="/screener?sort=change_pct&order=desc"`, `href="/calendar"`,
    `href="/news"` ✓

  **Fix required:** Confirm that the "View all" / "See more" links in each widget section
  are visible and clearly labeled. Search the Dashboard for any widget section that shows items
  but has no "View all" link. Add a "View all →" `<Link>` for the News section bottom if missing
  (check current implementation around line 1118 — an existing `<Link href="/news">` exists).

  **Style audit:** All ticker/symbol links in the Dashboard currently use inline classes like
  `"text-blue-400 hover:text-blue-300 font-semibold"` (for dark theme) or similar. Verify they
  use consistent styling. Where symbols use ad-hoc color strings, update to use a shared class.
  Define a CSS utility class `ds-link-ticker` in `frontend/src/styles/design-tokens.css` (see
  T6C.5.1) and apply it here in T6C.5.3.

- **Verification:**
  - Open Dashboard. Click a top mover symbol: goes to `/security/{symbol}`.
  - Click an earnings row common stock: goes to `/stock/{symbol}`.
  - Click a news ticker chip: goes to `/security/{symbol}`.
  - Click "View all" in the movers section: goes to screener with sort.
  - Click "View all" in the calendar section: goes to `/calendar`.
  - All clickable symbols have hover state (cursor pointer, color change or underline).
- **Dependencies:** T6C.1.1 through T6C.1.7 (header restructuring complete).

---

### T6C.3.3 — News page: verify ticker chip links

- **Files to modify:** `frontend/src/app/news/page.tsx`
- **What to do:**
  The News page renders ticker chips from `tagged_symbols` and `affected_preferred_tickers`.
  Confirm the following (read the render section, around lines 211, 970, 1019, 1085, 1238 of the
  original source):
  - Tagged symbols (`tagged_symbols` array): each renders as `<Link href="/security/{ticker}">`.
  - Affected tickers (`affected_preferred_tickers`): each renders as `<Link href="/security/{t}">`.
  - Related securities chips: `<Link href="/security/{r.symbol}">`.

  If any of these currently use `<span onClick>` instead of `<Link>`, convert them to `<Link>`.
  The page currently appears to use `<Link>` for most. Verify by checking the rendered HTML in
  the browser (inspect) — links should have `href` attributes, not just `onClick` handlers.

  Add `target="_blank" rel="noopener noreferrer"` to the headline `<a href={item.source_url}>` links
  (the external news source links). Verify these open in a new tab with an external link indicator
  icon (see T6C.5.2 for the external link icon pattern).

- **Verification:**
  - Open News page. Click a ticker chip: navigates to `/security/{symbol}`.
  - Click a news headline link: opens in a new tab.
  - Both work in dark and light themes.
- **Dependencies:** None.

---

### T6C.3.4 — Security Detail: verify all cross-page links

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  Audit Security Detail's internal links. Based on source review:

  1. **Common stock link (hero, line ~264):** `<Link href="/stock/{common_stock_symbol}">` — ✓ exists.
     Verify it is styled as an in-content link (blue, hover underline).

  2. **Related securities links (line ~775):** Currently uses `window.location.href = /security/{symbol}`
     inside an `if (!isCurrent)` block. This is a non-Next.js navigation. Replace with:
     ```typescript
     if (!isCurrent) router.push(`/security/${r.symbol}`);
     ```
     Import `useRouter` from `next/navigation` at the top of the file (may already be imported).

  3. **News ticker chips (line ~970, ~1019):** `<Link href="/security/{t}">` — ✓ exists. Verify style.

  4. **Filings ticker link (line ~1238):** `<Link href="/security/{ticker}">` — ✓ exists. Verify style.

  5. **External SEC filing links:** Filing URLs from FMP link to `sec.gov`. Confirm these have
     `target="_blank" rel="noopener noreferrer"` and an external link indicator (T6C.5.2).

  6. **"View {common} common stock →" link (line ~725-728):** Styled as a blue action link —
     verify it is `<Link>` not `<a>`.

- **Verification:**
  - Open `/security/ABRpA`. Breadcrumb shows "← Back  ABR  Screener".
  - Click "ABR common →" in the hero section: navigates to `/stock/ABR`.
  - In the Related Securities section, click a different series symbol: navigates to that security
    (via router.push, not full page reload).
  - Click an external SEC filing link: opens in a new tab.
- **Dependencies:** T6C.2.2.

---

### T6C.3.5 — Common Stock: verify preferred issues links

- **Files to modify:** `frontend/src/app/stock/[symbol]/page.tsx`
- **What to do:**
  The Common Stock page renders a preferred issues table. Verify each row's symbol cell links to
  `/security/{symbol}`. Based on the source structure (the `PreferredIssue` type and table render),
  look for how symbols are rendered in the table rows:
  - If symbol is plain text: add `<Link href="/security/{issue.symbol}">` wrapping.
  - If symbol is already a `<Link>`: verify correct `href`.

  Also verify the page renders a `<Link href="/screener?common_stock={symbol}">` or similar
  "View in Screener" action — if not present, add one as a secondary action in the page header
  or near the preferred issues section heading. Use:
  ```tsx
  <Link href={`/screener?common_stock=${symbol}`} className="text-sm text-[var(--ds-text-accent)] hover:underline">
    View all in Screener →
  </Link>
  ```
  (The `common_stock` query param filter is already supported by the screener's `buildGroupPrefilters`
  function in `screener/page.tsx`.)

- **Verification:**
  - Open `/stock/ABR`. Preferred issues table shows symbol column.
  - Click any preferred symbol: navigates to `/security/{symbol}`.
  - "View all in Screener →" link present near the preferred issues section.
- **Dependencies:** T6C.2.3.

---

### T6C.3.6 — Calendar: verify symbol links

- **Files to modify:** `frontend/src/app/calendar/page.tsx`
- **What to do:**
  The Calendar page shows dividend and earnings events. Audit how symbols are rendered:

  **Dividend tab:** Each event has a `symbol`. Verify it renders as
  `<Link href="/security/{event.symbol}">` (not plain text or `<span onClick>`).

  **Earnings tab:** Each event has a `common_stock_symbol` and `preferred_symbols` array.
  - `common_stock_symbol`: should link to `/stock/{common_stock_symbol}`.
  - `preferred_symbols`: each should link to `/security/{symbol}`.
  - If these are currently plain text or unstyled, add proper `<Link>` wrappers.

- **Verification:**
  - Open Calendar. Click a dividend symbol: navigates to `/security/{symbol}`.
  - In the Earnings tab, click a common stock: navigates to `/stock/{symbol}`.
  - Click a preferred symbol chip in earnings: navigates to `/security/{symbol}`.
- **Dependencies:** None.

---

### T6C.3.7 — ETF Holdings: verify holding row symbol links

- **Files to modify:** `frontend/src/app/etf-holdings/page.tsx`
- **What to do:**
  The ETF Holdings page renders a holdings table with a `symbol` column. Verify each row's symbol
  is a `<Link href="/security/{holding.symbol}">`. The `HoldingRow` type has `symbol: string` and
  `company_name: string`.

  The holdings table may render symbol as plain text. If so, wrap in:
  ```tsx
  <Link href={`/security/${holding.symbol}`} className="font-semibold hover:underline text-[var(--ds-text-accent)]">
    {holding.symbol}
  </Link>
  ```

  Note: the ETF Holdings page is auth-gated (`RequireAuth`). The link behavior is the same for
  authenticated users.

- **Verification:**
  - Log in. Open ETF Holdings. Click any symbol in the holdings table: navigates to
    `/security/{symbol}`.
- **Dependencies:** None.

---

### T6C.3.8 — Groups: verify row-click links to filtered screener

- **Files to modify:** `frontend/src/app/groups/page.tsx`
- **What to do:**
  The Groups page uses `useRouter` and row click navigates to the screener with a filter. Based on
  source, it uses `router.push(...)` in a row click handler. Verify this is working correctly by
  checking the route being pushed — it should be `/screener?{group_dimension}={group_value}`.

  The screener's `buildGroupPrefilters` function (in `screener/page.tsx`) reads query params to
  pre-filter the grid. Confirm the param names match between what Groups pushes and what the
  Screener reads.

  Add a visible affordance that rows are clickable: add `cursor-pointer` class to table rows
  and a subtle `hover:bg-[var(--ds-bg-card-elevated)]` state if not already present.

- **Verification:**
  - Open Groups. Select "Sector" dimension. Click a row (e.g., "Financials").
  - Navigates to Screener with `sector=Financials` pre-filter applied (grid shows only Financials).
  - Row hover shows pointer cursor and subtle background change.
- **Dependencies:** None.

---

### T6C.3.9 — Maps: confirm tile links (no change expected, verify only)

- **Files to modify:** `frontend/src/components/maps/CommonStockTreemap.tsx` (verify only)
- **What to do:**
  The Maps treemap already uses `<Link href="/stock/{stock.common_stock_symbol}">` for each tile
  (confirmed at line 465-467 of `CommonStockTreemap.tsx`). No code change needed.

  Verify that:
  - Hovering a tile shows pointer cursor.
  - Clicking a tile navigates to `/stock/{symbol}`.
  - The tooltip (if shown) correctly displays the company name and symbol.

- **Verification:**
  - Open Maps. Click any colored tile: navigates to `/stock/{symbol}`.
  - Cursor shows pointer on hover.
- **Dependencies:** None (read-only verification).

---

### T6C.3.10 — Portfolio: verify holding symbol links

- **Files to modify:** `frontend/src/app/portfolio/page.tsx`
- **What to do:**
  The Portfolio page renders holdings with symbols. Based on source (lines 725, 848):
  - Line 725: `<Link href="/security/{holding.symbol}">` — ✓
  - Line 848: `<Link href="/security/{item.symbol}">` — ✓

  Verify both are styled as ticker links (blue, hover underline). If they are plain unstyled
  `<Link>` tags, add the `ds-link-ticker` class (defined in T6C.5.1) when it is available.

  Also check: the Portfolio page has no direct link to the Yield Calculator (these are grouped
  in the nav but there's no in-page shortcut). Add a "Calculate yield →" link next to a holding
  row, or as a page-level action button, that links to `/yield-calculator?symbol={holding.symbol}`.
  The Yield Calculator page accepts `symbol` via search params.

  Look at the portfolio holdings table (`PortfolioHolding` type, line ~46). In the holding row
  action cell (if there is one) or at the end of the holding row, add:
  ```tsx
  <Link href={`/yield-calculator?symbol=${holding.symbol}`}
        className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-accent)] hover:underline ml-2">
    Calc →
  </Link>
  ```

- **Verification:**
  - Open Portfolio. Click a holding symbol: navigates to `/security/{symbol}`.
  - Click "Calc →" next to a holding: navigates to `/yield-calculator?symbol={symbol}` and the
    Yield Calculator pre-loads that symbol.
- **Dependencies:** None.

---

### T6C.3.11 — SEC Filings: verify external links and ticker links

- **Files to modify:** `frontend/src/app/sec-filings/page.tsx`
- **What to do:**
  The SEC Filings page (`/sec-filings`) shows a search box and results table with impact badges.
  The page is not in the navigation source we read directly, but follows the same patterns.

  Read `frontend/src/app/sec-filings/page.tsx` and audit:
  1. **Filing headline/URL link:** Should be `<a href={filing.url} target="_blank" rel="noopener noreferrer">`.
     Add the external link indicator (T6C.5.2 pattern).
  2. **Ticker symbol in results:** Should be `<Link href="/security/{ticker}">`.
  3. **If ticker links are missing:** add them.

- **Verification:**
  - Open SEC Filings. Click a filing link: opens in a new tab (external SEC URL).
  - Click a ticker symbol in the results: navigates to `/security/{symbol}`.
- **Dependencies:** None.

---

### T6C.3.12 — Yield Calculator: verify load-from-symbol link and screener integration

- **Files to modify:** `frontend/src/app/yield-calculator/page.tsx`
- **What to do:**
  The Yield Calculator accepts a `symbol` query param. Verify:
  1. When the page loads with `?symbol=ABRpA` in the URL, the calculator pre-loads that symbol's
     data (look for `useSearchParams` usage in the file — it already imports it at line 15).
  2. If the symbol loads correctly, add a `<Link href="/security/{loadedSymbol}">` near the loaded
     symbol name so users can jump to the Security Detail.
  3. The "Security Detail" link should only render when a symbol is loaded.

- **Verification:**
  - Navigate to `/yield-calculator?symbol=ABRpA`: the calculator pre-fills with ABRpA data.
  - A "View ABRpA detail →" link appears and navigates to `/security/ABRpA`.
- **Dependencies:** T6C.3.10 (Portfolio adds the link here from its "Calc →" shortcut).

---

## Phase 4: Active States, Link Styling, and Search Refinements

### T6C.4.1 — Define and document link style classes (ds-link utilities)

- **Files to modify:** `frontend/src/styles/design-tokens.css`
- **What to do:**
  Add the following CSS utility classes to the design-tokens stylesheet. These will be the
  canonical link styles used across all pages:

  ```css
  /* Navigation links are handled by Header.tsx Tailwind classes directly */

  /* In-content links: body text, descriptions, within card text */
  .ds-link {
    color: var(--ds-text-accent);
    text-decoration: none;
    transition: opacity 0.15s;
  }
  .ds-link:hover {
    text-decoration: underline;
    opacity: 0.85;
  }

  /* Ticker/symbol links: the most clicked links in the app */
  .ds-link-ticker {
    font-weight: 600;
    font-family: var(--font-geist-mono), ui-monospace, monospace;
    color: var(--ds-text-accent);
    text-decoration: none;
    transition: opacity 0.15s;
  }
  .ds-link-ticker:hover {
    text-decoration: underline;
    opacity: 0.85;
  }

  /* External links: indicate they open a new tab */
  .ds-link-external {
    color: var(--ds-text-accent);
    text-decoration: none;
    transition: opacity 0.15s;
  }
  .ds-link-external::after {
    content: " ↗";
    font-size: 0.7em;
    vertical-align: super;
    opacity: 0.6;
  }
  .ds-link-external:hover {
    text-decoration: underline;
    opacity: 0.85;
  }

  /* Muted navigation anchor: breadcrumb, "View all", section footer links */
  .ds-link-muted {
    color: var(--ds-text-muted);
    text-decoration: none;
    font-size: 0.875rem;
    transition: color 0.15s;
  }
  .ds-link-muted:hover {
    color: var(--ds-text-accent);
    text-decoration: underline;
  }
  ```

  Note: `var(--ds-text-accent)` must be defined as part of T6A.2.1 deliverables. Confirm the
  variable name matches what T6A actually defined. If the variable name differs, use the correct
  T6A variable name.

- **Verification:**
  - Build passes.
  - In DevTools: on any page, apply `class="ds-link"` to an element and confirm blue/accent color
    and underline on hover.
  - In dark theme: accent color is the appropriate blue. In light theme: same.
- **Dependencies:** T6A.2.1 (design tokens defined).

---

### T6C.4.2 — Apply ds-link-ticker to symbol links across high-traffic pages

- **Files to modify:**
  - `frontend/src/app/page.tsx` (Dashboard)
  - `frontend/src/app/news/page.tsx` (News)
  - `frontend/src/app/calendar/page.tsx` (Calendar)
  - `frontend/src/app/etf-holdings/page.tsx` (ETF Holdings)
  - `frontend/src/app/portfolio/page.tsx` (Portfolio)
- **What to do:**
  Replace ad-hoc ticker link classes with `ds-link-ticker` in each file. For each symbol `<Link>`
  found in the audit steps above (T6C.3.2 through T6C.3.10), update the `className` to include
  `"ds-link-ticker"`.

  Do this page by page. For each page:
  1. `grep` the file for `href="/security/` and `href="/stock/`.
  2. For each `<Link>` found, check its current className.
  3. If it uses ad-hoc color classes like `text-blue-400 hover:text-blue-300 font-semibold`, replace
     with `ds-link-ticker`.
  4. If it already has the correct styling or no styling, add `ds-link-ticker`.

  This step should be conservative: only change `className` on `<Link>` tags for security/stock
  hrefs. Do not change button styles, badge styles, or non-link elements.

- **Verification:**
  - Open Dashboard, News, Calendar, ETF Holdings, Portfolio in both dark and light themes.
  - Symbol/ticker links are visually consistent: monospace-ish font weight, blue accent color,
    underline on hover.
  - No regression in data display (the class change only affects `<Link>` visual styling).
- **Dependencies:** T6C.4.1.

---

### T6C.4.3 — Apply ds-link-external to external links

- **Files to modify:**
  - `frontend/src/app/news/page.tsx`
  - `frontend/src/app/sec-filings/page.tsx`
  - `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  External links (news headlines linking to source_url, SEC filing links to sec.gov) should:
  1. Have `target="_blank" rel="noopener noreferrer"` (if not already present — verify in T6C.3.3
     and T6C.3.11).
  2. Use class `ds-link-external` which adds the `↗` indicator via CSS `::after`.

  For each file:
  - Find all `<a href={...} target="_blank">` elements.
  - Add `className="ds-link-external"` (or append to existing className).
  - Confirm `rel="noopener noreferrer"` is present.

- **Verification:**
  - Open News. Hover a headline link: small `↗` indicator appears after the text.
  - Click a headline: opens in new tab.
  - Open SEC Filings. Filing links show `↗` and open in new tab.
  - Security Detail: external SEC links show `↗`.
- **Dependencies:** T6C.4.1.

---

### T6C.4.4 — Verify and document active nav state across all 16 routes

- **Files to modify:** None (verification only, but fix any gaps found).
- **What to do:**
  Navigate to each of the 16 routes and verify which nav item is active:

  | Route | Expected active nav item |
  |-------|--------------------------|
  | `/` | Home |
  | `/screener` | Screener |
  | `/screener?sector=Financials` | Screener |
  | `/etf-holdings` | ETF Holdings |
  | `/news` | News |
  | `/sec-filings` | SEC Filings |
  | `/calendar` | Calendar |
  | `/portfolio` | Portfolio |
  | `/maps` | Screener (promoted, via SECONDARY_PAGE_PARENTS) |
  | `/groups` | Screener (promoted) |
  | `/yield-calculator` | Portfolio (promoted) |
  | `/security/[symbol]` | None (no item active) |
  | `/stock/[symbol]` | None (no item active) |
  | `/admin` | None (admin is in user dropdown) |
  | `/profile` | None (profile is in user dropdown) |
  | `/login` | None |
  | `/register` | None |

  If any route has an incorrect active state (wrong item highlighted, or an item highlighted when
  it should not be), fix `isLinkActive` in `Header.tsx`.

- **Verification:**
  - Navigate each route. Active state matches the table above.
  - At most ONE primary nav item is highlighted on any page.
- **Dependencies:** T6C.1.6.

---

### T6C.4.5 — Search bar keyboard shortcut documentation (verify existing behavior)

- **Files to modify:** `frontend/src/components/GlobalSearch.tsx` (minor, if shortcut missing)
- **What to do:**
  The GlobalSearch component currently has no keyboard shortcut (e.g., `/` or `Cmd+K`) to focus
  the search bar from anywhere on the page. Add a global `keydown` listener that focuses the search
  input when `/` is pressed (and the cursor is not already in an input/textarea):

  ```typescript
  useEffect(() => {
    const handleSlash = (e: KeyboardEvent) => {
      if (e.key !== "/" ) return;
      const tag = (e.target as HTMLElement).tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if ((e.target as HTMLElement).isContentEditable) return;
      e.preventDefault();
      inputRef.current?.focus();
    };
    document.addEventListener("keydown", handleSlash);
    return () => document.removeEventListener("keydown", handleSlash);
  }, []);
  ```

  Also add a placeholder hint: change `placeholder="Search symbol or name…"` to
  `placeholder="Search symbol or name… (/)"` so users discover the shortcut.

- **Verification:**
  - On any page (not in a text input), press `/`: the search bar receives focus.
  - While typing in a form input, pressing `/` does NOT trigger the search focus.
  - Placeholder text shows "Search symbol or name… (/)".
- **Dependencies:** T6C.1.5.

---

### T6C.4.6 — Final smoke test: full navigation flow (Phase 4 sign-off)

- **Files to modify:** None.
- **What to do:**
  Perform the following end-to-end navigation flows and confirm each step works:

  **Flow A: Screener → Security Detail → Common Stock → Back to Screener**
  1. Open `/screener`. Click a symbol in the grid.
  2. Security Detail opens. Breadcrumb shows `← Back  {parent}  Screener`.
  3. Click parent symbol in breadcrumb: opens Common Stock.
  4. Common Stock shows `← Back  Screener`. Click "Screener": returns to `/screener`.

  **Flow B: Dashboard → News → Security Detail → Back**
  1. Open `/`. Click a ticker chip in the news section.
  2. Security Detail opens.
  3. Click `← Back`: returns to Dashboard.

  **Flow C: Maps → Common Stock → Preferred Issue**
  1. Open `/maps` via Screener ▾ dropdown. Screener nav item is highlighted.
  2. Click a treemap tile: opens `/stock/{symbol}`.
  3. Click a preferred issue in the table: opens `/security/{symbol}`.

  **Flow D: Portfolio → Yield Calculator**
  1. Open `/portfolio`. Click "Calc →" on any holding.
  2. Yield Calculator opens with symbol pre-loaded. "Portfolio" nav item is active.
  3. Click "View {symbol} detail →": opens Security Detail.

  **Flow E: Search bar**
  1. Press `/` on any page: search bar focuses.
  2. Type "ABR": autocomplete shows results.
  3. Press Enter: navigates to first result.
  4. Type "xxxxxyyy" (no results): "No matching securities found" message appears.

  **Flow F: Admin link**
  1. Log in as admin. Open user dropdown: Admin link visible.
  2. Log in as non-admin. Open user dropdown: Admin link NOT visible.

- **Verification:**
  All flows complete without errors. No broken links, no JavaScript console errors related to
  navigation.
- **Dependencies:** All previous steps in Phases 1-4 complete.

---

## Appendix: File Change Summary

| File | Changes |
|------|---------|
| `frontend/src/components/Header.tsx` | Nav config restructure, 3-zone layout, NavDropdown integration, isLinkActive promotion, admin link to user dropdown |
| `frontend/src/components/NavDropdown.tsx` | New file: click-to-open dropdown nav component |
| `frontend/src/components/DetailBreadcrumb.tsx` | New file: back button + parent context + screener anchor |
| `frontend/src/components/GlobalSearch.tsx` | Width/sizing, no-results state, "/" keyboard shortcut, placeholder update |
| `frontend/src/styles/design-tokens.css` | Add ds-link, ds-link-ticker, ds-link-external, ds-link-muted utilities |
| `frontend/src/app/page.tsx` | Apply ds-link-ticker to symbol links |
| `frontend/src/app/screener/page.tsx` | Add cellRenderer to symbol column for navigation |
| `frontend/src/app/security/[symbol]/page.tsx` | Add DetailBreadcrumb, fix related-securities router.push, external link classes |
| `frontend/src/app/stock/[symbol]/page.tsx` | Add DetailBreadcrumb, verify preferred issue links, add "View all in Screener" |
| `frontend/src/app/news/page.tsx` | Verify ticker chip links, external link attributes and class |
| `frontend/src/app/calendar/page.tsx` | Verify/add symbol links for dividend and earnings events |
| `frontend/src/app/etf-holdings/page.tsx` | Verify/add symbol links in holdings table |
| `frontend/src/app/groups/page.tsx` | Verify row-click nav, add cursor-pointer affordance |
| `frontend/src/app/portfolio/page.tsx` | Apply ds-link-ticker, add "Calc →" link to yield calculator |
| `frontend/src/app/yield-calculator/page.tsx` | Add "View detail →" link when symbol loaded |
| `frontend/src/app/sec-filings/page.tsx` | Verify/add ticker links, external link attributes and class |

---

## Appendix: Design Decisions Log

| Decision | Rationale |
|----------|-----------|
| Click-to-open dropdown (not hover) | Avoids accidental activation during normal mouse movement; consistent with existing user Account dropdown |
| 7 primary nav items (not 6) | ETF Holdings is high-value content that warrants a top-level slot; only Maps, Groups, Yield Calculator are grouped |
| Screener ▾ groups Maps and Groups | Both are analysis views that start from screener data; grouping them makes the relationship explicit |
| Portfolio ▾ groups Yield Calculator | Yield Calculator is a tool used alongside portfolio analysis; pairing them is natural |
| Parent context link (not full breadcrumb) | Traders navigate non-linearly; a simple parent link + back button covers the real need without UI complexity |
| `← Back` uses `router.back()` | Preserves scroll position and filter state in the referring page |
| No active state on detail pages | Security Detail and Common Stock are reached from many contexts; highlighting any single parent nav item would be misleading |
| Admin link in user dropdown | Reduces visual clutter for the majority of users; admin is a power-user feature, not primary navigation |
| Search bar as flex-1 element | Guarantees it gets remaining space after nav items and controls; never squished regardless of viewport width |
| `ds-link-ticker` monospace class | Ticker symbols are short identifiers; monospace treatment makes them scan better in tables and text |
