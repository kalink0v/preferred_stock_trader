# Track 6F: New User Onboarding & Landing Page — Execution Plan

> **Scope:** Landing page for unauthenticated visitors, improved auth pages, first-login welcome experience, legal placeholder pages, and routing logic to show the landing page to unauthenticated visitors and the Dashboard to authenticated users.
>
> **Prerequisites (must be complete before execution):**
> - Track 6A: Design System Foundation — `Card`, `Button`, `Badge`, `SectionHeading`, `StatDisplay`, `Input`, `FormField`, `PageShell` available in `frontend/src/components/ui/`
> - Track 6B: Page Layout Restructuring — `PageShell`, `PageHeader` applied to all pages; layout structure stable
> - Track 6C: Navigation — Header/Footer stable with final nav structure; no pending layout changes
> - Track 6D: Error States & Loading — `ErrorBoundary`, error pages functional
>
> **Design philosophy:** Professional financial tool, not a startup landing page. Think Bloomberg Terminal meets modern web. Dark theme default. Concise, factual, capability-focused. No buzzwords, no illustrations, no marketing copy. The target audience is financially sophisticated — they want to see what the tool does.
>
> **Out of scope:** Stripe integration (Track 7), pricing tiers, feature gating, any backend changes.

---

## Summary of Deliverables

| Phase | Description | Steps |
|-------|-------------|-------|
| Phase 1 | Landing page — hero, features grid, CTA | T6F.1.1 – T6F.1.4 |
| Phase 2 | Auth page polish — Login, Register | T6F.2.1 – T6F.2.3 |
| Phase 3 | First-login welcome experience | T6F.3.1 – T6F.3.2 |
| Phase 4 | Legal placeholder pages + Footer links | T6F.4.1 – T6F.4.4 |
| Phase 5 | Routing: unauthenticated → landing, authenticated → dashboard | T6F.5.1 – T6F.5.2 |

---

## Phase 1: Landing Page

The landing page is shown to unauthenticated users at `/`. It must communicate what the product is, what makes it valuable, and how to sign up. No pricing, no subscription tiers, no features that don't exist.

### T6F.1.1 — Create the `LandingPage` component scaffold

- **Files to create:** `frontend/src/components/LandingPage.tsx`
- **What to do:**
  Create a new `"use client"` component at `frontend/src/components/LandingPage.tsx`. This component renders the full landing page content and is used in `page.tsx` (Phase 5 wires the routing). The component receives no props.

  The file should export:
  ```
  export default function LandingPage() { ... }
  ```

  Structure the component with these top-level sections in order:
  1. `<HeroSection />` — inline sub-component
  2. `<FeaturesGrid />` — inline sub-component
  3. `<DataStatsRow />` — inline sub-component
  4. `<CtaSection />` — inline sub-component

  In this step, define only the outer structure and empty sub-components as stubs (returning `null`). The full content is added in T6F.1.2–T6F.1.4.

  Add these imports at the top:
  ```typescript
  import Link from "next/link";
  import { Button, Badge, Card, SectionHeading } from "@/components/ui";
  ```

  The component's root element must be:
  ```tsx
  <div className="flex flex-col min-h-screen bg-[var(--ds-bg-page)]">
    <HeroSection />
    <FeaturesGrid />
    <DataStatsRow />
    <CtaSection />
  </div>
  ```

- **Verification:** `frontend/src/components/LandingPage.tsx` exists, exports `default function LandingPage`, imports compile without errors (`tsc --noEmit`).
- **Dependencies:** T6A (Card, Button, Badge, SectionHeading).

---

### T6F.1.2 — Implement the Hero section

- **Files to modify:** `frontend/src/components/LandingPage.tsx`
- **What to do:**
  Fill in the `HeroSection` sub-component (defined at the top of the file, above the main export). Do not use a separate file.

  The Hero section communicates **what the product is** in one tight section. Layout: centered text block with a headline, a short descriptor sentence, and two CTA buttons.

  ```tsx
  function HeroSection() {
    return (
      <section className="flex flex-col items-center justify-center px-6 py-20 text-center">
        {/* Eyebrow badge */}
        <Badge variant="info" className="mb-4 px-3 py-1 text-xs uppercase tracking-widest">
          Beta
        </Badge>

        {/* Headline */}
        <h1 className="max-w-3xl text-4xl font-bold tracking-tight text-[var(--ds-text-primary)] sm:text-5xl">
          Preferred Stock Research Platform
        </h1>

        {/* Descriptor */}
        <p className="mt-4 max-w-xl text-base text-[var(--ds-text-secondary)] leading-relaxed">
          Comprehensive analysis tools for ~700 US preferred stocks, baby bonds, and
          exchange-traded debt. Pre-computed yields, real-time prices, LLM-classified news,
          and ETF holdings from 5 fund providers — in one place.
        </p>

        {/* CTAs */}
        <div className="mt-8 flex flex-wrap items-center justify-center gap-4">
          <Link href="/register">
            <Button variant="primary" size="lg">
              Create Free Account
            </Button>
          </Link>
          <Link href="/login">
            <Button variant="ghost" size="lg">
              Log In
            </Button>
          </Link>
        </div>

        {/* Trust line */}
        <p className="mt-6 text-xs text-[var(--ds-text-muted)]">
          No credit card required. Free access during beta.
        </p>
      </section>
    );
  }
  ```

  Notes on styling:
  - Use semantic DS tokens throughout (`var(--ds-text-primary)`, `var(--ds-text-secondary)`, `var(--ds-text-muted)`).
  - `Badge variant="info"` may need a subtle tint — if the existing Badge component does not have an `"info"` variant, use `variant="neutral"` instead and do not create a new Badge variant.
  - Do not add gradient backgrounds, illustrations, or decorative shapes.
  - This section should render cleanly in both dark and light themes without any hardcoded `dark:` or `light:` overrides (rely only on DS tokens).

