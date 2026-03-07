"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSession } from "next-auth/react";
import RequireAuth from "@/components/RequireAuth";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";

// 14 tracked preferred-stock ETFs (DATA_DICTIONARY.md §7)
const ETF_OPTIONS: { symbol: string; name: string }[] = [
  { symbol: "PFF", name: "iShares Preferred & Income Securities ETF" },
  { symbol: "PGX", name: "Invesco Preferred ETF" },
  { symbol: "FPE", name: "First Trust Preferred Securities & Income ETF" },
  { symbol: "PGF", name: "Invesco Financial Preferred ETF" },
  { symbol: "VRP", name: "Invesco Variable Rate Preferred ETF" },
  { symbol: "PSK", name: "SPDR ICE Preferred Securities ETF" },
  { symbol: "PFXF", name: "VanEck Preferred Securities ex-Financials ETF" },
  { symbol: "PFFD", name: "Global X U.S. Preferred ETF" },
  { symbol: "EPRF", name: "Innovator Preferred Securities and Income ETF" },
  { symbol: "PFFA", name: "Virtus InfraCap U.S. Preferred Stock ETF" },
  { symbol: "PFFV", name: "iShares ESG Aware Preferred Securities ETF" },
  { symbol: "PFFR", name: "InfraCap REIT Preferred ETF" },
  { symbol: "SPFF", name: "Global X SuperDividend Preferred ETF" },
  { symbol: "PFLD", name: "AAM Low Duration Preferred & Income Securities ETF" },
];

type HoldingRow = {
  symbol: string;
  company_name: string;
  sector: string | null;
  shares: number | null;
  weight_pct: number | null;
  market_value: number | null;
  last: number | null;
  cy: number | null;
  shares_prev: number | null;
};

type HoldingsResponse = {
  etf_symbol: string;
  snapshot_date: string;
  total_holdings: number;
  data: HoldingRow[];
};

type DatesResponse = {
  etf_symbol: string;
  available_dates: string[];
};

type ChangeType = "added" | "removed" | "increased" | "decreased" | "unchanged";

type CompareRow = {
  symbol: string;
  company_name: string;
  sector: string | null;
  change: ChangeType;
  shares_a: number | null;
  shares_b: number | null;
  shares_delta: number | null;
  weight_pct_b: number | null;
};

type CompareResponse = {
  etf_symbol: string;
  date_a: string;
  date_b: string;
  added: number;
  removed: number;
  increased: number;
  decreased: number;
  unchanged: number;
  data: CompareRow[];
};

// ---- formatters ----

function formatShares(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return n.toLocaleString("en-US");
}

function formatPct(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return `${Number(n).toFixed(2)}%`;
}

function formatMarketValue(n: number | null): string {
  if (n === null || n === undefined) return "—";
  if (n >= 1e9) return `$${(n / 1e9).toFixed(1)}B`;
  if (n >= 1e6) return `$${(n / 1e6).toFixed(1)}M`;
  if (n >= 1e3) return `$${(n / 1e3).toFixed(1)}K`;
  return `$${n.toFixed(0)}`;
}

function formatPrice(n: number | null): string {
  if (n === null || n === undefined) return "—";
  return Number(n).toFixed(2);
}

type DeltaDirection = "up" | "down" | "same" | "none";

function getSharesDelta(
  shares: number | null,
  sharesPrev: number | null,
): { direction: DeltaDirection; diff: number | null } {
  if (shares === null || sharesPrev === null) return { direction: "none", diff: null };
  const diff = shares - sharesPrev;
  if (diff > 0) return { direction: "up", diff };
  if (diff < 0) return { direction: "down", diff };
  return { direction: "same", diff: 0 };
}

function formatDelta(diff: number | null): string {
  if (diff === null) return "";
  if (diff === 0) return "—";
  const abs = Math.abs(diff);
  const sign = diff > 0 ? "+" : "−";
  return `${sign}${abs.toLocaleString("en-US")}`;
}

// ---- change badge ----

const CHANGE_STYLES: Record<ChangeType, string> = {
  added: "bg-emerald-100 text-emerald-800 dark:bg-emerald-900/40 dark:text-emerald-300",
  removed: "bg-red-100 text-red-800 dark:bg-red-900/40 dark:text-red-300",
  increased: "bg-blue-100 text-blue-800 dark:bg-blue-900/40 dark:text-blue-300",
  decreased: "bg-orange-100 text-orange-800 dark:bg-orange-900/40 dark:text-orange-300",
  unchanged: "bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-400",
};

