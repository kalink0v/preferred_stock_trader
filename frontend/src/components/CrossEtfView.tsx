"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { Badge, Button, Skeleton } from "@/components/ui";

// ─── Types ────────────────────────────────────────────────────────────────────

type CrossEtfEntry = {
  etf_symbol: string;
  etf_name: string;
  shares: number | null;
  weight_pct: number | null;
  shares_prev: number | null;
  shares_delta: number | null;
  latest_date: string;
};

type CrossEtfResponse = {
  security_symbol: string;
  company_name: string;
  etfs: CrossEtfEntry[];
};

// ─── Helpers ──────────────────────────────────────────────────────────────────

function fmtShares(n: number | null): string {
  if (n == null) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString("en-US");
}

function fmtDelta(n: number | null): string {
  if (n == null || n === 0) return "—";
  const abs = Math.abs(n);
  const sign = n > 0 ? "+" : "−";
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toLocaleString("en-US")}`;
}

function fmtPct(n: number | null): string {
  if (n == null) return "—";
  return `${n.toFixed(3)}%`;
}

// ─── Horizontal bar chart ─────────────────────────────────────────────────────

function SharesBar({ value, max }: { value: number | null; max: number }) {
  if (value == null || max === 0) return <div className="h-3 w-full rounded bg-[var(--ds-bg-card-elevated)]" />;
  const pct = Math.min((value / max) * 100, 100);
  return (
    <div className="h-3 w-full rounded bg-[var(--ds-bg-card-elevated)] overflow-hidden">
      <div
        className="h-full rounded bg-[var(--ds-text-accent)] opacity-60 transition-all"
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

// ─── Slide-Over Panel ─────────────────────────────────────────────────────────

export default function CrossEtfView({
  securitySymbol,
  accessToken,
  onClose,
}: {
  securitySymbol: string;
  accessToken: string | undefined;
  onClose: () => void;
}) {
  const [data, setData] = useState<CrossEtfResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const overlayRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!accessToken) {
      setLoading(false);
      setError("Authentication required.");
      return;
    }

    apiGet<CrossEtfResponse>(
      `/api/etf-holdings/security/${encodeURIComponent(securitySymbol)}`,
      { headers: buildAuthHeaders(accessToken) },
    )
      .then(setData)
      .catch(() => setError("Failed to load cross-ETF data."))
      .finally(() => setLoading(false));
  }, [securitySymbol, accessToken]);

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("keydown", onKey);
    return () => document.removeEventListener("keydown", onKey);
  }, [onClose]);

  const maxShares = data
    ? Math.max(...data.etfs.map((e) => e.shares ?? 0), 1)
    : 1;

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
        aria-label={`Cross-ETF view for ${securitySymbol}`}
        className="fixed right-0 top-0 z-50 h-full w-full max-w-lg overflow-y-auto bg-[var(--ds-bg-card)] shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-[var(--ds-border-default)] px-5 py-4">
          <div>
            <h2 className="text-base font-semibold text-[var(--ds-text-primary)]">
              <Link
                href={`/security/${securitySymbol}`}
                className="text-[var(--ds-text-accent)] hover:underline"
              >
                {securitySymbol}
              </Link>
              {data && ` · ${data.company_name}`}
            </h2>
            <p className="text-xs text-[var(--ds-text-muted)]">
              Position across tracked ETFs · {data?.etfs.length ?? "—"} ETF{data?.etfs.length !== 1 ? "s" : ""}
            </p>
          </div>
          <Button variant="secondary" size="sm" onClick={onClose}>
            ✕ Close
          </Button>
        </div>

        <div className="p-5 space-y-4">
          {loading && (
            <div className="space-y-3">
              {[1, 2, 3, 4].map((i) => (
                <Skeleton key={i} className="h-14 w-full rounded" />
              ))}
            </div>
          )}

          {error && (
            <p className="text-sm text-[var(--ds-financial-loss)]">{error}</p>
          )}

          {!loading && !error && data && data.etfs.length === 0 && (
            <p className="text-sm text-[var(--ds-text-muted)]">
              {securitySymbol} is not currently held by any tracked ETF.
            </p>
          )}

          {!loading && !error && data && data.etfs.length > 0 && (
            <div className="space-y-3">
              {data.etfs.map((entry) => {
                const deltaDir =
                  entry.shares_delta == null
                    ? null
                    : entry.shares_delta > 0
                    ? "increased"
                    : entry.shares_delta < 0
                    ? "decreased"
                    : "unchanged";

                return (
                  <div
                    key={entry.etf_symbol}
                    className="rounded-lg border border-[var(--ds-border-default)] p-3 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="font-mono font-bold text-sm text-[var(--ds-text-primary)] shrink-0">
                          {entry.etf_symbol}
                        </span>
                        <span className="truncate text-xs text-[var(--ds-text-muted)]">
                          {entry.etf_name}
                        </span>
                      </div>
                      {deltaDir && deltaDir !== "unchanged" && (
                        <Badge
                          variant={deltaDir === "increased" ? "gain" : "loss"}
                          className="text-[10px] px-1.5 py-0 shrink-0"
                        >
                          {deltaDir}
                        </Badge>
                      )}
                    </div>

                    <SharesBar value={entry.shares} max={maxShares} />

                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <p className="text-[var(--ds-text-muted)]">Shares</p>
                        <p className="font-medium text-[var(--ds-text-primary)] tabular-nums">
                          {fmtShares(entry.shares)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[var(--ds-text-muted)]">Weight</p>
                        <p className="font-medium text-[var(--ds-text-primary)] tabular-nums">
                          {fmtPct(entry.weight_pct)}
                        </p>
                      </div>
                      <div>
                        <p className="text-[var(--ds-text-muted)]">Delta</p>
                        <p
                          className={`font-medium tabular-nums ${
                            entry.shares_delta == null
                              ? "text-[var(--ds-text-muted)]"
                              : entry.shares_delta > 0
                              ? "text-[var(--ds-financial-gain)]"
                              : entry.shares_delta < 0
                              ? "text-[var(--ds-financial-loss)]"
                              : "text-[var(--ds-text-muted)]"
                          }`}
                        >
                          {fmtDelta(entry.shares_delta)}
                        </p>
                      </div>
                    </div>

                    <p className="text-[10px] text-[var(--ds-text-muted)]">
                      Latest snapshot: {entry.latest_date}
                    </p>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
