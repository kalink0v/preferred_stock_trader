"use client";

import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import HomeSecFilingsPanel from "@/components/HomeSecFilingsPanel";
import {
  Badge,
  Card,
  PageShell,
  SectionHeading,
  Skeleton,
  StatDisplay,
  Table,
} from "@/components/ui";
import {
  ECONOMIC_IMPACT_BADGE_CLASS,
  formatDateYmdInEastern,
  formatEconomicChange,
  formatEconomicChangePct,
  formatEconomicValue,
  isPrimaryEconomicCountry,
} from "@/lib/economicCalendar";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { useSession } from "next-auth/react";
import { useSubscription } from "@/hooks/useSubscription";
import WelcomeBanner from "@/components/WelcomeBanner";
import LandingPage from "@/components/LandingPage";

// ─── Types ───────────────────────────────────────────────────────────────────

type OHLCBar = {
  date: string;
  open: number | null;
  high: number | null;
  low: number | null;
  close: number | null;
  volume: number | null;
};

type StockChart = {
  symbol: string;
  price: number | null;
  change: number | null;
  change_pct: number | null;
  candles: OHLCBar[];
};

type Breadth = {
  advance_decline: { advancing: number; declining: number; unchanged: number };
  new_highs_lows: { new_highs: number; new_lows: number };
  sma20: { above: number; below: number };
  sma200: { above: number; below: number };
};

type TopMover = {
  symbol: string;
  company_name: string;
  last: number | null;
  change_pct: number | null;
  volume: number | null;
  avg_volume_10d: number | null;
  volume_ratio: number | null;
};

type UpcomingDividend = {
  symbol: string;
  company_name: string;
  ex_date: string;
  days_away: number;
  amount: number | null;
  cy: number | null;
};

type EarningsItem = {
  common_stock: string;
  company_name: string | null;
  report_date: string;
  eps_estimated: number | null;
  preferred_count: number;
  sector: string | null;
};

type BenchmarkRate = {
  benchmark: string;
  rate: number | null;
  change: number | null;
};

type EconomicEvent = {
  date: string | null;
  time: string | null;
  event: string;
  country: string | null;
  currency: string | null;
  previous: number | null;
  estimate: number | null;
  actual: number | null;
  change: number | null;
  impact: string | null;
  change_percentage: number | null;
};

type NewsItem = {
  id: number;
  headline: string;
  summary: string | null;
  source_name: string | null;
  source_url: string;
  published_at: string | null;
  tagged_symbols: string[];
  publisher_section: string | null;
  related_securities: { symbol: string; company_name: string; security_type: string | null; fi_type: string | null }[];
  impact_level: string | null;
  impact_category: string | null;
  impact_reason: string | null;
  affected_preferred_tickers: string[];
  expected_price_move: string | null;
};

type NewsPageResponse = {
  total: number;
  page: number;
  limit: number;
  pages: number;
  data: NewsItem[];
};

// ─── Impact helpers ───────────────────────────────────────────────────────────

function fmtCategory(raw: string | null): string {
  if (!raw) return "";
  return raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

type ImpactBadgeCfg = {
  variant: "loss" | "neutral";
  popoverAccent: string;
  dot: string;
  icon: string;
};

function impactCfg(level: string | null): ImpactBadgeCfg | null {
  if (level === "high") return {
    variant: "loss",
    popoverAccent: "text-red-300",
    dot: "bg-red-500",
    icon: "🔥",
  };
  if (level === "medium") return {
    variant: "neutral",
    popoverAccent: "text-amber-300",
    dot: "bg-amber-400",
    icon: "⚠",
  };
  return null;
}

// Click-to-reveal impact badge with popover (mirrors security detail page 39.30)
function ImpactBadge({ article }: { article: NewsItem }) {
  const cfg = impactCfg(article.impact_level);
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function handleOutside(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    }
    function handleKey(e: KeyboardEvent) {
      if (e.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", handleOutside);
    document.addEventListener("keydown", handleKey);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      document.removeEventListener("keydown", handleKey);
    };
  }, [open]);

  if (!cfg) return null;

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        onClick={() => setOpen((v) => !v)}
        className="cursor-pointer rounded-full"
        title="Why flagged? Click for details"
      >
        <Badge variant={cfg.variant} className="gap-1 px-1.5 py-0.5 text-[10px] transition-colors">
          <span>{cfg.icon}</span>
          <span className="max-w-[130px] truncate">
            {fmtCategory(article.impact_category) || (article.impact_level === "high" ? "High Impact" : "Medium Impact")}
          </span>
        </Badge>
      </button>

      {open && (
        <div className="absolute z-50 left-0 top-full mt-1.5 w-72 rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] shadow-xl text-xs p-3 space-y-2">
          {/* Caret */}
          <div className="absolute -top-1.5 left-3 w-3 h-3 bg-[var(--ds-bg-card)] border-l border-t border-[var(--ds-border-default)] rotate-45" />
          {/* Header */}
          <div className="flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full flex-shrink-0 ${cfg.dot}`} />
            <span className={`font-semibold text-[11px] ${cfg.popoverAccent}`}>
              {article.impact_level === "high" ? "High Impact" : "Medium Impact"}
              {article.impact_category && ` · ${fmtCategory(article.impact_category)}`}
            </span>
          </div>
          {/* Reason */}
          {article.impact_reason && (
            <p className="text-[var(--ds-text-secondary)] leading-relaxed">{article.impact_reason}</p>
          )}
          {/* Expected move */}
          {article.expected_price_move && (
            <div className="flex items-center gap-1.5 text-[var(--ds-text-secondary)]">
              <span className="text-[var(--ds-text-muted)]">Expected move:</span>
              <span className="font-mono text-[var(--ds-text-primary)]">{article.expected_price_move}</span>
            </div>
          )}
          {/* Affected tickers */}
          {article.affected_preferred_tickers.length > 0 && (
            <div>
              <p className="text-[var(--ds-text-muted)] mb-1">Affected tickers:</p>
              <div className="flex flex-wrap gap-1">
                {article.affected_preferred_tickers.map((t) => (
                  <Link
                    key={t}
                    href={`/security/${t}`}
                    onClick={() => setOpen(false)}
                    className="text-[var(--ds-text-accent)] hover:underline inline-flex"
                  >
                    <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                      {t}
                    </Badge>
                  </Link>
                ))}
              </div>
            </div>
          )}
          <button onClick={() => setOpen(false)} className="text-[9px] text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)] pt-0.5">
            Close
          </button>
        </div>
      )}
    </div>
  );
}

