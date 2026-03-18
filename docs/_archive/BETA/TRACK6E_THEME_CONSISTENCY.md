# Track 6E: Dark/Light Theme Consistency — Implementation Plan

> **For Claude:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task.

**Goal:** Systematically audit and fix every theme inconsistency across the entire app so every page and component looks correct in both dark and light themes.

**Architecture:** All color styling must use design system CSS custom properties (`--ds-*` tokens) defined in `frontend/src/styles/design-tokens.css`. The `:root` block defines light-theme values; the `.dark` block overrides them for dark mode. Any element using these tokens automatically switches correctly when the `.dark` class is toggled on `<html>`. Direct Tailwind palette classes (e.g. `bg-slate-900`, `text-slate-300`) must be replaced with `bg-[var(--ds-bg-card)]`, `text-[var(--ds-text-secondary)]`, etc. Paired `dark:` prefixes must be eliminated in favor of single token references.

**Tech Stack:** Next.js 16 App Router, TypeScript strict, Tailwind CSS v4, CSS custom properties (`@custom-variant dark` declared in `globals.css`), Lightweight Charts v5 (canvas-based, themed via `applyOptions`), D3 treemap (SVG), AG Grid Community.

**Dependencies:** Tracks 6A, 6B, 6C, 6D must be complete before starting 6E. Design tokens and UI components (`frontend/src/components/ui/*.tsx`) are already created and verified by those tracks.

---

## Token Quick-Reference

All replacements follow this mapping (defined in `frontend/src/styles/design-tokens.css`):

| Hardcoded dark class (or pair) | Replace with |
|---|---|
| `bg-slate-950` / `dark:bg-slate-950` | `bg-[var(--ds-bg-page)]` |
| `bg-slate-900` / `dark:bg-slate-900` | `bg-[var(--ds-bg-card)]` |
| `bg-slate-800` / `dark:bg-slate-800` | `bg-[var(--ds-bg-card-elevated)]` |
| `bg-slate-800` (inputs) | `bg-[var(--ds-bg-input)]` |
| `text-slate-100` / `dark:text-slate-100` | `text-[var(--ds-text-primary)]` |
| `text-slate-300` / `dark:text-slate-300` | `text-[var(--ds-text-secondary)]` |
| `text-slate-500` / `dark:text-slate-400` | `text-[var(--ds-text-muted)]` |
| `text-sky-400` / `dark:text-sky-400` (links) | `text-[var(--ds-text-accent)]` |
| `border-slate-700` / `dark:border-slate-700` | `border-[var(--ds-border-muted)]` |
| `border-slate-600` / `dark:border-slate-600` | `border-[var(--ds-border-default)]` |
| `border-slate-500` / `dark:border-slate-500` | `border-[var(--ds-border-strong)]` |
| `text-green-400` / `text-emerald-400` (gain) | `text-[var(--ds-financial-gain)]` |
| `text-red-400` / `text-red-500` (loss) | `text-[var(--ds-financial-loss)]` |
| `text-slate-400` (neutral financial) | `text-[var(--ds-financial-neutral)]` |

For status/badge backgrounds (which need separate light/dark treatment), use `color-mix` overlays or explicit light+dark status token pairs. The status text tokens (`--ds-status-success`, `--ds-status-warning`, `--ds-status-error`, `--ds-status-info`) already switch between themes automatically.

---

## Phase 1: Audit Setup and Automated Scanning

### T6E.1.1 — Create the theme-audit grep script

**Files:**
- Create: `frontend/scripts/theme-audit.mjs`

**What to do:**

Create a Node.js ESM script that scans the entire `frontend/src` directory (excluding `node_modules`, `.next`, `.venv`) and reports three categories of potential theme issues:

1. **Hardcoded hex colors** — regex: `#[0-9a-fA-F]{3,8}` in `.tsx` / `.ts` / `.css` files. Exclude `design-tokens.css` from this check (intentionally canonical).
2. **Orphaned dark: prefixes** — regex: `\bdark:[a-z]` — any Tailwind `dark:` modifier usage. These indicate explicit dark-mode overrides that might lack a proper light-mode base.
3. **Bare palette colors without token counterpart** — regex for known unsafe patterns: `bg-slate-[789]00`, `bg-slate-950`, `text-slate-[1-5]00`, `border-slate-[5-8]00` that appear WITHOUT a corresponding `var(--ds-` on the same JSX line.

Output format: grouped by file, then by issue category, with the matching line number and snippet. Write output to stdout. Accept an optional `--file=<path>` argument to restrict scan to a single file.

```js
// frontend/scripts/theme-audit.mjs
// Run with: node frontend/scripts/theme-audit.mjs
// Or: node frontend/scripts/theme-audit.mjs --file=frontend/src/app/page.tsx
import { readFileSync, readdirSync, statSync } from "fs";
import { join, relative } from "path";

const ROOT = "frontend/src";
const EXCLUDE_DIRS = [".next", "node_modules", ".venv"];
const EXCLUDE_FILES = ["design-tokens.css"];

const HEX_RE = /#[0-9a-fA-F]{3,8}\b/g;
const DARK_RE = /\bdark:[a-z]/g;
const BARE_PALETTE_RE = /\b(bg|text|border)-(slate|gray)-(100|200|300|400|500|600|700|800|900|950)\b/g;

function walk(dir, results = []) {
  for (const entry of readdirSync(dir)) {
    if (EXCLUDE_DIRS.includes(entry)) continue;
    const full = join(dir, entry);
    if (statSync(full).isDirectory()) walk(full, results);
    else if (/\.(tsx|ts|css)$/.test(entry) && !EXCLUDE_FILES.includes(entry)) results.push(full);
  }
  return results;
}

const argFile = process.argv.find(a => a.startsWith("--file="))?.slice(7);
const files = argFile ? [argFile] : walk(ROOT);

let totalIssues = 0;
for (const file of files) {
  const lines = readFileSync(file, "utf8").split("\n");
  const issues = { hex: [], dark: [], palette: [] };
  lines.forEach((line, i) => {
    const ln = i + 1;
    if ([...line.matchAll(HEX_RE)].length) issues.hex.push(`  L${ln}: ${line.trim()}`);
    if ([...line.matchAll(DARK_RE)].length) issues.dark.push(`  L${ln}: ${line.trim()}`);
    if ([...line.matchAll(BARE_PALETTE_RE)].length && !line.includes("var(--ds-")) {
      issues.palette.push(`  L${ln}: ${line.trim()}`);
    }
  });
  const count = issues.hex.length + issues.dark.length + issues.palette.length;
  if (count === 0) continue;
  totalIssues += count;
  console.log(`\n=== ${relative(".", file)} (${count} issues) ===`);
  if (issues.hex.length) { console.log("  [HEX COLORS]"); issues.hex.forEach(l => console.log(l)); }
  if (issues.dark.length) { console.log("  [DARK: PREFIXES]"); issues.dark.forEach(l => console.log(l)); }
  if (issues.palette.length) { console.log("  [BARE PALETTE]"); issues.palette.forEach(l => console.log(l)); }
}
console.log(`\nTotal issues found: ${totalIssues}`);
```

**Verification:**
- Run `node frontend/scripts/theme-audit.mjs`
- Confirm output lists issues in `app/page.tsx`, `components/NavDropdown.tsx`, `components/PriceChart.tsx`, and `app/calendar/page.tsx` (known to have issues)
- Confirm `app/login/page.tsx` and `app/groups/page.tsx` report 0 issues (known clean files)

**Dependencies:** None.

---

### T6E.1.2 — Add npm script alias for the audit

**Files:**
- Modify: `frontend/package.json`

**What to do:**

Add a `"audit:theme"` script to `frontend/package.json` scripts section:

```json
"audit:theme": "node scripts/theme-audit.mjs"
```

**Verification:**
- Run `npm --prefix frontend run audit:theme`
- Confirm same output as direct node invocation in T6E.1.1

**Dependencies:** T6E.1.1.

---

### T6E.1.3 — Save baseline audit snapshot

**Files:**
- Create: `docs/BETA/TRACK6E_AUDIT_BASELINE.md`

**What to do:**

Run `node frontend/scripts/theme-audit.mjs` and capture the full output. Save it as a markdown code block in `docs/BETA/TRACK6E_AUDIT_BASELINE.md`. This is the before-state. After all fixes in Phases 2-6 are complete, the audit should report zero issues (or only documented exceptions).

Include this header in the file:

```markdown
# Track 6E: Theme Audit Baseline
_Generated before any fixes. Use `npm --prefix frontend run audit:theme` to compare after fixes._
```

**Verification:**
- File exists and contains the audit output.
- Manually compare: files reported as having issues match the expected problem list from design reconnaissance.

**Dependencies:** T6E.1.2.

---

## Phase 2: Design System Component Verification

**Context:** UI components in `frontend/src/components/ui/*.tsx` were built by Track 6A using design system tokens. This phase verifies they are correct before we build on them. If any use palette classes directly, fix them here.

### T6E.2.1 — Verify and fix Button.tsx

**Files:**
- Read: `frontend/src/components/ui/Button.tsx`
- Modify if needed: `frontend/src/components/ui/Button.tsx`

**What to do:**

