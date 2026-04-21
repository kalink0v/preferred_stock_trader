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

type KeyDate = {
  label: string;
  date: string;
  time: string | null;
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
  listing_status: string | null;
  key_dates: KeyDate[] | null;
  tender_details: Record<string, string> | null;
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

// Split the compact listing_status token ("listed:NYSE:SCHW-J", "unlisted",
// "delisting_intent", etc.) into a structured descriptor for the UI.
type ListingDescriptor = {
  state: "listed" | "unlisted" | "delisting_intent" | "unknown";
  exchange: string | null;
  ticker: string | null;
  label: string;
  description: string;
};

function parseListingStatus(token: string | null): ListingDescriptor | null {
  if (!token) return null;
  const trimmed = token.trim();
  if (!trimmed) return null;
  const lower = trimmed.toLowerCase();
  if (lower === "unlisted") {
    return {
      state: "unlisted",
      exchange: null,
      ticker: null,
      label: "Unlisted — OTC trading only",
      description:
        "Issuer does not intend to apply for listing on any securities exchange. Expect wide spreads and limited liquidity.",
    };
  }
  if (lower === "delisting_intent") {
    return {
      state: "delisting_intent",
      exchange: null,
      ticker: null,
      label: "Delisting intended",
      description:
        "Issuer or exchange intends to delist this security. Liquidity will deteriorate significantly after the last trading day.",
    };
  }
  if (lower === "unknown") {
    return {
      state: "unknown",
      exchange: null,
      ticker: null,
      label: "Listing status unknown",
      description: "Filing did not clearly disclose the listing status.",
    };
  }
  if (lower.startsWith("listed")) {
    const parts = trimmed.split(":").map((p) => p.trim()).filter(Boolean);
    const exchange = parts[1] ?? null;
    const ticker = parts[2] ?? null;
    const suffix = ticker ? ` under ${ticker}` : "";
    const onLabel = exchange ? ` on ${exchange}` : "";
    return {
      state: "listed",
      exchange,
      ticker,
      label: `Listed${onLabel}${suffix}`,
      description: exchange
        ? `Exchange-listed, liquid market via ${exchange}.`
        : "Exchange-listed, liquid secondary market.",
    };
  }
  return {
    state: "unknown",
    exchange: null,
    ticker: null,
    label: trimmed,
    description: "",
  };
}

function tenderDetailLabel(key: string): string {
  switch (key) {
    case "tender_price_per_share":
      return "Tender price";
    case "early_tender_premium":
      return "Early tender premium";
    case "pro_ration":
      return "Pro-ration";
    case "min_condition":
      return "Minimum condition";
    case "post_tender_listing":
      return "Post-tender listing";
    default:
      return key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
  }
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
  const listing = parseListingStatus(filing.listing_status);
  const keyDates = filing.key_dates ?? [];
  const tenderEntries = filing.tender_details
    ? Object.entries(filing.tender_details).filter(([, v]) => Boolean(v))
    : [];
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

        {/* Listing Status card */}
        {listing && (
          <div
            className={`mb-6 rounded-xl border p-5 ${
              listing.state === "unlisted" || listing.state === "delisting_intent"
                ? "border-[var(--ds-status-error)] bg-[var(--ds-status-error-bg,rgba(220,38,38,0.08))]"
                : listing.state === "listed"
                  ? "border-[var(--ds-status-success)] bg-[var(--ds-status-success-bg,rgba(16,185,129,0.08))]"
                  : "border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]"
            }`}
          >
            <div className="mb-2 flex items-center gap-2">
              <p
                className={`text-xs font-semibold uppercase tracking-wider ${
                  listing.state === "unlisted" || listing.state === "delisting_intent"
                    ? "text-[var(--ds-status-error)]"
                    : listing.state === "listed"
                      ? "text-[var(--ds-status-success)]"
                      : "text-[var(--ds-text-accent)]"
                }`}
              >
                Listing Status
              </p>
              {(listing.state === "unlisted" || listing.state === "delisting_intent") && (
                <span className="rounded-full bg-[var(--ds-status-error)] px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider text-white">
                  Warning
                </span>
              )}
            </div>
            <p className="text-base font-semibold text-[var(--ds-text-primary)]">
              {listing.label}
            </p>
            {listing.description && (
              <p className="mt-1 text-sm text-[var(--ds-text-secondary)]">
                {listing.description}
              </p>
            )}
          </div>
        )}

        {/* Key Dates card */}
        {keyDates.length > 0 && (
          <div className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-5">
            <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-accent)]">
              Key Dates
            </p>
            <ul className="divide-y divide-[var(--ds-border-default)]">
              {keyDates.map((kd, i) => (
                <li
                  key={`${kd.label}-${kd.date}-${i}`}
                  className="flex flex-wrap items-baseline justify-between gap-2 py-2 first:pt-0 last:pb-0"
                >
                  <span className="text-sm font-medium text-[var(--ds-text-primary)]">
                    {kd.label}
                  </span>
                  <span className="text-sm text-[var(--ds-text-secondary)]">
                    <span className="font-mono">{kd.date}</span>
                    {kd.time && (
                      <span className="ml-2 text-[var(--ds-text-muted)]">
                        {kd.time}
                      </span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Tender Offer Details card */}
        {tenderEntries.length > 0 && (
          <div className="mb-6 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-5">
            <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-[var(--ds-text-accent)]">
              Tender Offer Terms
            </p>
            <dl className="grid gap-3 sm:grid-cols-2">
              {tenderEntries.map(([key, value]) => (
                <div
                  key={key}
                  className="rounded-lg bg-[var(--ds-bg-card-elevated)] p-3"
                >
                  <dt className="mb-1 text-xs font-medium text-[var(--ds-text-muted)]">
                    {tenderDetailLabel(key)}
                  </dt>
                  <dd className="text-sm text-[var(--ds-text-primary)]">
                    {value}
                  </dd>
                </div>
              ))}
            </dl>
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

        {/* View on SEC EDGAR */}
        <div className="mb-8">
          <a
            href={filing.filing_url}
            target="_blank"
            rel="noopener noreferrer"
            className="inline-flex items-center gap-1.5 rounded-lg bg-[var(--ds-text-accent)] px-4 py-2 text-sm font-semibold text-white hover:opacity-90 transition-opacity"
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
