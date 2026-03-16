# Track 6A Component Reference

Scope: internal DS primitives created in `frontend/src/components/ui`. This reference is for Tracks 6B-6G adoption and should be treated as the canonical baseline until replaced by a later DS revision.

## Card

- **File:** `frontend/src/components/ui/Card.tsx`
- **Intended usage:** Consistent content container for page sections, stats, and table wrappers.
- **Variants:** `default`, `elevated`, `interactive`
- **Canonical class groups:**
  - `default`: `ds-surface`
  - `elevated`: `ds-surface-elevated`
  - `interactive`: `ds-surface` + hover tokenized border/background classes
- **Dark/light notes:** Surface/border colors are token-backed (`--ds-bg-card`, `--ds-bg-card-elevated`, `--ds-border-*`) and automatically shift by theme class.

## Button

- **File:** `frontend/src/components/ui/Button.tsx`
- **Intended usage:** Primary page actions and inline controls with standardized size/variant states.
- **Variants:** `primary`, `secondary`, `danger`, `ghost`
- **Sizes:** `sm`, `md`, `lg`
- **Primary button color (canonical):** The `primary` variant uses **Tailwind blue**: `bg-blue-600` with `hover:bg-blue-500` and `focus-visible:outline-blue-500`. This is the same as the Register "Create Account" and Login "Log In" CTAs. Do not use `--ds-text-accent` for solid primary buttons.
- **Canonical class groups:**
  - shared: rounded, font-medium, transition, disabled state
  - primary: blue-600/500 as above; other variants use tokenized background/text/border/focus outline
  - size-specific: fixed heights + horizontal padding
- **Dark/light notes:** Primary uses Tailwind blue (works in both themes). Secondary, danger, and ghost use semantic token variables.

## Badge

- **File:** `frontend/src/components/ui/Badge.tsx`
- **Intended usage:** Lightweight status/category/ticker markers and financial deltas.
- **Variants:** `status`, `category`, `ticker`, `gain`, `loss`, `neutral`
- **Canonical class groups:**
  - shared: rounded-full, compact padding, text-xs, font-medium
  - variant-specific: tokenized text + border + neutral/elevated surfaces
- **Dark/light notes:** Financial/status tones use semantic DS color variables and preserve contrast in both themes.

## StatDisplay

- **File:** `frontend/src/components/ui/StatDisplay.tsx`
- **Intended usage:** Label/value rows for stat cards, summaries, and compact metric blocks.
- **Variants:** trend tone `gain`, `loss`, `neutral` (optional delta)
- **Canonical class groups:**
  - label: `ds-caption`
  - value: `ds-data` (tabular numerals/mono-friendly token setup)
  - delta: trend-tone token color
- **Dark/light notes:** Value/label colors resolve through `--ds-text-*`; trend text through `--ds-financial-*`.

## SectionHeading

- **File:** `frontend/src/components/ui/SectionHeading.tsx`
- **Intended usage:** Section title row with optional subtitle and right-aligned action.
- **Variants:** single layout with optional `subtitle` and optional `action`
- **Canonical class groups:**
  - wrapper: horizontal flex + bottom border + spacing
  - heading: `ds-h3`
  - subtitle: `ds-caption`
- **Dark/light notes:** Border and text colors are tokenized; no page-specific overrides required.

## Table (non-AG)

- **File:** `frontend/src/components/ui/Table.tsx`
- **Intended usage:** Detail/admin/calendar-style tables where AG Grid is not required.
- **Variants/options:**
  - density: `default`, `compact`
  - row options: `striped`, `hoverable`
  - empty state helper: `Table.EmptyRow`
- **Canonical class groups:**
  - root: rounded tokenized surface + border + overflow wrapper
  - head/body/cells: tokenized text + divider classes
  - modifiers: density-driven padding/text, striped/hover states
- **Dark/light notes:** Background, border, and text tokens handle parity via root/dark token definitions.

## Form Primitives

- **Files:** `FormField.tsx`, `Input.tsx`, `Select.tsx`, `Textarea.tsx`
- **Intended usage:** Standard field label/help/error wrappers and consistently styled controls.
- **Variants:**
  - `FormField`: optional `label`, `helpText`, `error`, `required`
  - controls: shared base style with disabled/focus states
- **Canonical class groups:**
  - field wrapper: stacked spacing (`grid gap-*`)
  - controls: tokenized `bg`, `text`, `border`, `focus:ring`
  - error/help text: `ds-caption` with semantic muted/error colors
- **Dark/light notes:** Input contrast and focus indication are driven entirely by DS semantic tokens.

## EmptyState

- **File:** `frontend/src/components/ui/EmptyState.tsx`
- **Intended usage:** No-data / no-results sections with optional call-to-action.
- **Variants:** plain message or action-enabled
- **Canonical class groups:**
  - wrapper: `ds-surface`, centered grid layout
  - title: `ds-h4`
  - message: `ds-body` with muted token text
- **Dark/light notes:** Uses shared surface and text tokens; no per-page color tuning required.

## Skeleton

- **File:** `frontend/src/components/ui/Skeleton.tsx`
- **Intended usage:** Loading placeholders for cards, tables, and stat blocks.
- **Variants/presets:** base skeleton + `Card`, `TableRow`, `Stat`
- **Canonical class groups:**
  - shared: pulse animation, rounded edges, tokenized elevated background + muted border
  - preset layouts: card stack, table cell bars, stat trio
- **Dark/light notes:** Placeholder colors come from DS elevated surface and border tokens for theme parity.

## Internal examples

- **File:** `frontend/src/components/ui/examples.tsx`
- **Purpose:** Compilable, non-production examples covering all DS primitives in one reference module.
- **Constraint:** This file must remain independent from business logic/data-fetching layers.
