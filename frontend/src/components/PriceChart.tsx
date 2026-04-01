"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSession } from "next-auth/react";
import {
  createChart,
  createSeriesMarkers,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
  type ISeriesMarkersPluginApi,
  type CandlestickData,
  type LineData,
  type HistogramData,
  type Time,
  type SeriesMarker,
} from "lightweight-charts";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { hasAccessToken } from "@/lib/proFetchGuard";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type OHLCBar = {
  date: string;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
};

type ChartResponse = {
  symbol: string;
  range: string;
  candles: OHLCBar[];
  source: string;
};

type HoverInfo = {
  date: string;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
  isUp: boolean;
};

type ChartType = "candlestick" | "line";
type Range = "1D" | "1W" | "1M" | "3M" | "6M" | "1Y" | "5Y" | "All";

const RANGES: Range[] = ["1D", "1W", "1M", "3M", "6M", "1Y", "5Y", "All"];

// Chart news marker — matches backend ChartMarker schema
export type ChartNewsMarker = {
  date: string;             // YYYY-MM-DD
  impact_level: string;
  impact_category: string | null;
  headline: string;
  reason: string | null;
  expected_price_move: string | null;
  source_url: string;
  source_name: string | null;
  article_id: number;
  affected_tickers: string[];
  // Phase 11: source type differentiation
  source_type: "news" | "sec_filing";
  form_type: string | null;
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function fmtPrice(v: number | null): string {
  return v != null ? v.toFixed(2) : "—";
}

function fmtVol(v: number | null): string {
  if (v == null) return "—";
  if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(2)}M`;
  if (v >= 1_000) return `${(v / 1_000).toFixed(1)}K`;
  return v.toString();
}

function fmtCategory(raw: string | null): string {
  if (!raw) return "";
  return raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

/**
 * Snap a news date to the nearest available candle date (for weekend/holiday articles).
 * candleDates must already be sorted ascending. Returns the nearest date >= newsDate,
 * or the last candle date if the article is newer than all candles.
 */
function snapToTradingDate(newsDate: string, sortedCandleDates: string[]): string | null {
  if (sortedCandleDates.length === 0) return null;
  const found = sortedCandleDates.find((d) => d >= newsDate);
  return found ?? sortedCandleDates[sortedCandleDates.length - 1];
}

/**
 * Build a map from snapped-trading-date → list of articles, given pre-sorted candle dates.
 * Called once when markers or candle data change, not on every render/hover.
 */
function buildMarkerDateMap(
  markers: ChartNewsMarker[],
  sortedCandleDates: string[],
): Map<string, ChartNewsMarker[]> {
  const map = new Map<string, ChartNewsMarker[]>();
  for (const nm of markers) {
    const snapped = snapToTradingDate(nm.date, sortedCandleDates);
    if (!snapped) continue;
    if (!map.has(snapped)) map.set(snapped, []);
    map.get(snapped)!.push(nm);
  }
  return map;
}

/**
 * Map impact_category to marker shape and label for Lightweight Charts.
 * SEC filing markers use square shapes to distinguish from news circle markers.
 */
function categoryToMarkerStyle(
  category: string | null,
  sourceType: "news" | "sec_filing" = "news",
): {
  shape: "circle" | "square" | "arrowUp" | "arrowDown";
  color: string;
  textColor: string;
  label: string;
} {
  const cat = (category ?? "").toLowerCase();
  const isSec = sourceType === "sec_filing";

  // ── SEC-specific categories ──────────────────────────────────────────────
  if (isSec) {
    if (cat === "material_agreement_termination")
      return { shape: "square", color: "#ef4444", textColor: "#fff", label: "8K" };
    if (cat === "bankruptcy_receivership")
      return { shape: "square", color: "#ef4444", textColor: "#fff", label: "!" };
    if (cat === "default_triggering_event")
      return { shape: "square", color: "#ef4444", textColor: "#fff", label: "DEF" };
    if (cat === "delisting_notice" || cat === "preferred_delisting")
      return { shape: "arrowDown", color: "#ef4444", textColor: "#fff", label: "DEL" };
    if (cat === "rights_modification")
      return { shape: "square", color: "#f97316", textColor: "#fff", label: "MOD" };
    if (cat === "financial_restatement")
      return { shape: "square", color: "#ef4444", textColor: "#fff", label: "RST" };
    if (cat === "preferred_issuance" || cat === "listed_notes")
      return { shape: "square", color: "#f59e0b", textColor: "#fff", label: "NEW" };
    if (cat === "preferred_conversion")
      return { shape: "square", color: "#f97316", textColor: "#fff", label: "CVT" };
    if (cat === "earnings_coverage")
      return { shape: "square", color: "#f59e0b", textColor: "#fff", label: "ERN" };
    // SEC categories that overlap with news — use square to distinguish
    if (cat.includes("redemption") || cat === "redemption_notice")
      return { shape: "square", color: "#f97316", textColor: "#fff", label: "R" };
    if (cat.includes("dividend") && (cat.includes("suspend") || cat.includes("defer") || cat.includes("omit") || cat.includes("cut")))
      return { shape: "square", color: "#ef4444", textColor: "#fff", label: "D" };
    // All other SEC categories
    return { shape: "square", color: "#64748b", textColor: "#fff", label: "SEC" };
  }

  // ── News categories ───────────────────────────────────────────────────────
  if (cat.includes("dividend") && (cat.includes("cut") || cat.includes("suspend") || cat.includes("defer") || cat.includes("omit"))) {
    return { shape: "circle", color: "#ef4444", textColor: "#fff", label: "D" };
  }
  if (cat.includes("redemption") || cat.includes("call_notice") || cat.includes("call notice")) {
    return { shape: "circle", color: "#f97316", textColor: "#fff", label: "R" };
  }
  if (cat.includes("downgrade")) {
    return { shape: "arrowDown", color: "#ef4444", textColor: "#fff", label: "⬇" };
  }
  if (cat.includes("upgrade")) {
    return { shape: "arrowUp", color: "#22c55e", textColor: "#fff", label: "⬆" };
  }
  if (cat.includes("bankruptcy") || cat.includes("restructur")) {
    return { shape: "square", color: "#ef4444", textColor: "#fff", label: "!" };
  }
  if (cat.includes("tender") || cat.includes("exchange_offer") || cat.includes("exchange offer")) {
    return { shape: "circle", color: "#3b82f6", textColor: "#fff", label: "T" };
  }
  if (cat.includes("issuance") || cat.includes("offering")) {
    return { shape: "circle", color: "#f59e0b", textColor: "#fff", label: "N" };
  }
  return { shape: "circle", color: "#ef4444", textColor: "#fff", label: "!" };
}

// ---------------------------------------------------------------------------
// Marker Popover Component (39.30)
// ---------------------------------------------------------------------------

type MarkerPopoverProps = {
  articles: ChartNewsMarker[];
  onClose: () => void;
  symbol: string;
  isCommonStock: boolean;
};

function MarkerPopover({ articles, onClose, symbol, isCommonStock }: MarkerPopoverProps) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [onClose]);

  if (articles.length === 0) return null;
  const dateLabel = articles[0].date;

  const newsArticles = articles.filter((a) => a.source_type !== "sec_filing");
  const secFilings = articles.filter((a) => a.source_type === "sec_filing");
  const hasBothTypes = newsArticles.length > 0 && secFilings.length > 0;

  function EntryBadge({ art }: { art: ChartNewsMarker }) {
    const style = categoryToMarkerStyle(art.impact_category, art.source_type);
    return (
      <span
        className="inline-block px-1.5 py-0.5 rounded text-[10px] font-bold text-white"
        style={{ backgroundColor: style.color }}
      >
        {fmtCategory(art.impact_category) || "High Impact"}
      </span>
    );
  }

  function NewsEntry({ art }: { art: ChartNewsMarker }) {
    return (
      <div className="px-3 py-3 space-y-1.5">
        <div className="flex items-center gap-1.5">
          <EntryBadge art={art} />
        </div>
        <a
          href={art.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="block text-slate-100 hover:text-sky-300 leading-snug font-medium transition-colors"
        >
          {art.headline}
        </a>
        {art.reason && <p className="text-slate-400 leading-relaxed">{art.reason}</p>}
        {art.expected_price_move && (
          <div className="flex items-center gap-1.5 text-slate-400">
            <span className="text-slate-500">Expected move:</span>
            <span className="font-mono text-slate-200">{art.expected_price_move}</span>
          </div>
        )}
        {art.affected_tickers.length > 0 && (
          <div className="flex flex-wrap items-center gap-1">
            <span className="text-slate-500 uppercase tracking-wide text-[9px]">
              {isCommonStock ? "Preferred Issues Affected:" : "Affected:"}
            </span>
            {art.affected_tickers.map((t) => (
              <Link
                key={t}
                href={`/security/${t}`}
                onClick={onClose}
                className="text-[10px] px-1.5 py-0.5 rounded bg-violet-900/60 text-violet-300 border border-violet-700/40 hover:bg-violet-800/60 transition-colors font-medium"
              >
                {t}
              </Link>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2 pt-0.5">
          <span className="text-slate-600">{art.source_name ?? "Unknown"}</span>
          <Link
            href={`/news?symbol=${encodeURIComponent(symbol)}`}
            onClick={onClose}
            className="text-sky-400 hover:text-sky-300 ml-auto transition-colors"
          >
            View in News →
          </Link>
        </div>
      </div>
    );
  }

  function SecFilingEntry({ art }: { art: ChartNewsMarker }) {
    return (
      <div className="px-3 py-3 space-y-1.5">
        <div className="flex items-center gap-1.5 flex-wrap">
          <EntryBadge art={art} />
          {art.form_type && (
            <span className="inline-block px-1.5 py-0.5 rounded text-[10px] font-bold bg-slate-700 text-slate-300 border border-slate-600">
              {art.form_type}
            </span>
          )}
        </div>
        <a
          href={art.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="block text-slate-100 hover:text-sky-300 leading-snug font-medium transition-colors"
        >
          {art.headline}
        </a>
        {art.reason && <p className="text-slate-400 leading-relaxed">{art.reason}</p>}
        {art.expected_price_move && art.expected_price_move !== "unknown" && (
          <div className="flex items-center gap-1.5 text-slate-400">
            <span className="text-slate-500">Expected move:</span>
            <span className="font-mono text-slate-200">{art.expected_price_move}</span>
          </div>
        )}
        {art.affected_tickers.length > 0 && (
          <div className="flex flex-wrap items-center gap-1">
            <span className="text-slate-500 uppercase tracking-wide text-[9px]">
              {isCommonStock ? "Preferred Issues Affected:" : "Affected:"}
            </span>
            {art.affected_tickers.map((t) => (
              <Link
                key={t}
                href={`/security/${t}`}
                onClick={onClose}
                className="text-[10px] px-1.5 py-0.5 rounded bg-violet-900/60 text-violet-300 border border-violet-700/40 hover:bg-violet-800/60 transition-colors font-medium"
              >
                {t}
              </Link>
            ))}
          </div>
        )}
        <div className="flex items-center gap-2 pt-0.5">
          <a
            href={art.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="text-slate-500 hover:text-slate-300 transition-colors"
          >
            View on SEC ↗
          </a>
          <Link
            href={`/sec-filings?symbol=${encodeURIComponent(symbol)}`}
            onClick={onClose}
            className="text-sky-400 hover:text-sky-300 ml-auto transition-colors"
          >
            View all filings →
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div
      ref={ref}
      className="absolute z-50 top-2 right-2 w-80 max-h-[400px] overflow-y-auto rounded-xl border border-red-800/60 bg-slate-950 shadow-2xl text-xs"
      style={{ backdropFilter: "blur(4px)" }}
    >
      {/* Header */}
      <div className="flex items-center justify-between px-3 py-2 border-b border-slate-800 sticky top-0 bg-slate-950">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-red-500 flex-shrink-0" />
          <span className="font-semibold text-red-300">
            {articles.length === 1 ? "Market-Moving Event" : `${articles.length} Events`}
          </span>
          <span className="text-slate-500">{dateLabel}</span>
        </div>
        <button
          onClick={onClose}
          className="text-slate-500 hover:text-slate-300 transition-colors text-sm leading-none"
          aria-label="Close"
        >
          ✕
        </button>
      </div>

      {/* Entries, grouped by type when both present */}
      <div className="divide-y divide-slate-800">
        {hasBothTypes ? (
          <>
            <div className="px-3 pt-2 pb-0.5">
              <span className="text-[9px] uppercase tracking-widest text-slate-500 font-semibold">News Events</span>
            </div>
            {newsArticles.map((art) => (
              <NewsEntry key={art.article_id} art={art} />
            ))}
            <div className="px-3 pt-2 pb-0.5">
              <span className="text-[9px] uppercase tracking-widest text-slate-500 font-semibold">SEC Filings</span>
            </div>
            {secFilings.map((art) => (
              <SecFilingEntry key={art.article_id} art={art} />
            ))}
          </>
        ) : (
          articles.map((art) =>
            art.source_type === "sec_filing"
              ? <SecFilingEntry key={art.article_id} art={art} />
              : <NewsEntry key={art.article_id} art={art} />
          )
        )}
      </div>
    </div>
  );
}

type ChartMarkersApiResponse = {
  markers: ChartNewsMarker[];
};

type ExDivMarker = {
  date: string; // YYYY-MM-DD
  amount: number | null;
  is_suspended: boolean;
};

type ExDivDatesResponse = { symbol: string; dates: ExDivMarker[] };

/** Mirrors backend `securities._RANGE_DAYS` for ex-div fetch window. */
const _RANGE_DAYS: Record<Range, number> = {
  "1D": 2,
  "1W": 10,
  "1M": 35,
  "3M": 100,
  "6M": 195,
  "1Y": 380,
  "5Y": 1830,
  All: 7300,
};

// ---------------------------------------------------------------------------
// Ex-div popover (ex-dividend chart markers)
// ---------------------------------------------------------------------------

function ExDivPopover({ marker, onClose }: { marker: ExDivMarker; onClose: () => void }) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) onClose();
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") onClose();
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [onClose]);

  return (
    <div
      ref={ref}
      className="absolute z-50 bottom-2 left-2 w-72 max-h-[280px] overflow-y-auto rounded-xl border border-emerald-800/60 bg-[var(--ds-bg-card)] shadow-2xl text-xs"
      style={{ backdropFilter: "blur(4px)" }}
    >
      <div className="flex items-center justify-between px-3 py-2 border-b border-[var(--ds-border-default)] sticky top-0 bg-[var(--ds-bg-card)]">
        <div className="flex items-center gap-2">
          <span className="w-2 h-2 rounded-full bg-emerald-500 flex-shrink-0" />
          <span className="font-semibold text-emerald-300">Ex-dividend</span>
          <span className="text-[var(--ds-text-secondary)]">{marker.date}</span>
        </div>
        <button
          type="button"
          onClick={onClose}
          className="text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)] transition-colors text-sm leading-none"
          aria-label="Close"
        >
          ✕
        </button>
      </div>
      <div className="px-3 py-3 text-[var(--ds-text-primary)]">
        {marker.is_suspended ? (
          <p className="font-medium text-amber-400">Suspended</p>
        ) : (
          <p>
            <span className="text-[var(--ds-text-secondary)]">Amount: </span>
            <span className="font-mono">
              {marker.amount != null ? `$${marker.amount.toFixed(4)} / share` : "—"}
            </span>
          </p>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

type Props = {
  symbol: string;
  newsMarkers?: ChartNewsMarker[];
};

export default function PriceChart({ symbol, newsMarkers: externalMarkers }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const { data: session } = useSession();
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const lineSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  // Markers primitives (v5 API — separate from series)
  const candleMarkersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const lineMarkersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const candleExDivMarkersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  const lineExDivMarkersRef = useRef<ISeriesMarkersPluginApi<Time> | null>(null);
  // Keep raw candle data in a ref for crosshair lookups (no re-render on update)
  const rawCandlesRef = useRef<OHLCBar[]>([]);
  // Pre-computed map: snapped-trading-date → articles (rebuilt when markers/candles change)
  const markerDateMapRef = useRef<Map<string, ChartNewsMarker[]>>(new Map());
  const exDivDateMapRef = useRef<Map<string, ExDivMarker>>(new Map());

  const [chartType, setChartType] = useState<ChartType>("candlestick");
  const [range, setRange] = useState<Range>("1Y");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<string>("");
  const [candleCount, setCandleCount] = useState(0);
  const [hover, setHover] = useState<HoverInfo | null>(null);

  // Popover state: date string for the clicked marker date
  const [popoverDate, setPopoverDate] = useState<string | null>(null);
  const [exDivPopoverDate, setExDivPopoverDate] = useState<string | null>(null);

  // Internal markers fetched from API (used when externalMarkers not provided)
  const [fetchedMarkers, setFetchedMarkers] = useState<ChartNewsMarker[]>([]);
  const [exDivMarkers, setExDivMarkers] = useState<ExDivMarker[]>([]);

  // Effective markers: prefer external prop, fall back to internally fetched
  const newsMarkers = externalMarkers ?? fetchedMarkers;

  // Fetch news markers when symbol or range changes (39.29)
  useEffect(() => {
    if (!symbol || externalMarkers !== undefined) return; // skip if parent is providing markers
    if (!hasAccessToken(session?.accessToken)) {
      setFetchedMarkers([]);
      return;
    }
    apiGet<ChartMarkersApiResponse>(`/api/news/chart-markers?symbol=${encodeURIComponent(symbol)}`, {
      headers: buildAuthHeaders(session?.accessToken),
    })
      .then((d) => setFetchedMarkers(d.markers))
      .catch(() => setFetchedMarkers([])); // silent fail — chart renders fine without markers
  }, [symbol, range, externalMarkers, session?.accessToken]);

  // Ex-dividend dates for chart markers (public endpoint; empty for unknown / common symbols)
  useEffect(() => {
    if (!symbol) return;
    const days = _RANGE_DAYS[range] ?? 380;
    const fromDate = new Date(Date.now() - days * 86400000).toISOString().slice(0, 10);
    apiGet<ExDivDatesResponse>(
      `/api/securities/${encodeURIComponent(symbol)}/ex-dividend-dates?from_date=${fromDate}`,
    )
      .then((d) => setExDivMarkers(d.dates))
      .catch(() => setExDivMarkers([]));
  }, [symbol, range]);

  // Initialize chart once
  useEffect(() => {
    if (!containerRef.current) return;

    const isDark =
      document.documentElement.classList.contains("dark") ||
      window.matchMedia("(prefers-color-scheme: dark)").matches;

    const chartHeight = containerRef.current.clientWidth < 640 ? 220 : containerRef.current.clientWidth < 1024 ? 280 : 320;

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height: chartHeight,
      layout: {
        background: { color: isDark ? "#0f172a" : "#ffffff" },
        textColor: isDark ? "#94a3b8" : "#374151",
      },
      grid: {
        vertLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
        horzLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
      },
      crosshair: {
        vertLine: { color: isDark ? "#475569" : "#9ca3af" },
        horzLine: { color: isDark ? "#475569" : "#9ca3af" },
      },
      timeScale: {
        borderColor: isDark ? "#334155" : "#d1d5db",
        timeVisible: true,
        secondsVisible: false,
      },
      rightPriceScale: {
        borderColor: isDark ? "#334155" : "#d1d5db",
      },
      handleScroll: true,
      handleScale: true,
    });

    chartRef.current = chart;

    // Volume bars — separate overlay scale, bottom 20% of pane
    const vSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "volume",
    });
    chart.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.8, bottom: 0 },
      borderVisible: false,
      visible: false,
    });
    volumeSeriesRef.current = vSeries;

    // Candlestick series (default visible)
    const cSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#22c55e",
      downColor: "#ef4444",
      borderUpColor: "#22c55e",
      borderDownColor: "#ef4444",
      wickUpColor: "#22c55e",
      wickDownColor: "#ef4444",
      priceScaleId: "right",
    });
    candleSeriesRef.current = cSeries;

    // Line series (initially hidden)
    const lSeries = chart.addSeries(LineSeries, {
      color: "#3b82f6",
      lineWidth: 2,
      visible: false,
      priceScaleId: "right",
    });
    lineSeriesRef.current = lSeries;

    // Create markers primitives (v5 API)
    candleMarkersRef.current = createSeriesMarkers(cSeries, []);
    lineMarkersRef.current = createSeriesMarkers(lSeries, []);
    candleExDivMarkersRef.current = createSeriesMarkers(cSeries, []);
    lineExDivMarkersRef.current = createSeriesMarkers(lSeries, []);

    // Crosshair move → look up bar by date string and update hover state
    chart.subscribeCrosshairMove((param) => {
      if (!param.time) {
        setHover(null);
        return;
      }
      const dateStr = param.time as string;
      const bar = rawCandlesRef.current.find((b) => b.date === dateStr) ?? null;
      if (!bar) {
        setHover(null);
        return;
      }
      setHover({
        date: dateStr,
        open: bar.open,
        high: bar.high,
        low: bar.low,
        close: bar.close,
        volume: bar.volume,
        isUp: (bar.close ?? 0) >= (bar.open ?? 0),
      });
    });

    // Click handler → open marker popover when clicking on a date with a marker
    chart.subscribeClick((param) => {
      if (!param.time) {
        setPopoverDate(null);
        setExDivPopoverDate(null);
        return;
      }
      const dateStr = param.time as string;
      setPopoverDate(dateStr);
      if (exDivDateMapRef.current.has(dateStr)) {
        setExDivPopoverDate(dateStr);
      } else {
        setExDivPopoverDate(null);
      }
    });

    // Resize observer
    const observer = new ResizeObserver(() => {
      if (containerRef.current && chartRef.current) {
        const newHeight = containerRef.current.clientWidth < 640 ? 220 : containerRef.current.clientWidth < 1024 ? 280 : 320;
        chartRef.current.applyOptions({ width: containerRef.current.clientWidth, height: newHeight });
      }
    });
    observer.observe(containerRef.current);

    return () => {
      observer.disconnect();
      chart.remove();
      chartRef.current = null;
      candleSeriesRef.current = null;
      lineSeriesRef.current = null;
      volumeSeriesRef.current = null;
      candleMarkersRef.current = null;
      lineMarkersRef.current = null;
      candleExDivMarkersRef.current = null;
      lineExDivMarkersRef.current = null;
    };
  }, []);

  // Re-theme chart when dark/light theme changes (T6E.5.1)
  useEffect(() => {
    const applyChartTheme = () => {
      if (!chartRef.current) return;
      const isDark = document.documentElement.classList.contains("dark");
      chartRef.current.applyOptions({
        layout: {
          background: { color: isDark ? "#0f172a" : "#ffffff" },
          textColor: isDark ? "#94a3b8" : "#374151",
        },
        grid: {
          vertLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
          horzLines: { color: isDark ? "#1e293b" : "#e5e7eb" },
        },
        crosshair: {
          vertLine: { color: isDark ? "#475569" : "#9ca3af" },
          horzLine: { color: isDark ? "#475569" : "#9ca3af" },
        },
        timeScale: { borderColor: isDark ? "#334155" : "#d1d5db" },
        rightPriceScale: { borderColor: isDark ? "#334155" : "#d1d5db" },
      });
    };

    applyChartTheme();
    const observer = new MutationObserver((mutations) => {
      mutations.forEach((m) => {
        if (m.attributeName === "class") applyChartTheme();
      });
    });
    observer.observe(document.documentElement, { attributes: true });
    return () => observer.disconnect();
  }, []);

  // Toggle chart type
  useEffect(() => {
    if (!candleSeriesRef.current || !lineSeriesRef.current) return;
    candleSeriesRef.current.applyOptions({ visible: chartType === "candlestick" });
    lineSeriesRef.current.applyOptions({ visible: chartType === "line" });
  }, [chartType]);

  // Fetch data when symbol or range changes
  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    setHover(null);
    setPopoverDate(null);
    setExDivPopoverDate(null);

    apiGet<ChartResponse>(`/api/securities/${encodeURIComponent(symbol)}/chart?range=${range}`)
      .then((data) => {
        setSource(data.source);
        setCandleCount(data.candles.length);
        rawCandlesRef.current = data.candles; // keep raw data for crosshair lookups

        if (!candleSeriesRef.current || !lineSeriesRef.current || !volumeSeriesRef.current) return;

        const candleData: CandlestickData<Time>[] = data.candles
          .filter((b) => b.open != null && b.high != null && b.low != null && b.close != null)
          .map((b) => ({
            time: b.date as Time,
            open: b.open!,
            high: b.high!,
            low: b.low!,
            close: b.close!,
          }));

        const lineData: LineData<Time>[] = data.candles
          .filter((b) => b.close != null)
          .map((b) => ({ time: b.date as Time, value: b.close! }));

        const volumeData: HistogramData<Time>[] = data.candles
          .filter((b) => b.volume != null && b.volume > 0)
          .map((b) => ({
            time: b.date as Time,
            value: b.volume!,
            color:
              (b.close ?? 0) >= (b.open ?? 0)
                ? "rgba(34, 197, 94, 0.35)"
                : "rgba(239, 68, 68, 0.35)",
          }));

        candleSeriesRef.current.setData(candleData);
        lineSeriesRef.current.setData(lineData);
        volumeSeriesRef.current.setData(volumeData);
        chartRef.current?.timeScale().fitContent();
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [symbol, range]);

  // Apply news markers whenever newsMarkers prop or loaded candle dates change (39.28, 39.31)
  useEffect(() => {
    if (!candleMarkersRef.current || !lineMarkersRef.current) return;
    if (loading) return; // wait for candle data to be set first

    // Candle dates are already in ascending order from the API
    const sortedCandleDates = rawCandlesRef.current.map((b) => b.date);

    // Build and cache the date map (used by click handler — O(1) lookup)
    const dateMap = buildMarkerDateMap(newsMarkers, sortedCandleDates);
    markerDateMapRef.current = dateMap;

    // Build Lightweight Charts marker list, sorted by time (required)
    const lwMarkers: SeriesMarker<Time>[] = [];
    for (const [d, arts] of [...dateMap.entries()].sort(([a], [b]) => (a < b ? -1 : 1))) {
      const count = arts.length;
      const style = categoryToMarkerStyle(arts[0].impact_category, arts[0].source_type);
      lwMarkers.push({
        time: d as Time,
        position: "aboveBar",
        shape: style.shape,
        color: style.color,
        text: count > 1 ? `${count}!` : style.label,
        size: 1,
      });
    }

    // Update markers on both series primitives so they appear in both chart modes
    candleMarkersRef.current.setMarkers(lwMarkers);
    lineMarkersRef.current.setMarkers(lwMarkers);
  }, [newsMarkers, loading]);

  // Ex-dividend markers (below bar, emerald) — separate marker plugin from news markers
  useEffect(() => {
    if (!candleExDivMarkersRef.current || !lineExDivMarkersRef.current) return;
    if (loading) return;

    const sortedCandleDates = rawCandlesRef.current.map((b) => b.date);
    const map = new Map<string, ExDivMarker>();
    for (const m of exDivMarkers) {
      const snapped = snapToTradingDate(m.date, sortedCandleDates);
      if (!snapped) continue;
      map.set(snapped, m);
    }
    exDivDateMapRef.current = map;

    const sortedEntries = [...map.entries()].sort(([a], [b]) => (a < b ? -1 : 1));
    const exLwMarkers: SeriesMarker<Time>[] = sortedEntries.map(([d, m]) => ({
      time: d as Time,
      position: "belowBar",
      shape: "circle",
      color: "#10b981",
      text: m.is_suspended ? "D!" : "$",
      size: 1,
    }));

    candleExDivMarkersRef.current.setMarkers(exLwMarkers);
    lineExDivMarkersRef.current.setMarkers(exLwMarkers);
  }, [exDivMarkers, loading]);

  // Determine which articles belong to the clicked date — O(1) map lookup
  const popoverArticles: ChartNewsMarker[] = popoverDate
    ? (markerDateMapRef.current.get(popoverDate) ?? [])
    : [];

  const priceColor = hover
    ? hover.isUp
      ? "text-emerald-400"
      : "text-red-400"
    : "text-slate-300";

  const hasMarkersOnDate = popoverArticles.length > 0;

  const exDivForPopover =
    exDivPopoverDate != null ? exDivDateMapRef.current.get(exDivPopoverDate) : undefined;

  return (
    <div className="rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-6 py-5 mb-6">
      {/* Header row: range buttons + chart type toggle */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
        <div className="flex flex-wrap gap-1">
          {RANGES.map((r) => (
            <button
              key={r}
              onClick={() => setRange(r)}
              className={`px-2.5 py-1 text-xs font-medium rounded transition-colors ${
                range === r
                  ? "bg-blue-600 text-white"
                  : "bg-slate-700 text-slate-300 hover:bg-slate-600"
              }`}
            >
              {r}
            </button>
          ))}
        </div>
        <div className="flex items-center gap-2">
          {/* Marker count badge */}
          {newsMarkers.length > 0 && (
            <span
              className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-red-950/60 border border-red-800/50 text-red-300 font-medium"
              title="High-impact news events overlaid on chart. Click a bar to see details."
            >
              <span className="w-1.5 h-1.5 rounded-full bg-red-500 flex-shrink-0" />
              {newsMarkers.length} event{newsMarkers.length !== 1 ? "s" : ""}
            </span>
          )}
          {exDivMarkers.length > 0 && (
            <span
              className="inline-flex items-center gap-1 text-[10px] px-2 py-0.5 rounded-full bg-teal-950/60 border border-teal-800/50 text-teal-300 font-medium"
              title="Ex-dividend dates (below price bars). Click a bar to see amount."
            >
              <span className="w-1.5 h-1.5 rounded-full bg-teal-400 flex-shrink-0" />
              {exDivMarkers.length} ex-div
            </span>
          )}
          <div className="flex rounded overflow-hidden border border-slate-600 text-xs">
            <button
              onClick={() => setChartType("candlestick")}
              className={`px-3 py-1 transition-colors ${
                chartType === "candlestick"
                  ? "bg-slate-600 text-white"
                  : "bg-slate-800 text-slate-400 hover:bg-slate-700"
              }`}
            >
              Candle
            </button>
            <button
              onClick={() => setChartType("line")}
              className={`px-3 py-1 transition-colors ${
                chartType === "line"
                  ? "bg-slate-600 text-white"
                  : "bg-slate-800 text-slate-400 hover:bg-slate-700"
              }`}
            >
              Line
            </button>
          </div>
        </div>
      </div>

      {/* OHLCV hover legend — sits between the controls and the chart */}
      <div className="h-5 mb-1 flex items-center gap-4 text-xs font-mono">
        {hover ? (
          <>
            <span className="text-slate-500">{hover.date}</span>
            <span className={priceColor}>
              O&nbsp;<span className="text-slate-200">{fmtPrice(hover.open)}</span>
            </span>
            <span className={priceColor}>
              H&nbsp;<span className="text-slate-200">{fmtPrice(hover.high)}</span>
            </span>
            <span className={priceColor}>
              L&nbsp;<span className="text-slate-200">{fmtPrice(hover.low)}</span>
            </span>
            <span className={priceColor}>
              C&nbsp;<span className="text-slate-200">{fmtPrice(hover.close)}</span>
            </span>
            <span className="text-slate-500">
              Vol&nbsp;<span className="text-slate-300">{fmtVol(hover.volume)}</span>
            </span>
            {/* Hint when hovering a marker date */}
            {newsMarkers.length > 0 && hover.date && markerDateMapRef.current.has(hover.date) && (
              <span className="text-red-400 font-medium animate-pulse">🔥 Click for news event</span>
            )}
          </>
        ) : (
          <span className="text-slate-600 text-xs">Hover over a bar to see OHLCV</span>
        )}
      </div>

      {/* Chart container */}
      <div className="relative">
        {loading && (
          <div className="absolute inset-0 z-10 flex items-center justify-center bg-slate-900/60 rounded">
            <div className="animate-pulse text-slate-400 text-sm">Loading chart…</div>
          </div>
        )}
        {error && !loading && (
          <div className="h-[220px] sm:h-[280px] lg:h-[320px] flex items-center justify-center text-red-400 text-sm">
            Failed to load chart data: {error}
          </div>
        )}
        {!error && candleCount === 0 && !loading && (
          <div className="h-[220px] sm:h-[280px] lg:h-[320px] flex items-center justify-center text-slate-500 text-sm">
            No price history available for this range.
          </div>
        )}
        <div ref={containerRef} className="w-full" style={{ height: 320 }} />

        {/* Marker popover (39.30) — only show when clicked date has marker articles */}
        {hasMarkersOnDate && popoverDate && (
          <MarkerPopover
            articles={popoverArticles}
            symbol={symbol}
            isCommonStock={!/p[A-Za-z0-9]/.test(symbol)}
            onClose={() => setPopoverDate(null)}
          />
        )}
        {exDivForPopover && (
          <ExDivPopover marker={exDivForPopover} onClose={() => setExDivPopoverDate(null)} />
        )}
      </div>

      {/* Footer */}
      {!loading && !error && candleCount > 0 && (
        <p className="mt-2 text-xs text-slate-500 text-right">
          {candleCount} bars · source: {source}
          {newsMarkers.length > 0 && (
            <span className="ml-2 text-red-400/70">
              · {newsMarkers.length} flagged event{newsMarkers.length !== 1 ? "s" : ""} (click bar to view)
            </span>
          )}
          {exDivMarkers.length > 0 && (
            <span className="ml-2 text-emerald-500/90">
              · {exDivMarkers.length} ex-div date{exDivMarkers.length !== 1 ? "s" : ""}
            </span>
          )}
        </p>
      )}
    </div>
  );
}
