"use client";

import {
  Badge,
  Button,
  Card,
  EmptyState,
  FormField,
  Input,
  PageHeader,
  PageShell,
  StatDisplay,
  Table,
  Textarea,
} from "@/components/ui";
import { useEffect, useMemo, useState } from "react";
import type { ReactNode } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useSession } from "next-auth/react";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";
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
  if (value == null || value === 0) return "text-[var(--ds-text-muted)]";
  return value > 0 ? "text-[var(--ds-financial-gain)]" : "text-[var(--ds-financial-loss)]";
}

function exDividendSignal(days: number): { label: string; variant: "status" | "category" } {
  if (days <= 0) return { label: "Today", variant: "status" };
  if (days === 1) return { label: "Tomorrow", variant: "status" };
  if (days <= 5) return { label: `In ${days} days`, variant: "status" };
  return { label: `${days} days`, variant: "category" };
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
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4">
      <Card className="w-full max-w-xl p-6 shadow-2xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 className="text-xl font-semibold text-[var(--ds-text-primary)]">{title}</h2>
            {subtitle ? (
              <p className="mt-1 text-sm text-[var(--ds-text-secondary)]">{subtitle}</p>
            ) : null}
          </div>
          <Button variant="secondary" size="sm" type="button" onClick={onClose}>
            Close
          </Button>
        </div>
        <div className="mt-6">{children}</div>
      </Card>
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
    <PageShell variant="tool">
      <PageHeader
        title="Portfolio"
        subtitle="Track long and short positions, unrealized P&L, yield income, and upcoming dividends."
        actions={
          <Button
            variant="primary"
            size="md"
            onClick={() => setShowCreateModal(true)}
            disabled={isMutating}
          >
            + Create Portfolio
          </Button>
        }
      />

      <div className="flex flex-col gap-8">
        {error ? (
          <Card className="border-[var(--ds-status-error)] bg-red-950/20 px-4 py-3">
            <p className="text-sm text-[var(--ds-status-error)]">{error}</p>
          </Card>
        ) : null}

        {selectedPortfolioId == null ? (
          <>
            {isListLoading ? (
              <Card className="p-8">
                <p className="text-sm text-[var(--ds-text-muted)]">Loading portfolios...</p>
              </Card>
            ) : portfolios.length === 0 ? (
              <Card>
                <EmptyState
                  heading="No portfolios yet"
                  message="Create your first portfolio to start tracking positions, income, and upcoming dividends."
                  action={
                    <Button variant="primary" size="md" onClick={() => setShowCreateModal(true)}>
                      + Create Portfolio
                    </Button>
                  }
                />
              </Card>
            ) : (
              <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
                {portfolios.map((portfolio) => (
                  <Card
                    key={portfolio.id}
                    className="cursor-pointer transition hover:border-[var(--ds-border-strong)]"
                    onClick={() => router.push(`/portfolio?id=${portfolio.id}`)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        router.push(`/portfolio?id=${portfolio.id}`);
                      }
                    }}
                    role="button"
                    tabIndex={0}
                  >
                    <div className="flex items-start justify-between gap-4">
                      <div>
                        <h2 className="text-xl font-semibold text-[var(--ds-text-primary)]">
                          {portfolio.name}
                        </h2>
                        {portfolio.description ? (
                          <p className="mt-1 text-sm text-[var(--ds-text-secondary)]">
                            {portfolio.description}
                          </p>
                        ) : null}
                      </div>
                      <Badge variant="category">{portfolio.holding_count} holdings</Badge>
                    </div>
                    <div className="mt-5 grid grid-cols-1 gap-3 text-sm sm:grid-cols-2">
                      <StatDisplay label="Value" value={formatMoney(portfolio.total_value)} />
                      <StatDisplay
                        label="Annual Income"
                        value={formatMoney(portfolio.total_annual_income)}
                        valueTone={
                          portfolio.total_annual_income > 0
                            ? "gain"
                            : portfolio.total_annual_income < 0
                              ? "loss"
                              : "neutral"
                        }
                      />
                    </div>
                    <div className="mt-4 border-t border-[var(--ds-border-muted)] pt-4">
                      <StatDisplay
                        label="Unrealized P&L"
                        value={`${formatMoney(portfolio.unrealized_pnl)} ${formatPct(portfolio.unrealized_pnl_pct)}`}
                        trend={portfolio.unrealized_pnl == null || portfolio.unrealized_pnl === 0 ? "neutral" : portfolio.unrealized_pnl > 0 ? "gain" : "loss"}
                        valueTone={portfolio.unrealized_pnl == null || portfolio.unrealized_pnl === 0 ? "neutral" : portfolio.unrealized_pnl > 0 ? "gain" : "loss"}
                      />
                    </div>
                  </Card>
                ))}
              </div>
            )}
          </>
        ) : (
          <div className="flex flex-col gap-6">
            <Card className="p-5">
              <div className="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
                <div>
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => router.push("/portfolio")}
                    className="text-[var(--ds-text-accent)]"
                  >
                    ← Back to Portfolios
                  </Button>
                  <h2 className="mt-3 text-2xl font-semibold text-[var(--ds-text-primary)]">
                    {selectedPortfolio?.name ?? selectedSummary?.name ?? "Portfolio"}
                  </h2>
                  {(selectedPortfolio?.description ?? selectedSummary?.description) ? (
                    <p className="mt-2 max-w-2xl text-sm text-[var(--ds-text-secondary)]">
                      {selectedPortfolio?.description ?? selectedSummary?.description}
                    </p>
                  ) : null}
                </div>
                <div className="flex flex-wrap gap-3">
                  <Button
                    variant="secondary"
                    size="md"
                    onClick={handleExportCsv}
                    disabled={!selectedPortfolio || isMutating}
                  >
                    Export CSV
                  </Button>
                  <Button
                    variant="danger"
                    size="md"
                    onClick={handleDeletePortfolio}
                    disabled={!selectedPortfolio || isMutating}
                  >
                    Delete Portfolio
                  </Button>
                </div>
              </div>
            </Card>

            {isDetailLoading || !selectedPortfolio ? (
              <Card className="p-8">
                <p className="text-sm text-[var(--ds-text-muted)]">Loading portfolio detail...</p>
              </Card>
            ) : (
              <>
                <Card className="p-5">
                  <div className="grid gap-4 grid-cols-2 sm:grid-cols-3 md:grid-cols-3 xl:grid-cols-6">
                    <StatDisplay label="Total Value" value={formatMoney(selectedPortfolio.total_value)} />
                    <StatDisplay label="Total Cost" value={formatMoney(selectedPortfolio.total_cost)} />
                    <div className="grid gap-1.5">
                      <div className="ds-caption">Unrealized P&L</div>
                      <div className={`ds-data text-lg leading-none ${pnlClass(selectedPortfolio.unrealized_pnl)}`}>
                        {formatMoney(selectedPortfolio.unrealized_pnl)} ({formatPct(selectedPortfolio.unrealized_pnl_pct)})
                      </div>
                    </div>
                    <StatDisplay
                      label="Weighted Avg CY"
                      value={selectedPortfolio.weighted_avg_cy != null ? `${selectedPortfolio.weighted_avg_cy.toFixed(2)}%` : "—"}
                    />
                    <StatDisplay
                      label="Yield on Cost"
                      value={selectedPortfolio.yield_on_cost != null ? `${selectedPortfolio.yield_on_cost.toFixed(2)}%` : "—"}
                    />
                    <StatDisplay label="Annual Income" value={formatMoney(selectedPortfolio.total_annual_income)} />
                  </div>
                </Card>

                <Card className="p-5">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-xl font-semibold text-[var(--ds-text-primary)]">Holdings</h3>
                      <p className="mt-1 text-sm text-[var(--ds-text-secondary)]">
                        Review current price, P&amp;L, income, and yield for every position.
                      </p>
                    </div>
                    <Button
                      variant="primary"
                      size="md"
                      onClick={openCreatePositionModal}
                      disabled={isMutating}
                    >
                      + Add Position
                    </Button>
                  </div>

                  {selectedPortfolio.holdings.length === 0 ? (
                    <div className="mt-6">
                      <EmptyState
                        heading="No positions yet"
                        message="Add your first holding to start tracking the portfolio."
                        action={
                          <Button variant="primary" size="md" onClick={openCreatePositionModal} disabled={isMutating}>
                            + Add Position
                          </Button>
                        }
                      />
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                    <Table className="mt-6" hoverable>
                      <Table.Table>
                        <Table.Head>
                          <Table.Row>
                            <Table.HeaderCell>Symbol</Table.HeaderCell>
                            <Table.HeaderCell>Shares</Table.HeaderCell>
                            <Table.HeaderCell>Cost/Share</Table.HeaderCell>
                            <Table.HeaderCell>Current Price</Table.HeaderCell>
                            <Table.HeaderCell>Current Value</Table.HeaderCell>
                            <Table.HeaderCell>P&amp;L</Table.HeaderCell>
                            <Table.HeaderCell>P&amp;L %</Table.HeaderCell>
                            <Table.HeaderCell>Annual Income</Table.HeaderCell>
                            <Table.HeaderCell>CY</Table.HeaderCell>
                            <Table.HeaderCell>YOC</Table.HeaderCell>
                            <Table.HeaderCell className="text-right">Actions</Table.HeaderCell>
                          </Table.Row>
                        </Table.Head>
                        <Table.Body>
                          {selectedPortfolio.holdings.map((holding) => (
                            <Table.Row key={holding.id}>
                              <Table.Cell>
                                <Link
                                  href={`/security/${holding.symbol}`}
                                  className="font-semibold text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
                                >
                                  {holding.symbol}
                                </Link>
                                <Badge variant={holding.is_short ? "loss" : "gain"} className="ml-2 text-[11px]">
                                  {holding.is_short ? "Short" : "Long"}
                                </Badge>
                                <p className="mt-1 max-w-xs text-xs text-[var(--ds-text-muted)]">
                                  {holding.company_name}
                                </p>
                                {holding.notes ? (
                                  <p className="mt-1 max-w-xs text-xs text-[var(--ds-text-muted)]">
                                    Note: {holding.notes}
                                  </p>
                                ) : null}
                              </Table.Cell>
                              <Table.Cell>{formatShares(holding.shares)}</Table.Cell>
                              <Table.Cell>{formatPrice(holding.cost_basis_per_share)}</Table.Cell>
                              <Table.Cell>{formatPrice(holding.current_price)}</Table.Cell>
                              <Table.Cell>{formatMoney(holding.current_value)}</Table.Cell>
                              <Table.Cell className={`font-semibold ${pnlClass(holding.unrealized_pnl)}`}>
                                {formatMoney(holding.unrealized_pnl)}
                              </Table.Cell>
                              <Table.Cell className={`font-semibold ${pnlClass(holding.unrealized_pnl_pct)}`}>
                                {formatPct(holding.unrealized_pnl_pct)}
                              </Table.Cell>
                              <Table.Cell>{formatMoney(holding.annual_income)}</Table.Cell>
                              <Table.Cell>{holding.cy != null ? `${holding.cy.toFixed(2)}%` : "—"}</Table.Cell>
                              <Table.Cell>{holding.yield_on_cost != null ? `${holding.yield_on_cost.toFixed(2)}%` : "—"}</Table.Cell>
                              <Table.Cell className="text-right">
                                <div className="flex flex-wrap items-center justify-end gap-2">
                                  <Link
                                    href={`/yield-calculator?symbol=${holding.symbol}`}
                                    className="text-xs text-[var(--ds-text-muted)] hover:text-[var(--ds-text-accent)] hover:underline"
                                  >
                                    Calc →
                                  </Link>
                                  <Button variant="secondary" size="sm" onClick={() => openEditPositionModal(holding)}>
                                    Edit
                                  </Button>
                                  <Button variant="danger" size="sm" onClick={() => void handleDeleteHolding(holding)}>
                                    Remove
                                  </Button>
                                </div>
                              </Table.Cell>
                            </Table.Row>
                          ))}
                        </Table.Body>
                        <tfoot>
                          <Table.Row className="border-t-2 border-[var(--ds-border-strong)] font-semibold">
                          <Table.Cell>TOTAL</Table.Cell>
                          <Table.Cell />
                          <Table.Cell />
                          <Table.Cell />
                          <Table.Cell>{formatMoney(selectedPortfolio.total_value)}</Table.Cell>
                          <Table.Cell className={pnlClass(selectedPortfolio.unrealized_pnl)}>
                            {formatMoney(selectedPortfolio.unrealized_pnl)}
                          </Table.Cell>
                          <Table.Cell className={pnlClass(selectedPortfolio.unrealized_pnl_pct)}>
                            {formatPct(selectedPortfolio.unrealized_pnl_pct)}
                          </Table.Cell>
                          <Table.Cell>{formatMoney(selectedPortfolio.total_annual_income)}</Table.Cell>
                          <Table.Cell>
                            {selectedPortfolio.weighted_avg_cy != null
                              ? `${selectedPortfolio.weighted_avg_cy.toFixed(2)}%`
                              : "—"}
                          </Table.Cell>
                          <Table.Cell>
                            {selectedPortfolio.yield_on_cost != null
                              ? `${selectedPortfolio.yield_on_cost.toFixed(2)}%`
                              : "—"}
                          </Table.Cell>
                          <Table.Cell />
                        </Table.Row>
                        </tfoot>
                      </Table.Table>
                    </Table>
                    </div>
                  )}
                </Card>

                <Card className="p-5">
                  <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                    <div>
                      <h3 className="text-xl font-semibold text-[var(--ds-text-primary)]">
                        Upcoming Dividends
                      </h3>
                      <p className="mt-1 text-sm text-[var(--ds-text-secondary)]">
                        Expected ex-dividend events across your holdings over the next 30 days. Short positions are shown as dividend liabilities.
                      </p>
                    </div>
                    <p className="text-sm font-semibold text-[var(--ds-text-secondary)]">
                      Net upcoming cash flow: {formatMoney(selectedPortfolio.upcoming_dividend_income_total)}
                    </p>
                  </div>

                  {selectedPortfolio.upcoming_dividends.length === 0 ? (
                    <div className="mt-6">
                      <EmptyState
                        heading="No upcoming dividends"
                        message="No upcoming dividends found in the next 30 days for current holdings."
                      />
                    </div>
                  ) : (
                    <div className="overflow-x-auto">
                    <Table className="mt-6" hoverable>
                      <Table.Table>
                        <Table.Head>
                          <Table.Row>
                            <Table.HeaderCell>Symbol</Table.HeaderCell>
                            <Table.HeaderCell>Ex-Date</Table.HeaderCell>
                            <Table.HeaderCell>Days to Ex-Dividend</Table.HeaderCell>
                            <Table.HeaderCell>Pay Date</Table.HeaderCell>
                            <Table.HeaderCell>Frequency</Table.HeaderCell>
                            <Table.HeaderCell>Amount/Share</Table.HeaderCell>
                            <Table.HeaderCell>Shares</Table.HeaderCell>
                            <Table.HeaderCell>Side</Table.HeaderCell>
                            <Table.HeaderCell>Cash Flow</Table.HeaderCell>
                          </Table.Row>
                        </Table.Head>
                        <Table.Body>
                          {selectedPortfolio.upcoming_dividends.map((item, index) => {
                            const signal = exDividendSignal(item.days_to_ex_dividend);
                            return (
                              <Table.Row
                                key={`${item.symbol}-${item.ex_date}-${index}`}
                                className={item.days_to_ex_dividend <= 5 ? "bg-amber-50/50 dark:bg-amber-950/10" : undefined}
                              >
                                <Table.Cell>
                                  <Link
                                    href={`/security/${item.symbol}`}
                                    className="font-semibold text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
                                  >
                                    {item.symbol}
                                  </Link>
                                </Table.Cell>
                                <Table.Cell>{formatDate(item.ex_date)}</Table.Cell>
                                <Table.Cell>
                                  <Badge variant={signal.variant} className="text-[11px]">
                                    {signal.label}
                                  </Badge>
                                </Table.Cell>
                                <Table.Cell>{formatDate(item.payment_date)}</Table.Cell>
                                <Table.Cell>{item.frequency ?? "—"}</Table.Cell>
                                <Table.Cell>{formatPrice(item.amount_per_share)}</Table.Cell>
                                <Table.Cell>{formatShares(item.shares)}</Table.Cell>
                                <Table.Cell>
                                  <Badge variant={item.is_short ? "loss" : "gain"} className="text-[11px]">
                                    {item.is_short ? "Short" : "Long"}
                                  </Badge>
                                </Table.Cell>
                                <Table.Cell className={`font-semibold ${pnlClass(item.total_income)}`}>
                                  {formatMoney(item.total_income)}
                                </Table.Cell>
                              </Table.Row>
                            );
                          })}
                        </Table.Body>
                      </Table.Table>
                    </Table>
                    </div>
                  )}
                </Card>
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
            <FormField label="Name" id="create-portfolio-name">
              <Input
                id="create-portfolio-name"
                type="text"
                value={createForm.name}
                onChange={(event) =>
                  setCreateForm((current) => ({ ...current, name: event.target.value }))
                }
                required
                maxLength={100}
              />
            </FormField>
            <FormField label="Description" id="create-portfolio-description">
              <Textarea
                id="create-portfolio-description"
                value={createForm.description}
                onChange={(event) =>
                  setCreateForm((current) => ({ ...current, description: event.target.value }))
                }
                rows={4}
              />
            </FormField>
            <div className="flex justify-end gap-3">
              <Button
                variant="secondary"
                size="md"
                type="button"
                onClick={() => setShowCreateModal(false)}
                disabled={isMutating}
              >
                Cancel
              </Button>
              <Button
                variant="primary"
                size="md"
                type="submit"
                disabled={isMutating || !createForm.name.trim()}
                loading={isMutating}
                loadingLabel="Creating..."
              >
                Create Portfolio
              </Button>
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
                <FormField label="Symbol" id="position-symbol">
                  <Input
                    id="position-symbol"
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
                  />
                </FormField>
                {(isSearchLoading || searchResults.length > 0) && (
                  <div className="absolute left-0 right-0 top-full z-10 mt-2 overflow-hidden rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] shadow-lg">
                    {isSearchLoading ? (
                      <div className="px-3 py-2 text-sm text-[var(--ds-text-muted)]">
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
                          className="block w-full border-b border-[var(--ds-border-muted)] px-3 py-2 text-left text-sm last:border-b-0 hover:bg-[var(--ds-bg-card-elevated)]"
                        >
                          <span className="font-semibold text-[var(--ds-text-primary)]">
                            {result.symbol}
                          </span>
                          <span className="ml-2 text-[var(--ds-text-secondary)]">
                            {result.company_name}
                          </span>
                          {result.sector ? (
                            <span className="ml-2 text-xs text-[var(--ds-text-muted)]">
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
              <div className="rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] px-3 py-2">
                <p className="text-xs font-semibold uppercase tracking-wide text-[var(--ds-text-muted)]">
                  Symbol
                </p>
                <p className="mt-1 text-sm font-semibold text-[var(--ds-text-primary)]">
                  {positionForm.selectedSymbol}
                </p>
              </div>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <FormField
                label="Shares"
                id="position-shares"
                helpText="Use positive shares for long positions and negative shares for short positions."
              >
                <Input
                  id="position-shares"
                  type="number"
                  step="0.0001"
                  value={positionForm.shares}
                  onChange={(event) =>
                    setPositionForm((current) => ({ ...current, shares: event.target.value }))
                  }
                  required
                />
              </FormField>
              <FormField label="Cost Basis per Share" id="position-cost-basis">
                <Input
                  id="position-cost-basis"
                  type="number"
                  min="0"
                  step="0.0001"
                  value={positionForm.costBasis}
                  onChange={(event) =>
                    setPositionForm((current) => ({ ...current, costBasis: event.target.value }))
                  }
                />
              </FormField>
            </div>

            <FormField label="Notes" id="position-notes">
              <Textarea
                id="position-notes"
                rows={3}
                value={positionForm.notes}
                onChange={(event) =>
                  setPositionForm((current) => ({ ...current, notes: event.target.value }))
                }
              />
            </FormField>

            <div className="flex justify-end gap-3">
              <Button
                variant="secondary"
                size="md"
                type="button"
                onClick={closePositionModal}
                disabled={isMutating}
              >
                Cancel
              </Button>
              <Button
                variant="primary"
                size="md"
                type="submit"
                disabled={isMutating}
                loading={isMutating}
                loadingLabel="Saving..."
              >
                {positionMode === "create" ? "Add Position" : "Save Changes"}
              </Button>
            </div>
          </form>
        </ModalShell>
      ) : null}
    </PageShell>
  );
}

export default function PortfolioPage() {
  const { isPro } = useSubscription();
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  if (!isPro) {
    return (
      <PageShell variant="detail">
        <PaywallOverlay reason="free-tier" featureName="Portfolio" />
      </PageShell>
    );
  }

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
