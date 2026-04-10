"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useSession } from "next-auth/react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import {
  Button,
  Card,
  EmptyState,
  PageShell,
  Skeleton,
} from "@/components/ui";
import PaywallOverlay from "@/components/PaywallOverlay";
import RequireAuth from "@/components/RequireAuth";
import { useSubscription } from "@/hooks/useSubscription";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type SorterResultItem = {
  id: number;
  security_id: number;
  symbol: string;
  company_name: string;
  sorter_id: string;
  sorter_family: string;
  sorter_label: string;
  confidence: "high" | "medium" | "low";
  metadata: Record<string, unknown> | null;
  detected_at: string;
  expires_at: string | null;
};

type SorterListResponse = {
  total: number;
  limit: number;
  offset: number;
  results: SorterResultItem[];
};

// ---------------------------------------------------------------------------
// Category definitions — plain English, trader-first language
// ---------------------------------------------------------------------------

type CategoryDef = {
  id: string;        // API family value (or "all")
  name: string;      // Short display name
  what: string;      // One-line plain English: "what you're looking at"
  colorClass: string;
  dotClass: string;
  borderClass: string;
};

const CATEGORIES: CategoryDef[] = [
  {
    id: "all",
    name: "All Signals",
    what: "Every security currently flagged across all categories.",
    colorClass: "text-[var(--ds-text-primary)]",
    dotClass: "bg-[var(--ds-text-secondary)]",
    borderClass: "border-[var(--ds-border-card)]",
  },
  {
    id: "lifecycle",
    name: "New IPOs",
    what: "Preferreds and baby bonds that started trading within the last 30 days.",
    colorClass: "text-[var(--ds-text-secondary)]",
    dotClass: "bg-[var(--ds-text-secondary)]",
    borderClass: "border-[var(--ds-border-card)]",
  },
  {
    id: "behavioral",
    name: "Price Activity",
    what: "Unusual buying or selling pressure, range-bound chop, or abnormal price moves.",
    colorClass: "text-[var(--ds-status-info)]",
    dotClass: "bg-[var(--ds-status-info)]",
    borderClass: "border-[var(--ds-status-info)]",
  },
  {
    id: "event_driven",
    name: "News & Filings",
    what: "Volume spikes tied to recent news or SEC filings — and spikes with no apparent news.",
    colorClass: "text-[var(--ds-status-warning)]",
    dotClass: "bg-[var(--ds-status-warning)]",
    borderClass: "border-[var(--ds-status-warning)]",
  },
  {
    id: "relative_value",
    name: "Relative Value",
    what: "Same-issuer divergence, yield dislocations, or ETF flow vs. price mismatches.",
    colorClass: "text-[var(--ds-status-success)]",
    dotClass: "bg-[var(--ds-status-success)]",
    borderClass: "border-[var(--ds-status-success)]",
  },
  {
    id: "preferred_specific",
    name: "Pref Signals",
    what: "Ex-dividend behavior, rate-sensitive moves, and credit stress in preferreds.",
    colorClass: "text-[var(--ds-text-accent)]",
    dotClass: "bg-[var(--ds-text-accent)]",
    borderClass: "border-[var(--ds-text-accent)]",
  },
];

const SORTERS_NO_CONFIDENCE = new Set(["new_ipo"]);
const DEFAULT_VISIBLE_ROWS = 20;
const PAGE_SIZE = 200;

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function getCategoryDef(familyId: string): CategoryDef {
  return CATEGORIES.find((c) => c.id === familyId) ?? CATEGORIES[0];
}

function formatFrequency(freq: unknown): string {
  if (freq === null || freq === undefined) return "—";
  const map: Record<number, string> = {
    1: "Annual",
    2: "Semi-annual",
    4: "Quarterly",
    12: "Monthly",
  };
  return map[Number(freq)] ?? String(freq);
}

function confidenceClass(confidence: string): string {
  if (confidence === "high")
    return "text-[var(--ds-status-success)] bg-[color-mix(in_srgb,var(--ds-status-success)_12%,transparent)]";
  if (confidence === "medium")
    return "text-[var(--ds-status-warning)] bg-[color-mix(in_srgb,var(--ds-status-warning)_12%,transparent)]";
  return "text-[var(--ds-text-secondary)] bg-[var(--ds-bg-card-elevated)]";
}

// ---------------------------------------------------------------------------
// Category selector — each option is a card that doubles as a filter button
// ---------------------------------------------------------------------------

