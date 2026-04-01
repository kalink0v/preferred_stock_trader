"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { Badge, Card, Skeleton } from "@/components/ui";

// ─── Types ────────────────────────────────────────────────────────────────────

type EtfFlowsMover = {
  symbol: string;
  company_name: string;
  etf_symbol: string;
  shares_delta: number;
  direction: "increased" | "decreased";
};

type EtfFlowsConsensus = {
  symbol: string;
  company_name: string;
  accumulating_etfs: number;
  reducing_etfs: number;
  net_direction: "accumulating" | "reducing";
};

type EtfFlowsSummary = {
  report_date: string;
  prev_date: string | null;
  net_activity: {
    added: number;
    removed: number;
    increased: number;
    decreased: number;
    increased_shares?: number;
    decreased_shares?: number;
  };
  top_movers: EtfFlowsMover[];
  consensus: EtfFlowsConsensus[];
};

// ─── Helpers ──────────────────────────────────────────────────────────────────

function fmtDelta(n: number): string {
  const abs = Math.abs(n);
  const sign = n > 0 ? "+" : "−";
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toLocaleString("en-US")}`;
}

// ─── Component ────────────────────────────────────────────────────────────────

export default function DashboardEtfFlows({
  accessToken,
}: {
  accessToken: string | undefined;
}) {
  const [data, setData] = useState<EtfFlowsSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    if (!accessToken) {
      setLoading(false);
      return;
    }

    apiGet<EtfFlowsSummary>("/api/dashboard/etf-flows-summary", {
      headers: buildAuthHeaders(accessToken),
    })
      .then(setData)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [accessToken]);

  const header = (
    <div className="flex items-center justify-between">
      <h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">
        📊 ETF Flows
        {data?.report_date && (
          <span className="ml-2 text-xs font-normal text-[var(--ds-text-muted)]">
            {data.report_date}
            {data.prev_date && ` vs ${data.prev_date}`}
          </span>
        )}
      </h3>
      <Link
        href="/etf-holdings"
        className="text-xs text-[var(--ds-status-info)] hover:opacity-80"
      >
        View all →
      </Link>
    </div>
  );

  if (loading) {
    return (
      <Card header={header}>
        <div className="p-3 space-y-3">
          <div className="flex gap-2">
            {[1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-7 w-24 rounded-full" />
            ))}
          </div>
          <Skeleton.TableRow columns={4} />
          <Skeleton.TableRow columns={4} />
          <Skeleton.TableRow columns={4} />
        </div>
      </Card>
    );
  }

  if (error || !data) {
    return (
      <Card header={header}>
        <p className="p-4 text-sm text-[var(--ds-text-muted)]">
          {!accessToken ? "Sign in to view ETF flow data." : "ETF flow data unavailable."}
        </p>
      </Card>
    );
  }

  const { net_activity, top_movers, consensus } = data;

  return (
    <Card header={header}>
      <div className="p-4 space-y-5">

        {/* Summary stat pills */}
        <div className="flex flex-wrap gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--ds-financial-gain)]/10 px-3 py-1 text-xs font-medium text-[var(--ds-financial-gain)]">
            <span className="font-bold">{net_activity.added}</span> added
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--ds-financial-loss)]/10 px-3 py-1 text-xs font-medium text-[var(--ds-financial-loss)]">
            <span className="font-bold">{net_activity.removed}</span> removed
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--ds-financial-gain)]/10 px-3 py-1 text-xs font-medium text-[var(--ds-financial-gain)]">
            <span className="font-bold">
              {net_activity.increased_shares != null
                ? fmtDelta(net_activity.increased_shares).replace("−", "")
                : net_activity.increased}
            </span> increased
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-[var(--ds-financial-loss)]/10 px-3 py-1 text-xs font-medium text-[var(--ds-financial-loss)]">
            <span className="font-bold">
              {net_activity.decreased_shares != null
                ? fmtDelta(net_activity.decreased_shares).replace("−", "")
                : net_activity.decreased}
            </span> decreased
          </span>
        </div>

        {/* Two-column layout for movers and consensus */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">

          {/* Top Movers */}
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Top Movers
            </p>
            {top_movers.length === 0 ? (
              <p className="text-xs text-[var(--ds-text-muted)]">No activity yet.</p>
            ) : (
              <div className="space-y-1.5">
                {top_movers.map((m, i) => (
                  <div
                    key={`${m.etf_symbol}-${m.symbol}-${i}`}
                    className="flex items-center justify-between gap-2 text-xs"
                  >
                    <div className="flex items-center gap-1.5 min-w-0">
                      <Link
                        href={`/security/${m.symbol}`}
                        className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline shrink-0"
                      >
                        {m.symbol}
                      </Link>
                      <Badge variant="category" className="text-[10px] px-1.5 py-0 shrink-0">
                        {m.etf_symbol}
                      </Badge>
                    </div>
                    <span
                      className={`shrink-0 tabular-nums font-medium ${
                        m.direction === "increased"
                          ? "text-[var(--ds-financial-gain)]"
                          : "text-[var(--ds-financial-loss)]"
                      }`}
                    >
                      {fmtDelta(m.shares_delta)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* Consensus Signals */}
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Multi-ETF Consensus
            </p>
            {consensus.length === 0 ? (
              <p className="text-xs text-[var(--ds-text-muted)]">No consensus signals.</p>
            ) : (
              <div className="space-y-1.5">
                {consensus.map((c) => (
                  <div key={c.symbol} className="flex items-center justify-between gap-2 text-xs">
                    <Link
                      href={`/security/${c.symbol}`}
                      className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline shrink-0"
                    >
                      {c.symbol}
                    </Link>
                    <div className="flex items-center gap-1 shrink-0">
                      {c.accumulating_etfs > 0 && (
                        <span className="text-[var(--ds-financial-gain)]">
                          ↑{c.accumulating_etfs}
                        </span>
                      )}
                      {c.reducing_etfs > 0 && (
                        <span className="text-[var(--ds-financial-loss)]">
                          ↓{c.reducing_etfs}
                        </span>
                      )}
                      <Badge
                        variant={c.net_direction === "accumulating" ? "gain" : "loss"}
                        className="text-[10px] px-1.5 py-0"
                      >
                        {c.net_direction}
                      </Badge>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </Card>
  );
}
