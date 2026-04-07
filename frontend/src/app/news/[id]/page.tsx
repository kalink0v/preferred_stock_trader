import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type RelatedSecurity = {
  symbol: string;
  company_name: string;
  security_type: string | null;
  fi_type: string | null;
};

type NewsDetail = {
  id: number;
  headline: string;
  summary: string | null;
  source_name: string | null;
  source_url: string;
  published_at: string | null;
  tagged_symbols: string[];
  publisher_section: string | null;
  related_securities: RelatedSecurity[];
  impact_level: string | null;
  impact_category: string | null;
  impact_reason: string | null;
  affected_preferred_tickers: string[];
  expected_price_move: string | null;
  ai_summary: string | null;
  trader_action: string | null;
  common_price_impact: string | null;
  preferred_price_impact: string | null;
  article_content: string | null;
  classified_by: string | null;
};

// ---------------------------------------------------------------------------
// Data fetching
// ---------------------------------------------------------------------------

async function fetchNewsDetail(id: string): Promise<NewsDetail | null> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  const res = await fetch(`${baseUrl}/api/news/${id}`, {
    next: { revalidate: 300 },
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Failed to fetch news article: ${res.status}`);
  return res.json() as Promise<NewsDetail>;
}

// ---------------------------------------------------------------------------
// Metadata
// ---------------------------------------------------------------------------

export async function generateMetadata({
  params,
}: {
  params: Promise<{ id: string }>;
}): Promise<Metadata> {
  const { id } = await params;
  const article = await fetchNewsDetail(id);
  if (!article) {
    return { title: "Article Not Found — Preferred Stock Trader" };
  }

  const description =
    article.ai_summary ??
    article.summary ??
    `${article.impact_category ?? "Market news"} — impact: ${article.impact_level ?? "unknown"}`;

  return {
    title: `${article.headline} — Preferred Stock Trader`,
    description,
    openGraph: {
      title: article.headline,
      description,
      type: "article",
    },
  };
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatDate(iso: string | null): string {
  if (!iso) return "";
  try {
    return new Date(iso).toLocaleDateString("en-US", {
      year: "numeric",
      month: "long",
      day: "numeric",
    });
  } catch {
    return iso;
  }
}

function impactBadgeStyle(level: string | null): string {
  if (level === "high") return "bg-[var(--ds-status-error)] text-white";
  if (level === "medium") return "bg-[var(--ds-status-warning)] text-[var(--ds-text-primary)]";
  return "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)]";
}

function traderActionStyle(action: string | null): {
  bg: string;
  label: string;
} {
  switch (action?.toLowerCase()) {
    case "sell":
      return { bg: "bg-[var(--ds-status-error)] text-white", label: "SELL" };
    case "buy":
      return { bg: "bg-[var(--ds-status-success)] text-white", label: "BUY" };
    case "watch":
      return {
        bg: "bg-[var(--ds-status-info)] text-white",
        label: "WATCH",
      };
    case "hold":
    default:
      return {
        bg: "bg-[var(--ds-status-warning)] text-[var(--ds-text-primary)]",
        label: action ? action.toUpperCase() : "HOLD",
      };
  }
}

function formatCategory(cat: string | null): string {
  if (!cat) return "";
  return cat.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function classificationMethodLabel(classifiedBy: string | null): {
  label: string;
  title: string;
} {
  if (!classifiedBy) return { label: "Rule-Based", title: "Classified by deterministic rule" };
  const lower = classifiedBy.toLowerCase();
  if (lower.includes("llm") || lower.includes("openai") || lower.includes("groq") || lower.includes("deepseek") || lower.includes("together")) {
    return { label: "AI Analysis", title: `Classified using AI model (${classifiedBy})` };
  }
  return { label: "Rule-Based", title: `Classified by deterministic rule (${classifiedBy})` };
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default async function NewsDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const article = await fetchNewsDetail(id);
  if (!article) notFound();

  const actionStyle = traderActionStyle(article.trader_action);
  const methodLabel = classificationMethodLabel(article.classified_by);
  const tickers =
    article.affected_preferred_tickers.length > 0
      ? article.affected_preferred_tickers
      : article.related_securities.map((s) => s.symbol).slice(0, 8);

  return (
    <main className="min-h-screen bg-[var(--ds-bg-page)]">
      <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">

        {/* Back nav */}
        <div className="mb-6">
          <Link
            href="/news"
            className="text-sm text-[var(--ds-text-accent)] hover:underline"
          >
            ← News feed
          </Link>
        </div>

        {/* Meta row: impact badge + category + date + classification method */}
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {article.impact_level && (
            <span
              className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide ${impactBadgeStyle(article.impact_level)}`}
            >
              {article.impact_level}
            </span>
          )}
          {article.impact_category && (
            <span className="text-sm text-[var(--ds-text-secondary)]">
              {formatCategory(article.impact_category)}
            </span>
          )}
          {article.published_at && (
            <>
              <span className="text-[var(--ds-text-muted)]">·</span>
              <span className="text-sm text-[var(--ds-text-muted)]">
                {formatDate(article.published_at)}
              </span>
            </>
          )}
          {article.source_name && (
            <>
              <span className="text-[var(--ds-text-muted)]">·</span>
              <span className="text-sm text-[var(--ds-text-muted)]">
                {article.source_name}
              </span>
            </>
          )}
          {article.classified_by && (
            <>
              <span className="text-[var(--ds-text-muted)]">·</span>
              <span
                title={methodLabel.title}
                className="inline-flex items-center gap-1 rounded-full border border-[var(--ds-border-default)] px-2 py-0.5 text-xs text-[var(--ds-text-muted)]"
              >
                {methodLabel.label === "AI Analysis" ? (
                  <svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M12 2a10 10 0 1 0 10 10"/><path d="M12 8v4l3 3"/><path d="M16 2v4"/><path d="M20 2h-4"/></svg>
                ) : (
                  <svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/></svg>
                )}
                {methodLabel.label}
              </span>
            </>
          )}
        </div>

        {/* Headline */}
        <h1 className="mb-6 text-[var(--ds-type-h1-size)] font-bold leading-[var(--ds-type-h1-line-height)] tracking-[var(--ds-type-h1-letter-spacing)] text-[var(--ds-text-primary)]">
          {article.headline}
        </h1>

        {/* AI Summary card */}
        {article.ai_summary ? (
          <div className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-5">
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-accent)]">
              AI Analysis
            </p>
            <p className="text-base leading-relaxed text-[var(--ds-text-primary)]">
              {article.ai_summary}
            </p>
            {(article.common_price_impact || article.preferred_price_impact) && (
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {article.common_price_impact && (
                  <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3">
                    <p className="mb-1 text-xs font-medium text-[var(--ds-text-muted)]">
                      Common stock impact
                    </p>
                    <p className="text-sm text-[var(--ds-text-secondary)]">
                      {article.common_price_impact}
                    </p>
                  </div>
                )}
                {article.preferred_price_impact && (
                  <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3">
                    <p className="mb-1 text-xs font-medium text-[var(--ds-text-muted)]">
                      Preferred / baby bond impact
                    </p>
                    <p className="text-sm text-[var(--ds-text-secondary)]">
                      {article.preferred_price_impact}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        ) : article.impact_reason ? (
          <div className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-5">
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-accent)]">
              Impact Summary
            </p>
            <p className="text-base leading-relaxed text-[var(--ds-text-primary)]">
              {article.impact_reason}
            </p>
          </div>
        ) : null}

        {/* Trader action chip */}
        {article.trader_action && (
          <div className="mb-6 flex items-center gap-3">
            <span className="text-sm font-medium text-[var(--ds-text-secondary)]">
              Suggested action:
            </span>
            <span
              className={`inline-flex items-center rounded-full px-3 py-1 text-sm font-bold tracking-wide ${actionStyle.bg}`}
            >
              {actionStyle.label}
            </span>
            {article.expected_price_move && (
              <span className="text-sm text-[var(--ds-text-muted)]">
                Expected move: {article.expected_price_move}
              </span>
            )}
          </div>
        )}

        {/* Affected preferred tickers */}
        {tickers.length > 0 && (
          <div className="mb-6">
            <p className="mb-2 text-sm font-medium text-[var(--ds-text-secondary)]">
              Affected securities
            </p>
            <div className="flex flex-wrap gap-2">
              {tickers.map((ticker) => (
                <Link
                  key={ticker}
                  href={`/security/${ticker}`}
                  className="inline-flex items-center rounded-md border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-3 py-1 text-sm font-medium text-[var(--ds-text-accent)] hover:border-[var(--ds-border-strong)] hover:bg-[var(--ds-bg-card-elevated)] transition-colors"
                >
                  {ticker}
                </Link>
              ))}
            </div>
          </div>
        )}

        {/* Article Content — collapsible, shown for press releases where content was fetched */}
        {article.article_content && (
          <details className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]">
            <summary className="cursor-pointer select-none px-5 py-3 text-sm font-medium text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]">
              Press Release Content
            </summary>
            <div className="border-t border-[var(--ds-border-muted)] px-5 py-4">
              <p className="whitespace-pre-wrap break-words text-sm leading-relaxed text-[var(--ds-text-secondary)]">
                {article.article_content.slice(0, 3000)}
                {article.article_content.length > 3000 && (
                  <span className="text-[var(--ds-text-muted)]">
                    {" "}… (truncated — read full article via link below)
                  </span>
                )}
              </p>
            </div>
          </details>
        )}

        {/* Original article link */}
        <div className="mb-8">
          <a
            href={article.source_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--ds-border-strong)] bg-[var(--ds-bg-card)] px-4 py-2 text-sm font-medium text-[var(--ds-text-primary)] hover:bg-[var(--ds-bg-card-elevated)] transition-colors"
          >
            Read original article
            <svg
              xmlns="http://www.w3.org/2000/svg"
              width="14"
              height="14"
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth="2"
              strokeLinecap="round"
              strokeLinejoin="round"
              aria-hidden="true"
            >
              <path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6" />
              <polyline points="15 3 21 3 21 9" />
              <line x1="10" y1="14" x2="21" y2="3" />
            </svg>
          </a>
        </div>

        {/* Sign-up CTA */}
        <div className="mb-8 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] p-5">
          <p className="mb-1 text-sm font-semibold text-[var(--ds-text-primary)]">
            Get real-time alerts for high-impact news
          </p>
          <p className="mb-4 text-sm text-[var(--ds-text-muted)]">
            Preferred Stock Trader monitors SEC filings, dividend actions, and
            credit events across 500+ preferred stocks and baby bonds. Get
            email alerts the moment something like this is classified.
          </p>
          <div className="flex flex-wrap gap-3">
            <a
              href="/register"
              className="inline-flex items-center rounded-lg bg-[var(--ds-text-accent)] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 transition-opacity"
            >
              Create free account
            </a>
            <a
              href="/pricing"
              className="inline-flex items-center rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] px-4 py-2 text-sm font-medium text-[var(--ds-text-secondary)] hover:bg-[var(--ds-bg-card-elevated)] transition-colors"
            >
              See Pro features
            </a>
          </div>
        </div>

        {/* Divider */}
        <hr className="mb-4 border-[var(--ds-border-muted)]" />

        {/* Disclaimer */}
        <p className="text-xs text-[var(--ds-text-muted)]">
          AI-generated analysis is for informational purposes only and does not
          constitute financial advice. Always do your own research before making
          investment decisions.
        </p>
      </div>
    </main>
  );
}
