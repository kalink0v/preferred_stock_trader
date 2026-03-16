# Track 6A: Design System Foundation Execution Plan

> **Scope:** Build a shared design-system foundation for Track 6 without restyling feature pages yet.
> **Branch/worktree context:** Continue in beta worktree (current workflow).
> **Out of scope:** Business logic changes, data fetching changes, AG Grid theme overhaul, page-by-page redesign (Tracks 6B-6G).

## Goal

Create a minimal, practical design-system baseline for a 50-200 user beta so all later UX tracks can move faster and stay visually consistent.

## Constraints

- Tailwind CSS v4 only (`@theme`, CSS custom properties, utility composition).
- Dark mode remains default; light mode parity is required.
- No third-party UI library (no shadcn/Radix/MUI).
- No page restyling in this track; only foundations and references.

## Current Audit Snapshot (pre-plan reconnaissance)

Observed across `layout`, `Header/Footer/ThemeToggle`, and key pages (`home`, `screener`, `security detail`, `news`, `calendar`, `portfolio`, `admin`, `login`, `profile`):

- Color usage is mostly ad hoc `slate-*` + many direct status/accent palettes (`blue`, `sky`, `emerald`, `green`, `amber`, `red`, `violet`, `indigo`) with mixed opacities.
- Surface patterns vary by page (`bg-slate-900`, `bg-slate-800/60`, `bg-white`, `bg-slate-100`, etc.) instead of semantic tokens.
- Border radius is inconsistent (`rounded`, `rounded-md`, `rounded-lg`, `rounded-xl`, `rounded-2xl`, `rounded-full`).
- Typography includes many micro-sizes (`text-[9px]`, `text-[10px]`, `text-[11px]`) plus standard scales; hierarchy is inconsistent between pages.
- Spacing rhythm varies (`p-3` vs `p-4` vs `p-5` vs `p-6`, mixed gaps and section spacing).
- Buttons/badges/stat rows are duplicated with slight visual drift.

This is sufficient to justify 6A-first sequencing before 6B-6G.

---

## Phase 1: Audit Current Patterns (read-only outputs)

### T6A.1.1 - Create token extraction script for audited pages
- **Files to create/modify:**
  - Create `frontend/scripts/design-system/extract-style-tokens.ts`
- **What to do:**
  - Build a script that scans only the 9 Track-6A target pages:
    - `frontend/src/app/page.tsx`
    - `frontend/src/app/screener/page.tsx`
    - `frontend/src/app/security/[symbol]/page.tsx`
    - `frontend/src/app/news/page.tsx`
    - `frontend/src/app/calendar/page.tsx`
    - `frontend/src/app/portfolio/page.tsx`
    - `frontend/src/app/admin/page.tsx`
    - `frontend/src/app/login/page.tsx`
    - `frontend/src/app/profile/page.tsx`
  - Extract distinct utility tokens for: colors, spacing, radius, shadows, font-size, font-weight.
  - Output machine-readable JSON for deterministic audit updates.
- **Verification:**
  - Run `node frontend/scripts/design-system/extract-style-tokens.ts`.
  - Confirm JSON output contains all six categories and non-empty lists.
- **Dependencies:** None.

### T6A.1.2 - Commit raw audit artifact
- **Files to create/modify:**
  - Create `docs/BETA/TRACK6A_TOKEN_AUDIT_RAW.json`
- **What to do:**
  - Save script output as the canonical raw token inventory.
  - Keep keys sorted for stable diffs.
- **Verification:**
  - Re-run extraction script; compare output to file and confirm no diff.
- **Dependencies:** `T6A.1.1`.

### T6A.1.3 - Write concise inconsistency summary
- **Files to create/modify:**
  - Create `docs/BETA/TRACK6A_TOKEN_AUDIT_SUMMARY.md`
- **What to do:**
  - Summarize where inconsistencies appear (cards, buttons, badges, headings, spacing, typography).
  - Include top 10 normalization targets for Tracks 6B-6G.
- **Verification:**
  - Confirm summary references all required categories (color, spacing, radius, shadow, font-size, font-weight).
- **Dependencies:** `T6A.1.2`.

### T6A.1.4 - Add audit npm script for repeatability
- **Files to create/modify:**
  - Modify `frontend/package.json`
- **What to do:**
  - Add script alias (example: `audit:design-tokens`) that runs extraction.
- **Verification:**
  - Run `npm --prefix frontend run audit:design-tokens` successfully.
