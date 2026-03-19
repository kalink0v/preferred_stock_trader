"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { useSession } from "next-auth/react";
import RequireAuth from "@/components/RequireAuth";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";
import {
  apiGet,
  apiPost,
  apiPut,
  apiDelete,
  buildAuthHeaders,
} from "@/lib/apiClient";
import {
  PageShell,
  PageHeader,
  Card,
  Button,
  Badge,
  Input,
  Select,
  FormField,
  EmptyState,
} from "@/components/ui";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------

type PriceAlert = {
  id: number;
  symbol: string;
  direction: "above" | "below";
  threshold_price: number;
  is_active: boolean;
  last_triggered_at: string | null;
  created_at: string;
};

type PriceAlertList = {
  items: PriceAlert[];
  count: number;
};

type SecurityResult = {
  symbol: string;
  company_name: string;
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function formatPrice(price: number): string {
  return `$${price.toFixed(2)}`;
}

function relativeTime(iso: string | null): string {
  if (!iso) return "--";
  const diff = Date.now() - new Date(iso).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

// ---------------------------------------------------------------------------
// Add Alert Form
// ---------------------------------------------------------------------------

function AddAlertForm({
  accessToken,
  alertCount,
  onCreated,
}: {
  accessToken: string;
  alertCount: number;
  onCreated: () => void;
}) {
  const [symbol, setSymbol] = useState("");
  const [direction, setDirection] = useState<"above" | "below">("above");
  const [threshold, setThreshold] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const [suggestions, setSuggestions] = useState<SecurityResult[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const wrapperRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    function handleClickOutside(e: MouseEvent) {
      if (wrapperRef.current && !wrapperRef.current.contains(e.target as Node)) {
        setShowSuggestions(false);
      }
    }
    document.addEventListener("mousedown", handleClickOutside);
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, []);

  function handleSymbolChange(value: string) {
    setSymbol(value);
    setError(null);
    setSuccess(null);

    if (debounceRef.current) clearTimeout(debounceRef.current);

    if (value.trim().length < 2) {
      setSuggestions([]);
      setShowSuggestions(false);
      return;
    }

    debounceRef.current = setTimeout(async () => {
      try {
        const results = await apiGet<SecurityResult[]>(
          `/api/securities/search?q=${encodeURIComponent(value.trim())}&limit=8`,
          { headers: buildAuthHeaders(accessToken) },
        );
        setSuggestions(results);
        setShowSuggestions(results.length > 0);
      } catch {
        setSuggestions([]);
      }
    }, 250);
  }

  function selectSuggestion(s: SecurityResult) {
    setSymbol(s.symbol);
    setShowSuggestions(false);
    setSuggestions([]);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!symbol.trim() || !threshold.trim()) return;

    setSubmitting(true);
    setError(null);
    setSuccess(null);

    try {
      await apiPost(
        "/api/price-alerts",
        {
          symbol: symbol.trim().toUpperCase(),
          direction,
          threshold_price: parseFloat(threshold),
        },
        { headers: buildAuthHeaders(accessToken) },
      );
      setSuccess(`Alert created for ${symbol.trim().toUpperCase()}`);
      setSymbol("");
      setThreshold("");
      onCreated();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create alert.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Card className="p-5">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-base font-semibold text-[var(--ds-text-primary)]">
          Add Price Alert
        </h2>
        <Badge variant="neutral" className="text-xs">
          {alertCount} / 20 used
        </Badge>
      </div>

      <form onSubmit={handleSubmit} className="flex flex-col gap-3 sm:flex-row sm:items-end">
        <div className="relative flex-1 min-w-0" ref={wrapperRef}>
          <FormField id="alert-symbol" label="Symbol">
            <Input
              id="alert-symbol"
              type="text"
              placeholder="e.g. PSA-PH"
              value={symbol}
              onChange={(e) => handleSymbolChange(e.target.value)}
              autoComplete="off"
            />
          </FormField>
          {showSuggestions && suggestions.length > 0 && (
            <div className="absolute z-20 top-full left-0 right-0 mt-1 max-h-48 overflow-y-auto rounded-lg border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] shadow-lg">
              {suggestions.map((s) => (
                <button
                  key={s.symbol}
                  type="button"
                  className="w-full text-left px-3 py-2 text-sm hover:bg-[var(--ds-bg-page)] text-[var(--ds-text-primary)]"
                  onClick={() => selectSuggestion(s)}
                >
                  <span className="font-medium">{s.symbol}</span>
                  <span className="ml-2 text-[var(--ds-text-muted)]">{s.company_name}</span>
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="w-full sm:w-28">
          <FormField id="alert-direction" label="Direction">
            <Select
              id="alert-direction"
              value={direction}
              onChange={(e) => setDirection(e.target.value as "above" | "below")}
            >
              <option value="above">Above</option>
              <option value="below">Below</option>
            </Select>
          </FormField>
        </div>

        <div className="w-full sm:w-32">
          <FormField id="alert-threshold" label="Price ($)">
            <Input
              id="alert-threshold"
              type="number"
              step="0.01"
              min="0.01"
              placeholder="25.00"
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
            />
          </FormField>
        </div>

        <Button
          type="submit"
          variant="primary"
          disabled={submitting || !symbol.trim() || !threshold.trim()}
          className="shrink-0 self-end"
        >
          {submitting ? "Adding…" : "Add Alert"}
        </Button>
      </form>

      {error && (
        <p className="mt-2 text-xs text-[var(--ds-status-error)]">{error}</p>
      )}
      {success && (
        <p className="mt-2 text-xs text-[var(--ds-status-success)]">{success}</p>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Alert Row
// ---------------------------------------------------------------------------

function AlertRow({
  alert,
  accessToken,
  onUpdated,
  onDeleted,
}: {
  alert: PriceAlert;
  accessToken: string;
  onUpdated: () => void;
  onDeleted: () => void;
}) {
  const [toggling, setToggling] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);

  async function toggleActive() {
    setToggling(true);
    try {
      await apiPut(
        `/api/price-alerts/${alert.id}`,
        { is_active: !alert.is_active },
        { headers: buildAuthHeaders(accessToken) },
      );
      onUpdated();
    } catch {
      /* swallow */
    } finally {
      setToggling(false);
    }
  }

  async function handleDelete() {
    setDeleting(true);
    try {
      await apiDelete(`/api/price-alerts/${alert.id}`, {
        headers: buildAuthHeaders(accessToken),
      });
      onDeleted();
    } catch {
      /* swallow */
    } finally {
      setDeleting(false);
      setConfirmDelete(false);
    }
  }

  return (
    <tr className="border-b border-[var(--ds-border-muted)] last:border-b-0">
      <td className="px-3 py-3 text-sm">
        <Link
          href={`/security/${alert.symbol}`}
          className="font-medium text-[var(--ds-text-accent)] hover:underline"
        >
          {alert.symbol}
        </Link>
      </td>
      <td className="px-3 py-3 text-sm">
        <Badge variant={alert.direction === "above" ? "gain" : "loss"} className="text-xs">
          {alert.direction}
        </Badge>
      </td>
      <td className="px-3 py-3 text-sm font-mono text-[var(--ds-text-primary)]">
        {formatPrice(alert.threshold_price)}
      </td>
      <td className="px-3 py-3 text-sm">
        <button
          onClick={toggleActive}
          disabled={toggling}
          className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium transition-colors ${
            alert.is_active
              ? "bg-green-950/30 text-[var(--ds-status-success)] border border-green-800/40"
              : "bg-[var(--ds-bg-page)] text-[var(--ds-text-muted)] border border-[var(--ds-border-muted)]"
          }`}
        >
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              alert.is_active ? "bg-[var(--ds-status-success)]" : "bg-[var(--ds-text-muted)]"
            }`}
          />
          {toggling ? "…" : alert.is_active ? "Active" : "Paused"}
        </button>
      </td>
      <td className="px-3 py-3 text-sm text-[var(--ds-text-muted)]">
        {relativeTime(alert.last_triggered_at)}
      </td>
      <td className="px-3 py-3 text-sm text-right">
        {confirmDelete ? (
          <span className="inline-flex gap-2">
            <Button size="sm" variant="primary" onClick={handleDelete} disabled={deleting}>
              {deleting ? "…" : "Confirm"}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setConfirmDelete(false)}>
              Cancel
            </Button>
          </span>
        ) : (
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setConfirmDelete(true)}
            className="text-[var(--ds-status-error)] hover:text-[var(--ds-status-error)]"
          >
            Delete
          </Button>
        )}
      </td>
    </tr>
  );
}

// ---------------------------------------------------------------------------
// Main Content
// ---------------------------------------------------------------------------

function WatchlistContent() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken ?? "";
  const { isPro } = useSubscription();

  const [alerts, setAlerts] = useState<PriceAlert[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAlerts = useCallback(async () => {
    if (!accessToken) return;
    setLoading(true);
    setError(null);
    try {
      const data = await apiGet<PriceAlertList>("/api/price-alerts", {
        headers: buildAuthHeaders(accessToken),
      });
      setAlerts(data.items);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load alerts.");
    } finally {
      setLoading(false);
    }
  }, [accessToken]);

  useEffect(() => {
    if (accessToken) void loadAlerts();
  }, [accessToken, loadAlerts]);

  if (!isPro) {
    return <PaywallOverlay reason="free-tier" featureName="Watchlist & Price Alerts" />;
  }

  return (
    <PageShell variant="tool" className="mx-auto max-w-5xl space-y-6">
      <PageHeader
        title="Watchlist"
        subtitle="Your price alerts across all securities. Get emailed when thresholds are crossed."
      />

      <AddAlertForm
        accessToken={accessToken}
        alertCount={alerts.length}
        onCreated={loadAlerts}
      />

      {loading ? (
        <div className="flex justify-center py-12">
          <p className="text-sm text-[var(--ds-text-muted)]">Loading alerts…</p>
        </div>
      ) : error ? (
        <div className="py-12 text-center">
          <p className="text-sm text-[var(--ds-status-error)]">{error}</p>
        </div>
      ) : alerts.length === 0 ? (
        <EmptyState
          title="No price alerts configured"
          description="Add one above or from any Security Detail page."
        />
      ) : (
        <Card className="overflow-x-auto">
          <table className="w-full text-left">
            <thead>
              <tr className="border-b border-[var(--ds-border-muted)]">
                <th className="px-3 py-2.5 text-xs font-medium text-[var(--ds-text-muted)] uppercase tracking-wider">Symbol</th>
                <th className="px-3 py-2.5 text-xs font-medium text-[var(--ds-text-muted)] uppercase tracking-wider">Direction</th>
                <th className="px-3 py-2.5 text-xs font-medium text-[var(--ds-text-muted)] uppercase tracking-wider">Threshold</th>
                <th className="px-3 py-2.5 text-xs font-medium text-[var(--ds-text-muted)] uppercase tracking-wider">Status</th>
                <th className="px-3 py-2.5 text-xs font-medium text-[var(--ds-text-muted)] uppercase tracking-wider">Last Triggered</th>
                <th className="px-3 py-2.5 text-xs font-medium text-[var(--ds-text-muted)] uppercase tracking-wider text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              {alerts.map((alert) => (
                <AlertRow
                  key={alert.id}
                  alert={alert}
                  accessToken={accessToken}
                  onUpdated={loadAlerts}
                  onDeleted={loadAlerts}
                />
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </PageShell>
  );
}

// ---------------------------------------------------------------------------
// Export
// ---------------------------------------------------------------------------

export default function WatchlistPage() {
  return (
    <RequireAuth
      redirectPath="/watchlist"
      title="Watchlist"
      description="Log in to manage your price alerts."
    >
      <WatchlistContent />
    </RequireAuth>
  );
}
