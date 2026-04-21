"use client";

import {
  Badge,
  Button,
  Card,
  Input,
  PageHeader,
  PageShell,
  Select,
  Table,
} from "@/components/ui";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import RequireAuth from "@/components/RequireAuth";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";
import HoldingTimeSeriesChart from "@/components/HoldingTimeSeriesChart";
import CrossEtfView from "@/components/CrossEtfView";
import ChangelogView from "@/components/etf/ChangelogView";
import EtfTabs from "@/components/etf/EtfTabs";
import FundSummaryCard from "@/components/etf/FundSummaryCard";
import HoldingsTable from "@/components/etf/HoldingsTable";
import HoldingsTreemap from "@/components/etf/HoldingsTreemap";
import WeeklyDigest from "@/components/etf/WeeklyDigest";
import type {
  CompareResponse,
  CompareRow,
  DatesResponse,
  HoldingRowApi,
  HoldingsResponse,
  PageMode,
  SortableColumn,
} from "@/components/etf/etfTypes";
import {
  formatDelta,
  formatMarketValue,
  formatPct,
  formatShares,
} from "@/components/etf/etfFormatters";
import { isCashLikeRow } from "@/lib/etfCash";

const ETF_OPTIONS: { symbol: string; name: string }[] = [
  { symbol: "PFF", name: "iShares Preferred & Income Securities ETF" },
  { symbol: "PGX", name: "Invesco Preferred ETF" },
  { symbol: "FPE", name: "First Trust Preferred Securities & Income ETF" },
  { symbol: "PGF", name: "Invesco Financial Preferred ETF" },
  { symbol: "VRP", name: "Invesco Variable Rate Preferred ETF" },
];

type ChangeType = CompareRow["change"];
type HoldingFilter = "all" | "accumulating" | "distributing" | "added" | "removed";

function parseModeParam(raw: string | null): PageMode {
  if (raw === "compare" || raw === "weekly" || raw === "changelog" || raw === "holdings") return raw;
  return "holdings";
}

function applyHoldingsFilter(
  rows: HoldingRowApi[],
  chip: HoldingFilter,
  hideCash: boolean,
): HoldingRowApi[] {
  let r = rows;
  if (hideCash) r = r.filter((x) => !x.is_cash);
  switch (chip) {
    case "accumulating":
      return r.filter((x) => (x.shares_delta ?? 0) > 0);
    case "distributing":
      return r.filter((x) => (x.shares_delta ?? 0) < 0);
    case "added":
      return r.filter((x) => x.shares_prev == null && x.shares != null);
    case "removed":
      return [];
    default:
      return r;
  }
}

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