- **Dependencies:** `T6A.1.1`.

---

## Phase 2: Define Tokens (colors, typography, spacing)

### T6A.2.1 - Add semantic token source file using Tailwind v4
- **Files to create/modify:**
  - Create `frontend/src/styles/design-tokens.css`
- **What to do:**
  - Define semantic CSS custom properties and `@theme` mappings for:
    - Backgrounds: page, card, elevated-card, input.
    - Text: primary, secondary, muted, accent.
    - Borders: default, muted, strong.
    - Status: success, warning, error, info.
    - Financial: gain, loss, neutral.
  - Define `:root` (light) and `.dark` (dark default in app) variants.
- **Verification:**
  - Confirm file contains both light and dark tokens for every semantic role.
- **Dependencies:** `T6A.1.3`.

### T6A.2.2 - Wire token file into global CSS entrypoint
- **Files to create/modify:**
  - Modify `frontend/src/app/globals.css`
- **What to do:**
  - Import `design-tokens.css`.
  - Keep existing Tailwind v4 directives intact.
- **Verification:**
  - Run frontend and confirm no CSS build/import errors.
- **Dependencies:** `T6A.2.1`.

### T6A.2.3 - Define typography scale tokens
- **Files to create/modify:**
  - Modify `frontend/src/styles/design-tokens.css`
- **What to do:**
  - Add semantic typography tokens:
    - `h1`, `h2`, `h3`, `h4`
    - `body`, `body-sm`, `caption`
    - `data-value` (tabular numerals / mono-friendly treatment)
  - Include size, line-height, font-weight, and letter-spacing rules.
- **Verification:**
  - Confirm every type role has explicit token values and no duplicates by intent.
- **Dependencies:** `T6A.2.1`.

### T6A.2.4 - Define spacing/layout tokens
- **Files to create/modify:**
  - Modify `frontend/src/styles/design-tokens.css`
- **What to do:**
  - Add semantic spacing variables for:
    - page horizontal/vertical padding
    - section gaps
    - card padding
    - control spacing
    - max content widths (`content`, `wide`).
  - Define canonical section grid approach for dashboard/detail/list pages.
- **Verification:**
  - Token set includes all required spacing roles and max-width roles.
- **Dependencies:** `T6A.2.1`.

### T6A.2.5 - Add DS utility aliases for token consumption
- **Files to create/modify:**
  - Create `frontend/src/styles/design-utilities.css`
  - Modify `frontend/src/app/globals.css` (import)
- **What to do:**
  - Add small semantic utility classes (example naming):
    - layout: `.ds-page`, `.ds-section`, `.ds-container`
    - typography: `.ds-h1`, `.ds-h2`, `.ds-body`, `.ds-caption`, `.ds-data`
    - surfaces: `.ds-surface`, `.ds-surface-elevated`, `.ds-border`
  - Keep classes composable and minimal.
- **Verification:**
  - CSS compiles and utilities are available without conflict.
- **Dependencies:** `T6A.2.2`, `T6A.2.3`, `T6A.2.4`.

### T6A.2.6 - Publish color mapping table for Tailwind usage
- **Files to create/modify:**
  - Create `docs/BETA/TRACK6A_COLOR_MAPPING.md`
- **What to do:**
  - Map each semantic token to approved utility usage patterns.
  - Include dark/light behavior and financial color guidance.
- **Verification:**
  - Document covers all required palettes from Track 6A scope.
- **Dependencies:** `T6A.2.1`.

---

## Phase 3: Build Shared Component Patterns

### T6A.3.1 - Create DS component folder and exports
- **Files to create/modify:**
  - Create `frontend/src/components/ui/index.ts`
  - Create `frontend/src/components/ui/types.ts`
- **What to do:**
  - Establish a lightweight UI primitives folder and typed variant interfaces.
  - Keep API surface intentionally small.
- **Verification:**
  - TypeScript compiles with no unresolved exports.
- **Dependencies:** `T6A.2.5`.

### T6A.3.2 - Implement card pattern variants
- **Files to create/modify:**
  - Create `frontend/src/components/ui/Card.tsx`
- **What to do:**
  - Implement variants: `default`, `elevated`, `interactive`.
  - Include optional header/footer slots.
- **Verification:**
  - Variant classes match semantic tokens and pass TS checks.
- **Dependencies:** `T6A.3.1`.

### T6A.3.3 - Implement button pattern variants/sizes
- **Files to create/modify:**
  - Create `frontend/src/components/ui/Button.tsx`