- **Verification:** Temporarily render `<LandingPage />` from `page.tsx` (before Phase 5), visit `/` in the browser as a logged-out user, confirm the Hero section appears with headline, descriptor, two buttons, and trust line. Both buttons navigate correctly (`/register`, `/login`).
- **Dependencies:** T6F.1.1, T6A (Button, Badge).

---

### T6F.1.3 — Implement the Features grid

- **Files to modify:** `frontend/src/components/LandingPage.tsx`
- **What to do:**
  Fill in the `FeaturesGrid` sub-component. This section communicates **what the tool does** through 6 feature cards in a 2-column (desktop) / 1-column (mobile) grid.

  Define a local type at the top of the file (below imports):
  ```typescript
  type FeatureCard = {
    icon: string;          // a single emoji used as the icon
    title: string;
    description: string;
    href: string;          // internal link destination for "Learn more" or just the card click
  };
  ```

  Define the feature list as a constant inside `FeaturesGrid`:
  ```typescript
  const FEATURES: FeatureCard[] = [
    {
      icon: "⚡",
      title: "Screener · 150+ Columns",
      description:
        "Filter and rank the entire preferred universe across 150+ data points. Pre-built views: All Columns, Fixed Rate, Floating Rate, Active Trading, Upcoming Ex-Dividend. Sort by CY, YTC, YTM, YTW, stripped price, volume, and more.",
      href: "/screener",
    },
    {
      icon: "📊",
      title: "Security Detail Pages",
      description:
        "Full analysis page per security: interactive price chart, yield calculations (CY, YTC, YTM, YTW with XIRR), dividend history, floating rate schedule, credit ratings, ETF exposure, market-moving news, and SEC filings with chart markers.",
      href: "/screener",
    },
    {
      icon: "🔄",
      title: "Real-Time Prices",
      description:
        "Prices updated every 5 minutes during market hours (Mon–Fri 9:30–16:00 ET). Current yield, day change, volume, and 10-day average volume computed on every refresh.",
      href: "/screener",
    },
    {
      icon: "📰",
      title: "LLM-Classified News",
      description:
        "News articles and SEC filings automatically classified for market impact (High / Medium / Low) with AI-generated rationale, expected price move direction, and affected tickers. Updated every 5 minutes.",
      href: "/news",
    },
    {
      icon: "🏦",
      title: "ETF Holdings",
      description:
        "Daily holdings data from 14 ETFs across 5 fund providers: iShares, Invesco, First Trust, and others. Know exactly which funds hold each security and at what weight.",
      href: "/etf-holdings",
    },
    {
      icon: "📅",
      title: "Dividend & Earnings Calendar",
      description:
        "Upcoming ex-dividend dates, payment dates, and earnings reports for parent companies of preferred issuers. Portfolio yield tracking with P&L and XIRR on your positions.",
      href: "/calendar",
    },
  ];
  ```

  Render layout:
  ```tsx
  function FeaturesGrid() {
    return (
      <section className="px-6 py-12 mx-auto w-full max-w-5xl">
        <SectionHeading heading="What's Inside" className="mb-8 text-center" />
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <Card
              key={f.title}
              variant="default"
              className="flex flex-col gap-3 p-5"
            >
              <div className="flex items-center gap-3">
                <span className="text-2xl" aria-hidden="true">{f.icon}</span>
                <h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">
                  {f.title}
                </h3>
              </div>
              <p className="text-sm text-[var(--ds-text-secondary)] leading-relaxed flex-1">
                {f.description}
              </p>
              <Link
                href={f.href}
                className="text-xs font-medium text-[var(--ds-text-accent)] hover:opacity-80 self-start"
              >
                Explore →
              </Link>
            </Card>
          ))}
        </div>
      </section>
    );
  }
  ```

  Do not add hover lift effects, border-glow animations, or any transitions other than `hover:opacity-80` on the link.

- **Verification:** Visiting `/` shows 6 feature cards in a responsive grid. Cards display correctly in both dark and light themes. No console errors. Each "Explore →" link navigates to the correct internal page.
- **Dependencies:** T6F.1.1, T6A (Card, SectionHeading).

---

### T6F.1.4 — Implement the Data Stats row and Bottom CTA