Read the file. For each button variant, confirm:
- Primary buttons use `bg-blue-600 hover:bg-blue-500` (intentional per Track 6A spec — primary buttons stay blue-600)
- Secondary/ghost/outline variants use `var(--ds-*)` tokens for their backgrounds, borders, and text colors
- Destructive variants use `var(--ds-status-error)` for text/border and a light opacity background

Fix any variant that uses raw palette classes without token equivalents. The primary variant `bg-blue-600` is explicitly exempt — do not change it.

**Verification:**
- Toggle theme on any page with a Button component
- Primary button: stays blue in both themes (correct)
- Secondary/outline button: visible border and readable text in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/ui/Button.tsx` — report should be zero or only show the intentional `bg-blue-600` primary

**Dependencies:** T6E.1.1.

---

### T6E.2.2 — Verify and fix Badge.tsx

**Files:**
- Read: `frontend/src/components/ui/Badge.tsx`
- Modify if needed: `frontend/src/components/ui/Badge.tsx`

**What to do:**

Read the file. Check all badge variants. Status badges (success, warning, error, info) must use `var(--ds-status-*)` tokens for text color. Their backgrounds should use an appropriate opacity overlay of the status color, or a `color-mix` value, that reads correctly in both themes.

Pattern for status badge backgrounds in both themes:
- Light: a light tint of the status color (e.g. `color-mix(in oklab, var(--ds-status-success) 12%, transparent)`)
- This approach works in both themes automatically since `--ds-status-success` already switches per theme.

Fix any badge that uses raw `bg-green-100 dark:bg-green-900/30`-style hardcoded pairs.

**Verification:**
- Toggle theme on any page showing badges (security detail page, news page)
- All badge variants must have readable text with adequate contrast in both light and dark themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/ui/Badge.tsx` — zero bare palette issues

**Dependencies:** T6E.1.1.

---

### T6E.2.3 — Verify Card, SectionHeading, StatDisplay, Skeleton

**Files:**
- Read: `frontend/src/components/ui/Card.tsx`
- Read: `frontend/src/components/ui/SectionHeading.tsx`
- Read: `frontend/src/components/ui/StatDisplay.tsx`
- Read: `frontend/src/components/ui/Skeleton.tsx`
- Modify if needed: any of the above

**What to do:**

These four components are already using `ds-surface`, `ds-surface-elevated`, and `var(--ds-*)` tokens from Track 6A. Verify by reading each file and checking for any remaining raw palette class.

For `StatDisplay.tsx`: The value, label, and delta text must use `var(--ds-text-primary)`, `var(--ds-text-muted)`, and `var(--ds-financial-gain/loss/neutral)` respectively. Check the `valueTone` and `deltaTone` prop logic.

For `Skeleton.tsx`: The skeleton shimmer animation must have appropriate colors in both themes — not too bright in light, not invisible in dark. It should use `var(--ds-bg-card-elevated)` as the base and animate via `opacity`.

Fix any issues found.

**Verification:**
- Toggle theme on the Dashboard page (shows StatDisplay and Skeleton)
- StatDisplay values: correct color tone (green/red/neutral) in both themes
- Skeleton bars: visible pulsing animation in both themes, no invisible or blinding flash
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/ui/StatDisplay.tsx` (and Card, SectionHeading, Skeleton) — zero issues

**Dependencies:** T6E.1.1.

---

### T6E.2.4 — Verify Table, FormField, Input, Select, Textarea, EmptyState, PageShell, PageHeader

**Files:**
- Read all of: `frontend/src/components/ui/Table.tsx`, `FormField.tsx`, `Input.tsx`, `Select.tsx`, `Textarea.tsx`, `EmptyState.tsx`, `PageShell.tsx`, `PageHeader.tsx`
- Modify if needed: any of the above

**What to do:**

Check each file for raw palette classes. The main risk areas:
- `Table.tsx`: row hover state, header background, divider borders
- `Input.tsx`, `Select.tsx`, `Textarea.tsx`: background (`--ds-bg-input`), text (`--ds-text-primary`), placeholder (`--ds-text-muted`), border (`--ds-border-default`), focus ring
- `FormField.tsx`: label color (`--ds-text-secondary`), helper/error text (`--ds-text-muted`, `--ds-status-error`)
- `EmptyState.tsx`: icon, heading, description colors
- `PageShell.tsx`: background must use `bg-[var(--ds-bg-page)]` (not `bg-slate-950`)
- `PageHeader.tsx`: heading and description text tokens

Fix anything that uses raw palette classes.

**Verification:**
- Toggle theme on the Yield Calculator page (uses all form components) and confirm all form elements are readable in both themes
- Toggle theme on a page with an empty state (filtered groups, empty portfolio) — confirm empty state is readable
- Run the audit script on each file — zero issues

**Dependencies:** T6E.1.1.

---

## Phase 3: Shared Component Fixes

### T6E.3.1 — Fix NavDropdown.tsx — replace all raw palette with tokens

**Files:**
- Modify: `frontend/src/components/NavDropdown.tsx`

**What to do:**

`NavDropdown.tsx` uses zero design system tokens — all colors are raw Tailwind palette with explicit `dark:` counterparts. Replace every color class with the appropriate token.

Replacement map specific to this component:

**Active nav link** (currently `text-slate-950 underline underline-offset-4 dark:text-slate-50`):
→ `text-[var(--ds-text-primary)] underline underline-offset-4`

**Inactive nav link** (currently `text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-slate-100`):
→ `text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]`

**Chevron button** (currently `text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-100`):
→ `text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)]`

**Dropdown panel** (currently `border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900`):
→ `border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]`

**Active menu item** (currently `text-slate-900 dark:text-slate-100`):
→ `text-[var(--ds-text-primary)]`

**Inactive menu item** (currently `text-slate-700 dark:text-slate-300`):
→ `text-[var(--ds-text-secondary)]`

**Menu item hover** (currently `hover:bg-slate-50 dark:hover:bg-slate-800`):
→ `hover:bg-[var(--ds-bg-card-elevated)]`

After replacement, the component should have zero `dark:` prefixes.

**Verification:**
- Toggle theme in browser with the nav visible
- Inactive links: readable in both themes (light: mid-gray, dark: slate-300)
- Active link: clearly highlighted (underlined, primary text color) in both themes
- Dropdown panel: correct background, readable items, visible hover in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/NavDropdown.tsx` — zero issues

**Dependencies:** T6E.2.1, T6E.2.3.

---

### T6E.3.2 — Fix Header.tsx — replace raw palette pairs with tokens

**Files:**
- Modify: `frontend/src/components/Header.tsx`

**What to do:**

The header already has both light and dark classes but uses paired raw palette instead of tokens. Apply the following replacements:

**Header container** (currently `border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900`):
→ `border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)]`

**Logo text** (currently `text-slate-900 dark:text-slate-100`):
→ `text-[var(--ds-text-primary)]`

**Active nav link** (currently `text-slate-950 dark:text-slate-50`):
→ `text-[var(--ds-text-primary)]`

**Inactive nav link** (currently `text-slate-700 hover:text-slate-900 dark:text-slate-300 dark:hover:text-slate-100`):
→ `text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]`

**User account button** border/text:
- Inactive: `border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-200` → `border-[var(--ds-border-default)] text-[var(--ds-text-secondary)]`
- Active (open): `border-slate-400 dark:border-slate-500` → `border-[var(--ds-border-strong)]`
- Hover: `hover:border-slate-400 hover:text-slate-900 dark:hover:border-slate-500 dark:hover:text-slate-50` → `hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]`

**User dropdown panel** (currently `border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-900`):
→ `border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]`

**User dropdown divider** (currently `border-slate-100 dark:border-slate-800`):
→ `border-[var(--ds-border-muted)]`

**Dropdown link/button text** (currently `text-slate-700 dark:text-slate-300`):
→ `text-[var(--ds-text-secondary)]`

**Dropdown hover** (currently `hover:bg-slate-50 dark:hover:bg-slate-800`):
→ `hover:bg-[var(--ds-bg-card-elevated)]`

**Active dropdown item** (currently `text-slate-900 dark:text-slate-100`):
→ `text-[var(--ds-text-primary)]`

**Login button** (currently `border-slate-300 text-slate-700 dark:border-slate-700 dark:text-slate-200`):
→ `border-[var(--ds-border-default)] text-[var(--ds-text-secondary)]`

**Register button** — Keep `bg-blue-600 text-white hover:bg-blue-500` unchanged (primary action, intentionally brand blue).

**Verification:**
- Toggle theme with header fully visible (log out first to see Login/Register buttons too)
- All nav items readable in both themes
- User dropdown panel has correct background, readable items, visible hover
- Login button visible in both themes (border + text should contrast against header background)
- Register button unchanged (blue) in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/Header.tsx` — zero issues (except `bg-blue-600`)

**Dependencies:** T6E.3.1.

---

### T6E.3.3 — Fix Footer.tsx — replace raw palette pairs with tokens

**Files:**
- Modify: `frontend/src/components/Footer.tsx`

**What to do:**

The Footer is nearly correct but uses raw palette pairs. Replace all:

**Footer container** (`border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900`):
→ `border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)]`

**Copyright text** (`text-slate-700 dark:text-slate-300`):
→ `text-[var(--ds-text-secondary)]`

**Link text** (`text-slate-500 dark:text-slate-400`):
→ `text-[var(--ds-text-muted)]`

**Link hover** (`hover:text-slate-700 dark:hover:text-slate-200`):
→ `hover:text-[var(--ds-text-primary)]`

**Verification:**
- Toggle theme and scroll to footer
- Copyright text and links readable in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/Footer.tsx` — zero issues

