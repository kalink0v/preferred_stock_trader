"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import {
  PageShell,
  PageHeader,
  Card,
  Badge,
  Button,
  EmptyState,
} from "@/components/ui";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type RelatedSecurity = {
  symbol: string;
  company_name: string;
  security_type: string | null;
  fi_type: string | null;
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
  related_securities: RelatedSecurity[];
  // Impact classification fields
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

// ---------------------------------------------------------------------------
// Section definitions  (slug: null = All News)
// ---------------------------------------------------------------------------

type SectionDef = {
  slug: string | null;
  label: string;
  subtitle: string;
  accentColor: string;
  badgeClass: string;
  badgeLabel: string;
};

const SECTIONS: SectionDef[] = [
  {
    slug: null,
    label: "All News",
    subtitle: "All publishers · latest 20",
    accentColor: "text-slate-400",
    badgeClass: "bg-slate-700/60 text-slate-300 border border-slate-600/40",
    badgeLabel: "News",
  },
  {
    slug: "seekingalpha",
    label: "SeekingAlpha",
    subtitle: "Articles · Earnings call transcripts",
    accentColor: "text-orange-400",
    badgeClass: "bg-orange-900/40 text-orange-300 border border-orange-700/40",
    badgeLabel: "SeekingAlpha",
  },
  {
    slug: "press_releases",
    label: "Press Releases",
    subtitle: "BusinessWire · PRNewswire · GlobeNewswire",
    accentColor: "text-blue-400",
    badgeClass: "bg-blue-900/40 text-blue-300 border border-blue-700/40",
    badgeLabel: "Press Release",
  },
  {
    slug: "analysis",
    label: "Market Analysis",
    subtitle: "Zacks · Barron's · Fool · Benzinga",
    accentColor: "text-teal-400",
    badgeClass: "bg-teal-900/40 text-teal-300 border border-teal-700/40",
    badgeLabel: "Analysis",
  },
  {
    slug: "youtube",
    label: "YouTube",
    subtitle: "Financial video content",
    accentColor: "text-red-400",
    badgeClass: "bg-red-900/40 text-red-300 border border-red-700/40",
    badgeLabel: "YouTube",
  },
];

// security_type / fi_type → display chip style
type ChipStyle = { label: string; cls: string };

function securityChipStyle(sec: RelatedSecurity): ChipStyle {
  const ft = (sec.fi_type ?? "").toLowerCase();
  const st = (sec.security_type ?? "").toLowerCase();

  if (ft === "preferred" || st.includes("preferred"))
    return { label: "PFD", cls: "bg-violet-900/50 text-violet-300 border border-violet-700/40" };
  if (ft === "etd" || st.includes("baby bond") || st.includes("etd"))
    return { label: "ETD", cls: "bg-amber-900/50 text-amber-300 border border-amber-700/40" };
  if (ft === "convertible" || st.includes("convert"))
    return { label: "CONV", cls: "bg-green-900/50 text-green-300 border border-green-700/40" };
  return { label: "SEC", cls: "bg-slate-700/60 text-slate-400 border border-slate-600/40" };
}

const ARTICLES_PER_SECTION = 10;

// ---------------------------------------------------------------------------
// Impact badge helpers
// ---------------------------------------------------------------------------

/** Convert snake_case or lowercase category to Title Case for display */
function formatCategory(raw: string | null): string {
  if (!raw) return "";
  return raw
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

type ImpactBadgeConfig = {
  containerCls: string;
  dotCls: string;
  textCls: string;
  icon: string;
};

function impactBadgeConfig(level: string | null): ImpactBadgeConfig | null {
  if (level === "high") {
    return {
      containerCls: "bg-red-950/60 border border-red-700/50 hover:bg-red-950/80",
      dotCls: "bg-red-500",
      textCls: "text-red-300",
      icon: "🔥",
    };
  }
  if (level === "medium") {
    return {
      containerCls: "bg-amber-950/60 border border-amber-700/50 hover:bg-amber-950/80",
      dotCls: "bg-amber-400",
      textCls: "text-amber-300",
      icon: "⚠",
    };
  }
  return null;
}

// ---------------------------------------------------------------------------
// Why Flagged tooltip
// ---------------------------------------------------------------------------

function WhyFlaggedTooltip({
  article,
  cfg,
}: {
  article: NewsItem;
  cfg: ImpactBadgeConfig;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const isHigh = article.impact_level === "high";

  useEffect(() => {
    if (!open) return;
    function handleClick(e: MouseEvent) {
      if (ref.current && !ref.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    document.addEventListener("mousedown", handleClick);
    return () => document.removeEventListener("mousedown", handleClick);
  }, [open]);

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="cursor-pointer"
        title="Why flagged? Click for details"
      >
        <Badge
          variant={isHigh ? "loss" : "neutral"}
          className={
            isHigh
              ? "inline-flex items-center gap-1.5 px-2 py-1 text-xs font-semibold"
              : "inline-flex items-center gap-1.5 px-2 py-1 text-xs font-semibold !bg-[var(--ds-bg-card-elevated)] !text-[var(--ds-status-warning)] !border-[var(--ds-status-warning)]"
          }
        >
          <span>{cfg.icon}</span>
          <span className="max-w-[140px] truncate">{formatCategory(article.impact_category)}</span>
        </Badge>
      </button>

      {open && (
        <div className="absolute z-50 left-0 top-full mt-1.5 w-64 max-w-[calc(100vw-2rem)] rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] shadow-xl text-xs p-3 space-y-2">
          <div className="absolute -top-1.5 left-3 w-3 h-3 bg-[var(--ds-bg-card)] border-l border-t border-[var(--ds-border-default)] rotate-45" />

          <div className="flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full flex-shrink-0 ${cfg.dotCls}`} />
            <span className={`font-semibold text-[11px] ${isHigh ? "text-[var(--ds-status-error)]" : "text-[var(--ds-status-warning)]"}`}>
              {isHigh ? "High Impact" : "Medium Impact"}
              {article.impact_category && ` · ${formatCategory(article.impact_category)}`}
            </span>
          </div>

          {article.impact_reason && (
            <p className="text-[var(--ds-text-secondary)] leading-relaxed">{article.impact_reason}</p>
          )}

          {article.expected_price_move && (
            <div className="flex items-center gap-1.5 text-[var(--ds-text-muted)]">
              <span>Expected move:</span>
              <span className="font-mono text-[var(--ds-text-primary)]">{article.expected_price_move}</span>
            </div>
          )}

          {article.affected_preferred_tickers.length > 0 && (
            <div>
              <p className="text-[var(--ds-text-muted)] mb-1">Affected tickers:</p>
              <div className="flex flex-wrap gap-1">
                {article.affected_preferred_tickers.map((ticker) => (
                  <Link
                    key={ticker}
                    href={`/security/${ticker}`}
                    onClick={() => setOpen(false)}
                    className="text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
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
            type="button"
            onClick={() => setOpen(false)}
            className="text-[9px] text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)] transition-colors pt-0.5"
          >
            Close
          </button>
        </div>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Affected preferred ticker chips (below article row)
// ---------------------------------------------------------------------------

function AffectedTickerChips({ tickers }: { tickers: string[] }) {
  if (tickers.length === 0) return null;
  return (
    <div className="mt-1 flex flex-wrap items-center gap-1">
      <span className="text-[9px] uppercase tracking-wide text-[var(--ds-text-muted)]">Affected:</span>
      {tickers.map((ticker) => (
        <Link key={ticker} href={`/security/${ticker}`} className="text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300">
          <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
            {ticker}
          </Badge>
        </Link>
      ))}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function timeAgo(iso: string | null): string {
  if (!iso) return "";
  const diff = Date.now() - new Date(iso).getTime();
  const m = Math.floor(diff / 60000);
  if (m < 60) return `${m}m ago`;
  const h = Math.floor(m / 60);
  if (h < 24) return `${h}h ago`;
  const d = Math.floor(h / 24);
  if (d < 7) return `${d}d ago`;
  return new Date(iso).toLocaleDateString("en-US", { month: "short", day: "numeric" });
}

function formatDate(iso: string | null): string {
  if (!iso) return "";
  return new Date(iso).toLocaleDateString("en-US", {
    month: "short", day: "numeric", year: "numeric",
  });
}

// ---------------------------------------------------------------------------
// Ticker chips component
// ---------------------------------------------------------------------------

function TickerChips({ securities, max = 6 }: { securities: RelatedSecurity[]; max?: number }) {
  const [expanded, setExpanded] = useState(false);
  if (securities.length === 0) return null;

  const shown = expanded ? securities : securities.slice(0, max);
  const overflow = securities.length - max;

  return (
    <div className="mt-1.5 flex flex-wrap items-center gap-1">
      {shown.map((sec) => (
        <Link
          key={sec.symbol}
          href={`/security/${sec.symbol}`}
          title={sec.company_name}
          className="text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
        >
          <Badge variant="ticker" className="inline-flex items-center gap-0.5 px-1.5 py-0.5 text-[10px]">
            <span className="opacity-60 text-[9px]">{securityChipStyle(sec).label}</span>
            <span>{sec.symbol}</span>
          </Badge>
        </Link>
      ))}
      {!expanded && overflow > 0 && (
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => setExpanded(true)}
          className="h-auto py-0.5 text-[10px]"
        >
          +{overflow} more
        </Button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Single article row
// ---------------------------------------------------------------------------

function impactRowBg(level: string | null): string {
  if (level === "high") {
    return "border-b border-[var(--ds-border-muted)] last:border-0 bg-red-950/25 hover:bg-red-950/35";
  }
  if (level === "medium") {
    return "border-b border-[var(--ds-border-muted)] last:border-0 bg-amber-950/20 hover:bg-amber-950/30";
  }
  return "border-b border-[var(--ds-border-muted)] last:border-0 hover:bg-[var(--ds-bg-card-elevated)]";
}

function ArticleRow({
  article,
  section,
  showBadge,
}: {
  article: NewsItem;
  section: SectionDef;
  showBadge: boolean;
}) {
  const badgeCfg = impactBadgeConfig(article.impact_level);

  return (
    <div className={`px-4 py-2.5 transition-colors ${impactRowBg(article.impact_level)}`}>
      <a
        href={article.source_url}
        target="_blank"
        rel="noopener noreferrer"
        className="block text-sm font-medium leading-snug text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
      >
        {article.headline}
      </a>

      <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1">
        {badgeCfg && <WhyFlaggedTooltip article={article} cfg={badgeCfg} />}

        {showBadge && (
          <Badge variant="category" className="px-1.5 py-0.5 text-[10px]">
            {section.badgeLabel}
          </Badge>
        )}

        {article.source_name && (
          <Badge variant="category" className="px-1.5 py-0.5 text-[10px]">
            {article.source_name}
          </Badge>
        )}
        <span className="text-xs text-[var(--ds-text-muted)]">·</span>
        <span
          className="text-xs text-[var(--ds-text-muted)]"
          title={formatDate(article.published_at)}
        >
          {timeAgo(article.published_at)}
        </span>
        <a
          href={article.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="ml-auto text-[10px] text-slate-500 dark:text-slate-400 hover:text-sky-300"
        >
          Read →
        </a>
      </div>

      {article.affected_preferred_tickers.length > 0 && (
        <AffectedTickerChips tickers={article.affected_preferred_tickers} />
      )}

      <TickerChips securities={article.related_securities} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Skeleton loader
// ---------------------------------------------------------------------------

function ArticleSkeleton({ showImpactPlaceholder = false }: { showImpactPlaceholder?: boolean }) {
  return (
    <div className="animate-pulse border-b border-[var(--ds-border-muted)] px-4 py-2.5 last:border-0">
      <div className="mb-1.5 h-3.5 w-4/5 rounded bg-[var(--ds-bg-card-elevated)]" />
      <div className="mb-1 flex items-center gap-2">
        {showImpactPlaceholder && (
          <div className="h-4 w-20 rounded border border-[var(--ds-status-error)]/30 bg-red-950/40" />
        )}
        <div className="h-2.5 w-24 rounded bg-[var(--ds-bg-card-elevated)]" />
        <div className="h-2.5 w-16 rounded bg-[var(--ds-bg-card-elevated)]" />
      </div>
      <div className="flex gap-1.5">
        <div className="h-4 w-12 rounded bg-[var(--ds-bg-card-elevated)]" />
        <div className="h-4 w-16 rounded bg-[var(--ds-bg-card-elevated)]" />
        <div className="h-4 w-10 rounded bg-[var(--ds-bg-card-elevated)]" />
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Market-Moving section card (39.23 — full-width, top of overview grid)
// ---------------------------------------------------------------------------

function MarketMovingCard({
  symbolFilter,
  onViewAll,
  marketMovingActive,
  accessToken,
}: {
  symbolFilter: string;
  onViewAll: () => void;
  marketMovingActive: boolean;
  accessToken?: string;
}) {
  const [response, setResponse] = useState<NewsPageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  const fetchData = useCallback((sym: string) => {
    const params = new URLSearchParams({ page: "1", limit: "10" });
    if (sym.trim()) params.set("symbol", sym.trim().toUpperCase());
    setLoading(true);
    setError(false);
    apiGet<NewsPageResponse>(`/api/news/market-moving?${params}`, { headers: buildAuthHeaders(accessToken) })
      .then(setResponse)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [accessToken]);

  useEffect(() => { fetchData(symbolFilter); }, [symbolFilter, fetchData]);

  const articles = response?.data ?? [];
  const total = response?.total ?? 0;

  return (
    <Card
      className="overflow-hidden border-[var(--ds-status-error)]/40 bg-gradient-to-b from-red-950/20 to-[var(--ds-bg-card-elevated)]"
      header={
        <div className="flex items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <span className="text-base">🔥</span>
            <div>
              <h2 className="text-xs font-semibold uppercase tracking-widest text-[var(--ds-status-error)]">
                Market-Moving News
              </h2>
              <p className="text-[10px] text-[var(--ds-text-muted)] mt-0.5">
                High &amp; medium impact · dividend actions, downgrades, redemptions
              </p>
            </div>
          </div>
          <div className="flex items-center gap-3">
            {total > 0 && (
              <span className="text-[10px] text-[var(--ds-text-muted)]">{total.toLocaleString()} flagged</span>
            )}
            <Button type="button" variant="ghost" size="sm" onClick={onViewAll} className="text-[11px] whitespace-nowrap">
              {marketMovingActive ? "Showing All →" : "View All →"}
            </Button>
          </div>
        </div>
      }
    >
      {loading ? (
        <div>{Array.from({ length: 5 }).map((_, i) => <ArticleSkeleton key={i} showImpactPlaceholder />)}</div>
      ) : error ? (
        <div className="flex items-center justify-center h-24 text-xs text-[var(--ds-status-error)]">
          Failed to load market-moving news
        </div>
      ) : articles.length === 0 ? (
        <EmptyState
          heading="No market-moving articles"
          message={
            symbolFilter
              ? `No market-moving articles found for ${symbolFilter}.`
              : "No market-moving articles yet — check back after next classification run."
          }
          className="h-24 py-6"
        />
      ) : (
        <div>
          {articles.map((a) => (
            <ArticleRow key={a.id} article={a} section={SECTIONS[0]} showBadge={false} />
          ))}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Section card (used in "Overview" mode)
// ---------------------------------------------------------------------------

type SectionState = {
  response: NewsPageResponse | null;
  loading: boolean;
  error: boolean;
};

function SectionCard({
  section,
  state,
  onViewAll,
}: {
  section: SectionDef;
  state: SectionState;
  onViewAll: () => void;
}) {
  const articles = state.response?.data ?? [];
  const total = state.response?.total ?? 0;

  return (
    <Card
      className="overflow-hidden flex flex-col"
      header={
        <div className="flex items-center justify-between gap-3">
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-widest text-[var(--ds-text-secondary)]">
              {section.label}
            </h2>
            <p className="text-[10px] text-[var(--ds-text-muted)] mt-0.5">{section.subtitle}</p>
          </div>
          <div className="flex items-center gap-3">
            {total > 0 && (
              <span className="text-[10px] text-[var(--ds-text-muted)]">
                {total.toLocaleString()} total
              </span>
            )}
            <Button type="button" variant="ghost" size="sm" onClick={onViewAll} className="text-[11px] whitespace-nowrap">
              View All →
            </Button>
          </div>
        </div>
      }
    >
      {state.loading ? (
        <div>{Array.from({ length: 5 }).map((_, i) => <ArticleSkeleton key={i} />)}</div>
      ) : state.error ? (
        <div className="flex items-center justify-center h-32 text-xs text-[var(--ds-status-error)]">
          Failed to load
        </div>
      ) : articles.length === 0 ? (
        <EmptyState heading="No articles" message="No articles in this section." className="h-32 py-6" />
      ) : (
        <div>
          {articles.map((a) => (
            <ArticleRow key={a.id} article={a} section={section} showBadge={false} />
          ))}
        </div>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Full-section view (with pagination)
// ---------------------------------------------------------------------------

function Pagination({
  page, pages, total, limit, onPage,
}: {
  page: number; pages: number; total: number; limit: number;
  onPage: (p: number) => void;
}) {
  if (pages <= 1) return null;
  const from = (page - 1) * limit + 1;
  const to = Math.min(page * limit, total);
  return (
    <div className="flex items-center justify-between px-4 py-3 border-t border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]">
      <span className="text-xs text-[var(--ds-text-muted)]">{from}–{to} of {total} articles</span>
      <div className="flex items-center gap-2">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => onPage(page - 1)}
          disabled={page <= 1}
          className="text-xs"
        >
          ← Prev
        </Button>
        <span className="text-xs text-[var(--ds-text-muted)]">Page {page} / {pages}</span>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          onClick={() => onPage(page + 1)}
          disabled={page >= pages}
          className="text-xs"
        >
          Next →
        </Button>
      </div>
    </div>
  );
}

function FullSectionView({
  section,
  symbolFilter,
  marketMoving,
  onBack,
  accessToken,
}: {
  section: SectionDef;
  symbolFilter: string;
  marketMoving: boolean;
  onBack: () => void;
  accessToken?: string;
}) {
  const [page, setPage] = useState(1);
  const [response, setResponse] = useState<NewsPageResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  const fetchData = useCallback((p: number, sym: string, mm: boolean) => {
    const params = new URLSearchParams({ page: String(p), limit: "20" });
    if (section.slug) params.set("section", section.slug);
    if (sym.trim()) params.set("symbol", sym.trim().toUpperCase());
    if (mm) params.set("market_moving", "true");
    setLoading(true);
    setError(false);
    apiGet<NewsPageResponse>(`/api/news?${params}`, { headers: buildAuthHeaders(accessToken) })
      .then(setResponse)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [section.slug, accessToken]);

  useEffect(() => { fetchData(page, symbolFilter, marketMoving); }, [page, symbolFilter, marketMoving, fetchData]);

  function handlePage(p: number) {
    setPage(p);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const articles = response?.data ?? [];

  const headerTitle = marketMoving
    ? (section.slug ? `${section.label} · Market-Moving` : "Market-Moving News")
    : section.label;

  return (
    <Card className="overflow-hidden p-0">
      <div className="flex items-center gap-3 border-b border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)] px-4 py-3">
        <Button type="button" variant="ghost" size="sm" onClick={onBack} className="text-xs">
          ← Back
        </Button>
        <div className="flex-1">
          <h2 className={`text-xs font-semibold uppercase tracking-widest ${marketMoving ? "text-[var(--ds-status-error)]" : "text-[var(--ds-text-secondary)]"}`}>
            {headerTitle}
          </h2>
          <p className="text-[10px] text-[var(--ds-text-muted)]">
            {marketMoving ? "High & medium impact articles only" : section.subtitle}
          </p>
        </div>
        {response && (
          <span className="text-[10px] text-[var(--ds-text-muted)]">
            {response.total.toLocaleString()} articles
          </span>
        )}
      </div>

      <div className="min-h-[400px]">
        {loading ? (
          <div>{Array.from({ length: 10 }).map((_, i) => <ArticleSkeleton key={i} showImpactPlaceholder={marketMoving} />)}</div>
        ) : error ? (
          <div className="flex items-center justify-center h-48 text-sm text-[var(--ds-status-error)]">
            Failed to load news. Please try again.
          </div>
        ) : articles.length === 0 ? (
          <EmptyState
            heading={marketMoving ? "No market-moving articles" : "No articles"}
            message={
              marketMoving
                ? "No market-moving articles found. Run classification to flag articles."
                : "No articles found."
            }
            className="h-48 py-10"
          />
        ) : (
          <div>
            {articles.map((a) => (
              <ArticleRow key={a.id} article={a} section={section} showBadge={section.slug === null && !marketMoving} />
            ))}
          </div>
        )}
      </div>

      {response && !loading && (
        <Pagination
          page={response.page}
          pages={response.pages}
          total={response.total}
          limit={response.limit}
          onPage={handlePage}
        />
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Overview grid — all sections side by side
// ---------------------------------------------------------------------------

function OverviewGrid({
  symbolFilter,
  marketMoving,
  onSelectSection,
  onViewAllMarketMoving,
  accessToken,
}: {
  symbolFilter: string;
  marketMoving: boolean;
  onSelectSection: (idx: number) => void;
  onViewAllMarketMoving: () => void;
  accessToken?: string;
}) {
  const [states, setStates] = useState<SectionState[]>(
    SECTIONS.map(() => ({ response: null, loading: true, error: false })),
  );

  const fetchSection = useCallback(async (idx: number, sym: string, mm: boolean) => {
    const section = SECTIONS[idx];
    const params = new URLSearchParams({ page: "1", limit: String(ARTICLES_PER_SECTION) });
    if (section.slug) params.set("section", section.slug);
    if (sym.trim()) params.set("symbol", sym.trim().toUpperCase());
    if (mm) params.set("market_moving", "true");

    setStates((prev) => {
      const next = [...prev];
      next[idx] = { ...next[idx], loading: true, error: false };
      return next;
    });

    try {
      const res = await apiGet<NewsPageResponse>(`/api/news?${params}`, { headers: buildAuthHeaders(accessToken) });
      setStates((prev) => {
        const next = [...prev];
        next[idx] = { response: res, loading: false, error: false };
        return next;
      });
    } catch {
      setStates((prev) => {
        const next = [...prev];
        next[idx] = { ...next[idx], loading: false, error: true };
        return next;
      });
    }
  }, [accessToken]);

  useEffect(() => {
    SECTIONS.forEach((_, idx) => fetchSection(idx, symbolFilter, marketMoving));
  }, [symbolFilter, marketMoving, fetchSection]);

  return (
    <div className="space-y-6">
      {/* Row 1: SeekingAlpha + Press Releases */}
      <section>
        <h2 className="mb-3 text-xs font-semibold uppercase tracking-widest text-[var(--ds-text-muted)]">
          Publisher Sections
        </h2>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <SectionCard
            section={SECTIONS[1]}
            state={states[1]}
            onViewAll={() => onSelectSection(1)}
          />
          <SectionCard
            section={SECTIONS[2]}
            state={states[2]}
            onViewAll={() => onSelectSection(2)}
          />
        </div>
      </section>

      {/* Row 2: Market Analysis + YouTube */}
      <section>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <SectionCard
            section={SECTIONS[3]}
            state={states[3]}
            onViewAll={() => onSelectSection(3)}
          />
          <SectionCard
            section={SECTIONS[4]}
            state={states[4]}
            onViewAll={() => onSelectSection(4)}
          />
        </div>
      </section>

      {/* Row 3: All News + Market-Moving side by side */}
      <section>
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          <SectionCard
            section={SECTIONS[0]}
            state={states[0]}
            onViewAll={() => onSelectSection(0)}
          />
          <MarketMovingCard
            symbolFilter={symbolFilter}
            onViewAll={onViewAllMarketMoving}
            marketMovingActive={marketMoving}
            accessToken={accessToken}
          />
        </div>
      </section>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

function NewsPageContent() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  const initialSymbol = (searchParams.get("symbol") ?? "").toUpperCase();
  const initialMarketMoving = searchParams.get("market_moving") === "true";

  const [activeSection, setActiveSection] = useState<number | null>(null);
  const [symbolFilter, setSymbolFilter] = useState(initialSymbol);
  const [appliedSymbol, setAppliedSymbol] = useState(initialSymbol);
  const [marketMoving, setMarketMoving] = useState(initialMarketMoving);

  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Sync URL → state on navigation
  useEffect(() => {
    const nextSymbol = (searchParams.get("symbol") ?? "").toUpperCase();
    const nextMM = searchParams.get("market_moving") === "true";
    setSymbolFilter(nextSymbol);
    setAppliedSymbol(nextSymbol);
    setMarketMoving(nextMM);
  }, [searchParams]);

  // Debounce symbol input
  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      setAppliedSymbol(symbolFilter);
    }, 350);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [symbolFilter]);

  /** Push market_moving toggle state into URL for shareability */
  function toggleMarketMoving() {
    const next = !marketMoving;
    setMarketMoving(next);
    const params = new URLSearchParams(searchParams.toString());
    if (next) {
      params.set("market_moving", "true");
    } else {
      params.delete("market_moving");
    }
    router.push(`/news?${params.toString()}`, { scroll: false });
  }

  /** Called when user clicks "View All →" on the Market-Moving card */
  function handleViewAllMarketMoving() {
    if (!marketMoving) {
      setMarketMoving(true);
      const params = new URLSearchParams(searchParams.toString());
      params.set("market_moving", "true");
      router.push(`/news?${params.toString()}`, { scroll: false });
    }
    // Navigate to full-section All News view (section 0) with market_moving active
    setActiveSection(0);
  }

  return (
    <PageShell variant="dashboard" className="space-y-4">
      <PageHeader
        title="News"
        subtitle="Financial news for preferred stock parent companies · updated every 5 min"
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant={marketMoving ? "primary" : "secondary"}
              size="sm"
              onClick={toggleMarketMoving}
              title={marketMoving ? "Show all news" : "Show only market-moving news"}
              className="gap-1.5 text-xs"
            >
              <span className={marketMoving ? "animate-pulse" : ""}>🔥</span>
              <span>Market-Moving</span>
              {marketMoving && (
                <span className="ml-0.5 w-1.5 h-1.5 rounded-full bg-current opacity-80" />
              )}
            </Button>
            <div className="relative">
              <input
                type="text"
                value={symbolFilter}
                onChange={(e) => setSymbolFilter(e.target.value.toUpperCase())}
                placeholder="Filter by symbol…"
                className="w-full sm:w-44 rounded border border-[var(--ds-border-default)] bg-[var(--ds-bg-input)] px-3 py-1.5 text-xs text-[var(--ds-text-primary)] placeholder:text-[var(--ds-text-muted)] focus:outline-none focus:ring-2 focus:ring-[var(--ds-text-accent)] uppercase"
              />
              {symbolFilter && (
                <button
                  type="button"
                  onClick={() => setSymbolFilter("")}
                  className="absolute right-2 top-1/2 -translate-y-1/2 text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)] text-xs"
                  aria-label="Clear symbol filter"
                >
                  ✕
                </button>
              )}
            </div>
          </div>
        }
      />

      {/* Section tabs */}
      <div className="flex flex-wrap gap-2">
        {SECTIONS.map((s, idx) => (
          <Button
            key={idx}
            type="button"
            variant={activeSection === idx ? "primary" : "ghost"}
            size="sm"
            onClick={() => setActiveSection(activeSection === idx ? null : idx)}
            className="text-xs rounded-full"
          >
            {s.label}
          </Button>
        ))}
        {activeSection !== null && (
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={() => setActiveSection(null)}
            className="text-xs rounded-full"
          >
            ← Overview
          </Button>
        )}
      </div>

      {marketMoving && (
        <div className="flex items-center gap-2">
          <Badge
            variant="loss"
            className="inline-flex items-center gap-1.5 text-[10px] rounded-full"
          >
            🔥 Showing only market-moving (high &amp; medium impact) articles
            <button
              type="button"
              onClick={toggleMarketMoving}
              className="ml-1 opacity-70 hover:opacity-100 transition-opacity leading-none"
              aria-label="Clear market-moving filter"
            >
              ✕
            </button>
          </Badge>
        </div>
      )}

      {activeSection !== null ? (
        <FullSectionView
          section={SECTIONS[activeSection]}
          symbolFilter={appliedSymbol}
          marketMoving={marketMoving}
          onBack={() => setActiveSection(null)}
          accessToken={accessToken}
        />
      ) : (
        <OverviewGrid
          symbolFilter={appliedSymbol}
          marketMoving={marketMoving}
          onSelectSection={setActiveSection}
          onViewAllMarketMoving={handleViewAllMarketMoving}
          accessToken={accessToken}
        />
      )}
    </PageShell>
  );
}

export default function NewsPage() {
  const { isPro } = useSubscription();

  if (!isPro) {
    return (
      <PageShell variant="dashboard">
        <PaywallOverlay reason="free-tier" featureName="News" />
      </PageShell>
    );
  }

  return (
    <Suspense
      fallback={
        <PageShell variant="dashboard">
          <p className="text-sm text-[var(--ds-text-muted)]">Loading news…</p>
        </PageShell>
      }
    >
      <NewsPageContent />
    </Suspense>
  );
}
