# Track 6G: Mobile & Responsive Basics — Execution Plan

> **Scope:** Add minimum viable responsive support across all 16 pages. This is not a mobile-first
> redesign — it is a "don't break on smaller screens" pass for beta launch.
>
> **Prerequisites:** Tracks 6A (Design System), 6B (Page Layouts), 6C (Navigation), 6D (Error/Loading),
> 6E (Theme), 6F (Onboarding) must all be complete before starting 6G.
>
> **Key constraint:** Use Tailwind responsive prefixes (`sm:`, `md:`, `lg:`) only. No raw CSS media
> queries. No duplicate component trees for mobile vs desktop. No business logic changes.

---

## Breakpoint Reference

| Prefix | Min-width | Target Device |
|--------|-----------|---------------|
| _(none)_ | 0px | Mobile (320–639px) |
| `sm:` | 640px | Large mobile / small tablet |
| `md:` | 768px | Tablet |
| `lg:` | 1024px | Desktop |
| `xl:` | 1280px | Wide desktop |

All current layouts are desktop-only. Work is adding `sm:` and `md:` behavior to every layout that
currently only responds at `lg:` or `xl:`, and ensuring the base (mobile) styles don't overflow.

---

## Verification Protocol (all steps)

Every step must be verified at three widths before marking complete:

| Width | Simulates | DevTools preset |
|-------|-----------|-----------------|
| 375px | iPhone SE / typical Android | "iPhone SE" or custom |
| 768px | iPad portrait | "iPad Mini" or custom |
| 1280px | Standard desktop | Desktop or custom |

Use Chrome or Firefox DevTools responsive mode. Load the page with **real data** (logged in, with
actual securities/portfolio data populated). Check both dark and light themes.

---

## Phase 1: Mobile Header & Hamburger Menu

The header is the single highest-impact change. At every breakpoint below `lg:` (1024px), the
full desktop nav (7 links + search + controls) does not fit in one row.

### T6G.1.1 — Create `MobileMenu` component (slide-in panel)

- **Files to create:** `frontend/src/components/MobileMenu.tsx`
- **What to do:**
  Create a new `MobileMenu` component. It receives `isOpen: boolean` and `onClose: () => void` as
  props. When `isOpen` is true it renders a full-height slide-in panel from the left (or top — see
  layout below). When `isOpen` is false, render nothing (not `display:none` — unmount for
  accessibility).

  **Panel layout (top-to-bottom):**
  1. **Header row:** Logo text "Preferred Stock Trader" on the left, close button (`×`) on the right.
     The close button must be `min-w-[44px] min-h-[44px]` (touch target).
  2. **Nav links:** Import `NAV_CONFIG` from `Header.tsx`. Render each item. For items with
     `subItems`, render the parent label (not a link, just a heading) followed by each sub-item as
     an indented link. Do NOT use the `NavDropdown` component here — nested dropdowns inside a
     mobile menu are bad UX. Instead render them as a flat indented list.
  3. **Divider**
  4. **Search:** Render `GlobalSearch` here without the `min-w-[340px]` constraint (override with
     `w-full`). Wrap `GlobalSearch` in a `<div className="w-full px-4">`.
  5. **Divider**
  6. **Theme toggle:** Row with label "Theme" and `ThemeToggle` on the right.
  7. **Auth controls:** If authenticated: show username, Profile link, Admin link (if admin),
     Logout button. If unauthenticated: Login and Register links (full-width buttons). These
     duplicate the desktop controls — that is intentional. The mobile menu is a self-contained
     navigation surface.

  **Panel styling:**
  ```
  fixed inset-y-0 left-0 z-50 w-72 max-w-[85vw]
  flex flex-col
  bg-[var(--ds-bg-card)] border-r border-[var(--ds-border-muted)]
  overflow-y-auto
  transition-transform duration-200
  translate-x-0 (open) / -translate-x-full (closed — but use unmount instead)
  ```

  **Backdrop:** Render a semi-transparent backdrop `div` behind the panel:
  ```
  fixed inset-0 z-40 bg-black/40
  ```
  Clicking the backdrop calls `onClose`.

  **Close behaviors:**
  - Close button in panel header
  - Clicking backdrop
  - Any nav link click (pass `onClick={onClose}` to every `<Link>`)
  - `Escape` key (`useEffect` with `keydown` listener, only active when `isOpen`)
  - Route change (`useEffect` on `usePathname()` that calls `onClose`)

  **Touch target rule:** All nav links inside the panel must have `py-3` (minimum ~44px height with
  text). Buttons must be `min-h-[44px]`.

  **Accessibility:** The panel `div` should have `role="dialog"` and `aria-modal="true"`. The close
  button has `aria-label="Close navigation menu"`. The backdrop has `aria-hidden="true"`.

- **Verification:**
  - `npm --prefix frontend run build` passes with no TypeScript errors.
  - At 375px: panel renders at 72vw max-85vw, all nav links visible, close button closes panel.
  - At 768px: panel works identically.
  - At 1280px: component is not rendered (not visible, not in DOM — see T6G.1.3 which controls
    when it mounts).
  - Test in both dark and light themes.
- **Dependencies:** Track 6C must be complete (`NAV_CONFIG` exported from `Header.tsx`).

---

### T6G.1.2 — Update `GlobalSearch` to remove fixed minimum width

- **Files to modify:** `frontend/src/components/GlobalSearch.tsx`
- **What to do:**
  The input currently has `min-w-[340px]` and `focus:min-w-[380px]`. These fixed minimums cause
  overflow on viewports below ~380px.

  Change the input's width classes:
  - Remove `min-w-[340px]` and `focus:min-w-[380px]`
  - Keep `max-w-[520px]` and `w-full`
  - The input wrapper `div` already has `relative w-full` — the input should fill it

  The search dropdown (`ul` elements) already has `w-full` — leave those unchanged. Remove only
  `min-w-[280px]` from the dropdown `ul` classes to prevent overflow on 320px screens. (The dropdown
  will fill the container width, which is sufficient.)

  After this change, `GlobalSearch` is fully fluid and renders correctly at any width ≥ 200px.
  The header search zone controls the width context.

