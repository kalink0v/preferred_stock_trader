"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useSession } from "next-auth/react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import {
  Button,
  Card,
  EmptyState,
  PageShell,
  Skeleton,
} from "@/components/ui";
import PaywallOverlay from "@/components/PaywallOverlay";
import RequireAuth from "@/components/RequireAuth";
import { useSubscription } from "@/hooks/useSubscription";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type SorterResultItem = {
  id: number;
  security_id: number;
  symbol: string;
  company_name: string;
  sorter_id: string;
  sorter_family: string;
  sorter_label: string;
  confidence: "high" | "medium" | "low";
  metadata: Record<string, unknown> | null;
  detected_at: string;
  expires_at: string | null;
  last_price: number | null;
  change_pct_today: number | null;
};

type SorterListResponse = {
  total: number;
  limit: number;
  offset: number;
  results: SorterResultItem[];
};

// ---------------------------------------------------------------------------
// Category definitions
// ---------------------------------------------------------------------------

type CategoryDef = {
  id: string;
  name: string;
  what: string;
  colorClass: string;
  dotClass: string;
  borderClass: string;
};

const CATEGORIES: CategoryDef[] = [
  {
    id: "all",
    name: "All Signals",
    what: "Every security currently flagged across all categories.",
    colorClass: "text-[var(--ds-text-primary)]",
    dotClass: "bg-[var(--ds-text-secondary)]",
    borderClass: "border-[var(--ds-border-card)]",
  },
  {
    id: "lifecycle",
    name: "New IPOs",
    what: "Preferreds and baby bonds that started trading within the last 30 days.",
    colorClass: "text-[var(--ds-text-secondary)]",
    dotClass: "bg-[var(--ds-text-secondary)]",
    borderClass: "border-[var(--ds-border-card)]",
  },
  {
    id: "behavioral",
    name: "Price Activity",
    what: "Unusual buying or selling pressure, range-bound chop, or abnormal price moves.",
    colorClass: "text-[var(--ds-status-info)]",
    dotClass: "bg-[var(--ds-status-info)]",
    borderClass: "border-[var(--ds-status-info)]",
  },
  {
    id: "event_driven",
    name: "News & Filings",
    what: "Volume spikes tied to recent news or SEC filings — and spikes with no apparent news.",
    colorClass: "text-[var(--ds-status-warning)]",
    dotClass: "bg-[var(--ds-status-warning)]",
    borderClass: "border-[var(--ds-status-warning)]",
  },
  {
    id: "relative_value",
    name: "Relative Value",
    what: "Same-issuer divergence, yield dislocations, or ETF flow vs. price mismatches.",
    colorClass: "text-[var(--ds-status-success)]",
    dotClass: "bg-[var(--ds-status-success)]",
    borderClass: "border-[var(--ds-status-success)]",
  },
  {
    id: "preferred_specific",
    name: "Pref Signals",
    what: "Ex-dividend behavior, rate-sensitive moves, and credit stress in preferreds.",
    colorClass: "text-[var(--ds-text-accent)]",
    dotClass: "bg-[var(--ds-text-accent)]",
    borderClass: "border-[var(--ds-text-accent)]",
  },
];

// Per-sorter plain-English descriptions shown in the card header
const SORTER_DESCRIPTIONS: Record<string, string> = {
  active_buying: "Price up with conviction: near today's high OR move ≥ +1σ for this stock. Confirmed by volume, spread narrowing, SMA-20. Ex-div adjusted.",
  active_selling: "Price down with conviction: near today's low OR move ≤ -1σ for this stock. Confirmed by volume, spread widening, SMA-20. Ex-div adjusted.",
  range_chop: "Today's price is inside the 3-day intraday high-low band (≤2%). Stock is consolidating — excluded from all other Price Activity sorters.",
  abnormal_price: "Move >3σ from the stock's 20-day mean, or a fresh 52-week high/low break. 52w is self-derived from our own price history (not FMP's rolling value) so stale or phantom extremes don't trigger false signals. Ex-div mechanical drops are backed out before measuring abnormality.",
  new_ipo: "Securities with an IPO date within the last 30 calendar days.",
  unusual_vol_news: "Volume >3× average AND a high/medium impact news article appeared within the last 24 hours.",
  unusual_vol_no_news: "Volume >3× average BUT no classified news in the last 48 hours. The unexplained move.",
  sec_filing_reaction: "Price moved >1% on the same day as a high/medium impact SEC filing.",
};

