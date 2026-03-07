"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import { apiGet } from "@/lib/apiClient";

type GroupDimension =
  | "sector"
  | "gics_industry"
  | "security_type"
  | "fi_type"
  | "rate_type"
  | "seniority"
  | "exchange"
  | "sp_rating_bucket"
  | "benchmark_type";

type GroupRow = {
  group_value: string;
  count: number;
  avg_cy: number | null;
  avg_ytw: number | null;
  avg_last: number | null;
  avg_par_stripped_pct: number | null;
  total_market_cap: number | null;
};

type GroupsResponse = {
  group_by: GroupDimension;
  data: GroupRow[];
};

type SortKey = keyof GroupRow;
type SortDirection = "asc" | "desc";

const GROUP_DIMENSIONS: { value: GroupDimension; label: string }[] = [
  { value: "sector", label: "Sector" },
  { value: "gics_industry", label: "GICS Industry" },
  { value: "security_type", label: "Security Type" },
  { value: "fi_type", label: "FI Type" },
  { value: "rate_type", label: "Rate Type" },
  { value: "seniority", label: "Seniority" },
  { value: "exchange", label: "Exchange" },
  { value: "sp_rating_bucket", label: "S&P Rating Bucket" },
  { value: "benchmark_type", label: "Benchmark Type" },
];

