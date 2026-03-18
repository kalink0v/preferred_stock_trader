"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import {
  PageShell,
  PageHeader,
  Card,
  Input,
  Select,
  Button,
  Badge,
  EmptyState,
} from "@/components/ui";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";
import SecFilingsTable, { SecFilingListItem } from "@/components/SecFilingsTable";

type FilingItem = SecFilingListItem & {
  cik: string | null;
};

type FilingsResponse = {
  query_symbol: string | null;
  resolved_symbol: string;
  company_name: string | null;
  cik: string | null;
  filings: FilingItem[];
};

type ImpactFeedResponse = {
  total: number;
  limit: number;
  offset: number;
  filings: SecFilingListItem[];
};

const FORM_TYPES = ["", "8-K", "10-K", "10-Q", "S-3", "424B5", "DEF 14A"];

function SecFilingsPageContent() {
  const searchParams = useSearchParams();
  const { data: session } = useSession();
  const accessToken = session?.accessToken;
  const initialSymbol = (searchParams.get("symbol") ?? "").toUpperCase();
  const initialType = (searchParams.get("type") ?? "").toUpperCase();

  const [symbolInput, setSymbolInput] = useState(initialSymbol);
  const [typeFilter, setTypeFilter] = useState(initialType);
  const [appliedSymbol, setAppliedSymbol] = useState(initialSymbol);
  const [appliedType, setAppliedType] = useState(initialType);
  const [response, setResponse] = useState<FilingsResponse | null>(null);
  const [loading, setLoading] = useState(Boolean(initialSymbol));
  const [error, setError] = useState<string | null>(null);
  const [impactFeed, setImpactFeed] = useState<ImpactFeedResponse | null>(null);
  const [impactFeedLoading, setImpactFeedLoading] = useState(true);
  const [impactFeedError, setImpactFeedError] = useState<string | null>(null);

  useEffect(() => {
    const nextSymbol = (searchParams.get("symbol") ?? "").toUpperCase();
    const nextType = (searchParams.get("type") ?? "").toUpperCase();
    setSymbolInput(nextSymbol);
    setTypeFilter(nextType);
    setAppliedSymbol(nextSymbol);
    setAppliedType(nextType);
  }, [searchParams]);

  useEffect(() => {
    setImpactFeedLoading(true);
    setImpactFeedError(null);

    apiGet<ImpactFeedResponse>("/api/sec-filings/impact-feed?limit=50", {
      headers: buildAuthHeaders(accessToken),
    })
      .then(setImpactFeed)
      .catch((e: Error) => setImpactFeedError(e.message))
      .finally(() => setImpactFeedLoading(false));
  }, [accessToken]);

  useEffect(() => {
    if (!appliedSymbol) {
      setLoading(false);
      setResponse(null);
      setError(null);
      return;
    }

    const params = new URLSearchParams({
      symbol: appliedSymbol,
      limit: "30",
    });
    if (appliedType) params.set("type", appliedType);

    setLoading(true);
    setError(null);
    apiGet<FilingsResponse>(`/api/edgar/filings?${params.toString()}`, { headers: buildAuthHeaders(accessToken) })
      .then(setResponse)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [appliedSymbol, appliedType, accessToken]);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAppliedSymbol(symbolInput.trim().toUpperCase());
    setAppliedType(typeFilter.trim().toUpperCase());
  }

  const highCount = response?.filings.filter((f) => f.impact_level === "high").length ?? 0;
  const mediumCount = response?.filings.filter((f) => f.impact_level === "medium").length ?? 0;

  return (
    <PageShell variant="detail">
      <PageHeader
        title="SEC Filings"
        subtitle="Search recent issuer filings and open the full document on the SEC website."
      />

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,13fr)_minmax(380px,7fr)] xl:items-start">
        <Card className="px-6 py-5">
          <div className="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-sm font-semibold text-[var(--ds-text-secondary)]">
                Latest High &amp; Medium Impact Filings
              </h2>
              <p className="mt-0.5 text-xs text-[var(--ds-text-muted)]">
                Global feed of the newest classified SEC filings already stored in the database.
              </p>
            </div>
            {impactFeed && impactFeed.total > 0 && (
              <Badge variant="status" className="w-fit text-[10px] uppercase tracking-wide">
                {impactFeed.total} flagged filings
              </Badge>
            )}
          </div>

          {impactFeedLoading && (
            <div className="animate-pulse space-y-3">
              {Array.from({ length: 6 }).map((_, idx) => (
                <div
                  key={idx}
                  className="h-12 rounded bg-[var(--ds-bg-card-elevated)]"
                />
              ))}
            </div>
          )}

          {!impactFeedLoading && impactFeedError && (
            <div className="rounded-lg border border-[var(--ds-status-error)] bg-[var(--ds-bg-card-elevated)] px-4 py-4">
              <p className="text-sm text-[var(--ds-status-error)]">
                Failed to load impact feed: {impactFeedError}
              </p>
            </div>
          )}

          {!impactFeedLoading && !impactFeedError && impactFeed && impactFeed.filings.length === 0 && (
            <EmptyState
              heading="No high-impact filings found"
              message="New medium and high impact SEC filings will appear here once classifications are available."
              className="border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)]"
            />
          )}

          {!impactFeedLoading && !impactFeedError && impactFeed && impactFeed.filings.length > 0 && (
            <SecFilingsTable
              filings={impactFeed.filings}
              mode="impact-feed"
              emptyMessage="No high-impact filings found"
            />
          )}
        </Card>

        <div className="space-y-5 xl:space-y-6">
          <form onSubmit={onSubmit}>
            <Card className="p-5">
              <div className="mb-3">
                <h3 className="text-sm font-semibold text-[var(--ds-text-secondary)]">
                  Search Company Filings
                </h3>
                <p className="mt-0.5 text-xs text-[var(--ds-text-muted)]">
                  Look up a specific issuer by ticker and optional filing type.
                </p>
              </div>
              <div className="grid grid-cols-1 gap-3.5">
                <label className="flex flex-col gap-1">
                  <span className="text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">
                    Symbol
                  </span>
                  <Input
                    type="text"
                    value={symbolInput}
                    onChange={(e) => setSymbolInput(e.target.value.toUpperCase())}
                    placeholder="ABR or ABRpD"
                    className="uppercase"
                  />
                </label>

                <label className="flex flex-col gap-1">
                  <span className="text-xs font-medium uppercase tracking-wide text-[var(--ds-text-muted)]">
                    Filing Type
                  </span>
                  <Select
                    value={typeFilter}
                    onChange={(e) => setTypeFilter(e.target.value.toUpperCase())}
                  >
                    {FORM_TYPES.map((formType) => (
                      <option key={formType || "all"} value={formType}>
                        {formType || "All filings"}
                      </option>
                    ))}
                  </Select>
                </label>

                <div className="flex justify-start pt-1">
                  <Button type="submit" variant="primary">
                    Search
                  </Button>
                </div>
              </div>
            </Card>
          </form>

          {!appliedSymbol && (
            <Card className="px-6 py-5 text-sm text-[var(--ds-text-muted)] xl:min-h-[160px]">
              <h2 className="text-sm font-semibold text-[var(--ds-text-secondary)]">
                Recent Filings
              </h2>
              <p className="mt-2">Enter a ticker to load recent issuer filings.</p>
            </Card>
          )}

          {loading && (
            <Card className="px-6 py-5 xl:min-h-[220px]">
              <h2 className="mb-4 text-sm font-semibold text-[var(--ds-text-secondary)]">
                Recent Filings
              </h2>
              <div className="animate-pulse space-y-3">
                {Array.from({ length: 6 }).map((_, idx) => (
                  <div
                    key={idx}
                    className="h-12 rounded bg-[var(--ds-bg-card-elevated)]"
                  />
                ))}
              </div>
            </Card>
          )}

          {!loading && error && (
            <Card className="border-[var(--ds-status-error)] bg-red-950/30 px-6 py-5 xl:min-h-[160px]">
              <h2 className="mb-4 text-sm font-semibold text-[var(--ds-text-secondary)]">
                Recent Filings
              </h2>
              <p className="text-sm text-[var(--ds-status-error)]">
                Failed to load filings: {error}
              </p>
            </Card>
          )}

          {!loading && !error && response && (
            <Card className="px-6 py-5">
              <div className="mb-4 flex flex-col gap-1">
                <div>
                  <h2 className="text-sm font-semibold text-[var(--ds-text-secondary)]">
                    Recent Filings
                    {response.resolved_symbol && (
                      <span className="ml-2 text-xs font-normal text-[var(--ds-text-muted)]">
                        ({response.resolved_symbol})
                      </span>
                    )}
                  </h2>
                  <p className="mt-0.5 text-xs text-[var(--ds-text-muted)]">
                    {response.cik ? `CIK ${response.cik}` : "CIK unavailable"}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  {highCount > 0 && (
                    <Badge variant="loss" className="text-[10px] uppercase tracking-wide">
                      {highCount} High Impact
                    </Badge>
                  )}
                  {mediumCount > 0 && (
                    <Badge
                      variant="neutral"
                      className="!bg-[var(--ds-bg-card-elevated)] !text-[var(--ds-status-warning)] !border-[var(--ds-status-warning)] text-[10px] uppercase tracking-wide"
                    >
                      {mediumCount} Medium Impact
                    </Badge>
                  )}
                  {appliedType && (
                    <Badge variant="status" className="text-[10px] uppercase tracking-wide">
                      {appliedType}
                    </Badge>
                  )}
                </div>
              </div>

              {response.filings.length === 0 ? (
                <p className="text-sm text-[var(--ds-text-muted)]">
                  No filings found for the current search.
                </p>
              ) : (
                <SecFilingsTable filings={response.filings} />
              )}
            </Card>
          )}
        </div>
      </div>
    </PageShell>
  );
}

export default function SecFilingsPage() {
  const { isPro } = useSubscription();

  if (!isPro) {
    return (
      <PageShell variant="detail">
        <PaywallOverlay reason="free-tier" featureName="SEC Filings" />
      </PageShell>
    );
  }

  return (
    <Suspense
      fallback={
        <PageShell variant="detail">
          <p className="text-sm text-[var(--ds-text-muted)]">Loading SEC filings…</p>
        </PageShell>
      }
    >
      <SecFilingsPageContent />
    </Suspense>
  );
}
