"use client";

import { FormEvent, Suspense, useEffect, useMemo, useState } from "react";
import { useSearchParams } from "next/navigation";
import { apiGet } from "@/lib/apiClient";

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
  const badgeClass = isHigh
    ? "bg-red-900/60 border border-red-600 text-red-300"
    : "bg-amber-900/60 border border-amber-600 text-amber-300";

  const icon = isHigh ? "🔴" : "🟡";
  const label = toDisplayCategory(filing.impact_category);

  return (
    <span className="relative inline-block">
      <button
        onClick={() => setShowTooltip((v) => !v)}
        onBlur={() => setShowTooltip(false)}
        className={`inline-flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide cursor-pointer ${badgeClass}`}
      >
        <span>{icon}</span>
        {label}
      </button>
      {showTooltip && (
        <div className="absolute left-0 top-full z-50 mt-1 w-72 rounded-lg border border-slate-600 bg-slate-900 p-3 shadow-xl text-xs">
          {filing.impact_reason && (
            <p className="mb-2 text-slate-200 leading-relaxed">{filing.impact_reason}</p>
          )}
          {filing.expected_price_move && filing.expected_price_move !== "unknown" && (
            <p className="mb-2 text-slate-400">
              Expected move:{" "}
              <span className="font-semibold text-slate-200">{filing.expected_price_move}</span>
            </p>
          )}
          {filing.matched_8k_items && filing.matched_8k_items.length > 0 && (
            <p className="mb-2 text-slate-400">
              8-K items:{" "}
              <span className="font-mono text-slate-300">
                {filing.matched_8k_items.map((i) => `Item ${i}`).join(", ")}
              </span>
            </p>
          )}
          {filing.affected_preferred_tickers && filing.affected_preferred_tickers.length > 0 && (
            <div className="flex flex-wrap gap-1 mt-1">
              {filing.affected_preferred_tickers.map((ticker) => (
                <a
                  key={ticker}
                  href={`/security/${ticker}`}
                  className="rounded border border-sky-700 bg-sky-900/30 px-1.5 py-0.5 text-sky-300 hover:text-sky-200 font-mono text-[10px]"
                >
                  {ticker}
                </a>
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
    apiGet<FilingsResponse>(`/api/edgar/filings?${params.toString()}`)
      .then(setResponse)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [appliedSymbol, appliedType]);

  const heading = useMemo(() => {
    if (response?.company_name) return response.company_name;
    if (appliedSymbol) return appliedSymbol;
    return "SEC Filings";
  }, [response?.company_name, appliedSymbol]);

  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAppliedSymbol(symbolInput.trim().toUpperCase());
    setAppliedType(typeFilter.trim().toUpperCase());
  }

  const highCount = response?.filings.filter((f) => f.impact_level === "high").length ?? 0;
  const mediumCount = response?.filings.filter((f) => f.impact_level === "medium").length ?? 0;

  return (
    <main className="mx-auto max-w-7xl px-4 py-6">
      <div className="mb-6 flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">{heading}</h1>
          <p className="mt-1 text-sm text-slate-500">
            Search recent issuer filings and open the full document on the SEC website.
          </p>
        </div>
      </div>

      <form
        onSubmit={onSubmit}
        className="mb-6 rounded-xl border border-slate-700 bg-slate-900 px-4 py-4"
      >
        <div className="grid grid-cols-1 gap-4 md:grid-cols-[minmax(0,1fr)_180px_auto]">
          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Symbol
            </span>
            <input
              type="text"
              value={symbolInput}
              onChange={(e) => setSymbolInput(e.target.value.toUpperCase())}
              placeholder="ABR or ABRpD"
              className="rounded-md border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 focus:border-sky-500 focus:outline-none uppercase"
            />
          </label>

          <label className="flex flex-col gap-1">
            <span className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Filing Type
            </span>
            <select
              value={typeFilter}
              onChange={(e) => setTypeFilter(e.target.value.toUpperCase())}
              className="rounded-md border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100 focus:border-sky-500 focus:outline-none"
            >
              {FORM_TYPES.map((formType) => (
                <option key={formType || "all"} value={formType}>
                  {formType || "All filings"}
                </option>
              ))}
            </select>
          </label>

          <div className="flex items-end">
            <button
              type="submit"
              className="rounded-md bg-sky-600 px-4 py-2 text-sm font-medium text-white hover:bg-sky-500"
            >
              Search
            </button>
          </div>
        </div>
      </form>

      {!appliedSymbol && (
        <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5 text-sm text-slate-500">
          Enter a ticker to load recent issuer filings.
        </div>
      )}

      {loading && (
        <div className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5">
          <div className="animate-pulse space-y-3">
            {Array.from({ length: 6 }).map((_, idx) => (
              <div key={idx} className="h-12 rounded bg-slate-800" />
            ))}
          </div>
        </div>
      )}

      {!loading && error && (
        <div className="rounded-xl border border-red-700 bg-red-950/30 px-6 py-5">
          <p className="text-sm text-red-300">Failed to load filings: {error}</p>
        </div>
      )}

      {!loading && !error && response && (
        <section className="rounded-xl border border-slate-700 bg-slate-900 px-6 py-5">
          <div className="mb-4 flex flex-col gap-1 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <h2 className="text-sm font-semibold text-slate-300">
                Recent Filings
                {response.resolved_symbol && (
                  <span className="ml-2 text-xs font-normal text-slate-500">
                    ({response.resolved_symbol})
                  </span>
                )}
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                {response.cik ? `CIK ${response.cik}` : "CIK unavailable"}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {highCount > 0 && (
                <span className="rounded border border-red-600 bg-red-900/30 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-red-300">
                  {highCount} High Impact
                </span>
              )}
              {mediumCount > 0 && (
                <span className="rounded border border-amber-600 bg-amber-900/30 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-amber-300">
                  {mediumCount} Medium Impact
                </span>
              )}
              {appliedType && (
                <span className="rounded border border-blue-700 bg-blue-900/30 px-2 py-1 text-[10px] font-semibold uppercase tracking-wide text-blue-300">
                  {appliedType}
                </span>
              )}
            </div>
          </div>

          {response.filings.length === 0 ? (
            <p className="text-sm text-slate-500">No filings found for the current search.</p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-slate-700 text-xs text-slate-500">
                    <th className="pb-2 pr-4 text-left font-medium">Type</th>
                    <th className="pb-2 pr-4 text-left font-medium">Filed</th>
                    <th className="pb-2 pr-4 text-left font-medium">Description / Impact</th>
                    <th className="pb-2 text-right font-medium">Link</th>
                  </tr>
                </thead>
                <tbody>
                  {response.filings.map((filing, idx) => (
                    <tr
                      key={filingKey(filing, idx)}
                      className="border-b border-slate-800 last:border-0 hover:bg-slate-800/40"
                    >
                      <td className="py-3 pr-4 font-mono text-blue-300">
                        {filing.filing_type ?? "—"}
                      </td>
                      <td className="py-3 pr-4 text-slate-300">{fmtDate(filing.filed_at)}</td>
                      <td className="py-3 pr-4">
                        <div className="flex flex-col gap-1">
                          <span className="text-slate-100">
                            {filing.description ?? "SEC filing"}
                          </span>
                          <ImpactBadge filing={filing} />
                        </div>
                      </td>
                      <td className="py-3 text-right">
                        {filing.edgar_url ? (
                          <a
                            href={filing.edgar_url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="text-sky-400 hover:text-sky-300"
                          >
                            Open SEC →
                          </a>
                        ) : (
                          <span className="text-slate-600">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}
    </main>
  );
}

export default function SecFilingsPage() {
  return (
    <Suspense fallback={<main className="mx-auto max-w-7xl px-4 py-6 text-sm text-slate-500">Loading SEC filings…</main>}>
      <SecFilingsPageContent />
    </Suspense>
  );
}
