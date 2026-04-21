"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useCallback } from "react";
import type { PageMode } from "@/components/etf/etfTypes";

const TABS: { key: PageMode; label: string; icon: "table" | "compare" | "calendar" | "list" }[] = [
  { key: "holdings", label: "Holdings", icon: "table" },
  { key: "compare", label: "Compare", icon: "compare" },
  { key: "weekly", label: "Weekly", icon: "calendar" },
  { key: "changelog", label: "Changelog", icon: "list" },
];

function TabIcon({ kind }: { kind: (typeof TABS)[number]["icon"] }) {
  const cls = "h-4 w-4 shrink-0";
  switch (kind) {
    case "table":
      return (
        <svg className={cls} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden>
          <path strokeLinecap="round" strokeLinejoin="round" d="M3 10h18M3 6h18M3 14h18M3 18h18M7 3v18M12 3v18" />
        </svg>
      );
    case "compare":
      return (
        <svg className={cls} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden>
          <path strokeLinecap="round" strokeLinejoin="round" d="M8 7h12M8 12h8m-8 5h12M4 7h.01M4 12h.01M4 17h.01" />
        </svg>
      );
    case "calendar":
      return (
        <svg className={cls} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden>
          <path strokeLinecap="round" strokeLinejoin="round" d="M8 7V3m8 4V3m-9 8h10M5 21h14a2 2 0 002-2V7a2 2 0 00-2-2H5a2 2 0 00-2 2v12a2 2 0 002 2z" />
        </svg>
      );
    default:
      return (
        <svg className={cls} fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} aria-hidden>
          <path strokeLinecap="round" strokeLinejoin="round" d="M4 6h16M4 12h16M4 18h7" />
        </svg>
      );
  }
}

export default function EtfTabs({
  mode,
  onModeChange,
  compareDisabled,
}: {
  mode: PageMode;
  onModeChange: (m: PageMode) => void;
  compareDisabled: boolean;
}) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const setUrlMode = useCallback(
    (next: PageMode) => {
      onModeChange(next);
      const p = new URLSearchParams(searchParams.toString());
      p.set("mode", next);
      router.replace(`${pathname}?${p.toString()}`, { scroll: false });
    },
    [onModeChange, pathname, router, searchParams],
  );

  return (
    <div
      role="tablist"
      aria-label="ETF holdings views"
      className="flex flex-wrap gap-0 overflow-hidden rounded-lg border border-[var(--ds-border-default)]"
    >
      {TABS.map((tab) => {
        const disabled = tab.key === "compare" && compareDisabled;
        const selected = mode === tab.key;
        return (
          <button
            key={tab.key}
            type="button"
            role="tab"
            aria-selected={selected}
            aria-disabled={disabled}
            disabled={disabled}
            id={`etf-tab-${tab.key}`}
            title={
              tab.key === "compare" && compareDisabled ? "Need at least 2 snapshots to compare" : undefined
            }
            onClick={() => !disabled && setUrlMode(tab.key)}
            className={`flex items-center gap-1.5 px-3 py-2 text-sm font-medium transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-[var(--ds-ring)] disabled:cursor-not-allowed disabled:opacity-50 ${
              selected
                ? "border-b-2 border-[var(--ds-text-accent)] bg-[var(--ds-bg-card)] text-[var(--ds-text-primary)]"
                : "border-b-2 border-transparent bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] hover:bg-[var(--ds-border-muted)]"
            }`}
          >
            <TabIcon kind={tab.icon} />
            {tab.label}
          </button>
        );
      })}
    </div>
  );
}