- **Files to modify:** `frontend/src/components/LandingPage.tsx`
- **What to do:**

  **Part A — `DataStatsRow` sub-component:**
  A horizontal row of 4 stat numbers that communicates the scale of the dataset. These are static/hardcoded values — do not fetch from any API.

  ```tsx
  function DataStatsRow() {
    const STATS = [
      { value: "~700", label: "Securities Tracked" },
      { value: "150+", label: "Screener Columns" },
      { value: "14", label: "ETFs Monitored" },
      { value: "5 min", label: "Price Refresh Rate" },
    ];

    return (
      <section className="border-y border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] px-6 py-10">
        <div className="mx-auto grid max-w-4xl grid-cols-2 gap-8 sm:grid-cols-4">
          {STATS.map((s) => (
            <div key={s.label} className="flex flex-col items-center text-center gap-1">
              <span className="text-3xl font-bold text-[var(--ds-text-primary)]">
                {s.value}
              </span>
              <span className="text-xs text-[var(--ds-text-muted)]">{s.label}</span>
            </div>
          ))}
        </div>
      </section>
    );
  }
  ```

  **Part B — `CtaSection` sub-component:**
  A simple bottom CTA repeating the call to action, so visitors who scroll to the bottom don't have to scroll back up to register.

  ```tsx
  function CtaSection() {
    return (
      <section className="flex flex-col items-center px-6 py-16 text-center">
        <h2 className="text-2xl font-bold text-[var(--ds-text-primary)]">
          Start researching preferred securities
        </h2>
        <p className="mt-3 max-w-md text-sm text-[var(--ds-text-secondary)]">
          Free access during beta. No credit card required.
        </p>
        <div className="mt-6 flex flex-wrap items-center justify-center gap-4">
          <Link href="/register">
            <Button variant="primary" size="lg">
              Create Free Account
            </Button>
          </Link>
          <Link
            href="/screener"
            className="text-sm text-[var(--ds-text-accent)] hover:opacity-80"
          >
            Browse as guest →
          </Link>
        </div>
      </section>
    );
  }
  ```

  The "Browse as guest →" link lets visitors explore the screener without registering, which is consistent with the product's philosophy (tiers gate features, not data).

- **Verification:** Visiting `/` shows the stats row (4 stat tiles) and a bottom CTA section. "Browse as guest →" navigates to `/screener`. "Create Free Account" navigates to `/register`. Both buttons/links are visible in dark and light themes.
- **Dependencies:** T6F.1.1, T6A (Button).

---

## Phase 2: Auth Page Polish

The Login and Register pages already use DS components (`PageShell`, `Card`, `FormField`, `Input`, `Button`) from prior track work. Phase 2 adds context copy and legal compliance text.

### T6F.2.1 — Improve Register page: add product context and legal acknowledgment

- **Files to modify:** `frontend/src/app/register/page.tsx`
- **What to do:**
  The Register page is already well-structured. Make these specific changes:

  1. **Update the heading and descriptor** to give context about what they're signing up for:
     - Change `<h1>` text from `"Register"` to `"Create Your Account"`
     - Change the descriptor paragraph from `"Create an account to unlock authenticated features."` to:
       `"Join the Preferred Stock Trader research platform. Free access during beta — save screener views, track your portfolio, and use the yield calculator."`

  2. **Remove the Display Name field** to reduce friction. The `displayName` field and its state variable should be removed entirely:
     - Remove the `displayName` state and its `setDisplayName` setter
     - Remove the `FormField` and `Input` for "Display Name"
     - Remove `display_name` from the `apiPost` call body (the `...(displayName.trim() ? { display_name: displayName.trim() } : {})` spread)
     - The backend accepts registration without `display_name` — this is safe to remove

  3. **Add a legal acknowledgment line** below the error block and above the submit button:
     ```tsx
     <p className="text-xs text-[var(--ds-text-muted)] leading-relaxed">
       By creating an account, you agree to our{" "}
       <Link href="/terms" className="text-[var(--ds-text-accent)] hover:opacity-80 underline">
         Terms of Service
       </Link>{" "}
       and{" "}
       <Link href="/privacy" className="text-[var(--ds-text-accent)] hover:opacity-80 underline">
         Privacy Policy
       </Link>
       .
     </p>
     ```
     Place this element between the error block and the `<Button>` submit element.

  4. **Set a `pst_welcome_pending` localStorage flag after successful registration** so the welcome banner (Phase 3) knows this is a new user. In the `handleSubmit` function, add this line immediately before `router.push(callbackUrl)` on the success path:
     ```typescript
     localStorage.setItem("pst_welcome_pending", "true");
     ```

  Do not change: form structure, field IDs, password validation logic, the `callbackUrl` behavior, or the existing error display.

- **Verification:**
  - Visit `/register` as a logged-out user. Confirm heading reads "Create Your Account", no display name field is visible, and the Terms / Privacy links appear above the submit button.
  - Complete registration with a test email. Confirm `pst_welcome_pending` is set in `localStorage` after redirect.
  - Confirm both `/terms` and `/privacy` links exist (they will be created in Phase 4; verify they navigate without crashing).

- **Dependencies:** T6F.1.1 (none strictly), T6F.4.1 (Terms page must exist for link to resolve — can be done before or after, link will 404 until T6F.4.1 is done).

---

### T6F.2.2 — Improve Login page: add product context and link back to landing page

- **Files to modify:** `frontend/src/app/login/page.tsx`
- **What to do:**
  The Login page is already clean. Make these targeted changes:

  1. **Update the descriptor paragraph** to add brief context:
     - Change `"Sign in to access saved features and protected tools."` to:
       `"Sign in to access your portfolio, saved screener views, and the yield calculator."`

  2. **Add a "Back to home" link** above the card for unauthenticated visitors who landed on `/login` directly (not via the CTA):
     Add this element as the first child of `<PageShell variant="form">`, before the `<Card>`:
     ```tsx
     <div className="w-full max-w-md mb-4">
       <Link
         href="/"
         className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)]"
       >
         ← Preferred Stock Trader
       </Link>
     </div>
     ```
     This gives a clear "back" affordance for visitors who aren't sure they're in the right place.

  No other changes to the Login page. The form, error handling, session redirect, and callbackUrl behavior should all remain exactly as-is.

