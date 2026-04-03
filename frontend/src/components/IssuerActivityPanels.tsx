"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import PaywallOverlay from "@/components/PaywallOverlay";
import { Badge, Card, SectionHeading } from "@/components/ui";
import { useSubscription } from "@/hooks/useSubscription";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { shouldFetchProData } from "@/lib/proFetchGuard";
import {
  filingKey,
  formatSecFilingDate,
  getSecFilingImpactLevel,
  SecFilingImpactBadge,
  secHref,
  type SecFilingListItem,
} from "@/components/SecFilingsTable";

type ImpactBadgeCfg = {
  variant: "loss" | "neutral";
  dotCls: string;
  textCls: string;
  rowBgCls: string;
  icon: string;
};

type NewsItem = {
  id: number;
  headline: string;
  source_name: string | null;
  source_url: string;
  published_at: string | null;
  impact_level: string | null;
  impact_category: string | null;
  impact_reason: string | null;
  affected_preferred_tickers: string[];
  expected_price_move: string | null;
};

type NewsPreviewResponse = {
  data: NewsItem[];
  total: number;
};

type FilingItem = SecFilingListItem & {
  cik: string | null;
};

type FilingsPreviewResponse = {
  query_symbol: string | null;
  resolved_symbol: string;
  company_name: string | null;
  cik: string | null;
  filings: FilingItem[];
};

function impactCfg(level: string | null): ImpactBadgeCfg | null {
  if (level === "high") {
    return {
      variant: "loss",
      dotCls: "bg-red-500",
      textCls: "text-red-300",
      rowBgCls: "bg-red-950/20 border-red-900/30",
      icon: "🔥",
    };
  }
  if (level === "medium") {
    return {
      variant: "neutral",
      dotCls: "bg-amber-400",
      textCls: "text-amber-300",
      rowBgCls: "bg-amber-950/15 border-amber-900/25",
      icon: "⚠",
    };
  }
  return null;
}

