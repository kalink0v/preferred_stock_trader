"use client";

import React, { useEffect, useRef, useState } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useSession } from "next-auth/react";
import { apiDelete, apiGet, apiPost, buildAuthHeaders } from "@/lib/apiClient";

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

// ---------------------------------------------------------------------------
// Hero Section (Step 29.1)
// ---------------------------------------------------------------------------

function HeroSection({ sec }: { sec: SecurityDetail }) {
  const isPositive = (sec.change_pct ?? 0) > 0;
  const isNegative = (sec.change_pct ?? 0) < 0;
  const changeColor = isPositive
    ? "text-emerald-400"
    : isNegative
    ? "text-red-400"
    : "text-slate-400";
  const arrow = isPositive ? "▲" : isNegative ? "▼" : "–";

  const netStr =
    sec.net_change != null
      ? `${sec.net_change > 0 ? "+" : ""}${sec.net_change.toFixed(2)}`
      : null;
  const pctStr =
    sec.change_pct != null
      ? `${sec.change_pct > 0 ? "+" : ""}${sec.change_pct.toFixed(2)}%`
      : null;

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        {/* Left: symbol + name + price */}
        <div className="flex flex-col gap-1 min-w-0">
          <div className="flex items-center gap-3 flex-wrap">
            <span className="text-3xl font-bold font-mono tracking-tight text-white">
              {sec.symbol}
            </span>
            {sec.is_suspended && (
              <span className="rounded px-2 py-0.5 text-xs font-semibold bg-red-900/60 text-red-300 border border-red-700">
                SUSPENDED
              </span>
            )}
            {sec.is_cumulative ? (
              <span className="rounded px-2 py-0.5 text-xs font-semibold bg-emerald-900/60 text-emerald-300 border border-emerald-700">
                Cumulative
              </span>
            ) : (
              <span className="rounded px-2 py-0.5 text-xs font-semibold bg-amber-900/60 text-amber-300 border border-amber-700">
                Non-Cum
              </span>
            )}
          </div>
          <p className="text-sm text-slate-400 leading-snug max-w-xl">{sec.company_name}</p>
          <div className={`flex items-center gap-2 mt-1 text-2xl font-semibold ${changeColor}`}>
            <span className="text-white">${fmt2(sec.last)}</span>
            {(netStr || pctStr) && (
              <span className={changeColor}>
                {netStr && netStr} {pctStr && `(${pctStr})`} {arrow}
              </span>
            )}
          </div>
          {sec.price_stale && (
            <p className="text-xs text-amber-400 mt-0.5">Price may be delayed</p>
          )}
        </div>

        {/* Right: badges */}
        <div className="flex flex-row flex-wrap gap-2 sm:flex-col sm:items-end sm:gap-2 shrink-0">
          {sec.sector && (
            <span className="rounded-md px-3 py-1 text-xs font-semibold bg-slate-700 text-slate-200 border border-slate-600">
              {sec.sector}
            </span>
          )}
          {sec.security_type && (
            <span className="rounded-md px-3 py-1 text-xs font-semibold bg-blue-900/60 text-blue-300 border border-blue-700">
              {sec.security_type}
            </span>
          )}
          {sec.exchange && (
            <span className="rounded-md px-3 py-1 text-xs font-semibold bg-slate-700 text-slate-200 border border-slate-600">
              {sec.exchange}
            </span>
          )}
          {sec.fi_type && sec.fi_type !== sec.rate_type && (
            <span className="rounded-md px-3 py-1 text-xs font-semibold bg-violet-900/60 text-violet-300 border border-violet-700">
              {sec.fi_type}
            </span>
          )}
          {sec.rate_type && (
            <span className="rounded-md px-3 py-1 text-xs font-semibold bg-indigo-900/60 text-indigo-300 border border-indigo-700">
              {sec.rate_type}
            </span>
          )}
        </div>
      </div>

      {/* Quick stats bar */}
      <div className="mt-4 pt-4 border-t border-slate-700 grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4 md:grid-cols-6 text-sm">
        <div>
          <span className="text-slate-500 text-xs">Par</span>
          <p className="font-semibold text-slate-100">{sec.par != null ? `$${fmt2(sec.par)}` : "—"}</p>
        </div>
        <div>
          <span className="text-slate-500 text-xs">Coupon</span>
          <p className="font-semibold text-slate-100">{fmtPct(sec.coupon)}</p>
        </div>
        <div>
          <span className="text-slate-500 text-xs">CY</span>
          <p className="font-semibold text-emerald-400">{fmtPct(sec.cy)}</p>
        </div>
        <div>
          <span className="text-slate-500 text-xs">YTW</span>
          <p className="font-semibold text-emerald-400">{fmtPct(sec.ytw)}</p>
        </div>
        <div>
          <span className="text-slate-500 text-xs">Call Date</span>
          <p className="font-semibold text-slate-100">{fmtDate(sec.call_date)}</p>
        </div>
        <div>
          <span className="text-slate-500 text-xs">Frequency</span>
          <p className="font-semibold text-slate-100">{frequencyLabel(sec.frequency)}</p>
        </div>
      </div>

      {/* Common stock link */}
      {sec.common_stock_symbol && (
        <div className="mt-3">
          <Link
            href={`/stock/${sec.common_stock_symbol}`}
            className="text-xs text-blue-400 hover:text-blue-300 hover:underline"
          >
            View {sec.common_stock_symbol} common stock →
          </Link>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Key Stats + Yield Breakdown (Step 29.3)
// ---------------------------------------------------------------------------

type StatRowProps = { label: string; value: React.ReactNode };
function StatRow({ label, value }: StatRowProps) {
  return (
    <div className="flex items-baseline justify-between gap-2 py-1.5 border-b border-slate-800 last:border-0">
      <span className="text-xs text-slate-500 shrink-0">{label}</span>
      <span className="text-sm font-medium text-slate-100 text-right">{value}</span>
    </div>
  );
}

function KeyStatsCard({ sec }: { sec: SecurityDetail }) {
  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-5 py-4 h-full">
      <h2 className="text-sm font-semibold text-slate-300 mb-3">Key Stats</h2>
      <StatRow label="CY" value={<span className="text-emerald-400">{fmtPct(sec.cy)}</span>} />
      <StatRow label="YTW" value={<span className="text-emerald-400">{fmtPct(sec.ytw)}</span>} />
      <StatRow label="YTC XIRR" value={fmtPct(sec.ytc_xirr)} />
      <StatRow label="YTM XIRR" value={fmtPct(sec.ytm_xirr)} />
      <StatRow label="Par" value={sec.par != null ? `$${fmt2(sec.par)}` : "—"} />
      <StatRow label="Coupon" value={fmtPct(sec.coupon)} />
      <StatRow
        label="Call Date"
        value={
          sec.call_date ? (
            <span className={new Date(sec.call_date) < new Date() ? "text-red-400" : ""}>
              {fmtDate(sec.call_date)}
            </span>
          ) : "—"
        }
      />
      <StatRow label="Maturity" value={fmtDate(sec.maturity_date)} />
      <StatRow label="Frequency" value={frequencyLabel(sec.frequency)} />
      <StatRow label="Seniority" value={sec.seniority ?? "—"} />
      <StatRow
        label="Cumulative"
        value={
          sec.is_cumulative ? (
            <span className="text-emerald-400">Yes ✓</span>
          ) : (
            <span className="text-amber-400">No ✗</span>
          )
        }
      />
      <StatRow
        label="Suspended"
        value={
          sec.is_suspended ? (
            <span className="text-red-400">Yes</span>
          ) : (
            <span className="text-emerald-400">No</span>
          )
        }
      />
    </div>
  );
}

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
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-5 py-4 h-full">
      <div className="flex items-center justify-between mb-3">
        <h2 className="text-sm font-semibold text-slate-300">Yield Breakdown</h2>
        <div className="flex items-center gap-3 text-[10px] text-slate-500">
          <span className="flex items-center gap-1">
            <span className="inline-block w-2 h-2 rounded-sm bg-blue-500/60" />
            active = CY formula used
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block w-2 h-2 rounded-sm bg-emerald-500/60" />
            ytw = lowest yield
          </span>
        </div>
      </div>
      <div className="space-y-0">
        {rows.map((row) => {
          const isNull = row.value == null;
          const isYtwRow = row.label === "YTW";

          let rowClass = "flex items-center justify-between gap-2 py-1.5 border-b border-slate-800 last:border-0 pl-2 rounded-sm";
          if (row.isActive) rowClass += " border-l-2 border-l-blue-500 bg-blue-950/30 pl-2";
          if (isYtwRow) rowClass += " border-l-2 border-l-emerald-500 bg-emerald-950/20 pl-2";

          return (
            <div key={row.label} className={rowClass}>
              <div className="flex items-center gap-1.5 text-xs text-slate-400">
                {row.label}
                {row.isActive && (
                  <span className="relative group inline-flex items-center">
                    <span className="text-[10px] text-blue-400 font-semibold uppercase tracking-wide cursor-help underline decoration-dotted">
                      active
                    </span>
                    <div className="pointer-events-none absolute bottom-full left-0 mb-2 z-50 hidden group-hover:block w-72 rounded-lg border border-blue-800 bg-slate-950 px-3 py-2.5 shadow-xl text-left">
                      <p className="text-xs text-slate-200 font-normal leading-relaxed mb-2">
                        This CY formula is currently active — it is the variant selected based on this security&apos;s rate type and available data.
                      </p>
                      <div className="space-y-1.5 text-[11px] text-slate-400 leading-snug">
                        <p><span className="text-blue-300 font-medium">CY Fixed</span> — Annual Amount / Last Price <span className="text-slate-500">(fixed-rate securities)</span></p>
                        <p><span className="text-blue-300 font-medium">CY DIV</span> — (Last Dividend × Frequency) / Last Price <span className="text-slate-500">(floaters with a declared dividend)</span></p>
                        <p><span className="text-blue-300 font-medium">CY Float</span> — (Benchmark Rate + Spread) × Par / Last Price <span className="text-slate-500">(floaters using current benchmark)</span></p>
                      </div>
                    </div>
                  </span>
                )}
                {row.isYtw && !isYtwRow && (
                  <span
                    className="text-[10px] text-emerald-400 font-semibold uppercase tracking-wide cursor-help"
                    title="This yield equals YTW (Yield to Worst) — it is the lowest yield across all applicable horizons."
                  >
                    ytw
                  </span>
                )}
              </div>
              <span className={`text-sm font-medium text-right ${isNull ? "text-slate-600" : isYtwRow ? "text-emerald-400" : row.isActive ? "text-blue-300" : "text-slate-100"}`}>
                {isNull ? "—" : fmtPct(row.value)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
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
    apiGet<DividendHistoryResponse>(`/api/dividends/${encodeURIComponent(sec.symbol)}?limit=12`)
      .then((d) => setEvents(d.events))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol]);

  // Days until next ex-dividend
  const daysAway = sec.days_to_ex_dividend;
  const nextExDisplay = sec.ex_dividend ? fmtDate(sec.ex_dividend) : null;

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <h2 className="text-sm font-semibold text-slate-300 mb-4">Dividends</h2>

      {/* Top stats row */}
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-4 mb-5">
        <div>
          <p className="text-xs text-slate-500 mb-0.5">Accumulated Dividend</p>
          <p className="text-lg font-semibold text-amber-400">
            {sec.accumulated_dividend != null ? `$${fmt4(sec.accumulated_dividend)}` : "—"}
          </p>
        </div>
        <div>
          <p className="text-xs text-slate-500 mb-0.5">Next Expected Ex-Date</p>
          {nextExDisplay ? (
            <p className="text-lg font-semibold text-slate-100">
              {nextExDisplay}
              {daysAway != null && (
                <span className={`ml-2 text-sm font-normal ${daysAway <= 5 ? "text-amber-400" : "text-slate-400"}`}>
                  {daysAway === 0 ? "today" : daysAway === 1 ? "tomorrow" : `in ${daysAway}d`}
                </span>
              )}
            </p>
          ) : (
            <p className="text-lg font-semibold text-slate-500">—</p>
          )}
        </div>
        <div>
          <p className="text-xs text-slate-500 mb-0.5">Last Dividend</p>
          <p className="text-lg font-semibold text-slate-100">
            {sec.dividend != null ? `$${fmt4(sec.dividend)}` : "—"}
          </p>
        </div>
      </div>

      {/* History table */}
      {loading && <div className="h-40 animate-pulse rounded bg-slate-800" />}
      {error && !loading && (
        <p className="text-sm text-red-400">Failed to load dividend history: {error}</p>
      )}
      {!loading && !error && events.length === 0 && (
        <p className="text-sm text-slate-500">No dividend history available.</p>
      )}
      {!loading && !error && events.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-slate-500 border-b border-slate-700">
                <th className="text-left pb-2 pr-4 font-medium">Ex-Date</th>
                <th className="text-left pb-2 pr-4 font-medium">Payment Date</th>
                <th className="text-right pb-2 pr-4 font-medium">Amount</th>
                <th className="text-left pb-2 font-medium">Declared</th>
              </tr>
            </thead>
            <tbody>
              {events.map((ev) => (
                <tr
                  key={ev.ex_date}
                  className="border-b border-slate-800 last:border-0 hover:bg-slate-800/40"
                >
                  <td className="py-1.5 pr-4 font-mono text-slate-100">{fmtDate(ev.ex_date)}</td>
                  <td className="py-1.5 pr-4 text-slate-300">{fmtDate(ev.payment_date)}</td>
                  <td className="py-1.5 pr-4 text-right font-mono text-emerald-400">
                    {ev.amount != null ? `$${ev.amount.toFixed(4)}` : "—"}
                  </td>
                  <td className="py-1.5 text-slate-400">{fmtDate(ev.declared_date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Floating Rate Section (Step 29.5) — only for Fix-Float / Floating securities
// ---------------------------------------------------------------------------

function FloatingRateSection({ sec }: { sec: SecurityDetail }) {
  // Effective rate = benchmark + spread + ARRC, clamped to [min, max]
  const rawEffective =
    (sec.benchmark_rate ?? 0) + (sec.fixed_rate ?? 0) + (sec.arrc_value ?? 0);
  const effective = (() => {
    let v = rawEffective;
    if (sec.min_rate != null && v < sec.min_rate) v = sec.min_rate;
    if (sec.max_rate != null && v > sec.max_rate) v = sec.max_rate;
    return v;
  })();

  const hasBenchmark = sec.benchmark_type != null || sec.benchmark_rate != null;
  if (!hasBenchmark) return null;

  type FloatRow = { label: string; value: React.ReactNode };
  const rows: FloatRow[] = [
    { label: "Benchmark Type",   value: sec.benchmark_type ?? "—" },
    { label: "Benchmark Rate",   value: sec.benchmark_rate != null ? fmtPct(sec.benchmark_rate) : "—" },
    { label: "Fixed Rate",     value: sec.fixed_rate != null ? `+${fmtPct(sec.fixed_rate)}` : "—" },
    { label: "ARRC Adjustment",  value: sec.arrc_value != null ? `+${fmtPct(sec.arrc_value)}` : "—" },
    {
      label: "Effective Rate",
      value: (
        <span className="text-blue-300 font-semibold">
          {fmtPct(effective)}
        </span>
      ),
    },
    { label: "Floor (Min Rate)", value: sec.min_rate != null ? fmtPct(sec.min_rate) : "—" },
    { label: "Cap (Max Rate)",   value: sec.max_rate != null ? fmtPct(sec.max_rate) : "—" },
    {
      label: "Pro Rata Accrual",
      value: sec.pro_rata != null
        ? sec.pro_rata
          ? <span className="text-emerald-400">Yes</span>
          : <span className="text-slate-400">No</span>
        : "—",
    },
  ];

  return (
    <div className="rounded-xl border border-blue-900/50 bg-blue-950/20 px-6 py-5 mb-6">
      <div className="flex items-center gap-2 mb-4">
        <h2 className="text-sm font-semibold text-slate-300">Floating Rate</h2>
        <span className="text-[10px] text-blue-400 font-semibold uppercase tracking-wide border border-blue-700 rounded px-1.5 py-0.5">
          {sec.rate_type ?? "Float"}
        </span>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-x-6 gap-y-3">
        {rows.map((row) => (
          <div key={row.label}>
            <p className="text-xs text-slate-500 mb-0.5">{row.label}</p>
            <p className="text-sm font-medium text-slate-100">{row.value}</p>
          </div>
        ))}
      </div>
      <p className="mt-3 text-[11px] text-slate-600">
        Effective Rate = Benchmark Rate + Fixed Spread + ARRC, clamped to floor/cap
      </p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Credit Ratings Card (Step 29.6)
// ---------------------------------------------------------------------------

type RatingAgency = {
  label: string;
  rating: string | null;
  outlook: string | null;
  date: string | null;
};

function ratingColor(rating: string | null): string {
  if (!rating) return "text-slate-500";
  const r = rating.toUpperCase();
  if (r.startsWith("AAA") || r.startsWith("AA")) return "text-emerald-400";
  if (r.startsWith("A"))  return "text-green-400";
  if (r.startsWith("BBB") || r.startsWith("BAA")) return "text-yellow-400";
  if (r.startsWith("BB")  || r.startsWith("BA"))  return "text-amber-400";
  if (r.startsWith("B"))  return "text-orange-400";
  return "text-red-400"; // CCC and below
}

function CreditRatingsCard({ sec }: { sec: SecurityDetail }) {
  const agencies: RatingAgency[] = [
    { label: "S&P",     rating: sec.sp_rating,     outlook: sec.sp_outlook,     date: sec.sp_date },
    { label: "Moody's", rating: sec.moodys_rating,  outlook: sec.moodys_outlook, date: sec.moodys_date },
    { label: "Fitch",   rating: sec.fitch_rating,   outlook: sec.fitch_outlook,  date: sec.fitch_date },
  ];

  const hasAnyRating = agencies.some((a) => a.rating != null);

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <h2 className="text-sm font-semibold text-slate-300 mb-4">Credit Ratings</h2>

      {!hasAnyRating ? (
        <p className="text-sm text-slate-500">No credit ratings on record.</p>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
          {agencies.map((a) => (
            <div
              key={a.label}
              className="rounded-lg border border-slate-700 bg-slate-800/50 px-4 py-3 flex flex-col gap-1"
            >
              <p className="text-xs text-slate-500 font-medium">{a.label}</p>
              <p className={`text-2xl font-bold font-mono ${ratingColor(a.rating)}`}>
                {a.rating ?? "NR"}
              </p>
              {a.outlook && (
                <p className="text-xs text-slate-400">{a.outlook}</p>
              )}
              {a.date && (
                <p className="text-xs text-slate-600">{fmtDate(a.date)}</p>
              )}
              {!a.rating && (
                <p className="text-xs text-slate-600 italic">Not rated</p>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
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

function fmtShares(v: number): string {
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return v.toString();
}

function DeltaBar({ delta }: { delta: number | null }) {
  if (delta == null) return <span className="text-slate-600 text-xs">—</span>;
  const color = delta > 0 ? "bg-emerald-500" : delta < 0 ? "bg-red-500" : "bg-slate-500";
  const label = delta > 0 ? `+${fmtShares(delta)}` : fmtShares(delta);
  return (
    <span className={`text-xs font-mono ${delta > 0 ? "text-emerald-400" : delta < 0 ? "text-red-400" : "text-slate-400"}`}>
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
      <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
        <h2 className="text-sm font-semibold text-slate-300 mb-2">ETF Exposure</h2>
        <p className="text-sm text-slate-500">Not held by any tracked ETF.</p>
      </div>
    );
  }

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <h2 className="text-sm font-semibold text-slate-300 mb-4">
        ETF Exposure
        <span className="ml-2 text-xs font-normal text-slate-500">({rows.length} ETF{rows.length !== 1 ? "s" : ""})</span>
      </h2>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-xs text-slate-500 border-b border-slate-700">
              <th className="text-left pb-2 pr-6 font-medium">ETF</th>
              <th className="text-right pb-2 pr-6 font-medium">Shares</th>
              <th className="text-right pb-2 pr-6 font-medium">% of Issue</th>
              <th className="text-right pb-2 pr-6 font-medium">Market Value</th>
              <th className="text-left pb-2 font-medium">10-Day Delta</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.etf} className="border-b border-slate-800 last:border-0 hover:bg-slate-800/40">
                <td className="py-2 pr-6 font-mono font-semibold text-blue-300">{row.etf}</td>
                <td className="py-2 pr-6 text-right text-slate-100">{fmtShares(row.shares)}</td>
                <td className="py-2 pr-6 text-right text-slate-400">
                  {row.pct != null ? `${row.pct.toFixed(2)}%` : "—"}
                </td>
                <td className="py-2 pr-6 text-right text-slate-100">{fmtMv(row.mv)}</td>
                <td className="py-2"><DeltaBar delta={row.delta} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Related Securities Section (Step 29.9)
// ---------------------------------------------------------------------------

type RelatedSecurity = {
  symbol: string;
  company_name: string;
  last: number | null;
  cy: number | null;
  ytw: number | null;
  call_date: string | null;
  maturity_date: string | null;
  security_type: string | null;
  rate_type: string | null;
};

type RelatedSecuritiesResponse = {
  total: number;
  data: RelatedSecurity[];
};

function RelatedSecuritiesSection({ sec }: { sec: SecurityDetail }) {
  const [related, setRelated] = useState<RelatedSecurity[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!sec.common_stock_symbol) {
      setLoading(false);
      return;
    }
    apiGet<RelatedSecuritiesResponse>(
      `/api/securities?common_stock=${encodeURIComponent(sec.common_stock_symbol)}&limit=50&sort=symbol&order=asc`
    )
      .then((d) => setRelated(d.data))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol, sec.common_stock_symbol]);

  if (!sec.common_stock_symbol) return null;

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-sm font-semibold text-slate-300">
          Related Securities
          <span className="ml-2 text-xs font-normal text-slate-500">
            ({sec.common_stock_symbol})
          </span>
        </h2>
        <Link
          href={`/stock/${sec.common_stock_symbol}`}
          className="text-xs text-blue-400 hover:text-blue-300 hover:underline"
        >
          View {sec.common_stock_symbol} common stock →
        </Link>
      </div>

      {loading && <div className="h-24 animate-pulse rounded bg-slate-800" />}
      {error && <p className="text-sm text-red-400">Failed to load: {error}</p>}
      {!loading && !error && related.length === 0 && (
        <p className="text-sm text-slate-500">No other issues found.</p>
      )}
      {!loading && !error && related.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-xs text-slate-500 border-b border-slate-700">
                <th className="text-left pb-2 pr-4 font-medium">Symbol</th>
                <th className="text-right pb-2 pr-4 font-medium">Last</th>
                <th className="text-right pb-2 pr-4 font-medium">CY</th>
                <th className="text-right pb-2 pr-4 font-medium">YTW</th>
                <th className="text-left pb-2 pr-4 font-medium">Call Date</th>
                <th className="text-left pb-2 font-medium">Type</th>
              </tr>
            </thead>
            <tbody>
              {related.map((r) => {
                const isCurrent = r.symbol === sec.symbol;
                return (
                  <tr
                    key={r.symbol}
                    className={`border-b border-slate-800 last:border-0 ${
                      isCurrent
                        ? "bg-blue-950/40 border-l-2 border-l-blue-500"
                        : "hover:bg-slate-800/40 cursor-pointer"
                    }`}
                    onClick={() => {
                      if (!isCurrent) window.location.href = `/security/${r.symbol}`;
                    }}
                  >
                    <td className="py-2 pr-4">
                      <span className={`font-mono font-semibold ${isCurrent ? "text-blue-300" : "text-slate-100"}`}>
                        {r.symbol}
                      </span>
                      {isCurrent && (
                        <span className="ml-2 text-[10px] text-blue-400 font-semibold uppercase tracking-wide">current</span>
                      )}
                    </td>
                    <td className="py-2 pr-4 text-right text-slate-300">
                      {r.last != null ? `$${fmt2(r.last)}` : "—"}
                    </td>
                    <td className="py-2 pr-4 text-right text-emerald-400">{fmtPct(r.cy)}</td>
                    <td className="py-2 pr-4 text-right text-emerald-400">{fmtPct(r.ytw)}</td>
                    <td className="py-2 pr-4 text-slate-400">
                      {r.call_date ? (
                        <span className={new Date(r.call_date) < new Date() ? "text-red-400" : ""}>
                          {fmtDate(r.call_date)}
                        </span>
                      ) : "—"}
                    </td>
                    <td className="py-2 text-slate-500 text-xs">
                      {r.rate_type ?? r.security_type ?? "—"}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// News + SEC filings preview sections (Step 29.10 / Milestone 39.25-39.26)
// ---------------------------------------------------------------------------

// Impact classification helpers (mirrors news/page.tsx logic)
type ImpactBadgeCfg = {
  containerCls: string;
  dotCls: string;
  textCls: string;
  rowBgCls: string;
  icon: string;
};

function impactCfg(level: string | null): ImpactBadgeCfg | null {
  if (level === "high") return {
    containerCls: "bg-red-950/60 border border-red-700/50 hover:bg-red-950/80",
    dotCls: "bg-red-500",
    textCls: "text-red-300",
    rowBgCls: "bg-red-950/20 border-red-900/30",
    icon: "🔥",
  };
  if (level === "medium") return {
    containerCls: "bg-amber-950/60 border border-amber-700/50 hover:bg-amber-950/80",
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
        <div key={idx} className="rounded-lg border border-slate-800 bg-slate-800/50 px-4 py-3">
          {impact && <div className="h-5 w-28 rounded bg-red-950/50 border border-red-900/30 mb-2" />}
          <div className="h-3.5 w-3/4 rounded bg-slate-700 mb-2" />
          <div className="h-2.5 w-1/3 rounded bg-slate-700/70" />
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
        className={`inline-flex items-center gap-1.5 text-xs px-2 py-1 rounded font-semibold transition-colors cursor-pointer ${cfg.containerCls} ${cfg.textCls}`}
        title="Why flagged? Click for details"
      >
        <span>{cfg.icon}</span>
        <span className="max-w-[140px] truncate">{fmtCategory(article.impact_category)}</span>
      </button>

      {open && (
        <div className="absolute z-50 left-0 top-full mt-1.5 w-72 rounded-lg border border-slate-600 bg-slate-900 shadow-xl text-xs p-3 space-y-2">
          <div className="absolute -top-1.5 left-3 w-3 h-3 bg-slate-900 border-l border-t border-slate-600 rotate-45" />
          <div className="flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full flex-shrink-0 ${cfg.dotCls}`} />
            <span className={`font-semibold text-[11px] ${cfg.textCls}`}>
              {article.impact_level === "high" ? "High Impact" : "Medium Impact"}
              {article.impact_category && ` · ${fmtCategory(article.impact_category)}`}
            </span>
          </div>
          {article.impact_reason && (
            <p className="text-slate-300 leading-relaxed">{article.impact_reason}</p>
          )}
          {article.expected_price_move && (
            <div className="flex items-center gap-1.5 text-slate-400">
              <span className="text-slate-500">Expected move:</span>
              <span className="font-mono text-slate-200">{article.expected_price_move}</span>
            </div>
          )}
          {article.affected_preferred_tickers.length > 0 && (
            <div>
              <p className="text-slate-500 mb-1">Affected tickers:</p>
              <div className="flex flex-wrap gap-1">
                {article.affected_preferred_tickers.map((t) => (
                  <Link
                    key={t}
                    href={`/security/${t}`}
                    onClick={() => setOpen(false)}
                    className="text-[10px] px-1.5 py-0.5 rounded bg-violet-900/60 text-violet-300 border border-violet-700/40 hover:bg-violet-800/60 transition-colors font-medium"
                  >
                    {t}
                  </Link>
                ))}
              </div>
            </div>
          )}
          <button onClick={() => setOpen(false)} className="text-[9px] text-slate-600 hover:text-slate-400 pt-0.5">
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
  const borderCls = cfg ? cfg.rowBgCls : "border-slate-800 bg-slate-800/40 hover:bg-slate-800/60";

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
        className="block text-sm font-medium text-slate-100 hover:text-sky-300 leading-snug"
      >
        {article.headline}
      </a>
      {/* Affected tickers */}
      {article.affected_preferred_tickers.length > 0 && (
        <div className="flex flex-wrap items-center gap-1 mt-1">
          <span className="text-[9px] text-slate-600 uppercase tracking-wide">Affected:</span>
          {article.affected_preferred_tickers.map((t) => (
            <Link
              key={t}
              href={`/security/${t}`}
              className="inline-flex items-center text-[10px] px-1.5 py-0.5 rounded font-medium bg-violet-900/40 text-violet-300 border border-violet-600/60 hover:bg-violet-800/50 transition-colors"
            >
              {t}
            </Link>
          ))}
        </div>
      )}
      <div className="mt-1.5 flex items-center gap-2 text-xs text-slate-500">
        <span>{article.source_name ?? "Unknown source"}</span>
        <span className="text-slate-600">·</span>
        <span title={article.published_at ?? undefined}>{timeAgo(article.published_at)}</span>
        <a
          href={article.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="ml-auto text-sky-400 hover:text-sky-300"
        >
          Read →
        </a>
      </div>
    </article>
  );
}

function NewsSection({ sec }: { sec: SecurityDetail }) {
  const [allArticles, setAllArticles] = useState<NewsItem[]>([]);
  const [mmTotal, setMmTotal] = useState(0);
  const [marketMoving, setMarketMoving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    const sym = encodeURIComponent(sec.symbol);
    const url = marketMoving
      ? `/api/news/market-moving?symbol=${sym}&limit=5`
      : `/api/news?symbol=${sym}&limit=5`;

    apiGet<NewsPreviewResponse>(url)
      .then((d) => {
        setAllArticles(d.data);
        if (marketMoving) setMmTotal(d.total ?? 0);
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol, marketMoving]);

  // Fetch mm count separately once so we can show the badge on the toggle
  const [mmCount, setMmCount] = useState<number | null>(null);
  useEffect(() => {
    apiGet<NewsPreviewResponse>(`/api/news/market-moving?symbol=${encodeURIComponent(sec.symbol)}&limit=1`)
      .then((d) => setMmCount(d.total ?? 0))
      .catch(() => setMmCount(null));
  }, [sec.symbol]);

  const displayArticles = allArticles;

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 h-full flex flex-col">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-300">News</h2>
          <p className="text-xs text-slate-500 mt-0.5">Latest issuer and parent-company coverage</p>
        </div>
        <div className="flex items-center gap-2">
          {/* Market-Moving toggle */}
          <button
            onClick={() => setMarketMoving((v) => !v)}
            title={marketMoving ? "Show all news" : "Show market-moving news only"}
            className={`inline-flex items-center gap-1.5 px-2.5 py-1 text-xs rounded-lg border font-medium transition-all ${
              marketMoving
                ? "bg-red-900/50 border-red-700/60 text-red-300 shadow-sm shadow-red-900/30"
                : "bg-slate-800 border-slate-600 text-slate-400 hover:border-slate-400 hover:text-slate-200"
            }`}
          >
            <span className={`leading-none ${marketMoving ? "animate-pulse" : ""}`}>🔥</span>
            <span>Market-Moving</span>
            {mmCount != null && mmCount > 0 && !marketMoving && (
              <span className="ml-0.5 px-1 py-px text-[9px] rounded-full bg-red-900/60 text-red-300 border border-red-700/40 font-semibold">
                {mmCount}
              </span>
            )}
            {marketMoving && (
              <span className="ml-0.5 w-1.5 h-1.5 rounded-full bg-red-400" />
            )}
          </button>
          <Link
            href={`/news?symbol=${encodeURIComponent(sec.symbol)}${marketMoving ? "&market_moving=true" : ""}`}
            className="text-xs text-blue-400 hover:text-blue-300 hover:underline whitespace-nowrap"
          >
            View All →
          </Link>
        </div>
      </div>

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
      {error && !loading && <p className="text-sm text-red-400">Failed to load news: {error}</p>}
      {!loading && !error && displayArticles.length === 0 && (
        <p className="text-sm text-slate-500">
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
    </section>
  );
}

function SecFilingsSection({ sec }: { sec: SecurityDetail }) {
  const [filings, setFilings] = useState<FilingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    apiGet<FilingsPreviewResponse>(`/api/edgar/filings?symbol=${encodeURIComponent(sec.symbol)}&limit=5`)
      .then((d) => setFilings(d.filings))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [sec.symbol]);

  return (
    <section className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 h-full">
      <div className="flex items-center justify-between gap-3 mb-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-300">SEC Filings</h2>
          <p className="text-xs text-slate-500 mt-0.5">Recent issuer filings from the SEC feed</p>
        </div>
        <Link
          href={`/sec-filings?symbol=${encodeURIComponent(sec.symbol)}`}
          className="text-xs text-blue-400 hover:text-blue-300 hover:underline whitespace-nowrap"
        >
          View All SEC Filings →
        </Link>
      </div>

      {loading && <PreviewSkeleton />}
      {error && !loading && <p className="text-sm text-red-400">Failed to load filings: {error}</p>}
      {!loading && !error && filings.length === 0 && (
        <p className="text-sm text-slate-500">No recent SEC filings found for this issuer.</p>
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
              : "border-slate-800";
            return (
              <div
                key={filingKey(filing, idx)}
                className={`rounded-lg border bg-slate-800/40 px-4 py-3 ${rowBorder}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="rounded border border-blue-700 bg-blue-900/40 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-300">
                        {filing.filing_type ?? "Filing"}
                      </span>
                      <span className="text-xs text-slate-500">{fmtDate(filing.filed_at)}</span>
                      {hasBadge && (
                        <span
                          className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${
                            isHigh
                              ? "bg-red-900/60 border border-red-600 text-red-300"
                              : "bg-amber-900/60 border border-amber-600 text-amber-300"
                          }`}
                          title={filing.impact_reason ?? undefined}
                        >
                          {isHigh ? "🔴" : "🟡"}
                          {filing.impact_category
                            ? filing.impact_category.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase())
                            : filing.impact_level}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-sm text-slate-100">
                      {filing.description ?? "SEC filing"}
                    </p>
                    {hasBadge && filing.impact_reason && (
                      <p className="mt-1 text-xs text-slate-400 leading-relaxed">
                        {filing.impact_reason}
                      </p>
                    )}
                    {hasBadge && filing.affected_preferred_tickers && filing.affected_preferred_tickers.length > 0 && (
                      <div className="flex flex-wrap gap-1 mt-1.5">
                        {filing.affected_preferred_tickers.map((ticker) => (
                          <Link
                            key={ticker}
                            href={`/security/${ticker}`}
                            className="rounded border border-sky-700 bg-sky-900/30 px-1.5 py-0.5 text-sky-300 hover:text-sky-200 font-mono text-[10px]"
                          >
                            {ticker}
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
                      className="shrink-0 text-xs text-sky-400 hover:text-sky-300"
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
    </section>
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
        isReply ? "border-slate-800 bg-slate-800/40" : "border-slate-700 bg-slate-900"
      } px-4 py-4`}
    >
      <div className="flex flex-col gap-2 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap text-xs text-slate-500">
            <span className="font-semibold text-slate-200">{comment.user_display_name}</span>
            <span>•</span>
            <span title={new Date(comment.created_at).toLocaleString()}>{timeAgo(comment.created_at)}</span>
            {comment.updated_at !== comment.created_at && (
              <>
                <span>•</span>
                <span className="text-slate-600">edited</span>
              </>
            )}
          </div>
          <p className="mt-2 whitespace-pre-wrap break-words text-sm leading-6 text-slate-100">
            {comment.body}
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0 text-xs">
          <button
            type="button"
            onClick={() => void onVote(comment.id, 1)}
            disabled={!canInteract || votingCommentId === comment.id}
            className="rounded border border-slate-700 px-2 py-1 text-slate-300 hover:border-emerald-500 hover:text-emerald-300 disabled:cursor-not-allowed disabled:opacity-50"
            title={canInteract ? "Upvote" : "Log in to vote"}
          >
            ▲ {comment.upvotes}
          </button>
          <button
            type="button"
            onClick={() => void onVote(comment.id, -1)}
            disabled={!canInteract || votingCommentId === comment.id}
            className="rounded border border-slate-700 px-2 py-1 text-slate-300 hover:border-red-500 hover:text-red-300 disabled:cursor-not-allowed disabled:opacity-50"
            title={canInteract ? "Downvote" : "Log in to vote"}
          >
            ▼ {comment.downvotes}
          </button>
          {!isReply && (
            <button
              type="button"
              onClick={() => onOpenReply(isReplyOpen ? null : comment.id)}
              disabled={!canInteract}
              className="rounded border border-slate-700 px-2 py-1 text-slate-300 hover:border-blue-500 hover:text-blue-300 disabled:cursor-not-allowed disabled:opacity-50"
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
              className="rounded border border-slate-700 px-2 py-1 text-slate-300 hover:border-red-500 hover:text-red-300 disabled:cursor-not-allowed disabled:opacity-50"
              title="Delete comment"
            >
              {deletingCommentId === comment.id ? "Deleting..." : "Delete"}
            </button>
          )}
        </div>
      </div>

      {isReplyOpen && (
        <div className="mt-3 rounded-lg border border-slate-800 bg-slate-950/70 p-3">
          <textarea
            value={replyDraft}
            onChange={(e) => onReplyDraftChange(comment.id, e.target.value)}
            maxLength={2000}
            rows={3}
            placeholder="Write a reply..."
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 outline-none placeholder:text-slate-500 focus:border-blue-500"
          />
          <div className="mt-2 flex items-center justify-between gap-3">
            <span className="text-xs text-slate-500">{replyDraft.trim().length}/2000</span>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => onOpenReply(null)}
                className="rounded border border-slate-700 px-3 py-1.5 text-xs text-slate-300 hover:border-slate-500 hover:text-slate-100"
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
        <div className="mt-4 space-y-3 border-l border-slate-700 pl-4">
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
    <section className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <div className="flex flex-col gap-4 border-b border-slate-800 pb-4 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h2 className="text-sm font-semibold text-slate-300">Comments</h2>
          <p className="mt-1 text-xs text-slate-500">
            Threaded discussion for {sec.symbol}. Top-level comments can have one reply layer.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-500">Sort:</span>
          <button
            type="button"
            onClick={() => setSort("newest")}
            className={`rounded px-3 py-1.5 text-xs font-medium ${
              sort === "newest"
                ? "bg-blue-600 text-white"
                : "border border-slate-700 text-slate-300 hover:border-slate-500"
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
                : "border border-slate-700 text-slate-300 hover:border-slate-500"
            }`}
          >
            Top Voted
          </button>
        </div>
      </div>

      <div className="mt-4 rounded-lg border border-slate-800 bg-slate-950/60 p-4">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-800 bg-slate-900 px-4 py-3 text-sm">
          {status === "loading" ? (
            <span className="text-slate-400">Checking your session...</span>
          ) : canInteract ? (
            <span className="text-slate-300">
              Posting as <span className="font-semibold text-slate-100">{userLabel}</span>
            </span>
          ) : (
            <span className="text-slate-400">
              Read-only mode.{" "}
              <Link
                href={`/login?callbackUrl=${authLinksTarget}`}
                className="text-blue-400 hover:text-blue-300 hover:underline"
              >
                Log in
              </Link>{" "}
              or{" "}
              <Link
                href={`/register?callbackUrl=${authLinksTarget}`}
                className="text-blue-400 hover:text-blue-300 hover:underline"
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
            className="w-full rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-slate-100 outline-none placeholder:text-slate-500 focus:border-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
          />
          <div className="mt-2 flex items-center justify-between gap-3">
            <span className="text-xs text-slate-500">{draft.trim().length}/2000</span>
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

      <div className="mt-5 flex items-center justify-between gap-3 text-xs text-slate-500">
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
            <div className="h-28 rounded-xl bg-slate-800" />
            <div className="h-24 rounded-xl bg-slate-800" />
          </div>
        )}

        {!loading && comments.length === 0 && !error && (
          <p className="rounded-lg border border-slate-800 bg-slate-950/50 px-4 py-5 text-sm text-slate-500">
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
            className="rounded border border-slate-700 px-4 py-2 text-sm text-slate-300 hover:border-slate-500 hover:text-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {loadingMore ? "Loading..." : "Load more comments..."}
          </button>
        </div>
      )}
    </section>
  );
}

// Main Page
// ---------------------------------------------------------------------------

export default function SecurityDetailPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = params?.symbol ?? "";

  const [data, setData] = useState<SecurityDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    apiGet<SecurityDetail>(`/api/securities/${encodeURIComponent(symbol)}`)
      .then((d) => setData(d))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [symbol]);

  return (
    <main className="mx-auto max-w-7xl px-4 py-6">
      {/* Loading */}
      {loading && (
        <div className="animate-pulse space-y-4">
          <div className="h-32 rounded-xl bg-slate-800" />
          <div className="h-20 rounded-xl bg-slate-800" />
        </div>
      )}

      {/* Error */}
      {!loading && error && (
        <div className="rounded-xl border border-red-700 bg-red-950/40 px-6 py-5">
          <p className="text-red-400 font-semibold">Failed to load security</p>
          <p className="text-sm text-red-300 mt-1">{error}</p>
          <button
            onClick={() => {
              setLoading(true);
              setError(null);
              apiGet<SecurityDetail>(`/api/securities/${encodeURIComponent(symbol)}`)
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
        <>
          {/* Step 29.1: Hero */}
          <HeroSection sec={data} />

          {/* Step 29.2: Price Chart */}
          <PriceChart symbol={data.symbol} />

          {/* Step 29.3: Key Stats + Yield Breakdown */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
            <KeyStatsCard sec={data} />
            <YieldBreakdownCard sec={data} />
          </div>

          {/* Step 29.4: Dividends */}
          <DividendSection sec={data} />

          {/* Placeholders for future steps */}
          {/* Step 29.5: Floating Rate (only for floaters) */}
          {(data.rate_type === "Fix-Float" || data.rate_type === "Float" || data.rate_type === "Floating" || data.benchmark_type != null) && (
            <FloatingRateSection sec={data} />
          )}
          {/* Step 29.6: Credit Ratings */}
          <CreditRatingsCard sec={data} />
          {/* Step 29.8: ETF Exposure */}
          <EtfExposureTable sec={data} />
          {/* Step 29.9: Related Securities */}
          <RelatedSecuritiesSection sec={data} />
          {/* Step 29.10: News + SEC Filings */}
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6 mb-6">
            <NewsSection sec={data} />
            <SecFilingsSection sec={data} />
          </div>
          {/* Step 29.13: Comments */}
          <CommentsSection sec={data} />
        </>
      )}
    </main>
  );
}