- **Verification:**
  - At 375px (in mobile menu context): input fills the available width, no horizontal overflow.
  - At 1280px (in desktop header): input still fills the `flex-1` search zone, appearance unchanged.
  - Keyboard navigation (arrow keys, Enter, Escape) still works.
  - Search results dropdown appears correctly at all three widths.
- **Dependencies:** T6G.1.1 (GlobalSearch will be used inside MobileMenu).

---

### T6G.1.3 — Update `Header.tsx` to show hamburger on mobile/tablet

- **Files to modify:** `frontend/src/components/Header.tsx`
- **What to do:**
  Add hamburger button and mobile menu state. The breakpoint for collapsing is `lg:` (1024px):
  below 1024px → hamburger menu; at 1024px+ → full desktop header.

  **Changes to `Header.tsx`:**

  1. Add state: `const [mobileMenuOpen, setMobileMenuOpen] = useState(false)`.

  2. Import `MobileMenu` from `./MobileMenu`.

  3. **Hamburger button:** Render in the header's controls zone, visible only below `lg:`:
     ```tsx
     <button
       type="button"
       onClick={() => setMobileMenuOpen(true)}
       className="flex items-center justify-center rounded-lg p-2 min-w-[44px] min-h-[44px]
                  text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]
                  hover:bg-[var(--ds-bg-card-elevated)] lg:hidden"
       aria-label="Open navigation menu"
       aria-expanded={mobileMenuOpen}
     >
       {/* Three-line hamburger icon */}
       <svg className="h-5 w-5" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
         <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h16" />
       </svg>
     </button>
     ```

  4. **Hide desktop nav and search on mobile:** Wrap the nav zone and search zone in a `hidden
     lg:flex` container:
     ```tsx
     {/* Desktop nav + search — hidden below lg */}
     <div className="hidden lg:flex lg:flex-1 lg:items-center lg:gap-4">
       {/* Nav zone */}
       <nav …> … </nav>
       {/* Search zone */}
       <div className="flex min-w-[320px] flex-1 justify-center">
         <GlobalSearch />
       </div>
     </div>
     ```
     The ThemeToggle and auth controls remain visible on desktop in the controls zone (right side).
     On mobile, those controls are hidden — they move inside `MobileMenu`.

     Adjust the controls zone:
     ```tsx
     <div className="flex shrink-0 items-center gap-2">
       {/* ThemeToggle hidden on mobile — available in hamburger menu */}
       <div className="hidden lg:block">
         <ThemeToggle />
       </div>
       {/* Auth buttons hidden on mobile — available in hamburger menu */}
       <div className="hidden lg:flex lg:items-center lg:gap-2">
         {/* existing auth controls */}
       </div>
       {/* Hamburger — only on mobile/tablet */}
       {/* hamburger button rendered here (step 3 above) */}
     </div>
     ```

  5. **Render MobileMenu conditionally:**
     ```tsx
     {mobileMenuOpen && (
       <MobileMenu isOpen={mobileMenuOpen} onClose={() => setMobileMenuOpen(false)} />
     )}
     ```
     Place this outside the `<header>` element (after it, as a sibling in the fragment returned
     by the component), so the fixed-positioned panel renders over the page content correctly.

  6. **Body scroll lock while menu is open:** Add a `useEffect` that sets
     `document.body.style.overflow = 'hidden'` when `mobileMenuOpen` is true, and restores it when
     false or on cleanup. This prevents background scroll while the panel is open.

  **Header layout at different breakpoints after this change:**
  - Mobile (< 1024px): `[Logo]` ··· `[Hamburger button]`
  - Desktop (≥ 1024px): `[Logo] [Nav links] [Search] [ThemeToggle] [Account/Login]`

  The logo remains visible at all breakpoints. Keep the two-row header layout from Track 6C only
  if the logo row is needed; otherwise collapse to a single row since nav is hidden on mobile.
  Review whether the two-row structure (logo row + nav row) from Track 6C still makes sense — on
  mobile, a single row with `[Logo] [Hamburger]` is more compact. If the Track 6C header uses a
  two-row `flex-col` structure, change to:
  ```tsx
  {/* Single row on mobile, two rows on desktop — or just make it one row with flex-wrap */}
  <div className="flex w-full items-center justify-between gap-4 px-4 py-3 lg:px-6">
    {/* Logo always visible */}
    {/* Desktop nav+search: hidden lg:flex */}
    {/* Controls: hamburger on mobile, full controls on desktop */}
  </div>
  ```

- **Verification:**
  - At 375px: header shows logo + hamburger button only. Tapping hamburger opens the MobileMenu
    panel. All nav links accessible. Search accessible. Theme toggle accessible. Auth accessible.
  - At 768px: same as 375px (hamburger menu, no desktop nav).
  - At 1024px: hamburger button hidden. Full desktop header: nav links + search + controls visible.
  - At 1280px: full desktop header, unchanged from Track 6C output.
  - Panel closes on: link click, backdrop click, Escape, route change.
  - Body scroll is locked while panel is open; restored on close.
  - No horizontal overflow at 375px.
- **Dependencies:** T6G.1.1, T6G.1.2.

---

### T6G.1.4 — Add viewport meta tag (if not already present)

- **Files to modify:** `frontend/src/app/layout.tsx`
- **What to do:**
  Verify that `<meta name="viewport" content="width=device-width, initial-scale=1" />` is present
  in the `<head>`. Next.js 13+ App Router adds this by default via `Metadata`, but confirm it is
  not overridden or missing.

  If missing, add to the `metadata` export in `layout.tsx`:
  ```typescript
  export const metadata: Metadata = {
    title: "Preferred Stock Trader",
    description: "Preferred stock analytics and screening platform.",
    viewport: "width=device-width, initial-scale=1",
  };
  ```
  Or as a `<meta>` tag directly in the `<head>` JSX block that already exists in `layout.tsx`.

  Also verify the `<html>` element does not have any fixed width or overflow style.

- **Verification:**
  - Open Chrome DevTools → Elements → `<head>`. Confirm viewport meta is present.
  - At 375px, the page renders at 375px logical width (not zoomed out to show desktop layout).
- **Dependencies:** None.

---

## Phase 2: Global Responsive Utilities