function CategorySelector({
  counts,
  selected,
  onSelect,
}: {
  counts: Record<string, number>;
  selected: string;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="grid gap-2 grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 mb-6">
      {CATEGORIES.map((cat) => {
        const count = cat.id === "all"
          ? Object.values(counts).reduce((a, b) => a + b, 0)
          : (counts[cat.id] ?? 0);
        const isActive = selected === cat.id;
        const hasSignals = count > 0;

        return (
          <button
            key={cat.id}
            onClick={() => onSelect(cat.id)}
            className={[
              "relative text-left rounded-xl border-2 px-3 py-3 transition-all",
              isActive
                ? `${cat.borderClass} bg-[var(--ds-bg-card)]`
                : "border-transparent bg-[var(--ds-bg-card)] hover:border-[var(--ds-border-card)]",
              !hasSignals && cat.id !== "all" ? "opacity-50" : "",
            ].join(" ")}
          >
            {/* Color dot */}
            <span
              className={`inline-block h-2 w-2 rounded-full mb-2 ${cat.dotClass}`}
            />
            {/* Name + count */}
            <div className="flex items-baseline gap-1.5 flex-wrap">
              <span className={`text-sm font-semibold ${isActive ? cat.colorClass : "text-[var(--ds-text-primary)]"}`}>
                {cat.name}
              </span>
              {hasSignals && (
                <span className={`text-xs font-mono font-bold ${cat.colorClass}`}>
                  {count}
                </span>
              )}
            </div>
            {/* Plain English description */}
            <p className="mt-0.5 text-[11px] leading-snug text-[var(--ds-text-secondary)]">
              {cat.what}
            </p>
          </button>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// IPO table
// ---------------------------------------------------------------------------

function IpoTableHeader() {
  return (
    <thead>
      <tr className="text-left">
        {["Ticker", "Age", "Par", "Coupon", "Seniority", "Frequency"].map((h) => (
          <th
            key={h}
            className="pb-2 pr-4 text-xs font-medium text-[var(--ds-text-secondary)] uppercase tracking-wide whitespace-nowrap"
          >
            {h}
          </th>
        ))}
      </tr>
    </thead>
  );
}

function IpoSorterRow({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};
  const daysSince =
    typeof m.days_since_ipo === "number" ? `${m.days_since_ipo}d` : "—";
  const par = typeof m.par === "number" ? `$${m.par.toFixed(2)}` : "—";
  const coupon =
    typeof m.coupon === "number" ? `${m.coupon.toFixed(3)}%` : "—";
  const seniority = typeof m.seniority === "string" ? m.seniority : "—";
  const frequency = formatFrequency(m.frequency);

  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <td className="py-2 pr-4 whitespace-nowrap">
        <Link
          href={`/security/${item.symbol}`}
          className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline text-sm"
        >
          {item.symbol}
        </Link>
      </td>
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">
        {daysSince}
      </td>
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">
        {par}
      </td>
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">
        {coupon}
      </td>
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] whitespace-nowrap">
        {seniority}
      </td>
      <td className="py-2 text-sm text-[var(--ds-text-secondary)] whitespace-nowrap">
        {frequency}
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Generic row (Phase 2+ sorters)
// ---------------------------------------------------------------------------

function GenericSorterRow({ item }: { item: SorterResultItem }) {
  const showConfidence = !SORTERS_NO_CONFIDENCE.has(item.sorter_id);
  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <td className="py-2 pr-3 whitespace-nowrap">
        <Link
          href={`/security/${item.symbol}`}
          className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline text-sm"
        >
          {item.symbol}
        </Link>
      </td>
      <td className="py-2 pr-3 text-sm text-[var(--ds-text-secondary)]">—</td>
      {showConfidence && (
        <td className="py-2 whitespace-nowrap">
          <span
            className={`inline-flex items-center rounded-full px-2 py-0.5 text-xs font-medium ${confidenceClass(item.confidence)}`}
          >
            {item.confidence}
          </span>
        </td>
      )}
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Signal card — one per active sorter_id
// ---------------------------------------------------------------------------

function SignalCard({
  sorterId,
  sorterLabel,
  family,
  items,
}: {
  sorterId: string;
  sorterLabel: string;
  family: string;
  items: SorterResultItem[];
}) {
  const [expanded, setExpanded] = useState(false);
  const displayed = expanded ? items : items.slice(0, DEFAULT_VISIBLE_ROWS);
  const isIpo = sorterId === "new_ipo";
  const hasMore = items.length > DEFAULT_VISIBLE_ROWS;
  const cat = getCategoryDef(family);

  return (
    <Card className="p-0 overflow-hidden flex flex-col">
      {/* Header */}
      <div className={`px-4 pt-4 pb-3 border-b border-[var(--ds-border-card)] border-l-4 ${cat.borderClass}`}>
        <div className="flex items-center justify-between gap-3">
          <div className="min-w-0">
            <h3 className="font-semibold text-[var(--ds-text-primary)] text-sm">
              {sorterLabel}
            </h3>
            <p className="text-xs text-[var(--ds-text-secondary)] mt-0.5 leading-snug">
              {cat.what}
            </p>
          </div>
          <span className="text-sm font-mono font-bold shrink-0" style={{ color: `var(--ds-text-secondary)` }}>
            {items.length}
          </span>
        </div>
      </div>

      {/* Scrollable table */}
      <div className="px-4 py-2 overflow-x-auto">
        <table className="min-w-max w-full">
          {isIpo && <IpoTableHeader />}
          <tbody>
            {displayed.map((item) =>
              isIpo ? (
                <IpoSorterRow key={item.id} item={item} />
              ) : (
                <GenericSorterRow key={item.id} item={item} />
              )
            )}
          </tbody>
        </table>
        {hasMore && (
          <button
            onClick={() => setExpanded((v) => !v)}
            className="mt-1 mb-1 text-xs text-[var(--ds-text-accent)] hover:underline"
          >
            {expanded ? "Show fewer" : `Show all ${items.length}`}
          </button>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Main content
// ---------------------------------------------------------------------------

function StocksortersContent() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  const [activeCategory, setActiveCategory] = useState("all");
  const [results, setResults] = useState<SorterResultItem[]>([]);
  const [allResults, setAllResults] = useState<SorterResultItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);

  // Always fetch all results — filtering happens client-side so the category
  // selector can show live counts for every category simultaneously.
  const fetchResults = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiGet<SorterListResponse>(
        `/api/stocksorters?limit=${PAGE_SIZE}&offset=0`,
        { headers: buildAuthHeaders(accessToken) }
      );
      setAllResults(data.results);
      setLastRefreshed(new Date());
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load sorter results."
      );
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    fetchResults();
  }, [fetchResults]);

  // Client-side filter
  const filtered =
    activeCategory === "all"
      ? allResults
      : allResults.filter((r) => r.sorter_family === activeCategory);

  // Counts per family for the category selector badges
  const counts = allResults.reduce<Record<string, number>>((acc, r) => {
    acc[r.sorter_family] = (acc[r.sorter_family] ?? 0) + 1;
    return acc;
  }, {});

  // Group filtered results by sorter_id
  const grouped = filtered.reduce<Record<string, SorterResultItem[]>>(
    (acc, item) => {
      (acc[item.sorter_id] ||= []).push(item);
      return acc;
    },
    {}
  );
  const sorterIds = Object.keys(grouped);

  return (
    <PageShell>
      {/* ── Hero ── */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-[var(--ds-text-primary)]">
          Stocksorters
        </h1>
        <p className="mt-1 text-[var(--ds-text-secondary)] text-sm max-w-2xl">
          Preferred stocks and baby bonds automatically grouped by what they&apos;re doing right now — new listings, price activity, news-driven moves, and more.
          Select a category below to focus.
        </p>
        <div className="flex items-center gap-4 mt-3 flex-wrap">
          <span className="text-xs text-[var(--ds-text-secondary)]">
            {loading
              ? "Scanning…"
              : `${allResults.length} active signal${allResults.length !== 1 ? "s" : ""}${
                  lastRefreshed
                    ? ` · Refreshed ${lastRefreshed.toLocaleTimeString()}`
                    : ""
                }`}
          </span>
          <Button variant="ghost" size="sm" onClick={fetchResults} disabled={loading}>
            Refresh
          </Button>
        </div>
      </div>

      {/* ── Category selector ── */}
      <CategorySelector
        counts={counts}
        selected={activeCategory}
        onSelect={setActiveCategory}
      />

      {/* ── Error ── */}
      {error && (
        <div className="rounded-lg border border-[var(--ds-status-error)] bg-[var(--ds-bg-card)] px-4 py-3 text-sm text-[var(--ds-status-error)] mb-4">
          {error}
        </div>
      )}

      {/* ── Results ── */}
      {loading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-48 rounded-xl" />
          ))}
        </div>
      ) : sorterIds.length === 0 ? (
        <EmptyState
          title={
            activeCategory === "all"
              ? "No active signals right now"
              : `No ${CATEGORIES.find((c) => c.id === activeCategory)?.name ?? activeCategory} signals right now`
          }
          description={
            activeCategory !== "all"
              ? "Try switching to 'All Signals' to see what's currently active."
              : "Signals update daily for new IPOs, and every 5 minutes during market hours for price and event categories."
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {sorterIds.map((sid) => {
            const items = grouped[sid];
            const first = items[0];
            const isWide = sid === "new_ipo";
            return (
              <div key={sid} className={isWide ? "col-span-full" : ""}>
                <SignalCard
                  sorterId={sid}
                  sorterLabel={first.sorter_label}
                  family={first.sorter_family}
                  items={items}
                />
              </div>
            );
          })}
        </div>
      )}
    </PageShell>
  );
}

// ---------------------------------------------------------------------------
// Tier gate
// ---------------------------------------------------------------------------

function StocksortersGated() {
  const { isPro } = useSubscription();
  if (!isPro) {
    return <PaywallOverlay reason="free-tier" featureName="Stocksorters" />;
  }
  return <StocksortersContent />;
}

// ---------------------------------------------------------------------------
// Page export
// ---------------------------------------------------------------------------

export default function StocksortersPage() {
  return (
    <RequireAuth
      redirectPath="/stocksorters"
      title="Stocksorters"
      description="Sign in to access Stocksorters signals."
    >
      <StocksortersGated />
    </RequireAuth>
  );
}
