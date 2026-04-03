"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { Badge, Table } from "@/components/ui";

export type SecFilingListItem = {
  symbol: string;
  company_name?: string | null;
  filing_type?: string | null;
  filed_at?: string | null;
  filing_date?: string | null;
  accepted_at?: string | null;
  description?: string | null;
  title?: string | null;
  summary?: string | null;
  edgar_url?: string | null;
  classification_id?: number | null;
  impact?: string | null;
  impact_level?: string | null;
  impact_category?: string | null;
  impact_reason?: string | null;
  affected_preferred_tickers?: string[] | null;
  expected_price_move?: string | null;
  matched_8k_items?: string[] | null;
  classified_by?: string | null;
};

type SecFilingsTableProps = {
  filings: SecFilingListItem[];
  mode?: "search" | "impact-feed";
  emptyMessage?: string;
};

export function secHref(filing: SecFilingListItem): string | null {
  if (filing.classification_id) return `/sec/${filing.classification_id}`;
  return filing.edgar_url ?? null;
}

export function formatSecFilingDate(value: string | null | undefined): string {
  if (!value) return "—";
  const normalized = value.includes("T") ? value : `${value}T12:00:00`;
  return new Date(normalized).toLocaleDateString("en-US", {
    month: "short",
    day: "2-digit",
    year: "numeric",
  });
}

