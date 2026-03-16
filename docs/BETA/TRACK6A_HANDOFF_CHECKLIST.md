# Track 6A Handoff Checklist (for Tracks 6B-6G)

Use this checklist when adopting Track 6A DS primitives into feature/page tracks. Goal: swap visual system only, preserve behavior.

## Global adoption rules

- Replace ad hoc utility clusters with DS primitives/utilities whenever an equivalent exists.
- Preserve existing behavior and data flow (no API contract or business-logic changes in DS adoption PRs).
- Prefer semantic token classes (`--ds-*`) over direct palette utility classes in new/modified UI code.
- Keep AG Grid theming out of scope unless a later track explicitly includes it.

## Behavior safety checks (required per PR)

- Existing actions still fire and route as before.
- Existing filters/forms keep the same input/output behavior.
- Existing loading/empty/error paths still appear correctly.
- Existing permission/auth guards remain unchanged.
- Existing analytics/telemetry hooks (if present) are untouched.

## Track-specific checklist

### 6B - Home page redesign adoption

- [ ] Convert major page sections to `Card`/`SectionHeading` patterns where applicable.
- [ ] Normalize CTA usage with DS `Button` variants/sizes. Primary buttons use blue-600/500 (see TRACK6A_COMPONENT_REFERENCE.md).
- [ ] Normalize stat tiles with `StatDisplay` and financial tones.
- [ ] Preserve all existing home-page business logic and navigation behavior.

### 6C - Screener UX adoption

- [ ] Apply DS forms (`FormField`, `Input`, `Select`, `Textarea`) for non-grid controls.
- [ ] Replace ad hoc badges/actions with DS `Badge`/`Button`.
- [ ] Use non-AG `Table` only for non-grid tabular blocks.
- [ ] Preserve all screening logic, filtering behavior, and query semantics.

### 6D - Security detail page adoption

- [ ] Normalize section headers with `SectionHeading`.
- [ ] Normalize stat rows and metadata blocks with `StatDisplay`/`Badge`.
- [ ] Apply DS empty and skeleton states for loading/no-data areas where relevant.
- [ ] Preserve all symbol detail calculations, tab logic, and comments behavior.

### 6E - News + Calendar adoption

- [ ] Normalize list/card presentation using `Card` and DS typography classes.
- [ ] Use DS `Table` wrapper for non-AG tabular/calendar summary segments.
- [ ] Normalize controls/actions via DS form/button primitives.
- [ ] Preserve fetching, sorting, and date/filter behavior.

### 6F - Portfolio + Profile adoption

- [ ] Standardize profile/portfolio forms with DS form primitives.
- [ ] Replace ad hoc status chips and action rows with DS `Badge`/`Button`.
- [ ] Normalize section structure with `SectionHeading` and surfaces.
- [ ] Preserve portfolio CRUD flows and profile/account behavior.

### 6G - Admin + Login adoption

- [ ] Apply DS form and button standards to login/admin controls.
- [ ] Normalize admin tables/cards using DS `Table` and `Card`.
- [ ] Use DS empty/skeleton patterns for loading/no-results states.
- [ ] Preserve auth/session logic, permission checks, and admin workflow behavior.

## Regression test checklist for each subtrack

- [ ] `npm --prefix frontend run lint`
- [ ] `npm --prefix frontend run build`
- [ ] Manual dark mode pass on touched pages
- [ ] Manual light mode pass on touched pages
- [ ] Confirm no unintended changes in untouched pages

## PR acceptance criteria for DS adoption tracks

- Visual consistency improves through DS primitives/tokens.
- No business logic regression is introduced.
- Theme parity (dark/light) remains intact.
- New UI code avoids reintroducing direct ad hoc palette usage when DS token/class equivalents exist.
