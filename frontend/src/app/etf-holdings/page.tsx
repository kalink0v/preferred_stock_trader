"use client";

import {
  Badge,
  Button,
  Card,
  Input,
  PageHeader,
  PageShell,
  Select,
  Skeleton,
  Table,
} from "@/components/ui";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSession } from "next-auth/react";
import RequireAuth from "@/components/RequireAuth";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";
import HoldingTimeSeriesChart from "@/components/HoldingTimeSeriesChart";
import CrossEtfView from "@/components/CrossEtfView";

// Tracked preferred-stock ETFs with active data feeds (official-site scrapers)
const ETF_OPTIONS: { symbol: string; name: string }[] = [
  { symbol: "PFF", name: "iShares Preferred & Income Securities ETF" },
  { symbol: "PGX", name: "Invesco Preferred ETF" },
  { symbol: "FPE", name: "First Trust Preferred Securities & Income ETF" },
  { symbol: "PGF", name: "Invesco Financial Preferred ETF" },
  { symbol: "VRP", name: "Invesco Variable Rate Preferred ETF" },
];

type PageMode = "holdings" | "compare" | "weekly" | "changelog";

type HoldingRow = {
  symbol: string;
  company_name: string;
  sector: string | null;
  shares: number | null;
  weight_pct: number | null;
  market_value: number | null;
  last: number | null;
  cy: number | null;
  shares_prev: number | null;
};

type HoldingsResponse = {
  etf_symbol: string;
  snapshot_date: string;
  total_holdings: number;
  data: HoldingRow[];
};

type DatesResponse = {
  etf_symbol: string;
  available_dates: string[];
};

type ChangeType = "added" | "removed" | "increased" | "decreased" | "unchanged";

type CompareRow = {
  symbol: string;
  company_name: string;
  sector: string | null;
  change: ChangeType;
  shares_a: number | null;
  shares_b: number | null;
  shares_delta: number | null;
  weight_pct_b: number | null;
};

type CompareResponse = {
  etf_symbol: string;
  date_a: string;
  date_b: string;
  added: number;
  removed: number;
  increased: number;
  decreased: number;
  unchanged: number;
  data: CompareRow[];
};

type ChangelogSecurityEntry = {
  symbol: string;
  company_name: string;
  shares: number | null;
  shares_delta: number | null;
};

type ChangelogDayEntry = {
  date: string;
  prev_date: string;
  added: ChangelogSecurityEntry[];
  removed: ChangelogSecurityEntry[];
  top_increases: ChangelogSecurityEntry[];
  top_decreases: ChangelogSecurityEntry[];
  summary: {
    added_count: number;
    removed_count: number;
    increased_count: number;
    decreased_count: number;
    increased_shares?: number;
    decreased_shares?: number;
  };
};

type ChangelogResponse = {
  etf_symbol: string;
  entries: ChangelogDayEntry[];
};

// ---- formatters ----

function formatShares(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString("en-US");
}

function formatSharesCompact(n: number | null): string {
  if (n === null || n === undefined) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString("en-US");
}

function formatPct(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return `${Number(n).toFixed(2)}%`;
}

