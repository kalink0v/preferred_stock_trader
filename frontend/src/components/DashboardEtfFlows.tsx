"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { Badge, Card, Skeleton, StatDisplay } from "@/components/ui";
import type { DsTrendTone } from "@/components/ui/types";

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

type EtfFlowsNetFlow = {
  etf_symbol: string;
  net_flow_usd: number;
  accumulated_usd: number;
  distributed_usd: number;
  net_direction: "net_buyer" | "net_seller" | "flat";
};

type EtfFlowsSectorRotation = {
  sector: string;
  net_shares_delta: number;
  net_flow_usd: number;
};

type EtfFlowsCashRow = {
  etf_symbol: string;
  ticker: string;
  name: string;
  shares_delta: number;
  direction: "increased" | "decreased";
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
  net_flows?: EtfFlowsNetFlow[];
  sector_rotation?: EtfFlowsSectorRotation[];
  cash_activity?: EtfFlowsCashRow[];
};

const TRACKED_ETF_ORDER = ["PFF", "PGX", "FPE", "PGF", "VRP"] as const;

// ─── Helpers ──────────────────────────────────────────────────────────────────

function fmtDelta(n: number): string {
  const abs = Math.abs(n);
  const sign = n > 0 ? "+" : "−";
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toLocaleString("en-US")}`;
}

/** Compact USD for KPIs ($1.2M, $450K). */
function fmtCompactUsd(n: number): string {
  const sign = n < 0 ? "−" : "";
  const v = Math.abs(n);
  if (v >= 1_000_000) return `${sign}$${(v / 1_000_000).toFixed(1)}M`;
  if (v >= 1_000) return `${sign}$${(v / 1_000).toFixed(0)}K`;
  return `${sign}$${v.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}

function sumNetFlows(flows: EtfFlowsNetFlow[] | undefined): {
  accumulated: number;
  distributed: number;
  net: number;
  buyers: number;
  sellers: number;
} {
  if (!flows?.length) {
    return { accumulated: 0, distributed: 0, net: 0, buyers: 0, sellers: 0 };
  }
  let accumulated = 0;
  let distributed = 0;
  let buyers = 0;
  let sellers = 0;
  for (const f of flows) {
    accumulated += f.accumulated_usd;
    distributed += f.distributed_usd;
    if (f.net_direction === "net_buyer") buyers += 1;
    if (f.net_direction === "net_seller") sellers += 1;
  }
  return {
    accumulated,
    distributed,
    net: accumulated - distributed,
    buyers,
    sellers,
  };
}

