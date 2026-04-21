"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { Badge, Skeleton } from "@/components/ui";
import type { ChangelogDayEntry, ChangelogResponse, ChangelogSecurityEntry } from "@/components/etf/etfTypes";
import { formatDeltaCompact, formatSharesCompact } from "@/components/etf/etfFormatters";

const PAGE_LIMIT = 10;

function ChangelogSection({
  title,
  entries,
  showDelta,
}: {
  title: string;
  entries: ChangelogSecurityEntry[];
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
                  e.shares_delta > 0 ? "text-[var(--ds-financial-gain)]" : "text-[var(--ds-financial-loss)]"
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

function ChangelogDay({
  entry,
  expanded,
  onToggle,
}: {
  entry: ChangelogDayEntry;
  expanded: boolean;
  onToggle: () => void;
}) {
  const s = entry.summary;
  const totalChanges = s.added_count + s.removed_count + s.increased_count + s.decreased_count;

  return (
    <div>
      <button
        type="button"
        onClick={onToggle}
        className="flex w-full items-center justify-between px-5 py-3 text-left transition-colors hover:bg-[var(--ds-bg-card-elevated)]"
      >
        <div className="flex items-center gap-3">
          <span className="font-medium text-[var(--ds-text-primary)]">{entry.date}</span>
          <span className="text-xs text-[var(--ds-text-muted)]">vs {entry.prev_date}</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="hidden gap-1.5 sm:flex">
            {s.added_count > 0 && <Badge variant="gain">+{s.added_count} added</Badge>}
            {s.removed_count > 0 && <Badge variant="loss">−{s.removed_count} removed</Badge>}
            {s.increased_count > 0 && (
              <span className="text-xs text-[var(--ds-financial-gain)]">↑{s.increased_count}</span>
            )}
            {s.decreased_count > 0 && (
              <span className="text-xs text-[var(--ds-financial-loss)]">↓{s.decreased_count}</span>
            )}
          </div>
          <span className="text-xs text-[var(--ds-text-muted)] sm:hidden">{totalChanges} changes</span>
          <span className="text-sm text-[var(--ds-text-muted)]">{expanded ? "▲" : "▼"}</span>
        </div>
      </button>

      {expanded && (
        <div className="space-y-4 bg-[var(--ds-bg-card-elevated)]/30 px-5 pb-4">
          {entry.added.length > 0 && (
            <ChangelogSection title="Added" entries={entry.added} showDelta={false} />
          )}
          {entry.removed.length > 0 && (
            <ChangelogSection title="Removed" entries={entry.removed} showDelta={false} />
          )}
          {entry.top_increases.length > 0 && (
            <ChangelogSection title="Top Increases" entries={entry.top_increases} showDelta />
          )}
          {entry.top_decreases.length > 0 && (
            <ChangelogSection title="Top Decreases" entries={entry.top_decreases} showDelta />
          )}
          {totalChanges === 0 && (
            <p className="py-2 text-sm text-[var(--ds-text-muted)]">No changes on this day.</p>
          )}
        </div>
      )}
    </div>
  );
}

export default function ChangelogView({
  etfSymbol,
  accessToken,
}: {
  etfSymbol: string;
  accessToken: string | undefined;
}) {
  const [entries, setEntries] = useState<ChangelogDayEntry[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [apiOffset, setApiOffset] = useState(0);
  const [excludeCash, setExcludeCash] = useState(true);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedDays, setExpandedDays] = useState<Set<string>>(new Set());

  const loadPage = useCallback(
    async (fromOffset: number, append: boolean) => {
      if (!accessToken) return;
      if (append) setLoadingMore(true);
      else setLoading(true);
      setError(null);
      try {
        const qs = new URLSearchParams({
          limit: String(PAGE_LIMIT),
          offset: String(fromOffset),
          exclude_cash: excludeCash ? "true" : "false",
        });
        const res = await apiGet<ChangelogResponse>(
          `/api/etf-holdings/${encodeURIComponent(etfSymbol)}/changelog?${qs.toString()}`,
          { headers: buildAuthHeaders(accessToken) },
        );
        const chunk = res.entries ?? [];
        setHasMore(Boolean(res.has_more));
        setApiOffset(fromOffset + chunk.length);
        setEntries((prev) => (append ? [...prev, ...chunk] : chunk));
        if (!append) setExpandedDays(new Set());
      } catch {
        setError("Failed to load changelog.");
        if (!append) setEntries([]);
      } finally {
        setLoading(false);
        setLoadingMore(false);
      }
    },
    [accessToken, etfSymbol, excludeCash],
  );

  useEffect(() => {
    if (!accessToken) return;
    setApiOffset(0);
    void loadPage(0, false);
  }, [accessToken, etfSymbol, excludeCash, loadPage]);

  function toggleDay(date: string) {
    setExpandedDays((prev) => {
      const next = new Set(prev);
      if (next.has(date)) next.delete(date);
      else next.add(date);
      return next;
    });
  }

  if (loading && entries.length === 0) {
    return (
      <div className="p-6 space-y-3">
        {[1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-12 w-full rounded-lg" />
        ))}
      </div>
    );
  }

  if (error && entries.length === 0) {
    return <div className="p-6 text-[var(--ds-financial-loss)]">{error}</div>;
  }

  if (entries.length === 0) {
    return (
      <div className="p-8 text-center text-[var(--ds-text-muted)]">
        No changelog entries available (need at least 2 snapshots).
      </div>
    );
  }

  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--ds-border-default)] px-5 py-3">
        <p className="text-xs text-[var(--ds-text-muted)]">
          {excludeCash ? "Cash-equivalent rows excluded from change lists." : "Including cash-equivalent rows."}
        </p>
        <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--ds-text-secondary)]">
          <input
            type="checkbox"
            className="rounded border-[var(--ds-border-default)]"
            checked={excludeCash}
            onChange={(e) => setExcludeCash(e.target.checked)}
          />
          Hide cash
        </label>
      </div>
      <div className="divide-y divide-[var(--ds-border-default)]">
        {entries.map((entry) => (
          <ChangelogDay
            key={`${entry.date}~${entry.prev_date}`}
            entry={entry}
            expanded={expandedDays.has(entry.date)}
            onToggle={() => toggleDay(entry.date)}
          />
        ))}
      </div>
      {hasMore && (
        <div className="flex justify-center border-t border-[var(--ds-border-default)] p-4">
          <button
            type="button"
            onClick={() => void loadPage(apiOffset, true)}
            disabled={loadingMore}
            className="rounded-md border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] px-4 py-2 text-sm font-medium text-[var(--ds-text-primary)] hover:bg-[var(--ds-border-muted)] disabled:opacity-50"
          >
            {loadingMore ? "Loading…" : "Load more history"}
          </button>
        </div>
      )}
    </div>
  );
}