These are small cross-cutting fixes that affect multiple pages. Complete all of these before
moving to individual page passes.

### T6G.2.1 — Verify page-shell horizontal padding at all breakpoints

- **Files to check/modify:** `frontend/src/styles/design-tokens.css`, any `PageShell` component
  created in Track 6B
- **What to do:**
  The design tokens already define responsive page padding via CSS custom properties:
  ```css
  --ds-page-px: 1rem;      /* mobile default */
  /* sm: 1.5rem */
  /* lg: 2rem */
  ```
  These are applied via `@media` blocks in `design-tokens.css`. Verify that whatever `PageShell`
  component Track 6B created actually uses `px-[var(--ds-page-px)]` (or the equivalent Tailwind
  arbitrary value). If it uses hardcoded `px-6` or `px-8`, replace with the token.

  If there is no `PageShell` component and pages use individual `px-*` classes, identify the 3
  most common page wrapper patterns and document them for consistent application in later steps.
  The standard pattern should be:
  ```tsx
  <main className="mx-auto w-full max-w-[var(--ds-max-content)] px-[var(--ds-page-px)] py-[var(--ds-page-py)]">
  ```
  For wide pages (screener, etf-holdings), use `--ds-max-content-wide`.

- **Verification:**
  - At 375px: page content has `~16px` horizontal padding (1rem). No content touches the screen edge.
  - At 768px: page content has `~24px` horizontal padding (1.5rem).
  - At 1280px: page content has `~32px` horizontal padding (2rem).
- **Dependencies:** Track 6A and 6B must be complete.

---

### T6G.2.2 — Add `overflow-x: hidden` guard to root layout body

- **Files to modify:** `frontend/src/app/layout.tsx`
- **What to do:**
  Add `overflow-x-hidden` to the `<body>` element's className. This prevents any stray element
  from causing a horizontal scrollbar at the page level on mobile. Individual containers (tables,
  AG Grid) will still be horizontally scrollable within their own `overflow-x-auto` wrappers.

  Change:
  ```tsx
  <body className={`${geistSans.variable} ${geistMono.variable} min-h-screen bg-[var(--ds-bg-page)] text-[var(--ds-text-primary)] transition-colors`}>
  ```
  To:
  ```tsx
  <body className={`${geistSans.variable} ${geistMono.variable} min-h-screen overflow-x-hidden bg-[var(--ds-bg-page)] text-[var(--ds-text-primary)] transition-colors`}>
  ```

- **Verification:**
  - At 375px on every page: no horizontal scrollbar appears at the page level.
  - Tables and AG Grid that need horizontal scroll still scroll within their containers.
- **Dependencies:** None.

---

### T6G.2.3 — Audit touch target sizes on interactive elements

- **Files to check:** All UI components in `frontend/src/components/ui/`
- **What to do:**
  Review `Button.tsx`, `Badge.tsx` (if interactive), and any icon buttons used across pages.
  The `sm` size button is often used as a compact icon button. Ensure the `sm` variant has at
  minimum `min-h-[44px]` or `py-2.5` to meet Apple HIG / WCAG 2.5.5 touch target guidance.

  Specifically:
  - `Button` size `sm`: Change `py-1` → `py-2 min-h-[44px]` if it falls below 44px rendered height.
    Check the actual rendered height (text size + padding). If `text-xs` + `py-1` = ~28px, fix it.
    Acceptable fix: `sm` button gets `min-h-[44px]` without changing visual padding (use
    `min-h-[44px] flex items-center`).
  - Any `<button>` with only an icon (no text): ensure it has `min-w-[44px] min-h-[44px]`.
    Example: ThemeToggle, close buttons, sort icons in table headers.
  - Table column sort buttons in Track 6B table components: if they are `<button>` elements with
    small padding, add `min-h-[44px]` or accept the desktop-only touch target for data-heavy tables.

  **Note:** This is a best-effort pass. Data tables (screener, etf-holdings) have many sort
  buttons that cannot realistically be made 44px tall without inflating row height. Exempt table
  header sort buttons from this requirement and focus on primary navigation and action buttons.

- **Verification:**
  - At 375px: primary action buttons (Add, Save, Load, Logout, Login, Register) have visible tap
    targets ≥ 44px height.
  - Hamburger button is ≥ 44px (already specified in T6G.1.3).
  - Mobile menu nav links have ≥ 44px tap height (`py-3` on text-sm = ~44px).
- **Dependencies:** Track 6A (Button component must exist).

---

## Phase 3: Dashboard and Detail Page Layouts

### T6G.3.1 — Dashboard: add `md:` breakpoints to widget rows

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  The Dashboard has several grid rows that jump directly from 1-column to `lg:` or `xl:` with
  no `md:` step. Fix each:

  **Row: Benchmark Charts (`grid grid-cols-1 sm:grid-cols-3`)**
  Already responsive — leave unchanged.

  **Row: Top Movers (`grid grid-cols-1 lg:grid-cols-3`)**
  Change to: `grid grid-cols-1 md:grid-cols-3`
  At 768px, three mover cards (Gainers/Losers/Volume) side by side is appropriate.

  **Row: Upcoming Events + Ex-Dividend (`grid grid-cols-1 lg:grid-cols-2`)**
  Change to: `grid grid-cols-1 md:grid-cols-2`
  Two-column layout works at tablet.

  **Row: Market Context (`grid grid-cols-1 lg:grid-cols-[2fr_1fr]`)**
  Change to: `grid grid-cols-1 md:grid-cols-[2fr_1fr]`
  The asymmetric split works at 768px.

  **Row: News section (`grid grid-cols-1 xl:grid-cols-[1fr_2fr]`)**
  Change to: `grid grid-cols-1 lg:grid-cols-[1fr_2fr]`
  On tablet (768px), single-column is fine. On desktop (1024px+), the side-by-side is better.

  **BreadthBar fixed widths:**
  Find the `BreadthBar` component (likely inline in `page.tsx` or a separate component).
  Change any `w-48 shrink-0` (192px) label zones and `w-36 shrink-0` (144px) value zones to use
  responsive alternatives: `min-w-0 flex-1` or `shrink` variants that allow graceful compression.
  At 375px, the bar should still be readable; truncate label text with `truncate` if needed.

  **Mini-tables (Gainers, Losers, Volume, Ex-Dividend, Earnings):**
  Wrap each table `<Table>` or `<table>` component inside a `<div className="overflow-x-auto">`.
  These 5-column compact tables will still render at their natural column widths; horizontal scroll
  allows the user to see all columns at 375px without breaking the page layout.

