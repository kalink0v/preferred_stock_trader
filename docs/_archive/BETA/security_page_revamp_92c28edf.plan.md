---
name: Security Page Revamp
overview: "Redesign the security detail page to create a dense, trader-focused layout: an information-rich Hero (with Fundamentals + Credit Ratings), Related Securities adjacent to it, News + SEC Filings promoted right after the chart, and a compact 3-column row for Key Stats / Yield / Dividends."
todos:
  - id: hero-revamp
    content: Rewrite HeroSection with dense fundamentals grid (all screener Fundamentals fields) + inline credit ratings row at bottom of card
    status: pending
  - id: related-reposition
    content: Move RelatedSecuritiesSection into a 2-col grid alongside Hero, add scroll constraint for height parity
    status: pending
  - id: news-sec-promote
    content: Move News + SEC Filings grid block to position right after PriceChart
    status: pending
  - id: keystats-revise
    content: Remove duplicated fields from KeyStatsCard, add supplementary stats (stripped prices, IPO, issue size, tax deductible), merge FloatingRate data inline with blue accent
    status: pending
  - id: dividends-compact
    content: "Compact DividendSection for 1/3-width column: stack stats vertically, reduce history to 6 rows"
    status: pending
  - id: three-col-assembly
    content: Wire up the 3-column grid for KeyStats + Yield + Dividends
    status: pending
  - id: cleanup-remove
    content: Remove standalone CreditRatingsCard and FloatingRateSection rendering, update page layout assembly
    status: pending
  - id: lint-build-verify
    content: Run lint + build, verify no regressions, check responsive behavior
    status: pending
isProject: false
---

# Security Detail Page Revamp

## Current vs New Layout

### Current Layout (vertical stack, `space-y-6`):

```
Hero (symbol, price, 6 quick stats, badges)
Chart
Key Stats | Yield Breakdown  (2-col)
Dividends (full-width)
Floating Rate (conditional)
Credit Ratings (full-width)
ETF Exposure (full-width)
Related Securities (full-width)
News | SEC Filings  (2-col)
Comments
```

### New Layout:

```
Hero (dense fundamentals + credit ratings) | Related Securities  (2-col: ~65/35)
Chart (full-width)
News | SEC Filings  (2-col: 50/50)
Key Stats | Yield Breakdown | Dividends  (3-col, stack on mobile)
ETF Exposure (full-width)
Comments (full-width)
```

```mermaid
flowchart TD
    subgraph row1 [Row 1: Hero + Related]
        direction LR
        Hero["Hero Card ~65%\n(Fundamentals + Credit Ratings)"]
        Related["Related Securities ~35%\n(compact table)"]
    end
    subgraph row2 [Row 2: Chart]
        Chart[Price Chart - full width]
    end
    subgraph row3 [Row 3: News + SEC Filings]
        direction LR
        News["News (5 articles)"]
        SEC["SEC Filings (5 filings)"]
    end
    subgraph row4 [Row 4: Stats Trifecta]
        direction LR
        KeyStats["Key Stats\n+ Floating Rate"]
        Yield["Yield Breakdown"]
        Divs["Dividends\n(compact)"]
    end
    subgraph row5 [Row 5: ETF + Comments]
        ETF[ETF Exposure - full width]
        Comments[Comments - full width]
    end
    row1 --> row2 --> row3 --> row4 --> row5
```



## File to Modify

Single file: `[frontend/src/app/security/[symbol]/page.tsx](frontend/src/app/security/[symbol]/page.tsx)` (~2004 lines). All section components are inline.

---

## Detailed Changes

### 1. Revamped HeroSection (~lines 173-283)

The new Hero becomes the **single source of truth** for fundamental data and credit ratings, eliminating the separate `CreditRatingsCard`. It should be more compact and information-dense.

**Structure:**

- **Top row:** Symbol (large, mono), Suspended badge, Cumulative/Non-Cum badge
- **Below symbol:** Company name (secondary text), Common stock link inline
- **Price block:** `$XX.XX` with net change and % change, stale price warning
- **Classification badges row:** Security Type, Rate Type, Exchange, Sector, FI Type (horizontal wrap)
- **Fundamentals grid (3-col on sm, 4-col on md):** Par, Coupon, Annual Amount, CY (green), YTW (green), Call Date (red if past), Maturity Date, Frequency, Seniority, IPO Date, Issue Size, Market Cap
- **Credit Ratings row (inline, at bottom of card):** Three compact rating pills for S&P, Moody's, Fitch - each showing `Agency: Rating (Outlook)` with color coding via the existing `ratingColor()` helper. Date shown as tooltip. If no ratings, show "No ratings" in muted text.

**Key principle:** Every field from the screener Fundamentals preset is visible here. Credit ratings are a compact row, not a separate section.