- **Verification:**
  - Visit `/login` as a logged-out user. Confirm the descriptor reads the updated text and a "← Preferred Stock Trader" link appears above the card and navigates to `/`.
  - Log in with valid credentials and confirm redirect to the `callbackUrl` (defaults to `/`).
  - Log in with invalid credentials and confirm "Invalid email or password." error appears.

- **Dependencies:** T6A (no new DS components used here).

---

### T6F.2.3 — Add matching "Back to home" link to Register page

- **Files to modify:** `frontend/src/app/register/page.tsx`
- **What to do:**
  Consistent with T6F.2.2, add the same "← Preferred Stock Trader" back-link to the Register page. Place it as the first child of `<PageShell variant="form">`, before the `<Card>`:
  ```tsx
  <div className="w-full max-w-md mb-4">
    <Link
      href="/"
      className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)]"
    >
      ← Preferred Stock Trader
    </Link>
  </div>
  ```

- **Verification:** Visit `/register`, confirm the "← Preferred Stock Trader" link is visible above the card and navigates to `/`.
- **Dependencies:** T6F.2.1 (execute after, to not conflict with the other changes to register/page.tsx).

---

## Phase 3: First-Login Welcome Experience

A dismissible banner shown at the top of the Dashboard to newly registered users. It appears only once, tracked via localStorage. It uses the design pattern of Option A (dismissible banner) from the prompt — least intrusive, no modal, no overlay.

### T6F.3.1 — Create the `WelcomeBanner` component

- **Files to create:** `frontend/src/components/WelcomeBanner.tsx`
- **What to do:**
  Create a new `"use client"` component. The banner:
  - Reads `localStorage.getItem("pst_welcome_pending")` on mount
  - If the key exists, shows the banner and removes the key immediately (so it only shows once)
  - If the key does not exist, renders `null`
  - Has a dismiss (`×`) button that hides the banner and sets `localStorage.setItem("pst_welcome_dismissed", "true")`
  - Contains 3 quick-start tips as a horizontal row on desktop, stacked vertically on mobile

  Full component implementation:

  ```tsx
  "use client";

  import { useEffect, useState } from "react";
  import Link from "next/link";

  type Tip = { icon: string; text: string; href: string };

  const TIPS: Tip[] = [
    {
      icon: "⚡",
      text: "Explore the Screener — filter 700+ securities by yield, price, and more.",
      href: "/screener",
    },
    {
      icon: "🔍",
      text: "Search any ticker in the header to jump to its detail page.",
      href: "/screener",
    },
    {
      icon: "📂",
      text: "Track your positions and compute XIRR in Portfolio.",
      href: "/portfolio",
    },
  ];

  export default function WelcomeBanner() {
    const [visible, setVisible] = useState(false);

    useEffect(() => {
      const pending = localStorage.getItem("pst_welcome_pending");
      if (pending) {
        localStorage.removeItem("pst_welcome_pending");
        setVisible(true);
      }
    }, []);

    if (!visible) return null;

    return (
      <div
        role="status"
        aria-live="polite"
        className="mx-auto mb-4 w-full rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] px-5 py-4"
      >
        <div className="flex items-start justify-between gap-4">
          <div className="flex-1">
            <p className="text-sm font-semibold text-[var(--ds-text-primary)]">
              Welcome to Preferred Stock Trader
            </p>
            <p className="mt-0.5 text-xs text-[var(--ds-text-secondary)]">
              Here are a few things to explore first:
            </p>
            <ul className="mt-3 flex flex-col gap-2 sm:flex-row sm:gap-6">
              {TIPS.map((tip) => (
                <li key={tip.href + tip.icon} className="flex items-start gap-2">
                  <span className="text-base leading-none mt-0.5" aria-hidden="true">
                    {tip.icon}
                  </span>
                  <span className="text-xs text-[var(--ds-text-secondary)] leading-relaxed">
                    <Link
                      href={tip.href}
                      className="text-[var(--ds-text-accent)] hover:opacity-80"
                    >
                      {tip.text}
                    </Link>
                  </span>
                </li>
              ))}
            </ul>
          </div>
          <button
            type="button"
            onClick={() => setVisible(false)}
            aria-label="Dismiss welcome banner"
            className="shrink-0 mt-0.5 text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)] text-lg leading-none"
          >
            ×
          </button>
        </div>
      </div>
    );
  }
  ```

  The `second` tip's `href` points to `/screener` — the text mentions the header search, not a separate page. This is intentional; any page click will surface the search bar. If a dedicated search route exists in future, update this.

- **Verification:**
  - Set `localStorage.setItem("pst_welcome_pending", "true")` in browser DevTools.
  - Reload the Dashboard (`/`).
  - Banner appears at the top with 3 tips.
  - Clicking `×` dismisses it and it does not reappear on reload.
  - With `pst_welcome_pending` absent, banner does not appear on fresh load.
  - Banner renders correctly in dark and light themes.

- **Dependencies:** T6A (no DS components used directly in this component — uses raw DS CSS tokens directly for simplicity).

---