const SORTERS_NO_CONFIDENCE = new Set(["new_ipo"]);
const DEFAULT_VISIBLE_ROWS = 20;
const PAGE_SIZE = 200;

const CONF_ORDER: Record<string, number> = { high: 0, medium: 1, low: 2 };

// Sorters hidden from the page (backend still runs them, we just don't display)
const HIDDEN_SORTERS = new Set(["unusual_vol_no_news"]);

// Explicit display order — pairs that should appear side-by-side come consecutively
const SORTER_DISPLAY_ORDER: string[] = [
  "active_buying",      // row 1 col 1
  "active_selling",     // row 1 col 2
  "abnormal_price",     // row 2 col 1
  "range_chop",         // row 2 col 2
  "new_ipo",            // full-width
  "unusual_vol_news",   // row N col 1
  "sec_filing_reaction", // row N col 2
];

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function getCategoryDef(familyId: string): CategoryDef {
  return CATEGORIES.find((c) => c.id === familyId) ?? CATEGORIES[0];
}

function formatFrequency(freq: unknown): string {
  if (freq === null || freq === undefined) return "—";
  const map: Record<number, string> = { 1: "Annual", 2: "Semi-annual", 4: "Quarterly", 12: "Monthly" };
  return map[Number(freq)] ?? String(freq);
}

function fmt(v: unknown, decimals = 2, suffix = ""): string {
  if (v === null || v === undefined) return "—";
  return `${Number(v).toFixed(decimals)}${suffix}`;
}

function fmtPrice(v: number | null): string {
  if (v === null || v === undefined) return "—";
  return `$${v.toFixed(2)}`;
}

function sortItems(items: SorterResultItem[]): SorterResultItem[] {
  return [...items].sort((a, b) => {
    const cd = (CONF_ORDER[a.confidence] ?? 2) - (CONF_ORDER[b.confidence] ?? 2);
    if (cd !== 0) return cd;
    return Math.abs(b.change_pct_today ?? 0) - Math.abs(a.change_pct_today ?? 0);
  });
}

// ---------------------------------------------------------------------------
// Shared: ticker cell
// ---------------------------------------------------------------------------

function TickerCell({ symbol }: { symbol: string }) {
  return (
    <td className="py-2 pr-3 whitespace-nowrap">
      <Link
        href={`/security/${symbol}`}
        className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline text-sm"
      >
        {symbol}
      </Link>
    </td>
  );
}

// ---------------------------------------------------------------------------
// Shared: stacked price + %change (single cell)
// ---------------------------------------------------------------------------

function PriceCell({ lastPrice, changePct }: { lastPrice: number | null; changePct: number | null }) {
  const priceStr = lastPrice !== null ? `$${lastPrice.toFixed(2)}` : "—";
  const pctStr = changePct === null ? null : `${changePct >= 0 ? "+" : ""}${changePct.toFixed(2)}%`;
  const pctColor =
    changePct === null
      ? "text-[var(--ds-text-secondary)]"
      : changePct > 0
      ? "text-[var(--ds-status-success)]"
      : changePct < 0
      ? "text-[var(--ds-status-error)]"
      : "text-[var(--ds-text-secondary)]";

  return (
    <td className="py-2 pr-4 whitespace-nowrap">
      <div className="text-sm text-[var(--ds-text-secondary)] tabular-nums">{priceStr}</div>
      {pctStr !== null && (
        <div className={`text-xs font-semibold tabular-nums ${pctColor}`}>{pctStr}</div>
      )}
    </td>
  );
}

// ---------------------------------------------------------------------------
// Confidence badge
// ---------------------------------------------------------------------------

function ConfidenceBadge({ confidence }: { confidence: string }) {
  if (confidence === "high") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold bg-[color-mix(in_srgb,var(--ds-status-success)_15%,transparent)] text-[var(--ds-status-success)] border border-[color-mix(in_srgb,var(--ds-status-success)_30%,transparent)]">
        ▲ High
      </span>
    );
  }
  if (confidence === "medium") {
    return (
      <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-bold bg-[color-mix(in_srgb,var(--ds-status-warning)_15%,transparent)] text-[var(--ds-status-warning)] border border-[color-mix(in_srgb,var(--ds-status-warning)_30%,transparent)]">
        → Med
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-xs font-medium bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)]">
      – Low
    </span>
  );
}

// ---------------------------------------------------------------------------
// Signal pills (active_buying / active_selling)
// ---------------------------------------------------------------------------

