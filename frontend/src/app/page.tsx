"use client";

import { apiGet } from "@/lib/apiClient";
import Link from "next/link";
import { useEffect, useMemo, useState } from "react";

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
  previous: number | null;
  estimate: number | null;
  actual: number | null;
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
};

type NewsPageResponse = {
  total: number;
  page: number;
  limit: number;
  pages: number;
  data: NewsItem[];
};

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
  if (v == null) return "text-slate-400";
  return v >= 0 ? "text-emerald-400" : "text-red-400";
}

// ─── SVG Candlestick Chart ────────────────────────────────────────────────────

function CandlestickChart({ candles }: { candles: OHLCBar[] }) {
  const W = 420;
  const H = 140;
  const PAD = { top: 8, bottom: 4, left: 4, right: 4 };

  const valid = useMemo(
    () =>
      candles.filter(
        (c) => c.open != null && c.high != null && c.low != null && c.close != null
      ),
    [candles]
  );

  if (valid.length === 0) {
    return (
      <div className="flex h-[140px] items-center justify-center text-xs text-slate-500">
        No chart data
      </div>
    );
  }

  const allHighs = valid.map((c) => c.high as number);
  const allLows = valid.map((c) => c.low as number);
  const minPrice = Math.min(...allLows);
  const maxPrice = Math.max(...allHighs);
  const priceRange = maxPrice - minPrice || 1;

  const chartW = W - PAD.left - PAD.right;
  const chartH = H - PAD.top - PAD.bottom;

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
        const color = isUp ? "#34d399" : "#f87171";
        const x = toX(i);
        const openY = toY(c.open as number);
        const closeY = toY(c.close as number);
        const highY = toY(c.high as number);
        const lowY = toY(c.low as number);
        const bodyTop = Math.min(openY, closeY);
        const bodyH = Math.max(Math.abs(closeY - openY), 1);
        const midX = x + candleW / 2;

        return (
          <g key={c.date}>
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

function BenchmarkCard({ symbol }: { symbol: string }) {
  const [data, setData] = useState<StockChart | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiGet<StockChart>(`/api/stocks/${symbol}`)
      .then(setData)
      .catch(() => setData(null))
      .finally(() => setLoading(false));
  }, [symbol]);

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-800/60 p-4 flex flex-col gap-2">
      <div className="flex items-baseline gap-2">
        <span className="text-base font-bold text-slate-100">{symbol}</span>
        <span className="text-xs text-slate-400 truncate">
          {CHART_NAMES[symbol] ?? ""}
        </span>
      </div>
      {loading ? (
        <div className="h-[140px] animate-pulse rounded bg-slate-700/50" />
      ) : data ? (
        <>
          <div className="flex items-baseline gap-2">
            <span className="text-xl font-semibold text-slate-100">
              {fmtPrice(data.price)}
            </span>
            <span className={`text-sm font-medium ${pctColor(data.change_pct)}`}>
              {fmtPct(data.change_pct)}
            </span>
          </div>
          <CandlestickChart candles={data.candles} />
          <div className="text-[10px] text-slate-500 text-right">
            3-month OHLC · {data.candles.length} trading days
          </div>
        </>
      ) : (
        <div className="h-[140px] flex items-center justify-center text-xs text-slate-500">
          Data unavailable
        </div>
      )}
    </div>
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
      <span className="w-48 shrink-0 text-sm text-slate-300">{label}</span>
      <div className="flex flex-1 h-4 rounded overflow-hidden">
        <div
          className="bg-emerald-500 transition-all"
          style={{ width: `${leftPct}%` }}
        />
        <div className="w-px bg-slate-900" />
        <div
          className="bg-red-500 transition-all"
          style={{ width: `${rightPct}%` }}
        />
      </div>
      <span className="w-36 shrink-0 text-right text-xs text-slate-300">
        <span className="text-emerald-400">{left.toLocaleString()} {leftLabel}</span>
        {" / "}
        <span className="text-red-400">{right.toLocaleString()} {rightLabel}</span>
      </span>
    </div>
  );
}

