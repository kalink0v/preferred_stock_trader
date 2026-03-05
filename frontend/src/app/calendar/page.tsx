"use client";

import { useState, useEffect, useMemo } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/apiClient";

const TABS = [
  { id: "dividends" as const, label: "Dividend Calendar" },
  { id: "earnings" as const, label: "Earnings Calendar" },
];

// ---------------------------------------------------------------------------
// Types — Dividend Calendar
// ---------------------------------------------------------------------------

type CalendarDividendEvent = {
  symbol: string;
  amount: number | null;
  cy: number | null;
  frequency: string | null;
  payment_date: string | null;
};

type CalendarDividendsResponse = {
  year: number;
  month: number;
  events: Record<string, CalendarDividendEvent[]>;
};

// ---------------------------------------------------------------------------
// Types — Earnings Calendar
// ---------------------------------------------------------------------------

type CalendarEarningsEvent = {
  common_stock_symbol: string;
  company_name: string | null;
  sector: string | null;
  gics_industry: string | null;
  next_eps_estimated: number | null;
  last_eps: number | null;
  eps_surprise: number | null;
  preferred_count: number;
  preferred_symbols: string[];
};

type CalendarEarningsResponse = {
  year: number;
  month: number;
  events: Record<string, CalendarEarningsEvent[]>;
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatDateLabel(dateStr: string): string {
  const d = new Date(dateStr + "T12:00:00");
  return d.toLocaleDateString("en-US", { weekday: "long", month: "long", day: "numeric" });
}

function formatAmount(amount: number | null): string {
  if (amount == null) return "—";
  return `$${amount.toFixed(4)}`;
}

function formatCy(cy: number | null): string {
  if (cy == null) return "—";
  return `${cy.toFixed(2)}%`;
}

function formatPayDate(dateStr: string | null): string {
  if (!dateStr) return "—";
  const d = new Date(dateStr + "T12:00:00");
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function formatEps(eps: number | null): string {
  if (eps == null) return "—";
  return `$${eps.toFixed(2)}`;
}

function formatSurprise(s: number | null): { text: string; cls: string } {
  if (s == null) return { text: "—", cls: "text-slate-600" };
  const text = `${s > 0 ? "+" : ""}${s.toFixed(1)}%`;
  const cls = s > 0 ? "text-emerald-400" : s < 0 ? "text-red-400" : "text-slate-400";
  return { text, cls };
}

// Compute days away from today for a date string
function daysFromToday(dateStr: string, todayStr: string): number {
  return Math.round(
    (new Date(dateStr + "T12:00:00").getTime() - new Date(todayStr + "T12:00:00").getTime()) /
      86_400_000
  );
}

// Shared color-tier logic (used by both dividend and earnings accordions)
type DayTier = "today" | "tomorrow" | "soon" | "past" | "future";

function getDayTier(dateStr: string, todayStr: string, tomorrowStr: string): DayTier {
  if (dateStr === todayStr) return "today";
  if (dateStr === tomorrowStr) return "tomorrow";
  if (dateStr < todayStr) return "past";
  const days = daysFromToday(dateStr, todayStr);
  if (days >= 2 && days <= 5) return "soon";
  return "future";
}

const TIER_HEADER_BG: Record<DayTier, string> = {
  today:    "bg-amber-500/15 hover:bg-amber-500/20 border-l-4 border-amber-500/70",
  tomorrow: "bg-amber-500/8 hover:bg-amber-500/12 border-l-4 border-amber-400/50",
  soon:     "bg-amber-400/5 hover:bg-amber-400/8 border-l-4 border-amber-400/30",
  past:     "bg-slate-800/40 hover:bg-slate-800/60 border-l-4 border-slate-700/40 opacity-70",
  future:   "bg-slate-800/60 hover:bg-slate-800/80 border-l-4 border-sky-700/40",
};

const TIER_DATE_COLOR: Record<DayTier, string> = {
  today:    "text-amber-300",
  tomorrow: "text-amber-200/80",
  soon:     "text-amber-100/60",
  past:     "text-slate-500",
  future:   "text-slate-200",
};

// ---------------------------------------------------------------------------
// Dividend day accordion
// ---------------------------------------------------------------------------

function DividendDaySection({
  dateStr,
  events,
  defaultOpen,
  todayStr,
  tomorrowStr,
}: {
  dateStr: string;
  events: CalendarDividendEvent[];
  defaultOpen: boolean;
  todayStr: string;
  tomorrowStr: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const tier = getDayTier(dateStr, todayStr, tomorrowStr);
  const days = daysFromToday(dateStr, todayStr);

  return (
    <div className="rounded-lg overflow-hidden border border-slate-700/60">
      <button
        onClick={() => setOpen((o) => !o)}
        className={`w-full flex items-center justify-between px-4 py-2.5 text-left transition-colors ${TIER_HEADER_BG[tier]}`}
      >
        <div className="flex items-center gap-3">
          <span className={`font-semibold text-sm ${TIER_DATE_COLOR[tier]}`}>
            {formatDateLabel(dateStr)}
          </span>
          {tier === "today" && (
            <span className="text-[10px] font-bold uppercase tracking-widest text-amber-400 bg-amber-400/15 px-1.5 py-0.5 rounded">
              Today
            </span>
          )}
          {tier === "tomorrow" && (
            <span className="text-[10px] font-bold uppercase tracking-widest text-amber-300/80 bg-amber-400/10 px-1.5 py-0.5 rounded">
              Tomorrow
            </span>
          )}
          {tier === "soon" && (
            <span className="text-[10px] font-medium text-amber-400/70 bg-amber-400/8 px-1.5 py-0.5 rounded">
              In {days} days
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-slate-500">{events.length} securities</span>
          <span className={`text-slate-400 text-sm transition-transform duration-200 ${open ? "rotate-180" : ""}`}>▾</span>
        </div>
      </button>

      {open && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-700/60 bg-slate-800/80 text-xs text-slate-500 uppercase tracking-wide">
                <th className="px-4 py-1.5 text-left font-medium">Symbol</th>
                <th className="px-4 py-1.5 text-right font-medium">Amount</th>
                <th className="px-4 py-1.5 text-right font-medium">CY</th>
                <th className="px-4 py-1.5 text-left font-medium">Pay Date</th>
                <th className="px-4 py-1.5 text-left font-medium">Frequency</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-700/40">
              {events.map((ev) => (
                <tr
                  key={ev.symbol}
                  className={`transition-colors hover:bg-slate-700/30 ${tier === "past" ? "opacity-70" : ""}`}
                >
                  <td className="px-4 py-1.5">
                    <Link href={`/security/${ev.symbol}`} className="font-medium text-sky-400 hover:text-sky-300 transition-colors">
                      {ev.symbol}
                    </Link>
                  </td>
                  <td className="px-4 py-1.5 text-right text-slate-300 tabular-nums">{formatAmount(ev.amount)}</td>
                  <td className="px-4 py-1.5 text-right text-emerald-400 tabular-nums font-medium">{formatCy(ev.cy)}</td>
                  <td className="px-4 py-1.5 text-slate-400 text-xs tabular-nums">{formatPayDate(ev.payment_date)}</td>
                  <td className="px-4 py-1.5 text-slate-500 text-xs">{ev.frequency ?? "—"}</td>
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
// Earnings day accordion
// ---------------------------------------------------------------------------

function EarningsDaySection({
  dateStr,
  events,
  defaultOpen,
  todayStr,
  tomorrowStr,
}: {
  dateStr: string;
  events: CalendarEarningsEvent[];
  defaultOpen: boolean;
  todayStr: string;
  tomorrowStr: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const tier = getDayTier(dateStr, todayStr, tomorrowStr);
  const days = daysFromToday(dateStr, todayStr);
  const totalIssuers = events.length;

  return (
    <div className="rounded-lg overflow-hidden border border-slate-700/60">
      <button
        onClick={() => setOpen((o) => !o)}
        className={`w-full flex items-center justify-between px-4 py-2.5 text-left transition-colors ${TIER_HEADER_BG[tier]}`}
      >
        <div className="flex items-center gap-3">
          <span className={`font-semibold text-sm ${TIER_DATE_COLOR[tier]}`}>
            {formatDateLabel(dateStr)}
          </span>
          {tier === "today" && (
            <span className="text-[10px] font-bold uppercase tracking-widest text-amber-400 bg-amber-400/15 px-1.5 py-0.5 rounded">
              Today
            </span>
          )}
          {tier === "tomorrow" && (
            <span className="text-[10px] font-bold uppercase tracking-widest text-amber-300/80 bg-amber-400/10 px-1.5 py-0.5 rounded">
              Tomorrow
            </span>
          )}
          {tier === "soon" && (
            <span className="text-[10px] font-medium text-amber-400/70 bg-amber-400/8 px-1.5 py-0.5 rounded">
              In {days} days
            </span>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-slate-500">
            {totalIssuers} {totalIssuers === 1 ? "issuer" : "issuers"}
          </span>
          <span className={`text-slate-400 text-sm transition-transform duration-200 ${open ? "rotate-180" : ""}`}>▾</span>
        </div>
      </button>

      {open && (
        <div className="divide-y divide-slate-700/40">
          {events.map((ev) => {
            const surprise = formatSurprise(ev.eps_surprise);
            return (
              <div
                key={ev.common_stock_symbol}
                className={`px-4 py-3 hover:bg-slate-700/20 transition-colors ${tier === "past" ? "opacity-70" : ""}`}
              >
                {/* Row 1: ticker + company name + sector badge */}
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="text-sm font-bold text-slate-100 min-w-[3.5rem]">
                    {ev.common_stock_symbol}
                  </span>
                  {ev.company_name && (
                    <span className="text-xs text-slate-300 font-medium">
                      {ev.company_name}
                    </span>
                  )}
                  {ev.sector && (
                    <span className="ml-auto text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded bg-sky-900/40 text-sky-300 border border-sky-700/40 whitespace-nowrap">
                      {ev.sector}
                    </span>
                  )}
                </div>

                {/* Row 2: GICS industry + preferred count */}
                {(ev.gics_industry || ev.preferred_count > 0) && (
                  <div className="flex items-center gap-3 mt-0.5">
                    {ev.gics_industry && (
                      <span className="text-[11px] text-slate-500">{ev.gics_industry}</span>
                    )}
                    <span className="text-[11px] text-slate-600">
                      {ev.preferred_count} preferred {ev.preferred_count === 1 ? "issue" : "issues"}
                    </span>
                  </div>
                )}

                {/* Row 3: EPS metrics */}
                <div className="flex flex-wrap items-center gap-x-4 gap-y-1 mt-2 text-xs">
                  <div className="flex items-center gap-1.5">
                    <span className="text-slate-500">EPS Est.</span>
                    <span className={`font-medium tabular-nums ${ev.next_eps_estimated != null ? "text-sky-300" : "text-slate-600"}`}>
                      {formatEps(ev.next_eps_estimated)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-slate-500">Last EPS</span>
                    <span className={`font-medium tabular-nums ${ev.last_eps != null ? "text-slate-300" : "text-slate-600"}`}>
                      {formatEps(ev.last_eps)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-slate-500">Surprise</span>
                    <span className={`font-medium tabular-nums ${surprise.cls}`}>
                      {surprise.text}
                    </span>
                  </div>
                </div>

                {/* Row 4: preferred symbol badges */}
                {ev.preferred_symbols.length > 0 && (
                  <div className="flex flex-wrap gap-1 mt-2">
                    {ev.preferred_symbols.map((sym) => (
                      <Link
                        key={sym}
                        href={`/security/${sym}`}
                        className="text-[10px] font-medium px-1.5 py-0.5 rounded bg-violet-900/40 text-violet-300 border border-violet-700/40 hover:bg-violet-800/50 hover:text-violet-200 transition-colors"
                      >
                        {sym}
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Month navigation helper
// ---------------------------------------------------------------------------

function stepMonth(year: number, month: number, delta: -1 | 1): { year: number; month: number } {
  let m = month + delta;
  let y = year;
  if (m < 1) { m = 12; y -= 1; }
  if (m > 12) { m = 1; y += 1; }
  return { year: y, month: m };
}

function monthLabel(year: number, month: number): string {
  return new Date(year, month - 1, 1).toLocaleDateString("en-US", { month: "long", year: "numeric" });
}

function shortMonthLabel(year: number, month: number): string {
  return new Date(year, month - 1, 1).toLocaleDateString("en-US", { month: "short", year: "numeric" });
}

// ---------------------------------------------------------------------------
// Month navigation bar
// ---------------------------------------------------------------------------

function MonthNav({
  year,
  month,
  totalEvents,
  eventLabel,
  loading,
  onChange,
}: {
  year: number;
  month: number;
  totalEvents: number;
  eventLabel: string;
  loading: boolean;
  onChange: (y: number, m: number) => void;
}) {
  const now = new Date();
  const currentYear = now.getFullYear();
  const currentMonth = now.getMonth() + 1;

  const prev = stepMonth(year, month, -1);
  const next = stepMonth(year, month, 1);

  const canGoPrev = year > currentYear - 2;
  const canGoNext =
    year < currentYear + 1 ||
    (year === currentYear + 1 && month <= 6);

  return (
    <div className="flex items-center justify-between mb-5">
      <button
        onClick={() => canGoPrev && onChange(prev.year, prev.month)}
        disabled={!canGoPrev || loading}
        aria-label="Previous month"
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors disabled:opacity-30 disabled:cursor-not-allowed bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-slate-100 border border-slate-700"
      >
        ◄ {shortMonthLabel(prev.year, prev.month)}
      </button>

      <div className="flex flex-col items-center">
        <span className="text-base font-semibold text-slate-200">{monthLabel(year, month)}</span>
        {!loading && totalEvents > 0 && (
          <span className="text-[11px] text-slate-500 mt-0.5">{totalEvents} {eventLabel}</span>
        )}
      </div>

      <button
        onClick={() => canGoNext && onChange(next.year, next.month)}
        disabled={!canGoNext || loading}
        aria-label="Next month"
        className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-sm font-medium transition-colors disabled:opacity-30 disabled:cursor-not-allowed bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-slate-100 border border-slate-700"
      >
        {shortMonthLabel(next.year, next.month)} ►
      </button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page component
// ---------------------------------------------------------------------------

export default function CalendarPage() {
  const [activeTab, setActiveTab] = useState<"dividends" | "earnings">("dividends");

  const today = useMemo(() => {
    const d = new Date();
    return { year: d.getFullYear(), month: d.getMonth() + 1 };
  }, []);

  // Shared year/month state — both tabs navigate in sync
  const [year, setYear] = useState(today.year);
  const [month, setMonth] = useState(today.month);

  // ── Dividends state ──
  const [dividendsData, setDividendsData] = useState<CalendarDividendsResponse | null>(null);
  const [dividendsLoading, setDividendsLoading] = useState(false);
  const [dividendsError, setDividendsError] = useState(false);

  useEffect(() => {
    if (activeTab !== "dividends") return;
    setDividendsLoading(true);
    setDividendsError(false);
    apiGet<CalendarDividendsResponse>(`/api/calendar/dividends?year=${year}&month=${month}`)
      .then((data) => { setDividendsData(data); setDividendsError(false); })
      .catch(() => setDividendsError(true))
      .finally(() => setDividendsLoading(false));
  }, [activeTab, year, month]);

  // ── Earnings state ──
  const [earningsData, setEarningsData] = useState<CalendarEarningsResponse | null>(null);
  const [earningsLoading, setEarningsLoading] = useState(false);
  const [earningsError, setEarningsError] = useState(false);

  useEffect(() => {
    if (activeTab !== "earnings") return;
    setEarningsLoading(true);
    setEarningsError(false);
    apiGet<CalendarEarningsResponse>(`/api/calendar/earnings/month?year=${year}&month=${month}`)
      .then((data) => { setEarningsData(data); setEarningsError(false); })
      .catch(() => setEarningsError(true))
      .finally(() => setEarningsLoading(false));
  }, [activeTab, year, month]);

  // ── Sorted date lists ──
  const sortedDividendDates = useMemo(() => {
    if (!dividendsData?.events) return [];
    return Object.keys(dividendsData.events).sort();
  }, [dividendsData]);

  const sortedEarningsDates = useMemo(() => {
    if (!earningsData?.events) return [];
    return Object.keys(earningsData.events).sort();
  }, [earningsData]);

  const todayStr = useMemo(() => new Date().toISOString().slice(0, 10), []);
  const tomorrowStr = useMemo(() => {
    const d = new Date();
    d.setDate(d.getDate() + 1);
    return d.toISOString().slice(0, 10);
  }, []);

  const totalDividendEvents = useMemo(() => {
    if (!dividendsData?.events) return 0;
    return Object.values(dividendsData.events).reduce((s, arr) => s + arr.length, 0);
  }, [dividendsData]);

  const totalEarningsDates = useMemo(() => {
    if (!earningsData?.events) return 0;
    return Object.keys(earningsData.events).length;
  }, [earningsData]);

  const isLoading = activeTab === "dividends" ? dividendsLoading : earningsLoading;

  return (
    <main className="min-h-screen px-4 py-6 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-4xl">
        <h1 className="text-2xl font-bold text-slate-100 tracking-tight sm:text-3xl">
          Calendar
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Upcoming dividend ex-dates and parent company earnings.
        </p>

        {/* Tabs */}
        <div className="mt-6 border-b border-slate-700">
          <nav className="flex gap-1" aria-label="Calendar tabs">
            {TABS.map((tab) => (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`px-4 py-3 text-sm font-medium transition-colors border-b-2 -mb-px ${
                  activeTab === tab.id
                    ? "text-sky-400 border-sky-400 bg-slate-800/80"
                    : "text-slate-400 border-transparent hover:text-slate-300 hover:bg-slate-800/40"
                }`}
                aria-current={activeTab === tab.id ? "page" : undefined}
              >
                {tab.label}
              </button>
            ))}
          </nav>
        </div>

        {/* ── Dividend Calendar tab ── */}
        {activeTab === "dividends" && (
          <div className="mt-6">
            <MonthNav
              year={year}
              month={month}
              totalEvents={totalDividendEvents}
              eventLabel="ex-dividend events"
              loading={dividendsLoading}
              onChange={(y, m) => { setYear(y); setMonth(m); }}
            />

            {dividendsLoading && (
              <div className="flex justify-center py-20">
                <div className="h-8 w-8 animate-spin rounded-full border-2 border-sky-500 border-t-transparent" />
              </div>
            )}
            {dividendsError && (
              <div className="rounded-lg bg-red-900/20 border border-red-800/50 px-4 py-3 text-sm text-red-300">
                Failed to load dividend calendar.
              </div>
            )}
            {!dividendsLoading && !dividendsError && sortedDividendDates.length === 0 && dividendsData && (
              <div className="py-16 text-center text-slate-500 text-sm">
                No ex-dividend dates in this month.
              </div>
            )}
            {!dividendsLoading && !dividendsError && sortedDividendDates.length > 0 && (
              <div className="space-y-2">
                {sortedDividendDates.map((dateStr) => (
                  <DividendDaySection
                    key={dateStr}
                    dateStr={dateStr}
                    events={dividendsData!.events[dateStr]}
                    defaultOpen={dateStr === todayStr || dateStr === tomorrowStr}
                    todayStr={todayStr}
                    tomorrowStr={tomorrowStr}
                  />
                ))}
              </div>
            )}
          </div>
        )}

        {/* ── Earnings Calendar tab ── */}
        {activeTab === "earnings" && (
          <div className="mt-6">
            <MonthNav
              year={year}
              month={month}
              totalEvents={totalEarningsDates}
              eventLabel="reporting days"
              loading={earningsLoading}
              onChange={(y, m) => { setYear(y); setMonth(m); }}
            />

            {earningsLoading && (
              <div className="flex justify-center py-20">
                <div className="h-8 w-8 animate-spin rounded-full border-2 border-sky-500 border-t-transparent" />
              </div>
            )}
            {earningsError && (
              <div className="rounded-lg bg-red-900/20 border border-red-800/50 px-4 py-3 text-sm text-red-300">
                Failed to load earnings calendar.
              </div>
            )}
            {!earningsLoading && !earningsError && sortedEarningsDates.length === 0 && earningsData && (
              <div className="py-16 text-center text-slate-500 text-sm">
                No earnings report dates in this month.
              </div>
            )}
            {!earningsLoading && !earningsError && sortedEarningsDates.length > 0 && (
              <div className="space-y-2">
                {sortedEarningsDates.map((dateStr) => (
                  <EarningsDaySection
                    key={dateStr}
                    dateStr={dateStr}
                    events={earningsData!.events[dateStr]}
                    defaultOpen={dateStr === todayStr || dateStr === tomorrowStr}
                    todayStr={todayStr}
                    tomorrowStr={tomorrowStr}
                  />
                ))}
              </div>
            )}
          </div>
        )}

        <p className="mt-8 text-xs text-slate-500">
          <Link href="/" className="text-sky-400 hover:text-sky-300 transition-colors">
            ← Back to Home
          </Link>
        </p>
      </div>
    </main>
  );
}