- **What to do:**
  - Variants: `primary`, `secondary`, `danger`, `ghost`.
  - **Primary variant color:** Use Tailwind `bg-blue-600` / `hover:bg-blue-500` (canonical CTA color for Log In, Create Account, and all primary actions). Do not use `--ds-text-accent` for primary button fill.
  - Sizes: `sm`, `md`, `lg`.
  - Include disabled/loading visual states.
- **Verification:**
  - Buttons render with consistent classes; no duplicate variant logic.
- **Dependencies:** `T6A.3.1`.

### T6A.3.4 - Implement badge pattern variants
- **Files to create/modify:**
  - Create `frontend/src/components/ui/Badge.tsx`
- **What to do:**
  - Variants for status, category, ticker.
  - Include financial gain/loss/neutral options.
- **Verification:**
  - Badge variants map to semantic color tokens only.
- **Dependencies:** `T6A.3.1`, `T6A.2.6`.

### T6A.3.5 - Implement stat display pattern
- **Files to create/modify:**
  - Create `frontend/src/components/ui/StatDisplay.tsx`
- **What to do:**
  - Build `label + value` pattern with optional delta indicator and trend color.
  - Use tabular numerals for data values.
- **Verification:**
  - Value alignment and positive/negative coloring are consistent in both themes.
- **Dependencies:** `T6A.3.1`, `T6A.2.3`.

### T6A.3.6 - Implement section heading pattern
- **Files to create/modify:**
  - Create `frontend/src/components/ui/SectionHeading.tsx`
- **What to do:**
  - Title + optional right-side action (button/link), with consistent spacing.
- **Verification:**
  - Component handles title-only and title+action layouts without custom page overrides.
- **Dependencies:** `T6A.3.1`.

### T6A.3.7 - Implement non-AG table pattern
- **Files to create/modify:**
  - Create `frontend/src/components/ui/Table.tsx`
- **What to do:**
  - Provide structural wrappers and classes for headers/rows/cells for detail/admin/calendar-style tables.
  - Include density options (`compact`, `default`).
- **Verification:**
  - Table classes cover striped/hover/empty row states and theme parity.
- **Dependencies:** `T6A.3.1`.

### T6A.3.8 - Implement form element patterns
- **Files to create/modify:**
  - Create `frontend/src/components/ui/FormField.tsx`
  - Create `frontend/src/components/ui/Input.tsx`
  - Create `frontend/src/components/ui/Select.tsx`
  - Create `frontend/src/components/ui/Textarea.tsx`
- **What to do:**
  - Standardize field label/help/error + input controls.
  - Ensure consistent focus rings and dark/light contrast.
- **Verification:**
  - All controls have visible focus state and pass basic contrast checks.
- **Dependencies:** `T6A.3.1`, `T6A.2.1`.

### T6A.3.9 - Implement empty state pattern
- **Files to create/modify:**
  - Create `frontend/src/components/ui/EmptyState.tsx`
- **What to do:**
  - Generic empty/no-results/no-data visual with title, message, optional action.
- **Verification:**
  - Empty state supports both plain and action-enabled variants.
- **Dependencies:** `T6A.3.1`.

### T6A.3.10 - Implement skeleton patterns
- **Files to create/modify:**
  - Create `frontend/src/components/ui/Skeleton.tsx`
- **What to do:**
  - Provide generic skeleton primitives and presets:
    - card skeleton
    - table-row skeleton
    - stat skeleton
- **Verification:**
  - Skeleton variants render with consistent animation and tokenized colors.
- **Dependencies:** `T6A.3.1`.

### T6A.3.11 - Add lightweight usage examples (no page restyle)
- **Files to create/modify:**
  - Create `frontend/src/components/ui/examples.tsx`
- **What to do:**
  - Add non-production snippets using every shared pattern for documentation/testing only.
  - Keep this as internal reference material, not wired into existing pages.
- **Verification:**
  - Examples compile; no imports from business logic layers.
- **Dependencies:** `T6A.3.2` through `T6A.3.10`.

---

## Phase 4: Document the Design System

### T6A.4.1 - Create internal component reference doc
- **Files to create/modify:**
  - Create `docs/BETA/TRACK6A_COMPONENT_REFERENCE.md`
- **What to do:**
  - For each shared pattern (Card/Button/Badge/Stat/SectionHeading/Table/Form/Empty/Skeleton):
    - show intended usage
    - list variant names
    - list canonical Tailwind class groups
    - include dark/light token notes.