function netFlowValueTone(net: number): DsTrendTone {
  if (net > 0) return "gain";
  if (net < 0) return "loss";
  return "neutral";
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
  const [includeCash, setIncludeCash] = useState(false);
  const [showCashStrip, setShowCashStrip] = useState(false);

  useEffect(() => {
    if (!accessToken) {
      setData(null);
      setLoading(false);
      return;
    }
    let cancelled = false;
    setLoading(true);
    setError(false);
    const qs = includeCash ? "?include_cash=true" : "";
    apiGet<EtfFlowsSummary>(`/api/dashboard/etf-flows-summary${qs}`, {
      headers: buildAuthHeaders(accessToken),
    })
      .then((d) => {
        if (!cancelled) setData(d);
      })
      .catch(() => {
        if (!cancelled) setError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [accessToken, includeCash]);

  const header = (
    <div className="flex items-center justify-between gap-2">
      <div>
        <h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">ETF Flows</h3>
        {data?.report_date && (
          <p className="mt-0.5 text-xs text-[var(--ds-text-muted)]">
            {data.report_date}
            {data.prev_date ? ` vs ${data.prev_date}` : ""}
          </p>
        )}
      </div>
      <Link
        href="/etf-holdings"
        className="shrink-0 text-xs text-[var(--ds-status-info)] hover:opacity-80"
      >
        View all →
      </Link>
    </div>
  );

  if (loading && !data) {
    return (
      <Card header={header}>
        <div className="p-3 space-y-4">
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            {[1, 2, 3, 4].map((i) => (
              <div key={i} className="space-y-2">
                <Skeleton className="h-3 w-20" />
                <Skeleton className="h-7 w-full max-w-[7rem]" />
              </div>
            ))}
          </div>
          <div className="space-y-2">
            {[1, 2, 3, 4, 5].map((i) => (
              <Skeleton key={i} className="h-6 w-full rounded-md" />
            ))}
          </div>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <Skeleton className="h-24 w-full rounded-md" />
            <Skeleton className="h-24 w-full rounded-md" />
          </div>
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

  const { top_movers, consensus, net_flows = [], sector_rotation = [], cash_activity = [] } = data;

  const { accumulated, distributed, net, buyers, sellers } = sumNetFlows(net_flows);

  const buys = top_movers.filter((m) => m.direction === "increased").slice(0, 5);
  const sells = top_movers.filter((m) => m.direction === "decreased").slice(0, 5);

  const flowsByEtf = new Map(net_flows.map((f) => [f.etf_symbol, f]));
  const orderedFlows = TRACKED_ETF_ORDER.map((sym) => flowsByEtf.get(sym)).filter(
    (x): x is EtfFlowsNetFlow => x != null,
  );

  const accumulatingParts = consensus
    .filter((c) => c.net_direction === "accumulating")
    .map((c) => `${c.symbol} (↑${c.accumulating_etfs})`);
  const reducingParts = consensus
    .filter((c) => c.net_direction === "reducing")
    .map((c) => `${c.symbol} (↓${c.reducing_etfs})`);

  const maxSectorAbs = Math.max(0, ...sector_rotation.map((s) => Math.abs(s.net_shares_delta)));

  return (
    <Card header={header}>
      <div className="p-4 space-y-5">
        {/* KPI row */}
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <StatDisplay
            label="Accumulated $"
            value={fmtCompactUsd(accumulated)}
            valueTone="gain"
          />
          <StatDisplay
            label="Distributed $"
            value={fmtCompactUsd(distributed)}
            valueTone="loss"
          />
          <StatDisplay
            label="Net flow $"
            value={
              <span className="inline-flex items-center gap-1">
                {net > 0 ? "↑" : net < 0 ? "↓" : "—"}
                {fmtCompactUsd(net)}
              </span>
            }
            valueTone={netFlowValueTone(net)}
          />
          <StatDisplay
            label="ETFs net buying / selling"
            value={`${buyers} / ${sellers}`}
            trend="neutral"
          />
        </div>

        {/* Per-ETF flow strip */}
        {orderedFlows.length > 0 && (
          <div className="space-y-2">
            <p className="text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              By fund
            </p>
            <div className="space-y-2">
              {orderedFlows.map((f) => {
                const acc = Math.max(0, f.accumulated_usd);
                const dist = Math.max(0, f.distributed_usd);
                const total = acc + dist;
                const accPct = total > 0 ? (acc / total) * 100 : 50;
                return (
                  <div
                    key={f.etf_symbol}
                    className="flex items-center gap-2 text-xs min-w-0"
                  >
                    <span className="w-9 shrink-0 font-mono font-semibold text-[var(--ds-text-primary)]">
                      {f.etf_symbol}
                    </span>
                    <div className="flex min-w-0 flex-1 items-center gap-1">
                      <div
                        className="flex h-2 min-w-0 flex-1 overflow-hidden rounded-full bg-[var(--ds-bg-muted)]"
                        aria-hidden
                      >
                        <div
                          className="h-full bg-[var(--ds-financial-gain)]"
                          style={{ width: `${accPct}%` }}
                        />
                        <div
                          className="h-full bg-[var(--ds-financial-loss)]"
                          style={{ width: `${100 - accPct}%` }}
                        />
                      </div>
                      <span
                        className={`shrink-0 tabular-nums font-medium ${
                          f.net_flow_usd > 0
                            ? "text-[var(--ds-financial-gain)]"
                            : f.net_flow_usd < 0
                              ? "text-[var(--ds-financial-loss)]"
                              : "text-[var(--ds-text-muted)]"
                        }`}
                      >
                        {fmtCompactUsd(f.net_flow_usd)}
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Top Buys / Top Sells */}
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Top buys
            </p>
            {buys.length === 0 ? (
              <p className="text-xs text-[var(--ds-text-muted)]">No increases in this window.</p>
            ) : (
              <ul className="space-y-1.5">
                {buys.map((m, i) => (
                  <li
                    key={`buy-${m.etf_symbol}-${m.symbol}-${i}`}
                    className="flex items-center justify-between gap-2 text-xs"
                  >
                    <div className="flex min-w-0 items-center gap-1.5">
                      <Link
                        href={`/security/${m.symbol}`}
                        className="shrink-0 font-mono font-semibold text-[var(--ds-text-accent)] hover:underline"
                      >
                        {m.symbol}
                      </Link>
                      <Badge variant="category" className="shrink-0 px-1.5 py-0 text-[10px]">
                        {m.etf_symbol}
                      </Badge>
                    </div>
                    <span className="shrink-0 tabular-nums font-medium text-[var(--ds-financial-gain)]">
                      {fmtDelta(m.shares_delta)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Top sells
            </p>
            {sells.length === 0 ? (
              <p className="text-xs text-[var(--ds-text-muted)]">No decreases in this window.</p>
            ) : (
              <ul className="space-y-1.5">
                {sells.map((m, i) => (
                  <li
                    key={`sell-${m.etf_symbol}-${m.symbol}-${i}`}
                    className="flex items-center justify-between gap-2 text-xs"
                  >
                    <div className="flex min-w-0 items-center gap-1.5">
                      <Link
                        href={`/security/${m.symbol}`}
                        className="shrink-0 font-mono font-semibold text-[var(--ds-text-accent)] hover:underline"
                      >
                        {m.symbol}
                      </Link>
                      <Badge variant="category" className="shrink-0 px-1.5 py-0 text-[10px]">
                        {m.etf_symbol}
                      </Badge>
                    </div>
                    <span className="shrink-0 tabular-nums font-medium text-[var(--ds-financial-loss)]">
                      {fmtDelta(m.shares_delta)}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

        {/* Consensus — single line */}
        <div>
          <p className="mb-1 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
            Multi-ETF consensus
          </p>
          {consensus.length === 0 ? (
            <p className="text-xs text-[var(--ds-text-muted)]">No consensus signals.</p>
          ) : (
            <p className="text-xs leading-relaxed text-[var(--ds-text-primary)]">
              {accumulatingParts.length > 0 && (
                <>
                  <span className="text-[var(--ds-text-muted)]">Accumulating: </span>
                  {accumulatingParts.join(", ")}
                </>
              )}
              {accumulatingParts.length > 0 && reducingParts.length > 0 && (
                <span className="text-[var(--ds-text-muted)]"> · </span>
              )}
              {reducingParts.length > 0 && (
                <>
                  <span className="text-[var(--ds-text-muted)]">Reducing: </span>
                  {reducingParts.join(", ")}
                </>
              )}
            </p>
          )}
        </div>

        {/* Sector rotation */}
        {sector_rotation.length > 0 && (
          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
              Sector rotation
            </p>
            <div className="flex flex-col gap-2">
              {sector_rotation.map((s) => {
                const w =
                  maxSectorAbs > 0 ? (Math.abs(s.net_shares_delta) / maxSectorAbs) * 100 : 0;
                const pos = s.net_shares_delta > 0;
                return (
                  <div key={s.sector} className="space-y-1">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="min-w-0 truncate text-[var(--ds-text-primary)]">
                        {s.sector}
                      </span>
                      <span
                        className={`shrink-0 tabular-nums font-medium ${
                          pos ? "text-[var(--ds-financial-gain)]" : "text-[var(--ds-financial-loss)]"
                        }`}
                      >
                        {fmtDelta(s.net_shares_delta)} shares
                      </span>
                    </div>
                    <div
                      className="h-1.5 overflow-hidden rounded-full bg-[var(--ds-bg-muted)]"
                      aria-hidden
                    >
                      <div
                        className={`h-full rounded-full ${
                          pos ? "bg-[var(--ds-financial-gain)]" : "bg-[var(--ds-financial-loss)]"
                        }`}
                        style={{ width: `${Math.max(8, w)}%` }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          </div>
        )}

        {/* Cash activity */}
        <div className="border-t border-[var(--ds-border-subtle)] pt-4">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowCashStrip((v) => !v)}
              className="rounded-md px-2 py-1 text-xs font-medium text-[var(--ds-text-muted)] underline-offset-2 hover:text-[var(--ds-text-primary)] hover:underline focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ds-ring)]"
            >
              {showCashStrip ? "Hide cash activity" : "Show cash activity"}
            </button>
            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--ds-text-muted)]">
              <input
                type="checkbox"
                className="rounded border-[var(--ds-border-default)]"
                checked={includeCash}
                onChange={(e) => setIncludeCash(e.target.checked)}
              />
              Include cash in headline stats and top movers
            </label>
          </div>
          {showCashStrip && cash_activity.length > 0 && (
            <div className="mt-2 flex flex-wrap gap-1.5">
              {cash_activity.map((c, i) => (
                <span
                  key={`${c.etf_symbol}-${c.ticker}-${i}`}
                  className="inline-flex items-center gap-1 rounded-full border border-[var(--ds-border-subtle)] bg-[var(--ds-bg-muted)] px-2 py-0.5 text-[11px] text-[var(--ds-text-muted)]"
                >
                  <span className="font-mono">{c.etf_symbol}</span>
                  <span>{c.ticker}</span>
                  <span
                    className={
                      c.direction === "increased"
                        ? "text-[var(--ds-financial-gain)]"
                        : "text-[var(--ds-financial-loss)]"
                    }
                  >
                    {fmtDelta(c.shares_delta)}
                  </span>
                </span>
              ))}
            </div>
          )}
          {showCashStrip && cash_activity.length === 0 && (
            <p className="mt-2 text-xs text-[var(--ds-text-muted)]">No cash-equivalent moves in this window.</p>
          )}
        </div>
      </div>
    </Card>
  );
}