// ─── Helpers ─────────────────────────────────────────────────────────────────

function fmtPct(v: number | null | undefined): string {
  if (v == null) return "—";
  return (v >= 0 ? "+" : "") + v.toFixed(2) + "%";
}

function fmtPrice(v: number | null | undefined): string {
  if (v == null) return "—";
  return "$" + v.toFixed(2);
}

function fmtVol(v: number | null | undefined): string {
  if (v == null) return "—";
  if (v >= 1_000_000) return (v / 1_000_000).toFixed(1) + "M";
  if (v >= 1_000) return (v / 1_000).toFixed(1) + "K";
  return String(v);
}

function fmtDate(iso: string): string {
  const d = new Date(iso + "T00:00:00");
  return d.toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function timeAgo(iso: string | null): string {
  if (!iso) return "";
  const ms = Date.now() - new Date(iso).getTime();
  const m = Math.floor(ms / 60000);
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  return `${Math.floor(h / 24)}d ago`;
}

function pctColor(v: number | null | undefined): string {
  if (v == null) return "text-[var(--ds-financial-neutral)]";
  return v >= 0 ? "text-[var(--ds-financial-gain)]" : "text-[var(--ds-financial-loss)]";
}

function pctTrend(v: number | null | undefined): "gain" | "loss" | "neutral" {
  if (v == null || v === 0) return "neutral";
  return v > 0 ? "gain" : "loss";
}

function TableRowsSkeleton({ rows = 5, columns = 5 }: { rows?: number; columns?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => (
        <Skeleton.TableRow key={i} columns={columns} />
      ))}
    </div>
  );
}

// ─── SVG Candlestick Chart ────────────────────────────────────────────────────

function CandlestickChart({ candles }: { candles: OHLCBar[] }) {
  const W = 420;
  const H = 140;
  const PAD = { top: 8, bottom: 4, left: 4, right: 4 };
  const VOLUME_GAP = 8;
  const VOLUME_HEIGHT = 28;

  const valid = useMemo(
    () =>
      candles.filter(
        (c) => c.open != null && c.high != null && c.low != null && c.close != null
      ),
    [candles]
  );

  if (valid.length === 0) {
    return (
      <div className="flex h-[140px] items-center justify-center text-xs text-[var(--ds-text-muted)]">
        No chart data
      </div>
    );
  }

  const allHighs = valid.map((c) => c.high as number);
  const allLows = valid.map((c) => c.low as number);
  const minPrice = Math.min(...allLows);
  const maxPrice = Math.max(...allHighs);
  const priceRange = maxPrice - minPrice || 1;
  const chartH = H - PAD.top - PAD.bottom - VOLUME_HEIGHT - VOLUME_GAP;
  const volumeTop = PAD.top + chartH + VOLUME_GAP;
  const volumeValues = valid.map((c) => c.volume ?? 0);
  const maxVolume = Math.max(...volumeValues, 1);

  const chartW = W - PAD.left - PAD.right;
  const candleW = Math.max(1, Math.floor(chartW / valid.length) - 1);
  const wickW = Math.max(1, Math.round(candleW / 5));

  const toX = (i: number) =>
    PAD.left + (i / valid.length) * chartW + (chartW / valid.length) * 0.1;
  const toY = (price: number) =>
    PAD.top + ((maxPrice - price) / priceRange) * chartH;

  return (
    <svg
      viewBox={`0 0 ${W} ${H}`}
      className="w-full h-[140px]"
      preserveAspectRatio="none"
    >
      {valid.map((c, i) => {
        const isUp = (c.close as number) >= (c.open as number);
        // Intentional: inline SVG candlestick colors remain fixed for market up/down semantics.
        const color = isUp ? "#34d399" : "#f87171";
        const x = toX(i);
        const openY = toY(c.open as number);
        const closeY = toY(c.close as number);
        const highY = toY(c.high as number);
        const lowY = toY(c.low as number);
        const bodyTop = Math.min(openY, closeY);
        const bodyH = Math.max(Math.abs(closeY - openY), 1);
        const midX = x + candleW / 2;
        const volumeHeight = Math.max(((c.volume ?? 0) / maxVolume) * VOLUME_HEIGHT, 1);
        const volumeY = volumeTop + (VOLUME_HEIGHT - volumeHeight);
        const volumeColor = isUp ? "rgba(34, 197, 94, 0.35)" : "rgba(248, 113, 113, 0.35)";

        return (
          <g key={c.date}>
            {/* Volume */}
            <rect
              x={x}
              y={volumeY}
              width={candleW}
              height={volumeHeight}
              fill={volumeColor}
            />
            {/* Wick */}
            <line
              x1={midX}
              y1={highY}
              x2={midX}
              y2={lowY}
              stroke={color}
              strokeWidth={wickW}
            />
            {/* Body */}
            <rect
              x={x}
              y={bodyTop}
              width={candleW}
              height={bodyH}
              fill={color}
            />
          </g>
        );
      })}
    </svg>
  );
}