function EtfHoldingsPageContent() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken;
  const searchParams = useSearchParams();

  const [selectedEtf, setSelectedEtf] = useState<string>("PFF");
  const [availableDates, setAvailableDates] = useState<string[]>([]);
  const [selectedDate, setSelectedDate] = useState<string>("");
  const [holdings, setHoldings] = useState<HoldingsResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);

  const [mode, setMode] = useState<PageMode>(() => parseModeParam(searchParams.get("mode")));
  useEffect(() => {
    setMode(parseModeParam(searchParams.get("mode")));
  }, [searchParams]);

  const [sort, setSort] = useState<SortableColumn>("weight_pct");
  const [order, setOrder] = useState<"asc" | "desc">("desc");

  const [searchInput, setSearchInput] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState<string>("");
  const searchDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const [holdingFilter, setHoldingFilter] = useState<HoldingFilter>("all");
  const [hideCashHoldings, setHideCashHoldings] = useState(true);

  const [compareDateA, setCompareDateA] = useState<string>("");
  const [compareDateB, setCompareDateB] = useState<string>("");
  const [compareResult, setCompareResult] = useState<CompareResponse | null>(null);
  const [compareLoading, setCompareLoading] = useState<boolean>(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [compareFilter, setCompareFilter] = useState<ChangeType | "all">("all");
  const [hideCompareCash, setHideCompareCash] = useState(true);

  const [chartPanel, setChartPanel] = useState<{ etf: string; symbol: string } | null>(null);
  const [crossEtfPanel, setCrossEtfPanel] = useState<string | null>(null);
  const [highlightedSymbol, setHighlightedSymbol] = useState<string | null>(null);

  function handleSearchChange(val: string) {
    setSearchInput(val);
    if (searchDebounceRef.current) clearTimeout(searchDebounceRef.current);
    searchDebounceRef.current = setTimeout(() => {
      setSearchQuery(val);
    }, 300);
  }

  const fetchHoldings = useCallback(
    async (etfSymbol: string, snapshotDate?: string, search?: string) => {
      if (!accessToken) return;
      setLoading(true);
      setError(null);
      try {
        const params = new URLSearchParams();
        if (snapshotDate) params.set("date", snapshotDate);
        if (search) params.set("search", search);
        params.set("sort", sort);
        params.set("order", order);
        const qs = params.toString() ? `?${params.toString()}` : "";
        const res = await apiGet<HoldingsResponse>(
          `/api/etf-holdings/${encodeURIComponent(etfSymbol)}${qs}`,
          { headers: buildAuthHeaders(accessToken) },
        );
        setHoldings(res);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Failed to load holdings");
        setHoldings(null);
      } finally {
        setLoading(false);
      }
    },
    [accessToken, sort, order],
  );

  useEffect(() => {
    let cancelled = false;

    async function loadEtfData(): Promise<void> {
      if (!accessToken) return;
      setLoading(true);
      setError(null);
      setCompareResult(null);
      setSearchInput("");
      setSearchQuery("");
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
    void fetchHoldings(selectedEtf, selectedDate, searchQuery || undefined);
  }, [selectedDate, selectedEtf, searchQuery, fetchHoldings]);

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

  const rawRows = useMemo<HoldingRowApi[]>(() => holdings?.data ?? [], [holdings]);
  const filteredRows = useMemo(
    () => applyHoldingsFilter(rawRows, holdingFilter, hideCashHoldings),
    [rawRows, holdingFilter, hideCashHoldings],
  );

  const totalMarketValue =
    rawRows.reduce((sum, r) => sum + (r.market_value ?? 0), 0) ?? 0;

  const filteredCompareRows = useMemo(() => {
    const base =
      compareResult?.data.filter((r) => compareFilter === "all" || r.change === compareFilter) ?? [];
    if (!hideCompareCash) return base;
    return base.filter((r) => !isCashLikeRow(r.symbol, r.company_name));
  }, [compareResult, compareFilter, hideCompareCash]);

  function onSortChange(col: SortableColumn) {
    if (sort === col) {
      setOrder((o) => (o === "asc" ? "desc" : "asc"));
    } else {
      setSort(col);
      setOrder(col === "symbol" || col === "company_name" ? "asc" : "desc");
    }
  }

  const etfName = ETF_OPTIONS.find((e) => e.symbol === selectedEtf)?.name ?? selectedEtf;

  const filterChips: { key: HoldingFilter; label: string }[] = [
    { key: "all", label: "All" },
    { key: "accumulating", label: "Accumulating" },
    { key: "distributing", label: "Distributing" },
    { key: "added", label: "Added" },
    { key: "removed", label: "Removed" },
  ];

  return (
    <PageShell variant="detail">
      <PageHeader title="ETF Holdings" subtitle="Daily snapshots from fund providers" />

      <Card aria-label="Controls" className="p-4 sm:p-6">
        <div className="flex flex-wrap items-center gap-4 gap-y-3">
          <div className="flex items-center gap-2">
            <label htmlFor="etf-select" className="text-sm font-medium text-[var(--ds-text-secondary)]">
              ETF:
            </label>
            <Select
              id="etf-select"
              value={selectedEtf}
              onChange={(e) => {
                setSelectedEtf(e.target.value);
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

          <div className="ml-auto w-full sm:w-auto">
            <EtfTabs
              mode={mode}
              onModeChange={setMode}
              compareDisabled={availableDates.length < 2}
            />
          </div>
        </div>

        {mode === "holdings" && (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <label htmlFor="snapshot-date-select" className="text-sm font-medium text-[var(--ds-text-secondary)]">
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

            <div className="flex flex-1 items-center gap-2 sm:max-w-xs">
              <Input
                id="holdings-search"
                type="search"
                placeholder="Search symbol or company…"
                value={searchInput}
                onChange={(e) => handleSearchChange(e.target.value)}
                aria-label="Search holdings"
                className="w-full"
              />
              {searchInput && (
                <button
                  type="button"
                  onClick={() => {
                    setSearchInput("");
                    setSearchQuery("");
                  }}
                  className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-primary)]"
                >
                  Clear
                </button>
              )}
            </div>
          </div>
        )}

        {mode === "compare" && (
          <div className="mt-3 flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <label htmlFor="date-a-select" className="text-sm font-medium text-[var(--ds-text-secondary)]">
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
            <span className="text-[var(--ds-text-muted)]">→</span>
            <div className="flex items-center gap-2">
              <label htmlFor="date-b-select" className="text-sm font-medium text-[var(--ds-text-secondary)]">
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
            <label className="inline-flex items-center gap-2 text-sm text-[var(--ds-text-secondary)]">
              <input
                type="checkbox"
                className="rounded border-[var(--ds-border-default)]"
                checked={hideCompareCash}
                onChange={(e) => setHideCompareCash(e.target.checked)}
              />
              Hide cash
            </label>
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

      {mode === "holdings" && (
        <>
          <div className="mt-6 space-y-4">
            <FundSummaryCard
              etfSymbol={selectedEtf}
              etfName={etfName}
              snapshotDate={selectedDate}
              accessToken={accessToken}
            />
            {!loading && !error && holdings && (
              <HoldingsTreemap
                rows={rawRows}
                onSelectSymbol={(sym) => {
                  setHighlightedSymbol(sym);
                  document.getElementById(`etf-holding-${sym}`)?.scrollIntoView({
                    behavior: "smooth",
                    block: "center",
                  });
                  window.setTimeout(() => setHighlightedSymbol(null), 2500);
                }}
              />
            )}
          </div>

          <Card className="mt-4" aria-label="Holdings">
            {holdings && (
              <div className="flex flex-wrap gap-2 border-b border-[var(--ds-border-default)] px-4 py-3">
                {filterChips.map((c) => (
                  <button
                    key={c.key}
                    type="button"
                    onClick={() => setHoldingFilter(c.key)}
                    className={`rounded-full px-3 py-1 text-xs font-medium transition-colors ${
                      holdingFilter === c.key
                        ? "bg-[var(--ds-text-accent)] text-white"
                        : "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] hover:bg-[var(--ds-border-default)]"
                    }`}
                  >
                    {c.label}
                  </button>
                ))}
                <label className="ml-auto inline-flex cursor-pointer items-center gap-2 text-xs text-[var(--ds-text-muted)]">
                  <input
                    type="checkbox"
                    className="rounded border-[var(--ds-border-default)]"
                    checked={hideCashHoldings}
                    onChange={(e) => setHideCashHoldings(e.target.checked)}
                  />
                  Hide cash
                </label>
              </div>
            )}

            {loading && (
              <div className="p-8 text-center text-[var(--ds-text-muted)]">Loading holdings…</div>
            )}
            {error && (
              <div className="p-6 text-[var(--ds-financial-loss)]">
                {error}
                <Button variant="secondary" size="sm" onClick={() => fetchHoldings(selectedEtf)} className="ml-2">
                  Retry
                </Button>
              </div>
            )}
            {!loading && !error && holdings && (
              <>
                {holdingFilter === "removed" ? (
                  <div className="p-8 text-center text-sm text-[var(--ds-text-muted)]">
                    Removed names do not appear on a single-date snapshot. Use <strong>Compare</strong> to see
                    removals.
                  </div>
                ) : (
                  <HoldingsTable
                    rows={filteredRows}
                    sort={sort}
                    order={order}
                    onSortChange={onSortChange}
                    highlightedSymbol={highlightedSymbol}
                    selectedEtf={selectedEtf}
                    onChartClick={(sym) => setChartPanel({ etf: selectedEtf, symbol: sym })}
                    onCrossEtfClick={(sym) => setCrossEtfPanel(sym)}
                    searchQuery={searchQuery}
                    totalHoldings={holdings.total_holdings}
                    snapshotDate={holdings.snapshot_date}
                  />
                )}
                {holdingFilter !== "removed" && (
                  <div className="border-t border-[var(--ds-border-default)] px-4 py-2 text-xs text-[var(--ds-text-muted)]">
                    Total market value (all rows): <strong>{formatMarketValue(totalMarketValue)}</strong>
                  </div>
                )}
              </>
            )}
          </Card>
        </>
      )}

      {mode === "compare" && (
        <Card className="mt-6" aria-label="Comparison">
          {!compareResult && !compareLoading && !compareError && (
            <div className="p-8 text-center text-[var(--ds-text-muted)]">
              Select two dates and click <strong>Compare</strong> to see what changed.
            </div>
          )}
          {compareLoading && (
            <div className="p-8 text-center text-[var(--ds-text-muted)]">Running comparison…</div>
          )}
          {compareError && (
            <div className="p-6 text-[var(--ds-financial-loss)]">
              {compareError}
              <Button variant="secondary" size="sm" onClick={runCompare} className="ml-2">
                Retry
              </Button>
            </div>
          )}
          {compareResult && !compareLoading && (
            <>
              <div className="flex flex-wrap gap-3 border-b border-[var(--ds-border-default)] px-4 py-3">
                <span className="text-sm text-[var(--ds-text-secondary)]">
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
                          ? "bg-[var(--ds-text-accent)] text-white"
                          : "bg-[var(--ds-bg-card-elevated)] text-[var(--ds-text-secondary)] hover:bg-[var(--ds-border-default)]"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              <div className="overflow-x-auto">
                <Table hoverable className="min-w-[820px]">
                  <Table.Table>
                    <Table.Head>
                      <Table.Row>
                        <Table.HeaderCell>Symbol</Table.HeaderCell>
                        <Table.HeaderCell>Company</Table.HeaderCell>
                        <Table.HeaderCell>Change</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Shares ({compareResult.date_a})</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Shares ({compareResult.date_b})</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Delta</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Δ %</Table.HeaderCell>
                        <Table.HeaderCell className="text-right">Weight %</Table.HeaderCell>
                      </Table.Row>
                    </Table.Head>
                    <Table.Body>
                      {filteredCompareRows.length === 0 ? (
                        <Table.EmptyRow message="No holdings match the selected filter." colSpan={8} />
                      ) : (
                        filteredCompareRows.map((row, idx) => (
                          <Table.Row
                            key={`${row.symbol}-${row.change}-${idx}`}
                            className={
                              row.change === "added"
                                ? "bg-[var(--ds-financial-gain)]/10"
                                : row.change === "removed"
                                  ? "bg-[var(--ds-financial-loss)]/10"
                                  : ""
                            }
                          >
                            <Table.Cell>
                              <Link
                                href={`/security/${row.symbol}`}
                                className="font-mono font-semibold text-[var(--ds-text-primary)] hover:underline hover:text-[var(--ds-text-accent)]"
                              >
                                {row.symbol}
                              </Link>
                            </Table.Cell>
                            <Table.Cell className="max-w-[200px] truncate">{row.company_name || "—"}</Table.Cell>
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
                            <Table.Cell className="text-right tabular-nums text-sm">
                              {row.shares_a && row.shares_delta != null && row.shares_a !== 0
                                ? formatPct((row.shares_delta / row.shares_a) * 100)
                                : "—"}
                            </Table.Cell>
                            <Table.Cell className="text-right tabular-nums">{formatPct(row.weight_pct_b)}</Table.Cell>
                          </Table.Row>
                        ))
                      )}
                    </Table.Body>
                  </Table.Table>
                </Table>
              </div>
              <div className="border-t border-[var(--ds-border-default)] px-4 py-3">
                <p className="text-xs text-[var(--ds-text-muted)]">
                  Showing {filteredCompareRows.length} of {compareResult.data.length} holdings
                  {compareFilter !== "all" && ` · filtered: ${compareFilter}`}
                </p>
              </div>
            </>
          )}
        </Card>
      )}

      {mode === "weekly" && (
        <Card className="mt-6" aria-label="Weekly Summary">
          <WeeklyDigest etfSymbol={selectedEtf} accessToken={accessToken} />
        </Card>
      )}

      {mode === "changelog" && (
        <Card className="mt-6" aria-label="Changelog">
          <ChangelogView etfSymbol={selectedEtf} accessToken={accessToken} />
        </Card>
      )}

      {chartPanel && (
        <HoldingTimeSeriesChart
          etfSymbol={chartPanel.etf}
          securitySymbol={chartPanel.symbol}
          accessToken={accessToken}
          onClose={() => setChartPanel(null)}
        />
      )}

      {crossEtfPanel && (
        <CrossEtfView securitySymbol={crossEtfPanel} accessToken={accessToken} onClose={() => setCrossEtfPanel(null)} />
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