**Dependencies:** T6E.1.1.

---

### T6E.3.4 — Fix GlobalSearch.tsx — tokenize dropdown and badges

**Files:**
- Modify: `frontend/src/components/GlobalSearch.tsx`

**What to do:**

GlobalSearch has two categories of issues: the dropdown container styling and the hardcoded badge classes.

**1. Search input** (currently `border-slate-300 bg-white text-slate-900 placeholder-slate-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-100 dark:placeholder-slate-500`):
→ `border-[var(--ds-border-default)] bg-[var(--ds-bg-input)] text-[var(--ds-text-primary)] placeholder-[var(--ds-text-muted)]`
Keep focus ring as-is (`focus:border-blue-500 focus:ring-blue-500 dark:focus:border-blue-400 dark:focus:ring-blue-400`) — blue focus rings are intentional interactive affordance.

**2. Dropdown list container** (currently `border-slate-200 bg-white dark:border-slate-700 dark:bg-slate-800`):
→ `border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)]`

**3. Highlighted row** (currently `bg-blue-50 dark:bg-slate-700`):
→ `bg-[var(--ds-bg-card-elevated)]` for hover; keep active selection slightly more prominent using `bg-[color-mix(in_oklab,var(--ds-text-accent)_8%,transparent)]` (a very light accent tint)

**4. Empty state "no results" text** (`text-slate-500 dark:text-slate-400`):
→ `text-[var(--ds-text-muted)]`

**5. Symbol text in result row** (`text-slate-900 dark:text-slate-100`):
→ `text-[var(--ds-text-primary)]`

**6. Company name text** (`text-slate-500 dark:text-slate-400`):
→ `text-[var(--ds-text-muted)]`

**7. Badge classes in `getTypeBadge()`** — These use the `light/dark` pair pattern. Replace all instances with the pattern: text uses `text-[var(--ds-status-info)]` / `text-[var(--ds-status-*)]` tokens; backgrounds use `color-mix(in oklab, var(--ds-status-info) 12%, transparent)` for a subtle tint that works in both themes.

For the specific badge types:
- Common (amber): text → `text-[var(--ds-status-warning)]`, bg → `color-mix(in oklab, var(--ds-status-warning) 12%, transparent)`
- ETD (violet): text → `text-[var(--ds-text-accent)]`, bg → `color-mix(in oklab, var(--ds-text-accent) 12%, transparent)`  
- Conv (teal): text → `text-[var(--ds-status-success)]`, bg → `color-mix(in oklab, var(--ds-status-success) 12%, transparent)`
- PFD (blue): text → `text-[var(--ds-status-info)]`, bg → `color-mix(in oklab, var(--ds-status-info) 12%, transparent)`

**8. `getRateTypeBadge()` classes** — same pattern as above; map to closest token.
- Fixed (slate): text → `text-[var(--ds-text-muted)]`, bg → `bg-[var(--ds-bg-card-elevated)]`
- Float (cyan), Fix→Float (orange), Fix-Reset (yellow), Special (pink): use status-info, status-warning, status-warning, status-error tokens respectively.

**9. CY yield color** (`text-green-600 dark:text-green-400` / `text-red-500 dark:text-red-400` for suspended):
→ `text-[var(--ds-financial-gain)]` / `text-[var(--ds-financial-loss)]`

**10. Suspended badge** (`bg-red-100 text-red-600 dark:bg-red-900/40 dark:text-red-400`):
→ `text-[var(--ds-status-error)]` + `color-mix(in oklab, var(--ds-status-error) 12%, transparent)` bg

**11. Sector chip** (`bg-slate-100 text-slate-500 dark:bg-slate-700 dark:text-slate-400`):
→ `bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-muted)]`

Since `GlobalSearch.tsx` uses inline `className` strings, the `color-mix()` values must be applied via inline `style` or as a utility class wrapper. Use inline `style` on the `<span>` badge elements. Replace the `className` attribute approach with:
```tsx
<span
  style={{
    background: `color-mix(in oklab, var(--ds-status-info) 12%, transparent)`,
    color: `var(--ds-status-info)`,
  }}
  className="rounded px-1.5 py-0.5 text-xs font-medium"
>
  PFD
</span>
```

**12. Search icon** (currently `text-slate-400`):
→ `text-[var(--ds-text-muted)]`

**Verification:**
- Type "BAC" in the search box to trigger results dropdown
- Toggle theme while the dropdown is open
- Input field: background, text, and placeholder visible in both themes
- Dropdown: correct background, readable text, visible item hover in both themes
- All badges (PFD, ETD, Common, Fixed, Float, etc.) readable with sufficient contrast in both themes
- Suspended badge readable in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/GlobalSearch.tsx` — zero bare palette issues

**Dependencies:** T6E.2.2.

---

### T6E.3.5 — Fix PriceChart.tsx — dynamic theme switching + UI chrome

**Files:**
- Modify: `frontend/src/components/PriceChart.tsx`

**What to do:**

`PriceChart.tsx` has two separate categories of issues:

**Category A: Lightweight Charts canvas theming (already partially done)**

The chart already reads the initial theme on mount (line 466-468). But when the user toggles the theme, the chart does NOT update — there is no `applyOptions` call in response to theme changes. Fix this by adding a `useEffect` that watches the document's `.dark` class and re-applies chart options.

Add this effect after the chart initialization effect:

```tsx
// Re-theme chart when dark/light theme changes
useEffect(() => {
  if (!chartRef.current) return;
  const isDark = document.documentElement.classList.contains("dark");
  chartRef.current.applyOptions({
    layout: {
      background: { color: isDark ? "#0f172a" : "#ffffff" },
      textColor: isDark ? "#94a3b8" : "#374151",
    },
    grid: {
      vertLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
      horzLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
    },
    crosshair: {
      vertLine: { color: isDark ? "#475569" : "#9ca3af" },
      horzLine: { color: isDark ? "#475569" : "#9ca3af" },
    },
    timeScale: { borderColor: isDark ? "#334155" : "#d1d5db" },
    rightPriceScale: { borderColor: isDark ? "#334155" : "#d1d5db" },
  });
}, []); // Initial sync
```

To detect theme changes dynamically, observe `document.documentElement`'s class attribute with a `MutationObserver`:

```tsx
useEffect(() => {
  const applyChartTheme = () => {
    if (!chartRef.current) return;
    const isDark = document.documentElement.classList.contains("dark");
    chartRef.current.applyOptions({
      layout: {
        background: { color: isDark ? "#0f172a" : "#ffffff" },
        textColor: isDark ? "#94a3b8" : "#374151",
      },
      grid: {
        vertLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
        horzLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
      },
      crosshair: {
        vertLine: { color: isDark ? "#475569" : "#9ca3af" },
        horzLine: { color: isDark ? "#475569" : "#9ca3af" },
      },
      timeScale: { borderColor: isDark ? "#334155" : "#d1d5db" },
      rightPriceScale: { borderColor: isDark ? "#334155" : "#d1d5db" },
    });
  };

  const observer = new MutationObserver((mutations) => {
    mutations.forEach((m) => {
      if (m.attributeName === "class") applyChartTheme();
    });
  });
  observer.observe(document.documentElement, { attributes: true });
  return () => observer.disconnect();
}, []); // Runs once, observer persists until unmount
```

The hex values used here intentionally reference the canonical dark token values from `design-tokens.css` and their light equivalents. Do not use CSS custom properties inside Lightweight Charts `applyOptions` — the library does not support them.

**Category B: UI chrome around the chart (React JSX)**

These elements surround the canvas and must use tokens:

**Range buttons (inactive)** — currently `bg-slate-700 text-slate-300 hover:bg-slate-600`:
→ `bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] hover:bg-[var(--ds-border-default)]`

**Range button (active)** — Keep `bg-blue-600 text-white` (intentional selection indicator).

**Chart type toggle container border** (currently `border-slate-600`):
→ `border-[var(--ds-border-default)]`

**Chart type toggle active** (currently `bg-slate-600 text-white`):
→ `bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-primary)]`

**Chart type toggle inactive** (currently `bg-slate-800 text-slate-400 hover:bg-slate-700`):
→ `bg-[var(--ds-bg-card)] text-[var(--ds-text-muted)] hover:bg-[var(--ds-bg-card-elevated)]`

**Events badge** (currently `bg-red-950/60 border-red-800/50 text-red-300`):
→ `border border-[color-mix(in_oklab,var(--ds-status-error)_40%,transparent)] bg-[color-mix(in_oklab,var(--ds-status-error)_10%,transparent)] text-[var(--ds-status-error)]`

**OHLCV hover legend** labels:
- Date (`text-slate-500`): → `text-[var(--ds-text-muted)]`
- OHLC values (`text-slate-200`): → `text-[var(--ds-text-primary)]`
- Volume label/value (`text-slate-500`, `text-slate-300`): → `text-[var(--ds-text-muted)]`, `text-[var(--ds-text-secondary)]`

**Hover hint text** (`text-slate-600`): → `text-[var(--ds-text-muted)]`

**`priceColor`** — currently returns `text-emerald-400` or `text-red-400`. Change to:
```tsx
const priceColor = hover
  ? hover.isUp
    ? "text-[var(--ds-financial-gain)]"
    : "text-[var(--ds-financial-loss)]"
  : "text-[var(--ds-text-muted)]";