function fmtCategory(raw: string | null): string {
  if (!raw) return "";
  return raw.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function timeAgo(s: string | null | undefined): string {
  if (!s) return "—";
  const diffMs = Date.now() - new Date(s).getTime();
  const minutes = Math.floor(diffMs / 60000);
  if (minutes < 60) return `${Math.max(minutes, 1)}m ago`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours}h ago`;
  const days = Math.floor(hours / 24);
  if (days < 7) return `${days}d ago`;
  return new Date(s).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function PreviewSkeleton({ rows = 4, impact = false }: { rows?: number; impact?: boolean }) {
  return (
    <div className="space-y-3 animate-pulse">
      {Array.from({ length: rows }).map((_, idx) => (
        <div key={idx} className="rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60 px-4 py-3">
          {impact && <div className="mb-2 h-5 w-28 rounded border border-red-900/30 bg-red-950/50" />}
          <div className="mb-2 h-3.5 w-3/4 rounded bg-[var(--ds-bg-card-elevated)]" />
          <div className="h-2.5 w-1/3 rounded bg-[var(--ds-bg-card-elevated)]/70" />
        </div>
      ))}
    </div>
  );
}

function ImpactBadge({ article, cfg }: { article: NewsItem; cfg: ImpactBadgeCfg }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function handleOutside(event: MouseEvent) {
      if (ref.current && !ref.current.contains(event.target as Node)) {
        setOpen(false);
      }
    }

    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [open]);

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        onClick={() => setOpen((value) => !value)}
        className="inline-flex cursor-pointer"
        title="Why flagged? Click for details"
      >
        <Badge variant={cfg.variant} className="gap-1.5 px-2 py-1 text-xs">
          <span>{cfg.icon}</span>
          <span className="max-w-[140px] truncate">{fmtCategory(article.impact_category)}</span>
        </Badge>
      </button>

      {open && (
        <div className="absolute left-0 top-full z-50 mt-1.5 w-72 rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-3 text-xs shadow-xl">
          <div className="absolute -top-1.5 left-3 h-3 w-3 rotate-45 border-l border-t border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]" />
          <div className="flex items-center gap-1.5">
            <span className={`h-2 w-2 flex-shrink-0 rounded-full ${cfg.dotCls}`} />
            <span className={`text-[11px] font-semibold ${cfg.textCls}`}>
              {article.impact_level === "high" ? "High Impact" : "Medium Impact"}
              {article.impact_category && ` · ${fmtCategory(article.impact_category)}`}
            </span>
          </div>
          {article.impact_reason && (
            <p className="mt-2 leading-relaxed text-[var(--ds-text-secondary)]">{article.impact_reason}</p>
          )}
          {article.expected_price_move && (
            <div className="mt-2 flex items-center gap-1.5 text-[var(--ds-text-secondary)]">
              <span className="text-[var(--ds-text-muted)]">Expected move:</span>
              <span className="font-mono text-[var(--ds-text-primary)]">{article.expected_price_move}</span>
            </div>
          )}
          {article.affected_preferred_tickers.length > 0 && (
            <div className="mt-2">
              <p className="mb-1 text-[var(--ds-text-muted)]">Affected tickers:</p>
              <div className="flex flex-wrap gap-1">
                {article.affected_preferred_tickers.map((ticker) => (
                  <Link
                    key={ticker}
                    href={`/security/${ticker}`}
                    onClick={() => setOpen(false)}
                    className="inline-flex text-[var(--ds-text-accent)] hover:underline"
                  >
                    <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                      {ticker}
                    </Badge>
                  </Link>
                ))}
              </div>
            </div>
          )}
          <button
            onClick={() => setOpen(false)}
            className="pt-2 text-[9px] text-[var(--ds-text-muted)] hover:text-[var(--ds-text-secondary)]"
          >
            Close
          </button>
        </div>
      )}
    </div>
  );
}

function NewsArticleCard({ article }: { article: NewsItem }) {
  const cfg = impactCfg(article.impact_level);
  const borderCls = cfg
    ? cfg.rowBgCls
    : "border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60 hover:bg-[var(--ds-bg-card-elevated)]/80";

  return (
    <article className={`rounded-lg border px-4 py-3 transition-colors ${borderCls}`}>
      {cfg && (
        <div className="mb-1.5">
          <ImpactBadge article={article} cfg={cfg} />
        </div>
      )}
      {article.impact_level ? (
        <Link
          href={`/news/${article.id}`}
          className="block text-sm font-medium leading-snug text-[var(--ds-text-accent)] hover:underline"
        >
          {article.headline}
        </Link>
      ) : (
        <a
          href={article.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="block text-sm font-medium leading-snug text-[var(--ds-text-accent)] hover:underline"
        >
          {article.headline}
        </a>
      )}
      {article.affected_preferred_tickers.length > 0 && (
        <div className="mt-1 flex flex-wrap items-center gap-1">
          <span className="text-[9px] uppercase tracking-wide text-[var(--ds-text-muted)]">Affected:</span>
          {article.affected_preferred_tickers.map((ticker) => (
            <Link
              key={ticker}
              href={`/security/${ticker}`}
              className="inline-flex text-[var(--ds-text-accent)] hover:underline"
            >
              <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                {ticker}
              </Badge>
            </Link>
          ))}
        </div>
      )}
      <div className="mt-1.5 flex items-center gap-2 text-xs text-[var(--ds-text-muted)]">
        <span>{article.source_name ?? "Unknown source"}</span>
        <span className="text-[var(--ds-text-muted)]">·</span>
        <span title={article.published_at ?? undefined}>{timeAgo(article.published_at)}</span>
        {article.impact_level ? (
          <Link
            href={`/news/${article.id}`}
            className="ml-auto text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-accent)]"
          >
            Read →
          </Link>
        ) : (
          <a
            href={article.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="ml-auto text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-accent)]"
          >
            Read →
          </a>
        )}
      </div>
    </article>
  );
}

type IssuerNewsPreviewSectionProps = {
  symbol: string;
  accessToken?: string;
};

export function IssuerNewsPreviewSection({
  symbol,
  accessToken,
}: IssuerNewsPreviewSectionProps) {
  const { isPro } = useSubscription();
  const canFetchProData = shouldFetchProData({ isPro, accessToken });
  const [articles, setArticles] = useState<NewsItem[]>([]);
  const [mmTotal, setMmTotal] = useState(0);
  const [marketMoving, setMarketMoving] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [mmCount, setMmCount] = useState<number | null>(null);

  useEffect(() => {
    if (!isPro) {
      setArticles([]);
      setLoading(false);
      setError(null);
      return;
    }
    if (!canFetchProData) {
      setLoading(true);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);

    const encodedSymbol = encodeURIComponent(symbol);
    const url = marketMoving
      ? `/api/news/market-moving?symbol=${encodedSymbol}&limit=5`
      : `/api/news?symbol=${encodedSymbol}&limit=5`;

    apiGet<NewsPreviewResponse>(url, { headers: buildAuthHeaders(accessToken) })
      .then((response) => {
        setArticles(response.data);
        if (marketMoving) setMmTotal(response.total ?? 0);
      })
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [symbol, marketMoving, accessToken, isPro, canFetchProData]);

  useEffect(() => {
    if (!canFetchProData) {
      setMmCount(null);
      return;
    }

    apiGet<NewsPreviewResponse>(
      `/api/news/market-moving?symbol=${encodeURIComponent(symbol)}&limit=1`,
      { headers: buildAuthHeaders(accessToken) },
    )
      .then((response) => setMmCount(response.total ?? 0))
      .catch(() => setMmCount(null));
  }, [symbol, accessToken, canFetchProData]);

  if (!isPro) {
    return (
      <Card className="flex h-full flex-col px-6 py-5" variant="default">
        <SectionHeading heading="News" subtitle="Latest issuer and parent-company coverage" className="mb-4" />
        <PaywallOverlay reason="free-tier" featureName="News" />
      </Card>
    );
  }

  return (
    <Card className="flex h-full flex-col px-6 py-5" variant="default">
      <SectionHeading
        heading="News"
        subtitle="Latest issuer and parent-company coverage"
        className="mb-4"
        action={(
          <div className="flex items-center gap-2">
            <button
              onClick={() => setMarketMoving((value) => !value)}
              title={marketMoving ? "Show all news" : "Show market-moving news only"}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-xs font-medium transition-all ${
                marketMoving
                  ? "border-red-700/60 bg-red-900/50 text-red-300 shadow-sm shadow-red-900/30"
                  : "border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-muted)] hover:border-[var(--ds-border-strong)] hover:text-[var(--ds-text-primary)]"
              }`}
            >
              <span className={`leading-none ${marketMoving ? "animate-pulse" : ""}`}>🔥</span>
              <span>Market-Moving</span>
              {mmCount != null && mmCount > 0 && !marketMoving && (
                <span className="ml-0.5 rounded-full border border-red-700/40 bg-red-900/60 px-1 py-px text-[9px] font-semibold text-red-300">
                  {mmCount}
                </span>
              )}
              {marketMoving && <span className="ml-0.5 h-1.5 w-1.5 rounded-full bg-red-400" />}
            </button>
            <Link
              href={`/news?symbol=${encodeURIComponent(symbol)}${marketMoving ? "&market_moving=true" : ""}`}
              className="whitespace-nowrap text-xs text-[var(--ds-text-accent)] hover:underline"
            >
              View All →
            </Link>
          </div>
        )}
      />

      {marketMoving && (
        <div className="mb-3 flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-red-800/40 bg-red-950/50 px-2 py-1 text-[10px] text-red-300">
            🔥 Market-moving only
            {mmTotal > 0 && <span className="opacity-70">· {mmTotal} total</span>}
            <button
              onClick={() => setMarketMoving(false)}
              className="ml-0.5 leading-none text-red-500 transition-colors hover:text-red-300"
              aria-label="Clear filter"
            >
              ✕
            </button>
          </span>
        </div>
      )}

      {loading && <PreviewSkeleton rows={4} impact={marketMoving} />}
      {error && !loading && <p className="text-sm text-[var(--ds-status-error)]">Failed to load news: {error}</p>}
      {!loading && !error && articles.length === 0 && (
        <p className="text-sm text-[var(--ds-text-muted)]">
          {marketMoving
            ? "No market-moving articles flagged for this issuer yet."
            : "No recent news found for this issuer."}
        </p>
      )}
      {!loading && !error && articles.length > 0 && (
        <div className="flex-1 space-y-3">
          {articles.map((article) => (
            <NewsArticleCard key={article.id} article={article} />
          ))}
        </div>
      )}
    </Card>
  );
}

