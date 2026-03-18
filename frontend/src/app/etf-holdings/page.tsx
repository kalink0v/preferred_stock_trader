"use client";

import {
  Badge,
  Button,
  Card,
  PageHeader,
  PageShell,
  Select,
  Table,
} from "@/components/ui";
import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useSession } from "next-auth/react";
import RequireAuth from "@/components/RequireAuth";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";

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

const CHANGE_BADGE_VARIANT: Record<ChangeType, "gain" | "loss" | "neutral"> = {
  added: "gain",
  removed: "loss",
  increased: "gain",
  decreased: "loss",
  unchanged: "neutral",
};

function ChangeBadge({ change }: { change: ChangeType }) {
  return <Badge variant={CHANGE_BADGE_VARIANT[change]}>{change}</Badge>;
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
    <PageShell variant="detail">
      <PageHeader title="ETF Holdings" subtitle="Daily snapshots from fund providers" />

      {/* Controls */}
      <Card aria-label="Controls" className="p-4 sm:p-6">
          <div className="flex flex-wrap items-center gap-4 gap-y-3">
            {/* ETF selector */}
            <div className="flex items-center gap-2">
              <label
                htmlFor="etf-select"
                className="text-sm font-medium text-slate-700 dark:text-slate-300"
              >
                ETF:
              </label>
              <Select
                id="etf-select"
                value={selectedEtf}
                onChange={(e) => {
                  setSelectedEtf(e.target.value);
                  setCompareMode(false);
                  setCompareResult(null);
                }}
                className="w-full sm:min-w-[280px] sm:w-auto"
                aria-label="Select ETF"
              >
                {ETF_OPTIONS.map((etf) => (
                  <option key={etf.symbol} value={etf.symbol}>
                    {etf.symbol} – {etf.name}
                  </option>
                ))}
              </Select>
            </div>

            {/* Mode toggle */}
            <div className="ml-auto flex gap-0 overflow-hidden rounded-lg border border-[var(--ds-border-default)]">
              <Button
                variant={!compareMode ? "primary" : "secondary"}
                size="sm"
                onClick={() => setCompareMode(false)}
                className="rounded-none border-0"
              >
                Holdings
              </Button>
              <Button
                variant={compareMode ? "primary" : "secondary"}
                size="sm"
                onClick={() => setCompareMode(true)}
                disabled={availableDates.length < 2}
                title={availableDates.length < 2 ? "Need at least 2 snapshots to compare" : undefined}
                className="rounded-none border-0"
              >
                Compare
              </Button>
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
              <Select
                id="snapshot-date-select"
                value={selectedDate}
                onChange={(e) => setSelectedDate(e.target.value)}
                disabled={availableDates.length === 0}
                className="w-full sm:min-w-[170px] sm:w-auto"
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
              </Select>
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
                <Select
                  id="date-a-select"
                  value={compareDateA}
                  onChange={(e) => setCompareDateA(e.target.value)}
                  className="w-full sm:min-w-[170px] sm:w-auto"
                >
                  {availableDates.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </Select>
              </div>
              <span className="text-slate-500 dark:text-slate-400">→</span>
              <div className="flex items-center gap-2">
                <label
                  htmlFor="date-b-select"
                  className="text-sm font-medium text-slate-700 dark:text-slate-300"
                >
                  To:
                </label>
                <Select
                  id="date-b-select"
                  value={compareDateB}
                  onChange={(e) => setCompareDateB(e.target.value)}
                  className="w-full sm:min-w-[170px] sm:w-auto"
                >
                  {availableDates.map((d) => (
                    <option key={d} value={d}>
                      {d}
                    </option>
                  ))}
                </Select>
              </div>
              <Button
                variant="primary"
                size="md"
                onClick={runCompare}
                disabled={!compareDateA || !compareDateB || compareDateA === compareDateB || compareLoading}
                loading={compareLoading}
                loadingLabel="Comparing…"
              >
                Compare
              </Button>
            </div>
          )}
        </Card>

        {/* Holdings view */}
        {!compareMode && (
          <Card className="mt-6" aria-label="Holdings">
            {loading && (
              <div className="p-8 text-center text-slate-500 dark:text-slate-400">
                Loading holdings…
              </div>
            )}
            {error && (
              <div className="p-6 text-red-600 dark:text-red-400">
                {error}
                <Button
                  variant="secondary"
                  size="sm"
                  onClick={() => fetchHoldings(selectedEtf)}
                  className="ml-2"
                >
                  Retry
                </Button>
              </div>
            )}
            {!loading && !error && holdings && (
              <>
                <div className="overflow-x-auto">
                <Table hoverable className="min-w-[800px]">
                  <Table.Table>
                    <Table.Head>
                      <Table.Row>
                        <Table.HeaderCell>Symbol</Table.HeaderCell>
                        <Table.HeaderCell>Company</Table.HeaderCell>
                        <Table.HeaderCell>Sector</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Shares</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Weight %</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Market Value</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Last</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">CY</Table.HeaderCell>
                      </Table.Row>
                    </Table.Head>
                    <Table.Body>
                      {holdings.data.length === 0 ? (
                        <Table.EmptyRow
                          message="No holdings for this ETF on the snapshot date."
                          colSpan={8}
                        />
                      ) : (
                        holdings.data.map((row, idx) => (
                          <Table.Row key={`${row.symbol}-${idx}`}>
                            <Table.Cell>
                              <Link
                                href={`/security/${row.symbol}`}
                                className="font-mono font-semibold text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
                              >
                                {row.symbol}
                              </Link>
                            </Table.Cell>
                            <Table.Cell className="max-w-[200px] truncate">
                              {row.company_name || "—"}
                            </Table.Cell>
                            <Table.Cell>
                              <Badge variant="category">{row.sector || "—"}</Badge>
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              <span>{formatShares(row.shares)}</span>
                              {(() => {
                                const { direction, diff } = getSharesDelta(row.shares, row.shares_prev);
                                if (direction === "none" || direction === "same") return null;
                                return (
                                  <span
                                    className={`ml-1.5 text-xs font-medium ${
                                      direction === "up"
                                        ? "text-[var(--ds-financial-gain)]"
                                        : "text-[var(--ds-financial-loss)]"
                                    }`}
                                    title={`Previous: ${formatShares(row.shares_prev)}`}
                                  >
                                    {formatDelta(diff)}
                                  </span>
                                );
                              })()}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPct(row.weight_pct)}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatMarketValue(row.market_value)}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPrice(row.last)}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPct(row.cy)}
                            </Table.Cell>
                          </Table.Row>
                        ))
                      )}
                    </Table.Body>
                  </Table.Table>
                </Table>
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
          </Card>
        )}

        {/* Compare view */}
        {compareMode && (
          <Card className="mt-6" aria-label="Comparison">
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
                <Button variant="secondary" size="sm" onClick={runCompare} className="ml-2">
                  Retry
                </Button>
              </div>
            )}
            {compareResult && !compareLoading && (
              <>
                {/* Summary stats */}
                <div className="flex flex-wrap gap-3 border-b border-slate-200 px-4 py-3 dark:border-slate-600">
                  <span className="text-sm text-slate-600 dark:text-slate-400">
                    <strong>{compareResult.date_a}</strong> → <strong>{compareResult.date_b}</strong>
                  </span>
                  <div className="flex flex-wrap gap-2 sm:ml-auto">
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
                <Table hoverable className="min-w-[700px]">
                  <Table.Table>
                    <Table.Head>
                      <Table.Row>
                        <Table.HeaderCell>Symbol</Table.HeaderCell>
                        <Table.HeaderCell>Company</Table.HeaderCell>
                        <Table.HeaderCell>Change</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">
                          Shares ({compareResult.date_a})
                        </Table.HeaderCell>
                        <Table.HeaderCell className="text-right">
                          Shares ({compareResult.date_b})
                        </Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Delta</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Weight %</Table.HeaderCell>
                      </Table.Row>
                    </Table.Head>
                    <Table.Body>
                      {filteredCompareRows.length === 0 ? (
                        <Table.EmptyRow
                          message="No holdings match the selected filter."
                          colSpan={7}
                        />
                      ) : (
                        filteredCompareRows.map((row, idx) => (
                          <Table.Row
                            key={`${row.symbol}-${row.change}-${idx}`}
                            className={
                              row.change === "added"
                                ? "bg-emerald-50/40 dark:bg-emerald-900/10"
                                : row.change === "removed"
                                ? "bg-red-50/40 dark:bg-red-900/10"
                                : ""
                            }
                          >
                            <Table.Cell>
                              <Link
                                href={`/security/${row.symbol}`}
                                className="font-mono font-semibold text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
                              >
                                {row.symbol}
                              </Link>
                            </Table.Cell>
                            <Table.Cell className="max-w-[200px] truncate">
                              {row.company_name || "—"}
                            </Table.Cell>
                            <Table.Cell>
                              <ChangeBadge change={row.change} />
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {row.shares_a !== null ? formatShares(row.shares_a) : "—"}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {row.shares_b !== null ? formatShares(row.shares_b) : "—"}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums font-medium">
                              {row.shares_delta !== null ? (
                                <span
                                  className={
                                    row.shares_delta > 0
                                      ? "text-[var(--ds-financial-gain)]"
                                      : row.shares_delta < 0
                                      ? "text-[var(--ds-financial-loss)]"
                                      : "text-[var(--ds-text-muted)]"
                                  }
                                >
                                  {formatDelta(row.shares_delta)}
                                </span>
                              ) : (
                                <span className="text-[var(--ds-text-muted)]">—</span>
                              )}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">
                              {formatPct(row.weight_pct_b)}
                            </Table.Cell>
                          </Table.Row>
                        ))
                      )}
                    </Table.Body>
                  </Table.Table>
                </Table>
                </div>
                <div className="border-t border-slate-200 px-4 py-3 dark:border-slate-600">
                  <p className="text-xs text-slate-500 dark:text-slate-500">
                    Showing {filteredCompareRows.length} of {compareResult.data.length} holdings
                    {compareFilter !== "all" && ` · filtered: ${compareFilter}`}
                  </p>
                </div>
              </>
            )}
          </Card>
        )}
    </PageShell>
  );
}

export default function EtfHoldingsPage() {
  const { isPro } = useSubscription();

  if (!isPro) {
    return (
      <PageShell variant="detail">
        <PaywallOverlay reason="free-tier" featureName="ETF Holdings" />
      </PageShell>
    );
  }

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