export function formatSecFilingCategory(value: string | null | undefined): string {
  if (!value) return "";
  return value
    .replace(/_/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function getSecFilingImpactLevel(filing: SecFilingListItem): string | null {
  return (filing.impact_level ?? filing.impact ?? null)?.toLowerCase() ?? null;
}

export function getSecFilingDateValue(filing: SecFilingListItem): string | null {
  return filing.filing_date ?? filing.filed_at ?? null;
}

export function filingKey(filing: SecFilingListItem, idx: number): string {
  return [
    filing.edgar_url ?? "no-url",
    filing.accepted_at ?? getSecFilingDateValue(filing) ?? "no-date",
    filing.filing_type ?? "filing",
    String(idx),
  ].join("|");
}

function filingTitle(filing: SecFilingListItem): string {
  return filing.title ?? filing.description ?? "SEC filing";
}

function filingSummary(filing: SecFilingListItem): string | null {
  return filing.summary ?? filing.impact_reason ?? null;
}

export function SecFilingImpactBadge({
  filing,
}: {
  filing: SecFilingListItem;
}) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const impactLevel = getSecFilingImpactLevel(filing);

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

  if (!impactLevel || impactLevel === "low") return null;

  const isHigh = impactLevel === "high";
  const label = formatSecFilingCategory(filing.impact_category) || (isHigh ? "High" : "Medium");
  const affectedTickers = filing.affected_preferred_tickers ?? [];
  const matchedItems = filing.matched_8k_items ?? [];

  return (
    <div className="relative inline-block" ref={ref}>
      <button
        type="button"
        onClick={() => setOpen((value) => !value)}
        className="cursor-pointer"
        title="Open impact details"
      >
        <Badge
          variant={isHigh ? "loss" : "neutral"}
          className={
            isHigh
              ? "inline-flex items-center gap-1.5 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide"
              : "inline-flex items-center gap-1.5 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide !bg-[var(--ds-bg-card-elevated)] !text-[var(--ds-status-warning)] !border-[var(--ds-status-warning)]"
          }
        >
          {isHigh ? "High" : "Medium"}
          <span className="opacity-70">·</span>
          <span>{label}</span>
        </Badge>
      </button>

      {open && (
        <div className="absolute left-0 top-full z-50 mt-1 w-72 max-w-[calc(100vw-2rem)] rounded-lg border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] p-3 text-xs shadow-xl">
          <div className="flex items-center gap-1.5">
            <span
              className={`h-2 w-2 rounded-full ${
                isHigh ? "bg-[var(--ds-status-error)]" : "bg-[var(--ds-status-warning)]"
              }`}
            />
            <span
              className={`font-semibold ${
                isHigh ? "text-[var(--ds-status-error)]" : "text-[var(--ds-status-warning)]"
              }`}
            >
              {isHigh ? "High Impact" : "Medium Impact"}
              {filing.impact_category && ` · ${formatSecFilingCategory(filing.impact_category)}`}
            </span>
          </div>

          {filing.impact_reason && (
            <p className="mt-2 leading-relaxed text-[var(--ds-text-secondary)]">
              {filing.impact_reason}
            </p>
          )}

          {filing.expected_price_move && filing.expected_price_move !== "unknown" && (
            <p className="mt-2 text-[var(--ds-text-muted)]">
              Expected move:{" "}
              <span className="font-semibold text-[var(--ds-text-primary)]">
                {filing.expected_price_move}
              </span>
            </p>
          )}

          {matchedItems.length > 0 && (
            <p className="mt-2 text-[var(--ds-text-muted)]">
              8-K items:{" "}
              <span className="font-mono text-[var(--ds-text-secondary)]">
                {matchedItems.map((item) => `Item ${item}`).join(", ")}
              </span>
            </p>
          )}

          {affectedTickers.length > 0 && (
            <div className="mt-2">
              <p className="mb-1 text-[var(--ds-text-muted)]">Affected tickers:</p>
              <div className="flex flex-wrap gap-1">
                {affectedTickers.map((ticker) => (
                  <Link
                    key={ticker}
                    href={`/security/${ticker}`}
                    onClick={() => setOpen(false)}
                    className="text-[var(--ds-text-accent)] hover:underline"
                  >
                    <Badge variant="ticker" className="px-1.5 py-0.5 text-[10px]">
                      {ticker}
                    </Badge>
                  </Link>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function SecFilingsTable({
  filings,
  mode = "search",
  emptyMessage = "No filings found.",
}: SecFilingsTableProps) {
  if (mode === "impact-feed") {
    return (
      <Table density="default" hoverable>
        <Table.Table>
          <Table.Head>
            <tr>
              <Table.HeaderCell>Date</Table.HeaderCell>
              <Table.HeaderCell>Ticker</Table.HeaderCell>
              <Table.HeaderCell>Filing Type</Table.HeaderCell>
              <Table.HeaderCell>Title / Summary</Table.HeaderCell>
              <Table.HeaderCell>Impact</Table.HeaderCell>
              <Table.HeaderCell className="text-right">Link</Table.HeaderCell>
            </tr>
          </Table.Head>
          <Table.Body>
            {filings.length === 0 ? (
              <Table.EmptyRow colSpan={6} message={emptyMessage} />
            ) : (
              filings.map((filing, idx) => (
                <Table.Row key={filingKey(filing, idx)}>
                  <Table.Cell className="whitespace-nowrap text-[var(--ds-text-secondary)]">
                    {formatSecFilingDate(getSecFilingDateValue(filing))}
                  </Table.Cell>
                  <Table.Cell className="font-mono text-[var(--ds-text-accent)]">
                    {filing.symbol}
                  </Table.Cell>
                  <Table.Cell>
                    {filing.filing_type ? (
                      <Badge variant="status" className="text-[10px]">
                        {filing.filing_type}
                      </Badge>
                    ) : (
                      "—"
                    )}
                  </Table.Cell>
                  <Table.Cell>
                    <div className="flex flex-col gap-1">
                      <span className="text-[var(--ds-text-primary)]">
                        {filingTitle(filing)}
                      </span>
                      {filingSummary(filing) && (
                        <span className="text-xs leading-relaxed text-[var(--ds-text-secondary)]">
                          {filingSummary(filing)}
                        </span>
                      )}
                    </div>
                  </Table.Cell>
                  <Table.Cell>
                    <SecFilingImpactBadge filing={filing} />
                  </Table.Cell>
                  <Table.Cell className="text-right">
                    {secHref(filing) ? (
                      filing.classification_id ? (
                        <Link
                          href={`/sec/${filing.classification_id}`}
                          className="text-[var(--ds-text-accent)] hover:opacity-90"
                        >
                          View →
                        </Link>
                      ) : (
                        <a
                          href={filing.edgar_url!}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="ds-link-external text-[var(--ds-text-accent)] hover:opacity-90"
                        >
                          Open SEC →
                        </a>
                      )
                    ) : (
                      <span className="text-[var(--ds-text-muted)]">—</span>
                    )}
                  </Table.Cell>
                </Table.Row>
              ))
            )}
          </Table.Body>
        </Table.Table>
      </Table>
    );
  }

  return (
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
          {filings.length === 0 ? (
            <Table.EmptyRow colSpan={4} message={emptyMessage} />
          ) : (
            filings.map((filing, idx) => (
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
                  {formatSecFilingDate(getSecFilingDateValue(filing))}
                </Table.Cell>
                <Table.Cell>
                  <div className="flex flex-col gap-1">
                    <span className="text-[var(--ds-text-primary)]">
                      {filingTitle(filing)}
                    </span>
                    <SecFilingImpactBadge filing={filing} />
                  </div>
                </Table.Cell>
                <Table.Cell className="text-right">
                  {secHref(filing) ? (
                    filing.classification_id ? (
                      <Link
                        href={`/sec/${filing.classification_id}`}
                        className="text-[var(--ds-text-accent)] hover:opacity-90"
                      >
                        View →
                      </Link>
                    ) : (
                      <a
                        href={filing.edgar_url!}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="ds-link-external text-[var(--ds-text-accent)] hover:opacity-90"
                      >
                        Open SEC →
                      </a>
                    )
                  ) : (
                    <span className="text-[var(--ds-text-muted)]">—</span>
                  )}
                </Table.Cell>
              </Table.Row>
            ))
          )}
        </Table.Body>
      </Table.Table>
    </Table>
  );
}