### T6F.3.2 — Wire `WelcomeBanner` into the Dashboard

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  Import `WelcomeBanner` and render it as the first element inside the Dashboard's content area.

  1. Add import at the top of `page.tsx` (after other imports):
     ```typescript
     import WelcomeBanner from "@/components/WelcomeBanner";
     ```

  2. In the `return` statement of `HomePage`, place `<WelcomeBanner />` as the first child inside the `<div className="space-y-6">` block, before the first `<section>`:
     ```tsx
     <div className="space-y-6">
       <WelcomeBanner />
       {/* ── Row 1: Benchmark Charts ── */}
       <section>
         ...
     ```

  The `WelcomeBanner` component handles its own visibility logic (localStorage). The Dashboard renders it unconditionally — the component itself decides whether to show.

  Do not change any other part of `page.tsx`.

- **Verification:**
  - Register a new test account. After redirect to `/`, the welcome banner appears at the top of the Dashboard above the Benchmark Charts section.
  - Dismiss the banner via `×`. Reload the page — banner does not reappear.
  - Log out and back in as an existing user (no `pst_welcome_pending` set) — banner does not appear.

- **Dependencies:** T6F.3.1, T6F.5.2 (The `page.tsx` changes in Phase 5 wrap the page in auth detection; the `WelcomeBanner` should only be visible when authenticated/Dashboard is rendered, which is ensured by Phase 5 logic).

---

## Phase 4: Legal Placeholder Pages and Footer Links

These pages are required by the Beta Launch Blocker Checklist ("Privacy policy and terms of service pages exist"). They are clearly marked as drafts.

### T6F.4.1 — Create the Terms of Service placeholder page

- **Files to create:** `frontend/src/app/terms/page.tsx`
- **What to do:**
  Create a new Next.js page at `frontend/src/app/terms/page.tsx`. This is a server component (no `"use client"` directive needed). Use `PageShell` and `PageHeader` from the DS.

  The page renders static content only — no data fetching. The content is placeholder legal text with standard sections. Mark the draft status clearly at the top.

  ```tsx
  import { PageShell, PageHeader, Card } from "@/components/ui";

  export const metadata = {
    title: "Terms of Service — Preferred Stock Trader",
  };

  export default function TermsPage() {
    return (
      <PageShell variant="article">
        <div className="mx-auto max-w-3xl">
          <PageHeader
            title="Terms of Service"
            subtitle="Last updated: March 2026"
          />

          {/* Draft notice */}
          <Card variant="elevated" className="mb-8 px-4 py-3 border border-amber-500/40 bg-amber-950/20">
            <p className="text-sm text-amber-300 font-medium">
              Draft — for review. This document is a placeholder template. The project owner must review and customize this text before public launch.
            </p>
          </Card>

          <div className="prose prose-invert max-w-none space-y-8 text-sm text-[var(--ds-text-secondary)] leading-relaxed">

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">1. Acceptance of Terms</h2>
              <p>By accessing or using the Preferred Stock Trader platform ("Service"), you agree to be bound by these Terms of Service ("Terms"). If you do not agree to these Terms, do not use the Service. These Terms apply to all visitors, users, and others who access the Service.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">2. Use License</h2>
              <p>Permission is granted to use the Service for personal, non-commercial research purposes. You may not: (a) modify or copy the materials; (b) use the materials for any commercial purpose; (c) attempt to reverse engineer any software contained on the platform; (d) remove any copyright or proprietary notations; (e) transfer the materials to another person or "mirror" the materials on any other server.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">3. Disclaimer</h2>
              <p>The materials on the Service are provided on an "as is" basis. Preferred Stock Trader makes no warranties, expressed or implied, and hereby disclaims and negates all other warranties including, without limitation, implied warranties or conditions of merchantability, fitness for a particular purpose, or non-infringement of intellectual property or other violation of rights.</p>
              <p className="mt-2">The Service provides financial data and analysis tools for informational purposes only. Nothing on the Service constitutes financial, investment, or trading advice. You are solely responsible for your investment decisions.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">4. Limitations</h2>
              <p>In no event shall Preferred Stock Trader or its suppliers be liable for any damages (including, without limitation, damages for loss of data or profit, or due to business interruption) arising out of the use or inability to use the materials on the Service, even if Preferred Stock Trader or an authorized representative has been notified orally or in writing of the possibility of such damage.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">5. Accuracy of Materials</h2>
              <p>The materials appearing on the Service could include technical, typographical, or photographic errors. Preferred Stock Trader does not warrant that any of the materials on the Service are accurate, complete, or current. Preferred Stock Trader may make changes to the materials contained on the Service at any time without notice.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">6. Governing Law</h2>
              <p>These Terms shall be governed and construed in accordance with the laws of the United States, without regard to its conflict of law provisions. Your use of the Service may also be subject to other local, state, national, or international laws.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">7. Changes</h2>
              <p>Preferred Stock Trader reserves the right to revise these Terms at any time without notice. By using the Service, you agree to be bound by the current version of these Terms of Service.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">8. Contact</h2>
              <p>If you have any questions about these Terms, please contact us through the platform.</p>
            </section>

          </div>
        </div>
      </PageShell>
    );
  }
  ```

  If `PageShell` does not support a `"article"` variant yet, use `"default"` or `"wide"` — whichever produces a single-column readable layout. Do not create a new PageShell variant for this.

- **Verification:** Navigate to `/terms`. Page renders with "Draft — for review" notice in amber, followed by 8 numbered sections. Page title is "Terms of Service". No console errors.
- **Dependencies:** T6A/T6B (PageShell, PageHeader, Card).

---

