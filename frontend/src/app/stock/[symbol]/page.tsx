"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Link from "next/link";
import { apiGet } from "@/lib/apiClient";

const PriceChart = dynamic(() => import("@/components/PriceChart"), { ssr: false });

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type CommonStockData = {
  symbol: string;
  company_name: string | null;
  price: number | null;
  change: number | null;
  change_pct: number | null;
  net_change: number | null;
  market_cap: number | null;
  pe_ratio: number | null;
  eps: number | null;
  dividend_yield: number | null;
  dividend_per_share: number | null;
  revenue_ttm: number | null;
  net_income: number | null;
  shares_outstanding: number | null;
  high_52w: number | null;
  low_52w: number | null;
  beta: number | null;
  book_value_per_share: number | null;
  price_to_book: number | null;
  return_on_equity: number | null;
  net_profit_margin: number | null;
  debt_to_equity: number | null;
  sector: string | null;
  industry: string | null;
  exchange: string | null;
  ipo_date: string | null;
  website: string | null;
  ceo: string | null;
  employees: string | null;
  description: string | null;
  candles: unknown[];
};

type PreferredIssue = {
  symbol: string;
  company_name: string;
  last: number | null;
  cy: number | null;
  ytw: number | null;
  call_date: string | null;
  maturity_date: string | null;
  security_type: string | null;
  fi_type: string | null;
};

