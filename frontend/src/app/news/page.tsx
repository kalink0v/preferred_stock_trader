"use client";

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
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
  accentColor: string;  // Tailwind text colour for the header accent
  badgeClass: string;   // inline badge on each article card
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

function ArticleRow({
  article,
  section,
  showBadge,
}: {
  article: NewsItem;
  section: SectionDef;
  showBadge: boolean;
}) {
  return (
    <div className="px-4 py-2.5 hover:bg-slate-700/20 transition-colors border-b border-slate-700/50 last:border-0">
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
      <div className="flex flex-wrap items-center gap-x-2 gap-y-0.5 mt-1">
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

      {/* Ticker chips */}
      <TickerChips securities={article.related_securities} />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Skeleton loader
// ---------------------------------------------------------------------------

function ArticleSkeleton() {
  return (
    <div className="px-4 py-2.5 animate-pulse border-b border-slate-700/50 last:border-0">
      <div className="h-3.5 bg-slate-700 rounded w-4/5 mb-1.5" />
      <div className="h-2.5 bg-slate-700/60 rounded w-full mb-1" />
      <div className="h-2.5 bg-slate-700/60 rounded w-3/4 mb-1.5" />
      <div className="flex gap-1.5">
        <div className="h-4 w-12 bg-slate-700/40 rounded" />
        <div className="h-4 w-16 bg-slate-700/40 rounded" />
        <div className="h-4 w-10 bg-slate-700/40 rounded" />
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
  onBack,
}: {
  section: SectionDef;
  symbolFilter: string;
  onBack: () => void;
}) {
  const [page, setPage] = useState(1);
  const [response, setResponse] = useState<NewsPageResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);

  const fetch = useCallback((p: number, sym: string) => {
    const params = new URLSearchParams({ page: String(p), limit: "20" });
    if (section.slug) params.set("section", section.slug);
    if (sym.trim()) params.set("symbol", sym.trim().toUpperCase());
    setLoading(true);
    setError(false);
    apiGet<NewsPageResponse>(`/api/news?${params}`)
      .then(setResponse)
      .catch(() => setError(true))
      .finally(() => setLoading(false));
  }, [section.slug]);

  useEffect(() => { fetch(page, symbolFilter); }, [page, symbolFilter, fetch]);

  function handlePage(p: number) {
    setPage(p);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  const articles = response?.data ?? [];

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
          <h2 className={`text-xs font-semibold uppercase tracking-widest ${section.accentColor}`}>
            {section.label}
          </h2>
          <p className="text-[10px] text-slate-500">{section.subtitle}</p>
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
          <div>{Array.from({ length: 10 }).map((_, i) => <ArticleSkeleton key={i} />)}</div>
        ) : error ? (
          <div className="flex items-center justify-center h-48 text-sm text-red-400">
            Failed to load news. Please try again.
          </div>
        ) : articles.length === 0 ? (
          <div className="flex items-center justify-center h-48 text-sm text-slate-500">
            No articles found.
          </div>
        ) : (
          <div>
            {articles.map((a) => (
              <ArticleRow key={a.id} article={a} section={section} showBadge={section.slug === null} />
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
  onSelectSection,
}: {
  symbolFilter: string;
  onSelectSection: (idx: number) => void;
}) {
  const [states, setStates] = useState<SectionState[]>(
    SECTIONS.map(() => ({ response: null, loading: true, error: false })),
  );

  const fetchSection = useCallback(async (idx: number, sym: string) => {
    const section = SECTIONS[idx];
    const params = new URLSearchParams({ page: "1", limit: String(ARTICLES_PER_SECTION) });
    if (section.slug) params.set("section", section.slug);
    if (sym.trim()) params.set("symbol", sym.trim().toUpperCase());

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
    SECTIONS.forEach((_, idx) => fetchSection(idx, symbolFilter));
  }, [symbolFilter, fetchSection]);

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

      {/* Row 3: All News (full width) */}
      <section>
        <SectionCard
          section={SECTIONS[0]}
          state={states[0]}
          onViewAll={() => onSelectSection(0)}
        />
      </section>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------

function NewsPageContent() {
  const searchParams = useSearchParams();
  const initialSymbol = (searchParams.get("symbol") ?? "").toUpperCase();
  // null = overview, number = full section view index
  const [activeSection, setActiveSection] = useState<number | null>(null);
  const [symbolFilter, setSymbolFilter] = useState(initialSymbol);
  const [appliedSymbol, setAppliedSymbol] = useState(initialSymbol);

  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const nextSymbol = (searchParams.get("symbol") ?? "").toUpperCase();
    setSymbolFilter(nextSymbol);
    setAppliedSymbol(nextSymbol);
  }, [searchParams]);

  useEffect(() => {
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      setAppliedSymbol(symbolFilter);
    }, 350);
    return () => {
      if (debounceRef.current) clearTimeout(debounceRef.current);
    };
  }, [symbolFilter]);

  return (
    <main className="px-4 py-6 max-w-[1400px] mx-auto space-y-4">
      {/* ── Page header ── */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold text-slate-100">
            {activeSection !== null ? SECTIONS[activeSection].label : "News"}
          </h1>
          <p className="text-xs text-slate-500 mt-0.5">
            Financial news for preferred stock parent companies · updated every 5 min
          </p>
        </div>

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

      {/* ── Content ── */}
      {activeSection !== null ? (
        <FullSectionView
          section={SECTIONS[activeSection]}
          symbolFilter={appliedSymbol}
          onBack={() => setActiveSection(null)}
        />
      ) : (
        <OverviewGrid
          symbolFilter={appliedSymbol}
          onSelectSection={setActiveSection}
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