### T6F.4.2 — Create the Privacy Policy placeholder page

- **Files to create:** `frontend/src/app/privacy/page.tsx`
- **What to do:**
  Create a new page at `frontend/src/app/privacy/page.tsx` using the same structure as T6F.4.1.

  ```tsx
  import { PageShell, PageHeader, Card } from "@/components/ui";

  export const metadata = {
    title: "Privacy Policy — Preferred Stock Trader",
  };

  export default function PrivacyPage() {
    return (
      <PageShell variant="article">
        <div className="mx-auto max-w-3xl">
          <PageHeader
            title="Privacy Policy"
            subtitle="Last updated: March 2026"
          />

          {/* Draft notice */}
          <Card variant="elevated" className="mb-8 px-4 py-3 border border-amber-500/40 bg-amber-950/20">
            <p className="text-sm text-amber-300 font-medium">
              Draft — for review. This document is a placeholder template. The project owner must review and customize this text before public launch.
            </p>
          </Card>

          <div className="prose prose-invert max-w-none space-y-8 text-sm text-[var(--ds-text-secondary)] leading-relaxed">

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">1. Information We Collect</h2>
              <p>We collect information you provide directly: email address and password (hashed, never stored in plaintext) when you create an account; display name if provided; portfolio data and positions you enter. We also collect usage data automatically: pages visited, search queries, error events (via Sentry), and browser/device information.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">2. How We Use Your Information</h2>
              <p>We use the information we collect to: operate and maintain the Service; authenticate your account and secure your session; store and retrieve your portfolio and screener preferences; diagnose technical errors and improve the Service; and communicate service-related updates. We do not sell your personal data to third parties.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">3. Cookies and Local Storage</h2>
              <p>We use session cookies and JWTs to maintain your authenticated session. We use browser localStorage to store UI preferences (theme, dismissed notices) and your account session. We do not use third-party tracking cookies or advertising cookies.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">4. Third-Party Services</h2>
              <p>We use the following third-party services: Sentry (error monitoring — may receive error events including page URLs and stack traces); financial data providers (FMP, FRED) for market data; AI providers for news classification (article text sent for classification, not linked to your account). None of these services receive your email address or personal information unless explicitly stated.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">5. Data Retention</h2>
              <p>Your account data is retained as long as your account is active. Portfolio and screener data is retained indefinitely unless you delete it. You may request account deletion by contacting us through the platform.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">6. Security</h2>
              <p>We implement reasonable technical measures to protect your data: bcrypt password hashing, HTTPS-only transport, JWT-based authentication. No system is completely secure; use a strong, unique password for your account.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">7. Your Rights</h2>
              <p>You may access, update, or delete your account information through the Profile page. If you wish to request full data deletion, contact us through the platform.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">8. Changes to This Policy</h2>
              <p>We may update this Privacy Policy from time to time. We will notify you of significant changes by updating the "Last updated" date above. Continued use of the Service after changes constitutes acceptance of the updated policy.</p>
            </section>

            <section>
              <h2 className="text-base font-semibold text-[var(--ds-text-primary)] mb-3">9. Contact</h2>
              <p>If you have questions about this Privacy Policy, please contact us through the platform.</p>
            </section>

          </div>
        </div>
      </PageShell>
    );
  }
  ```

- **Verification:** Navigate to `/privacy`. Page renders with "Draft — for review" notice, 9 numbered sections. Page title is "Privacy Policy". No console errors.
- **Dependencies:** T6A/T6B (PageShell, PageHeader, Card). Can be done in parallel with T6F.4.1.

---

### T6F.4.3 — Add Terms and Privacy links to the Footer

- **Files to modify:** `frontend/src/components/Footer.tsx`
- **What to do:**
  Update the Footer to include links to the Terms and Privacy pages alongside the copyright line.

  Replace the entire Footer content with:
  ```tsx
  import Link from "next/link";

  export default function Footer() {
    const currentYear = new Date().getFullYear();

    return (
      <footer className="border-t border-slate-200 bg-slate-100 dark:border-slate-800 dark:bg-slate-900">
        <div className="mx-auto w-full max-w-7xl px-6 py-4">
          <div className="flex flex-col items-center gap-2 sm:flex-row sm:justify-between">
            <p className="text-sm text-slate-700 dark:text-slate-300">
              Copyright {currentYear} Preferred Stock Trader. All rights reserved.
            </p>
            <div className="flex items-center gap-4 text-xs text-slate-500 dark:text-slate-400">
              <Link
                href="/terms"
                className="hover:text-slate-700 dark:hover:text-slate-200 transition-colors"
              >
                Terms of Service
              </Link>
              <Link
                href="/privacy"
                className="hover:text-slate-700 dark:hover:text-slate-200 transition-colors"
              >
                Privacy Policy
              </Link>
            </div>
          </div>
        </div>
      </footer>
    );
  }
  ```

  The Footer is a server component — do not add `"use client"`. The `Link` import from `next/link` works in server components.

- **Verification:** Visit any page with the footer visible. Footer displays copyright on the left and "Terms of Service" / "Privacy Policy" links on the right (desktop). On mobile (narrow viewport), they stack vertically. Both links navigate to the correct pages.
- **Dependencies:** T6F.4.1, T6F.4.2 (pages must exist for links to resolve).

---

### T6F.4.4 — Export `LandingPage` from the components index (if index exists)

