"use client";

import React, { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useSession } from "next-auth/react";
import DetailBreadcrumb from "@/components/DetailBreadcrumb";
import {
  IssuerNewsPreviewSection,
  IssuerSecFilingsPreviewSection,
} from "@/components/IssuerActivityPanels";
import { Badge, Card, PageShell, SectionHeading, StatDisplay, Table } from "@/components/ui";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { hasAccessToken } from "@/lib/proFetchGuard";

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
  return <div className={`animate-pulse rounded bg-[var(--ds-border-muted)] ${h} ${w}`} />;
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
    <Card className="p-6" variant="default">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
        <SectionHeading heading="Fundamentals" className="grow border-b-0 pb-0" />
        {!loading && data.ceo && (
          <span className="text-xs text-[var(--ds-text-muted)]">CEO: <span className="text-[var(--ds-text-secondary)]">{data.ceo}</span></span>
        )}
        {!loading && data.website && (
          <a
            href={data.website}
            target="_blank"
            rel="noopener noreferrer"
            className="text-xs text-[var(--ds-text-accent)] hover:underline"
          >
            {data.website.replace(/^https?:\/\//, "")} ↗
          </a>
        )}
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-x-4 gap-y-4">
        {items.map(({ label, value }) => (
          loading ? (
            <div key={label} className="flex flex-col gap-1">
              <span className="text-xs text-[var(--ds-text-muted)]">{label}</span>
              <SkeletonBlock h="h-5" w="w-20" />
            </div>
          ) : (
            <StatDisplay
              key={label}
              label={label}
              value={value ?? "—"}
              className="gap-1 [&_.ds-caption]:text-xs [&_.ds-data]:text-sm [&_.ds-data]:font-medium"
            />
          )
        ))}
      </div>
      {!loading && data.description && (
        <p className="mt-4 text-xs text-[var(--ds-text-muted)] leading-relaxed line-clamp-4">
          {data.description}
        </p>
      )}
    </Card>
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
    <Card className="p-6" variant="default">
      <SectionHeading
        heading="Preferred Issues & Baby Bonds"
        className="mb-4"
        action={
          <Link
            href={`/screener?common_stock=${symbol}`}
            className="text-sm text-[var(--ds-text-accent)] hover:underline"
          >
            View all in Screener →
          </Link>
        }
      />

      {loading && (
        <div className="space-y-2">
          {[...Array(4)].map((_, i) => (
            <SkeletonBlock key={i} h="h-8" />
          ))}
        </div>
      )}

      {error && !loading && (
        <div className="text-[var(--ds-status-error)] text-sm py-4 text-center">
          Failed to load preferred issues: {error}
        </div>
      )}

      {!loading && !error && issues.length === 0 && (
        <div className="text-[var(--ds-text-muted)] text-sm py-4 text-center">
          No preferred issues found for {symbol}.
        </div>
      )}

      {!loading && !error && issues.length > 0 && (
        <div className="overflow-x-auto">
          <Table density="compact" striped hoverable className="rounded-none border-0">
            <Table.Table>
              <Table.Head>
                <Table.Row>
                  <Table.HeaderCell>Symbol</Table.HeaderCell>
                  <Table.HeaderCell className="text-right">Last</Table.HeaderCell>
                  <Table.HeaderCell className="text-right">CY</Table.HeaderCell>
                  <Table.HeaderCell className="text-right">YTW</Table.HeaderCell>
                  <Table.HeaderCell>Call Date</Table.HeaderCell>
                  <Table.HeaderCell>Maturity</Table.HeaderCell>
                  <Table.HeaderCell>Type</Table.HeaderCell>
                </Table.Row>
              </Table.Head>
              <Table.Body>
              {issues.map((issue, idx) => {
                const badge = securityTypeBadge(issue.security_type, issue.fi_type);
                const badgeVariant = badge === "PFD" ? "status" : badge === "ETD" ? "category" : badge === "CONV" ? "neutral" : "ticker";

                return (
                  <Table.Row
                    key={issue.symbol}
                    className={idx % 2 === 0 ? undefined : "bg-[var(--ds-bg-card-elevated)]/20"}
                  >
                    <Table.Cell>
                      <Link
                        href={`/security/${issue.symbol}`}
                        className="font-mono font-medium text-[var(--ds-text-accent)] hover:underline"
                      >
                        {issue.symbol}
                      </Link>
                    </Table.Cell>
                    <Table.Cell className="text-right font-mono text-[var(--ds-text-primary)]">
                      {fmtPrice(issue.last)}
                    </Table.Cell>
                    <Table.Cell className="text-right font-mono text-[var(--ds-financial-gain)]">
                      {issue.cy != null ? fmtPct(issue.cy) : "—"}
                    </Table.Cell>
                    <Table.Cell className="text-right font-mono text-[var(--ds-financial-gain)]">
                      {issue.ytw != null ? fmtPct(issue.ytw) : "—"}
                    </Table.Cell>
                    <Table.Cell className="text-xs text-[var(--ds-text-secondary)]">
                      {fmtDate(issue.call_date)}
                    </Table.Cell>
                    <Table.Cell className="text-xs text-[var(--ds-text-secondary)]">
                      {fmtDate(issue.maturity_date)}
                    </Table.Cell>
                    <Table.Cell>
                      <Badge variant={badgeVariant}>
                        {badge}
                      </Badge>
                    </Table.Cell>
                  </Table.Row>
                );
              })}
              </Table.Body>
            </Table.Table>
          </Table>
          <p className="mt-3 text-xs text-[var(--ds-text-muted)]">{issues.length} issue{issues.length !== 1 ? "s" : ""}</p>
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

export default function CommonStockPage() {
  const params = useParams<{ symbol: string }>();
  const symbol = (params?.symbol ?? "").toUpperCase();
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  const [stockData, setStockData] = useState<CommonStockData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Market Events badge — count of high-impact events in last 30 days
  const [marketEventCount, setMarketEventCount] = useState<number>(0);

  useEffect(() => {
    if (!symbol) return;
    if (!hasAccessToken(accessToken)) {
      setMarketEventCount(0);
      return;
    }
    const fromDate = new Date();
    fromDate.setDate(fromDate.getDate() - 30);
    const fromStr = fromDate.toISOString().slice(0, 10);
    apiGet<{ markers: unknown[] }>(
      `/api/news/chart-markers?symbol=${encodeURIComponent(symbol)}&from_date=${fromStr}`,
      { headers: buildAuthHeaders(accessToken) },
    )
      .then((d) => setMarketEventCount(d.markers.length))
      .catch(() => setMarketEventCount(0));
  }, [symbol, accessToken]);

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
  const changeColor = isPositive ? "text-[var(--ds-financial-gain)]" : "text-[var(--ds-financial-loss)]";
  const changeArrow = isPositive ? "▲" : "▼";

  return (
    <PageShell variant="detail">
      <div className="space-y-6">
        <DetailBreadcrumb screenerHref="/screener" />

        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.25fr)_minmax(0,0.95fr)]">
          {/* Hero Section */}
          <Card className="p-6" variant="default">
            {loading ? (
              <div className="space-y-3">
                <SkeletonBlock h="h-8" w="w-32" />
                <SkeletonBlock h="h-5" w="w-64" />
                <SkeletonBlock h="h-7" w="w-48" />
              </div>
            ) : error ? (
              <div className="text-[var(--ds-status-error)]">
                <p className="font-medium">Failed to load {symbol}</p>
                <p className="mt-1 text-sm text-[var(--ds-status-error)]">{error}</p>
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
                  className="mt-3 rounded border border-[var(--ds-border-default)] bg-[var(--ds-bg-input)] px-3 py-1.5 text-xs text-[var(--ds-text-primary)] transition-colors hover:opacity-90"
                >
                  Retry
                </button>
              </div>
            ) : stockData ? (
              <div>
                <SectionHeading heading={symbol} className="mb-2 border-b-0 pb-0" />
                <div className="flex flex-wrap items-start gap-x-4 gap-y-1">
                  {stockData.sector && (
                    <Badge variant="category" className="mt-1.5">
                      {stockData.sector}
                    </Badge>
                  )}
                  {stockData.exchange && <Badge variant="status">{stockData.exchange}</Badge>}
                  {stockData.industry && <Badge variant="ticker">{stockData.industry}</Badge>}
                </div>
                {stockData.company_name && (
                  <p className="mt-1 text-base text-[var(--ds-text-secondary)]">{stockData.company_name}</p>
                )}
                <div className="mt-3 flex flex-wrap items-baseline gap-x-3 gap-y-1">
                  {price != null ? (
                    <span className="font-mono text-2xl font-semibold text-[var(--ds-text-primary)]">
                      ${price.toFixed(2)}
                    </span>
                  ) : (
                    <span className="text-2xl font-semibold text-[var(--ds-text-muted)]">—</span>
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
                      className="inline-flex"
                      title="High-impact market events in the last 30 days — click to view on chart"
                    >
                      <Badge variant="loss" className="gap-1.5">
                        <span className="h-1.5 w-1.5 flex-shrink-0 animate-pulse rounded-full bg-red-500" />
                        {marketEventCount} market-moving event{marketEventCount !== 1 ? "s" : ""}
                      </Badge>
                    </a>
                  )}
                </div>
              </div>
            ) : null}
          </Card>

          {!error && <PreferredIssuesTable symbol={symbol} />}
        </div>

        {/* Price Chart — hide when there's a terminal error (unknown symbol) */}
        {!error && (
          <div id="price-chart">
            <PriceChart symbol={symbol} />
          </div>
        )}

        {!error && (
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <IssuerNewsPreviewSection symbol={symbol} accessToken={accessToken} />
            <IssuerSecFilingsPreviewSection symbol={symbol} accessToken={accessToken} />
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
      </div>
    </PageShell>
  );
}