```

**Loading overlay** (currently `bg-slate-900/60`):
→ `bg-[var(--ds-bg-card)]/60`

**Loading text** (`text-slate-400`): → `text-[var(--ds-text-muted)]`

**Error text** (`text-red-400`): → `text-[var(--ds-status-error)]`

**No data text** (`text-slate-500`): → `text-[var(--ds-text-muted)]`

**Footer text** (`text-slate-500`): → `text-[var(--ds-text-muted)]`

**MarkerPopover** — this component has extensive dark-mode hardcoding (`bg-slate-950`, `border-slate-800`, `text-slate-100`, etc.). The popover is a compact dark overlay positioned over the chart canvas. Since the chart canvas is always dark when the app is in dark mode and always light in light mode, the popover background should match:
- Popover container: `bg-[var(--ds-bg-card)] border-[var(--ds-border-default)]` — this will be white on light and slate-900 on dark
- Header: `bg-[var(--ds-bg-card)] border-[var(--ds-border-muted)]`
- Title text: `text-[var(--ds-status-error)]`
- Date text: `text-[var(--ds-text-muted)]`
- Article headline links: `text-[var(--ds-text-primary)] hover:text-[var(--ds-text-accent)]`
- Reason/body text: `text-[var(--ds-text-secondary)]`
- Label text ("Expected move:", "Affected:"): `text-[var(--ds-text-muted)]`
- Expected move value: `text-[var(--ds-text-primary)]`
- Form type badge in SecFilingEntry: `bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] border-[var(--ds-border-default)]`
- Dividers: `divide-[var(--ds-border-muted)]`
- "View in News" and "View all filings" links: `text-[var(--ds-text-accent)] hover:opacity-80`
- "View on SEC" link: `text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)]`
- Source name: `text-[var(--ds-text-muted)]`
- Affected ticker chips (`bg-violet-900/60 text-violet-300 border-violet-700/40`): change to `bg-[color-mix(in_oklab,var(--ds-text-accent)_15%,transparent)] text-[var(--ds-text-accent)] border-[color-mix(in_oklab,var(--ds-text-accent)_30%,transparent)]`
- Section labels ("News Events", "SEC Filings"): `text-[var(--ds-text-muted)]`
- Close button: `text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)]`

**Verification:**
- Open a security detail page (e.g. `/security/BAC-PK`), toggle theme while viewing the price chart
- Chart canvas: correctly light (white bg, dark labels) in light mode; dark (slate-900 bg, light labels) in dark mode
- All UI chrome (range buttons, chart type toggle) visible in both themes
- Click a news marker → popover opens; verify it is readable in both themes
- Hover over the chart → OHLCV legend shows readable colors in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/components/PriceChart.tsx` — zero issues (hex colors in `applyOptions` and `categoryToMarkerStyle` are intentional, accepted)

**Dependencies:** T6E.2.3.

---

### T6E.3.6 — Fix WelcomeBanner and LandingPage (if present)

**Files:**
- Read: `frontend/src/components/WelcomeBanner.tsx`
- Read: `frontend/src/components/LandingPage.tsx`
- Modify if needed: either or both

**What to do:**

Read both components and apply the same pattern: replace any raw palette classes or `dark:` prefix pairs with `var(--ds-*)` token references.

Focus areas:
- Banner/hero background
- Heading and body text colors
- CTA button styling (keep `bg-blue-600` for primary CTA)
- Any decorative elements (dividers, background accents)

**Verification:**
- Navigate to the landing page or homepage in both themes
- Run audit script on both files — zero bare palette issues

**Dependencies:** T6E.1.1.

---

## Phase 4: Page-by-Page Fixes