- **Files to check and possibly modify:** `frontend/src/components/index.ts` or `frontend/src/components/ui/index.ts`
- **What to do:**
  Check whether `frontend/src/components/index.ts` exists (a barrel file that re-exports shared components). If it exists, add:
  ```typescript
  export { default as LandingPage } from "./LandingPage";
  export { default as WelcomeBanner } from "./WelcomeBanner";
  ```
  If no barrel file exists for the non-UI components, skip this step — the components are already importable by path.

  Do not modify `frontend/src/components/ui/index.ts` — that barrel is for DS primitives only.

- **Verification:** If the barrel was updated, confirm `import { LandingPage } from "@/components"` resolves without TypeScript errors. If skipped, no action needed.
- **Dependencies:** T6F.1.1, T6F.3.1.

---

## Phase 5: Routing Logic

Route `/` to the landing page for unauthenticated users and the Dashboard for authenticated users. This is the final wiring step.

### T6F.5.1 — Verify the routing approach is viable

- **Files to read (no changes):** `frontend/src/app/page.tsx`, `frontend/middleware.ts`, `frontend/src/auth.ts`
- **What to do:**
  Before modifying `page.tsx`, verify the chosen approach:

  **Chosen approach: conditional render in `page.tsx` using `useSession`.**
  - `page.tsx` is already a `"use client"` component using `useSession`.
  - When `status === "loading"`, show a full-page skeleton.
  - When `status === "authenticated"`, show the Dashboard content.
  - When `status === "unauthenticated"`, show `<LandingPage />`.

  **Why not middleware?** The middleware currently only handles `/admin` — adding `/` to it would require checking auth via `getToken` in middleware, which works but adds latency and complexity. The `"use client"` approach is consistent with how the rest of the app handles auth state.

  **Why not route groups?** Moving `page.tsx` into an `(auth)` route group would require restructuring the `app/` directory, which risks breaking existing layouts. Overkill for this use case.

  This step is a verification/documentation step only. No files change. The agent should confirm that `page.tsx` uses `useSession` and is already `"use client"`, making the conditional render approach viable.

- **Verification:** Confirm `page.tsx` has `"use client"` at line 1 and imports `useSession` (or can be updated to do so). If `useSession` is not currently imported, note that it is available via `next-auth/react`.
- **Dependencies:** None.

---

### T6F.5.2 — Wire routing in `page.tsx`: show landing page to unauthenticated users