// ─── Benchmark Chart Card ─────────────────────────────────────────────────────

const CHART_NAMES: Record<string, string> = {
  PFF: "iShares Pref. & Income",
  SPY: "S&P 500 ETF",
  TLT: "20+ Yr Treasury ETF",
};
const BENCHMARK_SYMBOLS = ["PFF", "SPY", "TLT"] as const;
type BenchmarkSymbol = typeof BENCHMARK_SYMBOLS[number];

function BenchmarkCard({
  symbol,
  data,
  loading,
}: {
  symbol: BenchmarkSymbol;
  data: StockChart | null;
  loading: boolean;
}) {

  return (
    <Card className="flex flex-col gap-2 p-4" variant="default">
      <div className="flex items-baseline gap-2">
        <span className="text-base font-bold text-[var(--ds-text-primary)]">{symbol}</span>
        <span className="text-xs text-[var(--ds-text-muted)] truncate">
          {CHART_NAMES[symbol] ?? ""}
        </span>
      </div>
      {loading ? (
        <div className="h-[140px] animate-pulse rounded bg-[var(--ds-bg-card-elevated)]/50" />
      ) : data ? (
        <>
          <StatDisplay
            label="Last Price"
            value={fmtPrice(data.price)}
            delta={fmtPct(data.change_pct)}
            trend={pctTrend(data.change_pct)}
          />
          <CandlestickChart candles={data.candles} />
          <div className="text-[10px] text-[var(--ds-text-muted)] text-right">
            3-month OHLCV · {data.candles.length} trading days
          </div>
        </>
      ) : (
        <div className="h-[140px] flex items-center justify-center text-xs text-[var(--ds-text-muted)]">
          Data unavailable
        </div>
      )}
    </Card>
  );
}

// ─── Breadth Bar ─────────────────────────────────────────────────────────────

