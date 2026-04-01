"use client";

import { useEffect, useRef, useState } from "react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { Button, Skeleton } from "@/components/ui";

// ─── Types ────────────────────────────────────────────────────────────────────

type HistoryPoint = {
  date: string;
  shares: number | null;
  weight_pct: number | null;
  market_value: number | null;
};

type HoldingHistoryResponse = {
  etf_symbol: string;
  security_symbol: string;
  data: HistoryPoint[];
};

// ─── Simple SVG line chart ────────────────────────────────────────────────────

function fmtShares(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString("en-US");
}

function fmtPct(n: number | null): string {
  if (n == null) return "—";
  return `${n.toFixed(3)}%`;
}

function LineChart({ points, color, label }: { points: number[]; color: string; label: string }) {
  const W = 480;
  const H = 100;
  const PAD = { top: 8, bottom: 24, left: 4, right: 4 };

  if (points.length < 2) {
    return (
      <div className="flex h-[100px] items-center justify-center text-xs text-[var(--ds-text-muted)]">
        Not enough data
      </div>
    );
  }

  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const chartW = W - PAD.left - PAD.right;
  const chartH = H - PAD.top - PAD.bottom;

  const toX = (i: number) => PAD.left + (i / (points.length - 1)) * chartW;
  const toY = (v: number) => PAD.top + ((max - v) / range) * chartH;

  const pathD = points
    .map((v, i) => `${i === 0 ? "M" : "L"} ${toX(i).toFixed(1)} ${toY(v).toFixed(1)}`)
    .join(" ");

  const areaD = `${pathD} L ${toX(points.length - 1).toFixed(1)} ${H - PAD.bottom} L ${toX(0).toFixed(1)} ${H - PAD.bottom} Z`;

  return (
    <div>
      <p className="mb-1 text-xs text-[var(--ds-text-muted)]">{label}</p>
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-[100px]" preserveAspectRatio="none">
        <defs>
          <linearGradient id={`grad-${label.replace(/\s+/g, "-")}`} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={color} stopOpacity="0.3" />
            <stop offset="100%" stopColor={color} stopOpacity="0.02" />
          </linearGradient>
        </defs>
        <path d={areaD} fill={`url(#grad-${label.replace(/\s+/g, "-")})`} />
        <path d={pathD} stroke={color} strokeWidth="1.5" fill="none" />
        <text x={PAD.left} y={H - PAD.bottom + 14} fontSize="9" fill="currentColor" className="text-[var(--ds-text-muted)]" textAnchor="start">
          {fmtShares(min)}
        </text>
        <text x={W - PAD.right} y={H - PAD.bottom + 14} fontSize="9" fill="currentColor" className="text-[var(--ds-text-muted)]" textAnchor="end">
          {fmtShares(max)}
        </text>
      </svg>
    </div>
  );
}

// ─── Slide-Over Panel ─────────────────────────────────────────────────────────