function formatMarketValue(n: number | null): string {
  if (n === null || n === undefined) return "—";
  if (n >= 1e9) return `$${(n / 1e9).toFixed(1)}B`;
  if (n >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `$${(n / 1e3).toFixed(1)}K`;
  return `$${n.toFixed(0)}`;
}

function formatPrice(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return Number(n).toFixed(2);
}

type DeltaDirection = "up" | "down" | "same" | "none";

function getSharesDelta(
  shares: number | null,
  sharesPrev: number | null,
): { direction: DeltaDirection; diff: number | null } {
  if (shares === null || sharesPrev === null) return { direction: "none", diff: null };
  const diff = shares - sharesPrev;
  if (diff > 0) return { direction: "up", diff };
  if (diff < 0) return { direction: "down", diff };
  return { direction: "same", diff: 0 };
}

function formatDelta(diff: number | null): string {
  if (diff === null) return "";
  if (diff === 0) return "—";
  const abs = Math.abs(diff);
  const sign = diff > 0 ? "+" : "−";
  return `${sign}${abs.toLocaleString("en-US")}`;
}

function formatDeltaCompact(diff: number | null): string {
  if (diff === null || diff === 0) return "—";
  const abs = Math.abs(diff);
  const sign = diff > 0 ? "+" : "−";
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toLocaleString("en-US")}`;
}

// ---- change badge ----

const CHANGE_BADGE_VARIANT: Record<ChangeType, "gain" | "loss" | "neutral"> = {
  added: "gain",
  removed: "loss",
  increased: "gain",
  decreased: "loss",
  unchanged: "neutral",
};

function ChangeBadge({ change }: { change: ChangeType }) {
  return <Badge variant={CHANGE_BADGE_VARIANT[change]}>{change}</Badge>;
}

// ---- icon buttons ----

function IconButton({
  title,
  onClick,
  children,
}: {
  title: string;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      title={title}
      onClick={onClick}
      className="rounded border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] p-1.5 text-[var(--ds-text-accent)] shadow-sm transition-all hover:border-[var(--ds-text-accent)] hover:bg-[var(--ds-bg-card)] hover:shadow-md active:scale-95"
    >
      {children}
    </button>
  );
}

// ---- Weekly Summary view ----

function WeeklyDigest({
  etfSymbol,
  accessToken,
}: {
  etfSymbol: string;
  accessToken: string | undefined;
}) {
  const [data, setData] = useState<ChangelogResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    apiGet<ChangelogResponse>(
      `/api/etf-holdings/${encodeURIComponent(etfSymbol)}/changelog?days=5`,
      { headers: buildAuthHeaders(accessToken) },
    )
      .then(setData)
      .catch(() => setError("Failed to load weekly summary."))
      .finally(() => setLoading(false));
  }, [etfSymbol, accessToken]);

  if (loading) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-24 w-full rounded-lg" />
        <Skeleton className="h-32 w-full rounded-lg" />
      </div>
    );
  }
  if (error) {
    return <div className="p-6 text-[var(--ds-financial-loss)]">{error}</div>;
  }
  if (!data || data.entries.length === 0) {
    return (
      <div className="p-8 text-center text-[var(--ds-text-muted)]">
        No weekly activity data available.
      </div>
    );
  }

  // Aggregate totals over the window
  // added/removed: count of securities; increased/decreased: total shares moved
  const totals = data.entries.reduce(
    (acc, e) => ({
      added: acc.added + e.summary.added_count,
      removed: acc.removed + e.summary.removed_count,
      increased: acc.increased + (e.summary.increased_shares ?? e.summary.increased_count),
      decreased: acc.decreased + (e.summary.decreased_shares ?? e.summary.decreased_count),
    }),
    { added: 0, removed: 0, increased: 0, decreased: 0 },
  );
  const hasShareData = data.entries.some((e) => e.summary.increased_shares !== undefined);

  // Collect top movers (by abs delta) from all entries
  type Mover = { symbol: string; company_name: string; shares_delta: number; date: string };
  const allMovers: Mover[] = [];
  const seenMovers = new Map<string, Mover>();
  for (const entry of data.entries) {
    for (const inc of entry.top_increases) {
      if (inc.shares_delta == null) continue;
      const key = inc.symbol;
      const existing = seenMovers.get(key);
      if (!existing || Math.abs(inc.shares_delta) > Math.abs(existing.shares_delta)) {
        seenMovers.set(key, { symbol: inc.symbol, company_name: inc.company_name, shares_delta: inc.shares_delta, date: entry.date });
      }
    }
    for (const dec of entry.top_decreases) {
      if (dec.shares_delta == null) continue;
      const key = dec.symbol;
      const existing = seenMovers.get(key);
      if (!existing || Math.abs(dec.shares_delta) > Math.abs(existing.shares_delta)) {
        seenMovers.set(key, { symbol: dec.symbol, company_name: dec.company_name, shares_delta: dec.shares_delta, date: entry.date });
      }
    }
  }
  allMovers.push(...seenMovers.values());
  allMovers.sort((a, b) => Math.abs(b.shares_delta) - Math.abs(a.shares_delta));
  const topMovers = allMovers.slice(0, 20);

  const dateRange =
    data.entries.length > 0
      ? `${data.entries[data.entries.length - 1].prev_date} – ${data.entries[0].date}`
      : "";

  return (
    <div className="p-5 space-y-5">
      <div>
        <p className="text-xs text-[var(--ds-text-muted)]">5-day window · {dateRange}</p>
      </div>

      {/* Summary stat pills */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {[
          { label: "Added", value: totals.added, formatted: totals.added.toLocaleString("en-US"), color: "text-[var(--ds-financial-gain)]", sub: "securities" },
          { label: "Removed", value: totals.removed, formatted: totals.removed.toLocaleString("en-US"), color: "text-[var(--ds-financial-loss)]", sub: "securities" },
          { label: "Increased", value: totals.increased, formatted: formatSharesCompact(totals.increased), color: "text-[var(--ds-financial-gain)]", sub: hasShareData ? "shares" : "securities" },
          { label: "Decreased", value: totals.decreased, formatted: formatSharesCompact(totals.decreased), color: "text-[var(--ds-financial-loss)]", sub: hasShareData ? "shares" : "securities" },
        ].map(({ label, formatted, color, sub }) => (
          <div key={label} className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3 text-center">
            <p className={`text-xl font-bold tabular-nums ${color}`}>{formatted}</p>
            <p className="text-xs font-medium text-[var(--ds-text-primary)]">{label}</p>
            <p className="text-[10px] text-[var(--ds-text-muted)]">{sub}</p>
          </div>
        ))}
      </div>

      {/* Daily bar breakdown */}
      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
          Daily Activity
        </p>
        <div className="space-y-2">
          {[...data.entries].reverse().map((entry) => {
            const total =
              entry.summary.added_count +
              entry.summary.removed_count +
              entry.summary.increased_count +
              entry.summary.decreased_count;
            return (
              <div key={`${entry.date}~${entry.prev_date}`} className="flex items-center gap-3">
                <span className="w-24 shrink-0 text-xs tabular-nums text-[var(--ds-text-muted)]">
                  {entry.date}
                </span>
                <div className="flex h-4 flex-1 overflow-hidden rounded-full">
                  {total === 0 ? (
                    <div className="h-full w-full rounded-full bg-[var(--ds-bg-card-elevated)]" />
                  ) : (
                    <>
                      <div
                        title={`Added: ${entry.summary.added_count}`}
                        className="h-full bg-[var(--ds-financial-gain)] opacity-80"
                        style={{ width: `${(entry.summary.added_count / total) * 100}%` }}
                      />
                      <div
                        title={`Increased: ${entry.summary.increased_count}`}
                        className="h-full bg-[var(--ds-financial-gain)] opacity-40"
                        style={{ width: `${(entry.summary.increased_count / total) * 100}%` }}
                      />
                      <div
                        title={`Decreased: ${entry.summary.decreased_count}`}
                        className="h-full bg-[var(--ds-financial-loss)] opacity-40"
                        style={{ width: `${(entry.summary.decreased_count / total) * 100}%` }}
                      />
                      <div
                        title={`Removed: ${entry.summary.removed_count}`}
                        className="h-full bg-[var(--ds-financial-loss)] opacity-80"
                        style={{ width: `${(entry.summary.removed_count / total) * 100}%` }}
                      />
                    </>
                  )}
                </div>
                <span className="w-8 shrink-0 text-right text-xs tabular-nums text-[var(--ds-text-muted)]">
                  {total}
                </span>
              </div>
            );
          })}
        </div>
        <div className="mt-2 flex gap-4 text-[10px] text-[var(--ds-text-muted)]">
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-3 rounded-sm bg-[var(--ds-financial-gain)] opacity-80" /> Added
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-3 rounded-sm bg-[var(--ds-financial-gain)] opacity-40" /> Increased
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-3 rounded-sm bg-[var(--ds-financial-loss)] opacity-40" /> Decreased
          </span>
          <span className="flex items-center gap-1">
            <span className="inline-block h-2 w-3 rounded-sm bg-[var(--ds-financial-loss)] opacity-80" /> Removed
          </span>
        </div>
      </div>

      {/* Top movers table */}
      {topMovers.length > 0 && (
        <div>
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
            Biggest Movers This Week
          </p>
          <div className="overflow-x-auto rounded-lg border border-[var(--ds-border-default)]">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)]">
                  <th className="px-3 py-2 text-left text-xs font-medium text-[var(--ds-text-muted)]">Symbol</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-[var(--ds-text-muted)]">Company</th>
                  <th className="px-3 py-2 text-right text-xs font-medium text-[var(--ds-text-muted)]">Delta</th>
                  <th className="px-3 py-2 text-right text-xs font-medium text-[var(--ds-text-muted)]">Date</th>
                </tr>
              </thead>
              <tbody>
                {topMovers.map((mover, idx) => (
                  <tr
                    key={`${mover.symbol}-${idx}`}
                    className="border-b border-[var(--ds-border-default)] last:border-0 hover:bg-[var(--ds-bg-card-elevated)]"
                  >
                    <td className="px-3 py-2">
                      <Link
                        href={`/security/${mover.symbol}`}
                        className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline"
                      >
                        {mover.symbol}
                      </Link>
                    </td>
                    <td className="max-w-[180px] truncate px-3 py-2 text-xs text-[var(--ds-text-secondary)]">
                      {mover.company_name}
                    </td>
                    <td
                      className={`px-3 py-2 text-right tabular-nums font-medium ${
                        mover.shares_delta > 0
                          ? "text-[var(--ds-financial-gain)]"
                          : "text-[var(--ds-financial-loss)]"
                      }`}
                    >
                      {formatDeltaCompact(mover.shares_delta)}
                    </td>
                    <td className="px-3 py-2 text-right tabular-nums text-xs text-[var(--ds-text-muted)]">
                      {mover.date}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

// ---- Changelog view ----

function ChangelogView({
  etfSymbol,
  accessToken,
}: {
  etfSymbol: string;
  accessToken: string | undefined;
}) {
  const [data, setData] = useState<ChangelogResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [expandedDays, setExpandedDays] = useState<Set<string>>(new Set());

  useEffect(() => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    setExpandedDays(new Set());
    apiGet<ChangelogResponse>(
      `/api/etf-holdings/${encodeURIComponent(etfSymbol)}/changelog?days=10`,
      { headers: buildAuthHeaders(accessToken) },
    )
      .then(setData)
      .catch(() => setError("Failed to load changelog."))
      .finally(() => setLoading(false));
  }, [etfSymbol, accessToken]);

  function toggleDay(date: string) {
    setExpandedDays((prev) => {
      const next = new Set(prev);
      if (next.has(date)) next.delete(date);
      else next.add(date);
      return next;
    });
  }

  if (loading) {
    return (
      <div className="p-6 space-y-3">
        {[1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-12 w-full rounded-lg" />
        ))}
      </div>
    );
  }
  if (error) {
    return <div className="p-6 text-[var(--ds-financial-loss)]">{error}</div>;
  }
  if (!data || data.entries.length === 0) {
    return (
      <div className="p-8 text-center text-[var(--ds-text-muted)]">
        No changelog entries available (need at least 2 snapshots).
      </div>
    );
  }

  return (
    <div className="divide-y divide-[var(--ds-border-default)]">
      {data.entries.map((entry) => {
        const isExpanded = expandedDays.has(entry.date);
        const s = entry.summary;
        const totalChanges = s.added_count + s.removed_count + s.increased_count + s.decreased_count;

        return (
          <div key={`${entry.date}~${entry.prev_date}`}>
            <button
              type="button"
              onClick={() => toggleDay(entry.date)}
              className="flex w-full items-center justify-between px-5 py-3 text-left hover:bg-[var(--ds-bg-card-elevated)] transition-colors"
            >
              <div className="flex items-center gap-3">
                <span className="font-medium text-[var(--ds-text-primary)]">{entry.date}</span>
                <span className="text-xs text-[var(--ds-text-muted)]">vs {entry.prev_date}</span>
              </div>
              <div className="flex items-center gap-2">
                <div className="hidden sm:flex gap-1.5">
                  {s.added_count > 0 && (
                    <Badge variant="gain">+{s.added_count} added</Badge>
                  )}
                  {s.removed_count > 0 && (
                    <Badge variant="loss">−{s.removed_count} removed</Badge>
                  )}
                  {s.increased_count > 0 && (
                    <span className="text-xs text-[var(--ds-financial-gain)]">
                      ↑{s.increased_count}
                    </span>
                  )}
                  {s.decreased_count > 0 && (
                    <span className="text-xs text-[var(--ds-financial-loss)]">
                      ↓{s.decreased_count}
                    </span>
                  )}
                </div>
                <span className="text-xs text-[var(--ds-text-muted)] sm:hidden">
                  {totalChanges} changes
                </span>
                <span className="text-[var(--ds-text-muted)] text-sm">{isExpanded ? "▲" : "▼"}</span>
              </div>
            </button>

            {isExpanded && (
              <div className="px-5 pb-4 space-y-4 bg-[var(--ds-bg-card-elevated)]/30">
                {entry.added.length > 0 && (
                  <ChangelogSection
                    title="Added"
                    entries={entry.added}
                    badgeVariant="gain"
                    showDelta={false}
                  />
                )}
                {entry.removed.length > 0 && (
                  <ChangelogSection
                    title="Removed"
                    entries={entry.removed}
                    badgeVariant="loss"
                    showDelta={false}
                  />
                )}
                {entry.top_increases.length > 0 && (
                  <ChangelogSection
                    title="Top Increases"
                    entries={entry.top_increases}
                    badgeVariant="gain"
                    showDelta={true}
                  />
                )}
                {entry.top_decreases.length > 0 && (
                  <ChangelogSection
                    title="Top Decreases"
                    entries={entry.top_decreases}
                    badgeVariant="loss"
                    showDelta={true}
                  />
                )}
                {totalChanges === 0 && (
                  <p className="py-2 text-sm text-[var(--ds-text-muted)]">No changes on this day.</p>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function ChangelogSection({
  title,
  entries,
  badgeVariant,
  showDelta,
}: {
  title: string;
  entries: ChangelogSecurityEntry[];
  badgeVariant: "gain" | "loss";
  showDelta: boolean;
}) {
  return (
    <div>
      <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
        {title} ({entries.length})
      </p>
      <div className="flex flex-wrap gap-1.5">
        {entries.map((e, idx) => (
          <div
            key={`${e.symbol}-${idx}`}
            className="flex items-center gap-1.5 rounded border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-2 py-1 text-xs"
          >
            <Link
              href={`/security/${e.symbol}`}
              className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline"
            >
              {e.symbol}
            </Link>
            {showDelta && e.shares_delta != null && (
              <span
                className={
                  e.shares_delta > 0
                    ? "text-[var(--ds-financial-gain)]"
                    : "text-[var(--ds-financial-loss)]"
                }
              >
                {formatDeltaCompact(e.shares_delta)}
              </span>
            )}
            {!showDelta && e.shares != null && (
              <span className="text-[var(--ds-text-muted)]">{formatSharesCompact(e.shares)}</span>
            )}
          </div>
        ))}
      </div>
    </div>
  );
}

// ---- page ----

function EtfHoldingsPageContent() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken;
  const [selectedEtf, setSelectedEtf] = useState<string>("PFF");
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [holdings, setHoldings] = useState<HoldingsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Page mode
  const [mode, setMode] = useState<PageMode>("holdings");

  // Search
  const [searchInput, setSearchInput] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const searchDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Compare mode state
  const [compareDateA, setCompareDateA] = useState<string>("");
  const [compareDateB, setCompareDateB] = useState<string>("");
  const [compareResult, setCompareResult] = useState<CompareResponse | null>(null);
  const [compareLoading, setCompareLoading] = useState<boolean>(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [compareFilter, setCompareFilter] = useState<ChangeType | "all">("all");

  // Drill-down panels
  const [chartPanel, setChartPanel] = useState<{ etf: string; symbol: string } | null>(null);
  const [crossEtfPanel, setCrossEtfPanel] = useState<string | null>(null);

  // Debounced search
  function handleSearchChange(val: string) {
    setSearchInput(val);
    if (searchDebounceRef.current) clearTimeout(searchDebounceRef.current);
    searchDebounceRef.current = setTimeout(() => {
      setSearchQuery(val);
    }, 300);
  }

  const fetchHoldings = useCallback(
    async (etfSymbol: string, snapshotDate?: string, search?: string) => {
      if (!accessToken) return;
      setLoading(true);
      setError(null);
      try {
        const params = new URLSearchParams();
        if (snapshotDate) params.set("date", snapshotDate);
        if (search) params.set("search", search);
        const qs = params.toString() ? `?${params.toString()}` : "";
        const res = await apiGet<HoldingsResponse>(
          `/api/etf-holdings/${encodeURIComponent(etfSymbol)}${qs}`,
          { headers: buildAuthHeaders(accessToken) },
        );
        setHoldings(res);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load holdings");
        setHoldings(null);
      } finally {
        setLoading(false);
      }
    },
    [accessToken],
  );

  // Load available dates whenever ETF changes
  useEffect(() => {
    let cancelled = false;

    async function loadEtfData(): Promise<void> {
      if (!accessToken) return;
      setLoading(true);
      setError(null);
      setCompareResult(null);
      setSearchInput("");
      setSearchQuery("");
      try {
        const datesRes = await apiGet<DatesResponse>(
          `/api/etf-holdings/${encodeURIComponent(selectedEtf)}/dates`,
          { headers: buildAuthHeaders(accessToken) },
        );
        if (cancelled) return;

        const dates = datesRes.available_dates ?? [];
        setAvailableDates(dates);

        const nextDate = dates[0] ?? "";
        setSelectedDate(nextDate);
        setCompareDateA(dates[1] ?? dates[0] ?? "");
        setCompareDateB(dates[0] ?? "");

        await fetchHoldings(selectedEtf, nextDate || undefined);
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : "Failed to load snapshot dates");
        setAvailableDates([]);
        setSelectedDate("");
        setHoldings(null);
        setLoading(false);
      }
    }

    void loadEtfData();
    return () => {
      cancelled = true;
    };
  }, [accessToken, selectedEtf, fetchHoldings]);

  // Refetch when date changes (in holdings mode)
  useEffect(() => {
    if (!selectedDate) return;
    if (holdings?.snapshot_date === selectedDate && holdings?.etf_symbol === selectedEtf && !searchQuery) return;
    void fetchHoldings(selectedEtf, selectedDate, searchQuery || undefined);
  }, [selectedDate, selectedEtf, holdings?.snapshot_date, holdings?.etf_symbol, fetchHoldings, searchQuery]);

  // Refetch when search query changes
  useEffect(() => {
    if (!selectedDate) return;
    void fetchHoldings(selectedEtf, selectedDate, searchQuery || undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [searchQuery]);

  const runCompare = useCallback(async () => {
    if (!accessToken || !compareDateA || !compareDateB || compareDateA === compareDateB) return;
    setCompareLoading(true);
    setCompareError(null);
    try {
      const res = await apiGet<CompareResponse>(
        `/api/etf-holdings/${encodeURIComponent(selectedEtf)}/compare?date_a=${encodeURIComponent(compareDateA)}&date_b=${encodeURIComponent(compareDateB)}`,
        { headers: buildAuthHeaders(accessToken) },
      );
      setCompareResult(res);
    } catch (e) {
      setCompareError(e instanceof Error ? e.message : "Comparison failed");
      setCompareResult(null);
    } finally {
      setCompareLoading(false);
    }
  }, [accessToken, selectedEtf, compareDateA, compareDateB]);

  const totalMarketValue =
    holdings?.data?.reduce((sum, r) => sum + (r.market_value ?? 0), 0) ?? 0;

  const filteredCompareRows =
    compareResult?.data.filter((r) => compareFilter === "all" || r.change === compareFilter) ?? [];

  const modeTabs: { key: PageMode; label: string; disabled?: boolean }[] = [
    { key: "holdings", label: "Holdings" },
    { key: "compare", label: "Compare", disabled: availableDates.length < 2 },
    { key: "weekly", label: "Weekly" },
    { key: "changelog", label: "Changelog" },
  ];

  return (
    <PageShell variant="detail">
      <PageHeader title="ETF Holdings" subtitle="Daily snapshots from fund providers" />

      {/* Controls */}
      <Card aria-label="Controls" className="p-4 sm:p-6">
        <div className="flex flex-wrap items-center gap-4 gap-y-3">
          {/* ETF selector */}
          <div className="flex items-center gap-2">
            <label
              htmlFor="etf-select"
              className="text-sm font-medium text-[var(--ds-text-secondary)]"
            >
              ETF:
            </label>
            <Select
              id="etf-select"
              value={selectedEtf}
              onChange={(e) => {
                setSelectedEtf(e.target.value);
                setCompareResult(null);
              }}
              className="w-full sm:min-w-[280px] sm:w-auto"
              aria-label="Select ETF"
            >
              {ETF_OPTIONS.map((etf) => (
                <option key={etf.symbol} value={etf.symbol}>
                  {etf.symbol} – {etf.name}
                </option>
              ))}
            </Select>
          </div>

          {/* Mode toggle */}
          <div className="ml-auto flex gap-0 overflow-hidden rounded-lg border border-[var(--ds-border-default)]">
            {modeTabs.map((tab) => (
              <Button
                key={tab.key}
                variant={mode === tab.key ? "primary" : "secondary"}
                size="sm"
                onClick={() => setMode(tab.key)}
                disabled={tab.disabled}
                title={
                  tab.key === "compare" && availableDates.length < 2
                    ? "Need at least 2 snapshots to compare"
                    : undefined
                }
                className="rounded-none border-0"
              >
                {tab.label}
              </Button>
            ))}
          </div>
        </div>

        {/* Holdings mode: date picker + search */}
        {mode === "holdings" && (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <label
                htmlFor="snapshot-date-select"
                className="text-sm font-medium text-[var(--ds-text-secondary)]"
              >
                Date:
              </label>
              <Select
                id="snapshot-date-select"
                value={selectedDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                disabled={availableDates.length === 0}
                className="w-full sm:min-w-[170px] sm:w-auto"
                aria-label="Select snapshot date"
              >
                {availableDates.length === 0 ? (
                  <option value="">No dates</option>
                ) : (
                  availableDates.map((snapshotDate) => (
                    <option key={snapshotDate} value={snapshotDate}>
                      {snapshotDate}
                    </option>
                  ))
                )}
              </Select>
            </div>

            <div className="flex flex-1 items-center gap-2 sm:max-w-xs">
              <Input
                id="holdings-search"
                type="search"
                placeholder="Search symbol or company…"
                value={searchInput}
                onChange={(e) => handleSearchChange(e.target.value)}
                aria-label="Search holdings"
                className="w-full"
              />
              {searchInput && (
                <button
                  type="button"
                  onClick={() => { setSearchInput(""); setSearchQuery(""); }}
                  className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)]"
                >
                  Clear
                </button>
              )}
            </div>
          </div>
        )}

        {/* Compare mode: two date pickers + button */}
        {mode === "compare" && (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <label
                htmlFor="date-a-select"
                className="text-sm font-medium text-[var(--ds-text-secondary)]"
              >
                From:
              </label>
              <Select
                id="date-a-select"
                value={compareDateA}
                onChange={(e) => setCompareDateA(e.target.value)}
                className="w-full sm:min-w-[170px] sm:w-auto"
              >
                {availableDates.map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </Select>
            </div>
            <span className="text-[var(--ds-text-muted)]">→</span>
            <div className="flex items-center gap-2">
              <label
                htmlFor="date-b-select"
                className="text-sm font-medium text-[var(--ds-text-secondary)]"
              >
                To:
              </label>
              <Select
                id="date-b-select"
                value={compareDateB}
                onChange={(e) => setCompareDateB(e.target.value)}
                className="w-full sm:min-w-[170px] sm:w-auto"
              >
                {availableDates.map((d) => (
                  <option key={d} value={d}>{d}</option>
                ))}
              </Select>
            </div>
            <Button
              variant="primary"
              size="md"
              onClick={runCompare}
              disabled={!compareDateA || !compareDateB || compareDateA === compareDateB || compareLoading}
              loading={compareLoading}
              loadingLabel="Comparing…"
            >
              Compare
            </Button>
          </div>
        )}
      </Card>

      {/* Holdings view */}
      {mode === "holdings" && (
        <Card className="mt-6" aria-label="Holdings">
          {loading && (
            <div className="p-8 text-center text-[var(--ds-text-muted)]">
              Loading holdings…
            </div>
          )}
          {error && (
            <div className="p-6 text-[var(--ds-financial-loss)]">
              {error}
              <Button
                variant="secondary"
                size="sm"
                onClick={() => fetchHoldings(selectedEtf)}
                className="ml-2"
              >
                Retry
              </Button>
            </div>
          )}
          {!loading && !error && holdings && (
            <>
              <div className="overflow-x-auto">
                <Table hoverable className="min-w-[860px]">
                  <Table.Table>
                    <Table.Head>
                      <Table.Row>
                        <Table.HeaderCell>Symbol</Table.HeaderCell>
                        <Table.HeaderCell>Company</Table.HeaderCell>
                        <Table.HeaderCell>Sector</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Shares</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Weight %</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Market Value</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Last</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">CY</Table.HeaderCell>
                        <Table.HeaderCell className="w-16 text-center">Actions</Table.HeaderCell>
                      </Table.Row>
                    </Table.Head>
                    <Table.Body>
                      {holdings.data.length === 0 ? (
                        <Table.EmptyRow
                          message={
                            searchQuery
                              ? `No holdings match "${searchQuery}".`
                              : "No holdings for this ETF on the snapshot date."
                          }
                          colSpan={9}
                        />
                      ) : (
                        holdings.data.map((row, idx) => (
                          <Table.Row key={`${row.symbol}-${idx}`}>
                            <Table.Cell>
                              <Link
                                href={`/security/${row.symbol}`}
                                className="font-mono font-semibold text-[var(--ds-text-primary)] hover:underline hover:text-[var(--ds-text-accent)]"
                              >
                                {row.symbol}
                              </Link>
                            </Table.Cell>
                            <Table.Cell className="max-w-[200px] truncate">
                              {row.company_name || "—"}
                            </Table.Cell>
                            <Table.Cell>
                              <Badge variant="category">{row.sector || "—"}</Badge>
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              <span>{formatShares(row.shares)}</span>
                              {(() => {
                                const { direction, diff } = getSharesDelta(row.shares, row.shares_prev);
                                if (direction === "none" || direction === "same") return null;
                                return (
                                  <span
                                    className={`ml-1.5 text-xs font-medium ${
                                      direction === "up"
                                        ? "text-[var(--ds-financial-gain)]"
                                        : "text-[var(--ds-financial-loss)]"
                                    }`}
                                    title={`Previous: ${formatShares(row.shares_prev)}`}
                                  >
                                    {formatDelta(diff)}
                                  </span>
                                );
                              })()}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPct(row.weight_pct)}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatMarketValue(row.market_value)}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPrice(row.last)}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPct(row.cy)}
                            </Table.Cell>
                            <Table.Cell className="text-center">
                              <div className="flex items-center justify-center gap-1">
                                <IconButton
                                  title={`History: ${row.symbol} in ${selectedEtf}`}
                                  onClick={() => setChartPanel({ etf: selectedEtf, symbol: row.symbol })}
                                >
                                  {/* line chart icon */}
                                  <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 3v18h18" />
                                    <path strokeLinecap="round" strokeLinejoin="round" d="M7 16l4-6 4 4 4-6" />
                                  </svg>
                                </IconButton>
                                <IconButton
                                  title={`Cross-ETF: ${row.symbol} across all ETFs`}
                                  onClick={() => setCrossEtfPanel(row.symbol)}
                                >
                                  {/* table/grid icon */}
                                  <svg xmlns="http://www.w3.org/2000/svg" className="h-4 w-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2}>
                                    <path strokeLinecap="round" strokeLinejoin="round" d="M3 10h18M3 6h18M3 14h18M3 18h18M7 3v18M12 3v18" />
                                  </svg>
                                </IconButton>
                              </div>
                            </Table.Cell>
                          </Table.Row>
                        ))
                      )}
                    </Table.Body>
                  </Table.Table>
                </Table>
              </div>
              <div className="border-t border-[var(--ds-border-default)] px-4 py-3">
                <p className="text-sm text-[var(--ds-text-secondary)]">
                  Snapshot: <strong>{holdings.snapshot_date}</strong>
                  {" · "}
                  {searchQuery
                    ? <>Showing <strong>{holdings.data.length}</strong> of <strong>{holdings.total_holdings}</strong> holdings matching &ldquo;{searchQuery}&rdquo;</>
                    : <>Total holdings: <strong>{holdings.total_holdings}</strong></>
                  }
                  {" · "}
                  Total market value:{" "}
                  <strong>{formatMarketValue(totalMarketValue)}</strong>
                </p>
                {holdings.data.some((r) => r.shares_prev !== null) && (
                  <p className="mt-1 text-xs text-[var(--ds-text-muted)]">
                    Share delta vs previous snapshot —{" "}
                    <span className="font-medium text-[var(--ds-financial-gain)]">green = increase</span>
                    {", "}
                    <span className="font-medium text-[var(--ds-financial-loss)]">red = decrease</span>
                  </p>
                )}
              </div>
            </>
          )}
        </Card>
      )}

      {/* Compare view */}
      {mode === "compare" && (
        <Card className="mt-6" aria-label="Comparison">
          {!compareResult && !compareLoading && !compareError && (
            <div className="p-8 text-center text-[var(--ds-text-muted)]">
              Select two dates and click <strong>Compare</strong> to see what changed.
            </div>
          )}
          {compareLoading && (
            <div className="p-8 text-center text-[var(--ds-text-muted)]">
              Running comparison…
            </div>
          )}
          {compareError && (
            <div className="p-6 text-[var(--ds-financial-loss)]">
              {compareError}
              <Button variant="secondary" size="sm" onClick={runCompare} className="ml-2">
                Retry
              </Button>
            </div>
          )}
          {compareResult && !compareLoading && (
            <>
              <div className="flex flex-wrap gap-3 border-b border-[var(--ds-border-default)] px-4 py-3">
                <span className="text-sm text-[var(--ds-text-secondary)]">
                  <strong>{compareResult.date_a}</strong> → <strong>{compareResult.date_b}</strong>
                </span>
                <div className="flex flex-wrap gap-2 sm:ml-auto">
                  {(
                    [
                      { key: "all", label: `All (${compareResult.data.length})` },
                      { key: "added", label: `Added (${compareResult.added})` },
                      { key: "removed", label: `Removed (${compareResult.removed})` },
                      { key: "increased", label: `Increased (${compareResult.increased})` },
                      { key: "decreased", label: `Decreased (${compareResult.decreased})` },
                      { key: "unchanged", label: `Unchanged (${compareResult.unchanged})` },
                    ] as { key: ChangeType | "all"; label: string }[]
                  ).map(({ key, label }) => (
                    <button
                      key={key}
                      type="button"
                      onClick={() => setCompareFilter(key)}
                      className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                        compareFilter === key
                          ? "bg-[var(--ds-text-accent)] text-white"
                          : "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] hover:bg-[var(--ds-border-default)]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="overflow-x-auto">
                <Table hoverable className="min-w-[700px]">
                  <Table.Table>
                    <Table.Head>
                      <Table.Row>
                        <Table.HeaderCell>Symbol</Table.HeaderCell>
                        <Table.HeaderCell>Company</Table.HeaderCell>
                        <Table.HeaderCell>Change</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">
                          Shares ({compareResult.date_a})
                        </Table.HeaderCell>
                        <Table.HeaderCell className="text-right">
                          Shares ({compareResult.date_b})
                        </Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Delta</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Weight %</Table.HeaderCell>
                      </Table.Row>
                    </Table.Head>
                    <Table.Body>
                      {filteredCompareRows.length === 0 ? (
                        <Table.EmptyRow
                          message="No holdings match the selected filter."
                          colSpan={7}
                        />
                      ) : (
                        filteredCompareRows.map((row, idx) => (
                          <Table.Row
                            key={`${row.symbol}-${row.change}-${idx}`}
                            className={
                              row.change === "added"
                                ? "bg-emerald-50/40 dark:bg-emerald-900/10"
                                : row.change === "removed"
                                ? "bg-red-50/40 dark:bg-red-900/10"
                                : ""
                            }
                          >
                            <Table.Cell>
                              <Link
                                href={`/security/${row.symbol}`}
                                className="font-mono font-semibold text-[var(--ds-text-primary)] hover:underline hover:text-[var(--ds-text-accent)]"
                              >
                                {row.symbol}
                              </Link>
                            </Table.Cell>
                            <Table.Cell className="max-w-[200px] truncate">
                              {row.company_name || "—"}
                            </Table.Cell>
                            <Table.Cell>
                              <ChangeBadge change={row.change} />
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {row.shares_a !== null ? formatShares(row.shares_a) : "—"}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {row.shares_b !== null ? formatShares(row.shares_b) : "—"}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums font-medium">
                              {row.shares_delta !== null ? (
                                <span
                                  className={
                                    row.shares_delta > 0
                                      ? "text-[var(--ds-financial-gain)]"
                                      : row.shares_delta < 0
                                      ? "text-[var(--ds-financial-loss)]"
                                      : "text-[var(--ds-text-muted)]"
                                  }
                                >
                                  {formatDelta(row.shares_delta)}
                                </span>
                              ) : (
                                <span className="text-[var(--ds-text-muted)]">—</span>
                              )}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPct(row.weight_pct_b)}
                            </Table.Cell>
                          </Table.Row>
                        ))
                      )}
                    </Table.Body>
                  </Table.Table>
                </Table>
              </div>
              <div className="border-t border-[var(--ds-border-default)] px-4 py-3">
                <p className="text-xs text-[var(--ds-text-muted)]">
                  Showing {filteredCompareRows.length} of {compareResult.data.length} holdings
                  {compareFilter !== "all" && ` · filtered: ${compareFilter}`}
                </p>
              </div>
            </>
          )}
        </Card>
      )}

      {/* Weekly Summary view */}
      {mode === "weekly" && (
        <Card className="mt-6" aria-label="Weekly Summary">
          <WeeklyDigest etfSymbol={selectedEtf} accessToken={accessToken} />
        </Card>
      )}

      {/* Changelog view */}
      {mode === "changelog" && (
        <Card className="mt-6" aria-label="Changelog">
          <ChangelogView etfSymbol={selectedEtf} accessToken={accessToken} />
        </Card>
      )}

      {/* Drill-down panels (rendered at root so they overlay the full page) */}
      {chartPanel && (
        <HoldingTimeSeriesChart
          etfSymbol={chartPanel.etf}
          securitySymbol={chartPanel.symbol}
          accessToken={accessToken}
          onClose={() => setChartPanel(null)}
        />
      )}

      {crossEtfPanel && (
        <CrossEtfView
          securitySymbol={crossEtfPanel}
          accessToken={accessToken}
          onClose={() => setCrossEtfPanel(null)}
        />
      )}
    </PageShell>
  );
}

export default function EtfHoldingsPage() {
  const { isPro } = useSubscription();

  if (!isPro) {
    return (
      <PageShell variant="detail">
        <PaywallOverlay reason="free-tier" featureName="ETF Holdings" />
      </PageShell>
    );
  }

  return (
    <RequireAuth
      redirectPath="/etf-holdings"
      title="ETF Holdings"
      description="ETF holdings snapshots and compare mode require a logged-in account."
    >
      <EtfHoldingsPageContent />
    </RequireAuth>
  );
}
