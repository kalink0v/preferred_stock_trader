"use client";

import React, { useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useSession } from "next-auth/react";
import { apiDelete, apiGet, apiPost, buildAuthHeaders } from "@/lib/apiClient";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";
import DetailBreadcrumb from "@/components/DetailBreadcrumb";
import {
  Badge,
  Card,
  PageShell,
  SectionHeading,
  StatDisplay,
  Table,
} from "@/components/ui";

const PriceChart = dynamic(() => import("@/components/PriceChart"), { ssr: false });

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type SecurityDetail = {
  id: number;
  symbol: string;
  company_name: string;
  common_stock_symbol: string | null;
  par: number | null;
  coupon: number | null;
  annual_amount: number | null;
  security_type: string | null;
  rate_type: string | null;
  fi_type: string | null;
  exchange: string | null;
  sector: string | null;
  sic_classification: string | null;
  gics_industry: string | null;
  is_cumulative: boolean;
  is_suspended: boolean;
  frequency: number | null;
  distribution_dates: string | null;
  call_date: string | null;
  maturity_date: string | null;
  seniority: string | null;
  is_tax_deductible: boolean | null;
  ipo_date: string | null;
  issue_size: number | null;
  market_cap: number | null;
  last: number | null;
  change_pct: number | null;
  net_change: number | null;
  price_stale: boolean;
  cy: number | null;
  cy_fixed: number | null;
  cy_div: number | null;
  cy_float: number | null;
  accumulated_dividend: number | null;
  last_stripped: number | null;
  par_stripped_pct: number | null;
  cy_stripped: number | null;
  ytc_simple: number | null;
  ytc_xirr: number | null;
  ytc30: number | null;
  ytm_simple: number | null;
  ytm_xirr: number | null;
  yt30: number | null;
  ytw: number | null;
  dividends_until_call: number | null;
  years_until_call: number | null;
  dividends_until_maturity: number | null;
  years_until_maturity: number | null;
  dividends_until_30: number | null;
  ex_dividend: string | null;
  days_to_ex_dividend: number | null;
  dividend: number | null;
  benchmark_type: string | null;
  benchmark_rate: number | null;
  fixed_rate: number | null;
  arrc_value: number | null;
  min_rate: number | null;
  max_rate: number | null;
  pro_rata: boolean | null;
  sp_rating: string | null;
  sp_outlook: string | null;
  sp_date: string | null;
  moodys_rating: string | null;
  moodys_outlook: string | null;
  moodys_date: string | null;
  fitch_rating: string | null;
  fitch_outlook: string | null;
  fitch_date: string | null;
  eps_report_date: string | null;
  eps: number | null;
  eps_estimated: number | null;
  eps_surprise: number | null;
  eps_fiscal_period: string | null;
  next_report_date: string | null;
  next_eps_estimated: number | null;
  next_fiscal_period: string | null;
  current_annual_amount: number | null;
  years_since_ipo: number | null;
  // ETF Holdings (14 ETFs × 4 metrics each)
  etf_pff: number | null; etf_pgx: number | null; etf_fpe: number | null; etf_pgf: number | null;
  etf_vrp: number | null; etf_psk: number | null; etf_pfxf: number | null; etf_pffd: number | null;
  etf_eprf: number | null; etf_pffa: number | null; etf_pffv: number | null; etf_pffr: number | null;
  etf_spff: number | null; etf_pfld: number | null;
  etf_pff_pct: number | null; etf_pgx_pct: number | null; etf_fpe_pct: number | null; etf_pgf_pct: number | null;
  etf_vrp_pct: number | null; etf_psk_pct: number | null; etf_pfxf_pct: number | null; etf_pffd_pct: number | null;
  etf_eprf_pct: number | null; etf_pffa_pct: number | null; etf_pffv_pct: number | null; etf_pffr_pct: number | null;
  etf_spff_pct: number | null; etf_pfld_pct: number | null;
  etf_pff_mv: number | null; etf_pgx_mv: number | null; etf_fpe_mv: number | null; etf_pgf_mv: number | null;
  etf_vrp_mv: number | null; etf_psk_mv: number | null; etf_pfxf_mv: number | null; etf_pffd_mv: number | null;
  etf_eprf_mv: number | null; etf_pffa_mv: number | null; etf_pffv_mv: number | null; etf_pffr_mv: number | null;
  etf_spff_mv: number | null; etf_pfld_mv: number | null;
  etf_pff_delta: number | null; etf_pgx_delta: number | null; etf_fpe_delta: number | null; etf_pgf_delta: number | null;
  etf_vrp_delta: number | null; etf_psk_delta: number | null; etf_pfxf_delta: number | null; etf_pffd_delta: number | null;
  etf_eprf_delta: number | null; etf_pffa_delta: number | null; etf_pffv_delta: number | null; etf_pffr_delta: number | null;
  etf_spff_delta: number | null; etf_pfld_delta: number | null;
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function fmt2(v: number | null | undefined): string {
  if (v == null) return "—";
  return v.toFixed(2);
}

function fmt4(v: number | null | undefined): string {
  if (v == null) return "—";
  return v.toFixed(4);
}

function fmtPct(v: number | null | undefined): string {
  if (v == null) return "—";
  return `${v.toFixed(2)}%`;
}

/** Price change % for display: compute from last and net_change when available (avoids API decimal vs % confusion). */
function priceChangePct(last: number | null, netChange: number | null, changePct: number | null): number | null {
  if (last != null && netChange != null && last !== 0) {
    return (netChange / last) * 100;
  }
  return changePct ?? null;
}

function fmtDate(s: string | null | undefined): string {
  if (!s) return "—";
  const d = new Date(s + "T12:00:00");
  return d.toLocaleDateString("en-US", { month: "short", day: "2-digit", year: "numeric" });
}

function timeAgo(s: string | null | undefined): string {
  if (!s) return "—";
  const diffMs = Date.now() - new Date(s).getTime();
  const minutes = Math.floor(diffMs / 60000);
  if (minutes < 60) return `${Math.max(minutes, 1)}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(s).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function frequencyLabel(freq: number | null): string {
  switch (freq) {
    case 1: return "Annual";
    case 2: return "Semi-Annual";
    case 4: return "Quarterly";
    case 12: return "Monthly";
    default: return freq != null ? `${freq}×/yr` : "—";
  }
}

function ratingColor(rating: string | null): string {
  if (!rating) return "text-[var(--ds-text-muted)]";
  const r = rating.toUpperCase();
  if (r.startsWith("AAA") || r.startsWith("AA")) return "text-[var(--ds-status-success)]";
  if (r.startsWith("A")) return "text-[var(--ds-status-success)]";
  if (r.startsWith("BBB") || r.startsWith("BAA")) return "text-[var(--ds-status-warning)]";
  if (r.startsWith("BB") || r.startsWith("BA")) return "text-[var(--ds-status-warning)]";
  if (r.startsWith("B")) return "text-[var(--ds-status-warning)]";
  return "text-[var(--ds-status-error)]"; // CCC and below
}

// ---------------------------------------------------------------------------
// Hero Section (Step 29.1) — dense fundamentals + inline credit ratings
// ---------------------------------------------------------------------------

function fmtCompact(v: number | null | undefined): string {
  if (v == null) return "—";
  if (v >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `$${(v / 1e6).toFixed(2)}M`;
  return `$${v.toLocaleString()}`;
}

/** Format share count (e.g. issue size) — no currency symbol. */
function fmtShares(v: number | null | undefined): string {
  if (v == null) return "—";
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  return v.toLocaleString();
}

function HeroSection({ sec }: { sec: SecurityDetail }) {
  const displayPct = priceChangePct(sec.last, sec.net_change, sec.change_pct);
  const isPositive = (displayPct ?? 0) > 0;
  const isNegative = (displayPct ?? 0) < 0;
  const changeColor = isPositive
    ? "text-[var(--ds-financial-gain)]"
    : isNegative
      ? "text-[var(--ds-financial-loss)]"
      : "text-[var(--ds-financial-neutral)]";
  const arrow = isPositive ? "▲" : isNegative ? "▼" : "–";

  const netStr =
    sec.net_change != null
      ? `${sec.net_change > 0 ? "+" : ""}${sec.net_change.toFixed(2)}`
      : null;
  const pctStr =
    displayPct != null
      ? `${displayPct > 0 ? "+" : ""}${displayPct.toFixed(2)}%`
      : null;

  const callDatePast = sec.call_date ? new Date(sec.call_date) < new Date() : false;

  const creditAgencies: { label: string; rating: string | null; outlook: string | null; date: string | null }[] = [
    { label: "S&P", rating: sec.sp_rating, outlook: sec.sp_outlook, date: sec.sp_date },
    { label: "Moody's", rating: sec.moodys_rating, outlook: sec.moodys_outlook, date: sec.moodys_date },
    { label: "Fitch", rating: sec.fitch_rating, outlook: sec.fitch_outlook, date: sec.fitch_date },
  ];
  const hasAnyRating = creditAgencies.some((a) => a.rating != null);

  return (
    <Card variant="default" className="px-6 py-5">
      {/* Top row: symbol, suspended, cumulative badges */}
      <div className="flex items-center gap-3 flex-wrap">
        <span className="text-3xl font-bold font-mono tracking-tight text-[var(--ds-text-primary)]">
          {sec.symbol}
        </span>
        {sec.is_suspended && (
          <Badge variant="loss" className="px-2 py-0.5 text-xs">
            SUSPENDED
          </Badge>
        )}
        {sec.is_cumulative ? (
          <Badge variant="gain" className="px-2 py-0.5 text-xs">
            Cumulative
          </Badge>
        ) : (
          <Badge variant="neutral" className="px-2 py-0.5 text-xs">
            Non-Cum
          </Badge>
        )}
      </div>

      {/* Company name + common stock link inline */}
      <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5">
        <p className="text-sm text-[var(--ds-text-secondary)] leading-snug">{sec.company_name}</p>
        {sec.common_stock_symbol && (
          <Link
            href={`/stock/${sec.common_stock_symbol}`}
            className="text-xs text-[var(--ds-text-accent)] hover:underline shrink-0"
          >
            {sec.common_stock_symbol} common →
          </Link>
        )}
      </div>

      {/* Price block */}
      <div className={`flex items-center gap-2 mt-2 text-2xl font-semibold ${changeColor}`}>
        <span className="text-[var(--ds-text-primary)]">${fmt2(sec.last)}</span>
        {(netStr || pctStr) && (
          <span className={changeColor}>
            {netStr && netStr} {pctStr && `(${pctStr})`} {arrow}
          </span>
        )}
      </div>
      {sec.price_stale && (
        <p className="text-xs text-amber-400 mt-0.5">Price may be delayed</p>
      )}

      {/* Classification badges row */}
      <div className="mt-3 flex flex-wrap gap-2">
        {sec.security_type && (
          <Badge variant="status" className="rounded-md px-2.5 py-0.5 text-xs">
            {sec.security_type}
          </Badge>
        )}
        {sec.rate_type && (
          <Badge variant="category" className="rounded-md px-2.5 py-0.5 text-xs">
            {sec.rate_type}
          </Badge>
        )}
        {sec.exchange && (
          <Badge variant="category" className="rounded-md px-2.5 py-0.5 text-xs">
            {sec.exchange}
          </Badge>
        )}
        {sec.sector && (
          <Badge variant="category" className="rounded-md px-2.5 py-0.5 text-xs">
            {sec.sector}
          </Badge>
        )}
        {sec.fi_type && sec.fi_type !== sec.rate_type && (
          <Badge variant="category" className="rounded-md px-2.5 py-0.5 text-xs">
            {sec.fi_type}
          </Badge>
        )}
      </div>

      {/* Fundamentals grid: 3-col sm, 4-col md */}
      <div className="mt-4 grid grid-cols-2 gap-x-4 gap-y-1.5 border-t border-[var(--ds-border-muted)] pt-4 sm:grid-cols-3 md:grid-cols-4 [&_.ds-caption]:text-xs [&_.ds-data]:text-sm [&_.ds-data]:font-medium">
        <StatDisplay label="Par" value={sec.par != null ? `$${fmt2(sec.par)}` : "—"} />
        <StatDisplay label="Coupon" value={fmtPct(sec.coupon)} />
        <StatDisplay label="Annual Amount" value={sec.annual_amount != null ? `$${fmt2(sec.annual_amount)}` : "—"} />
        <StatDisplay label="Accumulated Dividend" value={sec.accumulated_dividend != null ? `$${fmt4(sec.accumulated_dividend)}` : "—"} className="[&_.ds-data]:text-amber-400" />
        <StatDisplay label="CY" value={fmtPct(sec.cy)} className="[&_.ds-data]:text-[var(--ds-financial-gain)]" />
        <StatDisplay label="YTW" value={fmtPct(sec.ytw)} className="[&_.ds-data]:text-[var(--ds-financial-gain)]" />
        <StatDisplay
          label="Call Date"
          value={fmtDate(sec.call_date)}
          className={callDatePast ? "[&_.ds-data]:text-[var(--ds-status-error)]" : ""}
        />
        <StatDisplay label="Maturity" value={fmtDate(sec.maturity_date)} />
        <StatDisplay label="Frequency" value={frequencyLabel(sec.frequency)} />
        <StatDisplay label="Seniority" value={sec.seniority ?? "—"} />
        <StatDisplay label="IPO Date" value={fmtDate(sec.ipo_date)} />
        <StatDisplay label="Issue Size" value={fmtShares(sec.issue_size)} />
        <StatDisplay label="Market Cap" value={fmtCompact(sec.market_cap)} />
      </div>

      {/* Credit ratings row: compact pills, date as tooltip */}
      <div className="mt-4 pt-3 border-t border-[var(--ds-border-muted)]">
        {!hasAnyRating ? (
          <p className="text-xs text-[var(--ds-text-muted)]">No ratings</p>
        ) : (
          <div className="flex flex-wrap gap-2">
            {creditAgencies.map((a) => (
              <span
                key={a.label}
                title={a.date ? `As of ${fmtDate(a.date)}` : undefined}
                className={`inline-flex items-center rounded-md px-2.5 py-1 text-xs font-medium ${ratingColor(a.rating)} bg-[var(--ds-bg-card-elevated)]/80 border border-[var(--ds-border-muted)]`}
              >
                {a.label}: {a.rating ?? "NR"}
                {a.outlook ? ` (${a.outlook})` : ""}
              </span>
            ))}
          </div>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Yield Breakdown (Step 29.3)
// ---------------------------------------------------------------------------

type YieldRow = {
  label: string;
  value: number | null;
  isActive?: boolean;    // this variant is the selected CY
  isYtw?: boolean;       // this variant is the YTW selection
};

function YieldBreakdownCard({ sec }: { sec: SecurityDetail }) {
  // Determine which CY variant is "active" (used as the final CY)
  const activeCyLabel = (() => {
    if (sec.cy_float != null && Math.abs((sec.cy_float - (sec.cy ?? 0))) < 0.0001) return "CY Float";
    if (sec.cy_div != null && Math.abs((sec.cy_div - (sec.cy ?? 0))) < 0.0001) return "CY DIV";
    if (sec.cy_fixed != null && Math.abs((sec.cy_fixed - (sec.cy ?? 0))) < 0.0001) return "CY Fixed";
    return "CY Fixed"; // fallback
  })();

  // Determine which yield equals YTW
  const ytwVal = sec.ytw;
  const isYtwMatch = (v: number | null) =>
    v != null && ytwVal != null && Math.abs(v - ytwVal) < 0.0001;

  const rows: YieldRow[] = [
    { label: "CY Fixed",    value: sec.cy_fixed,   isActive: activeCyLabel === "CY Fixed" },
    { label: "CY DIV",      value: sec.cy_div,      isActive: activeCyLabel === "CY DIV" },
    { label: "CY Float",    value: sec.cy_float,    isActive: activeCyLabel === "CY Float" },
    { label: "CY Stripped", value: sec.cy_stripped },
    { label: "YTC Simple",  value: sec.ytc_simple,  isYtw: isYtwMatch(sec.ytc_simple) },
    { label: "YTC XIRR",    value: sec.ytc_xirr,    isYtw: isYtwMatch(sec.ytc_xirr) },
    { label: "YTC30",       value: sec.ytc30,        isYtw: isYtwMatch(sec.ytc30) },
    { label: "YTM Simple",  value: sec.ytm_simple,  isYtw: isYtwMatch(sec.ytm_simple) },
    { label: "YTM XIRR",    value: sec.ytm_xirr,    isYtw: isYtwMatch(sec.ytm_xirr) },
    { label: "YT30",        value: sec.yt30,         isYtw: isYtwMatch(sec.yt30) },
    { label: "YTW",         value: sec.ytw },
  ];

  return (
    <Card className="h-full px-6 py-5" variant="default">
      <SectionHeading
        heading="Yield Breakdown"
        className="mb-2"
        action={
          <div className="flex flex-wrap items-center gap-2 text-[10px] text-[var(--ds-text-muted)]">
            <span className="flex items-center gap-1">
              <span className="inline-block w-1.5 h-1.5 rounded-sm bg-blue-500/60" />
              active
            </span>
            <span className="flex items-center gap-1">
              <span className="inline-block w-1.5 h-1.5 rounded-sm bg-emerald-500/60" />
              ytw
            </span>
          </div>
        }
      />
      <div className="space-y-0">
        {rows.map((row) => {
          const isNull = row.value == null;
          const isYtwRow = row.label === "YTW";

          let rowClass = "flex items-center justify-between gap-2 py-1 border-b border-[var(--ds-border-muted)] last:border-0 pl-2 rounded-sm";
          if (row.isActive) rowClass += " border-l-2 border-l-blue-500 bg-blue-950/30 pl-2";
          if (isYtwRow) rowClass += " border-l-2 border-l-emerald-500 bg-emerald-950/20 pl-2";

          return (
            <div key={row.label} className={rowClass}>
              <div className="flex items-center gap-1.5 text-xs text-[var(--ds-text-secondary)]">
                {row.label}
                {row.isActive && (
                  <span className="relative group inline-flex items-center">
                    <span className="text-[10px] text-blue-400 font-semibold uppercase tracking-wide cursor-help underline decoration-dotted">
                      active
                    </span>
                    <div className="pointer-events-none absolute bottom-full left-0 mb-2 z-50 hidden group-hover:block w-72 rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-3 py-2.5 shadow-xl text-left">
                      <p className="text-xs text-[var(--ds-text-primary)] font-normal leading-relaxed mb-2">
                        This CY formula is currently active — it is the variant selected based on this security&apos;s rate type and available data.
                      </p>
                      <div className="space-y-1.5 text-[11px] text-[var(--ds-text-secondary)] leading-snug">
                        <p><span className="text-blue-300 font-medium">CY Fixed</span> — Annual Amount / Last Price <span className="text-[var(--ds-text-muted)]">(fixed-rate securities)</span></p>
                        <p><span className="text-blue-300 font-medium">CY DIV</span> — (Last Dividend × Frequency) / Last Price <span className="text-[var(--ds-text-muted)]">(floaters with a declared dividend)</span></p>
                        <p><span className="text-blue-300 font-medium">CY Float</span> — (Benchmark Rate + Spread) × Par / Last Price <span className="text-[var(--ds-text-muted)]">(floaters using current benchmark)</span></p>
                      </div>
                    </div>
                  </span>
                )}
                {row.isYtw && !isYtwRow && (
                  <span
                    className="text-[10px] text-[var(--ds-financial-gain)] font-semibold uppercase tracking-wide cursor-help"
                    title="This yield equals YTW (Yield to Worst) — it is the lowest yield across all applicable horizons."
                  >
                    ytw
                  </span>
                )}
              </div>
              <span className={`text-sm font-medium text-right ${isNull ? "text-[var(--ds-text-muted)]" : isYtwRow ? "text-[var(--ds-financial-gain)]" : row.isActive ? "text-[var(--ds-text-accent)]" : "text-[var(--ds-text-primary)]"}`}>
                {isNull ? "—" : fmtPct(row.value)}
              </span>
            </div>
          );
        })}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Dividend Section (Step 29.4)
// ---------------------------------------------------------------------------

type DividendEvent = {
  ex_date: string;
  declared_date: string | null;
  payment_date: string | null;
  amount: number | null;
  is_suspended: boolean;
};

type DividendHistoryResponse = {
  symbol: string;
  events: DividendEvent[];
};

function DividendSection({ sec }: { sec: SecurityDetail }) {
  const [events, setEvents] = useState<DividendEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    apiGet<DividendHistoryResponse>(`/api/dividends/${encodeURIComponent(sec.symbol)}?limit=6`)
      .then((d) => setEvents(d.events))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol]);

  const daysAway = sec.days_to_ex_dividend;
  const nextExDisplay = sec.ex_dividend ? fmtDate(sec.ex_dividend) : null;

  return (
    <Card className="px-6 py-5 flex flex-col min-h-0" variant="default">
      <SectionHeading heading="Dividends" className="mb-3" />

      {/* Top stats: single-column stack for 1/3 width */}
      <div className="space-y-2 mb-4">
        <div>
          <p className="text-xs text-[var(--ds-text-muted)] mb-0.5">Accumulated Dividend</p>
          <p className="text-base font-semibold text-amber-400">
            {sec.accumulated_dividend != null ? `$${fmt4(sec.accumulated_dividend)}` : "—"}
          </p>
        </div>
        <div>
          <p className="text-xs text-[var(--ds-text-muted)] mb-0.5">Next Ex-Date</p>
          {nextExDisplay ? (
            <p className="text-base font-semibold text-[var(--ds-text-primary)]">
              {nextExDisplay}
              {daysAway != null && (
                <span className={`ml-1.5 text-xs font-normal ${daysAway <= 5 ? "text-[var(--ds-status-warning)]" : "text-[var(--ds-text-secondary)]"}`}>
                  {daysAway === 0 ? "today" : daysAway === 1 ? "tomorrow" : `in ${daysAway}d`}
                </span>
              )}
            </p>
          ) : (
            <p className="text-base font-semibold text-[var(--ds-text-muted)]">—</p>
          )}
        </div>
        <div>
          <p className="text-xs text-[var(--ds-text-muted)] mb-0.5">Last Dividend</p>
          <p className="text-base font-semibold text-[var(--ds-text-primary)]">
            {sec.dividend != null ? `$${fmt4(sec.dividend)}` : "—"}
          </p>
        </div>
      </div>

      {/* History table — tighter */}
      {loading && <div className="h-32 animate-pulse rounded bg-[var(--ds-bg-card-elevated)]" />}
      {error && !loading && (
        <p className="text-sm text-[var(--ds-status-error)]">Failed to load dividend history: {error}</p>
      )}
      {!loading && !error && events.length === 0 && (
        <p className="text-sm text-[var(--ds-text-muted)]">No dividend history available.</p>
      )}
      {!loading && !error && events.length > 0 && (
        <div className="min-h-0 overflow-auto">
          <Table density="compact" hoverable className="rounded-none border-0 text-xs">
            <Table.Table>
              <Table.Head>
                <Table.Row>
                  <Table.HeaderCell className="py-1">Ex-Date</Table.HeaderCell>
                  <Table.HeaderCell className="py-1">Payment</Table.HeaderCell>
                  <Table.HeaderCell className="text-right py-1">Amount</Table.HeaderCell>
                  <Table.HeaderCell className="py-1">Declared</Table.HeaderCell>
                </Table.Row>
              </Table.Head>
              <Table.Body>
                {events.map((ev) => (
                  <Table.Row key={ev.ex_date}>
                    <Table.Cell className="font-mono text-[var(--ds-text-primary)] py-1">{fmtDate(ev.ex_date)}</Table.Cell>
                    <Table.Cell className="text-[var(--ds-text-secondary)] py-1">{fmtDate(ev.payment_date)}</Table.Cell>
                    <Table.Cell className="text-right font-mono text-[var(--ds-financial-gain)] py-1">
                      {ev.amount != null ? `$${ev.amount.toFixed(4)}` : "—"}
                    </Table.Cell>
                    <Table.Cell className="text-[var(--ds-text-secondary)] py-1">{fmtDate(ev.declared_date)}</Table.Cell>
                  </Table.Row>
                ))}
              </Table.Body>
            </Table.Table>
          </Table>
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// ETF Exposure Table (Step 29.8)
// ---------------------------------------------------------------------------

const ETF_SYMBOLS = ["PFF","PGX","FPE","PGF","VRP","PSK","PFXF","PFFD","EPRF","PFFA","PFFV","PFFR","SPFF","PFLD"] as const;
type EtfSymbol = typeof ETF_SYMBOLS[number];

type EtfRow = {
  etf: EtfSymbol;
  shares: number;
  pct: number | null;
  mv: number | null;
  delta: number | null;
};

function fmtMv(v: number | null): string {
  if (v == null) return "—";
  if (v >= 1_000_000_000) return `$${(v / 1_000_000_000).toFixed(2)}B`;
  if (v >= 1_000_000) return `$${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 1_000) return `$${(v / 1_000).toFixed(1)}K`;
  return `$${v.toFixed(0)}`;
}

function DeltaBar({ delta }: { delta: number | null }) {
  if (delta == null) return <span className="text-[var(--ds-text-muted)] text-xs">—</span>;
  const color = delta > 0 ? "bg-[var(--ds-financial-gain)]" : delta < 0 ? "bg-[var(--ds-financial-loss)]" : "bg-[var(--ds-financial-neutral)]";
  const label = delta > 0 ? `+${fmtShares(delta)}` : fmtShares(delta);
  return (
    <span className={`text-xs font-mono ${delta > 0 ? "text-[var(--ds-financial-gain)]" : delta < 0 ? "text-[var(--ds-financial-loss)]" : "text-[var(--ds-financial-neutral)]"}`}>
      <span className={`inline-block w-1.5 h-3 mr-1 rounded-sm align-middle ${color}`} />
      {label}
    </span>
  );
}

function EtfExposureTable({ sec }: { sec: SecurityDetail }) {
  const numericSec = sec as unknown as Record<string, number | null>;
  const rows = ETF_SYMBOLS
    .map((etf) => {
      const key = etf.toLowerCase() as Lowercase<EtfSymbol>;
      const shares = numericSec[`etf_${key}`];
      if (!shares || shares <= 0) return null;
      return {
        etf,
        shares,
        pct: numericSec[`etf_${key}_pct`] ?? null,
        mv: numericSec[`etf_${key}_mv`] ?? null,
        delta: numericSec[`etf_${key}_delta`] ?? null,
      } satisfies EtfRow;
    })
    .filter((r): r is EtfRow => r !== null)
    .sort((a, b) => (b.mv ?? 0) - (a.mv ?? 0));

  if (rows.length === 0) {
    return (
      <Card className="px-6 py-5" variant="default">
        <SectionHeading heading="ETF Exposure" className="mb-2" />
        <p className="text-sm text-[var(--ds-text-muted)]">Not held by any tracked ETF.</p>
      </Card>
    );
  }

  return (
    <Card className="px-6 py-5" variant="default">
      <SectionHeading
        heading="ETF Exposure"
        className="mb-4"
        action={<span className="text-xs font-normal text-[var(--ds-text-muted)]">({rows.length} ETF{rows.length !== 1 ? "s" : ""})</span>}
      />
      <div className="overflow-x-auto">
      <Table density="compact" hoverable className="rounded-none border-0">
        <Table.Table>
          <Table.Head>
            <Table.Row>
              <Table.HeaderCell>ETF</Table.HeaderCell>
              <Table.HeaderCell className="text-right">Shares</Table.HeaderCell>
              <Table.HeaderCell className="text-right">% of Issue</Table.HeaderCell>
              <Table.HeaderCell className="text-right">Market Value</Table.HeaderCell>
              <Table.HeaderCell>10-Day Delta</Table.HeaderCell>
            </Table.Row>
          </Table.Head>
          <Table.Body>
            {rows.map((row) => (
              <Table.Row key={row.etf}>
                <Table.Cell className="font-mono font-semibold text-blue-300">{row.etf}</Table.Cell>
                <Table.Cell className="text-right text-[var(--ds-text-primary)]">{fmtShares(row.shares)}</Table.Cell>
                <Table.Cell className="text-right text-[var(--ds-text-secondary)]">
                  {row.pct != null ? `${row.pct.toFixed(2)}%` : "—"}
                </Table.Cell>
                <Table.Cell className="text-right text-[var(--ds-text-primary)]">{fmtMv(row.mv)}</Table.Cell>
                <Table.Cell><DeltaBar delta={row.delta} /></Table.Cell>
              </Table.Row>
            ))}
          </Table.Body>
        </Table.Table>
      </Table>
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Related Securities Section (Step 29.9)
// ---------------------------------------------------------------------------

type RelatedSecurity = {
  symbol: string;
  company_name: string;
  last: number | null;
  net_change: number | null;
  change_pct: number | null;
  cy: number | null;
  call_date: string | null;
  maturity_date: string | null;
  seniority: string | null;
  security_type: string | null;
  rate_type: string | null;
};

type RelatedSecuritiesResponse = {
  total: number;
  data: RelatedSecurity[];
};

function RelatedSecuritiesSection({ sec, accessToken }: { sec: SecurityDetail; accessToken?: string }) {
  const router = useRouter();
  const [related, setRelated] = useState<RelatedSecurity[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sec.common_stock_symbol) {
      setLoading(false);
      return;
    }
    apiGet<RelatedSecuritiesResponse>(
      `/api/securities?common_stock=${encodeURIComponent(sec.common_stock_symbol)}&limit=50&sort=symbol&order=asc`,
      { headers: buildAuthHeaders(accessToken) }
    )
      .then((d) => setRelated(d.data))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol, sec.common_stock_symbol]);

  if (!sec.common_stock_symbol) return null;

  return (
    <Card className="px-6 py-5 flex flex-col min-h-0" variant="default">
      <SectionHeading
        heading={
          <>
            Related Securities <span className="ml-2 text-xs font-normal text-[var(--ds-text-muted)]">({sec.common_stock_symbol})</span>
          </>
        }
        className="mb-4 shrink-0"
        action={
          <Link
            href={`/stock/${sec.common_stock_symbol}`}
            className="text-xs text-blue-400 hover:text-blue-300 hover:underline"
          >
            View {sec.common_stock_symbol} common stock →
          </Link>
        }
      />

      <div className="min-h-0 max-h-[400px] overflow-x-auto overflow-y-auto">
        {loading && <div className="h-24 animate-pulse rounded bg-[var(--ds-bg-card-elevated)]" />}
        {error && <p className="text-sm text-[var(--ds-status-error)]">Failed to load: {error}</p>}
        {!loading && !error && related.length === 0 && (
          <p className="text-sm text-[var(--ds-text-muted)]">No other issues found.</p>
        )}
        {!loading && !error && related.length > 0 && (
          <Table density="compact" hoverable className="rounded-none border-0">
          <Table.Table>
            <Table.Head>
              <Table.Row>
                <Table.HeaderCell>Symbol</Table.HeaderCell>
                <Table.HeaderCell className="text-right">Last</Table.HeaderCell>
                <Table.HeaderCell className="text-right">Net Chg</Table.HeaderCell>
                <Table.HeaderCell className="text-right">CY</Table.HeaderCell>
                <Table.HeaderCell>Call Date</Table.HeaderCell>
                <Table.HeaderCell>Seniority</Table.HeaderCell>
                <Table.HeaderCell>Type</Table.HeaderCell>
              </Table.Row>
            </Table.Head>
            <Table.Body>
              {related.map((r) => {
                const isCurrent = r.symbol === sec.symbol;
                const displayPct = priceChangePct(r.last, r.net_change, r.change_pct);
                const netPos = (r.net_change ?? 0) > 0;
                const netNeg = (r.net_change ?? 0) < 0;
                const pctPos = (displayPct ?? 0) > 0;
                const pctNeg = (displayPct ?? 0) < 0;
                const netCls = netPos ? "text-[var(--ds-financial-gain)]" : netNeg ? "text-[var(--ds-financial-loss)]" : "text-[var(--ds-financial-neutral)]";
                const pctCls = pctPos ? "text-[var(--ds-financial-gain)]" : pctNeg ? "text-[var(--ds-financial-loss)]" : "text-[var(--ds-financial-neutral)]";
                const callDatePast = r.call_date ? new Date(r.call_date) < new Date() : false;
                const netStr = r.net_change != null ? `${r.net_change > 0 ? "+" : ""}${r.net_change.toFixed(2)}` : "—";
                const pctStr = displayPct != null ? `${displayPct > 0 ? "+" : ""}${displayPct.toFixed(2)}%` : "—";
                return (
                  <Table.Row
                    key={r.symbol}
                    className={`${
                      isCurrent
                        ? "bg-blue-950/40 border-l-2 border-l-blue-500"
                        : "hover:bg-[var(--ds-bg-card-elevated)]/40 cursor-pointer"
                    }`}
                    onClick={() => {
                      if (!isCurrent) router.push(`/security/${r.symbol}`);
                    }}
                  >
                    <Table.Cell>
                      <span className={`font-mono font-semibold ${isCurrent ? "text-blue-300" : "text-[var(--ds-text-primary)]"}`}>
                        {r.symbol}
                      </span>
                      {isCurrent && (
                        <Badge variant="status" className="ml-2 px-1.5 py-0.5 text-[10px] uppercase tracking-wide">current</Badge>
                      )}
                    </Table.Cell>
                    <Table.Cell className="text-right text-[var(--ds-text-secondary)]">
                      {r.last != null ? `$${fmt2(r.last)}` : "—"}
                    </Table.Cell>
                    <Table.Cell className="text-right">
                      <span className={netCls}>{netStr}</span>
                      {pctStr !== "—" && <span className={`ml-1 ${pctCls}`}>({pctStr})</span>}
                    </Table.Cell>
                    <Table.Cell className="text-right text-[var(--ds-financial-gain)]">{fmtPct(r.cy)}</Table.Cell>
                    <Table.Cell className={callDatePast ? "text-[var(--ds-status-error)]" : "text-[var(--ds-text-secondary)]"}>
                      {r.call_date ? fmtDate(r.call_date) : "—"}
                    </Table.Cell>
                    <Table.Cell className="text-xs text-[var(--ds-text-secondary)]">
                      {r.seniority ?? "—"}
                    </Table.Cell>
                    <Table.Cell className="text-xs text-[var(--ds-text-muted)]">
                      {r.rate_type ?? r.security_type ?? "—"}
                    </Table.Cell>
                  </Table.Row>
                );
              })}
            </Table.Body>
          </Table.Table>
        </Table>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// News + SEC filings preview sections (Step 29.10 / Milestone 39.25-39.26)
// ---------------------------------------------------------------------------

// Impact classification helpers (mirrors news/page.tsx logic)
type ImpactBadgeCfg = {
  variant: "loss" | "neutral";
  dotCls: string;
  textCls: string;
  rowBgCls: string;
  icon: string;
};

function impactCfg(level: string | null): ImpactBadgeCfg | null {
  if (level === "high") return {
    variant: "loss",
    dotCls: "bg-red-500",
    textCls: "text-red-300",
    rowBgCls: "bg-red-950/20 border-red-900/30",
    icon: "🔥",
  };
  if (level === "medium") return {
    variant: "neutral",
    dotCls: "bg-amber-400",
    textCls: "text-amber-300",
    rowBgCls: "bg-amber-950/15 border-amber-900/25",
    icon: "⚠",
  };
  return null;
}

function fmtCategory(raw: string | null): string {
  if (!raw) return "";
  return raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

type NewsItem = {
  id: number;
  headline: string;
  source_name: string | null;
  source_url: string;
  published_at: string | null;
  impact_level: string | null;
  impact_category: string | null;
  impact_reason: string | null;
  affected_preferred_tickers: string[];
  expected_price_move: string | null;
};

type NewsPreviewResponse = {
  data: NewsItem[];
  total: number;
};

type FilingItem = {
  symbol: string;
  cik: string | null;
  filing_type: string | null;
  filed_at: string | null;
  accepted_at: string | null;
  description: string | null;
  edgar_url: string | null;
  impact_level: string | null;
  impact_category: string | null;
  impact_reason: string | null;
  affected_preferred_tickers: string[] | null;
  expected_price_move: string | null;
  matched_8k_items: string[] | null;
  classified_by: string | null;
};

type FilingsPreviewResponse = {
  query_symbol: string | null;
  resolved_symbol: string;
  company_name: string | null;
  cik: string | null;
  filings: FilingItem[];
};

function filingKey(filing: FilingItem, idx: number): string {
  return [
    filing.edgar_url ?? "no-url",
    filing.accepted_at ?? filing.filed_at ?? "no-date",
    filing.filing_type ?? "filing",
    String(idx),
  ].join("|");
}

function PreviewSkeleton({ rows = 4, impact = false }: { rows?: number; impact?: boolean }) {
  return (
    <div className="space-y-3 animate-pulse">
      {Array.from({ length: rows }).map((_, idx) => (
        <div key={idx} className="rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60 px-4 py-3">
          {impact && <div className="h-5 w-28 rounded bg-red-950/50 border border-red-900/30 mb-2" />}
          <div className="h-3.5 w-3/4 rounded bg-[var(--ds-bg-card-elevated)] mb-2" />
          <div className="h-2.5 w-1/3 rounded bg-[var(--ds-bg-card-elevated)]/70" />
        </div>
      ))}
    </div>
  );
}

// Inline impact badge with popover tooltip for security detail page
function ImpactBadge({ article, cfg }: { article: NewsItem; cfg: ImpactBadgeCfg }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function handleOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        onClick={() => setOpen((v) => !v)}
        className="inline-flex cursor-pointer"
        title="Why flagged? Click for details"
      >
        <Badge variant={cfg.variant} className="gap-1.5 px-2 py-1 text-xs">
          <span>{cfg.icon}</span>
          <span className="max-w-[140px] truncate">{fmtCategory(article.impact_category)}</span>
        </Badge>
      </button>

      {open && (
        <div className="absolute z-50 left-0 top-full mt-1.5 w-72 rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] shadow-xl text-xs p-3 space-y-2">
          <div className="absolute -top-1.5 left-3 w-3 h-3 bg-[var(--ds-bg-card)] border-l border-t border-[var(--ds-border-default)] rotate-45" />
          <div className="flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full flex-shrink-0 ${cfg.dotCls}`} />
            <span className={`font-semibold text-[11px] ${cfg.textCls}`}>
              {article.impact_level === "high" ? "High Impact" : "Medium Impact"}
              {article.impact_category && ` · ${fmtCategory(article.impact_category)}`}
            </span>
          </div>
          {article.impact_reason && (
            <p className="text-[var(--ds-text-secondary)] leading-relaxed">{article.impact_reason}</p>
          )}
          {article.expected_price_move && (
            <div className="flex items-center gap-1.5 text-[var(--ds-text-secondary)]">
              <span className="text-[var(--ds-text-muted)]">Expected move:</span>
              <span className="font-mono text-[var(--ds-text-primary)]">{article.expected_price_move}</span>
            </div>
          )}
          {article.affected_preferred_tickers.length > 0 && (
            <div>
              <p className="text-[var(--ds-text-muted)] mb-1">Affected tickers:</p>
              <div className="flex flex-wrap gap-1">
                {article.affected_preferred_tickers.map((t) => (
                  <Link
                    key={t}
                    href={`/security/${t}`}
                    onClick={() => setOpen(false)}
                    className="text-[var(--ds-text-accent)] hover:underline inline-flex"
                  >
                    <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                      {t}
                    </Badge>
                  </Link>
                ))}
              </div>
            </div>
          )}
          <button onClick={() => setOpen(false)} className="text-[9px] text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)] pt-0.5">
            Close
          </button>
        </div>
      )}
    </div>
  );
}

// A single news article card for the security detail page
function NewsArticleCard({ article }: { article: NewsItem }) {
  const cfg = impactCfg(article.impact_level);
  const borderCls = cfg ? cfg.rowBgCls : "border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60 hover:bg-[var(--ds-bg-card-elevated)]/80";

  return (
    <article className={`rounded-lg border px-4 py-3 transition-colors ${borderCls}`}>
      {/* Impact badge */}
      {cfg && (
        <div className="mb-1.5">
          <ImpactBadge article={article} cfg={cfg} />
        </div>
      )}
      <a
        href={article.source_url}
        target="_blank"
        rel="noopener noreferrer"
        className="block text-sm font-medium leading-snug text-[var(--ds-text-accent)] hover:underline"
      >
        {article.headline}
      </a>
      {/* Affected tickers */}
      {article.affected_preferred_tickers.length > 0 && (
        <div className="flex flex-wrap items-center gap-1 mt-1">
          <span className="text-[9px] text-[var(--ds-text-muted)] uppercase tracking-wide">Affected:</span>
          {article.affected_preferred_tickers.map((t) => (
            <Link
              key={t}
              href={`/security/${t}`}
              className="text-[var(--ds-text-accent)] hover:underline inline-flex"
            >
              <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                {t}
              </Badge>
            </Link>
          ))}
        </div>
      )}
      <div className="mt-1.5 flex items-center gap-2 text-xs text-[var(--ds-text-muted)]">
        <span>{article.source_name ?? "Unknown source"}</span>
        <span className="text-[var(--ds-text-muted)]">·</span>
        <span title={article.published_at ?? undefined}>{timeAgo(article.published_at)}</span>
        <a
          href={article.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="ml-auto text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-accent)]"
        >
          Read →
        </a>
      </div>
    </article>
  );
}

function NewsSection({ sec, accessToken }: { sec: SecurityDetail; accessToken?: string }) {
  const { isPro } = useSubscription();
  const [allArticles, setAllArticles] = useState<NewsItem[]>([]);
  const [mmTotal, setMmTotal] = useState(0);
  const [marketMoving, setMarketMoving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isPro) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    const sym = encodeURIComponent(sec.symbol);
    const url = marketMoving
      ? `/api/news/market-moving?symbol=${sym}&limit=5`
      : `/api/news?symbol=${sym}&limit=5`;

    apiGet<NewsPreviewResponse>(url, { headers: buildAuthHeaders(accessToken) })
      .then((d) => {
        setAllArticles(d.data);
        if (marketMoving) setMmTotal(d.total ?? 0);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol, marketMoving, accessToken, isPro]);

  // Fetch mm count separately once so we can show the badge on the toggle
  const [mmCount, setMmCount] = useState<number | null>(null);
  useEffect(() => {
    if (!isPro) return;
    apiGet<NewsPreviewResponse>(`/api/news/market-moving?symbol=${encodeURIComponent(sec.symbol)}&limit=1`, {
      headers: buildAuthHeaders(accessToken),
    })
      .then((d) => setMmCount(d.total ?? 0))
      .catch(() => setMmCount(null));
  }, [sec.symbol, accessToken, isPro]);

  // Non-pro: show paywall inline
  if (!isPro) {
    return (
      <Card className="flex h-full flex-col px-6 py-5" variant="default">
        <SectionHeading heading="News" subtitle="Latest issuer and parent-company coverage" className="mb-4" />
        <PaywallOverlay reason="free-tier" featureName="News" />
      </Card>
    );
  }

  const displayArticles = allArticles;
  const headerActions = (
    <div className="flex items-center gap-2">
      <button
        onClick={() => setMarketMoving((v) => !v)}
        title={marketMoving ? "Show all news" : "Show market-moving news only"}
        className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-all ${
          marketMoving
            ? "border-red-700/60 bg-red-900/50 text-red-300 shadow-sm shadow-red-900/30"
            : "border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-muted)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]"
        }`}
      >
        <span className={`leading-none ${marketMoving ? "animate-pulse" : ""}`}>🔥</span>
        <span>Market-Moving</span>
        {mmCount != null && mmCount > 0 && !marketMoving && (
          <span className="ml-0.5 rounded-full border border-red-700/40 bg-red-900/60 px-1 py-px text-[9px] font-semibold text-red-300">
            {mmCount}
          </span>
        )}
        {marketMoving && <span className="ml-0.5 h-1.5 w-1.5 rounded-full bg-red-400" />}
      </button>
      <Link
        href={`/news?symbol=${encodeURIComponent(sec.symbol)}${marketMoving ? "&market_moving=true" : ""}`}
        className="whitespace-nowrap text-xs text-[var(--ds-text-accent)] hover:underline"
      >
        View All →
      </Link>
    </div>
  );

  return (
    <Card className="flex h-full flex-col px-6 py-5" variant="default">
      <SectionHeading
        heading="News"
        subtitle="Latest issuer and parent-company coverage"
        className="mb-4"
        action={headerActions}
      />

      {/* Active filter pill */}
      {marketMoving && (
        <div className="mb-3 flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-[10px] px-2 py-1 rounded-full bg-red-950/50 border border-red-800/40 text-red-300">
            🔥 Market-moving only
            {mmTotal > 0 && <span className="opacity-70">· {mmTotal} total</span>}
            <button
              onClick={() => setMarketMoving(false)}
              className="ml-0.5 text-red-500 hover:text-red-300 transition-colors leading-none"
              aria-label="Clear filter"
            >
              ✕
            </button>
          </span>
        </div>
      )}

      {loading && <PreviewSkeleton rows={4} impact={marketMoving} />}
      {error && !loading && <p className="text-sm text-[var(--ds-status-error)]">Failed to load news: {error}</p>}
      {!loading && !error && displayArticles.length === 0 && (
        <p className="text-sm text-[var(--ds-text-muted)]">
          {marketMoving
            ? "No market-moving articles flagged for this issuer yet."
            : "No recent news found for this issuer."}
        </p>
      )}
      {!loading && !error && displayArticles.length > 0 && (
        <div className="space-y-3 flex-1">
          {displayArticles.map((article) => (
            <NewsArticleCard key={article.id} article={article} />
          ))}
        </div>
      )}
    </Card>
  );
}

function SecFilingsSection({ sec, accessToken }: { sec: SecurityDetail; accessToken?: string }) {
  const { isPro } = useSubscription();
  const [filings, setFilings] = useState<FilingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isPro) {
      setLoading(false);
      return;
    }
    setLoading(true);
    setError(null);
    apiGet<FilingsPreviewResponse>(`/api/edgar/filings?symbol=${encodeURIComponent(sec.symbol)}&limit=5`, {
      headers: buildAuthHeaders(accessToken),
    })
      .then((d) => setFilings(d.filings))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol, accessToken, isPro]);

  if (!isPro) {
    return (
      <Card className="h-full px-6 py-5" variant="default">
        <SectionHeading heading="SEC Filings" subtitle="Recent issuer filings from the SEC feed" className="mb-4" />
        <PaywallOverlay reason="free-tier" featureName="SEC Filings" />
      </Card>
    );
  }

  return (
    <Card className="h-full px-6 py-5" variant="default">
      <SectionHeading
        heading="SEC Filings"
        subtitle="Recent issuer filings from the SEC feed"
        className="mb-4"
        action={
          <Link
            href={`/sec-filings?symbol=${encodeURIComponent(sec.symbol)}`}
            className="whitespace-nowrap text-xs text-[var(--ds-text-accent)] hover:underline"
          >
            View All SEC Filings →
          </Link>
        }
      />

      {loading && <PreviewSkeleton />}
      {error && !loading && <p className="text-sm text-[var(--ds-status-error)]">Failed to load filings: {error}</p>}
      {!loading && !error && filings.length === 0 && (
        <p className="text-sm text-[var(--ds-text-muted)]">No recent SEC filings found for this issuer.</p>
      )}
      {!loading && !error && filings.length > 0 && (
        <div className="space-y-3">
          {filings.map((filing, idx) => {
            const isHigh = filing.impact_level === "high";
            const isMedium = filing.impact_level === "medium";
            const hasBadge = isHigh || isMedium;
            const rowBorder = isHigh
              ? "border-red-800/60"
              : isMedium
              ? "border-amber-800/50"
              : "border-[var(--ds-border-muted)]";
            return (
              <div
                key={filingKey(filing, idx)}
                className={`rounded-lg border bg-[var(--ds-bg-card-elevated)]/60 px-4 py-3 ${rowBorder}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <Badge variant="status" className="px-2 py-0.5 text-[10px] uppercase tracking-wide">
                        {filing.filing_type ?? "Filing"}
                      </Badge>
                      <span className="text-xs text-[var(--ds-text-muted)]">{fmtDate(filing.filed_at)}</span>
                      {hasBadge && (
                        <Badge
                          variant={isHigh ? "loss" : "neutral"}
                          className="gap-1 px-1.5 py-0.5 text-[10px] uppercase tracking-wide"
                          title={filing.impact_reason ?? undefined}
                        >
                          {isHigh ? "🔴" : "🟡"}
                          {filing.impact_category
                            ? filing.impact_category.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
                            : filing.impact_level}
                        </Badge>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-[var(--ds-text-primary)]">
                      {filing.description ?? "SEC filing"}
                    </p>
                    {hasBadge && filing.impact_reason && (
                      <p className="mt-1 text-xs text-[var(--ds-text-secondary)] leading-relaxed">
                        {filing.impact_reason}
                      </p>
                    )}
                    {hasBadge && filing.affected_preferred_tickers && filing.affected_preferred_tickers.length > 0 && (
                      <div className="flex flex-wrap gap-1 mt-1.5">
                        {filing.affected_preferred_tickers.map((ticker) => (
                          <Link
                            key={ticker}
                            href={`/security/${ticker}`}
                            className="text-[var(--ds-text-accent)] hover:underline inline-flex"
                          >
                            <Badge variant="ticker" className="px-1.5 py-0.5 font-mono text-[10px]">
                              {ticker}
                            </Badge>
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                  {filing.edgar_url && (
                    <a
                      href={filing.edgar_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="ds-link-external shrink-0 text-xs text-sky-400 hover:text-sky-300"
                    >
                      SEC →
                    </a>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Comments Section (Step 29.13)
// ---------------------------------------------------------------------------

type CommentItem = {
  id: number;
  user_display_name: string;
  body: string;
  upvotes: number;
  downvotes: number;
  created_at: string;
  updated_at: string;
  can_delete: boolean;
  replies: CommentItem[];
};

type CommentsPageResponse = {
  total: number;
  page: number;
  limit: number;
  pages: number;
  data: CommentItem[];
};

type VoteResponse = {
  upvotes: number;
  downvotes: number;
};

function mergeComments(existing: CommentItem[], incoming: CommentItem[]): CommentItem[] {
  const seen = new Set<number>();
  const merged: CommentItem[] = [];

  for (const comment of [...existing, ...incoming]) {
    if (seen.has(comment.id)) continue;
    seen.add(comment.id);
    merged.push(comment);
  }

  return merged;
}

function updateCommentVoteCounts(
  comments: CommentItem[],
  commentId: number,
  vote: VoteResponse
): CommentItem[] {
  return comments.map((comment) => {
    if (comment.id === commentId) {
      return { ...comment, upvotes: vote.upvotes, downvotes: vote.downvotes };
    }

    if (comment.replies.length === 0) {
      return comment;
    }

    return {
      ...comment,
      replies: updateCommentVoteCounts(comment.replies, commentId, vote),
    };
  });
}

type CommentCardProps = {
  comment: CommentItem;
  canInteract: boolean;
  canDelete: boolean;
  replyToId: number | null;
  replyDrafts: Record<number, string>;
  replyingToId: number | null;
  votingCommentId: number | null;
  deletingCommentId: number | null;
  onVote: (commentId: number, value: 1 | -1) => Promise<void>;
  onDelete: (commentId: number) => Promise<void>;
  onOpenReply: (commentId: number | null) => void;
  onReplyDraftChange: (commentId: number, value: string) => void;
  onSubmitReply: (commentId: number) => Promise<void>;
  depth?: number;
};

function CommentCard({
  comment,
  canInteract,
  canDelete,
  replyToId,
  replyDrafts,
  replyingToId,
  votingCommentId,
  deletingCommentId,
  onVote,
  onDelete,
  onOpenReply,
  onReplyDraftChange,
  onSubmitReply,
  depth = 0,
}: CommentCardProps) {
  const replyDraft = replyDrafts[comment.id] ?? "";
  const isReplyOpen = replyToId === comment.id;
  const isReply = depth > 0;

  return (
    <div
      className={`rounded-xl border ${
        isReply ? "border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60" : "border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]"
      } px-4 py-4`}
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap text-xs text-[var(--ds-text-muted)]">
            <span className="font-semibold text-[var(--ds-text-primary)]">{comment.user_display_name}</span>
            <span>•</span>
            <span title={new Date(comment.created_at).toLocaleString()}>{timeAgo(comment.created_at)}</span>
            {comment.updated_at !== comment.created_at && (
              <>
                <span>•</span>
                <span className="text-[var(--ds-text-muted)]">edited</span>
              </>
            )}
          </div>
          <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-[var(--ds-text-primary)]">
            {comment.body}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0 text-xs">
          <button
            type="button"
            onClick={() => void onVote(comment.id, 1)}
            disabled={!canInteract || votingCommentId === comment.id}
            className="rounded border border-[var(--ds-border-default)] px-2 py-1 text-[var(--ds-text-secondary)] hover:border-emerald-500 hover:text-emerald-300 disabled:cursor-not-allowed disabled:opacity-50"
            title={canInteract ? "Upvote" : "Log in to vote"}
          >
            ▲ {comment.upvotes}
          </button>
          <button
            type="button"
            onClick={() => void onVote(comment.id, -1)}
            disabled={!canInteract || votingCommentId === comment.id}
            className="rounded border border-[var(--ds-border-default)] px-2 py-1 text-[var(--ds-text-secondary)] hover:border-red-500 hover:text-red-300 disabled:cursor-not-allowed disabled:opacity-50"
            title={canInteract ? "Downvote" : "Log in to vote"}
          >
            ▼ {comment.downvotes}
          </button>
          {!isReply && (
            <button
              type="button"
              onClick={() => onOpenReply(isReplyOpen ? null : comment.id)}
              disabled={!canInteract}
              className="rounded border border-[var(--ds-border-default)] px-2 py-1 text-[var(--ds-text-secondary)] hover:border-blue-500 hover:text-blue-300 disabled:cursor-not-allowed disabled:opacity-50"
              title={canInteract ? "Reply" : "Log in to reply"}
            >
              Reply
            </button>
          )}
          {canDelete && (
            <button
              type="button"
              onClick={() => void onDelete(comment.id)}
              disabled={deletingCommentId === comment.id}
              className="rounded border border-[var(--ds-border-default)] px-2 py-1 text-[var(--ds-text-secondary)] hover:border-red-500 hover:text-red-300 disabled:cursor-not-allowed disabled:opacity-50"
              title="Delete comment"
            >
              {deletingCommentId === comment.id ? "Deleting..." : "Delete"}
            </button>
          )}
        </div>
      </div>

      {isReplyOpen && (
        <div className="mt-3 rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-page)]/70 p-3">
          <textarea
            value={replyDraft}
            onChange={(e) => onReplyDraftChange(comment.id, e.target.value)}
            maxLength={2000}
            rows={3}
            placeholder="Write a reply..."
            className="w-full rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-3 py-2 text-sm text-[var(--ds-text-primary)] outline-none placeholder:text-[var(--ds-text-muted)] focus:border-blue-500"
          />
          <div className="mt-2 flex items-center justify-between gap-3">
            <span className="text-xs text-[var(--ds-text-muted)]">{replyDraft.trim().length}/2000</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onOpenReply(null)}
                className="rounded border border-[var(--ds-border-default)] px-3 py-1.5 text-xs text-[var(--ds-text-secondary)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]"
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void onSubmitReply(comment.id)}
                disabled={replyingToId === comment.id || replyDraft.trim().length === 0}
                className="rounded bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
              >
                {replyingToId === comment.id ? "Posting..." : "Post Reply"}
              </button>
            </div>
          </div>
        </div>
      )}

      {comment.replies.length > 0 && (
        <div className="mt-4 space-y-3 border-l border-[var(--ds-border-default)] pl-4">
          {comment.replies.map((reply) => (
            <CommentCard
              key={reply.id}
              comment={reply}
              canInteract={canInteract}
              canDelete={reply.can_delete}
              replyToId={replyToId}
              replyDrafts={replyDrafts}
              replyingToId={replyingToId}
              votingCommentId={votingCommentId}
              deletingCommentId={deletingCommentId}
              onVote={onVote}
              onDelete={onDelete}
              onOpenReply={onOpenReply}
              onReplyDraftChange={onReplyDraftChange}
              onSubmitReply={onSubmitReply}
              depth={depth + 1}
            />
          ))}
        </div>
      )}
    </div>
  );
}

function CommentsSection({ sec }: { sec: SecurityDetail }) {
  const { data: session, status } = useSession();
  const accessToken = session?.accessToken;
  const userLabel =
    session?.user?.displayName?.trim() ||
    session?.user?.name?.trim() ||
    session?.user?.email?.split("@", 1)[0] ||
    "Your account";
  const authLinksTarget = encodeURIComponent(`/security/${sec.symbol}`);
  const [comments, setComments] = useState<CommentItem[]>([]);
  const [sort, setSort] = useState<"newest" | "top">("newest");
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [replyToId, setReplyToId] = useState<number | null>(null);
  const [replyDrafts, setReplyDrafts] = useState<Record<number, string>>({});
  const [replyingToId, setReplyingToId] = useState<number | null>(null);
  const [votingCommentId, setVotingCommentId] = useState<number | null>(null);
  const [deletingCommentId, setDeletingCommentId] = useState<number | null>(null);

  const canInteract = Boolean(accessToken);
  const hasMore = page < pages;

  const fetchComments = async (targetPage: number, append: boolean): Promise<void> => {
    if (append) {
      setLoadingMore(true);
    } else {
      setLoading(true);
    }
    setError(null);

    try {
      const response = await apiGet<CommentsPageResponse>(
        `/api/securities/${encodeURIComponent(sec.symbol)}/comments?sort=${sort}&page=${targetPage}&limit=20`,
        {
          headers: buildAuthHeaders(accessToken),
        },
      );

      setTotal(response.total);
      setPage(response.page);
      setPages(response.pages);
      setComments((prev) => (append ? mergeComments(prev, response.data) : response.data));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load comments.");
      if (!append) {
        setComments([]);
      }
    } finally {
      setLoading(false);
      setLoadingMore(false);
    }
  };

  useEffect(() => {
    void fetchComments(1, false);
  }, [accessToken, sec.symbol, sort]);

  const authHeaders = buildAuthHeaders(accessToken);

  const handleRootSubmit = async (): Promise<void> => {
    if (!canInteract) {
      setError("Log in to post comments.");
      return;
    }

    const body = draft.trim();
    if (!body) return;

    setSubmitting(true);
    setError(null);
    try {
      await apiPost<CommentItem, { body: string; parent_comment_id: number | null }>(
        `/api/securities/${encodeURIComponent(sec.symbol)}/comments`,
        { body, parent_comment_id: null },
        { headers: authHeaders }
      );
      setDraft("");
      await fetchComments(1, false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to post comment.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleReplySubmit = async (commentId: number): Promise<void> => {
    if (!canInteract) {
      setError("Log in to reply.");
      return;
    }

    const body = (replyDrafts[commentId] ?? "").trim();
    if (!body) return;

    setReplyingToId(commentId);
    setError(null);
    try {
      await apiPost<CommentItem, { body: string; parent_comment_id: number | null }>(
        `/api/securities/${encodeURIComponent(sec.symbol)}/comments`,
        { body, parent_comment_id: commentId },
        { headers: authHeaders }
      );
      setReplyDrafts((prev) => ({ ...prev, [commentId]: "" }));
      setReplyToId(null);
      await fetchComments(1, false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to post reply.");
    } finally {
      setReplyingToId(null);
    }
  };

  const handleVote = async (commentId: number, value: 1 | -1): Promise<void> => {
    if (!canInteract) {
      setError("Log in to vote on comments.");
      return;
    }

    setVotingCommentId(commentId);
    setError(null);
    try {
      const response = await apiPost<VoteResponse, { value: 1 | -1 }>(
        `/api/comments/${commentId}/vote`,
        { value },
        { headers: authHeaders }
      );
      setComments((prev) => updateCommentVoteCounts(prev, commentId, response));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to vote on comment.");
    } finally {
      setVotingCommentId(null);
    }
  };

  const handleDelete = async (commentId: number): Promise<void> => {
    if (!authHeaders || !canInteract) {
      setError("Log in to delete comments.");
      return;
    }

    const confirmed = window.confirm("Delete this comment?");
    if (!confirmed) return;

    setDeletingCommentId(commentId);
    setError(null);
    try {
      await apiDelete(`/api/comments/${commentId}`, { headers: authHeaders });
      if (replyToId === commentId) {
        setReplyToId(null);
      }
      await fetchComments(1, false);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to delete comment.");
    } finally {
      setDeletingCommentId(null);
    }
  };

  return (
    <Card className="px-6 py-5" variant="default">
      <SectionHeading
        heading="Comments"
        subtitle={`Threaded discussion for ${sec.symbol}. Top-level comments can have one reply layer.`}
        className="border-b border-[var(--ds-border-muted)] pb-4"
        action={
          <div className="flex items-center gap-2">
            <span className="text-xs text-[var(--ds-text-muted)]">Sort:</span>
          <button
            type="button"
            onClick={() => setSort("newest")}
            className={`rounded px-3 py-1.5 text-xs font-medium ${
              sort === "newest"
                ? "bg-blue-600 text-white"
                : "border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-muted)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]"
            }`}
          >
            Newest
          </button>
          <button
            type="button"
            onClick={() => setSort("top")}
            className={`rounded px-3 py-1.5 text-xs font-medium ${
              sort === "top"
                ? "bg-blue-600 text-white"
                : "border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-muted)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]"
            }`}
          >
            Top Voted
          </button>
          </div>
        }
      />

      <div className="mt-4 rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-page)]/60 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] px-4 py-3 text-sm">
          {status === "loading" ? (
            <span className="text-[var(--ds-text-secondary)]">Checking your session...</span>
          ) : canInteract ? (
            <span className="text-[var(--ds-text-secondary)]">
              Posting as <span className="font-semibold text-[var(--ds-text-primary)]">{userLabel}</span>
            </span>
          ) : (
            <span className="text-[var(--ds-text-secondary)]">
              Read-only mode.{" "}
              <Link
                href={`/login?callbackUrl=${authLinksTarget}`}
                className="text-[var(--ds-text-accent)] hover:underline"
              >
                Log in
              </Link>{" "}
              or{" "}
              <Link
                href={`/register?callbackUrl=${authLinksTarget}`}
                className="text-[var(--ds-text-accent)] hover:underline"
              >
                register
              </Link>{" "}
              to comment.
            </span>
          )}
        </div>

        <div className="mt-4">
          <textarea
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            maxLength={2000}
            rows={4}
            disabled={!canInteract || submitting}
            placeholder={canInteract ? "Write a comment..." : "Log in to write a comment..."}
            className="w-full rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-3 py-2 text-sm text-[var(--ds-text-primary)] outline-none placeholder:text-[var(--ds-text-muted)] focus:border-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
          />
          <div className="mt-2 flex items-center justify-between gap-3">
            <span className="text-xs text-[var(--ds-text-muted)]">{draft.trim().length}/2000</span>
            <button
              type="button"
              onClick={() => void handleRootSubmit()}
              disabled={!canInteract || submitting || draft.trim().length === 0}
              className="rounded bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {submitting ? "Posting..." : "Post"}
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="mt-4 rounded-lg border border-red-800 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          {error}
        </div>
      )}

      <div className="mt-5 flex items-center justify-between gap-3 text-xs text-[var(--ds-text-muted)]">
        <span>{total} top-level comment{total === 1 ? "" : "s"}</span>
        {pages > 0 && (
          <span>
            Page {page} of {pages}
          </span>
        )}
      </div>

      <div className="mt-4 space-y-4">
        {loading && (
          <div className="space-y-3 animate-pulse">
            <div className="h-28 rounded-xl bg-[var(--ds-bg-card-elevated)]" />
            <div className="h-24 rounded-xl bg-[var(--ds-bg-card-elevated)]" />
          </div>
        )}

        {!loading && comments.length === 0 && !error && (
          <p className="rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-page)]/50 px-4 py-5 text-sm text-[var(--ds-text-muted)]">
            No comments yet. Be the first to start the discussion.
          </p>
        )}

        {!loading &&
          comments.map((comment) => (
            <CommentCard
              key={comment.id}
              comment={comment}
              canInteract={canInteract}
              canDelete={comment.can_delete}
              replyToId={replyToId}
              replyDrafts={replyDrafts}
              replyingToId={replyingToId}
              votingCommentId={votingCommentId}
              deletingCommentId={deletingCommentId}
              onVote={handleVote}
              onDelete={handleDelete}
              onOpenReply={setReplyToId}
              onReplyDraftChange={(commentId, value) =>
                setReplyDrafts((prev) => ({ ...prev, [commentId]: value }))
              }
              onSubmitReply={handleReplySubmit}
            />
          ))}
      </div>

      {hasMore && !loading && (
        <div className="mt-5">
          <button
            type="button"
            onClick={() => void fetchComments(page + 1, true)}
            disabled={loadingMore}
            className="rounded border border-[var(--ds-border-default)] px-4 py-2 text-sm text-[var(--ds-text-secondary)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)] disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loadingMore ? "Loading..." : "Load more comments..."}
          </button>
        </div>
      )}
    </Card>
  );
}

// Main Page
// ---------------------------------------------------------------------------

export default function SecurityDetailPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = params?.symbol ?? "";
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  const [data, setData] = useState<SecurityDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    apiGet<SecurityDetail>(`/api/securities/${encodeURIComponent(symbol)}`, {
      headers: buildAuthHeaders(accessToken),
    })
      .then((d) => setData(d))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [symbol, accessToken]);

  return (
    <PageShell variant="detail">
      {/* Loading */}
      {loading && (
        <div className="animate-pulse space-y-4">
          <div className="h-32 rounded-xl bg-[var(--ds-bg-card-elevated)]" />
          <div className="h-20 rounded-xl bg-[var(--ds-bg-card-elevated)]" />
        </div>
      )}

      {/* Error */}
      {!loading && error && (
        <div className="rounded-xl border border-red-700 bg-red-950/40 px-6 py-5">
          <p className="text-[var(--ds-status-error)] font-semibold">Failed to load security</p>
          <p className="text-sm text-red-300 mt-1">{error}</p>
          <button
            onClick={() => {
              setLoading(true);
              setError(null);
              apiGet<SecurityDetail>(`/api/securities/${encodeURIComponent(symbol)}`, {
                headers: buildAuthHeaders(accessToken),
              })
                .then((d) => setData(d))
                .catch((e: Error) => setError(e.message))
                .finally(() => setLoading(false));
            }}
            className="mt-3 text-xs text-red-300 hover:text-red-200 underline"
          >
            Retry
          </button>
        </div>
      )}

      {/* Content */}
      {!loading && !error && data && (
        <div className="space-y-6">
          <DetailBreadcrumb
            parentLabel={data.common_stock_symbol ?? undefined}
            parentHref={data.common_stock_symbol ? `/stock/${data.common_stock_symbol}` : undefined}
            screenerHref="/screener"
          />
          {/* Row 1: Hero + Related */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1fr_minmax(0,0.65fr)]">
            <HeroSection sec={data} />
            <RelatedSecuritiesSection sec={data} accessToken={accessToken} />
          </div>

          {/* Row 2: Chart */}
          <PriceChart symbol={data.symbol} />

          {/* Row 3: News + SEC Filings */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <NewsSection sec={data} accessToken={accessToken} />
            <SecFilingsSection sec={data} accessToken={accessToken} />
          </div>

          {/* Row 4: Yield Breakdown | Dividends */}
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <YieldBreakdownCard sec={data} />
            <DividendSection sec={data} />
          </div>

          {/* Row 5: ETF Exposure */}
          <EtfExposureTable sec={data} />
          {/* Row 6: Comments */}
          <CommentsSection sec={data} />
        </div>
      )}
    </PageShell>
  );
}