type IssuerSecFilingsPreviewSectionProps = {
  symbol: string;
  accessToken?: string;
};

export function IssuerSecFilingsPreviewSection({
  symbol,
  accessToken,
}: IssuerSecFilingsPreviewSectionProps) {
  const { isPro } = useSubscription();
  const canFetchProData = shouldFetchProData({ isPro, accessToken });
  const [filings, setFilings] = useState<FilingItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!isPro) {
      setFilings([]);
      setLoading(false);
      setError(null);
      return;
    }
    if (!canFetchProData) {
      setLoading(true);
      setError(null);
      return;
    }

    setLoading(true);
    setError(null);

    apiGet<FilingsPreviewResponse>(
      `/api/edgar/filings?symbol=${encodeURIComponent(symbol)}&limit=5`,
      { headers: buildAuthHeaders(accessToken) },
    )
      .then((response) => setFilings(response.filings))
      .catch((err: Error) => setError(err.message))
      .finally(() => setLoading(false));
  }, [symbol, accessToken, isPro, canFetchProData]);

  if (!isPro) {
    return (
      <Card className="h-full px-6 py-5" variant="default">
        <SectionHeading heading="SEC Filings" subtitle="Recent issuer filings from the SEC feed" className="mb-4" />
        <PaywallOverlay reason="free-tier" featureName="SEC Filings" />
      </Card>
    );
  }

  return (
    <Card className="h-full px-6 py-5" variant="default">
      <SectionHeading
        heading="SEC Filings"
        subtitle="Recent issuer filings from the SEC feed"
        className="mb-4"
        action={(
          <Link
            href={`/sec-filings?symbol=${encodeURIComponent(symbol)}`}
            className="whitespace-nowrap text-xs text-[var(--ds-text-accent)] hover:underline"
          >
            View All SEC Filings →
          </Link>
        )}
      />

      {loading && <PreviewSkeleton />}
      {error && !loading && <p className="text-sm text-[var(--ds-status-error)]">Failed to load filings: {error}</p>}
      {!loading && !error && filings.length === 0 && (
        <p className="text-sm text-[var(--ds-text-muted)]">No recent SEC filings found for this issuer.</p>
      )}
      {!loading && !error && filings.length > 0 && (
        <div className="space-y-3">
          {filings.map((filing, idx) => {
            const impactLevel = getSecFilingImpactLevel(filing);
            const isHigh = impactLevel === "high";
            const isMedium = impactLevel === "medium";
            const hasBadge = isHigh || isMedium;
            const rowBorder = isHigh
              ? "border-red-800/60"
              : isMedium
                ? "border-amber-800/50"
                : "border-[var(--ds-border-muted)]";

            return (
              <div
                key={filingKey(filing, idx)}
                className={`rounded-lg border bg-[var(--ds-bg-card-elevated)]/60 px-4 py-3 ${rowBorder}`}
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="status" className="px-2 py-0.5 text-[10px] uppercase tracking-wide">
                        {filing.filing_type ?? "Filing"}
                      </Badge>
                      <span className="text-xs text-[var(--ds-text-muted)]">
                        {formatSecFilingDate(filing.filed_at)}
                      </span>
                      {hasBadge && <SecFilingImpactBadge filing={filing} />}
                    </div>
                    <p className="mt-1 text-sm text-[var(--ds-text-primary)]">
                      {filing.description ?? "SEC filing"}
                    </p>
                    {hasBadge && filing.impact_reason && (
                      <p className="mt-1 text-xs leading-relaxed text-[var(--ds-text-secondary)]">
                        {filing.impact_reason}
                      </p>
                    )}
                    {hasBadge && filing.affected_preferred_tickers && filing.affected_preferred_tickers.length > 0 && (
                      <div className="mt-1.5 flex flex-wrap gap-1">
                        {filing.affected_preferred_tickers.map((ticker) => (
                          <Link
                            key={ticker}
                            href={`/security/${ticker}`}
                            className="inline-flex text-[var(--ds-text-accent)] hover:underline"
                          >
                            <Badge variant="ticker" className="px-1.5 py-0.5 font-mono text-[10px]">
                              {ticker}
                            </Badge>
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                  {secHref(filing) && (
                    filing.classification_id ? (
                      <Link
                        href={`/sec/${filing.classification_id}`}
                        className="shrink-0 text-xs text-[var(--ds-text-accent)] hover:opacity-90"
                      >
                        View →
                      </Link>
                    ) : (
                      <a
                        href={filing.edgar_url!}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="shrink-0 text-xs text-[var(--ds-text-accent)] hover:opacity-90"
                      >
                        SEC →
                      </a>
                    )
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </Card>
  );
}
