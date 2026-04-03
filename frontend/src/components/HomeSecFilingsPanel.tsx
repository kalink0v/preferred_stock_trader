"use client";

import Link from "next/link";
import {
  filingKey,
  formatSecFilingDate,
  getSecFilingDateValue,
  SecFilingImpactBadge,
  secHref,
} from "@/components/SecFilingsTable";
import { useSecImpactFeed } from "@/hooks/useSecImpactFeed";
import { Badge, Card, EmptyState, SectionHeading } from "@/components/ui";

function HomeSecFilingsSkeleton() {
  return (
    <div className="space-y-3 animate-pulse">
      {Array.from({ length: 4 }).map((_, idx) => (
        <div
          key={idx}
          className="rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60 px-4 py-3"
        >
          <div className="mb-2 h-3 w-32 rounded bg-[var(--ds-bg-card-elevated)]" />
          <div className="mb-1.5 h-4 w-4/5 rounded bg-[var(--ds-bg-card-elevated)]" />
          <div className="h-3 w-3/5 rounded bg-[var(--ds-bg-card-elevated)]/70" />
        </div>
      ))}
    </div>
  );
}

export default function HomeSecFilingsPanel({
  accessToken,
}: {
  accessToken?: string | null;
}) {
  const { data, loading, error } = useSecImpactFeed({
    accessToken,
    enabled: Boolean(accessToken),
    limit: 6,
  });

  return (
    <Card className="flex h-full flex-col px-6 py-5" variant="default">
      <SectionHeading
        heading="SEC Filings"
        subtitle="Latest high and medium impact filings"
        className="mb-4"
        action={(
          <Link
            href="/sec-filings"
            className="whitespace-nowrap text-xs text-[var(--ds-text-accent)] hover:underline"
          >
            View All →
          </Link>
        )}
      />

      {loading && <HomeSecFilingsSkeleton />}

      {!loading && error && (
        <p className="text-sm text-[var(--ds-status-error)]">Failed to load filings: {error}</p>
      )}

      {!loading && !error && data && data.filings.length === 0 && (
        <EmptyState
          heading="No flagged filings"
          message="New medium and high impact SEC filings will appear here once classifications are available."
          className="border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]"
        />
      )}

      {!loading && !error && data && data.filings.length > 0 && (
        <div className="flex-1 space-y-3">
          {data.filings.map((filing, idx) => (
            <div
              key={filingKey(filing, idx)}
              className="rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)]/60 px-4 py-3"
            >
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-[var(--ds-text-muted)]">
                  {formatSecFilingDate(getSecFilingDateValue(filing))}
                </span>
                <Link
                  href={`/sec-filings?symbol=${encodeURIComponent(filing.symbol)}`}
                  className="inline-flex"
                >
                  <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px] font-mono">
                    {filing.symbol}
                  </Badge>
                </Link>
                {filing.filing_type && (
                  <Badge variant="status" className="px-1.5 py-0.5 text-[10px]">
                    {filing.filing_type}
                  </Badge>
                )}
                <div className="ml-auto">
                  <SecFilingImpactBadge filing={filing} />
                </div>
              </div>

              <p className="mt-2 text-sm font-medium leading-snug text-[var(--ds-text-primary)] line-clamp-2">
                {filing.title ?? filing.description ?? "SEC filing"}
              </p>

              {(filing.summary ?? filing.impact_reason) && (
                <p className="mt-1 text-xs leading-relaxed text-[var(--ds-text-secondary)] line-clamp-2">
                  {filing.summary ?? filing.impact_reason}
                </p>
              )}

              <div className="mt-2 flex flex-wrap items-center gap-2">
                {filing.affected_preferred_tickers?.slice(0, 2).map((ticker) => (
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
                {secHref(filing) && (
                  filing.classification_id ? (
                    <Link
                      href={`/sec/${filing.classification_id}`}
                      className="ml-auto text-xs text-[var(--ds-text-accent)] hover:underline"
                    >
                      View →
                    </Link>
                  ) : (
                    <a
                      href={filing.edgar_url!}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="ml-auto text-xs text-[var(--ds-text-accent)] hover:underline"
                    >
                      Open SEC →
                    </a>
                  )
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </Card>
  );
}