const percentFormatter = new Intl.NumberFormat("en-US", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const priceFormatter = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

function formatPercent(value: number | null): string {
  return value == null ? "—" : `${percentFormatter.format(value)}%`;
}

function formatPrice(value: number | null): string {
  return value == null ? "—" : priceFormatter.format(value);
}

function formatMarketCap(value: number | null): string {
  if (value == null) return "—";
  const absValue = Math.abs(value);
  if (absValue >= 1_000_000_000_000) return `$${(value / 1_000_000_000_000).toFixed(2)}T`;
  if (absValue >= 1_000_000_000) return `$${(value / 1_000_000_000).toFixed(1)}B`;
  if (absValue >= 1_000_000) return `$${(value / 1_000_000).toFixed(1)}M`;
  return priceFormatter.format(value);
}

function formatSortIndicator(active: boolean, direction: SortDirection): string {
  if (!active) return "";
  return direction === "asc" ? " ↑" : " ↓";
}

export default function GroupsPage() {
  const router = useRouter();
  const [groupBy, setGroupBy] = useState<GroupDimension>("sector");
  const [rows, setRows] = useState<GroupRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortKey, setSortKey] = useState<SortKey>("count");
  const [sortDirection, setSortDirection] = useState<SortDirection>("desc");

  useEffect(() => {
    setLoading(true);
    setError(null);
    apiGet<GroupsResponse>(`/api/groups?by=${encodeURIComponent(groupBy)}`)
      .then((response) => setRows(response.data))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [groupBy]);

  const sortedRows = useMemo(() => {
    const next = [...rows];
    next.sort((left, right) => {
      const leftValue = left[sortKey];
      const rightValue = right[sortKey];

      if (leftValue == null && rightValue == null) return 0;
      if (leftValue == null) return 1;
      if (rightValue == null) return -1;

      if (typeof leftValue === "string" && typeof rightValue === "string") {
        const comparison = leftValue.localeCompare(rightValue);
        return sortDirection === "asc" ? comparison : -comparison;
      }

      const comparison = Number(leftValue) - Number(rightValue);
      return sortDirection === "asc" ? comparison : -comparison;
    });
    return next;
  }, [rows, sortDirection, sortKey]);

  function onSort(nextSortKey: SortKey) {
    if (sortKey === nextSortKey) {
      setSortDirection((current) => (current === "asc" ? "desc" : "asc"));
      return;
    }
    setSortKey(nextSortKey);
    setSortDirection(nextSortKey === "group_value" ? "asc" : "desc");
  }

  function onDimensionChange(value: GroupDimension) {
    setGroupBy(value);
    setSortKey("count");
    setSortDirection("desc");
  }

  function onRowClick(row: GroupRow) {
    const params = new URLSearchParams({ [groupBy]: row.group_value });
    router.push(`/screener?${params.toString()}`);
  }

  return (
    <main className="mx-auto max-w-7xl px-4 py-6">
      <div className="mb-6">
        <h1 className="text-2xl font-semibold text-slate-100">Groups</h1>
        <p className="mt-1 text-sm text-slate-500">
          Aggregate preferred-stock metrics by classification, rating bucket, or benchmark.
        </p>
      </div>

      <section className="mb-6 rounded-xl border border-slate-700 bg-slate-900 px-4 py-4">
        <div className="grid gap-4 md:grid-cols-[220px_1fr] md:items-end">
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Group by
            </span>
            <select
              value={groupBy}
              onChange={(event) => onDimensionChange(event.target.value as GroupDimension)}
              className="rounded-md border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              {GROUP_DIMENSIONS.map((dimension) => (
                <option key={dimension.value} value={dimension.value}>
                  {dimension.label}
                </option>
              ))}
            </select>
          </label>

          <p className="text-sm text-slate-500">
            Click a row to open the screener filtered to that group.
          </p>
        </div>
      </section>

      {loading && (
        <section className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5">
          <div className="animate-pulse space-y-3">
            {Array.from({ length: 8 }).map((_, idx) => (
              <div key={idx} className="h-10 rounded bg-slate-800" />
            ))}
          </div>
        </section>
      )}

      {!loading && error && (
        <section className="rounded-xl border border-red-700 bg-red-950/30 px-6 py-5">
          <p className="text-sm text-red-300">Failed to load groups: {error}</p>
        </section>
      )}

      {!loading && !error && (
        <section className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-slate-300">Groups Table</h2>
              <p className="mt-0.5 text-xs text-slate-500">
                {sortedRows.length} groups loaded for {GROUP_DIMENSIONS.find((item) => item.value === groupBy)?.label}.
              </p>
            </div>
          </div>

          {sortedRows.length === 0 ? (
            <p className="text-sm text-slate-500">No grouped data found for the selected dimension.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[860px] text-sm">
                <thead>
                  <tr className="border-b border-slate-700 text-xs text-slate-500">
                    <th className="pb-2 pr-4 text-left font-medium">
                      <button type="button" onClick={() => onSort("group_value")} className="hover:text-slate-300">
                        Group{formatSortIndicator(sortKey === "group_value", sortDirection)}
                      </button>
                    </th>
                    <th className="pb-2 pr-4 text-right font-medium">
                      <button type="button" onClick={() => onSort("count")} className="hover:text-slate-300">
                        Count{formatSortIndicator(sortKey === "count", sortDirection)}
                      </button>
                    </th>
                    <th className="pb-2 pr-4 text-right font-medium">
                      <button type="button" onClick={() => onSort("avg_cy")} className="hover:text-slate-300">
                        Avg CY{formatSortIndicator(sortKey === "avg_cy", sortDirection)}
                      </button>
                    </th>
                    <th className="pb-2 pr-4 text-right font-medium">
                      <button type="button" onClick={() => onSort("avg_ytw")} className="hover:text-slate-300">
                        Avg YTW{formatSortIndicator(sortKey === "avg_ytw", sortDirection)}
                      </button>
                    </th>
                    <th className="pb-2 pr-4 text-right font-medium">
                      <button type="button" onClick={() => onSort("avg_last")} className="hover:text-slate-300">
                        Avg Last Price{formatSortIndicator(sortKey === "avg_last", sortDirection)}
                      </button>
                    </th>
                    <th className="pb-2 pr-4 text-right font-medium">
                      <button type="button" onClick={() => onSort("avg_par_stripped_pct")} className="hover:text-slate-300">
                        Avg Par Stripped %{formatSortIndicator(sortKey === "avg_par_stripped_pct", sortDirection)}
                      </button>
                    </th>
                    <th className="pb-2 text-right font-medium">
                      <button type="button" onClick={() => onSort("total_market_cap")} className="hover:text-slate-300">
                        Total Market Cap{formatSortIndicator(sortKey === "total_market_cap", sortDirection)}
                      </button>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {sortedRows.map((row) => (
                    <tr
                      key={`${groupBy}:${row.group_value}`}
                      className="cursor-pointer border-b border-slate-800 last:border-0 hover:bg-slate-800/40"
                      onClick={() => onRowClick(row)}
                    >
                      <td className="py-3 pr-4 font-medium text-slate-100">{row.group_value}</td>
                      <td className="py-3 pr-4 text-right text-slate-300">{row.count.toLocaleString("en-US")}</td>
                      <td className="py-3 pr-4 text-right text-slate-300">{formatPercent(row.avg_cy)}</td>
                      <td className="py-3 pr-4 text-right text-slate-300">{formatPercent(row.avg_ytw)}</td>
                      <td className="py-3 pr-4 text-right text-slate-300">{formatPrice(row.avg_last)}</td>
                      <td className="py-3 pr-4 text-right text-slate-300">{formatPercent(row.avg_par_stripped_pct)}</td>
                      <td className="py-3 text-right text-slate-300">{formatMarketCap(row.total_market_cap)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </main>
  );
}
