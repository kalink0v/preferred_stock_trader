"use client";

import { useMemo, useState } from "react";
import type { HoldingRowApi } from "@/components/etf/etfTypes";
import { formatDeltaCompact, formatPct } from "@/components/etf/etfFormatters";

export default function HoldingsTreemap({
  rows,
  onSelectSymbol,
}: {
  rows: HoldingRowApi[];
  onSelectSymbol: (symbol: string) => void;
}) {
  const [open, setOpen] = useState(true);

  const top = useMemo(() => {
    const sorted = [...rows].sort((a, b) => (b.weight_pct ?? 0) - (a.weight_pct ?? 0));
    return sorted.slice(0, 25);
  }, [rows]);

  const sumW = useMemo(
    () => top.reduce((s, r) => s + (r.weight_pct ?? 0), 0) || 1,
    [top],
  );

  if (top.length === 0) return null;

  return (
    <div className="rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-3">
      <button
        type="button"
        onClick={() => setOpen((o) => !o)}
        className="mb-2 text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)]"
      >
        {open ? "Hide visualization" : "Show visualization"} · Top 25 by weight
      </button>
      {open && (
        <div className="flex h-9 w-full overflow-hidden rounded-md border border-[var(--ds-border-muted)]">
          {top.map((r) => {
            const w = ((r.weight_pct ?? 0) / sumW) * 100;
            const d = r.shares_delta;
            const fill =
              d == null ? "var(--ds-financial-neutral)"
              : d > 0 ? "var(--ds-financial-gain)"
              : d < 0 ? "var(--ds-financial-loss)"
              : "var(--ds-financial-neutral)";
            return (
              <button
                key={r.symbol}
                type="button"
                title={`${r.symbol} · ${formatPct(r.weight_pct)} · Δ ${d == null ? "—" : formatDeltaCompact(d)}`}
                onClick={() => onSelectSymbol(r.symbol)}
                className="min-w-px focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ds-ring)]"
                style={{ width: `${Math.max(w, 0.5)}%`, backgroundColor: fill }}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}
