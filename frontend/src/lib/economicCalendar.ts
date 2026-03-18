export type EconomicChangeDisplay = {
  text: string;
  cls: string;
};

export const ECONOMIC_IMPACT_BADGE_CLASS: Record<string, string> = {
  High: "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-status-error)] border border-[var(--ds-status-error)]",
  Medium: "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-status-warning)] border border-[var(--ds-status-warning)]",
  Low: "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-muted)] border border-[var(--ds-border-muted)]",
};

export function isPrimaryEconomicCountry(country: string | null): boolean {
  const normalized = (country ?? "").trim().toUpperCase();
  return normalized === "US" || normalized === "USA";
}

export function formatEconomicValue(value: number | null): string {
  if (value == null) return "—";
  return value.toLocaleString("en-US", { maximumFractionDigits: 4 });
}

export function formatEconomicChange(value: number | null): EconomicChangeDisplay {
  if (value == null) {
    return { text: "—", cls: "text-[var(--ds-text-muted)]" };
  }

  return {
    text: value > 0 ? `+${value.toFixed(4)}` : value.toFixed(4),
    cls:
      value > 0
        ? "text-[var(--ds-financial-gain)]"
        : value < 0
          ? "text-[var(--ds-financial-loss)]"
          : "text-[var(--ds-text-muted)]",
  };
}

export function formatEconomicChangePct(value: number | null): EconomicChangeDisplay {
  if (value == null) {
    return { text: "—", cls: "text-[var(--ds-text-muted)]" };
  }

  return {
    text: `${value > 0 ? "+" : ""}${value.toFixed(2)}%`,
    cls:
      value > 0
        ? "text-[var(--ds-financial-gain)]"
        : value < 0
          ? "text-[var(--ds-financial-loss)]"
          : "text-[var(--ds-text-muted)]",
  };
}