// ─── Section Loading Skeleton ─────────────────────────────────────────────────

function Skeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="space-y-2">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="h-6 animate-pulse rounded bg-slate-700/50" />
      ))}
    </div>
  );
}

// ─── Card Wrapper ─────────────────────────────────────────────────────────────

function Card({
  title,
  children,
  footer,
}: {
  title: string;
  children: React.ReactNode;
  footer?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col rounded-xl border border-slate-700 bg-slate-800/60 overflow-hidden">
      <div className="px-4 py-3 border-b border-slate-700 bg-slate-800">
        <h3 className="text-sm font-semibold text-slate-200">{title}</h3>
      </div>
      <div className="flex-1 p-3">{children}</div>
      {footer && (
        <div className="px-4 py-2 border-t border-slate-700/60 text-center">
          {footer}
        </div>
      )}
    </div>
  );
}

// ─── Page ─────────────────────────────────────────────────────────────────────

export default function HomePage() {
  const [breadth, setBreadth] = useState<Breadth | null>(null);
  const [gainers, setGainers] = useState<TopMover[]>([]);
  const [losers, setLosers] = useState<TopMover[]>([]);
  const [unusualVol, setUnusualVol] = useState<TopMover[]>([]);
  const [exDiv, setExDiv] = useState<UpcomingDividend[]>([]);
  const [earnings, setEarnings] = useState<EarningsItem[]>([]);
  const [benchmarks, setBenchmarks] = useState<BenchmarkRate[]>([]);
  const [econCal, setEconCal] = useState<EconomicEvent[]>([]);
  const [news, setNews] = useState<NewsItem[]>([]);

  const [loading, setLoading] = useState({
    breadth: true,
    movers: true,
    events: true,
    rates: true,
    econ: true,
    news: true,
  });

  useEffect(() => {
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

    apiGet<NewsPageResponse>("/api/news?limit=10")
      .then((res) => setNews(res.data))
      .catch(() => {})
      .finally(() => setLoading((p) => ({ ...p, news: false })));
  }, []);

  const today = new Date().toDateString();

  return (
    <main className="px-4 py-6 space-y-6 max-w-[1400px] mx-auto">
      {/* ── Row 1: Benchmark Charts ── */}
      <section>
        <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-3">
          Benchmark Charts · 3-Month OHLC
        </h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <BenchmarkCard symbol="PFF" />
          <BenchmarkCard symbol="SPY" />
          <BenchmarkCard symbol="TLT" />
        </div>
      </section>

      {/* ── Row 2: Market Breadth ── */}
      <section>
        <div className="rounded-xl border border-slate-700 bg-slate-800/60 p-4">
          <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-4">
            Market Breadth · DB Preferred Universe
          </h2>
          {loading.breadth ? (
            <Skeleton rows={4} />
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
            <p className="text-sm text-slate-500">No breadth data available.</p>
          )}
        </div>
      </section>

      {/* ── Row 3: Top Movers ── */}
      <section>
        <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-3">
          Top Movers · DB Preferred Universe
        </h2>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          {/* Top Gainers */}
          <Card
            title="🟢 Top Gainers"
            footer={
              <Link
                href="/screener?sort=change_pct&order=desc"
                className="text-xs text-sky-400 hover:text-sky-300"
              >
                View All →
              </Link>
            }
          >
            {loading.movers ? (
              <Skeleton />
            ) : gainers.length === 0 ? (
              <p className="text-sm text-slate-500">No data</p>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-slate-700">
                    <th className="text-left pb-1">Symbol</th>
                    <th className="text-right pb-1">Last</th>
                    <th className="text-right pb-1">Chg%</th>
                    <th className="text-right pb-1">Vol</th>
                    <th className="text-right pb-1">×Avg</th>
                  </tr>
                </thead>
                <tbody>
                  {gainers.map((m) => (
                    <tr key={m.symbol} className="border-b border-slate-700/40 hover:bg-slate-700/30">
                      <td className="py-0.5">
                        <Link
                          href={`/security/${m.symbol}`}
                          className="text-sky-400 hover:text-sky-300 font-medium"
                        >
                          {m.symbol}
                        </Link>
                      </td>
                      <td className="text-right text-slate-300">{fmtPrice(m.last)}</td>
                      <td className={`text-right ${pctColor(m.change_pct)}`}>
                        {fmtPct(m.change_pct)}
                      </td>
                      <td className="text-right text-slate-400">{fmtVol(m.volume)}</td>
                      <td className="text-right text-amber-400">
                        {m.volume_ratio != null ? m.volume_ratio.toFixed(1) + "×" : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>

          {/* Top Losers */}
          <Card
            title="🔴 Top Losers"
            footer={
              <Link
                href="/screener?sort=change_pct&order=asc"
                className="text-xs text-sky-400 hover:text-sky-300"
              >
                View All →
              </Link>
            }
          >
            {loading.movers ? (
              <Skeleton />
            ) : losers.length === 0 ? (
              <p className="text-sm text-slate-500">No data</p>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-slate-700">
                    <th className="text-left pb-1">Symbol</th>
                    <th className="text-right pb-1">Last</th>
                    <th className="text-right pb-1">Chg%</th>
                    <th className="text-right pb-1">Vol</th>
                    <th className="text-right pb-1">×Avg</th>
                  </tr>
                </thead>
                <tbody>
                  {losers.map((m) => (
                    <tr key={m.symbol} className="border-b border-slate-700/40 hover:bg-slate-700/30">
                      <td className="py-0.5">
                        <Link
                          href={`/security/${m.symbol}`}
                          className="text-sky-400 hover:text-sky-300 font-medium"
                        >
                          {m.symbol}
                        </Link>
                      </td>
                      <td className="text-right text-slate-300">{fmtPrice(m.last)}</td>
                      <td className={`text-right ${pctColor(m.change_pct)}`}>
                        {fmtPct(m.change_pct)}
                      </td>
                      <td className="text-right text-slate-400">{fmtVol(m.volume)}</td>
                      <td className="text-right text-amber-400">
                        {m.volume_ratio != null ? m.volume_ratio.toFixed(1) + "×" : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>

          {/* Unusual Volume */}
          <Card
            title="📊 Unusual Volume"
            footer={
              <Link
                href="/screener?sort=volume&order=desc"
                className="text-xs text-sky-400 hover:text-sky-300"
              >
                View All →
              </Link>
            }
          >
            {loading.movers ? (
              <Skeleton />
            ) : unusualVol.length === 0 ? (
              <p className="text-sm text-slate-500">No data</p>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-slate-700">
                    <th className="text-left pb-1">Symbol</th>
                    <th className="text-right pb-1">Last</th>
                    <th className="text-right pb-1">Chg%</th>
                    <th className="text-right pb-1">Vol</th>
                    <th className="text-right pb-1">xAvg</th>
                  </tr>
                </thead>
                <tbody>
                  {unusualVol.map((m) => (
                    <tr key={m.symbol} className="border-b border-slate-700/40 hover:bg-slate-700/30">
                      <td className="py-0.5">
                        <Link
                          href={`/security/${m.symbol}`}
                          className="text-sky-400 hover:text-sky-300 font-medium"
                        >
                          {m.symbol}
                        </Link>
                      </td>
                      <td className="text-right text-slate-300">{fmtPrice(m.last)}</td>
                      <td className={`text-right ${pctColor(m.change_pct)}`}>
                        {fmtPct(m.change_pct)}
                      </td>
                      <td className="text-right text-slate-400">{fmtVol(m.volume)}</td>
                      <td className="text-right text-amber-400">
                        {m.volume_ratio != null ? m.volume_ratio.toFixed(1) + "×" : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      </section>

      {/* ── Row 4: Upcoming Events ── */}
      <section>
        <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-3">
          Upcoming Events · DB Preferred Universe
        </h2>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {/* Nearest Ex-Dividend */}
          <Card
            title="📅 Nearest Ex-Dividend"
            footer={
              <Link href="/calendar" className="text-xs text-sky-400 hover:text-sky-300">
                View Full Calendar →
              </Link>
            }
          >
            {loading.events ? (
              <Skeleton />
            ) : exDiv.length === 0 ? (
              <p className="text-sm text-slate-500">No upcoming ex-dividend dates</p>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-slate-700">
                    <th className="text-left pb-1">Symbol</th>
                    <th className="text-right pb-1">Ex-Date</th>
                    <th className="text-right pb-1">Days</th>
                    <th className="text-right pb-1">Amt</th>
                    <th className="text-right pb-1">CY</th>
                  </tr>
                </thead>
                <tbody>
                  {exDiv.map((d) => (
                    <tr
                      key={`${d.symbol}-${d.ex_date}`}
                      className={`border-b border-slate-700/40 hover:bg-slate-700/30 ${d.days_away <= 5 ? "bg-amber-900/20" : ""}`}
                    >
                      <td className="py-0.5">
                        <Link
                          href={`/security/${d.symbol}`}
                          className="text-sky-400 hover:text-sky-300 font-medium"
                        >
                          {d.symbol}
                        </Link>
                      </td>
                      <td className="text-right text-slate-300">{fmtDate(d.ex_date)}</td>
                      <td className={`text-right ${d.days_away <= 5 ? "text-amber-400 font-semibold" : "text-slate-400"}`}>
                        {d.days_away}d
                      </td>
                      <td className="text-right text-slate-300">
                        {d.amount != null ? "$" + d.amount.toFixed(4) : "—"}
                      </td>
                      <td className="text-right text-slate-300">
                        {d.cy != null ? d.cy.toFixed(2) + "%" : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>

          {/* Nearest Earnings */}
          <Card
            title="📈 Nearest Earnings"
            footer={
              <Link href="/calendar" className="text-xs text-sky-400 hover:text-sky-300">
                View Full Calendar →
              </Link>
            }
          >
            {loading.events ? (
              <Skeleton />
            ) : earnings.length === 0 ? (
              <p className="text-sm text-slate-500">No upcoming earnings</p>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-slate-700">
                    <th className="text-left pb-1">Common</th>
                    <th className="text-left pb-1">Sector</th>
                    <th className="text-right pb-1">Date</th>
                    <th className="text-right pb-1">EPS Est.</th>
                    <th className="text-right pb-1">Issues</th>
                  </tr>
                </thead>
                <tbody>
                  {earnings.map((e) => (
                    <tr key={`${e.common_stock}-${e.report_date}`} className="border-b border-slate-700/40 hover:bg-slate-700/30">
                      <td className="py-0.5">
                        <Link
                          href={`/stock/${e.common_stock}`}
                          className="text-sky-400 hover:text-sky-300 font-medium"
                        >
                          {e.common_stock}
                        </Link>
                      </td>
                      <td className="text-slate-400 max-w-[90px] truncate">
                        {e.sector ?? "—"}
                      </td>
                      <td className="text-right text-slate-300">{fmtDate(e.report_date)}</td>
                      <td className="text-right text-slate-300">
                        {e.eps_estimated != null ? "$" + e.eps_estimated.toFixed(2) : "—"}
                      </td>
                      <td className="text-right text-slate-400">{e.preferred_count}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      </section>

      {/* ── Row 5: Economic Calendar + Benchmark Rates ── */}
      <section>
        <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-3">
          Market Context
        </h2>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-[2fr_1fr]">
          {/* Economic Calendar */}
          <Card title="🗓 Economic Calendar">
            {loading.econ ? (
              <Skeleton rows={6} />
            ) : econCal.length === 0 ? (
              <p className="text-sm text-slate-500">No upcoming events</p>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-slate-700">
                    <th className="text-left pb-1">Date</th>
                    <th className="text-left pb-1">Time</th>
                    <th className="text-left pb-1">Event</th>
                    <th className="text-right pb-1">Prev</th>
                    <th className="text-right pb-1">Est</th>
                    <th className="text-right pb-1">Actual</th>
                  </tr>
                </thead>
                <tbody>
                  {econCal.slice(0, 10).map((ev, i) => {
                    const isToday = ev.date
                      ? new Date(ev.date + "T00:00:00").toDateString() === today
                      : false;
                    return (
                      <tr
                        key={i}
                        className={`border-b border-slate-700/40 hover:bg-slate-700/30 ${isToday ? "bg-sky-900/20" : ""}`}
                      >
                        <td className="py-0.5 text-slate-300 whitespace-nowrap">
                          {ev.date ? fmtDate(ev.date) : "—"}
                        </td>
                        <td className="py-0.5 text-slate-400 whitespace-nowrap">
                          {ev.time ?? "—"}
                        </td>
                        <td className="py-0.5 text-slate-200 max-w-[200px] truncate">
                          {ev.event}
                        </td>
                        <td className="text-right text-slate-400">
                          {ev.previous != null ? ev.previous : "—"}
                        </td>
                        <td className="text-right text-slate-400">
                          {ev.estimate != null ? ev.estimate : "—"}
                        </td>
                        <td className="text-right text-slate-300">
                          {ev.actual != null ? ev.actual : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            )}
          </Card>

          {/* Benchmark Rates */}
          <Card title="📉 Benchmark Rates">
            {loading.rates ? (
              <Skeleton rows={5} />
            ) : benchmarks.length === 0 ? (
              <p className="text-sm text-slate-500">No rate data</p>
            ) : (
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-500 border-b border-slate-700">
                    <th className="text-left pb-1">Rate</th>
                    <th className="text-right pb-1">Value</th>
                    <th className="text-right pb-1">Chg</th>
                  </tr>
                </thead>
                <tbody>
                  {benchmarks.map((b) => (
                    <tr key={b.benchmark} className="border-b border-slate-700/40">
                      <td className="py-1 font-medium text-slate-200">{b.benchmark}</td>
                      <td className="text-right text-slate-100 font-semibold">
                        {b.rate != null ? b.rate.toFixed(2) + "%" : "—"}
                      </td>
                      <td
                        className={`text-right text-xs ${
                          b.change == null
                            ? "text-slate-500"
                            : b.change > 0
                            ? "text-emerald-400"
                            : b.change < 0
                            ? "text-red-400"
                            : "text-slate-500"
                        }`}
                      >
                        {b.change != null
                          ? (b.change >= 0 ? "+" : "") + (b.change * 100).toFixed(1) + "bp"
                          : "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>
        </div>
      </section>

      {/* ── Row 6: Latest News ── */}
      <section>
        <div className="rounded-xl border border-slate-700 bg-slate-800/60 overflow-hidden">
          <div className="px-4 py-3 border-b border-slate-700 bg-slate-800 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-200">
              📰 Latest News · DB Parent Companies
            </h3>
            <Link href="/news" className="text-xs text-sky-400 hover:text-sky-300">
              More News →
            </Link>
          </div>
          <div className="divide-y divide-slate-700/60">
            {loading.news ? (
              <div className="p-4">
                <Skeleton rows={6} />
              </div>
            ) : news.length === 0 ? (
              <p className="p-4 text-sm text-slate-500">No news available</p>
            ) : (
              news.map((article, i) => (
                <div key={i} className="px-4 py-2.5 hover:bg-slate-700/30 flex items-start gap-3">
                  <div className="flex-1 min-w-0">
                    <a
                      href={article.source_url ?? "#"}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="text-sm text-slate-100 hover:text-sky-300 line-clamp-1 font-medium"
                      title={article.headline}
                    >
                      {article.headline}
                    </a>
                    <div className="flex items-center gap-2 mt-0.5">
                      <span className="text-xs text-slate-500">{article.source_name ?? ""}</span>
                      <span className="text-xs text-slate-600">·</span>
                      <span className="text-xs text-slate-500">{timeAgo(article.published_at)}</span>
                      {article.tagged_symbols.slice(0, 4).map((sym) => (
                        <Link
                          key={sym}
                          href={`/security/${sym}`}
                          className="text-[10px] px-1.5 py-0.5 rounded bg-slate-700 text-sky-400 hover:bg-slate-600"
                        >
                          {sym}
                        </Link>
                      ))}
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      </section>
    </main>
  );
}
