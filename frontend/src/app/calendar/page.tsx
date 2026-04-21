"use client";

import {
  Badge,
  Button,
  Card,
  PageHeader,
  PageShell,
  Table,
} from "@/components/ui";
import { Suspense, useState, useEffect, useMemo, useCallback } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiGet } from "@/lib/apiClient";
import {
  ECONOMIC_IMPACT_BADGE_CLASS,
  addDaysToYmd,
  formatDateYmdInEastern,
  formatEconomicChange,
  formatEconomicChangePct,
  formatEconomicValue,
  isPrimaryEconomicCountry,
} from "@/lib/economicCalendar";

const TABS = [
  { id: "dividends" as const, label: "Dividend Calendar" },
  { id: "earnings" as const, label: "Earnings Calendar" },
  { id: "economic" as const, label: "Economic Calendar" },
];

type CalendarTabId = (typeof TABS)[number]["id"];

const CALENDAR_TAB_IDS: ReadonlyArray<CalendarTabId> = TABS.map((t) => t.id);

function parseCalendarTab(value: string | null): CalendarTabId {
  return CALENDAR_TAB_IDS.includes(value as CalendarTabId)
    ? (value as CalendarTabId)
    : "dividends";
}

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
// Types — Economic Calendar
// ---------------------------------------------------------------------------

type EconomicCalendarEvent = {
  time: string | null;
  event: string;
  country: string | null;
  currency: string | null;
  previous: number | null;
  estimate: number | null;
  actual: number | null;
  change: number | null;
  impact: string | null;
  change_percentage: number | null;
};

