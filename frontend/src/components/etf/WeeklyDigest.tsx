"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { Skeleton } from "@/components/ui";
import type { ChangelogResponse } from "@/components/etf/etfTypes";
import {
  formatDeltaCompact,
  formatSharesCompact,
} from "@/components/etf/etfFormatters";

const PAGE_LIMIT = 5;

export default function WeeklyDigest({
  etfSymbol,
  accessToken,
}: {
  etfSymbol: string;
  accessToken: string | undefined;
}) {
  const [entries, setEntries] = useState<ChangelogResponse["entries"]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [apiOffset, setApiOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
          exclude_cash: "true",
        });
        const res = await apiGet<ChangelogResponse>(
          `/api/etf-holdings/${encodeURIComponent(etfSymbol)}/changelog?${qs.toString()}`,
          { headers: buildAuthHeaders(accessToken) },
        );
        const chunk = res.entries ?? [];
        setHasMore(Boolean(res.has_more));
        setApiOffset(fromOffset + chunk.length);
        setEntries((prev) => (append ? [...prev, ...chunk] : chunk));
      } catch {
        setError("Failed to load weekly summary.");
        if (!append) setEntries([]);
      } finally {
        setLoading(false);
        setLoadingMore(false);
      }
    },
    [accessToken, etfSymbol],
  );

  useEffect(() => {
    if (!accessToken) return;
    setApiOffset(0);
    void loadPage(0, false);
  }, [accessToken, etfSymbol, loadPage]);

  if (loading && entries.length === 0) {
    return (
      <div className="p-6 space-y-4">
        <Skeleton className="h-24 w-full rounded-lg" />
        <Skeleton className="h-32 w-full rounded-lg" />
      </div>
    );
  }

  if (error && entries.length === 0) {
    return <div className="p-6 text-[var(--ds-financial-loss)]">{error}</div>;
  }

  if (entries.length === 0) {
    return (
      <div className="p-8 text-center text-[var(--ds-text-muted)]">
        No weekly activity data available.
      </div>
    );
  }

  const totals = entries.reduce(
    (acc, e) => ({
      added: acc.added + e.summary.added_count,
      removed: acc.removed + e.summary.removed_count,
      increased: acc.increased + (e.summary.increased_shares ?? e.summary.increased_count),
      decreased: acc.decreased + (e.summary.decreased_shares ?? e.summary.decreased_count),
    }),
    { added: 0, removed: 0, increased: 0, decreased: 0 },
  );
  const hasShareData = entries.some((e) => e.summary.increased_shares !== undefined);

  type Mover = { symbol: string; company_name: string; shares_delta: number; date: string };
  const seenMovers = new Map<string, Mover>();
  for (const entry of entries) {
    for (const inc of entry.top_increases) {
      if (inc.shares_delta == null) continue;
      const key = inc.symbol;
      const existing = seenMovers.get(key);
      if (!existing || Math.abs(inc.shares_delta) > Math.abs(existing.shares_delta)) {
        seenMovers.set(key, {
          symbol: inc.symbol,
          company_name: inc.company_name,
          shares_delta: inc.shares_delta,
          date: entry.date,
        });
      }
    }
    for (const dec of entry.top_decreases) {
      if (dec.shares_delta == null) continue;
      const key = dec.symbol;
      const existing = seenMovers.get(key);
      if (!existing || Math.abs(dec.shares_delta) > Math.abs(existing.shares_delta)) {
        seenMovers.set(key, {
          symbol: dec.symbol,
          company_name: dec.company_name,
          shares_delta: dec.shares_delta,
          date: entry.date,
        });
      }
    }
  }
  const topMovers = [...seenMovers.values()].sort((a, b) => Math.abs(b.shares_delta) - Math.abs(a.shares_delta)).slice(0, 20);

  const dateRange =
    entries.length > 0
      ? `${entries[entries.length - 1].prev_date} – ${entries[0].date}`
      : "";

  const spark = entries
    .slice()
    .reverse()
    .slice(-8)
    .map((e) => {
      const inc = e.summary.increased_shares ?? e.summary.increased_count;
      const dec = e.summary.decreased_shares ?? e.summary.decreased_count;
      return inc - dec;
    });
  const sparkMax = Math.max(1, ...spark.map((n) => Math.abs(n)));

  return (
    <div className="p-5 space-y-5">
      <div>
        <p className="text-xs text-[var(--ds-text-muted)]">Rolling window · {dateRange}</p>
      </div>

      {spark.length > 1 && (
        <div className="rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] p-3">
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
            Net activity (last {spark.length} days)
          </p>
          <div className="flex h-12 items-end gap-0.5">
            {spark.map((v, i) => (
              <div
                key={i}
                className={`flex-1 rounded-sm ${
                  v >= 0 ? "bg-[var(--ds-financial-gain)]" : "bg-[var(--ds-financial-loss)]"
                }`}
                style={{ height: `${(Math.abs(v) / sparkMax) * 100}%`, minHeight: "4px" }}
                title={String(v)}
              />
            ))}
          </div>
        </div>
      )}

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

      <div>
        <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
          Daily activity
        </p>
        <div className="space-y-2">
          {[...entries].reverse().map((entry) => {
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

      {hasMore && (
        <div className="flex justify-center">
          <button
            type="button"
            onClick={() => void loadPage(apiOffset, true)}
            disabled={loadingMore}
            className="rounded-md border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] px-4 py-2 text-sm font-medium text-[var(--ds-text-primary)] hover:bg-[var(--ds-border-muted)] disabled:opacity-50"
          >
            {loadingMore ? "Loading…" : "Load earlier weeks"}
          </button>
        </div>
      )}

      {topMovers.length > 0 && (
        <div>
          <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
            Biggest movers (loaded window)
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