const SIGNAL_LABELS: Record<string, string> = {
  // current (hybrid-gate) signals
  meaningful_change_pct: "≥0.25% move",
  unusual_z_score: "≥1.5σ",
  volume_spike: "vol spike",
  extreme_intraday_pos: "at extreme",
  spread_narrowing: "spread ↓",
  spread_widening: "spread ↑",
  above_sma20: ">SMA20",
  below_sma20: "<SMA20",
  // legacy labels (still decoded if older rows are present)
  above_yesterday_high: "↑ prev high",
  below_yesterday_low: "↓ prev low",
  strong_breakout: "strong break",
  strong_breakdown: "strong break",
  positive_change_pct: "↑ price",
  negative_change_pct: "↓ price",
  price_up: "↑ price",
  price_down: "↓ price",
  post_exdiv_buying: "ex-div adj",
};

function SignalPills({ signals }: { signals: unknown }) {
  if (!Array.isArray(signals) || signals.length === 0) return null;
  return (
    <div className="flex flex-wrap gap-1">
      {(signals as string[]).map((s) => (
        <span
          key={s}
          className="rounded px-1.5 py-0.5 text-[10px] font-medium bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] whitespace-nowrap"
        >
          {SIGNAL_LABELS[s] ?? s}
        </span>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Row: Active Buying / Selling Pressure
// ---------------------------------------------------------------------------

function BuyingSellingRow({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};
  const isBuying = item.sorter_id === "active_buying";
  const lastPrice = item.last_price ?? (typeof m.last === "number" ? m.last : null);
  const changePct = item.change_pct_today ?? (typeof m.change_pct === "number" ? m.change_pct : null);
  const volRatio = typeof m.volume_ratio === "number" ? m.volume_ratio : null;

  // Primary strength indicator from the hybrid gate: intraday position within today's
  // dayHigh-dayLow range (0 = day low, 1 = day high) or the signed z-score of today's move.
  const intradayPos = typeof m.intraday_pos === "number" ? m.intraday_pos : null;
  const zScore = typeof m.z_score === "number" ? m.z_score : null;
  const dayHigh = typeof m.day_high === "number" ? m.day_high : null;
  const dayLow = typeof m.day_low === "number" ? m.day_low : null;
  const strengthColor = isBuying ? "text-[var(--ds-status-success)]" : "text-[var(--ds-status-error)]";

  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <TickerCell symbol={item.symbol} />
      <PriceCell lastPrice={lastPrice} changePct={changePct} />
      {/* Primary strength: intraday position and/or signed z-score */}
      <td className="py-2 pr-3 whitespace-nowrap">
        {intradayPos !== null ? (
          <div className={`text-sm font-semibold tabular-nums ${strengthColor}`}>
            {(intradayPos * 100).toFixed(0)}% of day
          </div>
        ) : null}
        {zScore !== null ? (
          <div className="text-[10px] text-[var(--ds-text-secondary)] tabular-nums">
            z={zScore.toFixed(1)}σ
            {dayHigh !== null && dayLow !== null
              ? ` · ${dayLow.toFixed(2)}–${dayHigh.toFixed(2)}`
              : ""}
          </div>
        ) : null}
      </td>
      <td className="py-2 pr-3 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">
        {volRatio !== null ? `${volRatio.toFixed(1)}×` : "—"}
      </td>
      <td className="py-2 pr-3">
        <SignalPills signals={m.signals} />
      </td>
      <td className="py-2">
        <ConfidenceBadge confidence={item.confidence} />
      </td>
    </tr>
  );
}

function BuyingSellingHeader({ isBuying }: { isBuying: boolean }) {
  return (
    <thead>
      <tr className="text-left">
        {["Ticker", "Price", isBuying ? "Day Position" : "Day Position", "Vol", "Signals", "Signal"].map((h) => (
          <th key={h} className="pb-2 pr-3 text-xs font-medium text-[var(--ds-text-secondary)] uppercase tracking-wide whitespace-nowrap">
            {h}
          </th>
        ))}
      </tr>
    </thead>
  );
}

// ---------------------------------------------------------------------------
// Row: Abnormal Price Behavior
// ---------------------------------------------------------------------------

function AbnormalTrigger({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};
  const reasons = Array.isArray(m.reasons) ? (m.reasons as string[]) : [];
  const zScore = typeof m.z_score === "number" ? m.z_score : null;
  const exDivAdjusted = m.ex_div_adjusted === true;
  const divAmount = typeof m.div_amount === "number" ? m.div_amount : null;
  const divYieldPct = typeof m.div_yield_pct === "number" ? m.div_yield_pct : null;

  const pills: React.ReactNode[] = [];

  if (reasons.includes("52w_high_break")) {
    pills.push(
      <span key="52h" className="rounded px-2 py-0.5 text-xs font-bold bg-[color-mix(in_srgb,var(--ds-status-success)_15%,transparent)] text-[var(--ds-status-success)] whitespace-nowrap">
        52W HIGH
      </span>
    );
  }
  if (reasons.includes("52w_low_break")) {
    pills.push(
      <span key="52l" className="rounded px-2 py-0.5 text-xs font-bold bg-[color-mix(in_srgb,var(--ds-status-error)_15%,transparent)] text-[var(--ds-status-error)] whitespace-nowrap">
        52W LOW
      </span>
    );
  }
  if (reasons.includes("statistical_outlier") && zScore !== null) {
    pills.push(
      <span key="z" className="rounded px-2 py-0.5 text-xs font-bold bg-[color-mix(in_srgb,var(--ds-status-warning)_15%,transparent)] text-[var(--ds-status-warning)] whitespace-nowrap">
        Z={zScore.toFixed(1)}σ
      </span>
    );
  } else if (reasons.includes("statistical_outlier")) {
    pills.push(
      <span key="z2" className="rounded px-2 py-0.5 text-xs font-bold bg-[color-mix(in_srgb,var(--ds-status-warning)_15%,transparent)] text-[var(--ds-status-warning)] whitespace-nowrap">
        Outlier
      </span>
    );
  }

  if (exDivAdjusted) {
    const tooltip =
      divAmount !== null && divYieldPct !== null
        ? `Ex-dividend drop of $${divAmount.toFixed(4)} (${divYieldPct.toFixed(2)}%) backed out of today's move before measuring abnormality`
        : "Ex-dividend mechanical drop backed out before measuring abnormality";
    pills.push(
      <span
        key="exdiv"
        title={tooltip}
        className="rounded px-2 py-0.5 text-xs font-medium bg-[var(--ds-bg-elevated)] text-[var(--ds-text-secondary)] border border-[var(--ds-border-card)] whitespace-nowrap"
      >
        ex-div adj
      </span>
    );
  }

  return <div className="flex gap-1 flex-wrap">{pills.length > 0 ? pills : <span className="text-[var(--ds-text-secondary)] text-xs">—</span>}</div>;
}

function AbnormalPriceRow({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};
  const lastPrice = item.last_price ?? (typeof m.last === "number" ? m.last : null);
  const changePct = item.change_pct_today ?? (typeof m.change_pct === "number" ? m.change_pct : null);

  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <TickerCell symbol={item.symbol} />
      <PriceCell lastPrice={lastPrice} changePct={changePct} />
      <td className="py-2 pr-3">
        <AbnormalTrigger item={item} />
      </td>
      <td className="py-2">
        <ConfidenceBadge confidence={item.confidence} />
      </td>
    </tr>
  );
}

function AbnormalPriceHeader() {
  return (
    <thead>
      <tr className="text-left">
        {["Ticker", "Price", "Trigger", "Signal"].map((h) => (
          <th key={h} className="pb-2 pr-3 text-xs font-medium text-[var(--ds-text-secondary)] uppercase tracking-wide whitespace-nowrap">
            {h}
          </th>
        ))}
      </tr>
    </thead>
  );
}

// ---------------------------------------------------------------------------
// Row: Range / Chop
// ---------------------------------------------------------------------------

function RangeChopRow({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};
  const lastPrice = item.last_price ?? (typeof m.last === "number" ? m.last : null);
  const changePct = item.change_pct_today;
  const high3d = typeof m.high_3d === "number" ? m.high_3d : null;
  const low3d = typeof m.low_3d === "number" ? m.low_3d : null;
  const rangePct3d = typeof m.range_pct_3d === "number" ? m.range_pct_3d : null;
  const dataDays = typeof m.data_days === "number" ? m.data_days : null;
  const rsi = typeof m.rsi_14 === "number" ? m.rsi_14 : null;

  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <TickerCell symbol={item.symbol} />
      <PriceCell lastPrice={lastPrice} changePct={changePct} />
      {/* 3-day range band */}
      <td className="py-2 pr-3 whitespace-nowrap">
        {high3d !== null && low3d !== null ? (
          <>
            <div className="text-sm text-[var(--ds-text-secondary)] tabular-nums">
              ${low3d.toFixed(2)}–${high3d.toFixed(2)}
            </div>
            <div className="text-xs text-[var(--ds-text-secondary)] tabular-nums">
              {rangePct3d !== null ? `${rangePct3d.toFixed(2)}% band` : ""}
              {dataDays !== null ? ` · ${dataDays}d` : ""}
            </div>
          </>
        ) : (
          <span className="text-sm text-[var(--ds-text-secondary)]">—</span>
        )}
      </td>
      {/* RSI */}
      <td className="py-2 pr-3 whitespace-nowrap">
        {rsi !== null ? (
          <span className="text-sm text-[var(--ds-text-secondary)] tabular-nums">
            RSI {rsi.toFixed(1)}
          </span>
        ) : (
          <span className="text-sm text-[var(--ds-text-secondary)]">—</span>
        )}
      </td>
      <td className="py-2">
        <ConfidenceBadge confidence={item.confidence} />
      </td>
    </tr>
  );
}

function RangeChopHeader() {
  return (
    <thead>
      <tr className="text-left">
        {["Ticker", "Price", "3D Range", "RSI", "Signal"].map((h) => (
          <th key={h} className="pb-2 pr-3 text-xs font-medium text-[var(--ds-text-secondary)] uppercase tracking-wide whitespace-nowrap">
            {h}
          </th>
        ))}
      </tr>
    </thead>
  );
}

// ---------------------------------------------------------------------------
// Row: Event-Driven (unusual vol + news/no-news / SEC reaction)
// ---------------------------------------------------------------------------

function EventDrivenDetail({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};

  if (item.sorter_id === "unusual_vol_news") {
    const headline = typeof m.news_headline === "string" ? m.news_headline : null;
    const cat = typeof m.news_impact_category === "string" ? m.news_impact_category : null;
    return (
      <td className="py-2 pr-3 max-w-xs">
        {headline ? (
          <span className="text-xs text-[var(--ds-text-secondary)] line-clamp-2" title={headline}>
            {cat ? <strong className="text-[var(--ds-text-primary)]">[{cat}]</strong> : null}{" "}
            {headline}
          </span>
        ) : (
          <span className="text-xs text-[var(--ds-text-secondary)]">—</span>
        )}
      </td>
    );
  }

  if (item.sorter_id === "unusual_vol_no_news") {
    return (
      <td className="py-2 pr-3 whitespace-nowrap">
        <span className="rounded px-2 py-0.5 text-xs font-medium bg-[color-mix(in_srgb,var(--ds-status-warning)_12%,transparent)] text-[var(--ds-status-warning)]">
          No news 48h
        </span>
      </td>
    );
  }

  if (item.sorter_id === "sec_filing_reaction") {
    const formType = typeof m.form_type === "string" ? m.form_type : null;
    const cat = typeof m.impact_category === "string" ? m.impact_category : null;
    return (
      <td className="py-2 pr-3 whitespace-nowrap">
        {formType ? (
          <span className="rounded px-2 py-0.5 text-xs font-bold bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-primary)]">
            {formType}
          </span>
        ) : null}
        {cat ? <span className="ml-1 text-xs text-[var(--ds-text-secondary)]">{cat}</span> : null}
      </td>
    );
  }

  return <td className="py-2 pr-3 text-xs text-[var(--ds-text-secondary)]">—</td>;
}

function EventDrivenRow({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};
  const lastPrice = item.last_price ?? (typeof m.last === "number" ? m.last : null);
  const changePct = item.change_pct_today ?? (typeof m.change_pct === "number" ? m.change_pct : null);
  const volRatio = typeof m.volume_ratio === "number" ? m.volume_ratio : null;

  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <TickerCell symbol={item.symbol} />
      <PriceCell lastPrice={lastPrice} changePct={changePct} />
      <td className="py-2 pr-3 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">
        {volRatio !== null ? `${volRatio.toFixed(1)}×` : "—"}
      </td>
      <EventDrivenDetail item={item} />
      <td className="py-2">
        <ConfidenceBadge confidence={item.confidence} />
      </td>
    </tr>
  );
}

function EventDrivenHeader({ sorterId }: { sorterId: string }) {
  const detailLabel =
    sorterId === "unusual_vol_news" ? "News" :
    sorterId === "unusual_vol_no_news" ? "Status" : "Filing";
  return (
    <thead>
      <tr className="text-left">
        {["Ticker", "Price", "Vol", detailLabel, "Signal"].map((h) => (
          <th key={h} className="pb-2 pr-3 text-xs font-medium text-[var(--ds-text-secondary)] uppercase tracking-wide whitespace-nowrap">
            {h}
          </th>
        ))}
      </tr>
    </thead>
  );
}

// ---------------------------------------------------------------------------
// Row: New IPO
// ---------------------------------------------------------------------------

function IpoTableHeader() {
  return (
    <thead>
      <tr className="text-left">
        {["Ticker", "Price", "Age", "Par", "Coupon", "Seniority", "Frequency"].map((h) => (
          <th key={h} className="pb-2 pr-4 text-xs font-medium text-[var(--ds-text-secondary)] uppercase tracking-wide whitespace-nowrap">
            {h}
          </th>
        ))}
      </tr>
    </thead>
  );
}

function IpoSorterRow({ item }: { item: SorterResultItem }) {
  const m = item.metadata ?? {};
  const daysSince = typeof m.days_since_ipo === "number" ? `${m.days_since_ipo}d` : "—";
  const par = typeof m.par === "number" ? `$${m.par.toFixed(2)}` : "—";
  const coupon = typeof m.coupon === "number" ? `${m.coupon.toFixed(3)}%` : "—";
  const seniority = typeof m.seniority === "string" ? m.seniority : "—";
  const frequency = formatFrequency(m.frequency);

  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <td className="py-2 pr-4 whitespace-nowrap">
        <Link href={`/security/${item.symbol}`} className="font-mono font-semibold text-[var(--ds-text-accent)] hover:underline text-sm">
          {item.symbol}
        </Link>
      </td>
      <PriceCell lastPrice={item.last_price} changePct={item.change_pct_today} />
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">{daysSince}</td>
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">{par}</td>
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] tabular-nums whitespace-nowrap">{coupon}</td>
      <td className="py-2 pr-4 text-sm text-[var(--ds-text-secondary)] whitespace-nowrap">{seniority}</td>
      <td className="py-2 text-sm text-[var(--ds-text-secondary)] whitespace-nowrap">{frequency}</td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Row dispatcher — picks the right row renderer per sorter_id
// ---------------------------------------------------------------------------

function SorterTableHead({ sorterId }: { sorterId: string }) {
  if (sorterId === "new_ipo") return <IpoTableHeader />;
  if (sorterId === "active_buying") return <BuyingSellingHeader isBuying={true} />;
  if (sorterId === "active_selling") return <BuyingSellingHeader isBuying={false} />;
  if (sorterId === "abnormal_price") return <AbnormalPriceHeader />;
  if (sorterId === "range_chop") return <RangeChopHeader />;
  if (["unusual_vol_news", "unusual_vol_no_news", "sec_filing_reaction"].includes(sorterId))
    return <EventDrivenHeader sorterId={sorterId} />;
  // Generic fallback header
  return (
    <thead>
      <tr className="text-left">
        {["Ticker", "Price", "Signal"].map((h) => (
          <th key={h} className="pb-2 pr-3 text-xs font-medium text-[var(--ds-text-secondary)] uppercase tracking-wide whitespace-nowrap">{h}</th>
        ))}
      </tr>
    </thead>
  );
}

function SorterRow({ item }: { item: SorterResultItem }) {
  const sid = item.sorter_id;
  if (sid === "new_ipo") return <IpoSorterRow item={item} />;
  if (sid === "active_buying" || sid === "active_selling") return <BuyingSellingRow item={item} />;
  if (sid === "abnormal_price") return <AbnormalPriceRow item={item} />;
  if (sid === "range_chop") return <RangeChopRow item={item} />;
  if (["unusual_vol_news", "unusual_vol_no_news", "sec_filing_reaction"].includes(sid))
    return <EventDrivenRow item={item} />;

  // Generic fallback row
  return (
    <tr className="border-b border-[var(--ds-border-card)] hover:bg-[var(--ds-bg-card-hover)] transition-colors">
      <TickerCell symbol={item.symbol} />
      <PriceCell lastPrice={item.last_price} changePct={item.change_pct_today} />
      {!SORTERS_NO_CONFIDENCE.has(sid) && (
        <td className="py-2">
          <ConfidenceBadge confidence={item.confidence} />
        </td>
      )}
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Category selector
// ---------------------------------------------------------------------------

function CategorySelector({
  counts,
  selected,
  onSelect,
}: {
  counts: Record<string, number>;
  selected: string;
  onSelect: (id: string) => void;
}) {
  return (
    <div className="grid gap-2 grid-cols-2 sm:grid-cols-3 xl:grid-cols-6 mb-6">
      {CATEGORIES.map((cat) => {
        const count =
          cat.id === "all"
            ? Object.values(counts).reduce((a, b) => a + b, 0)
            : (counts[cat.id] ?? 0);
        const isActive = selected === cat.id;
        const hasSignals = count > 0;

        return (
          <button
            key={cat.id}
            onClick={() => onSelect(cat.id)}
            className={[
              "relative text-left rounded-xl border-2 px-3 py-3 transition-all",
              isActive
                ? `${cat.borderClass} bg-[var(--ds-bg-card)]`
                : "border-transparent bg-[var(--ds-bg-card)] hover:border-[var(--ds-border-card)]",
              !hasSignals && cat.id !== "all" ? "opacity-50" : "",
            ].join(" ")}
          >
            <span className={`inline-block h-2 w-2 rounded-full mb-2 ${cat.dotClass}`} />
            <div className="flex items-baseline gap-1.5 flex-wrap">
              <span className={`text-sm font-semibold ${isActive ? cat.colorClass : "text-[var(--ds-text-primary)]"}`}>
                {cat.name}
              </span>
              {hasSignals && (
                <span className={`text-xs font-mono font-bold ${cat.colorClass}`}>{count}</span>
              )}
            </div>
            <p className="mt-0.5 text-[11px] leading-snug text-[var(--ds-text-secondary)]">
              {cat.what}
            </p>
          </button>
        );
      })}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Signal card — one per active sorter_id
// ---------------------------------------------------------------------------

function SignalCard({
  sorterId,
  sorterLabel,
  family,
  items,
}: {
  sorterId: string;
  sorterLabel: string;
  family: string;
  items: SorterResultItem[];
}) {
  const [expanded, setExpanded] = useState(false);
  const sorted = sortItems(items);
  const displayed = expanded ? sorted : sorted.slice(0, DEFAULT_VISIBLE_ROWS);
  const hasMore = items.length > DEFAULT_VISIBLE_ROWS;
  const cat = getCategoryDef(family);
  const description = SORTER_DESCRIPTIONS[sorterId] ?? cat.what;

  // Count by confidence for the header summary
  const highCount = items.filter((i) => i.confidence === "high").length;
  const medCount = items.filter((i) => i.confidence === "medium").length;

  return (
    <Card className="p-0 overflow-hidden flex flex-col">
      {/* Header */}
      <div className={`px-4 pt-4 pb-3 border-b border-[var(--ds-border-card)] border-l-4 ${cat.borderClass}`}>
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <h3 className="font-semibold text-[var(--ds-text-primary)] text-sm">{sorterLabel}</h3>
              {/* Confidence summary pills — only for sorters that use confidence */}
              {!SORTERS_NO_CONFIDENCE.has(sorterId) && (
                <div className="flex gap-1">
                  {highCount > 0 && (
                    <span className="rounded-full px-2 py-0.5 text-[10px] font-bold bg-[color-mix(in_srgb,var(--ds-status-success)_15%,transparent)] text-[var(--ds-status-success)]">
                      {highCount} high
                    </span>
                  )}
                  {medCount > 0 && (
                    <span className="rounded-full px-2 py-0.5 text-[10px] font-bold bg-[color-mix(in_srgb,var(--ds-status-warning)_15%,transparent)] text-[var(--ds-status-warning)]">
                      {medCount} med
                    </span>
                  )}
                </div>
              )}
            </div>
            <p className="text-[11px] text-[var(--ds-text-secondary)] mt-0.5 leading-snug">
              {description}
            </p>
          </div>
          <span className="text-sm font-mono font-bold shrink-0 text-[var(--ds-text-secondary)]">
            {items.length}
          </span>
        </div>
      </div>

      {/* Table */}
      <div className="px-4 py-2">
        <table className="w-full table-auto">
          <SorterTableHead sorterId={sorterId} />
          <tbody>
            {displayed.map((item) => (
              <SorterRow key={item.id} item={item} />
            ))}
          </tbody>
        </table>
        {hasMore && (
          <button
            onClick={() => setExpanded((v) => !v)}
            className="mt-1 mb-1 text-xs text-[var(--ds-text-accent)] hover:underline"
          >
            {expanded ? "Show fewer" : `Show all ${items.length}`}
          </button>
        )}
      </div>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Main content
// ---------------------------------------------------------------------------

function StocksortersContent() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  const [activeCategory, setActiveCategory] = useState("all");
  const [allResults, setAllResults] = useState<SorterResultItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);

  const fetchResults = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiGet<SorterListResponse>(
        `/api/stocksorters?limit=${PAGE_SIZE}&offset=0`,
        { headers: buildAuthHeaders(accessToken) }
      );
      setAllResults(data.results);
      setLastRefreshed(new Date());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load sorter results.");
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    fetchResults();
  }, [fetchResults]);

  const filtered =
    activeCategory === "all"
      ? allResults
      : allResults.filter((r) => r.sorter_family === activeCategory);

  const counts = allResults.reduce<Record<string, number>>((acc, r) => {
    acc[r.sorter_family] = (acc[r.sorter_family] ?? 0) + 1;
    return acc;
  }, {});

  const grouped = filtered.reduce<Record<string, SorterResultItem[]>>((acc, item) => {
    (acc[item.sorter_id] ||= []).push(item);
    return acc;
  }, {});

  // Filter hidden sorters, then sort by explicit display order
  const sorterIds = Object.keys(grouped)
    .filter((sid) => !HIDDEN_SORTERS.has(sid))
    .sort((a, b) => {
      const ai = SORTER_DISPLAY_ORDER.indexOf(a);
      const bi = SORTER_DISPLAY_ORDER.indexOf(b);
      return (ai === -1 ? 999 : ai) - (bi === -1 ? 999 : bi);
    });

  return (
    <PageShell>
      {/* Hero */}
      <div className="mb-6">
        <h1 className="text-2xl font-bold text-[var(--ds-text-primary)]">Stocksorters</h1>
        <p className="mt-1 text-[var(--ds-text-secondary)] text-sm max-w-2xl">
          Preferred stocks and baby bonds automatically grouped by what they&apos;re doing right now — new listings, price activity, news-driven moves, and more.
        </p>
        <div className="flex items-center gap-4 mt-3 flex-wrap">
          <span className="text-xs text-[var(--ds-text-secondary)]">
            {loading
              ? "Scanning…"
              : `${allResults.length} active signal${allResults.length !== 1 ? "s" : ""}${
                  lastRefreshed ? ` · Refreshed ${lastRefreshed.toLocaleTimeString()}` : ""
                }`}
          </span>
          <Button variant="ghost" size="sm" onClick={fetchResults} disabled={loading}>
            Refresh
          </Button>
        </div>
      </div>

      {/* Category selector */}
      <CategorySelector counts={counts} selected={activeCategory} onSelect={setActiveCategory} />

      {/* Error */}
      {error && (
        <div className="rounded-lg border border-[var(--ds-status-error)] bg-[var(--ds-bg-card)] px-4 py-3 text-sm text-[var(--ds-status-error)] mb-4">
          {error}
        </div>
      )}

      {/* Results */}
      {loading ? (
        <div className="grid gap-4 md:grid-cols-2">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-48 rounded-xl" />
          ))}
        </div>
      ) : sorterIds.length === 0 ? (
        <EmptyState
          heading={
            activeCategory === "all"
              ? "No active signals right now"
              : `No ${CATEGORIES.find((c) => c.id === activeCategory)?.name ?? activeCategory} signals right now`
          }
          message={
            activeCategory !== "all"
              ? "Try switching to 'All Signals' to see what's currently active."
              : "Signals update daily for new IPOs, and every 5 minutes during market hours for price and event categories."
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {sorterIds.map((sid) => {
            const items = grouped[sid];
            const first = items[0];
            // IPO card has more columns — give it full width
            const isWide = sid === "new_ipo";
            return (
              <div key={sid} className={isWide ? "md:col-span-2" : ""}>
                <SignalCard
                  sorterId={sid}
                  sorterLabel={first.sorter_label}
                  family={first.sorter_family}
                  items={items}
                />
              </div>
            );
          })}
        </div>
      )}
    </PageShell>
  );
}

// ---------------------------------------------------------------------------
// Tier gate
// ---------------------------------------------------------------------------

function StocksortersGated() {
  const { isPro } = useSubscription();
  if (!isPro) {
    return <PaywallOverlay reason="free-tier" featureName="Stocksorters" />;
  }
  return <StocksortersContent />;
}

// ---------------------------------------------------------------------------
// Page export
// ---------------------------------------------------------------------------

export default function StocksortersPage() {
  return (
    <RequireAuth
      redirectPath="/stocksorters"
      title="Stocksorters"
      description="Sign in to access Stocksorters signals."
    >
      <StocksortersGated />
    </RequireAuth>
  );
}