type CalendarEconomicResponse = {
  year: number;
  month: number;
  events: Record<string, EconomicCalendarEvent[]>;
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
  if (s == null) return { text: "—", cls: "text-[var(--ds-text-muted)]" };
  const text = `${s > 0 ? "+" : ""}${s.toFixed(1)}%`;
  const cls = s > 0 ? "text-[var(--ds-financial-gain)]" : s < 0 ? "text-[var(--ds-financial-loss)]" : "text-[var(--ds-text-muted)]";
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

/** Compact tier styling for grid cells */
const TIER_CELL_BG: Record<DayTier, string> = {
  today:    "bg-amber-500/15 hover:bg-amber-500/25 ring-2 ring-amber-500/60",
  tomorrow: "bg-amber-500/8 hover:bg-amber-500/15 ring-2 ring-amber-400/40",
  soon:     "bg-amber-400/5 hover:bg-amber-400/10",
  past:     "bg-slate-800/40 hover:bg-slate-800/50 opacity-70",
  future:   "bg-slate-800/60 hover:bg-slate-800/80",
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
    <Card className="overflow-hidden">
      <button
        onClick={() => setOpen((o) => !o)}
        className={`flex w-full items-center justify-between px-4 py-2.5 text-left transition-colors ${TIER_HEADER_BG[tier]}`}
      >
        <div className="flex items-center gap-3">
          <span className={`text-sm font-semibold ${TIER_DATE_COLOR[tier]}`}>
            {formatDateLabel(dateStr)}
          </span>
          {tier === "today" && <Badge variant="status" className="text-[10px]">Today</Badge>}
          {tier === "tomorrow" && <Badge variant="status" className="text-[10px]">Tomorrow</Badge>}
          {tier === "soon" && (
            <Badge variant="category" className="text-[10px]">In {days} days</Badge>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-[var(--ds-text-muted)]">{events.length} securities</span>
          <span className={`text-sm transition-transform duration-200 text-[var(--ds-text-muted)] ${open ? "rotate-180" : ""}`}>▾</span>
        </div>
      </button>

      {open && (
        <div className="overflow-x-auto">
        <Table density="compact" hoverable>
          <Table.Table>
            <Table.Head>
              <Table.Row>
                <Table.HeaderCell>Symbol</Table.HeaderCell>
                <Table.HeaderCell className="text-right">Amount</Table.HeaderCell>
                <Table.HeaderCell className="text-right">CY</Table.HeaderCell>
                <Table.HeaderCell>Pay Date</Table.HeaderCell>
                <Table.HeaderCell>Frequency</Table.HeaderCell>
              </Table.Row>
            </Table.Head>
            <Table.Body>
              {events.map((ev) => (
                <Table.Row key={ev.symbol} className={tier === "past" ? "opacity-70" : ""}>
                  <Table.Cell>
                    <Link
                      href={`/security/${ev.symbol}`}
                      className="font-medium text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300 transition-colors"
                    >
                      {ev.symbol}
                    </Link>
                  </Table.Cell>
                  <Table.Cell className="text-right tabular-nums">{formatAmount(ev.amount)}</Table.Cell>
                  <Table.Cell className="text-right tabular-nums font-medium text-[var(--ds-financial-gain)]">
                    {formatCy(ev.cy)}
                  </Table.Cell>
                  <Table.Cell className="text-xs tabular-nums">{formatPayDate(ev.payment_date)}</Table.Cell>
                  <Table.Cell className="text-xs">{ev.frequency ?? "—"}</Table.Cell>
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
    <Card className="overflow-hidden">
      <button
        onClick={() => setOpen((o) => !o)}
        className={`flex w-full items-center justify-between px-4 py-2.5 text-left transition-colors ${TIER_HEADER_BG[tier]}`}
      >
        <div className="flex items-center gap-3">
          <span className={`text-sm font-semibold ${TIER_DATE_COLOR[tier]}`}>
            {formatDateLabel(dateStr)}
          </span>
          {tier === "today" && <Badge variant="status" className="text-[10px]">Today</Badge>}
          {tier === "tomorrow" && <Badge variant="status" className="text-[10px]">Tomorrow</Badge>}
          {tier === "soon" && (
            <Badge variant="category" className="text-[10px]">In {days} days</Badge>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-xs text-[var(--ds-text-muted)]">
            {totalIssuers} {totalIssuers === 1 ? "issuer" : "issuers"}
          </span>
          <span className={`text-sm transition-transform duration-200 text-[var(--ds-text-muted)] ${open ? "rotate-180" : ""}`}>▾</span>
        </div>
      </button>

      {open && (
        <div className="divide-y divide-[var(--ds-border-muted)]">
          {events.map((ev) => {
            const surprise = formatSurprise(ev.eps_surprise);
            return (
              <div
                key={ev.common_stock_symbol}
                className={`px-4 py-3 transition-colors hover:bg-[var(--ds-bg-card-elevated)] ${tier === "past" ? "opacity-70" : ""}`}
              >
                {/* Row 1: ticker + company name + sector badge */}
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <Link
                    href={`/stock/${ev.common_stock_symbol}`}
                    className="min-w-[3.5rem] text-sm font-bold text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
                  >
                    {ev.common_stock_symbol}
                  </Link>
                  {ev.company_name && (
                    <span className="text-xs font-medium text-[var(--ds-text-secondary)]">
                      {ev.company_name}
                    </span>
                  )}
                  {ev.sector && (
                    <Badge variant="category" className="ml-auto whitespace-nowrap text-[10px]">
                      {ev.sector}
                    </Badge>
                  )}
                </div>

                {/* Row 2: GICS industry + preferred count */}
                {(ev.gics_industry || ev.preferred_count > 0) && (
                  <div className="mt-0.5 flex items-center gap-3">
                    {ev.gics_industry && (
                      <span className="text-[11px] text-[var(--ds-text-muted)]">{ev.gics_industry}</span>
                    )}
                    <span className="text-[11px] text-[var(--ds-text-muted)]">
                      {ev.preferred_count} preferred {ev.preferred_count === 1 ? "issue" : "issues"}
                    </span>
                  </div>
                )}

                {/* Row 3: EPS metrics */}
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">EPS Est.</span>
                    <span className={`tabular-nums font-medium ${ev.next_eps_estimated != null ? "text-[var(--ds-text-accent)]" : "text-[var(--ds-text-muted)]"}`}>
                      {formatEps(ev.next_eps_estimated)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">Last EPS</span>
                    <span className={`tabular-nums font-medium ${ev.last_eps != null ? "text-[var(--ds-text-secondary)]" : "text-[var(--ds-text-muted)]"}`}>
                      {formatEps(ev.last_eps)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">Surprise</span>
                    <span className={`tabular-nums font-medium ${surprise.cls}`}>
                      {surprise.text}
                    </span>
                  </div>
                </div>

                {/* Row 4: preferred symbol badges */}
                {ev.preferred_symbols.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {ev.preferred_symbols.map((sym) => (
                      <Link
                        key={sym}
                        href={`/security/${sym}`}
                        className="text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300 transition-colors"
                      >
                        <Badge variant="ticker" className="text-[10px] hover:opacity-80">
                          {sym}
                        </Badge>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Economic day accordion
// ---------------------------------------------------------------------------

function EconomicDaySection({
  dateStr,
  events,
  defaultOpen,
  todayStr,
  tomorrowStr,
}: {
  dateStr: string;
  events: EconomicCalendarEvent[];
  defaultOpen: boolean;
  todayStr: string;
  tomorrowStr: string;
}) {
  const [open, setOpen] = useState(defaultOpen);
  const tier = getDayTier(dateStr, todayStr, tomorrowStr);
  const days = daysFromToday(dateStr, todayStr);

  return (
    <Card className="overflow-hidden">
      <button
        onClick={() => setOpen((o) => !o)}
        className={`flex w-full items-center justify-between px-4 py-2.5 text-left transition-colors ${TIER_HEADER_BG[tier]}`}
      >
        <div className="flex items-center gap-3">
          <span className={`text-base font-semibold ${TIER_DATE_COLOR[tier]}`}>
            {formatDateLabel(dateStr)}
          </span>
          {tier === "today" && <Badge variant="status" className="text-xs">Today</Badge>}
          {tier === "tomorrow" && <Badge variant="status" className="text-xs">Tomorrow</Badge>}
          {tier === "soon" && (
            <Badge variant="category" className="text-xs">In {days} days</Badge>
          )}
        </div>
        <div className="flex items-center gap-3">
          <span className="text-sm text-[var(--ds-text-muted)]">{events.length} events</span>
          <span className={`text-base transition-transform duration-200 text-[var(--ds-text-muted)] ${open ? "rotate-180" : ""}`}>▾</span>
        </div>
      </button>

      {open && (
        <div className="divide-y divide-[var(--ds-border-muted)]">
          {events.map((ev) => {
            const changeFmt = formatEconomicChange(ev.change);
            const changePctFmt = formatEconomicChangePct(ev.change_percentage);
            const impactCls = ECONOMIC_IMPACT_BADGE_CLASS[ev.impact ?? ""] ?? ECONOMIC_IMPACT_BADGE_CLASS.Low;
            const primary = isPrimaryEconomicCountry(ev.country);

            return (
              <div
                key={`${ev.time ?? "na"}-${ev.country ?? "na"}-${ev.event}`}
                className={`px-4 py-3 transition-colors hover:bg-[var(--ds-bg-card-elevated)] ${tier === "past" ? "opacity-70" : ""}`}
              >
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="min-w-[4.25rem] text-base font-bold text-[var(--ds-text-primary)]">
                    {ev.time ?? "—"}
                  </span>
                  <span className="text-base font-semibold text-[var(--ds-text-primary)]">
                    {ev.event}
                  </span>
                  {primary && (
                    <Badge variant="status" className="ml-auto text-xs">
                      Primary
                    </Badge>
                  )}
                </div>

                <div className="mt-1.5 flex flex-wrap items-center gap-2">
                  <Badge variant={primary ? "ticker" : "category"} className="text-xs">
                    {ev.country ?? "—"}
                  </Badge>
                  {ev.currency && (
                    <Badge variant="category" className="text-xs">
                      {ev.currency}
                    </Badge>
                  )}
                  <span className={`inline-flex items-center rounded-full px-2.5 py-1 text-xs font-medium ${impactCls}`}>
                    {ev.impact ?? "—"}
                  </span>
                  {!primary && (
                    <span className="text-xs text-[var(--ds-text-muted)]">
                      Secondary market
                    </span>
                  )}
                </div>

                <div className="mt-3 grid grid-cols-1 gap-x-5 gap-y-2 text-sm sm:grid-cols-2 md:grid-cols-5">
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">Prev</span>
                    <span className="tabular-nums font-medium text-[var(--ds-text-secondary)]">
                      {formatEconomicValue(ev.previous)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">Est</span>
                    <span className="tabular-nums font-medium text-[var(--ds-text-accent)]">
                      {formatEconomicValue(ev.estimate)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">Act</span>
                    <span className="tabular-nums font-medium text-[var(--ds-text-primary)]">
                      {formatEconomicValue(ev.actual)}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">Vs Est</span>
                    <span className={`tabular-nums font-medium ${changeFmt.cls}`}>
                      {changeFmt.text}
                    </span>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <span className="text-[var(--ds-text-muted)]">Vs Est %</span>
                    <span className={`tabular-nums font-medium ${changePctFmt.cls}`}>
                      {changePctFmt.text}
                    </span>
                  </div>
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

/** Returns 5-column (Mon–Fri) week rows for the given month. Weekend days omitted. */
function buildWeeks(year: number, month: number): (string | null)[][] {
  const weekMap = new Map<string, (string | null)[]>();
  const lastDay = new Date(year, month, 0).getDate();

  for (let d = 1; d <= lastDay; d++) {
    const date = new Date(year, month - 1, d);
    const dow = date.getDay();
    if (dow === 0 || dow === 6) continue;

    const col = dow - 1;
    const dateStr = `${year}-${String(month).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
    const diffToMonday = dow === 0 ? -6 : 1 - dow;
    const monday = new Date(date);
    monday.setDate(date.getDate() + diffToMonday);
    const weekKey = `${monday.getFullYear()}-${String(monday.getMonth() + 1).padStart(2, "0")}-${String(monday.getDate()).padStart(2, "0")}`;

    if (!weekMap.has(weekKey)) {
      weekMap.set(weekKey, [null, null, null, null, null]);
    }
    const row = weekMap.get(weekKey)!;
    row[col] = dateStr;
  }

  const sortedKeys = Array.from(weekMap.keys()).sort();
  return sortedKeys.map((k) => weekMap.get(k)!);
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

  const prev = stepMonth(year, month, -1);
  const next = stepMonth(year, month, 1);

  const canGoPrev = year > currentYear - 2;
  const canGoNext =
    year < currentYear + 1 ||
    (year === currentYear + 1 && month <= 6);

  return (
    <div className="mb-5 flex items-center justify-between">
      <Button
        variant="ghost"
        size="sm"
        onClick={() => canGoPrev && onChange(prev.year, prev.month)}
        disabled={!canGoPrev || loading}
        aria-label="Previous month"
      >
        ◄ {shortMonthLabel(prev.year, prev.month)}
      </Button>

      <div className="flex flex-col items-center">
        <span className="text-base font-semibold text-[var(--ds-text-primary)]">{monthLabel(year, month)}</span>
        {!loading && totalEvents > 0 && (
          <span className="mt-0.5 text-[11px] text-[var(--ds-text-muted)]">{totalEvents} {eventLabel}</span>
        )}
      </div>

      <Button
        variant="ghost"
        size="sm"
        onClick={() => canGoNext && onChange(next.year, next.month)}
        disabled={!canGoNext || loading}
        aria-label="Next month"
      >
        {shortMonthLabel(next.year, next.month)} ►
      </Button>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Calendar grid (5-col Mon–Fri)
// ---------------------------------------------------------------------------

const WEEKDAY_LABELS = ["Mon", "Tue", "Wed", "Thu", "Fri"];

function CalendarGrid({
  year,
  month,
  tab,
  dividendEvents,
  earningsEvents,
  economicEvents,
  todayStr,
  tomorrowStr,
}: {
  year: number;
  month: number;
  tab: "dividends" | "earnings" | "economic";
  dividendEvents: Record<string, CalendarDividendEvent[]> | null;
  earningsEvents: Record<string, CalendarEarningsEvent[]> | null;
  economicEvents: Record<string, EconomicCalendarEvent[]> | null;
  todayStr: string;
  tomorrowStr: string;
}) {
  const [selectedDate, setSelectedDate] = useState<string | null>(null);
  const weeks = useMemo(() => buildWeeks(year, month), [year, month]);
  const events =
    tab === "dividends" ? dividendEvents : tab === "earnings" ? earningsEvents : economicEvents;

  const handleCellClick = (dateStr: string | null) => {
    if (!dateStr) return;
    setSelectedDate((prev) => (prev === dateStr ? null : dateStr));
  };

  const getEventCount = (dateStr: string | null): number => {
    if (!dateStr || !events) return 0;
    const arr = events[dateStr];
    return arr ? arr.length : 0;
  };

  const weekContainsSelected = (week: (string | null)[]) =>
    selectedDate != null && week.includes(selectedDate);

  return (
    <div className="grid grid-cols-5 gap-2">
      {/* Column headers */}
      <div className="col-span-5 grid grid-cols-5 gap-2">
        {WEEKDAY_LABELS.map((label) => (
          <div
            key={label}
            className="rounded border border-[var(--ds-border-muted)] bg-slate-800/30 px-2 py-1.5 text-center text-xs font-medium text-[var(--ds-text-muted)]"
          >
            {label}
          </div>
        ))}
      </div>

      {/* Week rows + inline expand */}
      {weeks.map((week, weekIdx) => (
        <div key={weekIdx} className="col-span-5 grid grid-cols-5 gap-2">
          {week.map((dateStr, colIdx) => {
            const tier = dateStr ? getDayTier(dateStr, todayStr, tomorrowStr) : null;
            const count = getEventCount(dateStr);
            const dayNum = dateStr ? parseInt(dateStr.slice(-2), 10) : null;
            const isEmpty = dateStr && count === 0;
            const isSelected = selectedDate === dateStr;

            return (
              <button
                key={colIdx}
                type="button"
                onClick={() => handleCellClick(dateStr)}
                className={`min-h-[4rem] rounded border px-2 py-2 text-left transition-colors ${
                  !dateStr
                    ? "cursor-default border-[var(--ds-border-muted)] bg-slate-900/20 opacity-50"
                    : isEmpty
                      ? `border-[var(--ds-border-muted)] bg-slate-800/30 hover:bg-slate-800/50 ${TIER_DATE_COLOR[tier!]}`
                      : `${TIER_CELL_BG[tier!]} border-[var(--ds-border-muted)]`
                } ${isSelected ? "ring-2 ring-sky-500" : ""}`}
                disabled={!dateStr}
              >
                {dateStr && (
                  <>
                    <span className="block text-sm font-semibold">{dayNum}</span>
                    {count > 0 && (
                      <span className="mt-0.5 block text-[10px] text-[var(--ds-text-muted)]">
                        {count} {tab === "dividends" ? "div" : tab === "earnings" ? "iss" : "evt"}
                      </span>
                    )}
                  </>
                )}
              </button>
            );
          })}

          {/* Inline expand row */}
          {weekContainsSelected(week) && selectedDate && events?.[selectedDate] && (
            <div className="col-span-5 mt-1">
              {tab === "dividends" ? (
                <DividendDaySection
                  dateStr={selectedDate}
                  events={events[selectedDate] as CalendarDividendEvent[]}
                  defaultOpen={true}
                  todayStr={todayStr}
                  tomorrowStr={tomorrowStr}
                />
              ) : tab === "earnings" ? (
                <EarningsDaySection
                  dateStr={selectedDate}
                  events={events[selectedDate] as CalendarEarningsEvent[]}
                  defaultOpen={true}
                  todayStr={todayStr}
                  tomorrowStr={tomorrowStr}
                />
              ) : (
                <EconomicDaySection
                  dateStr={selectedDate}
                  events={events[selectedDate] as EconomicCalendarEvent[]}
                  defaultOpen={true}
                  todayStr={todayStr}
                  tomorrowStr={tomorrowStr}
                />
              )}
            </div>
          )}
        </div>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page component
// ---------------------------------------------------------------------------

function CalendarPageContent() {
  const router = useRouter();
  const searchParams = useSearchParams();

  const [activeTab, setActiveTabState] = useState<CalendarTabId>(() =>
    parseCalendarTab(searchParams.get("tab"))
  );

  // URL → state: keep activeTab in sync when the user navigates with back/forward
  // or lands on the page from an external link (e.g. the Pre-Market Twitter thread).
  useEffect(() => {
    const next = parseCalendarTab(searchParams.get("tab"));
    setActiveTabState((prev) => (prev === next ? prev : next));
  }, [searchParams]);

  // State → URL: reflect tab changes in the query string without adding history entries.
  const setActiveTab = useCallback(
    (next: CalendarTabId) => {
      setActiveTabState(next);
      const params = new URLSearchParams(searchParams.toString());
      if (next === "dividends") {
        params.delete("tab");
      } else {
        params.set("tab", next);
      }
      const qs = params.toString();
      router.replace(qs ? `/calendar?${qs}` : "/calendar", { scroll: false });
    },
    [router, searchParams]
  );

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

  // ── Economic Calendar state ──
  const [economicData, setEconomicData] = useState<CalendarEconomicResponse | null>(null);
  const [economicLoading, setEconomicLoading] = useState(false);
  const [economicError, setEconomicError] = useState(false);

  useEffect(() => {
    setEconomicLoading(true);
    setEconomicError(false);
    apiGet<CalendarEconomicResponse>(`/api/calendar/economic?year=${year}&month=${month}`)
      .then((data) => { setEconomicData(data); setEconomicError(false); })
      .catch(() => setEconomicError(true))
      .finally(() => setEconomicLoading(false));
  }, [year, month]);

  const { todayStr, tomorrowStr } = useMemo(() => {
    const t = formatDateYmdInEastern();
    return { todayStr: t, tomorrowStr: addDaysToYmd(t, 1) };
  }, []);

  const totalDividendEvents = useMemo(() => {
    if (!dividendsData?.events) return 0;
    return Object.values(dividendsData.events).reduce((s, arr) => s + arr.length, 0);
  }, [dividendsData]);

  const totalEarningsDates = useMemo(() => {
    if (!earningsData?.events) return 0;
    return Object.keys(earningsData.events).length;
  }, [earningsData]);

  const totalEconomicEvents = useMemo(() => {
    if (!economicData?.events) return 0;
    return Object.values(economicData.events).reduce((sum, items) => sum + items.length, 0);
  }, [economicData]);

  return (
    <PageShell variant="detail">
      <PageHeader
        title="Calendars"
        subtitle="Dividend ex-dates, parent company earnings, and economic events."
      />

      {/* Tabs */}
      <div className="mt-6 flex gap-2 border-b border-[var(--ds-border-muted)] pb-2">
        <nav className="flex flex-wrap gap-1" aria-label="Calendars tabs">
          {TABS.map((tab) => (
            <Button
              key={tab.id}
              variant={activeTab === tab.id ? "primary" : "ghost"}
              size="sm"
              onClick={() => setActiveTab(tab.id)}
              aria-current={activeTab === tab.id ? "page" : undefined}
            >
              {tab.label}
            </Button>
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
              <Card className="border-[var(--ds-status-error)] bg-red-950/20 px-4 py-3">
                <p className="text-sm text-[var(--ds-status-error)]">Failed to load dividend calendar.</p>
              </Card>
            )}
            {!dividendsLoading && !dividendsError && dividendsData && (
              <CalendarGrid
                year={year}
                month={month}
                tab="dividends"
                dividendEvents={dividendsData.events}
                earningsEvents={null}
                economicEvents={null}
                todayStr={todayStr}
                tomorrowStr={tomorrowStr}
              />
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
              <Card className="border-[var(--ds-status-error)] bg-red-950/20 px-4 py-3">
                <p className="text-sm text-[var(--ds-status-error)]">Failed to load earnings calendar.</p>
              </Card>
            )}
            {!earningsLoading && !earningsError && earningsData && (
              <CalendarGrid
                year={year}
                month={month}
                tab="earnings"
                dividendEvents={null}
                earningsEvents={earningsData.events}
                economicEvents={null}
                todayStr={todayStr}
                tomorrowStr={tomorrowStr}
              />
            )}
          </div>
        )}

        {/* ── Economic Calendar tab ── */}
        {activeTab === "economic" && (
          <div className="mt-6">
            <MonthNav
              year={year}
              month={month}
              totalEvents={totalEconomicEvents}
              eventLabel="economic events"
              loading={economicLoading}
              onChange={(y, m) => { setYear(y); setMonth(m); }}
            />

            <p className="mb-4 text-xs text-[var(--ds-text-muted)]">
              Event times are in US Eastern (New York). US releases are prioritized first each day. Other countries follow as secondary events.
            </p>

            {economicLoading && (
              <div className="flex justify-center py-20">
                <div className="h-8 w-8 animate-spin rounded-full border-2 border-sky-500 border-t-transparent" />
              </div>
            )}
            {economicError && (
              <Card className="border-[var(--ds-status-error)] bg-red-950/20 px-4 py-3">
                <p className="text-sm text-[var(--ds-status-error)]">Failed to load economic calendar.</p>
              </Card>
            )}
            {!economicLoading && !economicError && economicData && totalEconomicEvents === 0 && (
              <Card className="px-4 py-6">
                <p className="text-sm text-[var(--ds-text-muted)]">
                  No economic events were returned for this month.
                </p>
              </Card>
            )}
            {!economicLoading && !economicError && economicData && totalEconomicEvents > 0 && (
              <CalendarGrid
                year={year}
                month={month}
                tab="economic"
                dividendEvents={null}
                earningsEvents={null}
                economicEvents={economicData.events}
                todayStr={todayStr}
                tomorrowStr={tomorrowStr}
              />
            )}
          </div>
        )}

        <p className="mt-8 text-xs text-[var(--ds-text-muted)]">
          <Link href="/" className="text-[var(--ds-text-accent)] transition-colors hover:underline">
            ← Back to Home
          </Link>
        </p>
    </PageShell>
  );
}

export default function CalendarPage() {
  return (
    <Suspense
      fallback={
        <PageShell variant="detail">
          <PageHeader
            title="Calendars"
            subtitle="Dividend ex-dates, parent company earnings, and economic events."
          />
          <p className="mt-6 text-sm text-[var(--ds-text-muted)]">Loading…</p>
        </PageShell>
      }
    >
      <CalendarPageContent />
    </Suspense>
  );
}
