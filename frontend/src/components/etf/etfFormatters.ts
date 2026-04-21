export function formatShares(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString("en-US");
}

export function formatSharesCompact(n: number | null): string {
  if (n === null || n === undefined) return "—";
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return n.toLocaleString("en-US");
}

export function formatPct(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return `${Number(n).toFixed(2)}%`;
}

export function formatMarketValue(n: number | null): string {
  if (n === null || n === undefined) return "—";
  if (n >= 1e9) return `$${(n / 1e9).toFixed(1)}B`;
  if (n >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `$${(n / 1e3).toFixed(1)}K`;
  return `$${n.toFixed(0)}`;
}

export function formatPrice(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return Number(n).toFixed(2);
}

export type DeltaDirection = "up" | "down" | "same" | "none";

export function getSharesDelta(
  shares: number | null,
  sharesPrev: number | null,
): { direction: DeltaDirection; diff: number | null } {
  if (shares === null || sharesPrev === null) return { direction: "none", diff: null };
  const diff = shares - sharesPrev;
  if (diff > 0) return { direction: "up", diff };
  if (diff < 0) return { direction: "down", diff };
  return { direction: "same", diff: 0 };
}

export function formatDelta(diff: number | null): string {
  if (diff === null) return "";
  if (diff === 0) return "—";
  const abs = Math.abs(diff);
  const sign = diff > 0 ? "+" : "−";
  return `${sign}${abs.toLocaleString("en-US")}`;
}

export function formatDeltaCompact(diff: number | null): string {
  if (diff === null || diff === 0) return "—";
  const abs = Math.abs(diff);
  const sign = diff > 0 ? "+" : "−";
  if (abs >= 1_000_000) return `${sign}${(abs / 1_000_000).toFixed(1)}M`;
  if (abs >= 1_000) return `${sign}${(abs / 1_000).toFixed(1)}K`;
  return `${sign}${abs.toLocaleString("en-US")}`;
}

export function formatCompactUsd(n: number | null): string {
  if (n === null || n === undefined) return "—";
  const sign = n < 0 ? "−" : "";
  const v = Math.abs(n);
  if (v >= 1_000_000) return `${sign}$${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 1_000) return `${sign}$${(v / 1_000).toFixed(1)}K`;
  return `${sign}$${v.toLocaleString("en-US", { maximumFractionDigits: 0 })}`;
}