**Convention for this phase:** In every step, the primary fix approach is:
1. Replace raw palette color pairs (`text-slate-900 dark:text-slate-100`) with a single token reference
2. Replace orphaned dark-only color classes with light+dark token that works in both themes
3. Replace the `text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300` link pattern with `text-[var(--ds-text-accent)] hover:underline` (accent color already switches per theme — it's blue in light, sky-400 in dark)

Pages are ordered by user-facing importance. Admin is last.

---

### T6E.4.1 — Fix Dashboard page (app/page.tsx)

**Files:**
- Modify: `frontend/src/app/page.tsx`

**What to do:**

The Dashboard is the most complex page with multiple dark-hardcoded sections. Work through it section by section:

**1. `pctColor()` helper** — If still using `text-emerald-400`/`text-red-400`, change to `text-[var(--ds-financial-gain)]`/`text-[var(--ds-financial-loss)]`.

**2. Market-Moving Alerts widget** — The entire widget is dark-hardcoded. Replace:
- Container: `bg-slate-800/60 border-red-900/50` → `bg-[var(--ds-bg-card-elevated)] border-[color-mix(in_oklab,var(--ds-status-error)_30%,transparent)]`
- Widget header background: `bg-red-950/30` → `bg-[color-mix(in_oklab,var(--ds-status-error)_8%,transparent)]`
- Alert row divider: `divide-slate-700/50` → `divide-[var(--ds-border-muted)]`
- Row hover: `hover:bg-slate-700/60` → `hover:bg-[var(--ds-bg-card-elevated)]`
- Headline text (`text-slate-100`): → `text-[var(--ds-text-primary)]`
- Reason text (`text-slate-400`): → `text-[var(--ds-text-muted)]`
- Ticker chip (`bg-slate-900 text-slate-300`): → `bg-[var(--ds-bg-card)] text-[var(--ds-text-secondary)]`
- Impact badge background (`bg-red-900/50`, `bg-amber-900/30`): → `color-mix(in oklab, var(--ds-status-error) 15%, transparent)` / `color-mix(in oklab, var(--ds-status-warning) 15%, transparent)` via inline style
- Alert count badge: similar token conversion

**3. News/movers table sections** — Replace every `text-slate-100`, `text-slate-200`, `text-slate-300`, `text-slate-400`, `text-slate-500`, `text-slate-600` with the corresponding semantic token.

**4. `BenchmarkCard` component** (defined inline in page.tsx if so) — Replace `text-slate-100`/`text-slate-400`/`bg-slate-700/50` with tokens.

**5. `ImpactBadge` popover** (inline component if defined in page.tsx) — Replace `bg-slate-900 border-slate-600 text-slate-300/400/500` with card/border tokens.

**6. Ticker/symbol links** — Replace every `dark:text-slate-100 hover:underline dark:hover:text-sky-300` pattern with `text-[var(--ds-text-accent)] hover:underline`.

**7. SVG hex colors in hardcoded chart bars** — If any inline SVG elements use `#34d399`, `#f87171`, or similar, change to `currentColor` with an appropriate token wrapper, or keep them if they are inside a `<canvas>` context where CSS cannot apply.

**Verification:**
- Navigate to Dashboard, toggle theme
- All sections visible and readable in both themes
- Market-Moving Alerts widget: visible border, readable text in both themes (not just dark)
- News event rows: readable in both themes
- Gain/loss colors: correct green/red in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/page.tsx` — zero bare palette issues

**Dependencies:** T6E.3.5.

---

### T6E.4.2 — Fix Security Detail page (app/security/[symbol]/page.tsx)

**Files:**
- Modify: `frontend/src/app/security/[symbol]/page.tsx`

**What to do:**

The security detail page is already well-tokenized. The remaining issues are:

**1. Ticker/symbol link pattern** — Find all instances of `text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300` and replace with `text-[var(--ds-text-accent)] hover:underline`. Also replace plain `text-sky-400` link colors.

**2. Any remaining raw `text-slate-500` for muted metadata labels** — replace with `text-[var(--ds-text-muted)]`.

**3. The preferred issues table `text-sky-400` YTW column cell** — replace with `text-[var(--ds-financial-gain)]` if it represents a positive yield, or `text-[var(--ds-text-accent)]` if it is a link/emphasis.

**4. The website link in the company header** — the `dark:text-slate-100 dark:hover:text-sky-300` should become `text-[var(--ds-text-accent)] hover:underline`.

**Verification:**
- Navigate to a security detail page, toggle theme
- All section headers, stat labels, table cells readable in both themes
- Symbol/ticker links correct accent color in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/security/[symbol]/page.tsx` — zero issues

**Dependencies:** T6E.2.3, T6E.2.4.

---

### T6E.4.3 — Fix Common Stock page (app/stock/[symbol]/page.tsx)

**Files:**
- Modify: `frontend/src/app/stock/[symbol]/page.tsx`

**What to do:**

Same pattern as security detail page. Issues are similar and minor:

**1. Website link** — same `dark:text-slate-100 dark:hover:text-sky-300` pattern → `text-[var(--ds-text-accent)] hover:underline`.

**2. Preferred issues table links** — same link pattern fix.

**3. `text-sky-400` YTW cell** — same fix as T6E.4.2.

**4. CEO label/value** — `text-slate-500` / `text-slate-300` → `text-[var(--ds-text-muted)]` / `text-[var(--ds-text-secondary)]`.

**5. `changeColor` helper** — If still returning `text-emerald-400`/`text-red-400`, change to `text-[var(--ds-financial-gain)]`/`text-[var(--ds-financial-loss)]`.

**Verification:**
- Navigate to a common stock page, toggle theme
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/stock/[symbol]/page.tsx` — zero issues

**Dependencies:** T6E.4.2.

---

### T6E.4.4 — Fix News page (app/news/page.tsx)

**Files:**
- Modify: `frontend/src/app/news/page.tsx`

**What to do:**

The news page is well-tokenized except for:

**1. `SECTIONS` array constants** — These embed hardcoded `accentColor` and `badgeClass` dark palette strings. Convert these to use DS status tokens:

For each section, map the `accentColor` and `badgeClass` to token pairs:
- "Dividend" section (orange): `accentColor: "text-[var(--ds-status-warning)]"`, badge: inline style using `color-mix(in oklab, var(--ds-status-warning) 12%, transparent)` + `color: var(--ds-status-warning)`
- "Redemption" section: `accentColor: "text-[var(--ds-status-error)]"`, badge: error tint
- "Earnings" (neutral/info): `accentColor: "text-[var(--ds-status-info)]"`, badge: info tint
- Other sections: map to closest status token

If the `SECTIONS` constant uses className strings that are consumed by JSX, split them into separate `colorClass` (for Tailwind class names) and `colorStyle` (for inline `style` objects where `color-mix` is needed) properties.

**2. `impactBadgeConfig()` function** — Returns hardcoded dark-mode badge container classes like `"bg-red-950/60 border border-red-700/50"`. Replace with:
- HIGH: `border border-[color-mix(in_oklab,var(--ds-status-error)_40%,transparent)] bg-[color-mix(in_oklab,var(--ds-status-error)_10%,transparent)]`
- MEDIUM: same pattern with `--ds-status-warning`
- These must be applied via inline style since `color-mix()` inside Tailwind `[]` syntax may not work in all contexts.

**3. Affected ticker links** — Replace `text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300` with `text-[var(--ds-text-accent)] hover:underline`.

**Verification:**
- Navigate to news page, toggle theme
- Section headers with colored accents visible in both themes
- Article impact badges readable in both themes (not dark-only wash)
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/news/page.tsx` — zero issues

**Dependencies:** T6E.2.2.

---

### T6E.4.5 — Fix Calendar page (app/calendar/page.tsx)

**Files:**
- Modify: `frontend/src/app/calendar/page.tsx`

**What to do:**

The calendar page has the most severe issue: the entire tier color system is dark-hardcoded.

**1. Tier constant maps** — Currently `TIER_HEADER_BG`, `TIER_DATE_COLOR`, `TIER_CELL_BG` are objects with hardcoded dark classes. Redesign these to use token pairs:

Replace the entire constant map approach with a `getTierStyles()` function that returns inline style objects using CSS custom properties, ensuring both themes work:

```tsx
type Tier = "today" | "tomorrow" | "soon" | "past" | "future";

function getTierHeaderClass(tier: Tier): string {
  // Returns Tailwind classes (non-color) + border approach
  const base = "border-b border-[var(--ds-border-muted)] py-1 text-center text-xs font-semibold uppercase tracking-wide";
  if (tier === "today") return `${base} text-[var(--ds-text-accent)]`;
  if (tier === "tomorrow") return `${base} text-[var(--ds-text-secondary)]`;
  return `${base} text-[var(--ds-text-muted)]`;
}

function getTierDateClass(tier: Tier): string {
  if (tier === "today") return "text-[var(--ds-text-accent)] font-bold";
  if (tier === "tomorrow") return "text-[var(--ds-text-primary)] font-semibold";
  if (tier === "past") return "text-[var(--ds-text-muted)]";
  return "text-[var(--ds-text-secondary)]";
}

function getTierCellClass(tier: Tier): string {
  if (tier === "today") return "bg-[color-mix(in_oklab,var(--ds-text-accent)_5%,transparent)]";
  if (tier === "past") return "opacity-60";
  return "";
}
```

Replace `TIER_HEADER_BG[tier]`, `TIER_DATE_COLOR[tier]`, and `TIER_CELL_BG[tier]` with calls to these functions.

**2. Column header background** (`bg-slate-800/30`):
→ `bg-[var(--ds-bg-card-elevated)]/30` or simply `bg-[var(--ds-bg-card-elevated)]`

**3. Loading spinner** (`border-sky-500`):
→ `border-[var(--ds-text-accent)]`

**4. Symbol/ticker links** — Replace `dark:text-slate-100 dark:hover:text-sky-300` links with `text-[var(--ds-text-accent)] hover:underline`.

**5. EPS/GICS row text** — Check for any remaining raw palette; replace with token equivalents.

**6. Earnings surprise positive/negative colors** — If using raw `text-green-400`/`text-red-400`, change to `text-[var(--ds-financial-gain)]`/`text-[var(--ds-financial-loss)]`.

**Verification:**
- Navigate to calendar page, toggle theme
- Today column: highlighted with accent color in both themes (blue in light, sky in dark)
- Past columns: visually de-emphasized in both themes
- Date labels readable in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/calendar/page.tsx` — zero issues

**Dependencies:** T6E.2.3.

---

### T6E.4.6 — Fix ETF Holdings page (app/etf-holdings/page.tsx)

**Files:**
- Modify: `frontend/src/app/etf-holdings/page.tsx`

**What to do:**

ETF Holdings has the most explicit light+dark paired raw palette usage. Every pair must become a single token.

**1. Label text pairs** — `text-slate-700 dark:text-slate-300` → `text-[var(--ds-text-secondary)]`

**2. Muted/loading text** — `text-slate-500 dark:text-slate-400` → `text-[var(--ds-text-muted)]`

**3. Footer border** — `border-slate-200 dark:border-slate-600` (appears 3×) → `border-[var(--ds-border-muted)]`

**4. Toggle buttons for compare filter** (the `bg-slate-200 text-slate-700 hover:bg-slate-300 dark:bg-slate-700 dark:text-slate-300 dark:hover:bg-slate-600` pattern):
→ Active: `bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-primary)]`
→ Inactive: `bg-[var(--ds-bg-card)] text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)]`

**5. Delta comparison cells**:
- Positive (`dark:bg-emerald-900/10`): → `bg-[color-mix(in_oklab,var(--ds-financial-gain)_8%,transparent)]`
- Negative (`dark:bg-red-900/10`): → `bg-[color-mix(in_oklab,var(--ds-financial-loss)_8%,transparent)]`

**6. Sort button hover** (`dark:hover:bg-slate-600`): → `hover:bg-[var(--ds-bg-card-elevated)]`

**7. Symbol links** — `dark:text-slate-100 dark:hover:text-sky-300` → `text-[var(--ds-text-accent)] hover:underline`

**8. Table header cells** — Any remaining `dark:bg-slate-700` header backgrounds → `bg-[var(--ds-bg-card-elevated)]`

**Verification:**
- Navigate to ETF Holdings, toggle theme
- Filter toggle buttons visible and functional in both themes (not washed out in light)
- Table footer borders visible in both themes
- Positive/negative delta cells have subtle tint in both themes
- Symbol links accent-colored in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/etf-holdings/page.tsx` — zero issues

**Dependencies:** T6E.2.3, T6E.2.4.

---

### T6E.4.7 — Fix Screener page (app/screener/page.tsx)

**Files:**
- Modify: `frontend/src/app/screener/page.tsx`

**What to do:**

The screener page has two main theme problem areas: the dropdown menus and the AG Grid.

**1. Preset / Load Saved / Column selector dropdowns** — These are entirely dark-hardcoded. Apply the same pattern as NavDropdown:
- Dropdown container: `bg-slate-800 border-slate-600` → `bg-[var(--ds-bg-card-elevated)] border-[var(--ds-border-default)]`
- Dropdown item text: `text-slate-200` → `text-[var(--ds-text-primary)]`
- Muted/secondary item text: `text-slate-400` → `text-[var(--ds-text-muted)]`
- Hover: `hover:bg-slate-700` → `hover:bg-[var(--ds-border-muted)]` (subtle bg shift)
- Separator: `border-slate-700` → `border-[var(--ds-border-muted)]`

**2. Pagination controls** — `text-slate-400` → `text-[var(--ds-text-muted)]`

**3. Loading text** — `text-slate-300` → `text-[var(--ds-text-secondary)]`

**4. AG Grid theme** — The grid uses `ag-theme-quartz` or a built-in theme class. Find the theme class applied to the grid container. Apply logic:
```tsx
const isDark = useMemo(() => {
  if (typeof document === "undefined") return true;
  return document.documentElement.classList.contains("dark");
}, []);
// Then reactively update it on theme change
```

The correct approach is to read the current theme class and pass it as a className to the grid container:

```tsx
// In the component body, add a state for the AG Grid theme class
const [agTheme, setAgTheme] = useState("ag-theme-quartz-dark");

useEffect(() => {
  const applyAgTheme = () => {
    const isDark = document.documentElement.classList.contains("dark");
    setAgTheme(isDark ? "ag-theme-quartz-dark" : "ag-theme-quartz");
  };
  applyAgTheme();
  const observer = new MutationObserver(() => applyAgTheme());
  observer.observe(document.documentElement, { attributes: true });
  return () => observer.disconnect();
}, []);
```