type PaginatedSecurities = {
  data: PreferredIssue[];
  total: number;
  page: number;
  limit: number;
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function fmtPrice(v: number | null | undefined): string {
  if (v == null) return "—";
  return `$${v.toFixed(2)}`;
}

function fmtPct(v: number | null | undefined): string {
  if (v == null) return "—";
  return `${v.toFixed(2)}%`;
}

function fmtLargeNumber(v: number | null | undefined): string {
  if (v == null) return "—";
  if (v >= 1e12) return `$${(v / 1e12).toFixed(2)}T`;
  if (v >= 1e9) return `$${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `$${(v / 1e6).toFixed(2)}M`;
  if (v >= 1e3) return `$${(v / 1e3).toFixed(2)}K`;
  return `$${v.toFixed(0)}`;
}

function fmtShares(v: number | null | undefined): string {
  if (v == null) return "—";
  if (v >= 1e9) return `${(v / 1e9).toFixed(2)}B`;
  if (v >= 1e6) return `${(v / 1e6).toFixed(2)}M`;
  if (v >= 1e3) return `${(v / 1e3).toFixed(2)}K`;
  return v.toFixed(0);
}

function fmtDate(d: string | null | undefined): string {
  if (!d) return "—";
  try {
    return new Date(d).toLocaleDateString("en-US", {
      month: "short",
      day: "numeric",
      year: "numeric",
    });
  } catch {
    return d;
  }
}

function securityTypeBadge(type: string | null, fiType: string | null): string {
  const t = type || fiType || "";
  if (t.includes("PFD") || t.includes("PREF") || t.toLowerCase().includes("preferred")) return "PFD";
  if (t.includes("ETD") || t.includes("BABY") || t.toLowerCase().includes("note")) return "ETD";
  if (t.includes("CONV") || t.toLowerCase().includes("convert")) return "CONV";
  return t || "—";
}

// ---------------------------------------------------------------------------
// Skeleton loader
// ---------------------------------------------------------------------------

function SkeletonBlock({ h = "h-5", w = "w-full" }: { h?: string; w?: string }) {
  return <div className={`animate-pulse rounded bg-slate-700 ${h} ${w}`} />;
}

// ---------------------------------------------------------------------------
// Fundamentals grid
// ---------------------------------------------------------------------------

type FundamentalsGridProps = {
  data: CommonStockData;
  loading: boolean;
};

function FundamentalsGrid({ data, loading }: FundamentalsGridProps) {
  const items = [
    { label: "Market Cap", value: loading ? null : fmtLargeNumber(data.market_cap) },
    { label: "P/E Ratio", value: loading ? null : data.pe_ratio != null ? data.pe_ratio.toFixed(1) : "—" },
    { label: "EPS (TTM)", value: loading ? null : data.eps != null ? `$${data.eps.toFixed(2)}` : "—" },
    { label: "Dividend Yield", value: loading ? null : fmtPct(data.dividend_yield) },
    { label: "Div / Share", value: loading ? null : data.dividend_per_share != null ? `$${data.dividend_per_share.toFixed(2)}` : "—" },
    { label: "Revenue (TTM)", value: loading ? null : fmtLargeNumber(data.revenue_ttm) },
    { label: "Net Income", value: loading ? null : fmtLargeNumber(data.net_income) },
    { label: "Net Margin", value: loading ? null : data.net_profit_margin != null ? `${(data.net_profit_margin * 100).toFixed(2)}%` : "—" },
    { label: "Shares Out", value: loading ? null : fmtShares(data.shares_outstanding) },
    { label: "Book Value/Sh", value: loading ? null : data.book_value_per_share != null ? `$${data.book_value_per_share.toFixed(2)}` : "—" },
    { label: "Price/Book", value: loading ? null : data.price_to_book != null ? data.price_to_book.toFixed(2) : "—" },
    { label: "ROE", value: loading ? null : data.return_on_equity != null ? `${(data.return_on_equity * 100).toFixed(2)}%` : "—" },
    { label: "Debt/Equity", value: loading ? null : data.debt_to_equity != null ? data.debt_to_equity.toFixed(2) : "—" },
    { label: "Beta", value: loading ? null : data.beta != null ? data.beta.toFixed(2) : "—" },
    { label: "52W Range", value: loading ? null : data.low_52w != null && data.high_52w != null ? `$${data.low_52w.toFixed(2)} – $${data.high_52w.toFixed(2)}` : "—" },
    { label: "Exchange", value: loading ? null : data.exchange ?? "—" },
    { label: "IPO Date", value: loading ? null : data.ipo_date ?? "—" },
    { label: "Employees", value: loading ? null : data.employees != null ? Number(data.employees).toLocaleString() : "—" },
  ];

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider">
          Fundamentals
        </h2>
        {!loading && data.ceo && (
          <span className="text-xs text-slate-500">CEO: <span className="text-slate-300">{data.ceo}</span></span>
        )}
        {!loading && data.website && (
          <a
            href={data.website}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-blue-400 hover:text-blue-300 hover:underline"
          >
            {data.website.replace(/^https?:\/\//, "")} ↗
          </a>
        )}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-x-4 gap-y-4">
        {items.map(({ label, value }) => (
          <div key={label} className="flex flex-col gap-1">
            <span className="text-xs text-slate-500">{label}</span>
            {loading ? (
              <SkeletonBlock h="h-5" w="w-20" />
            ) : (
              <span className="text-sm font-medium text-slate-100">{value}</span>
            )}
          </div>
        ))}
      </div>
      {!loading && data.description && (
        <p className="mt-4 text-xs text-slate-400 leading-relaxed line-clamp-4">
          {data.description}
        </p>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Preferred Issues table
// ---------------------------------------------------------------------------

type PreferredIssuesTableProps = {
  symbol: string;
};

function PreferredIssuesTable({ symbol }: PreferredIssuesTableProps) {
  const [issues, setIssues] = useState<PreferredIssue[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    apiGet<PaginatedSecurities>(
      `/api/securities?common_stock=${encodeURIComponent(symbol)}&limit=200&sort=symbol&order=asc`
    )
      .then((resp) => setIssues(resp.data))
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [symbol]);

  return (
    <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
      <h2 className="text-sm font-semibold text-slate-400 uppercase tracking-wider mb-4">
        Preferred Issues & Baby Bonds
      </h2>

      {loading && (
        <div className="space-y-2">
          {[...Array(4)].map((_, i) => (
            <SkeletonBlock key={i} h="h-8" />
          ))}
        </div>
      )}

      {error && !loading && (
        <div className="text-red-400 text-sm py-4 text-center">
          Failed to load preferred issues: {error}
        </div>
      )}

      {!loading && !error && issues.length === 0 && (
        <div className="text-slate-500 text-sm py-4 text-center">
          No preferred issues found for {symbol}.
        </div>
      )}

      {!loading && !error && issues.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-slate-700 text-left">
                <th className="pb-2 pr-4 text-xs font-medium text-slate-400">Symbol</th>
                <th className="pb-2 pr-4 text-xs font-medium text-slate-400 text-right">Last</th>
                <th className="pb-2 pr-4 text-xs font-medium text-slate-400 text-right">CY</th>
                <th className="pb-2 pr-4 text-xs font-medium text-slate-400 text-right">YTW</th>
                <th className="pb-2 pr-4 text-xs font-medium text-slate-400">Call Date</th>
                <th className="pb-2 pr-4 text-xs font-medium text-slate-400">Maturity</th>
                <th className="pb-2 text-xs font-medium text-slate-400">Type</th>
              </tr>
            </thead>
            <tbody>
              {issues.map((issue, idx) => {
                const badge = securityTypeBadge(issue.security_type, issue.fi_type);
                const badgeColor =
                  badge === "PFD"
                    ? "bg-blue-900/60 text-blue-300 border-blue-700"
                    : badge === "ETD"
                    ? "bg-violet-900/60 text-violet-300 border-violet-700"
                    : badge === "CONV"
                    ? "bg-amber-900/60 text-amber-300 border-amber-700"
                    : "bg-slate-700 text-slate-300 border-slate-600";

                return (
                  <tr
                    key={issue.symbol}
                    className={`border-b border-slate-800 hover:bg-slate-800/40 transition-colors ${
                      idx % 2 === 0 ? "bg-transparent" : "bg-slate-800/20"
                    }`}
                  >
                    <td className="py-2.5 pr-4">
                      <Link
                        href={`/security/${issue.symbol}`}
                        className="font-mono font-medium text-blue-400 hover:text-blue-300 hover:underline"
                      >
                        {issue.symbol}
                      </Link>
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-slate-200">
                      {fmtPrice(issue.last)}
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-emerald-400">
                      {issue.cy != null ? fmtPct(issue.cy) : "—"}
                    </td>
                    <td className="py-2.5 pr-4 text-right font-mono text-sky-400">
                      {issue.ytw != null ? fmtPct(issue.ytw) : "—"}
                    </td>
                    <td className="py-2.5 pr-4 text-slate-300 text-xs">
                      {fmtDate(issue.call_date)}
                    </td>
                    <td className="py-2.5 pr-4 text-slate-300 text-xs">
                      {fmtDate(issue.maturity_date)}
                    </td>
                    <td className="py-2.5">
                      <span
                        className={`inline-block px-1.5 py-0.5 text-xs rounded border font-medium ${badgeColor}`}
                      >
                        {badge}
                      </span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-slate-500">{issues.length} issue{issues.length !== 1 ? "s" : ""}</p>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

export default function CommonStockPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = (params?.symbol ?? "").toUpperCase();

  const [stockData, setStockData] = useState<CommonStockData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Market Events badge — count of high-impact events in last 30 days
  const [marketEventCount, setMarketEventCount] = useState<number>(0);

  useEffect(() => {
    if (!symbol) return;
    const fromDate = new Date();
    fromDate.setDate(fromDate.getDate() - 30);
    const fromStr = fromDate.toISOString().slice(0, 10);
    apiGet<{ markers: unknown[] }>(
      `/api/news/chart-markers?symbol=${encodeURIComponent(symbol)}&from_date=${fromStr}`
    )
      .then((d) => setMarketEventCount(d.markers.length))
      .catch(() => setMarketEventCount(0));
  }, [symbol]);

  useEffect(() => {
    if (!symbol) return;
    setLoading(true);
    setError(null);
    apiGet<CommonStockData>(`/api/stocks/${encodeURIComponent(symbol)}?full=true`)
      .then((data) => setStockData(data))
      .catch((e: Error) => {
        // Surface a clean "not found" message for invalid symbols
        const msg = e.message.toLowerCase();
        if (msg.includes("404") || msg.includes("not found")) {
          setError(`Symbol "${symbol}" was not found. Please check the ticker and try again.`);
        } else {
          setError(e.message);
        }
      })
      .finally(() => setLoading(false));
  }, [symbol]);

  const price = stockData?.price ?? null;
  const changePct = stockData?.change_pct ?? null;
  const netChange = stockData?.net_change ?? null;
  const isPositive = (changePct ?? 0) >= 0;
  const changeColor = isPositive ? "text-emerald-400" : "text-red-400";
  const changeArrow = isPositive ? "▲" : "▼";

  return (
    <div className="min-h-screen bg-[#0d1117] text-slate-100">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-6">

        {/* Breadcrumb */}
        <nav className="text-xs text-slate-500 mb-4 flex items-center gap-1.5">
          <Link href="/" className="hover:text-slate-300 transition-colors">Home</Link>
          <span>/</span>
          <span className="text-slate-300">{symbol}</span>
        </nav>

        {/* Hero Section */}
        <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 mb-6">
          {loading ? (
            <div className="space-y-3">
              <SkeletonBlock h="h-8" w="w-32" />
              <SkeletonBlock h="h-5" w="w-64" />
              <SkeletonBlock h="h-7" w="w-48" />
            </div>
          ) : error ? (
            <div className="text-red-400">
              <p className="font-medium">Failed to load {symbol}</p>
              <p className="text-sm mt-1 text-red-300">{error}</p>
              <button
                onClick={() => {
                  setLoading(true);
                  setError(null);
                  apiGet<CommonStockData>(`/api/stocks/${encodeURIComponent(symbol)}?full=true`)
                    .then((data) => setStockData(data))
                    .catch((e: Error) => {
                      const msg = e.message.toLowerCase();
                      if (msg.includes("404") || msg.includes("not found")) {
                        setError(`Symbol "${symbol}" was not found. Please check the ticker and try again.`);
                      } else {
                        setError(e.message);
                      }
                    })
                    .finally(() => setLoading(false));
                }}
                className="mt-3 px-3 py-1.5 text-xs bg-slate-700 hover:bg-slate-600 rounded border border-slate-600 text-slate-200 transition-colors"
              >
                Retry
              </button>
            </div>
          ) : stockData ? (
            <div>
              <div className="flex flex-wrap items-start gap-x-4 gap-y-1">
                <h1 className="text-3xl font-bold font-mono text-white">{symbol}</h1>
                {stockData.sector && (
                  <span className="mt-1.5 px-2 py-0.5 text-xs rounded bg-slate-700 border border-slate-600 text-slate-300">
                    {stockData.sector}
                  </span>
                )}
              </div>
              {stockData.company_name && (
                <p className="mt-1 text-slate-400 text-base">{stockData.company_name}</p>
              )}
              {stockData.industry && (
                <p className="text-xs text-slate-500 mt-0.5">{stockData.industry}</p>
              )}
              <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                {price != null ? (
                  <span className="text-2xl font-semibold font-mono text-slate-100">
                    ${price.toFixed(2)}
                  </span>
                ) : (
                  <span className="text-2xl font-semibold text-slate-500">—</span>
                )}
                {changePct != null && (
                  <span className={`text-base font-medium ${changeColor}`}>
                    {changeArrow} {netChange != null ? `$${Math.abs(netChange).toFixed(2)}` : ""}{" "}
                    ({Math.abs(changePct).toFixed(2)}%)
                  </span>
                )}
                {marketEventCount > 0 && (
                  <a
                    href="#price-chart"
                    className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-red-950/70 border border-red-800/60 text-red-300 text-xs font-medium hover:bg-red-900/60 transition-colors"
                    title="High-impact market events in the last 30 days — click to view on chart"
                  >
                    <span className="w-1.5 h-1.5 rounded-full bg-red-500 animate-pulse flex-shrink-0" />
                    {marketEventCount} market-moving event{marketEventCount !== 1 ? "s" : ""}
                  </a>
                )}
              </div>
            </div>
          ) : null}
        </div>

        {/* Price Chart — hide when there's a terminal error (unknown symbol) */}
        {!error && (
          <div id="price-chart">
            <PriceChart symbol={symbol} />
          </div>
        )}

        {/* Fundamentals Grid — hide when there's a terminal error */}
        {!error && (
        <FundamentalsGrid
          data={
            stockData ?? {
              symbol,
              company_name: null,
              price: null,
              change: null,
              change_pct: null,
              net_change: null,
              market_cap: null,
              pe_ratio: null,
              eps: null,
              dividend_yield: null,
              dividend_per_share: null,
              revenue_ttm: null,
              net_income: null,
              shares_outstanding: null,
              high_52w: null,
              low_52w: null,
              beta: null,
              book_value_per_share: null,
              price_to_book: null,
              return_on_equity: null,
              net_profit_margin: null,
              debt_to_equity: null,
              sector: null,
              industry: null,
              exchange: null,
              ipo_date: null,
              website: null,
              ceo: null,
              employees: null,
              description: null,
              candles: [],
            }
          }
          loading={loading}
        />
        )}

        {/* Preferred Issues Table — hide when there's a terminal error */}
        {!error && <PreferredIssuesTable symbol={symbol} />}

      </div>
    </div>
  );
}
