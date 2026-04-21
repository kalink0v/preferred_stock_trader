"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { Badge, Card, Skeleton } from "@/components/ui";
import type { EtfFundSummary } from "@/components/etf/etfTypes";
import {
  formatCompactUsd,
  formatDeltaCompact,
  formatMarketValue,
  formatPct,
} from "@/components/etf/etfFormatters";

const SECTOR_COLORS = [
  "var(--ds-status-info)",
  "var(--ds-text-accent)",
  "var(--ds-financial-gain)",
  "var(--ds-status-warning)",
  "var(--ds-financial-loss)",
  "var(--ds-financial-neutral)",
  "var(--ds-status-success)",
  "var(--ds-status-error)",
];

function netDirectionLabel(net: number | null): { text: string; variant: "gain" | "loss" | "neutral" } {
  if (net == null) return { text: "—", variant: "neutral" };
  if (net > 0) return { text: "Net accumulation", variant: "gain" };
  if (net < 0) return { text: "Net distribution", variant: "loss" };
  return { text: "Flat", variant: "neutral" };
}

export default function FundSummaryCard({
  etfSymbol,
  etfName,
  snapshotDate,
  accessToken,
}: {
  etfSymbol: string;
  etfName: string;
  snapshotDate: string;
  accessToken: string | undefined;
}) {
  const [data, setData] = useState<EtfFundSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!accessToken || !snapshotDate) {
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(null);
    const qs = `?date=${encodeURIComponent(snapshotDate)}`;
    apiGet<EtfFundSummary>(`/api/etf-holdings/${encodeURIComponent(etfSymbol)}/summary${qs}`, {
      headers: buildAuthHeaders(accessToken),
    })
      .then((res) => {
        if (!cancelled) setData(res);
      })
      .catch(() => {
        if (!cancelled) setError("Could not load fund summary.");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken, etfSymbol, snapshotDate]);

  if (!snapshotDate) return null;

  if (loading) {
    return (
      <Card className="p-4">
        <Skeleton className="mb-3 h-5 w-2/3 max-w-md" />
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {[1, 2, 3, 4].map((i) => (
            <Skeleton key={i} className="h-16 w-full rounded-lg" />
          ))}
        </div>
      </Card>
    );
  }

  if (error || !data) {
    return error ? (
      <Card className="p-4 text-sm text-[var(--ds-text-muted)]">{error}</Card>
    ) : null;
  }

  const nd = netDirectionLabel(data.net_flow_usd);
  const sectors = data.sector_breakdown ?? [];
  const totalW = sectors.reduce((s, x) => s + (x.weight_pct || 0), 0) || 1;

  return (
    <Card className="overflow-hidden">
      <div className="space-y-4 p-4">
        <div className="flex flex-wrap items-baseline gap-x-3 gap-y-1">
          <h2 className="text-base font-semibold text-[var(--ds-text-primary)]">{etfName}</h2>
          <span className="text-sm text-[var(--ds-text-muted)]">
            Snapshot <strong className="text-[var(--ds-text-primary)]">{data.snapshot_date}</strong>
          </span>
          <span className="text-sm text-[var(--ds-text-muted)]">
            {data.total_holdings} holdings
          </span>
          <span className="text-sm text-[var(--ds-text-muted)]">
            MV {formatMarketValue(data.total_market_value)}
          </span>
          <span className="text-sm text-[var(--ds-text-muted)]">
            Cash {data.cash_pct != null ? formatPct(data.cash_pct) : "—"} of fund
          </span>
        </div>

        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3 text-center">
            <p className="text-lg font-bold tabular-nums text-[var(--ds-financial-gain)]">{data.added_count}</p>
            <p className="text-xs font-medium text-[var(--ds-text-primary)]">Added</p>
          </div>
          <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3 text-center">
            <p className="text-lg font-bold tabular-nums text-[var(--ds-financial-loss)]">{data.removed_count}</p>
            <p className="text-xs font-medium text-[var(--ds-text-primary)]">Removed</p>
          </div>
          <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3 text-center">
            <p className="text-lg font-bold tabular-nums text-[var(--ds-text-primary)]">
              {formatCompactUsd(data.net_flow_usd)}
            </p>
            <p className="text-xs font-medium text-[var(--ds-text-primary)]">Net flow $</p>
          </div>
          <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3 text-center">
            <Badge variant={nd.variant === "gain" ? "gain" : nd.variant === "loss" ? "loss" : "neutral"}>
              {nd.text}
            </Badge>
            <p className="mt-1 text-xs font-medium text-[var(--ds-text-primary)]">Direction</p>
          </div>
        </div>

        {sectors.length > 0 && (
          <div>
            <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Sectors (preferred)
            </p>
            <div
              className="flex h-3 w-full overflow-hidden rounded-full"
              title={sectors.map((s) => `${s.sector}: ${formatPct(s.weight_pct)} (${s.count})`).join(" · ")}
            >
              {sectors.map((s, i) => (
                <div
                  key={s.sector}
                  style={{
                    width: `${(s.weight_pct / totalW) * 100}%`,
                    backgroundColor: SECTOR_COLORS[i % SECTOR_COLORS.length],
                  }}
                  className="min-w-[2px]"
                />
              ))}
            </div>
            <div className="mt-2 flex flex-wrap gap-x-3 gap-y-1 text-[10px] text-[var(--ds-text-muted)]">
              {sectors.map((s, i) => (
                <span key={s.sector} className="inline-flex items-center gap-1">
                  <span
                    className="inline-block h-2 w-2 rounded-sm"
                    style={{ backgroundColor: SECTOR_COLORS[i % SECTOR_COLORS.length] }}
                  />
                  {s.sector} {formatPct(s.weight_pct)} ({s.count})
                </span>
              ))}
            </div>
          </div>
        )}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Top accumulations
            </p>
            <ul className="space-y-1.5">
              {(data.top_accumulations ?? []).length === 0 ? (
                <li className="text-xs text-[var(--ds-text-muted)]">None</li>
              ) : (
                data.top_accumulations.map((r) => (
                  <li key={`acc-${r.symbol}`} className="flex items-center justify-between gap-2 text-xs">
                    <Link
                      href={`/security/${r.symbol}`}
                      className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline"
                    >
                      {r.symbol}
                    </Link>
                    <span className="tabular-nums font-medium text-[var(--ds-financial-gain)]">
                      {r.shares_delta != null ? formatDeltaCompact(r.shares_delta) : "—"}
                    </span>
                  </li>
                ))
              )}
            </ul>
          </div>
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Top distributions
            </p>
            <ul className="space-y-1.5">
              {(data.top_distributions ?? []).length === 0 ? (
                <li className="text-xs text-[var(--ds-text-muted)]">None</li>
              ) : (
                data.top_distributions.map((r) => (
                  <li key={`dist-${r.symbol}`} className="flex items-center justify-between gap-2 text-xs">
                    <Link
                      href={`/security/${r.symbol}`}
                      className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline"
                    >
                      {r.symbol}
                    </Link>
                    <span className="tabular-nums font-medium text-[var(--ds-financial-loss)]">
                      {r.shares_delta != null ? formatDeltaCompact(r.shares_delta) : "—"}
                    </span>
                  </li>
                ))
              )}
            </ul>
          </div>
        </div>
      </div>
    </Card>
  );
}