Then in JSX: `<div className={`${agTheme} w-full h-full`}>`.

Note: if the grid currently uses `ag-theme-alpine-dark` / `ag-theme-alpine`, use those instead. If it uses a custom theme, check whether AG Grid Community provides a built-in dark variant and switch to it.

**5. AG Grid cell financial colors** — If cells use `cellClass: () => "text-green-400"`, change to `cellClass: () => "text-[var(--ds-financial-gain)]"`. Note: AG Grid may not support CSS custom property syntax in cell classes if it builds its own style strings — test this. If `text-[var(--ds-financial-gain)]` does not apply correctly within AG Grid, use explicit hex values for cell classes only:
- Gain: `text-[#16a34a]` in `cellClassRules` for light mode, and handle via AG Grid's `getCellClassRules` + theme context
- This is the one acceptable exception to the token rule since AG Grid renders in its own DOM layer

**Verification:**
- Navigate to Screener, toggle theme
- All dropdown menus (Presets, Load Saved, Columns) readable in both themes
- AG Grid switches theme correctly — light grid in light mode, dark grid in dark mode
- Financial gain/loss cell colors visible in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/screener/page.tsx` — zero bare palette issues

**Dependencies:** T6E.2.4.

---

### T6E.4.8 — Fix Portfolio page (app/portfolio/page.tsx)

**Files:**
- Modify: `frontend/src/app/portfolio/page.tsx`

**What to do:**

The portfolio page is mostly clean. Three specific fixes:

**1. Near-ex-dividend row highlight** — currently `bg-amber-50/50 dark:bg-amber-950/10`. This is a proper paired class but uses raw palette. Replace with a token-based tint:
→ `bg-[color-mix(in_oklab,var(--ds-status-warning)_8%,transparent)]`
This single value will automatically adapt — lighter tint in light mode (warning is a vivid amber), less intrusive in dark mode.

**2. Symbol links** — Replace `dark:text-slate-100 dark:hover:text-sky-300` with `text-[var(--ds-text-accent)] hover:underline`.

**3. Any remaining `dark:bg-amber-950/10`** standalone usage → same token tint as above.

**Verification:**
- Navigate to Portfolio, add a holding to trigger the near-ex-dividend highlight
- Toggle theme — row highlight should be a subtle amber tint in both light and dark themes
- Symbol links: correct accent color in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/portfolio/page.tsx` — zero issues

**Dependencies:** T6E.2.3.

---

### T6E.4.9 — Fix Yield Calculator page (app/yield-calculator/page.tsx)

**Files:**
- Modify: `frontend/src/app/yield-calculator/page.tsx`

**What to do:**

Single fix: Replace the "View detail" symbol link `text-sm font-medium text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300` with `text-sm font-medium text-[var(--ds-text-accent)] hover:underline`.

**Verification:**
- Navigate to Yield Calculator and search a symbol
- "View detail" link is accent-colored (blue in light, sky in dark)
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/yield-calculator/page.tsx` — zero issues

**Dependencies:** T6E.2.4.

---

### T6E.4.10 — Fix SEC Filings page (app/sec-filings/page.tsx)

**Files:**
- Modify: `frontend/src/app/sec-filings/page.tsx`

**What to do:**

This file is the cleanest. Single fix: Replace affected ticker links `text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300` with `text-[var(--ds-text-accent)] hover:underline`.

**Verification:**
- Navigate to SEC Filings, trigger an ImpactBadge tooltip
- Affected ticker chips: accent-colored in both themes
- Toggle theme — entire page looks correct
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/sec-filings/page.tsx` — zero issues

**Dependencies:** T6E.2.2.

---

### T6E.4.11 — Fix Profile page (app/profile/page.tsx)

**Files:**
- Modify: `frontend/src/app/profile/page.tsx`

**What to do:**

**1. ImpactBadge medium variant override** — The profile page overrides the medium badge with `!bg-amber-900/40 !text-amber-300 !border-amber-700/40` (dark-only). Remove the `!important` overrides and replace with inline style:
```tsx
style={{
  background: `color-mix(in oklab, var(--ds-status-warning) 12%, transparent)`,
  color: `var(--ds-status-warning)`,
  border: `1px solid color-mix(in oklab, var(--ds-status-warning) 30%, transparent)`,
}}
```

**2. Current plan card highlight** — `bg-blue-950/20 dark:bg-blue-950/30` → Replace with a subtle info tint:
→ `bg-[color-mix(in_oklab,var(--ds-status-info)_8%,transparent)]`

**3. Toggle switch knob** — If using `bg-white` for the knob on a dark track, add `dark:bg-slate-200` or simply use `bg-[var(--ds-bg-input)]` which is white in light and slate-800 in dark. For the knob specifically, use `bg-white dark:bg-slate-100` (the knob should stay near-white to contrast the colored track in both themes).

**Verification:**
- Navigate to Profile page, toggle theme
- Medium impact badge filter: amber tint visible in both themes (not dark-only wash)
- Plan highlight: subtle blue tint visible in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/profile/page.tsx` — zero issues

**Dependencies:** T6E.2.2.

---

### T6E.4.12 — Verify Login and Register pages (no changes expected)

**Files:**
- Read: `frontend/src/app/login/page.tsx`
- Read: `frontend/src/app/register/page.tsx`

**What to do:**

These pages are already fully tokenized per the audit. Read both files and run the audit script to confirm zero issues. If any are found (false negatives from the audit), fix them using the standard token replacement patterns.

**Verification:**
- Navigate to Login and Register pages, toggle theme
- All form elements, error messages, links readable in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/login/page.tsx` — zero issues
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/register/page.tsx` — zero issues

**Dependencies:** T6E.2.4.

---

### T6E.4.13 — Verify Groups and Maps pages (minimal or no changes)

**Files:**
- Read: `frontend/src/app/groups/page.tsx`
- Read: `frontend/src/app/maps/page.tsx`

**What to do:**

Groups is fully tokenized; Maps delegates to the treemap component (fixed in Phase 5). Read both and run audit. If groups has zero issues, no changes needed. Maps page itself should also be clean.

**Verification:**
- Navigate to Groups and Maps, toggle theme — confirm both look correct
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/groups/page.tsx` — zero issues
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/maps/page.tsx` — zero issues

**Dependencies:** T6E.5.2 (for Maps, which depends on the treemap fix).

---

### T6E.4.14 — Fix Admin page (app/admin/page.tsx) — light theme pass

**Files:**
- Modify: `frontend/src/app/admin/page.tsx`

**What to do:**

Run the audit script on the admin page to find all issues:
```
node frontend/scripts/theme-audit.mjs --file=frontend/src/app/admin/page.tsx
```

The admin page is already partially tokenized (DS components in the outer shell). The body of the page (data tables, result panels, status readouts) may still have ad-hoc slate classes.

Apply the standard token replacement pass:
1. All `text-slate-*` muted/secondary → token equivalents
2. All `bg-slate-*` panel backgrounds → card/elevated tokens
3. All `border-slate-*` → border token equivalents
4. Any status/result coloring → status token equivalents
5. Any `dark:` prefix pairs → single token

Deprioritize purely decorative elements. Focus on: headers of result sections, data value rows, success/error status indicators, and table cells.

**Verification:**
- Navigate to Admin page, toggle theme
- Section headers and result panels readable in both themes
- Status indicators (success/error results) correct in both themes
- Run `node frontend/scripts/theme-audit.mjs --file=frontend/src/app/admin/page.tsx` — zero issues

**Dependencies:** T6E.2.3, T6E.2.4.

---

## Phase 5: Charts and Visualization Theming

### T6E.5.1 — PriceChart Lightweight Charts theme switching (covered in T6E.3.5)

**Note:** PriceChart theming was fully addressed in T6E.3.5 (Phase 3). This step is a verification checkpoint only.

**Files:**
- Read: `frontend/src/components/PriceChart.tsx`

**What to do:**

Confirm the MutationObserver theme watcher added in T6E.3.5 is present and correct. Open a security detail page and rapidly toggle theme 3-4 times to verify the chart smoothly re-renders in each theme.

**Verification:**
- Rapid theme toggles do not cause chart errors or stuck states
- Chart is never invisible (white-on-white or dark-on-dark)
- Console has no errors during theme switching

**Dependencies:** T6E.3.5.

---

### T6E.5.2 — Fix D3 Treemap component (Maps page)

**Files:**
- Find and read: `frontend/src/components/` or `frontend/src/app/maps/` — locate the treemap component file (likely `Treemap.tsx`, `StockTreemap.tsx`, or `CommonStockTreemap.tsx`)
- Modify: that component

**What to do:**

First, find the treemap component: run `node frontend/scripts/theme-audit.mjs` and look for which component file in `frontend/src/components/` shows issues. Alternatively, search for `d3` import references.

The D3 treemap renders SVG tiles and tooltips. According to the spec:
- **Tile fill colors** are data-driven (CY or change%) — do NOT change them
- **Text labels** on tiles: If hardcoded dark hex, change to readable tokens. Use `var(--ds-text-primary)` via a CSS class or SVG `fill` attribute
- **Tooltip** (if rendered as HTML div): Apply same pattern as other popover fixes — `bg-[var(--ds-bg-card-elevated)] border-[var(--ds-border-default)] text-[var(--ds-text-primary)]`
- **Control buttons** (zoom reset, metric selectors): Replace dark palette classes with token classes
- **Legend/axis labels**: `text-[var(--ds-text-muted)]`

For SVG text elements, inline style or the `fill="currentColor"` + CSS class approach:
```tsx
// In the D3 selection
.text.attr("fill", "var(--ds-text-primary)")
// or apply a class
.text.attr("class", "fill-[var(--ds-text-primary)]")
```

**Verification:**
- Navigate to Maps page, toggle theme
- Tile fill colors unchanged (data-driven — correct)
- Tile text labels readable in both themes (not invisible white-on-white in light)
- Tooltip readable in both themes
- Control buttons (metric toggle, zoom) readable and functional in both themes
- Run `node frontend/scripts/theme-audit.mjs` and confirm the treemap component file shows zero issues

**Dependencies:** T6E.1.1.

---

### T6E.5.3 — Fix AG Grid screener theme switch (covered in T6E.4.7)

**Note:** AG Grid theme switching was addressed in T6E.4.7. This step verifies the behavior under load.

**Files:**
- Read: `frontend/src/app/screener/page.tsx`

**What to do:**

Open the screener with data loaded (~700 rows). Toggle theme. Confirm:
1. The AG Grid re-renders with the correct theme class (`ag-theme-quartz` vs `ag-theme-quartz-dark`)
2. No layout shift or cell clipping occurs on theme switch
3. Column headers, cell text, pagination controls all update correctly
4. Financial gain/loss cell colors remain visible in both themes

**Verification:**
- Load screener, confirm data loads
- Toggle theme — grid switches cleanly
- Console: zero errors

**Dependencies:** T6E.4.7.

---

### T6E.5.4 — Verify Dashboard breadth bars and market overview visualizations

**Files:**
- Read: `frontend/src/app/page.tsx` (after T6E.4.1 fixes)

**What to do:**

The Dashboard has inline chart/visualization components (market breadth stacked bars, benchmark change indicators). Confirm:

1. **Market breadth bars** — Stacked bar segments use gain/loss/neutral colors. Verify these are now using `var(--ds-financial-*)` tokens (applied in T6E.4.1). If they use hardcoded hex in SVG attributes (e.g. `fill="#22c55e"`), those cannot use CSS custom properties. Accept this as a documented exception — the colors are universally recognizable (standard green/red).

2. **Benchmark change cells** — Positive/negative percentage changes use gain/loss token colors (applied in T6E.4.1). Verify.

3. **Any inline SVG gradients or fills** — Document any remaining hex-in-SVG cases in `docs/BETA/TRACK6E_AUDIT_BASELINE.md` as accepted exceptions.

**Verification:**
- Navigate to Dashboard, toggle theme
- Breadth bars visible in both themes
- Benchmark/mover gain-loss colors correct in both themes
- Note any SVG hex exceptions as "accepted — canvas/SVG rendering limitation"

**Dependencies:** T6E.4.1.

---

## Phase 6: Contrast Verification and Theme Transition Polish

### T6E.6.1 — Add FOUC prevention script to root layout

**Files:**
- Modify: `frontend/src/app/layout.tsx`

**What to do:**

Currently, the root layout initializes with `className="dark"` on the `<html>` element. The `ThemeToggle` reads localStorage in a `useEffect` (client-side only). This means there is a flash of unstyled content (FOUC): the page renders dark on the server, then if the user's stored preference is "light", it briefly shows dark before switching to light after hydration.

Fix this by adding an inline `<script>` in the `<head>` that reads localStorage and applies the theme class BEFORE React hydrates. This script runs synchronously, so it prevents the flash:

```tsx
// In layout.tsx, inside <html> before <body>:
<head>
  <script
    dangerouslySetInnerHTML={{
      __html: `
        (function() {
          try {
            var theme = localStorage.getItem('theme');
            if (theme === 'light') {
              document.documentElement.classList.remove('dark');
            } else {
              document.documentElement.classList.add('dark');
            }
          } catch(e) {}
        })();
      `,
    }}
  />
