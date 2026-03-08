"use client";

import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import RequireAuth from "@/components/RequireAuth";
import {
  apiDelete,
  apiGet,
  apiGetBlob,
  apiPost,
  apiPut,
  buildAuthHeaders,
} from "@/lib/apiClient";

type PortfolioSummary = {
  id: number;
  name: string;
  description: string | null;
  holding_count: number;
  total_value: number;
  total_cost: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number | null;
  total_annual_income: number;
  weighted_avg_cy: number | null;
  yield_on_cost: number | null;
  created_at: string;
};

type PortfolioHolding = {
  id: number;
  security_id: number;
  symbol: string;
  company_name: string;
  shares: number;
  is_short: boolean;
  cost_basis_per_share: number | null;
  current_price: number | null;
  current_value: number | null;
  unrealized_pnl: number | null;
  unrealized_pnl_pct: number | null;
  annual_income: number | null;
  cy: number | null;
  yield_on_cost: number | null;
  notes: string | null;
  added_at: string;
};

type UpcomingDividend = {
  symbol: string;
  ex_date: string;
  days_to_ex_dividend: number;
  payment_date: string | null;
  frequency: string | null;
  amount_per_share: number;
  shares: number;
  total_income: number;
  is_short: boolean;
};

type PortfolioDetail = {
  id: number;
  name: string;
  description: string | null;
  total_value: number;
  total_cost: number;
  unrealized_pnl: number;
  unrealized_pnl_pct: number | null;
  total_annual_income: number;
  weighted_avg_cy: number | null;
  yield_on_cost: number | null;
  created_at: string;
  updated_at: string;
  holdings: PortfolioHolding[];
  upcoming_dividends: UpcomingDividend[];
  upcoming_dividend_income_total: number;
};

type SecuritySearchResult = {
  symbol: string;
  company_name: string;
  sector: string | null;
};

type CreatePortfolioForm = {
  name: string;
  description: string;
};

type PositionForm = {
  symbolQuery: string;
  selectedSymbol: string;
  shares: string;
  costBasis: string;
  notes: string;
};

function formatMoney(value: number | null | undefined): string {
  if (value == null) return "—";
  return value.toLocaleString("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 2,
  });
}

function formatPct(value: number | null | undefined): string {
  if (value == null) return "—";
  return `${value > 0 ? "+" : ""}${value.toFixed(2)}%`;
}

function formatPrice(value: number | null | undefined): string {
  if (value == null) return "—";
  return `$${value.toFixed(4)}`;
}