function ChangeBadge({ change }: { change: ChangeType }) {
  return (
    <span className={`rounded px-1.5 py-0.5 text-xs font-medium ${CHANGE_STYLES[change]}`}>
      {change}
    </span>
  );
}

// ---- page ----

function EtfHoldingsPageContent() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken;
  const [selectedEtf, setSelectedEtf] = useState<string>("PFF");
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [holdings, setHoldings] = useState<HoldingsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  // Compare mode state
  const [compareMode, setCompareMode] = useState<boolean>(false);
  const [compareDateA, setCompareDateA] = useState<string>("");
  const [compareDateB, setCompareDateB] = useState<string>("");
  const [compareResult, setCompareResult] = useState<CompareResponse | null>(null);
  const [compareLoading, setCompareLoading] = useState<boolean>(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  // Filter for compare table
  const [compareFilter, setCompareFilter] = useState<ChangeType | "all">("all");

  const fetchHoldings = useCallback(async (etfSymbol: string, snapshotDate?: string) => {
    if (!accessToken) return;

    setLoading(true);
    setError(null);
    try {
      const query = snapshotDate ? `?date=${encodeURIComponent(snapshotDate)}` : "";
      const res = await apiGet<HoldingsResponse>(
        `/api/etf-holdings/${encodeURIComponent(etfSymbol)}${query}`,
        { headers: buildAuthHeaders(accessToken) },
      );
      setHoldings(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load holdings");
      setHoldings(null);
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  // Load available dates whenever ETF changes
  useEffect(() => {
    let cancelled = false;

    async function loadEtfData(): Promise<void> {
      if (!accessToken) return;

      setLoading(true);
      setError(null);
      setCompareResult(null);
      try {
        const datesRes = await apiGet<DatesResponse>(
          `/api/etf-holdings/${encodeURIComponent(selectedEtf)}/dates`,
          { headers: buildAuthHeaders(accessToken) },
        );
        if (cancelled) return;

        const dates = datesRes.available_dates ?? [];
        setAvailableDates(dates);

        const nextDate = dates[0] ?? "";
        setSelectedDate(nextDate);

        // Pre-fill compare dates: most recent and second most recent
        setCompareDateA(dates[1] ?? dates[0] ?? "");
        setCompareDateB(dates[0] ?? "");

        await fetchHoldings(selectedEtf, nextDate || undefined);
      } catch (e) {
        if (cancelled) return;
        setError(e instanceof Error ? e.message : "Failed to load snapshot dates");
        setAvailableDates([]);
        setSelectedDate("");
        setHoldings(null);
        setLoading(false);
      }
    }

    void loadEtfData();

    return () => {
      cancelled = true;
    };
  }, [accessToken, selectedEtf, fetchHoldings]);

  useEffect(() => {
    if (!selectedDate) return;
    if (holdings?.snapshot_date === selectedDate && holdings?.etf_symbol === selectedEtf) return;
    void fetchHoldings(selectedEtf, selectedDate);
  }, [selectedDate, selectedEtf, holdings?.snapshot_date, holdings?.etf_symbol, fetchHoldings]);

  // Run comparison
  const runCompare = useCallback(async () => {
    if (!accessToken || !compareDateA || !compareDateB || compareDateA === compareDateB) return;
    setCompareLoading(true);
    setCompareError(null);
    try {
      const res = await apiGet<CompareResponse>(
        `/api/etf-holdings/${encodeURIComponent(selectedEtf)}/compare?date_a=${encodeURIComponent(compareDateA)}&date_b=${encodeURIComponent(compareDateB)}`,
        { headers: buildAuthHeaders(accessToken) },
      );
      setCompareResult(res);
    } catch (e) {
      setCompareError(e instanceof Error ? e.message : "Comparison failed");
      setCompareResult(null);
    } finally {
      setCompareLoading(false);
    }
  }, [accessToken, selectedEtf, compareDateA, compareDateB]);

  const totalMarketValue =
    holdings?.data?.reduce((sum, r) => sum + (r.market_value ?? 0), 0) ?? 0;

  const filteredCompareRows =
    compareResult?.data.filter((r) => compareFilter === "all" || r.change === compareFilter) ?? [];

  return (
    <main className="min-h-screen px-4 py-8 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-7xl">
        <h1 className="mb-8 text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100 sm:text-4xl">
          ETF Holdings
        </h1>

        {/* Controls */}
        <section
          className="rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-700 dark:bg-slate-800/50 sm:p-6"
          aria-label="Controls"
        >
          <div className="flex flex-wrap items-center gap-4 gap-y-3">
            {/* ETF selector */}
            <div className="flex items-center gap-2">
              <label
                htmlFor="etf-select"
                className="text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                ETF:
              </label>
              <select
                id="etf-select"
                value={selectedEtf}
                onChange={(e) => {
                  setSelectedEtf(e.target.value);
                  setCompareMode(false);
                  setCompareResult(null);
                }}
                className="min-w-[280px] rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:focus:border-blue-400 dark:focus:ring-blue-400"
                aria-label="Select ETF"
              >
                {ETF_OPTIONS.map((etf) => (
                  <option key={etf.symbol} value={etf.symbol}>
                    {etf.symbol} – {etf.name}
                  </option>
                ))}
              </select>
            </div>

            {/* Mode toggle */}
            <div className="ml-auto flex rounded-md border border-slate-300 dark:border-slate-600 overflow-hidden">
              <button
                type="button"
                onClick={() => setCompareMode(false)}
                className={`px-3 py-2 text-sm font-medium transition-colors ${
                  !compareMode
                    ? "bg-blue-600 text-white"
                    : "bg-white text-slate-700 hover:bg-slate-50 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                }`}
              >
                Holdings
              </button>
              <button
                type="button"
                onClick={() => setCompareMode(true)}
                disabled={availableDates.length < 2}
                className={`px-3 py-2 text-sm font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed ${
                  compareMode
                    ? "bg-blue-600 text-white"
                    : "bg-white text-slate-700 hover:bg-slate-50 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700"
                }`}
                title={availableDates.length < 2 ? "Need at least 2 snapshots to compare" : undefined}
              >
                Compare
              </button>
            </div>
          </div>

          {/* Holdings mode: single date picker */}
          {!compareMode && (
            <div className="mt-3 flex items-center gap-2">
              <label
                htmlFor="snapshot-date-select"
                className="text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                Date:
              </label>
              <select
                id="snapshot-date-select"
                value={selectedDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                disabled={availableDates.length === 0}
                className="min-w-[170px] rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:focus:border-blue-400 dark:focus:ring-blue-400"
                aria-label="Select snapshot date"
              >
                {availableDates.length === 0 ? (
                  <option value="">No dates</option>
                ) : (
                  availableDates.map((snapshotDate) => (
                    <option key={snapshotDate} value={snapshotDate}>
                      {snapshotDate}
                    </option>
                  ))
                )}
              </select>
            </div>
          )}

          {/* Compare mode: two date pickers + button */}
          {compareMode && (
            <div className="mt-3 flex flex-wrap items-center gap-3">
              <div className="flex items-center gap-2">
                <label
                  htmlFor="date-a-select"
                  className="text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  From:
                </label>
                <select
                  id="date-a-select"
                  value={compareDateA}
                  onChange={(e) => setCompareDateA(e.target.value)}
                  className="min-w-[170px] rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:focus:border-blue-400 dark:focus:ring-blue-400"
                >
                  {availableDates.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <span className="text-slate-500 dark:text-slate-400">→</span>
              <div className="flex items-center gap-2">
                <label
                  htmlFor="date-b-select"
                  className="text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  To:
                </label>
                <select
                  id="date-b-select"
                  value={compareDateB}
                  onChange={(e) => setCompareDateB(e.target.value)}
                  className="min-w-[170px] rounded-md border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 shadow-sm focus:border-blue-500 focus:outline-none focus:ring-1 focus:ring-blue-500 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-100 dark:focus:border-blue-400 dark:focus:ring-blue-400"
                >
                  {availableDates.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </select>
              </div>
              <button
                type="button"
                onClick={runCompare}
                disabled={!compareDateA || !compareDateB || compareDateA === compareDateB || compareLoading}
                className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus:ring-2 focus:ring-blue-500"
              >
                {compareLoading ? "Comparing…" : "Compare"}
              </button>
            </div>
          )}
        </section>

        {/* Holdings view */}
        {!compareMode && (
          <section
            className="mt-6 rounded-lg border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-800/50"
            aria-label="Holdings"
          >
            {loading && (
              <div className="p-8 text-center text-slate-500 dark:text-slate-400">
                Loading holdings…
              </div>
            )}
            {error && (
              <div className="p-6 text-red-600 dark:text-red-400">
                {error}
                <button
                  type="button"
                  onClick={() => fetchHoldings(selectedEtf)}
                  className="ml-2 underline focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  Retry
                </button>
              </div>
            )}
            {!loading && !error && holdings && (
              <>
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[800px] border-collapse text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-100/80 dark:border-slate-600 dark:bg-slate-700/50">
                        <th className="px-4 py-3 text-left font-semibold text-slate-700 dark:text-slate-300">
                          Symbol
                        </th>
                        <th className="px-4 py-3 text-left font-semibold text-slate-700 dark:text-slate-300">
                          Company
                        </th>
                        <th className="px-4 py-3 text-left font-semibold text-slate-700 dark:text-slate-300">
                          Sector
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Shares
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Weight %
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Market Value
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Last
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          CY
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {holdings.data.length === 0 ? (
                        <tr>
                          <td
                            colSpan={8}
                            className="px-4 py-8 text-center text-slate-500 dark:text-slate-400"
                          >
                            No holdings for this ETF on the snapshot date.
                          </td>
                        </tr>
                      ) : (
                        holdings.data.map((row) => (
                          <tr
                            key={row.symbol}
                            className="border-b border-slate-200 dark:border-slate-600 hover:bg-slate-100/50 dark:hover:bg-slate-700/30"
                          >
                            <td className="px-4 py-2">
                              <Link
                                href={`/security/${row.symbol}`}
                                className="font-mono font-semibold text-blue-600 hover:underline dark:text-blue-400"
                              >
                                {row.symbol}
                              </Link>
                            </td>
                            <td className="max-w-[200px] truncate px-4 py-2 text-slate-700 dark:text-slate-300">
                              {row.company_name || "—"}
                            </td>
                            <td className="px-4 py-2">
                              <span className="rounded bg-slate-200 px-1.5 py-0.5 text-xs dark:bg-slate-600">
                                {row.sector || "—"}
                              </span>
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums">
                              <span className="text-slate-700 dark:text-slate-300">
                                {formatShares(row.shares)}
                              </span>
                              {(() => {
                                const { direction, diff } = getSharesDelta(row.shares, row.shares_prev);
                                if (direction === "none" || direction === "same") return null;
                                return (
                                  <span
                                    className={`ml-1.5 text-xs font-medium ${
                                      direction === "up"
                                        ? "text-emerald-600 dark:text-emerald-400"
                                        : "text-red-600 dark:text-red-400"
                                    }`}
                                    title={`Previous: ${formatShares(row.shares_prev)}`}
                                  >
                                    {formatDelta(diff)}
                                  </span>
                                );
                              })()}
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                              {formatPct(row.weight_pct)}
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                              {formatMarketValue(row.market_value)}
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                              {formatPrice(row.last)}
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                              {formatPct(row.cy)}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
                {holdings.data.length > 0 && (
                  <div className="border-t border-slate-200 px-4 py-3 dark:border-slate-600">
                    <p className="text-sm text-slate-600 dark:text-slate-400">
                      Snapshot: <strong>{holdings.snapshot_date}</strong>
                      {" · "}
                      Total holdings: <strong>{holdings.total_holdings}</strong>
                      {" · "}
                      Total market value:{" "}
                      <strong>{formatMarketValue(totalMarketValue)}</strong>
                    </p>
                    {holdings.data.some((r) => r.shares_prev !== null) && (
                      <p className="mt-1 text-xs text-slate-500 dark:text-slate-500">
                        Share delta vs previous snapshot —{" "}
                        <span className="font-medium text-emerald-600 dark:text-emerald-400">green = increase</span>
                        {", "}
                        <span className="font-medium text-red-600 dark:text-red-400">red = decrease</span>
                      </p>
                    )}
                  </div>
                )}
              </>
            )}
          </section>
        )}

        {/* Compare view */}
        {compareMode && (
          <section
            className="mt-6 rounded-lg border border-slate-200 bg-slate-50 dark:border-slate-700 dark:bg-slate-800/50"
            aria-label="Comparison"
          >
            {!compareResult && !compareLoading && !compareError && (
              <div className="p-8 text-center text-slate-500 dark:text-slate-400">
                Select two dates and click <strong>Compare</strong> to see what changed.
              </div>
            )}
            {compareLoading && (
              <div className="p-8 text-center text-slate-500 dark:text-slate-400">
                Running comparison…
              </div>
            )}
            {compareError && (
              <div className="p-6 text-red-600 dark:text-red-400">
                {compareError}
                <button
                  type="button"
                  onClick={runCompare}
                  className="ml-2 underline focus:outline-none focus:ring-2 focus:ring-blue-500"
                >
                  Retry
                </button>
              </div>
            )}
            {compareResult && !compareLoading && (
              <>
                {/* Summary stats */}
                <div className="flex flex-wrap gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-600">
                  <span className="text-sm text-slate-600 dark:text-slate-400">
                    <strong>{compareResult.date_a}</strong> → <strong>{compareResult.date_b}</strong>
                  </span>
                  <div className="ml-auto flex flex-wrap gap-2">
                    {(
                      [
                        { key: "all", label: `All (${compareResult.data.length})` },
                        { key: "added", label: `Added (${compareResult.added})` },
                        { key: "removed", label: `Removed (${compareResult.removed})` },
                        { key: "increased", label: `Increased (${compareResult.increased})` },
                        { key: "decreased", label: `Decreased (${compareResult.decreased})` },
                        { key: "unchanged", label: `Unchanged (${compareResult.unchanged})` },
                      ] as { key: ChangeType | "all"; label: string }[]
                    ).map(({ key, label }) => (
                      <button
                        key={key}
                        type="button"
                        onClick={() => setCompareFilter(key)}
                        className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
                          compareFilter === key
                            ? "bg-blue-600 text-white"
                            : "bg-slate-200 text-slate-700 hover:bg-slate-300 dark:bg-slate-700 dark:text-slate-300 dark:hover:bg-slate-600"
                        }`}
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Comparison table */}
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[700px] border-collapse text-sm">
                    <thead>
                      <tr className="border-b border-slate-200 bg-slate-100/80 dark:border-slate-600 dark:bg-slate-700/50">
                        <th className="px-4 py-3 text-left font-semibold text-slate-700 dark:text-slate-300">
                          Symbol
                        </th>
                        <th className="px-4 py-3 text-left font-semibold text-slate-700 dark:text-slate-300">
                          Company
                        </th>
                        <th className="px-4 py-3 text-left font-semibold text-slate-700 dark:text-slate-300">
                          Change
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Shares ({compareResult.date_a})
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Shares ({compareResult.date_b})
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Delta
                        </th>
                        <th className="px-4 py-3 text-right font-semibold text-slate-700 dark:text-slate-300">
                          Weight %
                        </th>
                      </tr>
                    </thead>
                    <tbody>
                      {filteredCompareRows.length === 0 ? (
                        <tr>
                          <td
                            colSpan={7}
                            className="px-4 py-8 text-center text-slate-500 dark:text-slate-400"
                          >
                            No holdings match the selected filter.
                          </td>
                        </tr>
                      ) : (
                        filteredCompareRows.map((row) => (
                          <tr
                            key={`${row.symbol}-${row.change}`}
                            className={`border-b border-slate-200 dark:border-slate-600 hover:bg-slate-100/50 dark:hover:bg-slate-700/30 ${
                              row.change === "added"
                                ? "bg-emerald-50/40 dark:bg-emerald-900/10"
                                : row.change === "removed"
                                ? "bg-red-50/40 dark:bg-red-900/10"
                                : ""
                            }`}
                          >
                            <td className="px-4 py-2">
                              <Link
                                href={`/security/${row.symbol}`}
                                className="font-mono font-semibold text-blue-600 hover:underline dark:text-blue-400"
                              >
                                {row.symbol}
                              </Link>
                            </td>
                            <td className="max-w-[200px] truncate px-4 py-2 text-slate-700 dark:text-slate-300">
                              {row.company_name || "—"}
                            </td>
                            <td className="px-4 py-2">
                              <ChangeBadge change={row.change} />
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums text-slate-600 dark:text-slate-400">
                              {row.shares_a !== null ? formatShares(row.shares_a) : "—"}
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                              {row.shares_b !== null ? formatShares(row.shares_b) : "—"}
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums font-medium">
                              {row.shares_delta !== null ? (
                                <span
                                  className={
                                    row.shares_delta > 0
                                      ? "text-emerald-600 dark:text-emerald-400"
                                      : row.shares_delta < 0
                                      ? "text-red-600 dark:text-red-400"
                                      : "text-slate-500 dark:text-slate-400"
                                  }
                                >
                                  {formatDelta(row.shares_delta)}
                                </span>
                              ) : (
                                <span className="text-slate-400 dark:text-slate-500">—</span>
                              )}
                            </td>
                            <td className="px-4 py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                              {formatPct(row.weight_pct_b)}
                            </td>
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
                <div className="border-t border-slate-200 px-4 py-3 dark:border-slate-600">
                  <p className="text-xs text-slate-500 dark:text-slate-500">
                    Showing {filteredCompareRows.length} of {compareResult.data.length} holdings
                    {compareFilter !== "all" && ` · filtered: ${compareFilter}`}
                  </p>
                </div>
              </>
            )}
          </section>
        )}
      </div>
    </main>
  );
}

export default function EtfHoldingsPage() {
  return (
    <RequireAuth
      redirectPath="/etf-holdings"
      title="ETF Holdings"
      description="ETF holdings snapshots and compare mode require a logged-in account."
    >
      <EtfHoldingsPageContent />
    </RequireAuth>
  );
}
