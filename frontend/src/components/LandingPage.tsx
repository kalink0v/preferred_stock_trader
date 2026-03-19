"use client";

import Link from "next/link";
import { Button, Badge, Card, SectionHeading } from "@/components/ui";

type FeatureCard = {
  icon: string;
  title: string;
  description: string;
  href: string;
  isPro?: boolean;
};

// ── Sub-components ────────────────────────────────────────────────────────────

function HeroSection() {
  return (
    <section className="flex flex-col items-center justify-center px-6 py-20 text-center">
      <h1 className="max-w-3xl text-4xl font-bold tracking-tight text-[var(--ds-text-primary)] sm:text-5xl">
        Preferred Stock Research Platform
      </h1>

      <p className="mt-4 max-w-xl text-base text-[var(--ds-text-secondary)] leading-relaxed">
        Comprehensive analysis tools for ~700 US preferred stocks, baby bonds, and
        exchange-traded debt. Pre-computed yields, real-time prices, LLM-classified news,
        and ETF holdings from 5 fund providers — in one place.
      </p>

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

      <p className="mt-6 text-xs text-[var(--ds-text-muted)]">
        Create a free account to get started. Upgrade to Pro for full access.
      </p>
    </section>
  );
}

function FeaturesGrid() {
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
      isPro: true,
    },
    {
      icon: "🏦",
      title: "ETF Holdings",
      description:
        "Daily holdings data from 14 ETFs across 5 fund providers: iShares, Invesco, First Trust, and others. Know exactly which funds hold each security and at what weight.",
      href: "/etf-holdings",
      isPro: true,
    },
    {
      icon: "📅",
      title: "Calendars",
      description:
        "Dividend ex-dates, earnings reports for parent companies, and economic events (FOMC, CPI, jobs). Portfolio yield tracking with P&L and XIRR on your positions.",
      href: "/calendar",
      isPro: true,
    },
    {
      icon: "🔔",
      title: "Real-Time Email Alerts",
      description:
        "Get instant email notifications for market-moving news, SEC filings, and price threshold breaches on your preferred stocks. AI-classified events delivered to your inbox within minutes.",
      href: "/profile",
      isPro: true,
    },
  ];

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
              {f.isPro && (
                <Badge variant="status" className="ml-auto shrink-0 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide">
                  Pro
                </Badge>
              )}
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

function EmailAlertsSpotlight() {
  const ALERT_TYPES = [
    {
      icon: "📰",
      title: "News Alerts",
      description:
        "AI classifies market-moving news by impact level and category. Get emailed when events affect your preferred stocks — dividend suspensions, credit events, redemptions.",
    },
    {
      icon: "📋",
      title: "SEC Filing Alerts",
      description:
        "8-K, 424B, and other SEC filings classified automatically. Rights modifications, defaults, new issuances — delivered to your inbox with impact analysis.",
    },
    {
      icon: "💲",
      title: "Price Threshold Alerts",
      description:
        "Set custom above/below price thresholds on any security. Get emailed the moment a price crosses your target, with a 24-hour cooldown to avoid spam.",
    },
  ];

  return (
    <section className="relative overflow-hidden px-6 py-16">
      <div className="absolute inset-0 bg-gradient-to-br from-indigo-950/30 via-transparent to-purple-950/20 pointer-events-none" />
      <div className="relative mx-auto max-w-5xl text-center">
        <Badge variant="status" className="mb-4 px-3 py-1 text-xs font-semibold uppercase tracking-wider">
          Pro Feature
        </Badge>
        <h2 className="text-2xl font-bold tracking-tight text-[var(--ds-text-primary)] sm:text-3xl">
          Real-Time Email Alerts for Preferred Stock Events
        </h2>
        <p className="mx-auto mt-3 max-w-2xl text-sm text-[var(--ds-text-secondary)] leading-relaxed">
          Be the first to know when market-moving news, SEC filings, or price thresholds
          hit your preferred stocks. AI-classified events delivered straight to your inbox —
          no other preferred stock platform does this.
        </p>

        <div className="mt-10 grid grid-cols-1 gap-6 sm:grid-cols-3">
          {ALERT_TYPES.map((a) => (
            <div
              key={a.title}
              className="rounded-xl border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)]/60 backdrop-blur-sm p-5 text-left"
            >
              <span className="text-2xl" aria-hidden="true">{a.icon}</span>
              <h3 className="mt-2 text-sm font-semibold text-[var(--ds-text-primary)]">
                {a.title}
              </h3>
              <p className="mt-1.5 text-xs text-[var(--ds-text-secondary)] leading-relaxed">
                {a.description}
              </p>
            </div>
          ))}
        </div>

        <div className="mt-8">
          <Link href="/register">
            <Button variant="primary" size="lg">
              Get Started
            </Button>
          </Link>
        </div>
      </div>
    </section>
  );
}

function DataStatsRow() {
  const STATS = [
    { value: "~700", label: "Securities Tracked" },
    { value: "150+", label: "Screener Columns" },
    { value: "14", label: "ETFs Monitored" },
    { value: "5 min", label: "Price & Alert Refresh" },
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

function CtaSection() {
  return (
    <section className="flex flex-col items-center px-6 py-16 text-center">
      <h2 className="text-2xl font-bold text-[var(--ds-text-primary)]">
        Start researching preferred securities
      </h2>
      <p className="mt-3 max-w-md text-sm text-[var(--ds-text-secondary)]">
        Free access to screener and security analysis. Upgrade to Pro for news, SEC filings, portfolio tools, and more.
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-4">
        <Link href="/register">
          <Button variant="primary" size="lg">
            Create Free Account
          </Button>
        </Link>
        <Link
          href="/pricing"
          className="text-sm text-[var(--ds-text-accent)] hover:opacity-80"
        >
          View features →
        </Link>
      </div>
    </section>
  );
}

// ── Main export ───────────────────────────────────────────────────────────────

export default function LandingPage() {
  return (
    <div className="flex flex-col min-h-screen bg-[var(--ds-bg-page)]">
      <HeroSection />
      <FeaturesGrid />
      <EmailAlertsSpotlight />
      <DataStatsRow />
      <CtaSection />
    </div>
  );
}