- **Verification:**
  - At 375px: all widget rows are single-column. BreadthBar is readable. Mini-tables scroll horizontally within their cards.
  - At 768px: Top Movers = 3 cols, Upcoming Events/Ex-Div = 2 cols, Market Context = 2-col. Mini-tables scroll.
  - At 1280px: layout unchanged from current desktop output.
- **Dependencies:** T6G.2.1.

---

### T6G.3.2 — Security Detail: fix hero layout overflow on tablet

- **Files to modify:** `frontend/src/app/security/[symbol]/page.tsx`
- **What to do:**
  **Hero row — `grid grid-cols-1 gap-6 lg:grid-cols-[1fr_minmax(360px,0.65fr)]`:**
  The `minmax(360px, 0.65fr)` right column forces a minimum 360px that overflows at viewports
  below ~720px. Change to:
  ```
  grid grid-cols-1 gap-6 lg:grid-cols-[1fr_minmax(0,0.65fr)]
  ```
  The right-side card (related securities / quick stats) should be full-width below `lg:` and the
  side panel at `lg:+`. This is already the behavior from the `grid-cols-1` base — just remove the
  `minmax(360px,…)` constraint so it doesn't create a min-width violation.

  **Fundamentals stat grid (`grid grid-cols-3`):**
  Change to `grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4`.
  At 375px, 2-column is more readable (~175px per StatDisplay cell). At 768px, 4-column fits.

  **Yield + Dividends row (`grid … lg:grid-cols-2`):**
  Add `md:` step: `grid grid-cols-1 md:grid-cols-2 lg:grid-cols-2`
  (effectively just add `md:grid-cols-2`).

  **All wide tables (ETF Exposure, Related Securities, Dividend History):**
  Wrap each in `<div className="overflow-x-auto">` if not already wrapped. These 5-7 column
  tables should scroll horizontally on mobile.

  **Chart container:**
  Lightweight Charts fills its container — the chart component itself is already responsive.
  Reduce chart height on mobile: find the container with a fixed height (e.g., `h-[300px]` or
  inline `height: 300`) and make it `h-[220px] sm:h-[280px] lg:h-[320px]`.

- **Verification:**
  - At 375px: no horizontal overflow at page level. Hero is single-column. Stats in 2-col grid. Tables scroll horizontally within cards. Chart is visible at ~220px height.
  - At 768px: Stats in 4 cols. Yield/Dividends side by side. Chart at 280px.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.1, T6G.2.2.

---

### T6G.3.3 — Common Stock: fix preferred issues table overflow

- **Files to modify:** `frontend/src/app/stock/[symbol]/page.tsx`
- **What to do:**
  **Preferred Issues table (7 columns):**
  Find the table wrapper div. If it does not have `overflow-x-auto`, add it:
  ```tsx
  <div className="overflow-x-auto">
    <table …>
  ```

  **Fundamentals grid:** Already `grid-cols-2 sm:grid-cols-3 lg:grid-cols-6` — acceptable.
  Add an explicit `md:grid-cols-4` step for better use of tablet space:
  `grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6`.

  **Chart container:** Apply the same responsive height as Security Detail (T6G.3.2):
  `h-[220px] sm:h-[280px] lg:h-[320px]`.

  **Hero card badges:** Already uses `flex flex-wrap` — leave unchanged.

- **Verification:**
  - At 375px: preferred issues table scrolls horizontally. No page-level overflow. Fundamentals in 2-col.
  - At 768px: fundamentals in 4-col. Chart at 280px.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.2.

---

## Phase 4: Data-Heavy Pages

### T6G.4.1 — Screener: mobile horizontal scroll strategy

- **Files to modify:** `frontend/src/app/screener/page.tsx`
- **What to do:**
  The AG Grid screener is inherently 150+ columns wide. The strategy is:
  1. The grid container should allow horizontal scroll within its bounds without affecting the page.
  2. The Symbol column must be pinned left.
  3. The toolbar above the grid must wrap gracefully on mobile.

  **Grid container:**
  Find the `div` that wraps the AG Grid component (the one with `style={{ height: 560 }}` or
  similar). Ensure it has `overflow-hidden` or no explicit `overflow` on its outer wrapper — AG
  Grid manages its own internal scroll. The outer page should not try to scroll the grid; the
  grid handles it. Verify the grid wrapper does NOT have `overflow-x-auto` on a parent element
  outside the AG Grid bounds (that would create a double-scrollbar situation).

  **Symbol column pinning:**
  In the AG Grid column definition for the `symbol` column, set `pinned: 'left'`. If the column
  definitions are in a separate file or array, find it and add `pinned: 'left'` to the symbol
  column definition. AG Grid Community edition supports column pinning.

  If `pinned: 'left'` is already set, verify it actually works — it requires `suppressColumnVirtualisation: false` (default) and adequate column width.

  **Toolbar responsive wrapping:**
  The toolbar row contains preset buttons, search input, column panel toggle, and saved screener
  controls. It likely uses `flex items-center gap-4`. Change to `flex flex-wrap items-center gap-2`
  to allow natural wrapping on mobile.

  If there is a specific row of preset buttons (`Overview`, `Yields`, `Ratings`, etc.), ensure
  that row wraps: `flex flex-wrap gap-2`. Do not change button sizes or labels.

  The columns panel toggle button should remain at the right (or use `ml-auto` on mobile too).
  On small screens, having the panel toggle accessible is more important than visual alignment.

  **Column panel (absolute positioned):**
  The column toggle panel is `absolute right-0`. At narrow widths, it may clip off-screen. Change
  positioning to `right-0 md:right-0 left-0 md:left-auto` so it anchors to the left on mobile
  (preventing right-edge clip) and to the right on desktop.

  **No mobile-specific column hiding:** Do not programmatically hide AG Grid columns on mobile.
  The horizontal scroll strategy handles this. Users who need the screener on mobile can scroll.