### 2. Related Securities as Right Column (~lines 803-906)

Move `RelatedSecuritiesSection` to sit next to the Hero in a 2-column grid:

```
grid grid-cols-1 gap-6 lg:grid-cols-[1fr_minmax(320px,0.55fr)]
```

- On desktop: Hero on left (~~60-65%), Related on right (~~35-40%)
- On mobile: Hero stacks above Related
- Related table stays the same internally but gets `max-h-[400px] overflow-y-auto` to prevent it from making the Hero row too tall
- Remove the Related Securities section from its current position (line 1991)

### 3. News + SEC Filings Promoted (lines 1993-1996)

Move the existing `grid grid-cols-1 gap-6 xl:grid-cols-2` block containing `NewsSection` and `SecFilingsSection` from near the bottom to **right after the PriceChart**. No structural changes to the components themselves -- just repositioning in the page layout.

### 4. Stats Trifecta: 3-Column Row

Replace the current 2-col grid (Key Stats | Yield Breakdown) + separate Dividends with a single 3-column grid:

```
grid grid-cols-1 gap-6 lg:grid-cols-3
```

#### 4a. KeyStatsCard Revised (~lines 289-333)

**Remove duplicated fields** that are now in the Hero: CY, YTW, Par, Coupon, Call Date, Frequency, Cumulative, Suspended.

**New Key Stats content:**

- YTC XIRR, YTM XIRR, YTC Simple, YTM Simple
- Accumulated Dividend, Last Stripped Price, Par Stripped %
- Annual Amount (current), Distribution Dates
- IPO Date, Years Since IPO
- Issue Size, Market Cap
- Tax Deductible (Yes/No)
- **Floating Rate block** (conditional, merged from `FloatingRateSection`): Benchmark Type, Benchmark Rate, Fixed Spread, ARRC, Effective Rate, Floor, Cap, Pro Rata -- shown with a subtle blue accent/divider when present

Remove the standalone `FloatingRateSection` component and its conditional rendering at line 1983-1985.

#### 4b. YieldBreakdownCard (lines 342-436)

Stays mostly the same -- this is already unique content. Minor spacing adjustments to fit the narrower 1/3 width column. The active/YTW indicators and tooltip remain.

#### 4c. DividendSection Compacted (lines 455-543)

Make it fit in a 1/3-width column:

- Keep the 3 top stats (Accumulated Dividend, Next Ex-Date, Last Dividend) but use a single-column stack instead of the current 3-col grid
- Reduce the default history from `limit=12` to `limit=6`
- Keep the table but with tighter density

### 5. Remove Standalone Credit Ratings and Floating Rate

- Delete the `CreditRatingsCard` component (lines 616-675) and its rendering at line 1987
- Delete the standalone `FloatingRateSection` rendering at lines 1983-1985 (the component stays but is called from within KeyStatsCard)
- Keep the `ratingColor()` helper (line 622-631) as it's reused in the Hero

### 6. Page Layout Assembly (lines 1963-1999)

The new structure in the main render:

```tsx
<div className="space-y-6">
  {/* Row 1: Hero + Related */}
  <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_minmax(320px,0.55fr)]">
    <HeroSection sec={data} />
    <RelatedSecuritiesSection sec={data} />
  </div>

  {/* Row 2: Chart */}
  <PriceChart symbol={data.symbol} />

  {/* Row 3: News + SEC Filings */}
  <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
    <NewsSection sec={data} />
    <SecFilingsSection sec={data} />
  </div>

  {/* Row 4: Stats Trifecta */}
  <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
    <KeyStatsCard sec={data} />
    <YieldBreakdownCard sec={data} />
    <DividendSection sec={data} />
  </div>

  {/* Row 5: ETF Exposure */}
  <EtfExposureTable sec={data} />

  {/* Row 6: Comments */}
  <CommentsSection sec={data} />
</div>
```

---

## Data Deduplication Summary

Fields currently shown in multiple places that will now appear once:

- **CY, YTW:** Hero only (removed from KeyStatsCard)
- **Par, Coupon:** Hero only (removed from KeyStatsCard)
- **Call Date, Frequency:** Hero only (removed from KeyStatsCard)
- **Cumulative, Suspended:** Hero badges only (removed from KeyStatsCard)
- **Credit Ratings:** Hero inline row (separate CreditRatingsCard deleted)
- **Floating Rate:** Merged into KeyStatsCard (standalone section deleted)

---

## Responsive Behavior

- **Desktop (lg+):** Hero | Related side-by-side; News | SEC side-by-side; Stats 3-col
- **Tablet (md):** Hero full-width, Related below; News | SEC may still side-by-side (xl breakpoint); Stats 3-col may start stacking
- **Mobile:** Everything stacks vertically in logical reading order

