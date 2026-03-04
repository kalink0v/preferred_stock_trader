"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { apiGet } from "@/lib/apiClient";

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

export default function EtfHoldingsPage() {
  const [selectedEtf, setSelectedEtf] = useState<string>("PFF");
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [holdings, setHoldings] = useState<HoldingsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const fetchHoldings = useCallback(async (etfSymbol: string, snapshotDate?: string) => {
    setLoading(true);
    setError(null);
    try {
      const query = snapshotDate ? `?date=${encodeURIComponent(snapshotDate)}` : "";
      const res = await apiGet<HoldingsResponse>(
        `/api/etf-holdings/${encodeURIComponent(etfSymbol)}${query}`
      );
      setHoldings(res);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load holdings");
      setHoldings(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;

    async function loadEtfData(): Promise<void> {
      setLoading(true);
      setError(null);
      try {
        const datesRes = await apiGet<DatesResponse>(
          `/api/etf-holdings/${encodeURIComponent(selectedEtf)}/dates`
        );
        if (cancelled) return;

        const dates = datesRes.available_dates ?? [];
        setAvailableDates(dates);

        const nextDate = dates[0] ?? "";
        setSelectedDate(nextDate);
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
  }, [selectedEtf, fetchHoldings]);

  useEffect(() => {
    if (!selectedDate) return;
    if (holdings?.snapshot_date === selectedDate && holdings?.etf_symbol === selectedEtf) return;
    void fetchHoldings(selectedEtf, selectedDate);
  }, [selectedDate, selectedEtf, holdings?.snapshot_date, holdings?.etf_symbol, fetchHoldings]);

  const selectedOption = ETF_OPTIONS.find((e) => e.symbol === selectedEtf);
  const totalMarketValue =
    holdings?.data?.reduce((sum, r) => sum + (r.market_value ?? 0), 0) ?? 0;

  return (
    <main className="min-h-screen px-4 py-8 sm:px-6 lg:px-8">
      <div className="mx-auto max-w-7xl">
        <h1 className="mb-8 text-3xl font-bold tracking-tight text-slate-900 dark:text-slate-100 sm:text-4xl">
          ETF Holdings
        </h1>

        <section
          className="rounded-lg border border-slate-200 bg-slate-50 p-4 dark:border-slate-700 dark:bg-slate-800/50 sm:p-6"
          aria-label="Controls"
        >
          <div className="flex flex-wrap items-center gap-4 gap-y-3">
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
                onChange={(e) => setSelectedEtf(e.target.value)}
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
            <div className="flex items-center gap-2">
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
          </div>
        </section>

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
                          <td className="px-4 py-2 text-right tabular-nums text-slate-700 dark:text-slate-300">
                            {formatShares(row.shares)}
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
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </main>
  );
}