- **Verification:**
  - At 375px: toolbar wraps to multiple lines (acceptable). AG Grid renders. Horizontal scroll works within grid (user can drag-scroll to see more columns). Symbol column is pinned (stays visible while scrolling). No page-level horizontal overflow.
  - At 768px: toolbar fits in 1-2 rows. Grid scrolls horizontally. Symbol pinned.
  - At 1280px: full grid as before. Toolbar in one row.
- **Dependencies:** T6G.2.2.

---

### T6G.4.2 — ETF Holdings: fix table overflow and controls wrapping

- **Files to modify:** `frontend/src/app/etf-holdings/page.tsx`
- **What to do:**
  **Holdings table `min-w-[800px]`:**
  Find the table wrapper. It should already be inside a `Card` component. If the `Card` does not
  have `overflow-x-auto`, add a wrapper div inside the card (or directly on the card's inner
  content area):
  ```tsx
  <div className="overflow-x-auto">
    <table className="min-w-[800px] …">
  ```
  The `min-w-[800px]` on the `<table>` stays — it ensures the table renders at full width and
  the horizontal scroll is usable. What changes is that the overflow is contained inside the card.

  **Compare table `min-w-[700px]`:** Same treatment — wrap in `overflow-x-auto`.

  **ETF Select `min-w-[280px]`:**
  Change to `w-full sm:min-w-[280px] sm:w-auto`. On mobile (< 640px), the select fills full
  width. On tablet+, it uses the 280px minimum.

  **Date selects `min-w-[170px]`:** Change to `w-full sm:min-w-[170px] sm:w-auto`.

  **Controls row** (`flex flex-wrap items-center gap-3`): Already wraps. Verify the `→` arrow
  separator between date selects doesn't become orphaned. If it does, wrap both date selects and
  the arrow in their own `flex items-center gap-2` inner div.

  **Filter buttons `ml-auto flex flex-wrap gap-2`:** On mobile, `ml-auto` stops working in a
  `flex-wrap` row since the buttons may be on a new line. Change to:
  ```tsx
  <div className="flex flex-wrap gap-2 sm:ml-auto">
  ```
  This removes the `ml-auto` on mobile and re-enables it at `sm:`.

- **Verification:**
  - At 375px: ETF select is full-width. Controls stack to multiple rows. Tables scroll horizontally within cards.
  - At 768px: selects show at natural width. Filter buttons row has `ml-auto` alignment. Tables scroll.
  - At 1280px: layout unchanged from current desktop.
- **Dependencies:** T6G.2.2.

---

### T6G.4.3 — Calendar: handle narrow viewports

- **Files to modify:** `frontend/src/app/calendar/page.tsx`
- **What to do:**
  The Calendar page has two main views based on how Track 6B structured it:
  - An accordion/list view of days with events
  - Each day section shows dividend or earnings rows

  **Tab bar (Dividend / Earnings):**
  If tabs are `flex gap-2 border-b`, add `flex-wrap` so tabs wrap if needed.
  Ensure each tab button has `min-h-[44px]`.

  **Day section accordion:**
  Accordion items (full-width by nature) should already be single-column — verify and leave if OK.

  **Dividend event rows:**
  Each dividend row typically shows: Symbol, Company, Amount, Ex-Date, Pay-Date, Frequency, CY.
  This is 7 fields. On mobile, wrap the row container in `overflow-x-auto` so users can scroll.
  Alternatively, if the row uses a CSS grid or flex row, add `min-w-[600px]` to the inner row
  container and wrap the outer day-section table/list in `overflow-x-auto`.

  The recommended approach: inside each day accordion, find the table or grid of rows and wrap it:
  ```tsx
  <div className="overflow-x-auto">
    <div className="min-w-[560px]"> {/* or <table className="min-w-[560px]"> */}
      {/* event rows */}
    </div>
  </div>
  ```

  **Earnings event rows:** Same treatment — 5+ columns (Symbol, Company, EPS Estimate, EPS Actual,
  Surprise, Time). Wrap in `overflow-x-auto` with `min-w-[480px]` inner container.

  **Month/date navigation (`MonthNav` or similar):**
  Verify the previous/next month navigation buttons have `min-h-[44px]`. If the month label is
  in a `flex items-center justify-between` row, it should naturally fit at 375px if there are
  only 3 elements (prev, label, next). No changes needed unless verification shows overflow.

- **Verification:**
  - At 375px: tabs visible (wrapping OK), accordion items full-width, event rows scroll horizontally within each day section.
  - At 768px: same scroll behavior. Layout comfortable.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.2.

---

### T6G.4.4 — Groups: fix table overflow

- **Files to modify:** `frontend/src/app/groups/page.tsx`
- **What to do:**
  **Groups table `min-w-[860px]`:**
  Wrap the table in `overflow-x-auto`:
  ```tsx
  <div className="overflow-x-auto">
    <table className="min-w-[860px] …">
  ```

  **Grouping selector (`grid gap-4 md:grid-cols-[220px_1fr]`):**
  The fixed `220px` left column works fine at `md:+`. Below `md:`, it's already single-column
  (stacked). Verify there is no `grid-cols-[220px_1fr]` active below 768px. If the selector
  and table are inside a single responsive grid, confirm the selector is full-width at mobile.

  **Sort buttons in table headers:**
  These are inherently small. Add `py-2.5` to each sort button to increase the tap target on
  mobile (this slightly inflates header row height but makes sorting usable on touch devices).

- **Verification:**
  - At 375px: table scrolls horizontally. Grouping dropdown is full-width above the table. No page overflow.
  - At 768px: selector and table side by side. Table scrolls.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.2.

---

### T6G.4.5 — SEC Filings: minor responsive fixes

- **Files to modify:** `frontend/src/app/sec-filings/page.tsx`
- **What to do:**
  SEC Filings is the least complex table page. Minimal changes needed:

  **Filings table (4 columns):**
  Wrap in `overflow-x-auto` as a safety measure. The table is fairly narrow but the "Description"
  column can be very long — horizontal scroll allows the user to see the full description without
  breaking the layout.

  **`ImpactBadge` tooltip `w-72 absolute left-0`:**
  The tooltip is `w-72` (288px). On a 320px screen, this will overflow the right edge. Change to
  `w-64 max-w-[calc(100vw-2rem)]` to prevent edge clip. The `max-w` calculation leaves 16px margin
  on each side.

  **Search/filter form:** Already collapses to single column below `md:` — leave unchanged.

