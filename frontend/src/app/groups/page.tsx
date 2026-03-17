"use client";

import {
  Card,
  PageHeader,
  PageShell,
  Select,
  Table,
} from "@/components/ui";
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
    <PageShell variant="detail">
      <PageHeader
        title="Groups"
        subtitle="Aggregate preferred-stock metrics by classification, rating bucket, or benchmark."
      />

      <Card className="mb-6 p-4">
        <div className="grid gap-4 md:grid-cols-[220px_1fr] md:items-end">
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">
              Group by
            </span>
            <Select
              value={groupBy}
              onChange={(event) => onDimensionChange(event.target.value as GroupDimension)}
              className="w-full"
            >
              {GROUP_DIMENSIONS.map((dimension) => (
                <option key={dimension.value} value={dimension.value}>
                  {dimension.label}
                </option>
              ))}
            </Select>
          </label>

          <p className="text-sm text-[var(--ds-text-muted)]">
            Click a row to open the screener filtered to that group.
          </p>
        </div>
      </Card>

      {loading && (
        <Card className="p-6">
          <div className="animate-pulse space-y-3">
            {Array.from({ length: 8 }).map((_, idx) => (
              <div key={idx} className="h-10 rounded bg-[var(--ds-bg-card-elevated)]" />
            ))}
          </div>
        </Card>
      )}

      {!loading && error && (
        <Card className="border-[var(--ds-status-error)] bg-red-950/30 p-6">
          <p className="text-sm text-[var(--ds-status-error)]">Failed to load groups: {error}</p>
        </Card>
      )}

      {!loading && !error && (
        <Card className="p-6">
          <div className="mb-4 flex items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-semibold text-[var(--ds-text-primary)]">Groups Table</h2>
              <p className="mt-0.5 text-xs text-[var(--ds-text-muted)]">
                {sortedRows.length} groups loaded for {GROUP_DIMENSIONS.find((item) => item.value === groupBy)?.label}.
              </p>
            </div>
          </div>

          {sortedRows.length === 0 ? (
            <p className="text-sm text-[var(--ds-text-muted)]">No grouped data found for the selected dimension.</p>
          ) : (
            <div className="overflow-x-auto">
            <Table hoverable className="min-w-[860px]">
              <Table.Table>
                <Table.Head>
                  <Table.Row>
                    <Table.HeaderCell>
                      <button
                        type="button"
                        onClick={() => onSort("group_value")}
                        className="text-left font-medium hover:text-[var(--ds-text-primary)] py-2.5"
                      >
                        Group{formatSortIndicator(sortKey === "group_value", sortDirection)}
                      </button>
                    </Table.HeaderCell>
                    <Table.HeaderCell className="text-right">
                      <button
                        type="button"
                        onClick={() => onSort("count")}
                        className="font-medium hover:text-[var(--ds-text-primary)] py-2.5"
                      >
                        Count{formatSortIndicator(sortKey === "count", sortDirection)}
                      </button>
                    </Table.HeaderCell>
                    <Table.HeaderCell className="text-right">
                      <button
                        type="button"
                        onClick={() => onSort("avg_cy")}
                        className="font-medium hover:text-[var(--ds-text-primary)] py-2.5"
                      >
                        Avg CY{formatSortIndicator(sortKey === "avg_cy", sortDirection)}
                      </button>
                    </Table.HeaderCell>
                    <Table.HeaderCell className="text-right">
                      <button
                        type="button"
                        onClick={() => onSort("avg_ytw")}
                        className="font-medium hover:text-[var(--ds-text-primary)] py-2.5"
                      >
                        Avg YTW{formatSortIndicator(sortKey === "avg_ytw", sortDirection)}
                      </button>
                    </Table.HeaderCell>
                    <Table.HeaderCell className="text-right">
                      <button
                        type="button"
                        onClick={() => onSort("avg_last")}
                        className="font-medium hover:text-[var(--ds-text-primary)] py-2.5"
                      >
                        Avg Last Price{formatSortIndicator(sortKey === "avg_last", sortDirection)}
                      </button>
                    </Table.HeaderCell>
                    <Table.HeaderCell className="text-right">
                      <button
                        type="button"
                        onClick={() => onSort("avg_par_stripped_pct")}
                        className="font-medium hover:text-[var(--ds-text-primary)] py-2.5"
                      >
                        Avg Par Stripped %{formatSortIndicator(sortKey === "avg_par_stripped_pct", sortDirection)}
                      </button>
                    </Table.HeaderCell>
                    <Table.HeaderCell className="text-right">
                      <button
                        type="button"
                        onClick={() => onSort("total_market_cap")}
                        className="font-medium hover:text-[var(--ds-text-primary)] py-2.5"
                      >
                        Total Market Cap{formatSortIndicator(sortKey === "total_market_cap", sortDirection)}
                      </button>
                    </Table.HeaderCell>
                  </Table.Row>
                </Table.Head>
                <Table.Body>
                  {sortedRows.map((row) => (
                    <Table.Row
                      key={`${groupBy}:${row.group_value}`}
                      className="cursor-pointer"
                      onClick={() => onRowClick(row)}
                    >
                      <Table.Cell className="font-medium">{row.group_value}</Table.Cell>
                      <Table.Cell className="text-right">{row.count.toLocaleString("en-US")}</Table.Cell>
                      <Table.Cell className="text-right">{formatPercent(row.avg_cy)}</Table.Cell>
                      <Table.Cell className="text-right">{formatPercent(row.avg_ytw)}</Table.Cell>
                      <Table.Cell className="text-right">{formatPrice(row.avg_last)}</Table.Cell>
                      <Table.Cell className="text-right">{formatPercent(row.avg_par_stripped_pct)}</Table.Cell>
                      <Table.Cell className="text-right">{formatMarketCap(row.total_market_cap)}</Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Table>
            </Table>
            </div>
          )}
        </Card>
      )}
    </PageShell>
  );
}
