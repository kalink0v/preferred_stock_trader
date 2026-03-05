"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Link from "next/link";
import { apiGet } from "@/lib/apiClient";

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
// Placeholder section card — used for sections not yet built
// ---------------------------------------------------------------------------

function PlaceholderSection({ title }: { title: string }) {
  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <h2 className="text-base font-semibold text-slate-300 mb-2">{title}</h2>
      <p className="text-sm text-slate-500">Coming in a future step.</p>
    </div>
  );
}

// ---------------------------------------------------------------------------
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
          <PlaceholderSection title="Credit Ratings" />
          <PlaceholderSection title="Technical Indicators" />
          <PlaceholderSection title="ETF Exposure" />
          <PlaceholderSection title="Related Securities" />
          <PlaceholderSection title="Actions" />
        </>
      )}
    </main>
  );
}