- **Verification:**
  - At 375px: search form single-column. Table scrolls horizontally. Impact badge tooltip doesn't overflow screen.
  - At 768px: search form shows 3-column inline layout. Table scrolls.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.2.

---

## Phase 5: Form and Tool Pages

### T6G.5.1 — Yield Calculator: tablet split and mobile stacking

- **Files to modify:** `frontend/src/app/yield-calculator/page.tsx`
- **What to do:**
  **Main 2-panel grid (`grid gap-6 xl:grid-cols-[1.1fr_0.9fr]`):**
  Add a `lg:` step: `grid grid-cols-1 gap-6 lg:grid-cols-2 xl:grid-cols-[1.1fr_0.9fr]`.
  At 1024px+, the input and results panels are side by side. Below 1024px, they stack vertically
  (input first, then results).

  **Results stat grid (`sm:grid-cols-2`):**
  12 stats in a 2-column grid = 6 rows on mobile (single column at `<sm:`). This is acceptable
  scrolling. Add `md:grid-cols-3` for tablet: `grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3`.
  This shows 4 rows at tablet width.

  **Cash flow table (`whitespace-nowrap` on all cells):**
  Wrap the cash flow table in `overflow-x-auto`:
  ```tsx
  <div className="overflow-x-auto">
    <table className="…">
  ```
  The `whitespace-nowrap` ensures numbers don't wrap — that's correct. The horizontal scroll
  container handles the overflow.

  **Symbol search load button:**
  If the Load button is currently below the input on mobile, that is acceptable. Do not change
  the layout; just verify the button has `min-h-[44px]`.

- **Verification:**
  - At 375px: input form full-width, single column. Results section below input. Results stats in 1-col. Cash flow table scrolls horizontally.
  - At 768px: results stats in 3-col. Cash flow scrolls.
  - At 1024px: input and results side by side. Cash flow scrolls.
  - At 1280px: `xl:grid-cols-[1.1fr_0.9fr]` asymmetric split as currently designed.
- **Dependencies:** T6G.2.1.

---

### T6G.5.2 — Portfolio: table overflow and card layout

- **Files to modify:** `frontend/src/app/portfolio/page.tsx`
- **What to do:**
  **Holdings table (11 columns) and Upcoming Dividends table (9 columns):**
  Both must be wrapped in `overflow-x-auto`. These are the most critical fixes on this page:
  ```tsx
  <div className="overflow-x-auto">
    <Table …> / <table …>
  </div>
  ```

  **Portfolio list cards (`grid gap-4 md:grid-cols-2 xl:grid-cols-3`):**
  Add `sm:` step: `grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3`.
  At 640px+, two cards side by side is workable. (Remove `md:` and use `sm:` instead, or keep
  `md:grid-cols-2` — either is acceptable. The key is single-column at 375px.)

  **Portfolio stats summary (`grid gap-4 md:grid-cols-2 xl:grid-cols-6`):**
  Add intermediate steps: `grid grid-cols-2 sm:grid-cols-3 md:grid-cols-3 xl:grid-cols-6`.
  The current jump from 2-col at 768px to 6-col at 1280px is too large. At 768px, 3-col is better.

  **Modal (Add Portfolio / Edit):**
  The `ModalShell` with `max-w-xl` is already responsive. Verify that on 375px the modal has
  sufficient horizontal padding and all form fields are single-column (`grid-cols-1` below `sm:`).

- **Verification:**
  - At 375px: portfolio cards single-column. Tables scroll horizontally. Stats in 2-col grid.
  - At 768px: portfolio cards 2-col. Stats in 3-col. Tables scroll.
  - At 1280px: desktop layout with 3-col cards and 6-col stats unchanged.
- **Dependencies:** T6G.2.2.

---

### T6G.5.3 — News: add `lg:` grid breakpoints

- **Files to modify:** `frontend/src/app/news/page.tsx`
- **What to do:**
  **Section cards grid (`xl:grid-cols-2`):**
  Change to `lg:grid-cols-2` so at 1024px+ the 2x2 section layout activates. At tablet (768px),
  single-column is fine for news cards.

  **`w-44` fixed-width symbol filter input:**
  Change to `w-full sm:w-44` so on mobile the filter fills available width.

  **Article cards:**
  Article rows/cards likely already use `flex flex-col` or `flex flex-wrap` for the content.
  Verify that market-moving badges and ticker chips wrap naturally (`flex flex-wrap gap-1`).
  If not, add `flex-wrap` to the badge container.

  **`WhyFlaggedTooltip` `w-72` popover:**
  Same fix as SEC Filings: `w-64 max-w-[calc(100vw-2rem)]`.

- **Verification:**
  - At 375px: all sections single-column. Symbol filter full-width. Badges wrap.
  - At 768px: single-column sections (no change). Symbol filter at 176px (`w-44`).
  - At 1024px: 2x2 section grid activates. "All News" below.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.2.

---

### T6G.5.4 — Login and Register: verify already-responsive

- **Files to verify:** `frontend/src/app/login/page.tsx`, `frontend/src/app/register/page.tsx`
- **What to do:**
  Both pages use a centered `max-w-md` card inside a `PageShell variant="form"`. This should
  already be responsive. Verify:
  - The card does not have fixed horizontal margin that squishes it below 375px.
  - Form fields are `w-full`.
  - The "Back" or "Login"/"Register" link at the top has `min-h-[44px]`.
  - On 375px, the card has adequate padding (at least 16px on each side between card and screen).

  If `PageShell variant="form"` uses `px-4` on mobile, the `max-w-md` card will have 8px screen
  margin on each side at 375px — this is acceptable. If there is no horizontal padding and the
  card is `max-w-md w-full`, it will touch screen edges on a 448px device but have natural margins
  on 375px — also acceptable.

  Apply only the minimum fix if anything is broken. Do not redesign.

