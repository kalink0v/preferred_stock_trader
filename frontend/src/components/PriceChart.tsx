"use client";

import { useEffect, useRef, useState } from "react";
import {
  createChart,
  CandlestickSeries,
  LineSeries,
  HistogramSeries,
  type IChartApi,
  type ISeriesApi,
  type CandlestickData,
  type LineData,
  type HistogramData,
  type Time,
} from "lightweight-charts";
import { apiGet } from "@/lib/apiClient";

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

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------

type Props = {
  symbol: string;
};

export default function PriceChart({ symbol }: Props) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const candleSeriesRef = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const lineSeriesRef = useRef<ISeriesApi<"Line"> | null>(null);
  const volumeSeriesRef = useRef<ISeriesApi<"Histogram"> | null>(null);
  // Keep raw candle data in a ref for crosshair lookups (no re-render on update)
  const rawCandlesRef = useRef<OHLCBar[]>([]);

  const [chartType, setChartType] = useState<ChartType>("candlestick");
  const [range, setRange] = useState<Range>("1Y");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [source, setSource] = useState<string>("");
  const [candleCount, setCandleCount] = useState(0);
  const [hover, setHover] = useState<HoverInfo | null>(null);

  // Initialize chart once
  useEffect(() => {
    if (!containerRef.current) return;

    const isDark =
      document.documentElement.classList.contains("dark") ||
      window.matchMedia("(prefers-color-scheme: dark)").matches;

    const chart = createChart(containerRef.current, {
      width: containerRef.current.clientWidth,
      height: 380,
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

    // Resize observer
    const observer = new ResizeObserver(() => {
      if (containerRef.current && chartRef.current) {
        chartRef.current.applyOptions({ width: containerRef.current.clientWidth });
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
    };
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

  const priceColor = hover
    ? hover.isUp
      ? "text-emerald-400"
      : "text-red-400"
    : "text-slate-300";

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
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
          <div className="h-[380px] flex items-center justify-center text-red-400 text-sm">
            Failed to load chart data: {error}
          </div>
        )}
        {!error && candleCount === 0 && !loading && (
          <div className="h-[380px] flex items-center justify-center text-slate-500 text-sm">
            No price history available for this range.
          </div>
        )}
        <div ref={containerRef} className="w-full" style={{ height: 380 }} />
      </div>

      {/* Footer */}
      {!loading && !error && candleCount > 0 && (
        <p className="mt-2 text-xs text-slate-500 text-right">
          {candleCount} bars · source: {source}
        </p>
      )}
    </div>
  );
}
