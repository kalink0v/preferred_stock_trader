# Track 6A Color Mapping (Semantic Token Usage)

This mapping defines the approved semantic color usage for Track 6A foundations. Use semantic DS classes/token aliases rather than direct palette classes in new DS primitives.

## Background Tokens

| Semantic role | Token | Primary usage | Light behavior | Dark behavior |
| --- | --- | --- | --- | --- |
| Page background | `--ds-bg-page` | Full-page wrappers | Very light neutral | Deep slate-neutral |
| Card surface | `--ds-bg-card` | Standard cards, panels, table containers | White / near-white | Dark slate panel |
| Elevated card surface | `--ds-bg-card-elevated` | Priority cards, overlays, callout panels | Slight contrast from card | Brighter than base dark card |
| Input background | `--ds-bg-input` | Inputs, selects, textarea fields | White | Slightly elevated dark field |

## Text Tokens

| Semantic role | Token | Primary usage | Light behavior | Dark behavior |
| --- | --- | --- | --- | --- |
| Primary text | `--ds-text-primary` | Headings, key values | Deep neutral | Near-white |
| Secondary text | `--ds-text-secondary` | Body copy, labels | Mid neutral | Soft gray |
| Muted text | `--ds-text-muted` | Captions, helper text, metadata | Light gray | Muted slate |
| Accent text | `--ds-text-accent` | Links, active emphasis | Blue accent | Brighter blue accent |

## Border Tokens

| Semantic role | Token | Primary usage | Light behavior | Dark behavior |
| --- | --- | --- | --- | --- |
| Default border | `--ds-border-default` | Standard card/control outlines | Light neutral line | Medium dark line |
| Muted border | `--ds-border-muted` | Subtle separators/dividers | Very light divider | Subtle dark divider |
| Strong border | `--ds-border-strong` | Interactive/active emphasis | Higher contrast edge | Brighter contrast edge |

## Status Tokens

| Semantic role | Token | Primary usage | Light behavior | Dark behavior |
| --- | --- | --- | --- | --- |
| Success | `--ds-status-success` | Positive status, success badges | Saturated green | Lighter green for dark contrast |
| Warning | `--ds-status-warning` | Warning/at-risk states | Warm amber | Brighter amber |
| Error | `--ds-status-error` | Error/danger states | Strong red | Lighter red for readability |
| Info | `--ds-status-info` | Informational highlights | Blue info tone | Brighter blue info tone |

## Financial Tokens

| Semantic role | Token | Primary usage | Light behavior | Dark behavior |
| --- | --- | --- | --- | --- |
| Gain | `--ds-financial-gain` | Positive price/performance deltas | Green | Lighter green for dark mode |
| Loss | `--ds-financial-loss` | Negative price/performance deltas | Red | Lighter red for dark mode |
| Neutral | `--ds-financial-neutral` | Flat/no-change values | Neutral gray | Lighter neutral gray |

## Approved Utility Usage Patterns

- **Backgrounds:** `bg-[var(--ds-bg-page)]`, `bg-[var(--ds-bg-card)]`, `bg-[var(--ds-bg-card-elevated)]`, `bg-[var(--ds-bg-input)]`
- **Text:** `text-[var(--ds-text-primary)]`, `text-[var(--ds-text-secondary)]`, `text-[var(--ds-text-muted)]`, `text-[var(--ds-text-accent)]`
- **Borders:** `border-[var(--ds-border-default)]`, `border-[var(--ds-border-muted)]`, `border-[var(--ds-border-strong)]`
- **Status/financial text:** `text-[var(--ds-status-success|warning|error|info)]`, `text-[var(--ds-financial-gain|loss|neutral)]`
- **Status/financial backgrounds (tints):** use color-mix or opacity overlays with semantic base tokens; avoid direct `emerald/red/amber/sky` utility classes in new DS primitives.

## Migration Guardrails (Track 6A)

- New shared components must use semantic token references only.
- Existing page-level direct palette classes remain untouched in Track 6A.
- Palette-level class cleanup is deferred to Tracks 6B-6G when components are adopted page-by-page.