- **Verification:**
  - Every required pattern from Track 6A scope is documented.
- **Dependencies:** `T6A.3.11`.

### T6A.4.2 - Create implementation handoff checklist for Tracks 6B-6G
- **Files to create/modify:**
  - Create `docs/BETA/TRACK6A_HANDOFF_CHECKLIST.md`
- **What to do:**
  - Define how later tracks should adopt DS primitives:
    - replace ad hoc classes with DS primitives
    - preserve behavior while swapping visuals
    - verify no business logic regressions.
- **Verification:**
  - Checklist covers all target subtracks (6B, 6C, 6D, 6E, 6F, 6G).
- **Dependencies:** `T6A.4.1`.

### T6A.4.3 - Add Track 6A completion criteria
- **Files to create/modify:**
  - Modify `docs/BETA/TRACK6A_DESIGN_SYSTEM.md` (this file)
- **What to do:**
  - Append explicit "done" criteria and pass/fail verification gates.
- **Verification:**
  - Criteria are measurable and executable by coding agents.
- **Dependencies:** `T6A.4.2`.

---

## Verification Matrix (global)

Run these after substantial milestones:

1. `npm --prefix frontend run lint`
2. `npm --prefix frontend run build`
3. Manual check in both themes:
   - DS token utilities compile.
   - UI primitives render in internal examples.
   - No existing pages were modified in 6A.

## Completion Criteria for Track 6A

- Raw token audit and inconsistency summary exist in `docs/BETA`.
- Semantic token system exists with dark/light parity in shared CSS.
- Shared UI primitives exist for all required Track 6A patterns.
- Internal component reference is published and usable by 6B-6G agents.
- Existing page behavior remains unchanged (no business logic/data changes).
- Build/lint pass on frontend.

## Track 6A Explicit Done Gates (Pass/Fail)

All gates below must be **PASS** for Track 6A to be considered complete.

1. **Audit artifacts gate**
   - PASS if these files exist and are non-empty:
     - `docs/BETA/TRACK6A_TOKEN_AUDIT_RAW.json`
     - `docs/BETA/TRACK6A_TOKEN_AUDIT_SUMMARY.md`
   - PASS if `npm --prefix frontend run audit:design-tokens` executes successfully.

2. **Token system gate**
   - PASS if `frontend/src/styles/design-tokens.css` defines semantic roles for:
     - backgrounds, text, borders, status, financial
   - PASS if both `:root` and `.dark` variants are present for color roles.
   - PASS if typography and spacing/layout tokens are present in the same source file.

3. **Global wiring gate**
   - PASS if `frontend/src/app/globals.css` imports:
     - `../styles/design-tokens.css`
     - `../styles/design-utilities.css`
   - PASS if frontend build succeeds with these imports.

4. **Primitive coverage gate**
   - PASS if all required pattern files exist in `frontend/src/components/ui`:
     - `Card.tsx`
     - `Button.tsx`
     - `Badge.tsx`
     - `StatDisplay.tsx`
     - `SectionHeading.tsx`
     - `Table.tsx`
     - `FormField.tsx`
     - `Input.tsx`
     - `Select.tsx`
     - `Textarea.tsx`
     - `EmptyState.tsx`
     - `Skeleton.tsx`
   - PASS if `frontend/src/components/ui/index.ts` exports the primitive surface.

5. **Documentation gate**
   - PASS if these files exist and describe usage for downstream tracks:
     - `docs/BETA/TRACK6A_COLOR_MAPPING.md`
     - `docs/BETA/TRACK6A_COMPONENT_REFERENCE.md`
     - `docs/BETA/TRACK6A_HANDOFF_CHECKLIST.md`

6. **Example compilation gate**
   - PASS if `frontend/src/components/ui/examples.tsx` compiles and imports only DS primitives (no business/data layer imports).

7. **Regression-safety gate**
   - PASS if no existing feature page files are modified for Track 6A visual rollout.
   - PASS if no business-logic/data-fetching code paths are changed.

8. **Final verification command gate**
   - PASS only when both commands return success:
     - `npm --prefix frontend run lint`
     - `npm --prefix frontend run build`
   - FAIL if either command errors.

## Notes for Execution Agents

- Keep steps atomic and commit frequently (one logical slice per commit).
- Do not refactor existing page markup in this track.
- If a primitive API feels overbuilt, simplify immediately; this is a beta system, not a framework.
