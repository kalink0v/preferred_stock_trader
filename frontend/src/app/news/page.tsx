"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { apiGet } from "@/lib/apiClient";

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
        onClick={() => setOpen((v) => !v)}
        className={`inline-flex items-center gap-1.5 text-xs px-2 py-1 rounded font-semibold transition-colors cursor-pointer ${cfg.containerCls} ${cfg.textCls}`}
        title="Why flagged? Click for details"
      >
        <span>{cfg.icon}</span>
        <span className="max-w-[140px] truncate">{formatCategory(article.impact_category)}</span>
      </button>

      {open && (
        <div className="absolute z-50 left-0 top-full mt-1.5 w-72 rounded-lg border border-slate-600 bg-slate-900 shadow-xl text-xs p-3 space-y-2">
          {/* Arrow */}
          <div className="absolute -top-1.5 left-3 w-3 h-3 bg-slate-900 border-l border-t border-slate-600 rotate-45" />

          <div className="flex items-center gap-1.5">
            <span className={`w-2 h-2 rounded-full flex-shrink-0 ${cfg.dotCls}`} />
            <span className={`font-semibold text-[11px] ${cfg.textCls}`}>
              {article.impact_level === "high" ? "High Impact" : "Medium Impact"}
              {article.impact_category && ` · ${formatCategory(article.impact_category)}`}
            </span>
          </div>

          {article.impact_reason && (
            <p className="text-slate-300 leading-relaxed">{article.impact_reason}</p>
          )}

          {article.expected_price_move && (
            <div className="flex items-center gap-1.5 text-slate-400">
              <span className="text-slate-500">Expected move:</span>
              <span className="font-mono text-slate-200">{article.expected_price_move}</span>
            </div>
          )}

          {article.affected_preferred_tickers.length > 0 && (
            <div>
              <p className="text-slate-500 mb-1">Affected tickers:</p>
              <div className="flex flex-wrap gap-1">
                {article.affected_preferred_tickers.map((ticker) => (
                  <Link
                    key={ticker}
                    href={`/security/${ticker}`}
                    onClick={() => setOpen(false)}
                    className="text-[10px] px-1.5 py-0.5 rounded bg-violet-900/60 text-violet-300 border border-violet-700/40 hover:bg-violet-800/60 transition-colors font-medium"
                  >
                    {ticker}
                  </Link>
                ))}
              </div>
            </div>
          )}

          <button
            onClick={() => setOpen(false)}
            className="text-[9px] text-slate-600 hover:text-slate-400 transition-colors pt-0.5"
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
    <div className="flex flex-wrap items-center gap-1 mt-1">
      <span className="text-[9px] text-slate-600 uppercase tracking-wide">Affected:</span>
      {tickers.map((ticker) => (
        <Link
          key={ticker}
          href={`/security/${ticker}`}
          className="inline-flex items-center text-[10px] px-1.5 py-0.5 rounded font-medium bg-violet-900/40 text-violet-300 border border-violet-600/60 hover:bg-violet-800/50 transition-colors"
        >
          {ticker}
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
    <div className="flex flex-wrap items-center gap-1 mt-1.5">
      {shown.map((sec) => {
        const { label, cls } = securityChipStyle(sec);
        return (
          <Link
            key={sec.symbol}
            href={`/security/${sec.symbol}`}
            title={sec.company_name}
            className={`inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded font-medium hover:opacity-80 transition-opacity ${cls}`}
          >
            <span className="opacity-60 text-[9px]">{label}</span>
            <span>{sec.symbol}</span>
          </Link>
        );
      })}
      {!expanded && overflow > 0 && (
        <button
          onClick={() => setExpanded(true)}
          className="text-[10px] text-slate-500 hover:text-slate-300 transition-colors"
        >
          +{overflow} more
        </button>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Single article row
// ---------------------------------------------------------------------------

function impactRowBg(level: string | null): string {
  if (level === "high")   return "bg-red-950/25 hover:bg-red-950/35 border-b border-red-900/30 last:border-0";
  if (level === "medium") return "bg-amber-950/20 hover:bg-amber-950/30 border-b border-amber-900/25 last:border-0";
  return "hover:bg-slate-700/20 border-b border-slate-700/50 last:border-0";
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
      {/* Headline */}
      <a
        href={article.source_url}
        target="_blank"
        rel="noopener noreferrer"
        className="text-sm font-medium text-slate-100 hover:text-sky-300 leading-snug block"
      >
        {article.headline}
      </a>

      {/* Meta row */}
      <div className="flex flex-wrap items-center gap-x-2 gap-y-1 mt-1">
        {/* Impact badge with tooltip */}
        {badgeCfg && (
          <WhyFlaggedTooltip article={article} cfg={badgeCfg} />
        )}

        {/* Publisher section badge (only in All News view) */}
        {showBadge && (
          <span className={`text-[10px] px-1.5 py-0.5 rounded font-medium ${section.badgeClass}`}>
            {section.badgeLabel}
          </span>
        )}

        <span className="text-xs text-slate-500">{article.source_name ?? ""}</span>
        <span className="text-xs text-slate-600">·</span>
        <span
          className="text-xs text-slate-500"
          title={formatDate(article.published_at)}
        >
          {timeAgo(article.published_at)}
        </span>
        <a
          href={article.source_url}
          target="_blank"
          rel="noopener noreferrer"
          className="ml-auto text-[10px] text-sky-500 hover:text-sky-300 transition-colors"
        >
          Read →
        </a>
      </div>

      {/* Affected preferred tickers (highlighted, separate from related securities) */}
      {article.affected_preferred_tickers.length > 0 && (
        <AffectedTickerChips tickers={article.affected_preferred_tickers} />
      )}

      {/* Related securities ticker chips */}
      <TickerChips securities={article.related_securities} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Skeleton loader
// ---------------------------------------------------------------------------

function ArticleSkeleton({ showImpactPlaceholder = false }: { showImpactPlaceholder?: boolean }) {
  return (
    <div className="px-4 py-2.5 animate-pulse border-b border-slate-700/50 last:border-0">
      <div className="h-3.5 bg-slate-700 rounded w-4/5 mb-1.5" />
      <div className="flex items-center gap-2 mb-1">
        {showImpactPlaceholder && (
          <div className="h-4 w-20 bg-red-950/40 rounded border border-red-900/30" />
        )}
        <div className="h-2.5 bg-slate-700/60 rounded w-24" />
        <div className="h-2.5 bg-slate-700/60 rounded w-16" />
      </div>
      <div className="flex gap-1.5">
        <div className="h-4 w-12 bg-slate-700/40 rounded" />
        <div className="h-4 w-16 bg-slate-700/40 rounded" />
        <div className="h-4 w-10 bg-slate-700/40 rounded" />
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
}: {
  symbolFilter: string;
  onViewAll: () => void;
  marketMovingActive: boolean;
}) {
  const [response, setResponse] = useState<NewsPageResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  const fetchData = useCallback((sym: string) => {
    const params = new URLSearchParams({ page: "1", limit: "10" });
    if (sym.trim()) params.set("symbol", sym.trim().toUpperCase());
    setLoading(true);
    setError(false);
    apiGet<NewsPageResponse>(`/api/news/market-moving?${params}`)
      .then(setResponse)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { fetchData(symbolFilter); }, [symbolFilter, fetchData]);

  const articles = response?.data ?? [];
  const total = response?.total ?? 0;

  return (
    <div className="rounded-xl border border-red-800/40 bg-gradient-to-b from-red-950/20 to-slate-800/60 overflow-hidden">
      {/* Card header */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-red-800/30 bg-red-950/20">
        <div className="flex items-center gap-2">
          <span className="text-base">🔥</span>
          <div>
            <h2 className="text-xs font-semibold uppercase tracking-widest text-red-400">
              Market-Moving News
            </h2>
            <p className="text-[10px] text-slate-500 mt-0.5">
              High &amp; medium impact · dividend actions, downgrades, redemptions
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {total > 0 && (
            <span className="text-[10px] text-slate-500">{total.toLocaleString()} flagged</span>
          )}
          <button
            onClick={onViewAll}
            className={`text-[11px] transition-colors whitespace-nowrap font-medium ${
              marketMovingActive
                ? "text-red-400 hover:text-red-300"
                : "text-sky-400 hover:text-sky-300"
            }`}
          >
            {marketMovingActive ? "Showing All →" : "View All →"}
          </button>
        </div>
      </div>

      {/* Articles */}
      <div>
        {loading ? (
          <div>{Array.from({ length: 5 }).map((_, i) => <ArticleSkeleton key={i} showImpactPlaceholder />)}</div>
        ) : error ? (
          <div className="flex items-center justify-center h-24 text-xs text-red-400">
            Failed to load market-moving news
          </div>
        ) : articles.length === 0 ? (
          <div className="flex items-center justify-center h-24 text-xs text-slate-500">
            No market-moving articles found{symbolFilter ? ` for ${symbolFilter}` : " yet — check back after next classification run"}
          </div>
        ) : (
          <div>
            {articles.map((a) => (
              <ArticleRow
                key={a.id}
                article={a}
                section={SECTIONS[0]}
                showBadge={false}
              />
            ))}
          </div>
        )}
      </div>
    </div>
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
    <div className="rounded-xl border border-slate-700 bg-slate-800/60 overflow-hidden flex flex-col">
      {/* Card header */}
      <div className="flex items-center justify-between px-4 py-2.5 border-b border-slate-700 bg-slate-800/80">
        <div>
          <h2 className={`text-xs font-semibold uppercase tracking-widest ${section.accentColor}`}>
            {section.label}
          </h2>
          <p className="text-[10px] text-slate-500 mt-0.5">{section.subtitle}</p>
        </div>
        <div className="flex items-center gap-3">
          {total > 0 && (
            <span className="text-[10px] text-slate-500">{total.toLocaleString()} total</span>
          )}
          <button
            onClick={onViewAll}
            className="text-[11px] text-sky-400 hover:text-sky-300 transition-colors whitespace-nowrap"
          >
            View All →
          </button>
        </div>
      </div>

      {/* Articles */}
      <div className="flex-1">
        {state.loading ? (
          <div>{Array.from({ length: 5 }).map((_, i) => <ArticleSkeleton key={i} />)}</div>
        ) : state.error ? (
          <div className="flex items-center justify-center h-32 text-xs text-red-400">
            Failed to load
          </div>
        ) : articles.length === 0 ? (
          <div className="flex items-center justify-center h-32 text-xs text-slate-500">
            No articles
          </div>
        ) : (
          <div>
            {articles.map((a) => (
              <ArticleRow key={a.id} article={a} section={section} showBadge={false} />
            ))}
          </div>
        )}
      </div>
    </div>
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
    <div className="flex items-center justify-between px-4 py-3 border-t border-slate-700 bg-slate-800/40">
      <span className="text-xs text-slate-500">{from}–{to} of {total} articles</span>
      <div className="flex items-center gap-2">
        <button
          onClick={() => onPage(page - 1)}
          disabled={page <= 1}
          className="px-3 py-1 text-xs rounded bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
        >
          ← Prev
        </button>
        <span className="text-xs text-slate-400">Page {page} / {pages}</span>
        <button
          onClick={() => onPage(page + 1)}
          disabled={page >= pages}
          className="px-3 py-1 text-xs rounded bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-30 disabled:cursor-not-allowed transition-colors"
        >
          Next →
        </button>
      </div>
    </div>
  );
}

function FullSectionView({
  section,
  symbolFilter,
  marketMoving,
  onBack,
}: {
  section: SectionDef;
  symbolFilter: string;
  marketMoving: boolean;
  onBack: () => void;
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
    apiGet<NewsPageResponse>(`/api/news?${params}`)
      .then(setResponse)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [section.slug]);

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
    <div className="rounded-xl border border-slate-700 bg-slate-800/60 overflow-hidden">
      {/* Header */}
      <div className="flex items-center gap-3 px-4 py-3 border-b border-slate-700 bg-slate-800/80">
        <button
          onClick={onBack}
          className="text-xs text-slate-400 hover:text-slate-200 transition-colors"
        >
          ← Back
        </button>
        <div className="flex-1">
          <h2 className={`text-xs font-semibold uppercase tracking-widest ${marketMoving ? "text-red-400" : section.accentColor}`}>
            {headerTitle}
          </h2>
          <p className="text-[10px] text-slate-500">
            {marketMoving ? "High & medium impact articles only" : section.subtitle}
          </p>
        </div>
        {response && (
          <span className="text-[10px] text-slate-500">
            {response.total.toLocaleString()} articles
          </span>
        )}
      </div>

      {/* Content */}
      <div className="min-h-[400px]">
        {loading ? (
          <div>{Array.from({ length: 10 }).map((_, i) => <ArticleSkeleton key={i} showImpactPlaceholder={marketMoving} />)}</div>
        ) : error ? (
          <div className="flex items-center justify-center h-48 text-sm text-red-400">
            Failed to load news. Please try again.
          </div>
        ) : articles.length === 0 ? (
          <div className="flex items-center justify-center h-48 text-sm text-slate-500">
            {marketMoving
              ? "No market-moving articles found. Run classification to flag articles."
              : "No articles found."}
          </div>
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
    </div>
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
}: {
  symbolFilter: string;
  marketMoving: boolean;
  onSelectSection: (idx: number) => void;
  onViewAllMarketMoving: () => void;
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
      const res = await apiGet<NewsPageResponse>(`/api/news?${params}`);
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
  }, []);

  useEffect(() => {
    SECTIONS.forEach((_, idx) => fetchSection(idx, symbolFilter, marketMoving));
  }, [symbolFilter, marketMoving, fetchSection]);

  return (
    <div className="space-y-6">
      {/* Row 1: SeekingAlpha + Press Releases */}
      <section>
        <h2 className="text-xs font-semibold uppercase tracking-widest text-slate-500 mb-3">
          Publisher Sections
        </h2>
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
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
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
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
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          <SectionCard
            section={SECTIONS[0]}
            state={states[0]}
            onViewAll={() => onSelectSection(0)}
          />
          <MarketMovingCard
            symbolFilter={symbolFilter}
            onViewAll={onViewAllMarketMoving}
            marketMovingActive={marketMoving}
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
    <main className="px-4 py-6 max-w-[1400px] mx-auto space-y-4">
      {/* ── Page header ── */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">
            {activeSection !== null
              ? (marketMoving
                ? `${SECTIONS[activeSection].label} · 🔥 Market-Moving`
                : SECTIONS[activeSection].label)
              : "News"}
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Financial news for preferred stock parent companies · updated every 5 min
          </p>
        </div>

        {/* Controls: Market-Moving toggle + symbol filter */}
        <div className="flex items-center gap-2">
          {/* Market-Moving toggle */}
          <button
            onClick={toggleMarketMoving}
            title={marketMoving ? "Show all news" : "Show only market-moving news"}
            className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs rounded-lg border font-medium transition-all ${
              marketMoving
                ? "bg-red-900/50 border-red-700/60 text-red-300 shadow-sm shadow-red-900/30"
                : "bg-slate-800 border-slate-600 text-slate-400 hover:border-slate-400 hover:text-slate-200"
            }`}
          >
            <span className={`text-sm leading-none ${marketMoving ? "animate-pulse" : ""}`}>🔥</span>
            <span>Market-Moving</span>
            {marketMoving && (
              <span className="ml-0.5 w-1.5 h-1.5 rounded-full bg-red-400" />
            )}
          </button>

          {/* Symbol filter */}
          <div className="relative">
            <input
              type="text"
              value={symbolFilter}
              onChange={(e) => setSymbolFilter(e.target.value.toUpperCase())}
              placeholder="Filter by symbol…"
              className="w-44 bg-slate-800 border border-slate-600 rounded px-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-sky-500 transition-colors uppercase"
            />
            {symbolFilter && (
              <button
                onClick={() => setSymbolFilter("")}
                className="absolute right-2 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300 text-xs"
                aria-label="Clear symbol filter"
              >
                ✕
              </button>
            )}
          </div>
        </div>
      </div>

      {/* ── Quick-jump section tabs ── */}
      <div className="flex flex-wrap gap-2">
        {SECTIONS.map((s, idx) => (
          <button
            key={idx}
            onClick={() => setActiveSection(activeSection === idx ? null : idx)}
            className={`px-3 py-1 text-xs rounded-full border transition-colors ${
              activeSection === idx
                ? "bg-sky-600 border-sky-500 text-white"
                : "bg-slate-800 border-slate-600 text-slate-400 hover:border-slate-400 hover:text-slate-200"
            }`}
          >
            {s.label}
          </button>
        ))}
        {activeSection !== null && (
          <button
            onClick={() => setActiveSection(null)}
            className="px-3 py-1 text-xs rounded-full border border-slate-700 bg-slate-800 text-slate-500 hover:text-slate-300 transition-colors"
          >
            ← Overview
          </button>
        )}
      </div>

      {/* ── Active filter pill ── */}
      {marketMoving && (
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-[10px] px-2 py-1 rounded-full bg-red-950/50 border border-red-800/40 text-red-300">
            🔥 Showing only market-moving (high &amp; medium impact) articles
            <button
              onClick={toggleMarketMoving}
              className="ml-1 text-red-500 hover:text-red-300 transition-colors leading-none"
              aria-label="Clear market-moving filter"
            >
              ✕
            </button>
          </span>
        </div>
      )}

      {/* ── Content ── */}
      {activeSection !== null ? (
        <FullSectionView
          section={SECTIONS[activeSection]}
          symbolFilter={appliedSymbol}
          marketMoving={marketMoving}
          onBack={() => setActiveSection(null)}
        />
      ) : (
        <OverviewGrid
          symbolFilter={appliedSymbol}
          marketMoving={marketMoving}
          onSelectSection={setActiveSection}
          onViewAllMarketMoving={handleViewAllMarketMoving}
        />
      )}
    </main>
  );
}

export default function NewsPage() {
  return (
    <Suspense fallback={<main className="px-4 py-6 max-w-[1400px] mx-auto text-sm text-slate-500">Loading news…</main>}>
      <NewsPageContent />
    </Suspense>
  );
}
