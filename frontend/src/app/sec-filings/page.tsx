"use client";

import { FormEvent, Suspense, useEffect, useState } from "react";
import Link from "next/link";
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
  Table,
} from "@/components/ui";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";

type FilingItem = {
  symbol: string;
  cik: string | null;
  filing_type: string | null;
  filed_at: string | null;
  accepted_at: string | null;
  description: string | null;
  edgar_url: string | null;
  impact_level: string | null;
  impact_category: string | null;
  impact_reason: string | null;
  affected_preferred_tickers: string[] | null;
  expected_price_move: string | null;
  matched_8k_items: string[] | null;
  classified_by: string | null;
};

type FilingsResponse = {
  query_symbol: string | null;
  resolved_symbol: string;
  company_name: string | null;
  cik: string | null;
  filings: FilingItem[];
};

const FORM_TYPES = ["", "8-K", "10-K", "10-Q", "S-3", "424B5", "DEF 14A"];

function fmtDate(s: string | null | undefined): string {
  if (!s) return "—";
  return new Date(`${s}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "2-digit",
    year: "numeric",
  });
}

function filingKey(filing: FilingItem, idx: number): string {
  return [
    filing.edgar_url ?? "no-url",
    filing.accepted_at ?? filing.filed_at ?? "no-date",
    filing.filing_type ?? "filing",
    String(idx),
  ].join("|");
}

function toDisplayCategory(raw: string | null): string {
  if (!raw) return "";
  return raw
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

type ImpactBadgeProps = {
  filing: FilingItem;
};

function ImpactBadge({ filing }: ImpactBadgeProps) {
  const [showTooltip, setShowTooltip] = useState(false);

  if (!filing.impact_level || filing.impact_level === "low") return null;

  const isHigh = filing.impact_level === "high";
  const label = toDisplayCategory(filing.impact_category);

  return (
    <span className="relative inline-block">
      <button
        type="button"
        onClick={() => setShowTooltip((v) => !v)}
        onBlur={() => setShowTooltip(false)}
        className="cursor-pointer"
      >
        <Badge
          variant={isHigh ? "loss" : "neutral"}
          className={
            isHigh
              ? "inline-flex items-center gap-1 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide"
              : "inline-flex items-center gap-1 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide !bg-[var(--ds-bg-card-elevated)] !text-[var(--ds-status-warning)] !border-[var(--ds-status-warning)]"
          }
        >
          <span>{isHigh ? "🔴" : "🟡"}</span>
          {label}
        </Badge>
      </button>
      {showTooltip && (
        <div className="absolute left-0 top-full z-50 mt-1 w-64 max-w-[calc(100vw-2rem)] rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-3 shadow-xl text-xs">
          {filing.impact_reason && (
            <p className="mb-2 text-[var(--ds-text-secondary)] leading-relaxed">
              {filing.impact_reason}
            </p>
          )}
          {filing.expected_price_move && filing.expected_price_move !== "unknown" && (
            <p className="mb-2 text-[var(--ds-text-muted)]">
              Expected move:{" "}
              <span className="font-semibold text-[var(--ds-text-primary)]">
                {filing.expected_price_move}
              </span>
            </p>
          )}
          {filing.matched_8k_items && filing.matched_8k_items.length > 0 && (
            <p className="mb-2 text-[var(--ds-text-muted)]">
              8-K items:{" "}
              <span className="font-mono text-[var(--ds-text-secondary)]">
                {filing.matched_8k_items.map((i) => `Item ${i}`).join(", ")}
              </span>
            </p>
          )}
          {filing.affected_preferred_tickers && filing.affected_preferred_tickers.length > 0 && (
            <div className="mt-1 flex flex-wrap gap-1">
              {filing.affected_preferred_tickers.map((ticker) => (
                <Link key={ticker} href={`/security/${ticker}`} className="text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300">
                  <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                    {ticker}
                  </Badge>
                </Link>
              ))}
            </div>
          )}
        </div>
      )}
    </span>
  );
}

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

  useEffect(() => {
    const nextSymbol = (searchParams.get("symbol") ?? "").toUpperCase();
    const nextType = (searchParams.get("type") ?? "").toUpperCase();
    setSymbolInput(nextSymbol);
    setTypeFilter(nextType);
    setAppliedSymbol(nextSymbol);
    setAppliedType(nextType);
  }, [searchParams]);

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

      <form onSubmit={onSubmit} className="mb-6">
        <Card className="p-4">
          <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_180px_auto]">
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

            <div className="flex items-end">
              <Button type="submit" variant="primary">
                Search
              </Button>
            </div>
          </div>
        </Card>
      </form>

      {!appliedSymbol && (
        <Card className="px-6 py-5 text-sm text-[var(--ds-text-muted)]">
          Enter a ticker to load recent issuer filings.
        </Card>
      )}

      {loading && (
        <Card className="px-6 py-5">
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
        <Card className="border-[var(--ds-status-error)] bg-red-950/30 px-6 py-5">
          <p className="text-sm text-[var(--ds-status-error)]">
            Failed to load filings: {error}
          </p>
        </Card>
      )}

      {!loading && !error && response && (
        <Card className="px-6 py-5">
          <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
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
            <div className="overflow-x-auto">
            <Table density="default" hoverable>
              <Table.Table>
                <Table.Head>
                  <tr>
                    <Table.HeaderCell>Type</Table.HeaderCell>
                    <Table.HeaderCell>Filed</Table.HeaderCell>
                    <Table.HeaderCell>Description / Impact</Table.HeaderCell>
                    <Table.HeaderCell className="text-right">Link</Table.HeaderCell>
                  </tr>
                </Table.Head>
                <Table.Body>
                  {response.filings.map((filing, idx) => (
                    <Table.Row key={filingKey(filing, idx)}>
                      <Table.Cell className="font-mono text-[var(--ds-text-accent)]">
                        {filing.filing_type ? (
                          <Badge variant="status" className="text-[10px]">
                            {filing.filing_type}
                          </Badge>
                        ) : (
                          "—"
                        )}
                      </Table.Cell>
                      <Table.Cell className="text-[var(--ds-text-secondary)]">
                        {fmtDate(filing.filed_at)}
                      </Table.Cell>
                      <Table.Cell>
                        <div className="flex flex-col gap-1">
                          <span className="text-[var(--ds-text-primary)]">
                            {filing.description ?? "SEC filing"}
                          </span>
                          <ImpactBadge filing={filing} />
                        </div>
                      </Table.Cell>
                      <Table.Cell className="text-right">
                        {filing.edgar_url ? (
                          <a
                            href={filing.edgar_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="ds-link-external text-[var(--ds-text-accent)] hover:opacity-90"
                          >
                            Open SEC →
                          </a>
                        ) : (
                          <span className="text-[var(--ds-text-muted)]">—</span>
                        )}
                      </Table.Cell>
                    </Table.Row>
                  ))}
                </Table.Body>
              </Table.Table>
            </Table>
            </div>
          )}
        </Card>
      )}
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