export default function HoldingTimeSeriesChart({
  etfSymbol,
  securitySymbol,
  accessToken,
  onClose,
}: {
  etfSymbol: string;
  securitySymbol: string;
  accessToken: string | undefined;
  onClose: () => void;
}) {
  const [data, setData] = useState<HoldingHistoryResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const overlayRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!accessToken) {
      setLoading(false);
      setError("Authentication required.");
      return;
    }

    apiGet<HoldingHistoryResponse>(
      `/api/etf-holdings/${encodeURIComponent(etfSymbol)}/holding-history/${encodeURIComponent(securitySymbol)}`,
      { headers: buildAuthHeaders(accessToken) },
    )
      .then(setData)
      .catch(() => setError("Failed to load history."))
      .finally(() => setLoading(false));
  }, [etfSymbol, securitySymbol, accessToken]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const sharesData = data?.data.map((p) => p.shares ?? 0) ?? [];
  const weightData = data?.data.filter((p) => p.weight_pct != null).map((p) => p.weight_pct as number) ?? [];
  const latestPoint = data?.data[data.data.length - 1];
  const dateRange =
    data && data.data.length >= 2
      ? `${data.data[0].date} – ${data.data[data.data.length - 1].date}`
      : "";

  return (
    <>
      <div
        ref={overlayRef}
        className="fixed inset-0 z-40 bg-black/40 backdrop-blur-sm"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        role="dialog"
        aria-modal="true"
        aria-label={`Holding history for ${securitySymbol} in ${etfSymbol}`}
        className="fixed right-0 top-0 z-50 h-full w-full max-w-md overflow-y-auto bg-[var(--ds-bg-card)] shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-[var(--ds-border-default)] px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)]">
              {securitySymbol} · {etfSymbol}
            </h2>
            <p className="text-xs text-[var(--ds-text-muted)]">
              Holding history {dateRange ? `· ${dateRange}` : ""}
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={onClose}>
            ✕ Close
          </Button>
        </div>

        <div className="p-5 space-y-5">
          {loading && (
            <div className="space-y-4">
              <Skeleton className="h-[100px] w-full rounded" />
              <Skeleton className="h-[100px] w-full rounded" />
            </div>
          )}

          {error && (
            <p className="text-sm text-[var(--ds-financial-loss)]">{error}</p>
          )}

          {!loading && !error && data && (
            <>
              {latestPoint && (
                <div className="grid grid-cols-3 gap-3">
                  <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3">
                    <p className="text-[10px] text-[var(--ds-text-muted)]">Latest Shares</p>
                    <p className="text-sm font-semibold text-[var(--ds-text-primary)]">
                      {latestPoint.shares != null ? fmtShares(latestPoint.shares) : "—"}
                    </p>
                  </div>
                  <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3">
                    <p className="text-[10px] text-[var(--ds-text-muted)]">Weight</p>
                    <p className="text-sm font-semibold text-[var(--ds-text-primary)]">
                      {fmtPct(latestPoint.weight_pct)}
                    </p>
                  </div>
                  <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3">
                    <p className="text-[10px] text-[var(--ds-text-muted)]">Snapshots</p>
                    <p className="text-sm font-semibold text-[var(--ds-text-primary)]">
                      {data.data.length}
                    </p>
                  </div>
                </div>
              )}

              {sharesData.length >= 2 && (
                <div className="rounded-lg border border-[var(--ds-border-default)] p-3">
                  <LineChart points={sharesData} color="#34d399" label="Shares over time" />
                </div>
              )}

              {weightData.length >= 2 && (
                <div className="rounded-lg border border-[var(--ds-border-default)] p-3">
                  <LineChart points={weightData} color="#60a5fa" label="Weight % over time" />
                </div>
              )}

              <div>
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                  All Snapshots
                </p>
                <div className="overflow-x-auto rounded-lg border border-[var(--ds-border-default)]">
                  <table className="w-full text-xs">
                    <thead>
                      <tr className="border-b border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)]">
                        <th className="px-3 py-2 text-left font-medium text-[var(--ds-text-muted)]">Date</th>
                        <th className="px-3 py-2 text-right font-medium text-[var(--ds-text-muted)]">Shares</th>
                        <th className="px-3 py-2 text-right font-medium text-[var(--ds-text-muted)]">Weight %</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[...data.data].reverse().map((p, idx) => (
                        <tr
                          key={`${p.date}-${idx}`}
                          className="border-b border-[var(--ds-border-default)] last:border-0 hover:bg-[var(--ds-bg-card-elevated)]"
                        >
                          <td className="px-3 py-1.5 tabular-nums text-[var(--ds-text-secondary)]">{p.date}</td>
                          <td className="px-3 py-1.5 text-right tabular-nums text-[var(--ds-text-primary)]">
                            {p.shares != null ? fmtShares(p.shares) : "—"}
                          </td>
                          <td className="px-3 py-1.5 text-right tabular-nums text-[var(--ds-text-secondary)]">
                            {fmtPct(p.weight_pct)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </>
  );
}