- **Verification:**
  - At 375px: full form visible, no overflow, card does not touch screen edges (or does so intentionally with padding), all buttons tap-friendly.
  - At 768px: card centered, not stretched. Form usable.
  - At 1280px: unchanged.
- **Dependencies:** None (may already be complete).

---

### T6G.5.5 — Profile: fix tab overflow on mobile

- **Files to modify:** `frontend/src/app/profile/page.tsx`
- **What to do:**
  **Tab navigation row** (`flex gap-1` with 4 tabs: Account, Billing, Notifications, Plan):
  At 375px, 4 tabs in `flex gap-1` may overflow if tab labels are too wide. Fix options:
  - Add `flex-wrap` to the tab container: `flex flex-wrap gap-1`. Tabs wrap to a second line if
    needed. Simple and reliable.
  - Or: add `overflow-x-auto` to the tab container with `flex gap-1 pb-px` (single-row scrollable
    tabs). Use `whitespace-nowrap` on each tab button.

  Prefer wrapping (`flex-wrap`) since 4 short labels ("Account", "Billing", "Notifications", "Plan")
  will fit in 2 rows of 2 at 375px. Add `flex-wrap gap-1` to the tab container.

  **Tab button touch targets:**
  Ensure each tab button has `min-h-[44px]`. If they currently use `py-2`, add `min-h-[44px]`
  to the tab button's className.

  **Notification toggle switches:**
  The toggle switches (`peer h-6 w-11`) have a small hit area (44×24px). Wrap each toggle row in
  a `min-h-[44px] flex items-center` container to increase the tap area without resizing the
  visual toggle.

  **Long notification heading text + right-aligned toggle:**
  The `flex items-center justify-between` pattern with a long left label may cause the toggle to
  be pushed off-screen at 375px if the label is very long. Add `gap-4 flex-shrink-0` to the
  toggle side: `<div className="shrink-0 flex-none">toggle</div>` and on the label side
  `<span className="mr-4">label</span>`. Or add `min-w-0` to the label container: 
  `<div className="min-w-0 flex-1">`.

  **Plan cards (`sm:grid-cols-3`):**
  At 375px, 3 plan cards stack to single column — fine. No change needed.

- **Verification:**
  - At 375px: all 4 tabs visible (wrap to 2 rows if needed). Tab touch targets ≥ 44px. Toggle switches accessible. Long notification labels don't push toggles off-screen.
  - At 768px: tabs fit in one row. Notification rows have comfortable layout.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.2.

---

## Phase 6: Special Cases and Final Sweep

### T6G.6.1 — Maps: mobile minimum width handling

- **Files to modify:** `frontend/src/app/maps/page.tsx`, `frontend/src/components/CommonStockTreemap.tsx` (or wherever the D3 component lives)
- **What to do:**
  The D3 treemap requires at least ~600px to be useful. On mobile it will render as a very small,
  barely readable visualization.

  **Chosen approach: "Use desktop for best experience" message below `md:` + allow scroll**

  1. In `maps/page.tsx`, add a notice banner that appears only on mobile (< 768px):
     ```tsx
     <div className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800 dark:border-amber-800 dark:bg-amber-900/20 dark:text-amber-300 md:hidden">
       The treemap visualization is optimized for desktop. On mobile, use horizontal scroll or
       switch to desktop view for the best experience.
     </div>
     ```

  2. Wrap the treemap container in `overflow-x-auto` with a `min-w-[640px]` inner container:
     ```tsx
     <div className="overflow-x-auto">
       <div className="min-w-[640px]">
         <CommonStockTreemap />
       </div>
     </div>
     ```
     This allows the treemap to render at its minimum useful size and the user can scroll
     horizontally to see it on mobile.

  3. **Color/size control toggles** above the treemap: Change any `flex gap-4 flex-nowrap` to
     `flex flex-wrap gap-3` so controls wrap on small screens.

  4. Do NOT modify the D3 rendering logic, SVG dimensions, or the `CommonStockTreemap` component
     internals. Only add the surrounding scroll container and mobile notice.

- **Verification:**
  - At 375px: amber notice banner visible. Treemap horizontally scrollable. Controls wrap. No page-level overflow.
  - At 768px: notice hidden. Treemap scrollable or fits within container.
  - At 1024px: notice hidden. Treemap renders as full-width.
  - Both dark and light themes: banner colors correct.
- **Dependencies:** T6G.2.2.

---

### T6G.6.2 — Admin: basic responsive pass (low priority)

- **Files to modify:** `frontend/src/app/admin/page.tsx`
- **What to do:**
  The admin page is internal-facing (developer-only). Apply a minimum-effort responsive pass:

  1. **Section grids:** Any `grid grid-cols-2` or `grid grid-cols-3` that aren't responsive
     should get a `grid-cols-1` base: change `grid grid-cols-2` → `grid grid-cols-1 md:grid-cols-2`.

  2. **All tables:** Wrap each `<table>` or `<Table>` in `<div className="overflow-x-auto">`.

  3. **Buttons row / toolbar:** Add `flex-wrap` to any `flex` container with multiple buttons.

  4. **Forms:** Ensure form fields are `w-full` on mobile. Any `grid grid-cols-2` form layout
     should get `grid-cols-1 sm:grid-cols-2`.

  No visual redesign. No extra time investment. This is a mechanical pass.

- **Verification:**
  - At 375px: no horizontal page overflow. Tables scroll horizontally. Section grids single-column. Forms usable.
  - At 768px: grids 2-column. Forms 2-column.
  - At 1280px: desktop layout unchanged.
- **Dependencies:** T6G.2.2.

---

### T6G.6.3 — Final horizontal overflow sweep

- **Files to check:** All 16 page files
- **What to do:**
  This is the final verification step. Load each page at 375px in Chrome DevTools responsive mode
  and use the following test:
  1. Open DevTools → Console
  2. Run: `document.documentElement.scrollWidth > document.documentElement.clientWidth`
  3. If `true`, there is a horizontal overflow. Find the offending element using:
     ```javascript
     [...document.querySelectorAll('*')].filter(e => e.scrollWidth > e.offsetWidth)
     ```
  4. Fix each remaining overflow using one of:
     - Add `overflow-x-auto` to the containing card/section
     - Add `min-w-0` to flex children that are overflowing
     - Change fixed widths to `max-w-full` equivalents

  Also check:
  - Logo text in the header does not overflow at 320px (smallest supported width)
  - Footer links wrap properly at 375px
  - No popover/tooltip/dropdown extends beyond `100vw`

  Document each overflow found and the fix applied. If a fix would require significant component
  restructuring, note it as "acceptable for beta" and add a `<!-- TODO: T6G post-beta -->` comment
  in the file.

