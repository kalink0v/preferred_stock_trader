"use client";

import {
  Button,
  Card,
  FormField,
  Input,
  PageHeader,
  PageShell,
  Select,
  StatDisplay,
  Table,
} from "@/components/ui";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { useSession } from "next-auth/react";
import RequireAuth from "@/components/RequireAuth";
import { apiGet, apiPost, buildAuthHeaders } from "@/lib/apiClient";
import { useSubscription } from "@/hooks/useSubscription";
import PaywallOverlay from "@/components/PaywallOverlay";

type SecuritySummary = {
  symbol: string;
  company_name: string;
};

type SecurityDetail = {
  symbol: string;
  company_name: string;
  last: number | null;
  par: number | null;
  coupon: number | null;
  annual_amount: number | null;
  current_annual_amount: number | null;
  frequency: number | null;
  distribution_dates: string | null;
  call_date: string | null;
  maturity_date: string | null;
  ex_dividend: string | null;
  benchmark_type: string | null;
  benchmark_rate: number | null;
  fixed_rate: number | null;
  arrc_value: number | null;
  min_rate: number | null;
  max_rate: number | null;
  pro_rata: boolean | null;
  fi_type: string | null;
  rate_type: string | null;
  cy: number | null;
  ytw: number | null;
};

type CalculationRequest = {
  last_price: number;
  par: number | null;
  coupon: number | null;
  annual_amount: number | null;
  frequency: number | null;
  distribution_dates: string | null;
  call_date: string | null;
  maturity_date: string | null;
  next_ex_date: string | null;
  fi_type: string | null;
  rate_type: string | null;
  benchmark_type: string | null;
  benchmark_rate: number | null;
  fixed_rate: number | null;
  arrc_value: number | null;
  min_rate: number | null;
  max_rate: number | null;
  is_pro_rata: boolean;
  day_count_convention: string | null;
};

type CashFlowRow = {
  date: string;
  amount: number;
  type: string;
  running_total: number;
};

type CalculationResponse = {
  resolved_benchmark_rate: number | null;
  effective_rate: number | null;
  current_annual_amount: number | null;
  cy: number | null;
  cy_fixed: number | null;
  cy_float: number | null;
  accumulated_dividend: number | null;
  last_stripped: number | null;
  par_stripped_pct: number | null;
  cy_stripped: number | null;
  dividends_until_call: number | null;
  years_until_call: number | null;
  ytc_simple: number | null;
  ytc_xirr: number | null;
  ytm_simple: number | null;
  ytm_xirr: number | null;
  dividends_until_maturity: number | null;
  years_until_maturity: number | null;
  dividends_until_30: number | null;
  yt30: number | null;
  ytw: number | null;
  cash_flow_horizon: string | null;
  cash_flow_end_date: string | null;
  total_cash_flows: number | null;
  net_return_pct: number | null;
  cash_flows: CashFlowRow[];
};

type MetricTileData = {
  label: string;
  value: string;
  description: string;
  formula: string;
  accent?: boolean;
};

type FormState = {
  lastPrice: string;
  par: string;
  coupon: string;
  annualAmount: string;
  frequency: string;
  distributionDates: string;
  callDate: string;
  maturityDate: string;
  nextExDate: string;
  benchmarkType: string;
  benchmarkRate: string;
  fixedRate: string;
  arrcValue: string;
  minRate: string;
  maxRate: string;
  isProRata: boolean;
  dayCountConvention: string;
  fiType: string;
  rateType: string;
};

const DEFAULT_FORM: FormState = {
  lastPrice: "",
  par: "25.00",
  coupon: "",
  annualAmount: "",
  frequency: "4",
  distributionDates: "",
  callDate: "",
  maturityDate: "",
  nextExDate: "",
  benchmarkType: "",
  benchmarkRate: "",
  fixedRate: "",
  arrcValue: "",
  minRate: "",
  maxRate: "",
  isProRata: false,
  dayCountConvention: "",
  fiType: "",
  rateType: "",
};

const FREQUENCY_OPTIONS = [
  { value: "12", label: "Monthly" },
  { value: "4", label: "Quarterly" },
  { value: "2", label: "Semi-Annual" },
  { value: "1", label: "Annual" },
];