function BreadthBar({
  label,
  left,
  right,
  leftLabel,
  rightLabel,
}: {
  label: string;
  left: number;
  right: number;
  leftLabel: string;
  rightLabel: string;
}) {
  const total = left + right;
  const leftPct = total > 0 ? (left / total) * 100 : 50;
  const rightPct = total > 0 ? (right / total) * 100 : 50;

  return (
    <div className="flex items-center gap-3">
      <span className="min-w-0 flex-1 truncate text-sm text-[var(--ds-text-secondary)] sm:w-48 sm:flex-none">{label}</span>
      <div className="flex flex-1 h-4 rounded overflow-hidden">
        <div
          className="bg-[var(--ds-financial-gain)] transition-all"
          style={{ width: `${leftPct}%` }}
        />
        <div className="w-px bg-[var(--ds-bg-card)]" />
        <div
          className="bg-[var(--ds-financial-loss)] transition-all"
          style={{ width: `${rightPct}%` }}
        />
      </div>
      <span className="shrink-0 text-right text-xs text-[var(--ds-text-secondary)] sm:w-36">
        <span className="text-[var(--ds-financial-gain)]">{left.toLocaleString()} {leftLabel}</span>
        {" / "}
        <span className="text-[var(--ds-financial-loss)]">{right.toLocaleString()} {rightLabel}</span>
      </span>
    </div>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function HomePage() {
  const { data: session, status } = useSession();
  const { isPro } = useSubscription();
  const accessToken = session?.accessToken;
  const canFetchProData = status === "authenticated" && isPro && Boolean(accessToken?.trim());
  const [breadth, setBreadth] = useState<Breadth | null>(null);
  const [gainers, setGainers] = useState<TopMover[]>([]);
  const [losers, setLosers] = useState<TopMover[]>([]);
  const [unusualVol, setUnusualVol] = useState<TopMover[]>([]);
  const [exDiv, setExDiv] = useState<UpcomingDividend[]>([]);
  const [earnings, setEarnings] = useState<EarningsItem[]>([]);
  const [benchmarkCharts, setBenchmarkCharts] = useState<Partial<Record<BenchmarkSymbol, StockChart | null>>>({});
  const [benchmarks, setBenchmarks] = useState<BenchmarkRate[]>([]);
  const [econCal, setEconCal] = useState<EconomicEvent[]>([]);
  const [news, setNews] = useState<NewsItem[]>([]);
  const [marketMoving, setMarketMoving] = useState<NewsItem[]>([]);

  const [loading, setLoading] = useState({
    charts: true,
    breadth: true,
    movers: true,
    events: true,
    rates: true,
    econ: true,
    news: true,
    marketMoving: true,
  });

  useEffect(() => {
    if (status !== "authenticated") return;

    let cancelled = false;

    Promise.allSettled(BENCHMARK_SYMBOLS.map((symbol) => apiGet<StockChart>(`/api/stocks/${symbol}`)))
      .then((results) => {
        if (cancelled) return;
        const nextCharts: Partial<Record<BenchmarkSymbol, StockChart | null>> = {};
        results.forEach((result, index) => {
          const symbol = BENCHMARK_SYMBOLS[index];
          nextCharts[symbol] = result.status === "fulfilled" ? result.value : null;
        });
        setBenchmarkCharts(nextCharts);
      })
      .finally(() => {
        if (!cancelled) {
          setLoading((p) => ({ ...p, charts: false }));
        }
      });

    apiGet<Breadth>("/api/securities/breadth")
      .then(setBreadth)
      .catch(() => {})
      .finally(() => setLoading((p) => ({ ...p, breadth: false })));

    Promise.all([
      apiGet<TopMover[]>("/api/securities/top?category=gainers&limit=10"),
      apiGet<TopMover[]>("/api/securities/top?category=losers&limit=10"),
      apiGet<TopMover[]>("/api/securities/top?category=unusual_volume&limit=10"),
    ])
      .then(([g, l, uv]) => {
        setGainers(g);
        setLosers(l);
        setUnusualVol(uv);
      })
      .catch(() => {})
      .finally(() => setLoading((p) => ({ ...p, movers: false })));

    Promise.all([
      apiGet<UpcomingDividend[]>("/api/dividends/upcoming?days_ahead=30&limit=10"),
      apiGet<EarningsItem[]>("/api/calendar/earnings?limit=10"),
    ])
      .then(([div, earn]) => {
        setExDiv(div);
        setEarnings(earn);
      })
      .catch(() => {})
      .finally(() => setLoading((p) => ({ ...p, events: false })));

    apiGet<BenchmarkRate[]>("/api/benchmarks")
      .then(setBenchmarks)
      .catch(() => {})
      .finally(() => setLoading((p) => ({ ...p, rates: false })));

    apiGet<EconomicEvent[]>("/api/economic-calendar")
      .then(setEconCal)
      .catch(() => {})
      .finally(() => setLoading((p) => ({ ...p, econ: false })));
    
    return () => {
      cancelled = true;
    };
  }, [status]);

  useEffect(() => {
    if (status !== "authenticated") return;

    if (canFetchProData) {
      const authHeaders = buildAuthHeaders(accessToken);
      apiGet<NewsPageResponse>("/api/news?limit=10", { headers: authHeaders })
        .then((res) => setNews(res.data))
        .catch(() => {})
        .finally(() => setLoading((p) => ({ ...p, news: false })));

      apiGet<NewsPageResponse>("/api/news/market-moving?limit=5", { headers: authHeaders })
        .then((res) => setMarketMoving(res.data))
        .catch(() => {})
        .finally(() => setLoading((p) => ({ ...p, marketMoving: false })));
    } else {
      setLoading((p) => ({ ...p, news: false, marketMoving: false }));
    }
  }, [accessToken, canFetchProData, status]);

  const todayEasternYmd = formatDateYmdInEastern();

  // Auth-gated routing: unauthenticated → landing page, authenticated → dashboard
  if (status === "unauthenticated") {
    return <LandingPage />;
  }

  if (status === "loading") {
    return (
      <main className="flex min-h-[60vh] items-center justify-center">
        <p className="text-sm text-[var(--ds-text-muted)]">Loading...</p>
      </main>
    );
  }

  return (
    <PageShell variant="dashboard">
      <div className="space-y-6">
      <WelcomeBanner />
      {/* ── Row 1: Benchmark Charts ── */}
      <section>
        <SectionHeading heading="Benchmark Charts · 3-Month OHLC" className="mb-3" />
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          {BENCHMARK_SYMBOLS.map((symbol) => (
            <BenchmarkCard
              key={symbol}
              symbol={symbol}
              data={benchmarkCharts[symbol] ?? null}
              loading={loading.charts}
            />
          ))}
        </div>
      </section>

      {/* ── Row 2: Market Breadth + Benchmark Rates ── */}
      <section>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[2fr_1fr]">
          <Card className="p-4" variant="default">
            <SectionHeading heading="Market Breadth · DB Preferred Universe" className="mb-4" />
            {loading.breadth ? (
              <TableRowsSkeleton rows={4} columns={4} />
            ) : breadth ? (
              <div className="space-y-3">
                <BreadthBar
                  label="Advance / Decline"
                  left={breadth.advance_decline.advancing}
                  right={breadth.advance_decline.declining}
                  leftLabel="▲"
                  rightLabel="▼"
                />
                <BreadthBar
                  label="New Highs / New Lows"
                  left={breadth.new_highs_lows.new_highs}
                  right={breadth.new_highs_lows.new_lows}
                  leftLabel="H"
                  rightLabel="L"
                />
                <BreadthBar
                  label="Above / Below SMA20"
                  left={breadth.sma20.above}
                  right={breadth.sma20.below}
                  leftLabel="A"
                  rightLabel="B"
                />
                <BreadthBar
                  label="Above / Below SMA200"
                  left={breadth.sma200.above}
                  right={breadth.sma200.below}
                  leftLabel="A"
                  rightLabel="B"
                />
              </div>
            ) : (
              <p className="text-sm text-[var(--ds-text-muted)]">No breadth data available.</p>
            )}
          </Card>

          <Card header={<h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">📉 Benchmark Rates</h3>}>
            {loading.rates ? (
              <div className="p-3">
                <TableRowsSkeleton />
              </div>
            ) : benchmarks.length === 0 ? (
              <p className="p-3 text-sm text-[var(--ds-text-muted)]">No rate data</p>
            ) : (
              <Table density="compact" className="rounded-none border-0">
                <Table.Table>
                  <Table.Head>
                    <Table.Row>
                      <Table.HeaderCell>Rate</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Value</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Chg</Table.HeaderCell>
                    </Table.Row>
                  </Table.Head>
                  <Table.Body>
                  {benchmarks.filter((b) => b.rate != null).map((b) => (
                    <Table.Row key={b.benchmark}>
                      <Table.Cell className="py-1 font-medium text-[var(--ds-text-primary)]">{b.benchmark}</Table.Cell>
                      <Table.Cell className="text-right font-semibold text-[var(--ds-text-primary)]">
                        {b.rate != null ? b.rate.toFixed(2) + "%" : "—"}
                      </Table.Cell>
                      <Table.Cell
                        className={`text-right text-xs ${
                          b.change == null
                            ? "text-[var(--ds-text-muted)]"
                            : b.change > 0
                            ? "text-[var(--ds-financial-gain)]"
                            : b.change < 0
                            ? "text-[var(--ds-financial-loss)]"
                            : "text-[var(--ds-text-muted)]"
                        }`}
                      >
                        {b.change != null
                          ? (b.change >= 0 ? "+" : "") + (b.change * 100).toFixed(1) + "bp"
                          : "—"}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                  </Table.Body>
                </Table.Table>
              </Table>
            )}
          </Card>
        </div>
      </section>

      {/* ── Row 3: Top Movers ── */}
      <section>
        <SectionHeading heading="Top Movers · DB Preferred Universe" className="mb-3" />
        <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {/* Top Gainers */}
          <Card
            className="h-full"
            header={<h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">🟢 Top Gainers</h3>}
            footer={
              <Link
                href="/screener?sort=change_pct&order=desc"
                className="text-xs text-[var(--ds-status-info)] hover:opacity-80"
              >
                View All →
              </Link>
            }
          >
            {loading.movers ? (
              <div className="p-3">
                <TableRowsSkeleton />
              </div>
            ) : gainers.length === 0 ? (
              <p className="p-3 text-sm text-[var(--ds-text-muted)]">No data</p>
            ) : (
              <div className="overflow-x-auto">
              <Table density="compact" hoverable className="rounded-none border-0">
                <Table.Table>
                  <Table.Head>
                    <Table.Row>
                      <Table.HeaderCell>Symbol</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Last</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Chg%</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Vol</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">×Avg</Table.HeaderCell>
                    </Table.Row>
                  </Table.Head>
                  <Table.Body>
                  {gainers.map((m) => (
                    <Table.Row key={m.symbol}>
                      <Table.Cell>
                        <Link
                          href={`/security/${m.symbol}`}
                          className="font-medium text-[var(--ds-text-accent)] hover:underline"
                        >
                          {m.symbol}
                        </Link>
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">{fmtPrice(m.last)}</Table.Cell>
                      <Table.Cell className={`text-right ${pctColor(m.change_pct)}`}>
                        {fmtPct(m.change_pct)}
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-muted)]">{fmtVol(m.volume)}</Table.Cell>
                      <Table.Cell className="text-right text-amber-400">
                        {m.volume_ratio != null ? m.volume_ratio.toFixed(1) + "×" : "—"}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                  </Table.Body>
                </Table.Table>
              </Table>
              </div>
            )}
          </Card>

          {/* Top Losers */}
          <Card
            className="h-full"
            header={<h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">🔴 Top Losers</h3>}
            footer={
              <Link
                href="/screener?sort=change_pct&order=asc"
                className="text-xs text-[var(--ds-status-info)] hover:opacity-80"
              >
                View All →
              </Link>
            }
          >
            {loading.movers ? (
              <div className="p-3">
                <TableRowsSkeleton />
              </div>
            ) : losers.length === 0 ? (
              <p className="p-3 text-sm text-[var(--ds-text-muted)]">No data</p>
            ) : (
              <div className="overflow-x-auto">
              <Table density="compact" hoverable className="rounded-none border-0">
                <Table.Table>
                  <Table.Head>
                    <Table.Row>
                      <Table.HeaderCell>Symbol</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Last</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Chg%</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Vol</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">×Avg</Table.HeaderCell>
                    </Table.Row>
                  </Table.Head>
                  <Table.Body>
                  {losers.map((m) => (
                    <Table.Row key={m.symbol}>
                      <Table.Cell>
                        <Link
                          href={`/security/${m.symbol}`}
                          className="font-medium text-[var(--ds-text-accent)] hover:underline"
                        >
                          {m.symbol}
                        </Link>
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">{fmtPrice(m.last)}</Table.Cell>
                      <Table.Cell className={`text-right ${pctColor(m.change_pct)}`}>
                        {fmtPct(m.change_pct)}
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-muted)]">{fmtVol(m.volume)}</Table.Cell>
                      <Table.Cell className="text-right text-amber-400">
                        {m.volume_ratio != null ? m.volume_ratio.toFixed(1) + "×" : "—"}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                  </Table.Body>
                </Table.Table>
              </Table>
              </div>
            )}
          </Card>

          {/* Unusual Volume */}
          <Card
            className="h-full"
            header={<h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">📊 Unusual Volume</h3>}
            footer={
              <Link
                href="/screener?sort=volume&order=desc"
                className="text-xs text-[var(--ds-status-info)] hover:opacity-80"
              >
                View All →
              </Link>
            }
          >
            {loading.movers ? (
              <div className="p-3">
                <TableRowsSkeleton />
              </div>
            ) : unusualVol.length === 0 ? (
              <p className="p-3 text-sm text-[var(--ds-text-muted)]">No data</p>
            ) : (
              <div className="overflow-x-auto">
              <Table density="compact" hoverable className="rounded-none border-0">
                <Table.Table>
                  <Table.Head>
                    <Table.Row>
                      <Table.HeaderCell>Symbol</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Last</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Chg%</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Vol</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">xAvg</Table.HeaderCell>
                    </Table.Row>
                  </Table.Head>
                  <Table.Body>
                  {unusualVol.map((m) => (
                    <Table.Row key={m.symbol}>
                      <Table.Cell>
                        <Link
                          href={`/security/${m.symbol}`}
                          className="font-medium text-[var(--ds-text-accent)] hover:underline"
                        >
                          {m.symbol}
                        </Link>
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">{fmtPrice(m.last)}</Table.Cell>
                      <Table.Cell className={`text-right ${pctColor(m.change_pct)}`}>
                        {fmtPct(m.change_pct)}
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-muted)]">{fmtVol(m.volume)}</Table.Cell>
                      <Table.Cell className="text-right text-amber-400">
                        {m.volume_ratio != null ? m.volume_ratio.toFixed(1) + "×" : "—"}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                  </Table.Body>
                </Table.Table>
              </Table>
              </div>
            )}
          </Card>
        </div>
      </section>

      {/* ── Row 4: Upcoming Events ── */}
      <section>
        <SectionHeading heading="Upcoming Events · DB Preferred Universe" className="mb-3" />
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {/* Economic Calendar */}
          <Card
            header={(
              <div>
                <h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">🗓 Economic Calendar</h3>
                <p className="mt-0.5 text-[10px] text-[var(--ds-text-muted)]">Times US Eastern (New York)</p>
              </div>
            )}
            footer={(
              <Link href="/calendar" className="text-xs text-[var(--ds-status-info)] hover:opacity-80">
                View Full Calendar →
              </Link>
            )}
          >
            {loading.econ ? (
              <div className="p-3">
                <TableRowsSkeleton rows={5} columns={2} />
              </div>
            ) : econCal.length === 0 ? (
              <p className="p-3 text-sm text-[var(--ds-text-muted)]">No upcoming events</p>
            ) : (
              <div className="divide-y divide-[var(--ds-border-muted)]">
                {econCal.slice(0, 6).map((ev, i) => {
                  const isToday = ev.date ? ev.date === todayEasternYmd : false;
                  const isPrimary = isPrimaryEconomicCountry(ev.country);
                  const impactCls =
                    ECONOMIC_IMPACT_BADGE_CLASS[ev.impact ?? ""] ??
                    ECONOMIC_IMPACT_BADGE_CLASS.Low;
                  const changeFmt = formatEconomicChange(ev.change);
                  const changePctFmt = formatEconomicChangePct(ev.change_percentage);

                  return (
                    <div
                      key={i}
                      className={`px-4 py-3 ${isToday ? "bg-sky-900/20" : ""}`.trim()}
                    >
                      <div className="flex items-start justify-between gap-3">
                        <div className="min-w-0">
                          <div className="flex flex-wrap items-center gap-2 text-xs">
                            <span className="text-[var(--ds-text-muted)]">
                              {ev.date ? fmtDate(ev.date) : "—"}
                            </span>
                            <span className="text-[var(--ds-border-muted)]">•</span>
                            <span className="text-[var(--ds-text-secondary)]">
                              {ev.time ?? "—"}
                            </span>
                            {isToday && (
                              <Badge variant="status" className="px-1.5 py-0.5 text-[10px]">
                                Today
                              </Badge>
                            )}
                          </div>
                          <p className="mt-1 text-sm font-medium leading-snug text-[var(--ds-text-primary)] line-clamp-2">
                            {ev.event}
                          </p>
                        </div>

                        <div className="flex shrink-0 flex-wrap justify-end gap-1.5">
                          <Badge variant={isPrimary ? "ticker" : "category"} className="px-1.5 py-0.5 text-[10px]">
                            {ev.country ?? "—"}
                          </Badge>
                          {!isPrimary && ev.currency && (
                            <Badge variant="category" className="px-1.5 py-0.5 text-[10px]">
                              {ev.currency}
                            </Badge>
                          )}
                          {ev.impact && (
                            <span className={`inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-medium ${impactCls}`}>
                              {ev.impact}
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[var(--ds-text-muted)]">Prev</span>
                          <span className="font-medium text-[var(--ds-text-secondary)]">
                            {formatEconomicValue(ev.previous)}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[var(--ds-text-muted)]">Est</span>
                          <span className="font-medium text-[var(--ds-text-secondary)]">
                            {formatEconomicValue(ev.estimate)}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[var(--ds-text-muted)]">Act</span>
                          <span className="font-medium text-[var(--ds-text-primary)]">
                            {formatEconomicValue(ev.actual)}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[var(--ds-text-muted)]">Vs Est</span>
                          <span className={`font-medium ${changeFmt.cls}`}>
                            {changeFmt.text}
                          </span>
                        </div>
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[var(--ds-text-muted)]">Vs Est%</span>
                          <span className={`font-medium ${changePctFmt.cls}`}>
                            {changePctFmt.text}
                          </span>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </Card>

          {/* Nearest Ex-Dividend */}
          <Card
            header={<h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">📅 Nearest Ex-Dividend</h3>}
            footer={
              <Link href="/calendar" className="text-xs text-[var(--ds-status-info)] hover:opacity-80">
                View Full Calendar →
              </Link>
            }
          >
            {loading.events ? (
              <div className="p-3">
                <TableRowsSkeleton />
              </div>
            ) : exDiv.length === 0 ? (
              <p className="p-3 text-sm text-[var(--ds-text-muted)]">No upcoming ex-dividend dates</p>
            ) : (
              <div className="overflow-x-auto">
              <Table density="compact" hoverable className="rounded-none border-0">
                <Table.Table>
                  <Table.Head>
                    <Table.Row>
                      <Table.HeaderCell>Symbol</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Ex-Date</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Days</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Amt</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">CY</Table.HeaderCell>
                    </Table.Row>
                  </Table.Head>
                  <Table.Body>
                  {exDiv.map((d) => (
                    <Table.Row
                      key={`${d.symbol}-${d.ex_date}`}
                      className={d.days_away <= 5 ? "bg-amber-900/20" : undefined}
                    >
                      <Table.Cell>
                        <Link
                          href={`/security/${d.symbol}`}
                          className="font-medium text-[var(--ds-text-accent)] hover:underline"
                        >
                          {d.symbol}
                        </Link>
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">{fmtDate(d.ex_date)}</Table.Cell>
                      <Table.Cell className={`text-right ${d.days_away <= 5 ? "text-[var(--ds-status-warning)] font-semibold" : "text-[var(--ds-text-muted)]"}`}>
                        {d.days_away}d
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">
                        {d.amount != null ? "$" + d.amount.toFixed(4) : "—"}
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">
                        {d.cy != null ? d.cy.toFixed(2) + "%" : "—"}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                  </Table.Body>
                </Table.Table>
              </Table>
              </div>
            )}
          </Card>

          {/* Nearest Earnings */}
          <Card
            header={<h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">📈 Nearest Earnings</h3>}
            footer={
              <Link href="/calendar" className="text-xs text-[var(--ds-status-info)] hover:opacity-80">
                View Full Calendar →
              </Link>
            }
          >
            {loading.events ? (
              <div className="p-3">
                <TableRowsSkeleton />
              </div>
            ) : earnings.length === 0 ? (
              <p className="p-3 text-sm text-[var(--ds-text-muted)]">No upcoming earnings</p>
            ) : (
              <div className="overflow-x-auto">
              <Table density="compact" hoverable className="rounded-none border-0">
                <Table.Table>
                  <Table.Head>
                    <Table.Row>
                      <Table.HeaderCell>Common</Table.HeaderCell>
                      <Table.HeaderCell>Sector</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">Date</Table.HeaderCell>
                      <Table.HeaderCell className="text-right">EPS Est.</Table.HeaderCell>
                    </Table.Row>
                  </Table.Head>
                  <Table.Body>
                  {earnings.map((e) => (
                    <Table.Row key={`${e.common_stock}-${e.report_date}`}>
                      <Table.Cell>
                        <Link
                          href={`/stock/${e.common_stock}`}
                          className="font-medium text-[var(--ds-text-accent)] hover:underline"
                        >
                          {e.common_stock}
                        </Link>
                      </Table.Cell>
                      <Table.Cell className="max-w-[90px] truncate text-[var(--ds-text-muted)]">
                        {e.sector ?? "—"}
                      </Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">{fmtDate(e.report_date)}</Table.Cell>
                      <Table.Cell className="text-right text-[var(--ds-text-secondary)]">
                        {e.eps_estimated != null ? "$" + e.eps_estimated.toFixed(2) : "—"}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                  </Table.Body>
                </Table.Table>
              </Table>
              </div>
            )}
          </Card>
        </div>
      </section>

      {/* ── Row 6: Market-Moving Alerts + Latest News ── */}
      <section>
        <SectionHeading heading="News & Filings" className="mb-3" />
        {!isPro ? (
          <div className="relative overflow-hidden rounded-xl border border-[var(--ds-border-default)]">
            <div className="pointer-events-none select-none blur-sm" aria-hidden="true">
              <div className="grid grid-cols-1 gap-4 p-4 xl:grid-cols-3">
                <div className="space-y-3">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="h-16 rounded-lg bg-[var(--ds-bg-card-elevated)]" />
                  ))}
                </div>
                <div className="space-y-3">
                  {[1, 2, 3, 4].map((i) => (
                    <div key={i} className="h-12 rounded-lg bg-[var(--ds-bg-card-elevated)]" />
                  ))}
                </div>
                <div className="space-y-3">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="h-16 rounded-lg bg-[var(--ds-bg-card-elevated)]" />
                  ))}
                </div>
              </div>
            </div>
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-[var(--ds-bg-page)]/70">
              <p className="text-sm font-medium text-[var(--ds-text-primary)]">
                News and SEC filings are Pro features
              </p>
              <Link
                href="/pricing"
                className="text-xs font-medium text-blue-400 hover:text-blue-300 underline"
              >
                Upgrade to Pro to unlock →
              </Link>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_1.15fr_1.15fr]">
          {/* 39.33 — Market-Moving Alerts widget */}
          <div className="rounded-xl border border-[color-mix(in_oklab,var(--ds-status-error)_30%,transparent)] bg-[var(--ds-bg-card-elevated)]/60 overflow-hidden flex flex-col">
            <div className="px-4 py-3 border-b border-[color-mix(in_oklab,var(--ds-status-error)_30%,transparent)] bg-[color-mix(in_oklab,var(--ds-status-error)_8%,transparent)] flex items-center justify-between shrink-0">
              <div className="flex items-center gap-2">
                <span className="w-2 h-2 rounded-full bg-red-500 animate-pulse" />
                <h3 className="text-sm font-semibold text-[var(--ds-status-error)]">Market-Moving Alerts</h3>
              </div>
              <Link
                href="/news?market_moving=true"
                className="text-xs text-[var(--ds-status-error)] hover:opacity-80"
              >
                View All →
              </Link>
            </div>
            <div className="flex-1 divide-y divide-[var(--ds-border-muted)]">
              {loading.marketMoving ? (
                <div className="p-4 space-y-3">
                  {[1, 2, 3].map((i) => (
                    <div key={i} className="space-y-1.5 animate-pulse">
                      <div className="h-4 w-24 rounded bg-red-950/50 border border-red-900/30" />
                      <div className="h-3.5 w-full rounded bg-[var(--ds-bg-card-elevated)]" />
                      <div className="h-3 w-1/2 rounded bg-[var(--ds-bg-card-elevated)]/70" />
                    </div>
                  ))}
                </div>
              ) : marketMoving.length === 0 ? (
                <div className="p-6 text-center">
                  <p className="text-sm text-[var(--ds-text-muted)]">No high or medium-impact articles in the last 24 hours.</p>
                  <Link
                    href="/news?market_moving=true"
                    className="mt-2 inline-block text-xs text-[var(--ds-text-accent)] hover:opacity-80"
                  >
                    Browse all market-moving news →
                  </Link>
                </div>
              ) : (
                marketMoving.map((article) => {
                  const cfg = impactCfg(article.impact_level);
                  const rowBg = article.impact_level === "high"
                    ? "hover:bg-red-950/20"
                    : article.impact_level === "medium"
                    ? "hover:bg-amber-950/15"
                    : "hover:bg-[var(--ds-bg-card-elevated)]/30";
                  return (
                    <div key={article.id} className={`px-4 py-3 ${rowBg}`}>
                      {/* Impact badge with popover */}
                      {cfg && (
                        <div className="mb-1.5">
                          <ImpactBadge article={article} />
                        </div>
                      )}
                      <a
                        href={article.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="block text-sm text-[var(--ds-text-primary)] hover:text-[var(--ds-text-accent)] leading-snug font-medium line-clamp-2"
                      >
                        {article.headline}
                      </a>
                      {/* Reason */}
                      {article.impact_reason && (
                        <p className="mt-1 text-xs text-[var(--ds-text-muted)] line-clamp-1">{article.impact_reason}</p>
                      )}
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <span className="text-xs text-[var(--ds-text-muted)]">{timeAgo(article.published_at)}</span>
                        {article.expected_price_move && (
                          <span className="rounded bg-[var(--ds-bg-card-elevated)]/60 px-1 py-0.5 text-[10px] font-mono text-[var(--ds-text-muted)]">
                            {article.expected_price_move}
                          </span>
                        )}
                        {article.affected_preferred_tickers.slice(0, 3).map((t) => (
                          <Link
                            key={t}
                            href={`/security/${t}`}
                            className="text-[var(--ds-text-accent)] hover:underline inline-flex"
                          >
                            <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                              {t}
                            </Badge>
                          </Link>
                        ))}
                        {article.tagged_symbols.slice(0, 2).map((sym) => (
                          <Link
                            key={sym}
                            href={`/security/${sym}`}
                            className="text-[var(--ds-text-accent)] hover:underline inline-flex"
                          >
                            <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                              {sym}
                            </Badge>
                          </Link>
                        ))}
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* 39.34 — Latest News with subtle impact badges */}
          <div className="rounded-xl border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60 overflow-hidden">
            <div className="px-4 py-3 border-b border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] flex items-center justify-between">
              <h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">
                📰 Latest News · DB Parent Companies
              </h3>
              <Link href="/news" className="text-xs text-[var(--ds-text-accent)] hover:opacity-80">
                More News →
              </Link>
            </div>
            <div className="divide-y divide-[var(--ds-border-muted)]">
              {loading.news ? (
                <div className="p-4">
                  <TableRowsSkeleton rows={6} columns={2} />
                </div>
              ) : news.length === 0 ? (
                <p className="p-4 text-sm text-[var(--ds-text-muted)]">No news available</p>
              ) : (
                news.map((article) => {
                  const cfg = impactCfg(article.impact_level);
                  return (
                    <div
                      key={article.id}
                      className={`px-4 py-2.5 flex items-start gap-3 ${
                        article.impact_level === "high"
                          ? "hover:bg-red-950/15 border-l-2 border-l-red-700/60"
                          : article.impact_level === "medium"
                          ? "hover:bg-amber-950/10 border-l-2 border-l-amber-700/50"
                          : "hover:bg-[var(--ds-bg-card-elevated)]/30"
                      }`}
                    >
                      <div className="flex-1 min-w-0">
                        <a
                    href={article.source_url ?? "#"}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="block text-sm text-[var(--ds-text-primary)] hover:text-[var(--ds-text-accent)] leading-snug font-medium line-clamp-1"
                          title={article.headline}
                        >
                          {cfg && (
                            <span className="inline-block mr-1.5 align-middle">
                              <ImpactBadge article={article} />
                            </span>
                          )}
                          {article.headline}
                        </a>
                        <div className="flex items-center gap-2 mt-0.5">
                          <span className="text-xs text-[var(--ds-text-muted)]">{article.source_name ?? ""}</span>
                          <span className="text-xs text-[var(--ds-text-muted)]">·</span>
                          <span className="text-xs text-[var(--ds-text-muted)]">{timeAgo(article.published_at)}</span>
                          {article.tagged_symbols.slice(0, 4).map((sym) => (
                            <Link
                              key={sym}
                              href={`/security/${sym}`}
                              className="text-[var(--ds-text-accent)] hover:underline inline-flex"
                            >
                              <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                                {sym}
                              </Badge>
                            </Link>
                          ))}
                        </div>
                      </div>
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <HomeSecFilingsPanel accessToken={accessToken} />

        </div>
        )}
      </section>
      </div>
    </PageShell>
  );
}