- **Verification:**
  - All 16 pages: `document.documentElement.scrollWidth === document.documentElement.clientWidth` at 375px. Zero horizontal page overflow.
  - Both dark and light themes confirmed.
- **Dependencies:** All previous T6G steps.

---

### T6G.6.4 — Cross-browser and device check (documentation step)

- **Files to create:** None (document findings inline in step verification log)
- **What to do:**
  Manually test the following critical flows on an actual mobile device or in multiple browser
  DevTools simulators:

  **Critical paths to test at 375px:**
  1. Home page → tap hamburger → navigate to Screener → verify menu closes
  2. Screener → horizontal scroll on grid → Symbol column stays pinned
  3. Security Detail → view chart → scroll stats → view dividend table (scroll horizontally)
  4. Portfolio → view positions table (scroll horizontally)
  5. News → section grid → article cards
  6. Calendar → accordion → event rows (scroll horizontally)
  7. Login → Register → Profile

  **Browsers to test:**
  - Chrome (mobile simulation)
  - Safari (if on macOS — use iPhone simulator or responsive view)
  - Firefox

  **Known acceptable limitations (do not report as bugs):**
  - Screener on mobile: 150 columns, horizontal scroll required — this is expected
  - Maps on mobile: treemap requires desktop — message shown, scroll available
  - AG Grid column panel on mobile may partially clip — acceptable for beta
  - Any `text-[9px]` or `text-[10px]` micro-typography in chart labels — do not change (internal to charting library)

- **Verification:**
  This step is complete when all 7 critical paths work without errors at 375px.
- **Dependencies:** All previous T6G steps.

---

## Summary: Files Changed by Track 6G

| File | Changes |
|------|---------|
| `frontend/src/components/MobileMenu.tsx` | **NEW** — slide-in mobile navigation panel |
| `frontend/src/components/Header.tsx` | Add hamburger button, hide desktop nav below `lg:`, add body scroll lock |
| `frontend/src/components/GlobalSearch.tsx` | Remove `min-w-[340px]` and `focus:min-w-[380px]` constraints |
| `frontend/src/app/layout.tsx` | Add `overflow-x-hidden` to body, verify viewport meta |
| `frontend/src/styles/design-tokens.css` | Verify responsive page-shell padding (already defined) |
| `frontend/src/components/ui/Button.tsx` | Add `min-h-[44px]` to sm variant |
| `frontend/src/app/page.tsx` | Dashboard: `md:` breakpoints on grids, overflow wrappers on mini-tables |
| `frontend/src/app/security/[symbol]/page.tsx` | Fix `minmax(360px,…)` overflow, `md:grid-cols-2` for stats, table scroll wrappers, chart height |
| `frontend/src/app/stock/[symbol]/page.tsx` | Table overflow wrapper, chart height, `md:` step on fundamentals |
| `frontend/src/app/screener/page.tsx` | Symbol column `pinned: 'left'`, toolbar `flex-wrap`, column panel positioning |
| `frontend/src/app/etf-holdings/page.tsx` | Table scroll wrappers, full-width selects on mobile, filter button `ml-auto` fix |
| `frontend/src/app/calendar/page.tsx` | Event row scroll wrappers, tab `min-h-[44px]` |
| `frontend/src/app/groups/page.tsx` | Table scroll wrapper, sort button touch targets |
| `frontend/src/app/sec-filings/page.tsx` | Table scroll wrapper, tooltip max-width fix |
| `frontend/src/app/yield-calculator/page.tsx` | `lg:grid-cols-2` step, `md:grid-cols-3` results, cash flow table scroll |
| `frontend/src/app/portfolio/page.tsx` | Table scroll wrappers, `sm:` card grid step, stats grid intermediate breakpoints |
| `frontend/src/app/news/page.tsx` | `lg:grid-cols-2`, full-width symbol filter, tooltip max-width |
| `frontend/src/app/login/page.tsx` | Verify only — likely no changes needed |
| `frontend/src/app/register/page.tsx` | Verify only — likely no changes needed |
| `frontend/src/app/profile/page.tsx` | Tab `flex-wrap`, toggle touch targets, notification label overflow fix |
| `frontend/src/app/maps/page.tsx` | Mobile notice banner, `overflow-x-auto` wrapper, controls `flex-wrap` |
| `frontend/src/app/admin/page.tsx` | Grid `grid-cols-1` bases, table scroll wrappers, form field `w-full` |

---

## Step Dependency Graph

```
T6G.1.1 (MobileMenu) → T6G.1.3 (Header hamburger)
T6G.1.2 (GlobalSearch fix) → T6G.1.1 → T6G.1.3
T6G.1.4 (viewport meta) — independent

T6G.2.1 (page-shell padding) — prerequisite for phases 3-5
T6G.2.2 (body overflow-x-hidden) — early, independent
T6G.2.3 (touch targets) — independent

T6G.3.x — depend on T6G.2.1, T6G.2.2
T6G.4.x — depend on T6G.2.2
T6G.5.x — depend on T6G.2.1, T6G.2.2
T6G.6.1, T6G.6.2 — depend on T6G.2.2
T6G.6.3 (overflow sweep) — depends on ALL previous steps
T6G.6.4 (cross-browser) — final, depends on T6G.6.3
```

---

## Constraints Reminder

- **Tailwind responsive prefixes only.** No raw CSS `@media` queries for layout changes.
- **No component duplication.** Same component at all breakpoints, controlled by responsive classes.
- **No business logic changes.** Only layout, sizing, overflow, and spacing.
- **No D3 internal changes.** Maps page uses scroll + message approach.
- **AG Grid Community built-in pinning only.** No custom mobile table reimplementation for the screener.
- **Both themes must work.** Test dark and light mode at each breakpoint.
- **Each step = one file or one component.** Verify before proceeding to the next step.
