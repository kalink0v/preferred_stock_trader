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

type SecFilingDetail = {
  id: number;
  filing_url: string;
  symbol: string;
  form_type: string | null;
  filing_date: string | null;
  impact_level: string | null;
  impact_category: string | null;
  impact_reason: string | null;
  affected_preferred_tickers: string[];
  expected_price_move: string | null;
  matched_8k_items: string[];
  classified_by: string | null;
  ai_summary: string | null;
  trader_action: string | null;
  common_price_impact: string | null;
  preferred_price_impact: string | null;
  filing_excerpt: string | null;
  related_securities: RelatedSecurity[];
};

// ---------------------------------------------------------------------------
// Data fetching
// ---------------------------------------------------------------------------

async function fetchSecFiling(id: string): Promise<SecFilingDetail | null> {
  const baseUrl = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
  const res = await fetch(`${baseUrl}/api/sec-filings/${id}`, {
    next: { revalidate: 300 },
  });
  if (res.status === 404) return null;
  if (!res.ok) throw new Error(`Failed to fetch SEC filing: ${res.status}`);
  return res.json() as Promise<SecFilingDetail>;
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
  const filing = await fetchSecFiling(id);
  if (!filing) {
    return { title: "Filing Not Found — Preferred Stock Trader" };
  }

  const formLabel = filing.form_type ?? "SEC Filing";
  const category = formatCategory(filing.impact_category);
  const title = `${formLabel}${category ? `: ${category}` : ""} — ${filing.symbol} — Preferred Stock Trader`;
  const description =
    filing.ai_summary ??
    filing.impact_reason ??
    `${formLabel} filed by ${filing.symbol}${filing.filing_date ? ` on ${filing.filing_date}` : ""}`;

  return {
    title,
    description,
    openGraph: {
      title,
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

function formatCategory(cat: string | null): string {
  if (!cat) return "";
  return cat.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function impactBadgeStyle(level: string | null): string {
  if (level === "high") return "bg-[var(--ds-status-error)] text-white";
  if (level === "medium") return "bg-[var(--ds-status-warning)] text-[var(--ds-text-primary)]";
  return "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)]";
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
      return { bg: "bg-[var(--ds-status-info)] text-white", label: "WATCH" };
    case "hold":
    default:
      return {
        bg: "bg-[var(--ds-status-warning)] text-[var(--ds-text-primary)]",
        label: action ? action.toUpperCase() : "HOLD",
      };
  }
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export default async function SecFilingDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const filing = await fetchSecFiling(id);
  if (!filing) notFound();

  const actionStyle = traderActionStyle(filing.trader_action);
  const methodLabel = classificationMethodLabel(filing.classified_by);
  const tickers =
    filing.affected_preferred_tickers.length > 0
      ? filing.affected_preferred_tickers
      : filing.related_securities.map((s) => s.symbol).slice(0, 8);

  const formLabel = filing.form_type ?? "SEC Filing";
  const categoryLabel = formatCategory(filing.impact_category);
  const headline = categoryLabel
    ? `${formLabel}: ${categoryLabel}`
    : formLabel;

  return (
    <main className="min-h-screen bg-[var(--ds-bg-page)]">
      <div className="mx-auto max-w-3xl px-4 py-8 sm:px-6">

        {/* Back nav */}
        <div className="mb-6">
          <Link
            href="/sec-filings"
            className="text-sm text-[var(--ds-text-accent)] hover:underline"
          >
            ← SEC filings feed
          </Link>
        </div>

        {/* Meta row: impact badge + form type + date + company symbol + classification method */}
        <div className="mb-3 flex flex-wrap items-center gap-2">
          {filing.impact_level && (
            <span
              className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold uppercase tracking-wide ${impactBadgeStyle(filing.impact_level)}`}
            >
              {filing.impact_level}
            </span>
          )}
          <span className="rounded bg-[var(--ds-bg-card-elevated)] px-2 py-0.5 text-xs font-mono font-semibold text-[var(--ds-text-secondary)]">
            {formLabel}
          </span>
          <span className="text-sm font-semibold text-[var(--ds-text-primary)]">
            {filing.symbol}
          </span>
          {filing.filing_date && (
            <>
              <span className="text-[var(--ds-text-muted)]">·</span>
              <span className="text-sm text-[var(--ds-text-muted)]">
                {formatDate(filing.filing_date)}
              </span>
            </>
          )}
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
        </div>

        {/* Headline */}
        <h1 className="mb-6 text-[var(--ds-type-h1-size)] font-bold leading-[var(--ds-type-h1-line-height)] tracking-[var(--ds-type-h1-letter-spacing)] text-[var(--ds-text-primary)]">
          {headline}
        </h1>

        {/* AI Summary card */}
        {filing.ai_summary && (
          <div className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-5">
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-accent)]">
              AI Analysis
            </p>
            <p className="text-base leading-relaxed text-[var(--ds-text-primary)]">
              {filing.ai_summary}
            </p>
            {(filing.common_price_impact || filing.preferred_price_impact) && (
              <div className="mt-4 grid gap-3 sm:grid-cols-2">
                {filing.common_price_impact && (
                  <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3">
                    <p className="mb-1 text-xs font-medium text-[var(--ds-text-muted)]">
                      Common stock impact
                    </p>
                    <p className="text-sm text-[var(--ds-text-secondary)]">
                      {filing.common_price_impact}
                    </p>
                  </div>
                )}
                {filing.preferred_price_impact && (
                  <div className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3">
                    <p className="mb-1 text-xs font-medium text-[var(--ds-text-muted)]">
                      Preferred / baby bond impact
                    </p>
                    <p className="text-sm text-[var(--ds-text-secondary)]">
                      {filing.preferred_price_impact}
                    </p>
                  </div>
                )}
              </div>
            )}
          </div>
        )}

        {/* Impact reason (if no ai_summary) */}
        {!filing.ai_summary && filing.impact_reason && (
          <div className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-5">
            <p className="mb-1 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-accent)]">
              Impact Summary
            </p>
            <p className="text-base leading-relaxed text-[var(--ds-text-primary)]">
              {filing.impact_reason}
            </p>
          </div>
        )}

        {/* Trader action chip */}
        {filing.trader_action && (
          <div className="mb-6 flex items-center gap-3">
            <span className="text-sm font-medium text-[var(--ds-text-secondary)]">
              Suggested action:
            </span>
            <span
              className={`inline-flex items-center rounded-full px-3 py-1 text-sm font-bold tracking-wide ${actionStyle.bg}`}
            >
              {actionStyle.label}
            </span>
            {filing.expected_price_move && (
              <span className="text-sm text-[var(--ds-text-muted)]">
                Expected move: {filing.expected_price_move}
              </span>
            )}
          </div>
        )}

        {/* Matched 8-K items */}
        {filing.matched_8k_items.length > 0 && (
          <div className="mb-6">
            <p className="mb-2 text-sm font-medium text-[var(--ds-text-secondary)]">
              8-K items
            </p>
            <div className="flex flex-wrap gap-2">
              {filing.matched_8k_items.map((item) => (
                <span
                  key={item}
                  className="rounded bg-[var(--ds-bg-card-elevated)] px-2 py-0.5 text-xs font-mono text-[var(--ds-text-secondary)]"
                >
                  Item {item}
                </span>
              ))}
            </div>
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

        {/* Filing Excerpt — collapsible, only shown when we have cached content */}
        {filing.filing_excerpt && (
          <details className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]">
            <summary className="cursor-pointer select-none px-5 py-3 text-sm font-medium text-[var(--ds-text-secondary)] hover:text-[var(--ds-text-primary)]">
              Filing Excerpt
            </summary>
            <div className="border-t border-[var(--ds-border-muted)] px-5 py-4">
              <pre className="overflow-x-auto whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-[var(--ds-text-secondary)]">
                {filing.filing_excerpt}
              </pre>
            </div>
          </details>
        )}

        {/* View on SEC EDGAR */}
        <div className="mb-8">
          <a
            href={filing.filing_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--ds-border-strong)] bg-[var(--ds-bg-card)] px-4 py-2 text-sm font-medium text-[var(--ds-text-primary)] hover:bg-[var(--ds-bg-card-elevated)] transition-colors"
          >
            View on SEC EDGAR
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
            Get real-time SEC filing alerts
          </p>
          <p className="mb-4 text-sm text-[var(--ds-text-muted)]">
            Preferred Stock Trader classifies SEC filings across 500+ preferred
            stocks and baby bonds and sends email alerts for high-impact events
            — dividend suspensions, redemption notices, credit events, and more.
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