- **Files to modify:** `frontend/src/app/page.tsx`
- **What to do:**
  Modify `page.tsx` to show `<LandingPage />` to unauthenticated users and the existing Dashboard content to authenticated users.

  **Step-by-step changes to `page.tsx`:**

  1. Add import for `useSession` from `next-auth/react` if not already present:
     ```typescript
     import { useSession } from "next-auth/react";
     ```

  2. Add import for `LandingPage`:
     ```typescript
     import LandingPage from "@/components/LandingPage";
     ```

  3. Add import for `Skeleton` if not already present (it's already used via `Skeleton.TableRow` in the file, so the import should already exist).

  4. At the very beginning of the `HomePage` function body, add auth state detection:
     ```typescript
     const { status } = useSession();
     ```
     Place this as the first line of the function body, before the existing `useState` declarations.

  5. At the beginning of the `return` statement inside `HomePage`, add the routing logic. Replace the opening of `return (` with:
     ```tsx
     // Auth-gated routing: unauthenticated → landing page, authenticated → dashboard
     if (status === "unauthenticated") {
       return <LandingPage />;
     }

     if (status === "loading") {
       return (
         <main className="flex min-h-[60vh] items-center justify-center">
           <p className="text-sm text-[var(--ds-text-muted)]">Loading...</p>
         </main>
       );
     }

     return (
       <PageShell variant="dashboard">
         ...
     ```

     The existing `return` with `<PageShell variant="dashboard">` should remain unchanged — the two new early-return branches are added before it.

  **Important:** The `useEffect` hooks that fetch Dashboard data currently run unconditionally. These will still fire briefly during the `loading` state. This is acceptable — the requests will be made but the data won't be displayed until `status === "authenticated"`. No change needed to the `useEffect` hooks.

  If this behavior is undesirable (making unnecessary API calls for unauthenticated users), the `useEffect` can be gated with:
  ```typescript
  useEffect(() => {
    if (status !== "authenticated") return;
    // ... existing fetch calls
  }, [status]);
  ```
  However, this is an optimization, not a requirement. The plan marks it as optional.

- **Verification:**
  1. **As a logged-out user:** Visit `/`. The landing page renders (Hero, Features Grid, Data Stats, Bottom CTA). The Dashboard content (Benchmark Charts, Market Breadth, etc.) is NOT visible.
  2. **As a logged-in user:** Visit `/`. The Dashboard renders as before. The landing page content is NOT visible.
  3. **Auth state transitions:** Log in from the landing page (click "Log In" → login page → submit → redirect to `/`). After login, the Dashboard appears. Log out (via Header dropdown → Logout). After logout, the landing page appears.
  4. **Loading state:** Temporarily slow the network (DevTools → Network → Slow 3G) and reload `/` while logged in. The "Loading..." text appears briefly before the Dashboard renders.
  5. **No regressions:** All other pages (`/screener`, `/news`, `/security/[symbol]`, etc.) are unaffected by this change — only `page.tsx` changed.

- **Dependencies:** T6F.1.1–T6F.1.4 (LandingPage component must be complete), T6F.3.2 (WelcomeBanner wired into Dashboard).

---

## Step Execution Order and Parallelism

### Sequential constraints

```
T6F.1.1 (scaffold)
  ↓
T6F.1.2 (hero)
  ↓
T6F.1.3 (features grid)
  ↓
T6F.1.4 (stats row + bottom CTA)
  ↓
T6F.5.1 (verify routing)
  ↓
T6F.5.2 (wire routing in page.tsx)
```

```
T6F.2.1 (register page)
  ↓
T6F.2.3 (back link on register)
```

```
T6F.3.1 (WelcomeBanner component)
  ↓
T6F.3.2 (wire into Dashboard)
```

```
T6F.4.1 + T6F.4.2 (Terms, Privacy) — can run in parallel
  ↓
T6F.4.3 (Footer links)
  ↓
T6F.4.4 (barrel export, if applicable)
```

### Parallelism opportunities

These groups can be executed in parallel by separate agents:

| Group | Steps |
|-------|-------|
| Landing page build-out | T6F.1.1 → T6F.1.2 → T6F.1.3 → T6F.1.4 |
| Auth page polish | T6F.2.1, T6F.2.2, T6F.2.3 |
| Welcome banner | T6F.3.1 → T6F.3.2 |
| Legal pages | T6F.4.1, T6F.4.2 (parallel) → T6F.4.3 → T6F.4.4 |
| Routing (must be last) | T6F.5.1 → T6F.5.2 (depends on T6F.1.4 and T6F.3.2) |

---

## File Change Summary

| File | Action | Step |
|------|--------|------|
| `frontend/src/components/LandingPage.tsx` | Create | T6F.1.1 – T6F.1.4 |
| `frontend/src/components/WelcomeBanner.tsx` | Create | T6F.3.1 |
| `frontend/src/app/terms/page.tsx` | Create | T6F.4.1 |
| `frontend/src/app/privacy/page.tsx` | Create | T6F.4.2 |
| `frontend/src/app/page.tsx` | Modify (add auth routing + WelcomeBanner) | T6F.3.2, T6F.5.2 |
| `frontend/src/app/login/page.tsx` | Modify (descriptor, back link) | T6F.2.2 |
| `frontend/src/app/register/page.tsx` | Modify (heading, remove display name, add legal line, back link, localStorage flag) | T6F.2.1, T6F.2.3 |
| `frontend/src/components/Footer.tsx` | Modify (add Terms/Privacy links) | T6F.4.3 |
| `frontend/src/components/index.ts` (if exists) | Modify (barrel export) | T6F.4.4 |

**No backend files change. No new API endpoints. No new DS primitive components.**

---

## Definition of Done for Track 6F

Track 6F is complete when ALL of the following are verifiable:

- [ ] Unauthenticated user visits `/` and sees the landing page (hero, features, stats, CTAs)
- [ ] Authenticated user visits `/` and sees the Dashboard (no landing page content visible)
- [ ] "Create Free Account" CTA on landing page navigates to `/register`
- [ ] "Browse as guest →" CTA on landing page navigates to `/screener`
- [ ] Register page shows updated heading, no display name field, legal acknowledgment line with /terms and /privacy links, back link to `/`
- [ ] Login page shows updated descriptor, back link to `/`
- [ ] After registering a new account and being redirected to `/`, the welcome banner appears once
- [ ] Dismissing the welcome banner prevents it from appearing again (localStorage-based)
- [ ] `/terms` page exists, renders without error, shows draft notice
- [ ] `/privacy` page exists, renders without error, shows draft notice
- [ ] Footer shows "Terms of Service" and "Privacy Policy" links on all pages
- [ ] All new pages and components render correctly in dark and light themes
- [ ] No TypeScript errors (`tsc --noEmit` passes)
- [ ] No console errors on any of the affected pages

---

## Notes for Implementation Agent

1. **DS token usage:** Use `var(--ds-*)` CSS tokens throughout all new components. Never use hardcoded Tailwind color classes (`slate-900`, `blue-600`, etc.) in new components in this track — except for the specific button colors (`bg-blue-600 hover:bg-blue-500`) which are the approved primary button pattern per Track 6A.

2. **`PageShell variant="article"`:** If this variant does not exist in the DS, check what variants are available in `frontend/src/components/ui/PageShell.tsx` and use the closest equivalent (likely `"default"` or `"wide"`). Do not create a new variant.

3. **`Button size="lg"`:** If the Button DS component does not have a `"lg"` size, use `size="md"` or apply `className="px-6 py-3 text-base"` to achieve a larger CTA button. Do not add a new size variant.

4. **`Badge variant="info"`:** If Badge does not have an `"info"` variant, use `variant="neutral"` for the Beta eyebrow badge in the Hero.

5. **`useSession` in `page.tsx`:** The Dashboard already uses `apiGet` calls in `useEffect`. Adding `useSession` is straightforward — but check that the `AuthProvider` wraps the app layout (it should be in `frontend/src/app/layout.tsx`) so `useSession` resolves correctly.

6. **`localStorage` and SSR:** All `localStorage` access is inside `useEffect` hooks, which run only on the client. This is correct and will not cause SSR errors. Do not access `localStorage` at the top level of any component or in a server component.

7. **The legal page text is a template.** The project owner will review and replace this text before the beta launch. The draft notice banner is there to make this unmissable. Do not attempt to customize the legal text — the template is sufficient for the technical implementation step.