function formatShares(value: number | null | undefined): string {
  if (value == null) return "—";
  return Number.isInteger(value)
    ? value.toLocaleString("en-US")
    : value.toLocaleString("en-US", { maximumFractionDigits: 4 });
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  return new Date(`${value}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });
}

function numberInputToPayload(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const numeric = Number(trimmed);
  return Number.isFinite(numeric) ? numeric : null;
}

function pnlClass(value: number | null | undefined): string {
  if (value == null || value === 0) return "text-slate-300 dark:text-slate-200";
  return value > 0 ? "text-emerald-400" : "text-red-400";
}

function sideBadgeClass(isShort: boolean): string {
  return isShort
    ? "border-red-300 bg-red-50 text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300"
    : "border-emerald-300 bg-emerald-50 text-emerald-700 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-300";
}

function exDividendSignal(days: number): { label: string; className: string } {
  if (days <= 0) {
    return {
      label: "Today",
      className:
        "border-amber-300 bg-amber-50 text-amber-700 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-300",
    };
  }
  if (days === 1) {
    return {
      label: "Tomorrow",
      className:
        "border-amber-200 bg-amber-50/70 text-amber-700 dark:border-amber-900 dark:bg-amber-950/30 dark:text-amber-200",
    };
  }
  if (days <= 5) {
    return {
      label: `In ${days} days`,
      className:
        "border-amber-200 bg-amber-50/60 text-amber-700 dark:border-amber-900 dark:bg-amber-950/25 dark:text-amber-200",
    };
  }
  return {
    label: `${days} days`,
    className:
      "border-sky-200 bg-sky-50 text-sky-700 dark:border-sky-900 dark:bg-sky-950/30 dark:text-sky-300",
  };
}

function emptyPositionForm(): PositionForm {
  return {
    symbolQuery: "",
    selectedSymbol: "",
    shares: "",
    costBasis: "",
    notes: "",
  };
}

function MetricCard({
  label,
  value,
  accentClass,
}: {
  label: string;
  value: string;
  accentClass?: string;
}) {
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm dark:border-slate-800 dark:bg-slate-900">
      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
        {label}
      </p>
      <p className={`mt-2 text-2xl font-semibold ${accentClass ?? "text-slate-900 dark:text-slate-100"}`}>
        {value}
      </p>
    </div>
  );
}

function ModalShell({
  title,
  subtitle,
  onClose,
  children,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: ReactNode;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4">
      <div className="w-full max-w-xl rounded-2xl border border-slate-200 bg-white p-6 shadow-2xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-slate-900 dark:text-slate-100">{title}</h2>
            {subtitle ? (
              <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{subtitle}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 hover:border-slate-400 hover:text-slate-900 dark:border-slate-700 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50"
          >
            Close
          </button>
        </div>
        <div className="mt-6">{children}</div>
      </div>
    </div>
  );
}

function PortfolioWorkspace({ accessToken }: { accessToken: string }) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const selectedPortfolioId = useMemo(() => {
    const raw = searchParams.get("id");
    if (!raw) return null;
    const parsed = Number(raw);
    return Number.isInteger(parsed) && parsed > 0 ? parsed : null;
  }, [searchParams]);

  const authHeaders = useMemo(() => buildAuthHeaders(accessToken), [accessToken]);

  const [portfolios, setPortfolios] = useState<PortfolioSummary[]>([]);
  const [selectedPortfolio, setSelectedPortfolio] = useState<PortfolioDetail | null>(null);
  const [isListLoading, setIsListLoading] = useState(true);
  const [isDetailLoading, setIsDetailLoading] = useState(false);
  const [isMutating, setIsMutating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [showCreateModal, setShowCreateModal] = useState(false);
  const [createForm, setCreateForm] = useState<CreatePortfolioForm>({
    name: "",
    description: "",
  });

  const [positionMode, setPositionMode] = useState<"create" | "edit" | null>(null);
  const [editingHoldingId, setEditingHoldingId] = useState<number | null>(null);
  const [positionForm, setPositionForm] = useState<PositionForm>(emptyPositionForm());
  const [searchResults, setSearchResults] = useState<SecuritySearchResult[]>([]);
  const [isSearchLoading, setIsSearchLoading] = useState(false);

  async function loadPortfolios(): Promise<PortfolioSummary[]> {
    setIsListLoading(true);
    try {
      const data = await apiGet<PortfolioSummary[]>("/api/portfolios", {
        headers: authHeaders,
      });
      setPortfolios(data);
      return data;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load portfolios.");
      return [];
    } finally {
      setIsListLoading(false);
    }
  }

  async function loadPortfolioDetail(portfolioId: number): Promise<void> {
    setIsDetailLoading(true);
    try {
      const detail = await apiGet<PortfolioDetail>(`/api/portfolios/${portfolioId}`, {
        headers: authHeaders,
      });
      setSelectedPortfolio(detail);
    } catch (err) {
      setSelectedPortfolio(null);
      setError(err instanceof Error ? err.message : "Failed to load portfolio detail.");
    } finally {
      setIsDetailLoading(false);
    }
  }

  async function refreshData(targetPortfolioId: number | null = selectedPortfolioId): Promise<void> {
    const list = await loadPortfolios();
    if (targetPortfolioId != null) {
      const exists = list.some((item) => item.id === targetPortfolioId);
      if (exists) {
        await loadPortfolioDetail(targetPortfolioId);
      } else {
        setSelectedPortfolio(null);
        router.push("/portfolio");
      }
    }
  }

  useEffect(() => {
    void loadPortfolios();
  }, [accessToken]);

  useEffect(() => {
    if (selectedPortfolioId == null) {
      setSelectedPortfolio(null);
      return;
    }
    void loadPortfolioDetail(selectedPortfolioId);
  }, [selectedPortfolioId, accessToken]);

  useEffect(() => {
    if (positionMode !== "create") {
      setSearchResults([]);
      setIsSearchLoading(false);
      return;
    }

    const query = positionForm.symbolQuery.trim();
    if (query.length < 2) {
      setSearchResults([]);
      setIsSearchLoading(false);
      return;
    }

    const timer = window.setTimeout(async () => {
      setIsSearchLoading(true);
      try {
        const results = await apiGet<SecuritySearchResult[]>(
          `/api/securities/search?q=${encodeURIComponent(query)}&limit=8`
        );
        setSearchResults(results);
      } catch {
        setSearchResults([]);
      } finally {
        setIsSearchLoading(false);
      }
    }, 250);

    return () => window.clearTimeout(timer);
  }, [positionForm.symbolQuery, positionMode]);

  const selectedSummary =
    selectedPortfolioId != null
      ? portfolios.find((portfolio) => portfolio.id === selectedPortfolioId) ?? null
      : null;

  async function handleCreatePortfolio(event: React.FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setIsMutating(true);
    setError(null);

    try {
      const created = await apiPost<{ id: number }, { name: string; description?: string }>(
        "/api/portfolios",
        {
          name: createForm.name,
          description: createForm.description.trim() || undefined,
        },
        { headers: authHeaders }
      );
      setShowCreateModal(false);
      setCreateForm({ name: "", description: "" });
      await loadPortfolios();
      router.push(`/portfolio?id=${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create portfolio.");
    } finally {
      setIsMutating(false);
    }
  }

  function openCreatePositionModal(): void {
    setPositionMode("create");
    setEditingHoldingId(null);
    setPositionForm(emptyPositionForm());
    setSearchResults([]);
  }

  function openEditPositionModal(holding: PortfolioHolding): void {
    setPositionMode("edit");
    setEditingHoldingId(holding.id);
    setPositionForm({
      symbolQuery: holding.symbol,
      selectedSymbol: holding.symbol,
      shares: String(holding.shares),
      costBasis: holding.cost_basis_per_share != null ? String(holding.cost_basis_per_share) : "",
      notes: holding.notes ?? "",
    });
    setSearchResults([]);
  }

  function closePositionModal(): void {
    setPositionMode(null);
    setEditingHoldingId(null);
    setPositionForm(emptyPositionForm());
    setSearchResults([]);
  }

  async function handlePositionSubmit(event: React.FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    if (!selectedPortfolioId) return;

    const shares = numberInputToPayload(positionForm.shares);
    const costBasis = numberInputToPayload(positionForm.costBasis);
    const symbol = positionForm.selectedSymbol || positionForm.symbolQuery.trim().toUpperCase();

    if (shares == null || shares === 0) {
      setError("Shares must be positive for long positions or negative for short positions.");
      return;
    }

    if (positionMode === "create" && symbol.length < 1) {
      setError("Select a symbol before adding a position.");
      return;
    }

    setIsMutating(true);
    setError(null);

    try {
      if (positionMode === "create") {
        await apiPost(
          `/api/portfolios/${selectedPortfolioId}/holdings`,
          {
            symbol,
            shares,
            cost_basis_per_share: costBasis,
            notes: positionForm.notes.trim() || undefined,
          },
          { headers: authHeaders }
        );
      } else if (positionMode === "edit" && editingHoldingId != null) {
        await apiPut(
          `/api/portfolios/${selectedPortfolioId}/holdings/${editingHoldingId}`,
          {
            shares,
            cost_basis_per_share: costBasis,
            notes: positionForm.notes.trim() || undefined,
          },
          { headers: authHeaders }
        );
      }

      closePositionModal();
      await refreshData(selectedPortfolioId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save position.");
    } finally {
      setIsMutating(false);
    }
  }

  async function handleDeleteHolding(holding: PortfolioHolding): Promise<void> {
    if (!selectedPortfolioId) return;
    const confirmed = window.confirm(`Remove ${holding.symbol} from this portfolio?`);
    if (!confirmed) return;

    setIsMutating(true);
    setError(null);
    try {
      await apiDelete(`/api/portfolios/${selectedPortfolioId}/holdings/${holding.id}`, {
        headers: authHeaders,
      });
      await refreshData(selectedPortfolioId);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove holding.");
    } finally {
      setIsMutating(false);
    }
  }

  async function handleDeletePortfolio(): Promise<void> {
    if (!selectedPortfolio) return;
    const confirmed = window.confirm(
      `Delete "${selectedPortfolio.name}" and all its holdings? This cannot be undone.`
    );
    if (!confirmed) return;

    setIsMutating(true);
    setError(null);
    try {
      await apiDelete(`/api/portfolios/${selectedPortfolio.id}`, {
        headers: authHeaders,
      });
      await loadPortfolios();
      setSelectedPortfolio(null);
      router.push("/portfolio");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete portfolio.");
    } finally {
      setIsMutating(false);
    }
  }

  async function handleExportCsv(): Promise<void> {
    if (!selectedPortfolio) return;
    setIsMutating(true);
    setError(null);
    try {
      const blob = await apiGetBlob(`/api/portfolios/${selectedPortfolio.id}/export`, {
        headers: authHeaders,
      });
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `${selectedPortfolio.name.replace(/\s+/g, "-").toLowerCase() || "portfolio"}.csv`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to export portfolio.");
    } finally {
      setIsMutating(false);
    }
  }

  return (
    <main className="min-h-screen bg-slate-100 px-6 py-10 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <div className="mx-auto flex w-full max-w-7xl flex-col gap-8">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">My Portfolios</h1>
            <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
              Track long and short positions, unrealized P&amp;L, yield income, and upcoming dividends.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setShowCreateModal(true)}
            className="rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
            disabled={isMutating}
          >
            + Create Portfolio
          </button>
        </div>

        {error ? (
          <div className="rounded-2xl border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
            {error}
          </div>
        ) : null}

        {selectedPortfolioId == null ? (
          <>
            {isListLoading ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500 shadow-sm dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
                Loading portfolios...
              </div>
            ) : portfolios.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center shadow-sm dark:border-slate-700 dark:bg-slate-900">
                <h2 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
                  No portfolios yet
                </h2>
                <p className="mt-2 text-sm text-slate-600 dark:text-slate-300">
                  Create your first portfolio to start tracking positions, income, and upcoming dividends.
                </p>
              </div>
            ) : (
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {portfolios.map((portfolio) => (
                  <button
                    key={portfolio.id}
                    type="button"
                    onClick={() => router.push(`/portfolio?id=${portfolio.id}`)}
                    className="rounded-2xl border border-slate-200 bg-white p-5 text-left shadow-sm transition hover:-translate-y-0.5 hover:border-blue-300 hover:shadow-md dark:border-slate-800 dark:bg-slate-900 dark:hover:border-blue-700"
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div>
                        <h2 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
                          {portfolio.name}
                        </h2>
                        {portfolio.description ? (
                          <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                            {portfolio.description}
                          </p>
                        ) : null}
                      </div>
                      <span className="rounded-full border border-slate-300 px-2.5 py-1 text-xs font-semibold text-slate-600 dark:border-slate-700 dark:text-slate-300">
                        {portfolio.holding_count} holdings
                      </span>
                    </div>
                    <div className="mt-5 grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
                      <div>
                        <p className="text-slate-500 dark:text-slate-400">Value</p>
                        <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100">
                          {formatMoney(portfolio.total_value)}
                        </p>
                      </div>
                      <div>
                        <p className="text-slate-500 dark:text-slate-400">Annual Income</p>
                        <p className="mt-1 text-lg font-semibold text-slate-900 dark:text-slate-100">
                          {formatMoney(portfolio.total_annual_income)}
                        </p>
                      </div>
                    </div>
                    <div className="mt-4 border-t border-slate-200 pt-4 dark:border-slate-800">
                      <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                        Unrealized P&amp;L
                      </p>
                      <p className={`mt-1 text-lg font-semibold ${pnlClass(portfolio.unrealized_pnl)}`}>
                        {formatMoney(portfolio.unrealized_pnl)}{" "}
                        <span className="text-sm">{formatPct(portfolio.unrealized_pnl_pct)}</span>
                      </p>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="flex flex-col gap-6">
            <div className="flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900 md:flex-row md:items-start md:justify-between">
              <div>
                <button
                  type="button"
                  onClick={() => router.push("/portfolio")}
                  className="text-sm font-medium text-blue-600 hover:text-blue-500 dark:text-blue-400 dark:hover:text-blue-300"
                >
                  ← Back to Portfolios
                </button>
                <h2 className="mt-3 text-2xl font-semibold text-slate-900 dark:text-slate-100">
                  {selectedPortfolio?.name ?? selectedSummary?.name ?? "Portfolio"}
                </h2>
                {(selectedPortfolio?.description ?? selectedSummary?.description) ? (
                  <p className="mt-2 max-w-2xl text-sm text-slate-600 dark:text-slate-300">
                    {selectedPortfolio?.description ?? selectedSummary?.description}
                  </p>
                ) : null}
              </div>
              <div className="flex flex-wrap gap-3">
                <button
                  type="button"
                  onClick={handleExportCsv}
                  disabled={!selectedPortfolio || isMutating}
                  className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:border-slate-400 hover:text-slate-900 disabled:cursor-not-allowed disabled:opacity-60 dark:border-slate-700 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50"
                >
                  Export CSV
                </button>
                <button
                  type="button"
                  onClick={handleDeletePortfolio}
                  disabled={!selectedPortfolio || isMutating}
                  className="rounded-xl border border-red-300 px-4 py-2 text-sm font-semibold text-red-700 hover:border-red-400 hover:text-red-800 disabled:cursor-not-allowed disabled:opacity-60 dark:border-red-900 dark:text-red-300 dark:hover:border-red-700 dark:hover:text-red-200"
                >
                  Delete Portfolio
                </button>
              </div>
            </div>

            {isDetailLoading || !selectedPortfolio ? (
              <div className="rounded-2xl border border-slate-200 bg-white p-8 text-sm text-slate-500 shadow-sm dark:border-slate-800 dark:bg-slate-900 dark:text-slate-400">
                Loading portfolio detail...
              </div>
            ) : (
              <>
                <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-6">
                  <MetricCard label="Total Value" value={formatMoney(selectedPortfolio.total_value)} />
                  <MetricCard label="Total Cost" value={formatMoney(selectedPortfolio.total_cost)} />
                  <MetricCard
                    label="Unrealized P&L"
                    value={`${formatMoney(selectedPortfolio.unrealized_pnl)} (${formatPct(
                      selectedPortfolio.unrealized_pnl_pct
                    )})`}
                    accentClass={pnlClass(selectedPortfolio.unrealized_pnl)}
                  />
                  <MetricCard
                    label="Weighted Avg CY"
                    value={selectedPortfolio.weighted_avg_cy != null ? `${selectedPortfolio.weighted_avg_cy.toFixed(2)}%` : "—"}
                  />
                  <MetricCard
                    label="Yield on Cost"
                    value={selectedPortfolio.yield_on_cost != null ? `${selectedPortfolio.yield_on_cost.toFixed(2)}%` : "—"}
                  />
                  <MetricCard
                    label="Annual Income"
                    value={formatMoney(selectedPortfolio.total_annual_income)}
                  />
                </div>

                <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-xl font-semibold text-slate-900 dark:text-slate-100">Holdings</h3>
                      <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                        Review current price, P&amp;L, income, and yield for every position.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={openCreatePositionModal}
                      className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
                      disabled={isMutating}
                    >
                      + Add Position
                    </button>
                  </div>

                  {selectedPortfolio.holdings.length === 0 ? (
                    <div className="mt-6 rounded-2xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-600 dark:border-slate-700 dark:text-slate-300">
                      No positions yet. Add your first holding to start tracking the portfolio.
                    </div>
                  ) : (
                    <div className="mt-6 overflow-x-auto">
                      <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
                        <thead>
                          <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400">
                            <th className="pb-3 pr-4 font-semibold">Symbol</th>
                            <th className="pb-3 pr-4 font-semibold">Shares</th>
                            <th className="pb-3 pr-4 font-semibold">Cost/Share</th>
                            <th className="pb-3 pr-4 font-semibold">Current Price</th>
                            <th className="pb-3 pr-4 font-semibold">Current Value</th>
                            <th className="pb-3 pr-4 font-semibold">P&amp;L</th>
                            <th className="pb-3 pr-4 font-semibold">P&amp;L %</th>
                            <th className="pb-3 pr-4 font-semibold">Annual Income</th>
                            <th className="pb-3 pr-4 font-semibold">CY</th>
                            <th className="pb-3 pr-4 font-semibold">YOC</th>
                            <th className="pb-3 text-right font-semibold">Actions</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                          {selectedPortfolio.holdings.map((holding) => (
                            <tr key={holding.id} className="align-top">
                              <td className="py-3 pr-4">
                                <Link
                                  href={`/security/${holding.symbol}`}
                                  className="font-semibold text-blue-600 hover:text-blue-500 dark:text-blue-400 dark:hover:text-blue-300"
                                >
                                  {holding.symbol}
                                </Link>
                                <span
                                  className={`ml-2 inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${sideBadgeClass(
                                    holding.is_short
                                  )}`}
                                >
                                  {holding.is_short ? "Short" : "Long"}
                                </span>
                                <p className="mt-1 max-w-xs text-xs text-slate-500 dark:text-slate-400">
                                  {holding.company_name}
                                </p>
                                {holding.notes ? (
                                  <p className="mt-1 max-w-xs text-xs text-slate-500 dark:text-slate-400">
                                    Note: {holding.notes}
                                  </p>
                                ) : null}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatShares(holding.shares)}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatPrice(holding.cost_basis_per_share)}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatPrice(holding.current_price)}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatMoney(holding.current_value)}
                              </td>
                              <td className={`py-3 pr-4 font-semibold ${pnlClass(holding.unrealized_pnl)}`}>
                                {formatMoney(holding.unrealized_pnl)}
                              </td>
                              <td className={`py-3 pr-4 font-semibold ${pnlClass(holding.unrealized_pnl_pct)}`}>
                                {formatPct(holding.unrealized_pnl_pct)}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatMoney(holding.annual_income)}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {holding.cy != null ? `${holding.cy.toFixed(2)}%` : "—"}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {holding.yield_on_cost != null ? `${holding.yield_on_cost.toFixed(2)}%` : "—"}
                              </td>
                              <td className="py-3 text-right">
                                <div className="flex justify-end gap-2">
                                  <button
                                    type="button"
                                    onClick={() => openEditPositionModal(holding)}
                                    className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700 hover:border-slate-400 hover:text-slate-900 dark:border-slate-700 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50"
                                  >
                                    Edit
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => void handleDeleteHolding(holding)}
                                    className="rounded-lg border border-red-300 px-3 py-1.5 text-xs font-semibold text-red-700 hover:border-red-400 hover:text-red-800 dark:border-red-900 dark:text-red-300 dark:hover:border-red-700 dark:hover:text-red-200"
                                  >
                                    Remove
                                  </button>
                                </div>
                              </td>
                            </tr>
                          ))}
                          <tr className="border-t-2 border-slate-300 font-semibold dark:border-slate-700">
                            <td className="py-3 pr-4">TOTAL</td>
                            <td className="py-3 pr-4" />
                            <td className="py-3 pr-4" />
                            <td className="py-3 pr-4" />
                            <td className="py-3 pr-4">{formatMoney(selectedPortfolio.total_value)}</td>
                            <td className={`py-3 pr-4 ${pnlClass(selectedPortfolio.unrealized_pnl)}`}>
                              {formatMoney(selectedPortfolio.unrealized_pnl)}
                            </td>
                            <td className={`py-3 pr-4 ${pnlClass(selectedPortfolio.unrealized_pnl_pct)}`}>
                              {formatPct(selectedPortfolio.unrealized_pnl_pct)}
                            </td>
                            <td className="py-3 pr-4">{formatMoney(selectedPortfolio.total_annual_income)}</td>
                            <td className="py-3 pr-4">
                              {selectedPortfolio.weighted_avg_cy != null
                                ? `${selectedPortfolio.weighted_avg_cy.toFixed(2)}%`
                                : "—"}
                            </td>
                            <td className="py-3 pr-4">
                              {selectedPortfolio.yield_on_cost != null
                                ? `${selectedPortfolio.yield_on_cost.toFixed(2)}%`
                                : "—"}
                            </td>
                            <td className="py-3" />
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>

                <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-xl font-semibold text-slate-900 dark:text-slate-100">
                        Upcoming Dividends
                      </h3>
                      <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">
                        Expected ex-dividend events across your holdings over the next 30 days. Short positions are shown as dividend liabilities.
                      </p>
                    </div>
                    <p className="text-sm font-semibold text-slate-700 dark:text-slate-200">
                      Net upcoming cash flow: {formatMoney(selectedPortfolio.upcoming_dividend_income_total)}
                    </p>
                  </div>

                  {selectedPortfolio.upcoming_dividends.length === 0 ? (
                    <div className="mt-6 rounded-2xl border border-dashed border-slate-300 p-8 text-center text-sm text-slate-600 dark:border-slate-700 dark:text-slate-300">
                      No upcoming dividends found in the next 30 days for current holdings.
                    </div>
                  ) : (
                    <div className="mt-6 overflow-x-auto">
                      <table className="min-w-full divide-y divide-slate-200 text-sm dark:divide-slate-800">
                        <thead>
                          <tr className="text-left text-xs uppercase tracking-wide text-slate-500 dark:text-slate-400">
                            <th className="pb-3 pr-4 font-semibold">Symbol</th>
                            <th className="pb-3 pr-4 font-semibold">Ex-Date</th>
                            <th className="pb-3 pr-4 font-semibold">Days to Ex-Dividend</th>
                            <th className="pb-3 pr-4 font-semibold">Pay Date</th>
                            <th className="pb-3 pr-4 font-semibold">Frequency</th>
                            <th className="pb-3 pr-4 font-semibold">Amount/Share</th>
                            <th className="pb-3 pr-4 font-semibold">Shares</th>
                            <th className="pb-3 pr-4 font-semibold">Side</th>
                            <th className="pb-3 font-semibold">Cash Flow</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-200 dark:divide-slate-800">
                          {selectedPortfolio.upcoming_dividends.map((item, index) => (
                            <tr
                              key={`${item.symbol}-${item.ex_date}-${index}`}
                              className={
                                item.days_to_ex_dividend <= 5
                                  ? "bg-amber-50/50 dark:bg-amber-950/10"
                                  : undefined
                              }
                            >
                              <td className="py-3 pr-4">
                                <Link
                                  href={`/security/${item.symbol}`}
                                  className="font-semibold text-blue-600 hover:text-blue-500 dark:text-blue-400 dark:hover:text-blue-300"
                                >
                                  {item.symbol}
                                </Link>
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatDate(item.ex_date)}
                              </td>
                              <td className="py-3 pr-4">
                                {(() => {
                                  const signal = exDividendSignal(item.days_to_ex_dividend);
                                  return (
                                    <span
                                      className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${signal.className}`}
                                    >
                                      {signal.label}
                                    </span>
                                  );
                                })()}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatDate(item.payment_date)}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {item.frequency ?? "—"}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatPrice(item.amount_per_share)}
                              </td>
                              <td className="py-3 pr-4 text-slate-700 dark:text-slate-200">
                                {formatShares(item.shares)}
                              </td>
                              <td className="py-3 pr-4">
                                <span
                                  className={`inline-flex rounded-full border px-2 py-0.5 text-[11px] font-semibold ${sideBadgeClass(
                                    item.is_short
                                  )}`}
                                >
                                  {item.is_short ? "Short" : "Long"}
                                </span>
                              </td>
                              <td className={`py-3 font-semibold ${pnlClass(item.total_income)}`}>
                                {formatMoney(item.total_income)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>
              </>
            )}
          </div>
        )}
      </div>

      {showCreateModal ? (
        <ModalShell
          title="Create Portfolio"
          subtitle="Give the portfolio a name and optional description."
          onClose={() => {
            if (!isMutating) {
              setShowCreateModal(false);
            }
          }}
        >
          <form className="space-y-4" onSubmit={handleCreatePortfolio}>
            <label className="block">
              <span className="text-sm font-medium text-slate-700 dark:text-slate-200">Name</span>
              <input
                type="text"
                value={createForm.name}
                onChange={(event) =>
                  setCreateForm((current) => ({ ...current, name: event.target.value }))
                }
                required
                maxLength={100}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none ring-0 focus:border-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </label>
            <label className="block">
              <span className="text-sm font-medium text-slate-700 dark:text-slate-200">
                Description
              </span>
              <textarea
                value={createForm.description}
                onChange={(event) =>
                  setCreateForm((current) => ({ ...current, description: event.target.value }))
                }
                rows={4}
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none ring-0 focus:border-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </label>
            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={() => setShowCreateModal(false)}
                className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:border-slate-400 hover:text-slate-900 dark:border-slate-700 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50"
                disabled={isMutating}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={isMutating || !createForm.name.trim()}
              >
                {isMutating ? "Creating..." : "Create Portfolio"}
              </button>
            </div>
          </form>
        </ModalShell>
      ) : null}

      {positionMode ? (
        <ModalShell
          title={positionMode === "create" ? "Add Position" : "Edit Position"}
          subtitle={
            positionMode === "create"
              ? "Search for a symbol, then enter shares and cost basis."
              : "Update shares, cost basis, or notes for this holding."
          }
          onClose={() => {
            if (!isMutating) {
              closePositionModal();
            }
          }}
        >
          <form className="space-y-4" onSubmit={handlePositionSubmit}>
            {positionMode === "create" ? (
              <div className="relative">
                <label className="block">
                  <span className="text-sm font-medium text-slate-700 dark:text-slate-200">
                    Symbol
                  </span>
                  <input
                    type="text"
                    value={positionForm.symbolQuery}
                    onChange={(event) =>
                      setPositionForm((current) => ({
                        ...current,
                        symbolQuery: event.target.value,
                        selectedSymbol: "",
                      }))
                    }
                    placeholder="Search by symbol or company name"
                    className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none ring-0 focus:border-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                  />
                </label>
                {(isSearchLoading || searchResults.length > 0) && (
                  <div className="absolute left-0 right-0 top-full z-10 mt-2 overflow-hidden rounded-xl border border-slate-200 bg-white shadow-lg dark:border-slate-800 dark:bg-slate-900">
                    {isSearchLoading ? (
                      <div className="px-3 py-2 text-sm text-slate-500 dark:text-slate-400">
                        Searching...
                      </div>
                    ) : (
                      searchResults.map((result) => (
                        <button
                          key={result.symbol}
                          type="button"
                          onClick={() => {
                            setPositionForm((current) => ({
                              ...current,
                              symbolQuery: `${result.symbol} — ${result.company_name}`,
                              selectedSymbol: result.symbol,
                            }));
                            setSearchResults([]);
                          }}
                          className="block w-full border-b border-slate-200 px-3 py-2 text-left text-sm last:border-b-0 hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800"
                        >
                          <span className="font-semibold text-slate-900 dark:text-slate-100">
                            {result.symbol}
                          </span>
                          <span className="ml-2 text-slate-600 dark:text-slate-300">
                            {result.company_name}
                          </span>
                          {result.sector ? (
                            <span className="ml-2 text-xs text-slate-500 dark:text-slate-400">
                              {result.sector}
                            </span>
                          ) : null}
                        </button>
                      ))
                    )}
                  </div>
                )}
              </div>
            ) : (
              <div className="rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 dark:border-slate-800 dark:bg-slate-950/40">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
                  Symbol
                </p>
                <p className="mt-1 text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {positionForm.selectedSymbol}
                </p>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block">
                <span className="text-sm font-medium text-slate-700 dark:text-slate-200">Shares</span>
                <input
                  type="number"
                  step="0.0001"
                  value={positionForm.shares}
                  onChange={(event) =>
                    setPositionForm((current) => ({ ...current, shares: event.target.value }))
                  }
                  required
                  className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none ring-0 focus:border-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                />
                <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                  Use positive shares for long positions and negative shares for short positions.
                </p>
              </label>
              <label className="block">
                <span className="text-sm font-medium text-slate-700 dark:text-slate-200">
                  Cost Basis per Share
                </span>
                <input
                  type="number"
                  min="0"
                  step="0.0001"
                  value={positionForm.costBasis}
                  onChange={(event) =>
                    setPositionForm((current) => ({ ...current, costBasis: event.target.value }))
                  }
                  className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none ring-0 focus:border-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                />
              </label>
            </div>

            <label className="block">
              <span className="text-sm font-medium text-slate-700 dark:text-slate-200">Notes</span>
              <textarea
                rows={3}
                value={positionForm.notes}
                onChange={(event) =>
                  setPositionForm((current) => ({ ...current, notes: event.target.value }))
                }
                className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 outline-none ring-0 focus:border-blue-500 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
              />
            </label>

            <div className="flex justify-end gap-3">
              <button
                type="button"
                onClick={closePositionModal}
                className="rounded-xl border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 hover:border-slate-400 hover:text-slate-900 dark:border-slate-700 dark:text-slate-200 dark:hover:border-slate-500 dark:hover:text-slate-50"
                disabled={isMutating}
              >
                Cancel
              </button>
              <button
                type="submit"
                className="rounded-xl bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-500 disabled:cursor-not-allowed disabled:opacity-60"
                disabled={isMutating}
              >
                {isMutating
                  ? "Saving..."
                  : positionMode === "create"
                  ? "Add Position"
                  : "Save Changes"}
              </button>
            </div>
          </form>
        </ModalShell>
      ) : null}
    </main>
  );
}

export default function PortfolioPage() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  return (
    <RequireAuth
      redirectPath="/portfolio"
      title="Portfolio"
      description="Portfolio tools are available to logged-in users only."
    >
      {accessToken ? <PortfolioWorkspace accessToken={accessToken} /> : null}
    </RequireAuth>
  );
}