</head>
```

Also change the default `<html className="dark">` to `<html>` — the script handles the class, so the static default is no longer needed (it would still flash dark briefly in light-mode users).

Update `layout.tsx` body classes to use token-based body background. Currently: `bg-slate-100 text-slate-900 dark:bg-slate-950 dark:text-slate-100`. Change to:
→ `bg-[var(--ds-bg-page)] text-[var(--ds-text-primary)]`
Remove the `transition-colors` if it causes a flash — it should be kept but verify it doesn't cause a noticeable delay on initial load.

**Verification:**
1. Set theme to "light" (via toggle) — refresh the page — there should be NO dark flash before the page loads in light mode
2. Set theme to "dark" — refresh — stays dark from first paint
3. Open in a private/incognito window (no localStorage) — defaults to dark (fallback behavior)
4. Hard-refresh (Ctrl+F5) in both themes — no flash

**Dependencies:** None (standalone fix).

---

### T6E.6.2 — Verify theme persistence across navigations

**Files:**
- Read: `frontend/src/components/ThemeToggle.tsx`

**What to do:**

Verify the current theme toggle mechanism works correctly for:
1. Client-side Next.js navigation (Link component)
2. Page reload
3. New tab / session restore

The `ThemeToggle` already uses `localStorage`. With the FOUC script from T6E.6.1, theme should persist on page reload and new tabs. Verify each scenario.

If any issue is found (e.g. `ThemeToggle` initializes `useState("dark")` before reading localStorage, causing a brief incorrect state), fix by using a lazy initializer:

```tsx
const [theme, setTheme] = useState<Theme>(() => {
  if (typeof window === "undefined") return "dark";
  const stored = localStorage.getItem("theme");
  return stored === "light" ? "light" : "dark";
});
```

**Verification:**
- Set to light → navigate to another page via Link → stays light
- Set to light → refresh → stays light
- Set to dark → both navigation types → stays dark
- Both themes: no flash of wrong theme during navigation

**Dependencies:** T6E.6.1.

---

### T6E.6.3 — Contrast spot-check: key text/background combinations

**Files:**
- No code changes (read-only verification pass)
- Update: `docs/BETA/TRACK6E_AUDIT_BASELINE.md` with contrast results

**What to do:**

Manually verify WCAG AA contrast ratios for the following key combinations. Use browser DevTools (Accessibility tab → contrast checker) or a browser extension.

**Light theme checks:**
1. `--ds-text-primary` on `--ds-bg-page`: Body text on page background. Target: ≥4.5:1. Expected pass (very dark text on very light bg).
2. `--ds-text-primary` on `--ds-bg-card`: Body text on card surface. Target: ≥4.5:1.
3. `--ds-text-secondary` on `--ds-bg-card`: Secondary text on card. Target: ≥4.5:1 for body-size text.
4. `--ds-text-muted` on `--ds-bg-card`: Muted text on card. Target: ≥3:1 (used for captions — can be large). If it fails 4.5:1, ensure it's only used for large text (≥18px) or bold text (≥14px bold).
5. `--ds-financial-gain` on `--ds-bg-card`: Green gain text on card. Target: ≥4.5:1.
6. `--ds-financial-loss` on `--ds-bg-card`: Red loss text on card. Target: ≥4.5:1.
7. `--ds-text-accent` on `--ds-bg-card`: Link/accent text on card. Target: ≥4.5:1.
8. Button text (white) on `bg-blue-600`: ≥4.5:1.

**Dark theme checks:**
1. `--ds-text-primary` (#f1f5f9) on `--ds-bg-page` (#020617): Target ≥4.5:1.
2. `--ds-text-primary` on `--ds-bg-card` (#0f172a): Target ≥4.5:1.
3. `--ds-text-secondary` (#cbd5e1) on `--ds-bg-card` (#0f172a): Target ≥4.5:1.
4. `--ds-text-muted` (#64748b) on `--ds-bg-card` (#0f172a): Note — this is slate-500 on slate-900. Calculate the ratio. If it fails 4.5:1 for muted small text, document it as "accepted: muted caption text, not primary reading content."
5. `--ds-financial-gain` on `--ds-bg-card`: Target ≥4.5:1.
6. `--ds-financial-loss` on `--ds-bg-card`: Target ≥4.5:1.
7. `--ds-text-accent` (#38bdf8) on `--ds-bg-card` (#0f172a): Target ≥4.5:1.

For any failures at 4.5:1 on primary reading text, adjust the token value in `design-tokens.css` to increase contrast. Do NOT adjust for muted captions that fail — document them as accepted deviations.

Write the contrast check results in a `## Contrast Verification` section at the bottom of `docs/BETA/TRACK6E_AUDIT_BASELINE.md`.

**Verification:**
- All primary and secondary text combinations pass WCAG AA in both themes
- Financial gain/loss text passes WCAG AA in both themes
- Documented deviations: only muted captions on card backgrounds (used for non-critical metadata)

**Dependencies:** All previous steps.

---

### T6E.6.4 — Fix any contrast failures found in T6E.6.3

**Files:**
- Modify if needed: `frontend/src/styles/design-tokens.css`

**What to do:**

If T6E.6.3 found any token value that fails WCAG AA for primary or secondary text, adjust the token value here. Common adjustments:

- `--ds-text-muted` in light mode: If it fails on card bg, darken slightly (lower OKLCH lightness value). Current: `oklch(0.55 0.012 257.74)`. Try `oklch(0.45 0.012 257.74)` for better contrast.
- `--ds-financial-gain` in light mode: If it fails on light card bg, darken. Current: `oklch(0.7 0.17 149.579)`. Try `oklch(0.55 0.17 149.579)`.
- `--ds-financial-loss` in light mode: Similar adjustment.
- `--ds-text-accent` in light mode: If `oklch(0.53 0.177 256.796)` fails, try `oklch(0.45 0.177 256.796)` (deeper blue).

After each adjustment, visually verify the dark theme still looks good (tokens only override light mode in `:root` — the `.dark` block is not changed unless the dark value also fails).

**Verification:**
- Re-run contrast checks from T6E.6.3 on any adjusted tokens
- All previously failing combinations now pass WCAG AA
- Dark theme visual appearance is unchanged (dark token values not modified)

**Dependencies:** T6E.6.3.

---

### T6E.6.5 — Final full audit run and cleanup

**Files:**
- Modify if needed: any remaining files with issues
- Update: `docs/BETA/TRACK6E_AUDIT_BASELINE.md` with final status

**What to do:**

Run the full audit:
```
npm --prefix frontend run audit:theme
```

Review all remaining issues. For each:
- If it is a fixable palette class: apply the standard token replacement
- If it is an intentional exception (hex in canvas/SVG, `bg-blue-600` primary button, `applyOptions` chart hex values, SVG marker fill colors in `PriceChart.tsx`): add a comment `{/* intentional: canvas API does not support CSS custom properties */}` or similar inline comment

Update `docs/BETA/TRACK6E_AUDIT_BASELINE.md` with a final section:

```markdown
## Final Audit Results

Run: `npm --prefix frontend run audit:theme`

**Issues resolved:** [N] issues fixed across [M] files.

**Accepted exceptions:**
- `PriceChart.tsx`: Hex color values in `applyOptions` (Lightweight Charts canvas API does not support CSS custom properties)
- `PriceChart.tsx`: Hex color values in `categoryToMarkerStyle()` (rendered as chart marker fills on canvas)
- `frontend/src/components/ui/Button.tsx`: `bg-blue-600` primary button (intentional brand color, not theme-variable)
- `Header.tsx` / `GlobalSearch.tsx`: `focus:ring-blue-500` interactive focus ring (intentional blue affordance)
- D3 treemap tile fills: data-driven colors, intentionally not theme-variable
```

**Verification:**
- Audit script runs and reports zero non-exception issues
- All pages render correctly in both themes after all fixes
- `docs/BETA/TRACK6E_AUDIT_BASELINE.md` updated with final status

**Dependencies:** All previous steps.

---

## Completion Checklist

Before marking Track 6E complete, verify all of the following:

### Functional
- [ ] `npm --prefix frontend run audit:theme` reports zero issues (except documented exceptions)
- [ ] Theme toggle works on every page without page refresh
- [ ] Theme preference persists across page reloads (localStorage)
- [ ] No FOUC on initial load in either theme (T6E.6.1 script in place)

### Visual (toggle between themes and verify)
- [ ] Header: nav links, dropdowns, user menu, search bar all correct in both themes
- [ ] Footer: text and links readable in both themes
- [ ] Dashboard: all sections including Market-Moving Alerts visible in both themes
- [ ] Security Detail: stats, tables, PriceChart visible in both themes
- [ ] Screener: AG Grid switches theme; dropdown menus readable in both themes
- [ ] ETF Holdings: filter toggles, table, comparison deltas visible in both themes
- [ ] News: section badges, article rows, impact badges correct in both themes
- [ ] SEC Filings: ImpactBadge tooltip readable in both themes
- [ ] Calendar: tier columns (today/past/future) visually distinct in both themes
- [ ] Maps / Treemap: tile labels and controls readable in both themes
- [ ] Portfolio: row highlight (near-ex-div) visible in both themes
- [ ] Yield Calculator: all form fields and results readable in both themes
- [ ] Login/Register: form elements fully readable in both themes
- [ ] Profile: badge filters and plan card readable in both themes
- [ ] Admin: result panels and tables readable in both themes

### Contrast (WCAG AA)
- [ ] Primary text on page/card backgrounds: ≥4.5:1 in both themes
- [ ] Secondary text on card backgrounds: ≥4.5:1 in both themes
- [ ] Financial gain/loss text on card backgrounds: ≥4.5:1 in both themes
- [ ] Link/accent text on card backgrounds: ≥4.5:1 in both themes
- [ ] Muted text: may fail AA on smallest sizes — documented as accepted

---

## Step Dependency Tree (Quick Reference)

```
T6E.1.1 → T6E.1.2 → T6E.1.3
T6E.1.1 → T6E.2.1–2.4
T6E.2.1 → T6E.3.1 → T6E.3.2 → T6E.3.3
T6E.2.2 → T6E.3.4
T6E.2.3 → T6E.3.5
T6E.1.1 → T6E.3.6
T6E.3.5 → T6E.4.1 → T6E.5.4
T6E.2.3 → T6E.4.2 → T6E.4.3
T6E.2.2 → T6E.4.4
T6E.2.3 → T6E.4.5
T6E.2.3, T6E.2.4 → T6E.4.6
T6E.2.4 → T6E.4.7 → T6E.5.3
T6E.2.3 → T6E.4.8
T6E.2.4 → T6E.4.9, T6E.4.10, T6E.4.11, T6E.4.12
T6E.5.2 → T6E.4.13
T6E.2.3, T6E.2.4 → T6E.4.14
T6E.1.1 → T6E.5.2
T6E.6.1 → T6E.6.2
T6E.* (all) → T6E.6.3 → T6E.6.4 → T6E.6.5
```

---

## File Change Summary

| File | Action | Phase |
|---|---|---|
| `frontend/scripts/theme-audit.mjs` | Create | 1 |
| `frontend/package.json` | Modify (add script) | 1 |
| `docs/BETA/TRACK6E_AUDIT_BASELINE.md` | Create | 1 |
| `frontend/src/components/ui/Button.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/Badge.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/Card.tsx` | Verify | 2 |
| `frontend/src/components/ui/SectionHeading.tsx` | Verify | 2 |
| `frontend/src/components/ui/StatDisplay.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/Skeleton.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/Table.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/FormField.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/Input.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/Select.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/Textarea.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/EmptyState.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/PageShell.tsx` | Verify/fix | 2 |
| `frontend/src/components/ui/PageHeader.tsx` | Verify/fix | 2 |
| `frontend/src/components/NavDropdown.tsx` | Modify (full token migration) | 3 |
| `frontend/src/components/Header.tsx` | Modify (token migration) | 3 |
| `frontend/src/components/Footer.tsx` | Modify (token migration) | 3 |
| `frontend/src/components/GlobalSearch.tsx` | Modify (token migration + badge styles) | 3 |
| `frontend/src/components/PriceChart.tsx` | Modify (MutationObserver + UI chrome tokens) | 3 |
| `frontend/src/components/WelcomeBanner.tsx` | Verify/fix | 3 |
| `frontend/src/components/LandingPage.tsx` | Verify/fix | 3 |
| `frontend/src/app/page.tsx` | Modify (heavy — alerts widget + all tokens) | 4 |
| `frontend/src/app/security/[symbol]/page.tsx` | Modify (minor — link tokens) | 4 |
| `frontend/src/app/stock/[symbol]/page.tsx` | Modify (minor — link tokens) | 4 |
| `frontend/src/app/news/page.tsx` | Modify (SECTIONS constants + badge styles) | 4 |
| `frontend/src/app/calendar/page.tsx` | Modify (tier system rewrite) | 4 |
| `frontend/src/app/etf-holdings/page.tsx` | Modify (many dark: pairs → tokens) | 4 |
| `frontend/src/app/screener/page.tsx` | Modify (dropdowns + AG Grid theme) | 4 |
| `frontend/src/app/portfolio/page.tsx` | Modify (row highlight + links) | 4 |
| `frontend/src/app/yield-calculator/page.tsx` | Modify (one link) | 4 |
| `frontend/src/app/sec-filings/page.tsx` | Modify (one link) | 4 |
| `frontend/src/app/profile/page.tsx` | Modify (badge override + plan highlight) | 4 |
| `frontend/src/app/login/page.tsx` | Verify only | 4 |
| `frontend/src/app/register/page.tsx` | Verify only | 4 |
| `frontend/src/app/groups/page.tsx` | Verify only | 4 |
| `frontend/src/app/maps/page.tsx` | Verify only | 4/5 |
| `frontend/src/app/admin/page.tsx` | Modify (token pass on data sections) | 4 |
| Treemap component file | Modify (labels + tooltip + controls) | 5 |
| `frontend/src/app/layout.tsx` | Modify (FOUC script + body token classes) | 6 |
| `frontend/src/components/ThemeToggle.tsx` | Verify/fix (lazy init) | 6 |
| `frontend/src/styles/design-tokens.css` | Modify if contrast fails (token adjustments) | 6 |
| `docs/BETA/TRACK6E_AUDIT_BASELINE.md` | Update (final results) | 6 |
