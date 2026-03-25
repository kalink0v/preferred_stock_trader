/** US Eastern (New York) — matches backend economic calendar display. */
export const ECONOMIC_DISPLAY_TIMEZONE = "America/New_York";

/**
 * Today's calendar date (YYYY-MM-DD) in US Eastern, for comparing API `date` fields.
 */
export function formatDateYmdInEastern(date: Date = new Date()): string {
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: ECONOMIC_DISPLAY_TIMEZONE,
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(date);
  const y = parts.find((p) => p.type === "year")?.value ?? "";
  const m = parts.find((p) => p.type === "month")?.value ?? "";
  const d = parts.find((p) => p.type === "day")?.value ?? "";
  return `${y}-${m}-${d}`;
}

/** Gregorian calendar add (US civil dates; aligns with backend bucketing). */
export function addDaysToYmd(ymd: string, deltaDays: number): string {
  const [y0, m0, d0] = ymd.split("-").map((x) => parseInt(x, 10));
  let y = y0;
  let m = m0;
  let d = d0;
  const daysInMonth = (year: number, month: number) =>
    new Date(year, month, 0).getDate();

  const step = deltaDays >= 0 ? 1 : -1;
  for (let i = 0; i < Math.abs(deltaDays); i += 1) {
    if (step > 0) {
      const dim = daysInMonth(y, m);
      if (d < dim) {
        d += 1;
      } else {
        d = 1;
        if (m < 12) {
          m += 1;
        } else {
          m = 1;
          y += 1;
        }
      }
    } else {
      if (d > 1) {
        d -= 1;
      } else {
        if (m > 1) {
          m -= 1;
        } else {
          m = 12;
          y -= 1;
        }
        d = daysInMonth(y, m);
      }
    }
  }
  return `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
}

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