const BENCHMARK_OPTIONS = [
  { value: "", label: "None" },
  { value: "SOFR3M", label: "SOFR3M" },
  { value: "SOFR", label: "SOFR" },
  { value: "TY5Y", label: "TY5Y" },
  { value: "TY10Y", label: "TY10Y" },
  { value: "PRIME", label: "PRIME" },
  { value: "TB3M", label: "TB3M" },
];

function parseNumber(value: string): number | null {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

function parseInteger(value: string): number | null {
  const parsed = parseNumber(value);
  if (parsed === null) return null;
  return Number.isInteger(parsed) ? parsed : Math.round(parsed);
}

function formatAutoAmount(par: string, coupon: string): string {
  const parValue = parseNumber(par);
  const couponValue = parseNumber(coupon);
  if (parValue === null || couponValue === null) {
    return "";
  }
  return ((parValue * couponValue) / 100).toFixed(4);
}

function formatNumberInput(value: number | null | undefined, digits = 4): string {
  if (value == null) return "";
  return value.toFixed(digits);
}

function formatPrice(value: number | null | undefined): string {
  if (value == null) return "—";
  return `$${value.toFixed(4)}`;
}

function formatPct(value: number | null | undefined): string {
  if (value == null) return "—";
  return `${value.toFixed(2)}%`;
}

function formatYears(value: number | null | undefined): string {
  if (value == null) return "—";
  return value.toFixed(3);
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(`${value}T12:00:00`);
  return date.toLocaleDateString("en-US", {
    month: "short",
    day: "2-digit",
    year: "numeric",
  });
}

function titleCaseCashFlowType(value: string): string {
  if (!value) return "—";
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function horizonLabel(value: string | null | undefined): string {
  switch (value) {
    case "call":
      return "To Call";
    case "maturity":
      return "To Maturity";
    case "30d":
      return "Next 30 Days";
    default:
      return "Projected";
  }
}

function buildCalculationRequest(form: FormState): CalculationRequest | null {
  const lastPrice = parseNumber(form.lastPrice);
  if (lastPrice === null || lastPrice <= 0) {
    return null;
  }

  return {
    last_price: lastPrice,
    par: parseNumber(form.par),
    coupon: parseNumber(form.coupon),
    annual_amount: parseNumber(form.annualAmount),
    frequency: parseInteger(form.frequency),
    distribution_dates: form.distributionDates.trim() || null,
    call_date: form.callDate || null,
    maturity_date: form.maturityDate || null,
    next_ex_date: form.nextExDate || null,
    fi_type: form.fiType || null,
    rate_type: form.rateType || null,
    benchmark_type: form.benchmarkType || null,
    benchmark_rate: parseNumber(form.benchmarkRate),
    fixed_rate: parseNumber(form.fixedRate),
    arrc_value: parseNumber(form.arrcValue),
    min_rate: parseNumber(form.minRate),
    max_rate: parseNumber(form.maxRate),
    is_pro_rata: form.isProRata,
    day_count_convention: form.dayCountConvention || null,
  };
}

function YieldCalculatorPageContent() {
  const searchParams = useSearchParams();
  const { data: session } = useSession();
  const accessToken = session?.accessToken;

  const [form, setForm] = useState<FormState>(DEFAULT_FORM);
  const [annualAmountDirty, setAnnualAmountDirty] = useState(false);

  const [searchQuery, setSearchQuery] = useState("");
  const [selectedSearchSymbol, setSelectedSearchSymbol] = useState("");
  const [suggestions, setSuggestions] = useState<SecuritySummary[]>([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [searchError, setSearchError] = useState<string | null>(null);

  const [loadedSecurity, setLoadedSecurity] = useState<SecurityDetail | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loadingSecurity, setLoadingSecurity] = useState(false);

  const [calculation, setCalculation] = useState<CalculationResponse | null>(null);
  const [calculationError, setCalculationError] = useState<string | null>(null);
  const [calculating, setCalculating] = useState(false);

  const autoLoadSymbol = searchParams.get("symbol");

  const authHeaders = useMemo(
    () => buildAuthHeaders(accessToken),
    [accessToken],
  );

  const runCalculation = useCallback(
    async (requestBody: CalculationRequest) => {
      setCalculating(true);
      setCalculationError(null);

      try {
        const response = await apiPost<CalculationResponse, CalculationRequest>(
          "/api/yield-calculator/calculate",
          requestBody,
          { headers: authHeaders },
        );
        setCalculation(response);
      } catch (error) {
        setCalculation(null);
        setCalculationError(
          error instanceof Error ? error.message : "Calculation failed",
        );
      } finally {
        setCalculating(false);
      }
    },
    [authHeaders],
  );

  const updateForm = useCallback(
    (patch: Partial<FormState>) => {
      setForm((current) => ({ ...current, ...patch }));
    },
    [],
  );

  const handleAutoAnnualAmount = useCallback(
    (nextPar: string, nextCoupon: string) => {
      if (annualAmountDirty) return;
      updateForm({ annualAmount: formatAutoAmount(nextPar, nextCoupon) });
    },
    [annualAmountDirty, updateForm],
  );

  const handleParChange = (value: string) => {
    setForm((current) => ({ ...current, par: value }));
    handleAutoAnnualAmount(value, form.coupon);
  };

  const handleCouponChange = (value: string) => {
    setForm((current) => ({ ...current, coupon: value }));
    handleAutoAnnualAmount(form.par, value);
  };

  const populateFromSecurity = useCallback((security: SecurityDetail) => {
    const annualAmount =
      security.current_annual_amount ?? security.annual_amount;

    setForm({
      lastPrice:
        security.last != null ? security.last.toFixed(4) : "",
      par: security.par != null ? security.par.toFixed(4) : "",
      coupon: security.coupon != null ? security.coupon.toFixed(4) : "",
      annualAmount:
        annualAmount != null ? annualAmount.toFixed(4) : "",
      frequency:
        security.frequency != null ? String(security.frequency) : "4",
      distributionDates: security.distribution_dates ?? "",
      callDate: security.call_date ?? "",
      maturityDate: security.maturity_date ?? "",
      nextExDate: security.ex_dividend ?? "",
      benchmarkType: security.benchmark_type ?? "",
      benchmarkRate:
        security.benchmark_rate != null ? security.benchmark_rate.toFixed(4) : "",
      fixedRate:
        security.fixed_rate != null ? security.fixed_rate.toFixed(4) : "",
      arrcValue:
        security.arrc_value != null ? security.arrc_value.toFixed(4) : "",
      minRate:
        security.min_rate != null ? security.min_rate.toFixed(4) : "",
      maxRate:
        security.max_rate != null ? security.max_rate.toFixed(4) : "",
      isProRata: Boolean(security.pro_rata),
      dayCountConvention: security.pro_rata ? "actual/360" : "",
      fiType: security.fi_type ?? "",
      rateType: security.rate_type ?? "",
    });
    setAnnualAmountDirty(false);
  }, []);

  const loadSecurity = useCallback(async (symbol: string) => {
    if (!accessToken) return;

    const trimmed = symbol.trim();
    if (!trimmed) return;

    setLoadingSecurity(true);
    setLoadError(null);
    try {
      const security = await apiGet<SecurityDetail>(
        `/api/securities/${encodeURIComponent(trimmed)}`,
        { headers: authHeaders },
      );
      setLoadedSecurity(security);
      populateFromSecurity(security);
      setSearchQuery(security.symbol);
      setSelectedSearchSymbol(security.symbol);
      setSuggestions([]);
    } catch (error) {
      setLoadedSecurity(null);
      setLoadError(
        error instanceof Error ? error.message : "Failed to load security",
      );
    } finally {
      setLoadingSecurity(false);
    }
  }, [accessToken, authHeaders, populateFromSecurity]);

  useEffect(() => {
    if (!accessToken) return;
    if (!autoLoadSymbol) return;
    if (loadedSecurity?.symbol.toUpperCase() === autoLoadSymbol.toUpperCase()) {
      return;
    }
    void loadSecurity(autoLoadSymbol);
  }, [accessToken, autoLoadSymbol, loadedSecurity?.symbol, loadSecurity]);

  useEffect(() => {
    if (!accessToken) return;

    const query = searchQuery.trim();
    if (query.length < 2) {
      setSuggestions([]);
      setSearchLoading(false);
      setSearchError(null);
      return;
    }

    let cancelled = false;
    setSearchLoading(true);
    setSearchError(null);

    const timeoutId = window.setTimeout(async () => {
      try {
        const response = await apiGet<SecuritySummary[]>(
          `/api/securities/search?q=${encodeURIComponent(query)}&limit=8`,
          { headers: authHeaders },
        );
        if (!cancelled) {
          setSuggestions(response);
        }
      } catch (error) {
        if (!cancelled) {
          setSuggestions([]);
          setSearchError(
            error instanceof Error ? error.message : "Search failed",
          );
        }
      } finally {
        if (!cancelled) {
          setSearchLoading(false);
        }
      }
    }, 250);

    return () => {
      cancelled = true;
      window.clearTimeout(timeoutId);
    };
  }, [accessToken, authHeaders, searchQuery]);

  useEffect(() => {
    if (!accessToken) return;

    const requestBody = buildCalculationRequest(form);
    if (!requestBody) {
      setCalculation(null);
      setCalculationError(null);
      setCalculating(false);
      return;
    }

    let cancelled = false;

    const timeoutId = window.setTimeout(async () => {
      if (cancelled) {
        return;
      }

      void runCalculation(requestBody);
    }, 500);

    return () => {
      cancelled = true;
      window.clearTimeout(timeoutId);
    };
  }, [accessToken, form, runCalculation]);

  const isFloating = form.benchmarkType !== "";
  const loadTarget = selectedSearchSymbol || searchQuery.trim();
  const canCalculate = buildCalculationRequest(form) !== null;

  const resultRows: MetricTileData[] = [
    {
      label: "CY",
      value: formatPct(calculation?.cy),
      description: "Current annualized yield based on the current price.",
      formula: "CY = selected current-yield formula\nFixed: Annual Amount / Last Price\nFloating fallback: (Benchmark + Spread) x Par / Last Price",
    },
    {
      label: "CY Stripped",
      value: formatPct(calculation?.cy_stripped),
      description: "Yield based on the clean price after accrued dividend is removed.",
      formula: "CY Stripped = (Annual Distribution - Accumulated Dividend) / Last Stripped",
    },
    {
      label: "YTC Simple",
      value: formatPct(calculation?.ytc_simple),
      description: "Simple annualized return if the issue is called on the call date.",
      formula: "YTC Simple = ((Par - Last Price + Dividends Until Call) / Years Until Call) / Last Price",
    },
    {
      label: "YTC XIRR",
      value: formatPct(calculation?.ytc_xirr),
      description: "Date-accurate internal rate of return to the call date.",
      formula: "Solve r where:\nNPV = sum(CF_i / (1 + r)^((date_i - date_0) / 365)) = 0\nCash flows: purchase, dividends, par + final dividend at call",
    },
    {
      label: "YTM Simple",
      value: formatPct(calculation?.ytm_simple),
      description: "Simple annualized return if held until maturity.",
      formula: "YTM Simple = ((Par - Last Price + Dividends Until Maturity) / Years Until Maturity) / Last Price",
    },
    {
      label: "YTM XIRR",
      value: formatPct(calculation?.ytm_xirr),
      description: "Date-accurate internal rate of return to maturity.",
      formula: "Solve r where:\nNPV = sum(CF_i / (1 + r)^((date_i - date_0) / 365)) = 0\nCash flows: purchase, dividends, par + final dividend at maturity",
    },
    {
      label: "YT30",
      value: formatPct(calculation?.yt30),
      description: "Annualized 30-day yield using a 30-day redemption horizon.",
      formula: "YT30 = ((Par - Last Price + Dividend Until 30 Days) / (30 / 365.25)) / Last Price",
    },
    {
      label: "YTW",
      value: formatPct(calculation?.ytw),
      description: "Most conservative yield among the available scenarios.",
      formula: "YTW = min(YTC, YTM, YT30, CY)\nIgnore null values",
      accent: true,
    },
    {
      label: "Accumulated Div",
      value: formatPrice(calculation?.accumulated_dividend),
      description:
        "Dividend accrued from the last ex-date through today. Period length uses the next ex-date when known; otherwise defaults by frequency (e.g. 90 days quarterly, 30 monthly).",
      formula:
        "Accumulated Dividend = (Days since last ex / Days in period) x Per-Period Dividend",
    },
    {
      label: "Last Stripped",
      value: formatPrice(calculation?.last_stripped),
      description: "Clean price after subtracting accrued dividend from the last price.",
      formula: "Last Stripped = Last Price - Accumulated Dividend",
    },
    {
      label: "Par Stripped %",
      value: formatPct(calculation?.par_stripped_pct),
      description: "How the stripped price compares with par value.",
      formula: "Par Stripped % = (Last Stripped / Par) x 100",
    },
    {
      label: "Current Annual Amount",
      value: formatPrice(calculation?.current_annual_amount),
      description: "Annual cash income implied by the active coupon regime.",
      formula: "Fixed: Annual Amount = Par x Coupon / 100\nFloating: Current Annual Amount = Effective Rate x Par / 100",
    },
  ];

  const horizonRows: MetricTileData[] = [
    {
      label: "Dividends Until Call",
      value: formatPrice(calculation?.dividends_until_call),
      description: "Projected dividends from today until the call date.",
      formula: "Dividends Until Call = sum(projected dividend cash flows through call date)",
    },
    {
      label: "Years Until Call",
      value: formatYears(calculation?.years_until_call),
      description: "Time from today until the call date on a 365.25-day basis.",
      formula: "Years Until Call = (Call Date - Today) / 365.25",
    },
    {
      label: "Dividends Until Maturity",
      value: formatPrice(calculation?.dividends_until_maturity),
      description: "Projected dividends from today until maturity.",
      formula: "Dividends Until Maturity = sum(projected dividend cash flows through maturity date)",
    },
    {
      label: "Years Until Maturity",
      value: formatYears(calculation?.years_until_maturity),
      description: "Time from today until maturity on a 365.25-day basis.",
      formula: "Years Until Maturity = (Maturity Date - Today) / 365.25",
    },
  ];

  if (isFloating) {
    resultRows.push(
      {
        label: "Benchmark Rate",
        value: formatPct(calculation?.resolved_benchmark_rate),
        description: "Latest reference rate used for floating-rate calculations.",
        formula: "Benchmark Rate = latest rate for the selected benchmark",
      },
      {
        label: "Effective Rate",
        value: formatPct(calculation?.effective_rate),
        description: "Floating coupon after spread, ARRC, floor, and cap are applied.",
        formula: "Raw Rate = Benchmark + Spread + ARRC\nEffective Rate = clamp(Raw Rate, Floor, Cap)",
      },
    );
  }

  return (
    <PageShell variant="tool">
      <PageHeader
        title="Yield Calculator"
        subtitle="Enter preferred-stock terms manually or load a saved security, then watch CY, YTC, YTM, YT30, and YTW update live."
      />

      <div className="space-y-6">
        <Card className="p-5">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div className="relative w-full max-w-2xl">
              <FormField label="Load from Symbol" id="yield-symbol-search">
                <Input
                  id="yield-symbol-search"
                  type="search"
                  value={searchQuery}
                  onChange={(event) => {
                    setSearchQuery(event.target.value);
                    setSelectedSearchSymbol("");
                  }}
                  placeholder="Search by symbol or company name..."
                />
              </FormField>
              {searchLoading && (
                <p className="mt-2 text-xs text-[var(--ds-text-muted)]">Searching...</p>
              )}
              {suggestions.length > 0 && (
                <div className="absolute z-10 mt-2 max-h-72 w-full overflow-auto rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card)] shadow-lg">
                  {suggestions.map((item) => (
                    <button
                      key={item.symbol}
                      type="button"
                      onClick={() => {
                        setSearchQuery(item.symbol);
                        setSelectedSearchSymbol(item.symbol);
                        setSuggestions([]);
                      }}
                      className="flex w-full items-start justify-between gap-3 border-b border-[var(--ds-border-muted)] px-4 py-3 text-left last:border-b-0 hover:bg-[var(--ds-bg-card-elevated)]"
                    >
                      <span className="font-mono text-sm font-semibold text-[var(--ds-text-primary)]">
                        {item.symbol}
                      </span>
                      <span className="flex-1 text-right text-sm text-[var(--ds-text-secondary)]">
                        {item.company_name}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <Button
              variant="primary"
              size="lg"
              onClick={() => void loadSecurity(loadTarget)}
              disabled={!loadTarget || loadingSecurity}
              loading={loadingSecurity}
              loadingLabel="Loading..."
            >
              Load
            </Button>
          </div>

          {(searchError || loadError) && (
            <p className="mt-3 text-sm text-[var(--ds-status-error)]">
              {loadError ?? searchError}
            </p>
          )}

          {loadedSecurity && (
            <div className="mt-4 flex flex-wrap items-center gap-3 rounded-xl bg-[var(--ds-bg-card-elevated)] px-4 py-3 text-sm">
              <span className="font-mono font-semibold text-[var(--ds-text-primary)]">
                {loadedSecurity.symbol}
              </span>
              <span className="text-[var(--ds-text-secondary)]">{loadedSecurity.company_name}</span>
              <span className="rounded-full border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] px-2.5 py-1 text-xs font-medium text-[var(--ds-text-secondary)]">
                CY {formatPct(loadedSecurity.cy)}
              </span>
              <span className="rounded-full border border-[var(--ds-border-muted)] bg-[var(--ds-bg-card)] px-2.5 py-1 text-xs font-medium text-[var(--ds-text-secondary)]">
                YTW {formatPct(loadedSecurity.ytw)}
              </span>
              <Link
                href={`/security/${encodeURIComponent(loadedSecurity.symbol)}`}
                className="text-sm font-medium text-slate-900 dark:text-slate-100 hover:underline dark:hover:text-sky-300"
              >
                View {loadedSecurity.symbol} detail →
              </Link>
            </div>
          )}
        </Card>

        <div className="grid gap-6 lg:grid-cols-2 xl:grid-cols-[1.1fr_0.9fr]">
          <Card className="p-5">
            <h2 className="text-lg font-semibold text-[var(--ds-text-primary)]">Input Form</h2>
            <div className="mt-5 grid gap-4 md:grid-cols-2">
              <FormField label="Purchase Price" id="yield-last-price">
                <Input
                  id="yield-last-price"
                  value={form.lastPrice}
                  onChange={(event) => updateForm({ lastPrice: event.target.value })}
                  inputMode="decimal"
                />
              </FormField>

              <FormField label="Par Value" id="yield-par">
                <Input
                  id="yield-par"
                  value={form.par}
                  onChange={(event) => handleParChange(event.target.value)}
                  inputMode="decimal"
                />
              </FormField>

              <FormField label="Coupon Rate (%)" id="yield-coupon">
                <Input
                  id="yield-coupon"
                  value={form.coupon}
                  onChange={(event) => handleCouponChange(event.target.value)}
                  inputMode="decimal"
                />
              </FormField>

              <FormField label="Annual Amount" id="yield-annual-amount">
                <Input
                  id="yield-annual-amount"
                  value={form.annualAmount}
                  onChange={(event) => {
                    setAnnualAmountDirty(true);
                    updateForm({ annualAmount: event.target.value });
                  }}
                  inputMode="decimal"
                />
              </FormField>

              <FormField label="Frequency" id="yield-frequency">
                <Select
                  id="yield-frequency"
                  value={form.frequency}
                  onChange={(event) => updateForm({ frequency: event.target.value })}
                >
                  {FREQUENCY_OPTIONS.map((option) => (
                    <option key={option.value} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
              </FormField>

              <FormField label="Distribution Dates" id="yield-distribution-dates" className="md:col-span-2">
                <Input
                  id="yield-distribution-dates"
                  value={form.distributionDates}
                  onChange={(event) => updateForm({ distributionDates: event.target.value })}
                  placeholder="1/30, 4/30, 7/30 & 10/30"
                />
              </FormField>

              <FormField label="Call Date" id="yield-call-date">
                <Input
                  id="yield-call-date"
                  type="date"
                  value={form.callDate}
                  onChange={(event) => updateForm({ callDate: event.target.value })}
                />
              </FormField>

              <FormField label="Maturity Date" id="yield-maturity-date">
                <Input
                  id="yield-maturity-date"
                  type="date"
                  value={form.maturityDate}
                  onChange={(event) => updateForm({ maturityDate: event.target.value })}
                />
              </FormField>
            </div>

            <div className={`mt-6 rounded-2xl border p-4 ${isFloating ? "border-[var(--ds-status-info)] bg-[var(--ds-bg-card-elevated)]" : "border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)]"}`}>
              <div className="flex items-center justify-between gap-3">
                <h3 className="text-sm font-semibold text-[var(--ds-text-primary)]">Floating Rate</h3>
                <span className="text-xs text-[var(--ds-text-muted)]">
                  Manual mode uses the latest stored benchmark rate for the selected benchmark.
                </span>
              </div>

              <div className="mt-4 grid gap-4 md:grid-cols-2">
                <FormField label="Benchmark" id="yield-benchmark">
                  <Select
                    id="yield-benchmark"
                    value={form.benchmarkType}
                    onChange={(event) => {
                      updateForm({
                        benchmarkType: event.target.value,
                        benchmarkRate: "",
                        fiType: event.target.value ? (form.fiType || "Floating") : "Fixed",
                      });
                    }}
                  >
                    {BENCHMARK_OPTIONS.map((option) => (
                      <option key={option.value} value={option.value}>
                        {option.label}
                      </option>
                    ))}
                  </Select>
                </FormField>

                <FormField label="Spread / Fixed Rate (%)" id="yield-fixed-rate">
                  <Input
                    id="yield-fixed-rate"
                    value={form.fixedRate}
                    onChange={(event) => updateForm({ fixedRate: event.target.value })}
                    inputMode="decimal"
                    disabled={!isFloating}
                  />
                </FormField>

                <FormField label="ARRC (%)" id="yield-arrc">
                  <Input
                    id="yield-arrc"
                    value={form.arrcValue}
                    onChange={(event) => updateForm({ arrcValue: event.target.value })}
                    inputMode="decimal"
                    disabled={!isFloating}
                  />
                </FormField>

                <FormField label="Floor (%)" id="yield-min-rate">
                  <Input
                    id="yield-min-rate"
                    value={form.minRate}
                    onChange={(event) => updateForm({ minRate: event.target.value })}
                    inputMode="decimal"
                    disabled={!isFloating}
                  />
                </FormField>

                <FormField label="Cap (%)" id="yield-max-rate">
                  <Input
                    id="yield-max-rate"
                    value={form.maxRate}
                    onChange={(event) => updateForm({ maxRate: event.target.value })}
                    inputMode="decimal"
                    disabled={!isFloating}
                  />
                </FormField>

                <label className="flex items-center gap-3 rounded-xl border border-[var(--ds-border-default)] px-3 py-3">
                  <input
                    type="checkbox"
                    checked={form.isProRata}
                    onChange={(event) => updateForm({
                      isProRata: event.target.checked,
                      dayCountConvention: event.target.checked ? "actual/360" : "",
                    })}
                    disabled={!isFloating}
                    className="h-4 w-4 rounded border-[var(--ds-border-default)] text-[var(--ds-text-accent)] disabled:cursor-not-allowed"
                  />
                  <span className="text-sm font-medium text-[var(--ds-text-secondary)]">Pro Rata (Actual/360)</span>
                </label>
              </div>
            </div>
          </Card>

          <Card className="p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-semibold text-[var(--ds-text-primary)]">Results</h2>
              <div className="flex items-center gap-3">
                {calculating && (
                  <span className="text-sm text-[var(--ds-text-muted)]">Updating...</span>
                )}
                <Button
                  variant="primary"
                  size="md"
                  onClick={() => {
                    const requestBody = buildCalculationRequest(form);
                    if (!requestBody) return;
                    void runCalculation(requestBody);
                  }}
                  disabled={!canCalculate || calculating}
                  loading={calculating}
                  loadingLabel="Updating..."
                >
                  Recalculate
                </Button>
              </div>
            </div>

            {calculationError ? (
              <div className="mt-4 rounded-xl border border-[var(--ds-status-error)] bg-red-950/20 px-4 py-3 text-sm text-[var(--ds-status-error)]">
                {calculationError}
              </div>
            ) : (
              <div className="mt-5 grid gap-4 sm:grid-cols-2 md:grid-cols-3">
                {resultRows.map((row) => (
                  <StatDisplay key={row.label} label={row.label} value={row.value} />
                ))}
              </div>
            )}

            <div className="mt-5 grid gap-4 sm:grid-cols-2">
              {horizonRows.map((row) => (
                <StatDisplay key={row.label} label={row.label} value={row.value} />
              ))}
            </div>

            <div className="mt-5 rounded-xl border border-[var(--ds-border-default)] bg-[var(--ds-bg-card-elevated)] px-4 py-3 text-sm">
              <div className="flex flex-wrap items-center gap-3">
                <span className="font-semibold text-[var(--ds-text-primary)]">
                  Cash Flow Horizon:
                </span>
                <span className="text-[var(--ds-text-secondary)]">
                  {horizonLabel(calculation?.cash_flow_horizon)}
                </span>
                <span className="text-[var(--ds-text-muted)]">
                  Ends {formatDate(calculation?.cash_flow_end_date)}
                </span>
              </div>
            </div>
          </Card>
        </div>

        <Card className="p-5">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="text-lg font-semibold text-[var(--ds-text-primary)]">
                Projected Cash Flows
              </h2>
              <p className="mt-1 text-sm text-[var(--ds-text-muted)]">
                Running total for the selected redemption horizon.
              </p>
            </div>
          </div>

          <div className="overflow-x-auto">
          <Table className="mt-5" hoverable>
            <Table.Table>
              <Table.Head>
                <Table.Row>
                  <Table.HeaderCell>Date</Table.HeaderCell>
                  <Table.HeaderCell>Amount</Table.HeaderCell>
                  <Table.HeaderCell>Type</Table.HeaderCell>
                  <Table.HeaderCell>Running Total</Table.HeaderCell>
                </Table.Row>
              </Table.Head>
              <Table.Body>
                {(calculation?.cash_flows ?? []).length === 0 ? (
                  <Table.EmptyRow
                    message="Enter a purchase price to generate projected cash flows."
                    colSpan={4}
                  />
                ) : (
                  calculation?.cash_flows.map((flow, index) => {
                    const isOutflow = flow.amount < 0;
                    return (
                      <Table.Row key={`${flow.date}-${flow.type}-${index}`}>
                        <Table.Cell className="whitespace-nowrap">
                          {formatDate(flow.date)}
                        </Table.Cell>
                        <Table.Cell
                          className={`whitespace-nowrap font-medium ${
                            isOutflow
                              ? "text-[var(--ds-financial-loss)]"
                              : "text-[var(--ds-financial-gain)]"
                          }`}
                        >
                          {flow.amount < 0 ? "-" : "+"}
                          {formatPrice(Math.abs(flow.amount))}
                        </Table.Cell>
                        <Table.Cell className="whitespace-nowrap">
                          {titleCaseCashFlowType(flow.type)}
                        </Table.Cell>
                        <Table.Cell className="whitespace-nowrap">
                          {formatPrice(flow.running_total)}
                        </Table.Cell>
                      </Table.Row>
                    );
                  })
                )}
              </Table.Body>
              {calculation && calculation.cash_flows.length > 0 ? (
                <tfoot>
                  <Table.Row className="border-t border-[var(--ds-border-muted)] bg-[var(--ds-bg-card-elevated)] font-semibold">
                    <Table.Cell>Summary</Table.Cell>
                    <Table.Cell>{formatPrice(calculation.total_cash_flows)}</Table.Cell>
                    <Table.Cell className="text-[var(--ds-text-muted)]">Net Return</Table.Cell>
                    <Table.Cell>{formatPct(calculation.net_return_pct)}</Table.Cell>
                  </Table.Row>
                </tfoot>
              ) : null}
            </Table.Table>
          </Table>
          </div>
        </Card>
      </div>
    </PageShell>
  );
}

export default function YieldCalculatorPage() {
  const { isPro } = useSubscription();

  if (!isPro) {
    return (
      <PageShell variant="detail">
        <PaywallOverlay reason="free-tier" featureName="Yield Calculator" />
      </PageShell>
    );
  }

  return (
    <RequireAuth
      redirectPath="/yield-calculator"
      title="Yield Calculator"
      description="The yield calculator is reserved for logged-in users."
    >
      <YieldCalculatorPageContent />
    </RequireAuth>
  );
}
