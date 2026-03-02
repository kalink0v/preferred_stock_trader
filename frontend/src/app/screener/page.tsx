"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { AgGridReact } from "ag-grid-react";
import { AllCommunityModule } from "ag-grid-community";
import { AgGridProvider } from "ag-grid-react";
import type { CellClassParams, GridApi, RowClassParams } from "ag-grid-community";
import { apiGet } from "@/lib/apiClient";
import "ag-grid-community/styles/ag-grid.css";
import "ag-grid-community/styles/ag-theme-quartz.css";

// Step 10.9: 5 preset column views (using available columns; more columns added in later milestones)
const PRESETS = [
  {
    id: "overview",
    label: "Overview",
    columns: [
      "symbol",
      "company_name",
      "last",
      "change_pct",
      "cy",
      "ytw",
      "sector",
      "security_type",
      "exchange",
      "par",
      "call_date",
      "maturity_date",
    ],
  },
  {
    id: "yield",
    label: "Yield",
    columns: [
      "symbol",
      "last",
      "change_pct",
      "cy",
      "ytc_simple",
      "ytc_xirr",
      "ytc30",
      "dividends_until_call",
      "years_until_call",
      "ytm_simple",
      "ytm_xirr",
      "dividends_until_maturity",
      "years_until_maturity",
      "yt30",
      "dividends_until_30",
      "ytw",
      "accumulated_dividend",
      "last_stripped",
      "par_stripped_pct",
      "cy_stripped",
      "coupon",
      "par",
      "annual_amount",
      "frequency",
    ],
  },
  {
    id: "dividend",
    label: "Dividend",
    columns: [
      "symbol",
      "last",
      "ex_dividend",
      "days_to_ex_dividend",
      "dividend",
      "annual_amount",
      "distribution_dates",
      "frequency",
      "is_cumulative",
      "call_date",
      "maturity_date",
    ],
  },
  {
    id: "etf_exposure",
    label: "ETF Exposure",
    columns: ["symbol", "last", "change_pct", "sector"],
  },
  {
    id: "fundamentals",
    label: "Fundamentals",
    columns: [
      "symbol",
      "last",
      "par",
      "coupon",
      "annual_amount",
      "seniority",
      "security_type",
      "rate_type",
      "exchange",
      "frequency",
      "is_cumulative",
      "call_date",
      "maturity_date",
      "company_name",
    ],
  },
] as const;

// Step 10.10: localStorage key for saved screeners (no auth yet; API + user_id in later milestone)
const SAVED_SCREENERS_KEY = "preferred_stock_saved_screeners";

type SavedScreener = {
  id: string;
  name: string;
  filterConfig: object;
  columnState: object[];
  savedAt: string;
};

function loadSavedScreeners(): SavedScreener[] {
  try {
    const raw = localStorage.getItem(SAVED_SCREENERS_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function saveScreenerToList(config: SavedScreener): void {
  const list = loadSavedScreeners();
  const existing = list.findIndex((s) => s.id === config.id);
  const next = existing >= 0
    ? list.map((s, i) => (i === existing ? config : s))
    : [...list, config];
  localStorage.setItem(SAVED_SCREENERS_KEY, JSON.stringify(next));
}

function deleteScreenerFromList(id: string): void {
  const list = loadSavedScreeners().filter((s) => s.id !== id);
  localStorage.setItem(SAVED_SCREENERS_KEY, JSON.stringify(list));
}

// Flat list of columns for visibility panel (field = colId)
const ALL_COLUMNS: { field: string; headerName: string }[] = [
  { field: "symbol", headerName: "Symbol" },
  { field: "company_name", headerName: "Company Name" },
  { field: "last", headerName: "Last Price" },
  { field: "change_pct", headerName: "Change%" },
  { field: "cy", headerName: "CY" },
  { field: "ytc_simple", headerName: "YTC Simple" },
  { field: "ytc_xirr", headerName: "YTC XIRR" },
  { field: "ytc30", headerName: "YTC30" },
  { field: "dividends_until_call", headerName: "Div Until Call" },
  { field: "years_until_call", headerName: "Years Until Call" },
  { field: "ytm_simple", headerName: "YTM Simple" },
  { field: "ytm_xirr", headerName: "YTM XIRR" },
  { field: "dividends_until_maturity", headerName: "Div Until Maturity" },
  { field: "years_until_maturity", headerName: "Years Until Maturity" },
  { field: "yt30", headerName: "YT30" },
  { field: "dividends_until_30", headerName: "Div Until 30 Days" },
  { field: "ytw", headerName: "YTW" },
  { field: "ex_dividend", headerName: "Ex-Dividend" },
  { field: "days_to_ex_dividend", headerName: "Days to Ex-Dividend" },
  { field: "dividend", headerName: "Dividend" },
  { field: "accumulated_dividend", headerName: "Accumulated Dividend" },
  { field: "last_stripped", headerName: "Last Stripped" },
  { field: "par_stripped_pct", headerName: "Par Stripped %" },
  { field: "cy_stripped", headerName: "CY Stripped" },
  { field: "coupon", headerName: "Coupon" },
  { field: "par", headerName: "Par" },
  { field: "annual_amount", headerName: "Annual Amount" },
  { field: "sector", headerName: "Sector" },
  { field: "security_type", headerName: "Security Type" },
  { field: "rate_type", headerName: "Rate Type" },
  { field: "exchange", headerName: "Exchange" },
  { field: "distribution_dates", headerName: "Distribution Dates" },
  { field: "frequency", headerName: "Frequency" },
  { field: "is_cumulative", headerName: "Is Cumulative" },
  { field: "call_date", headerName: "Call Date" },
  { field: "maturity_date", headerName: "Maturity Date" },
  { field: "seniority", headerName: "Seniority" },
];

type Security = {
  id: number;
  symbol: string;
  company_name: string;
  par: number | null;
  coupon: number | null;
  annual_amount: number | null;
  security_type: string | null;
  rate_type: string | null;
  exchange: string | null;
  sector: string | null;
  is_cumulative: boolean;
  distribution_dates: string | null;
  frequency: number | null;
  call_date: string | null;
  maturity_date: string | null;
  seniority: string | null;
  last: number | null;
  change_pct: number | null;
  price_stale: boolean;
  cy: number | null;  // Step 11.5: Current Yield
  ytc_simple: number | null; // Step 13.11
  ytc_xirr: number | null; // Step 13.11
  ytc30: number | null; // Step 13.11
  dividends_until_call: number | null; // Step 13.10
  years_until_call: number | null; // Step 13.10
  ytm_simple: number | null; // Step 13.11
  ytm_xirr: number | null; // Step 13.11
  dividends_until_maturity: number | null; // Step 13.10
  years_until_maturity: number | null; // Step 13.10
  yt30: number | null; // Step 15.7
  dividends_until_30: number | null; // Step 15.7
  ytw: number | null; // Step 15.7
  ex_dividend: string | null; // Step 19.4
  days_to_ex_dividend: number | null; // Step 19.4
  dividend: number | null; // Step 19.4
  accumulated_dividend: number | null;  // Step 12.7
  last_stripped: number | null;  // Step 12.7
  par_stripped_pct: number | null;  // Step 12.7
  cy_stripped: number | null;  // Step 12.7
};

type SortKey = keyof Security;
type SortOrder = "asc" | "desc";

type PaginatedResponse = {
  total: number;
  page: number;
  limit: number;
  pages: number;
  data: Security[];
};

// Step 10.4: Column grouping headers (ID, Price, Fundamentals)
const COLUMN_DEFS = [
  {
    headerName: "ID",
    children: [
      {
        colId: "symbol",
        field: "symbol" as const,
        headerName: "Symbol",
        flex: 1,
        minWidth: 90,
        cellClass: (p: CellClassParams<Security>) =>
          p.data?.price_stale ? "text-red-400 font-semibold" : "",
      },
      {
        colId: "company_name",
        field: "company_name" as const,
        headerName: "Company Name",
        flex: 2,
        minWidth: 180,
      },
    ],
  },
  {
    headerName: "Price",
    children: [
      {
        colId: "last",
        field: "last" as const,
        headerName: "Last Price",
        flex: 1,
        minWidth: 100,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "change_pct",
        field: "change_pct" as const,
        headerName: "Change%",
        flex: 1,
        minWidth: 90,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
        cellClass: (p: { value: number | null }) =>
          p.value != null
            ? p.value >= 0
              ? "text-green-400"
              : "text-red-400"
            : "",
      },
      {
        colId: "cy",
        field: "cy" as const,
        headerName: "CY",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "ytw",
        field: "ytw" as const,
        headerName: "YTW",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "accumulated_dividend",
        field: "accumulated_dividend" as const,
        headerName: "Accumulated Dividend",
        flex: 1,
        minWidth: 120,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
      {
        colId: "last_stripped",
        field: "last_stripped" as const,
        headerName: "Last Stripped",
        flex: 1,
        minWidth: 100,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "par_stripped_pct",
        field: "par_stripped_pct" as const,
        headerName: "Par Stripped %",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "cy_stripped",
        field: "cy_stripped" as const,
        headerName: "CY Stripped",
        flex: 1,
        minWidth: 100,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
    ],
  },
  {
    headerName: "YTC / YTM",
    children: [
      {
        colId: "ytc_simple",
        field: "ytc_simple" as const,
        headerName: "YTC Simple",
        headerTooltip:
          "Simple Yield to Call: ((Par - Last + Dividends Until Call) / Years Until Call) / Last × 100.",
        flex: 1,
        minWidth: 105,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "ytc_xirr",
        field: "ytc_xirr" as const,
        headerName: "YTC XIRR",
        headerTooltip:
          "Yield to Call using XIRR from dated cash flows: purchase, projected dividends, and redemption at call.",
        flex: 1,
        minWidth: 100,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "ytc30",
        field: "ytc30" as const,
        headerName: "YTC30",
        headerTooltip:
          "30-day raw return (non-annualized): assumes redemption at par in 30 days and includes projected dividends/accrual to that date.",
        flex: 1,
        minWidth: 90,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "dividends_until_call",
        field: "dividends_until_call" as const,
        headerName: "Div Until Call",
        headerTooltip:
          "Total projected dividends from today to call date based on distribution schedule and per-period dividend.",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
      {
        colId: "years_until_call",
        field: "years_until_call" as const,
        headerName: "Years Until Call",
        headerTooltip:
          "Fractional years between today and call date: (Call Date - Today) / 365.25.",
        flex: 1,
        minWidth: 120,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
      {
        colId: "ytm_simple",
        field: "ytm_simple" as const,
        headerName: "YTM Simple",
        headerTooltip:
          "Simple Yield to Maturity: ((Par - Last + Dividends Until Maturity) / Years Until Maturity) / Last × 100.",
        flex: 1,
        minWidth: 105,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "ytm_xirr",
        field: "ytm_xirr" as const,
        headerName: "YTM XIRR",
        headerTooltip:
          "Yield to Maturity using XIRR from dated cash flows to maturity: purchase, projected dividends, and redemption at par.",
        flex: 1,
        minWidth: 100,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "dividends_until_maturity",
        field: "dividends_until_maturity" as const,
        headerName: "Div Until Maturity",
        headerTooltip:
          "Total projected dividends from today to maturity date based on distribution schedule and per-period dividend.",
        flex: 1,
        minWidth: 130,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
      {
        colId: "years_until_maturity",
        field: "years_until_maturity" as const,
        headerName: "Years Until Maturity",
        headerTooltip:
          "Fractional years between today and maturity date: (Maturity Date - Today) / 365.25.",
        flex: 1,
        minWidth: 135,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
      {
        colId: "yt30",
        field: "yt30" as const,
        headerName: "YT30",
        headerTooltip:
          "Annualized 30-day yield: ((Par - Last + Dividends Until 30 Days) / (30 / 365.25)) / Last × 100.",
        flex: 1,
        minWidth: 90,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "dividends_until_30",
        field: "dividends_until_30" as const,
        headerName: "Div Until 30 Days",
        headerTooltip:
          "Total projected dividends over the next 30 days, including final full/pro-rated redemption-date dividend.",
        flex: 1,
        minWidth: 130,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
    ],
  },
  {
    headerName: "Dividend",
    children: [
      {
        colId: "ex_dividend",
        field: "ex_dividend" as const,
        headerName: "Ex-Dividend",
        flex: 1,
        minWidth: 115,
        valueFormatter: (p: { value: string | null }) => p.value ?? "—",
      },
      {
        colId: "days_to_ex_dividend",
        field: "days_to_ex_dividend" as const,
        headerName: "Days to Ex-Dividend",
        flex: 1,
        minWidth: 145,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? String(p.value) : "—",
      },
      {
        colId: "dividend",
        field: "dividend" as const,
        headerName: "Dividend",
        flex: 1,
        minWidth: 95,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
    ],
  },
  {
    headerName: "Fundamentals",
    children: [
      {
        colId: "coupon",
        field: "coupon" as const,
        headerName: "Coupon",
        flex: 1,
        minWidth: 90,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "par",
        field: "par" as const,
        headerName: "Par",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "annual_amount",
        field: "annual_amount" as const,
        headerName: "Annual Amount",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "sector",
        field: "sector" as const,
        headerName: "Sector",
        flex: 1,
        minWidth: 120,
      },
      {
        colId: "security_type",
        field: "security_type" as const,
        headerName: "Security Type",
        flex: 1,
        minWidth: 110,
      },
      {
        colId: "rate_type",
        field: "rate_type" as const,
        headerName: "Rate Type",
        flex: 1,
        minWidth: 100,
      },
      {
        colId: "exchange",
        field: "exchange" as const,
        headerName: "Exchange",
        flex: 1,
        minWidth: 90,
      },
      {
        colId: "distribution_dates",
        field: "distribution_dates" as const,
        headerName: "Distribution Dates",
        flex: 1,
        minWidth: 150,
      },
      {
        colId: "frequency",
        field: "frequency" as const,
        headerName: "Frequency",
        flex: 1,
        minWidth: 90,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? String(p.value) : "—",
      },
      {
        colId: "is_cumulative",
        field: "is_cumulative" as const,
        headerName: "Is Cumulative",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: boolean }) => (p.value ? "Yes" : "No"),
      },
      {
        colId: "call_date",
        field: "call_date" as const,
        headerName: "Call Date",
        flex: 1,
        minWidth: 100,
      },
      {
        colId: "maturity_date",
        field: "maturity_date" as const,
        headerName: "Maturity Date",
        flex: 1,
        minWidth: 110,
      },
      {
        colId: "seniority",
        field: "seniority" as const,
        headerName: "Seniority",
        flex: 1,
        minWidth: 100,
      },
    ],
  },
];

function buildSecuritiesUrl(
  page: number,
  limit: number,
  sort: string,
  order: string,
  search: string | null,
  filterModel: object | null
): string {
  const params = new URLSearchParams();
  params.set("page", String(page));
  params.set("limit", String(limit));
  params.set("sort", sort);
  params.set("order", order);
  if (search && search.trim()) params.set("search", search.trim());
  if (filterModel && Object.keys(filterModel).length > 0) {
    params.set("filter", JSON.stringify(filterModel));
  }
  return `/api/securities?${params.toString()}`;
}

export default function ScreenerPage() {
  const [securities, setSecurities] = useState<Security[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sortColumn, setSortColumn] = useState<string>("symbol");
  const [sortOrder, setSortOrder] = useState<SortOrder>("asc");
  const [searchQuery, setSearchQuery] = useState("");
  const [searchInput, setSearchInput] = useState("");
  const [filterModel, setFilterModel] = useState<object | null>(null);
  const [page, setPage] = useState(1);
  const [columnPanelOpen, setColumnPanelOpen] = useState(false);
  const [presetId, setPresetId] = useState<string>("overview");
  const [presetDropdownOpen, setPresetDropdownOpen] = useState(false);
  const [loadDropdownOpen, setLoadDropdownOpen] = useState(false);
  const [savedScreeners, setSavedScreeners] = useState<SavedScreener[]>([]);
  const [columnVisibilityVersion, setColumnVisibilityVersion] = useState(0);
  const gridApiRef = useRef<GridApi<Security> | null>(null);
  const searchDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const filterDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(1);
  const limit = 50;
  const staleVisibleCount = securities.filter((row) => row.price_stale).length;

  const fetchSecurities = useCallback(() => {
    setLoading(true);
    const url = buildSecuritiesUrl(
      page,
      limit,
      sortColumn,
      sortOrder,
      searchQuery || null,
      filterModel
    );
    apiGet<PaginatedResponse>(url)
      .then((res) => {
        setSecurities(res.data);
        setTotal(res.total);
        setPages(res.pages);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [page, limit, sortColumn, sortOrder, searchQuery, filterModel]);

  useEffect(() => {
    fetchSecurities();
  }, [fetchSecurities]);

  useEffect(() => {
    setSavedScreeners(loadSavedScreeners());
  }, [loadDropdownOpen]);

  useEffect(() => {
    return () => {
      if (searchDebounceRef.current) clearTimeout(searchDebounceRef.current);
      if (filterDebounceRef.current) clearTimeout(filterDebounceRef.current);
    };
  }, []);

  const handleFilterChanged = useCallback(
    (e: { api: { getFilterModel: () => object } }) => {
      if (filterDebounceRef.current) clearTimeout(filterDebounceRef.current);
      filterDebounceRef.current = setTimeout(() => {
        const model = e.api.getFilterModel();
        setFilterModel(Object.keys(model).length > 0 ? model : null);
        setPage(1);
      }, 300);
    },
    []
  );

  const handleSortChanged = useCallback(
    (e: { api: { getColumnState: () => { colId: string; sort?: string | null }[] } }) => {
      const state = e.api.getColumnState();
      const sorted = state.find((c) => c.sort);
      if (sorted?.colId && sorted.sort) {
        setSortColumn(sorted.colId);
        setSortOrder((sorted.sort === "asc" ? "asc" : "desc") as SortOrder);
        setPage(1);
      }
    },
    []
  );

  const handleGridReady = useCallback((e: { api: GridApi<Security> }) => {
    gridApiRef.current = e.api;
    // Apply default preset (Overview) on first load
    const preset = PRESETS[0];
    const state = e.api.getColumnState();
    const visibleSet = new Set<string>(preset.columns);
    const newState = state.map((c) => ({
      ...c,
      hide: !visibleSet.has(String(c.colId)),
    }));
    e.api.applyColumnState({ state: newState });
  }, []);

  const applyPreset = useCallback(
    (preset: (typeof PRESETS)[number]) => {
      const api = gridApiRef.current;
      if (!api) return;
      const state = api.getColumnState();
      const visibleSet = new Set<string>(preset.columns);
      const newState = state.map((c) => ({
        ...c,
        hide: !visibleSet.has(String(c.colId)),
      }));
      api.applyColumnState({ state: newState });
      setPresetId(preset.id);
      setColumnVisibilityVersion((v) => v + 1);
    },
    []
  );

  const handleColumnVisibilityChange = useCallback(
    (colId: string, visible: boolean) => {
      const api = gridApiRef.current;
      if (!api) return;
      api.setColumnsVisible([colId], visible);
      setPresetId("custom"); // User customized, no longer a preset
      setColumnVisibilityVersion((v) => v + 1); // Force re-render to update checkboxes, keep panel open
    },
    []
  );

  const getColumnVisibility = useCallback((colId: string): boolean => {
    const api = gridApiRef.current;
    if (!api) return true;
    const col = api.getColumn(colId);
    return col ? col.isVisible() : true;
  }, []);

  const handleSaveScreener = useCallback(() => {
    const api = gridApiRef.current;
    if (!api) return;
    const name = window.prompt("Name for this screener:", "My Screener");
    if (!name?.trim()) return;
    const filterConfig = api.getFilterModel();
    const columnState = api.getColumnState();
    const config: SavedScreener = {
      id: crypto.randomUUID(),
      name: name.trim(),
      filterConfig: filterConfig || {},
      columnState: columnState || [],
      savedAt: new Date().toISOString(),
    };
    saveScreenerToList(config);
    setSavedScreeners(loadSavedScreeners());
  }, []);

  const handleLoadScreener = useCallback(
    (config: SavedScreener) => {
      const api = gridApiRef.current;
      if (!api) return;
      const hasFilters = Object.keys(config.filterConfig).length > 0;
      setFilterModel(hasFilters ? config.filterConfig : null);
      if (config.columnState.length > 0) {
        // eslint-disable-next-line @typescript-eslint/no-explicit-any
        api.applyColumnState({ state: config.columnState as any });
      }
      api.setFilterModel(config.filterConfig as object);
      const sorted = (config.columnState as { colId: string; sort?: string }[]).find(
        (c) => c.sort
      );
      if (sorted?.colId && sorted.sort) {
        setSortColumn(sorted.colId);
        setSortOrder((sorted.sort === "asc" ? "asc" : "desc") as SortOrder);
      }
      setPage(1);
      setPresetId("custom");
      setColumnVisibilityVersion((v) => v + 1);
      setLoadDropdownOpen(false);
    },
    []
  );

  const handleDeleteScreener = useCallback(
    (e: React.MouseEvent, id: string) => {
      e.stopPropagation();
      deleteScreenerFromList(id);
      setSavedScreeners(loadSavedScreeners());
    },
    []
  );

  const handleSearchInput = (value: string) => {
    setSearchInput(value);
    if (searchDebounceRef.current) clearTimeout(searchDebounceRef.current);
    searchDebounceRef.current = setTimeout(() => {
      setSearchQuery(value);
      setPage(1);
    }, 400);
  };

  if (loading && securities.length === 0)
    return <main className="p-6 text-slate-300">Loading...</main>;
  if (error)
    return <main className="p-6 text-red-400">Error: {error}</main>;

  return (
    <main className="p-6">
      <h1 className="mb-6 text-2xl font-bold">Screener</h1>
      <div className="mb-4 flex flex-wrap items-center gap-4">
        <input
          type="search"
          placeholder="Search by symbol or company name..."
          value={searchInput}
          onChange={(e) => handleSearchInput(e.target.value)}
          className="w-full max-w-md rounded-lg border border-slate-600 bg-slate-800 px-4 py-2 text-slate-200 placeholder-slate-500 focus:border-slate-500 focus:outline-none focus:ring-1 focus:ring-slate-500"
          aria-label="Search securities by symbol or company name"
        />
        <div className="relative">
          <button
            type="button"
            onClick={() => setPresetDropdownOpen((o) => !o)}
            className="flex items-center gap-1 rounded-lg border border-slate-600 bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700 focus:outline-none focus:ring-1 focus:ring-slate-500"
            aria-expanded={presetDropdownOpen}
            aria-haspopup="listbox"
          >
            <span>Preset:</span>
            <span>
              {presetId === "custom"
                ? "Custom"
                : PRESETS.find((p) => p.id === presetId)?.label ?? "Overview"}
            </span>
            <span className="text-slate-400">▾</span>
          </button>
          {presetDropdownOpen && (
            <>
              <div
                className="fixed inset-0 z-10"
                aria-hidden="true"
                onClick={() => setPresetDropdownOpen(false)}
              />
              <ul
                className="absolute left-0 top-full z-20 mt-1 min-w-[10rem] rounded-lg border border-slate-600 bg-slate-800 py-1 shadow-lg"
                role="listbox"
              >
                {PRESETS.map((preset) => (
                  <li
                    key={preset.id}
                    role="option"
                    aria-selected={presetId === preset.id}
                    onClick={() => {
                      applyPreset(preset);
                      setPresetDropdownOpen(false);
                    }}
                    className={`cursor-pointer px-4 py-2 text-sm hover:bg-slate-700 ${
                      presetId === preset.id
                        ? "bg-slate-700 text-white"
                        : "text-slate-200"
                    }`}
                  >
                    {preset.label}
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
        <button
          type="button"
          onClick={handleSaveScreener}
          className="rounded-lg border border-slate-600 bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700 focus:outline-none focus:ring-1 focus:ring-slate-500"
          title="Save current filters, columns, and sort"
        >
          Save Screener
        </button>
        <div className="relative">
          <button
            type="button"
            onClick={() => setLoadDropdownOpen((o) => !o)}
            className="flex items-center gap-1 rounded-lg border border-slate-600 bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700 focus:outline-none focus:ring-1 focus:ring-slate-500"
            aria-expanded={loadDropdownOpen}
            aria-haspopup="listbox"
          >
            <span>Load Saved</span>
            <span className="text-slate-400">▾</span>
          </button>
          {loadDropdownOpen && (
            <>
              <div
                className="fixed inset-0 z-10"
                aria-hidden="true"
                onClick={() => setLoadDropdownOpen(false)}
              />
              <ul
                className="absolute left-0 top-full z-20 mt-1 min-w-[12rem] max-h-60 overflow-y-auto rounded-lg border border-slate-600 bg-slate-800 py-1 shadow-lg"
                role="listbox"
              >
                {savedScreeners.length === 0 ? (
                  <li className="px-4 py-3 text-sm text-slate-200">
                    No saved screeners
                  </li>
                ) : (
                  savedScreeners.map((s) => (
                    <li
                      key={s.id}
                      role="option"
                      onClick={() => handleLoadScreener(s)}
                      className="group flex cursor-pointer items-center justify-between px-4 py-2 text-sm text-slate-200 hover:bg-slate-700"
                    >
                      <span>{s.name}</span>
                      <button
                        type="button"
                        onClick={(e) => handleDeleteScreener(e, s.id)}
                        className="rounded px-1 text-slate-400 opacity-0 hover:bg-slate-600 hover:text-red-400 group-hover:opacity-100"
                        aria-label={`Delete ${s.name}`}
                      >
                        ×
                      </button>
                    </li>
                  ))
                )}
              </ul>
            </>
          )}
        </div>
        <div className="relative">
          <button
            type="button"
            onClick={() => setColumnPanelOpen((o) => !o)}
            className="rounded-lg border border-slate-600 bg-slate-800 px-4 py-2 text-sm text-slate-200 hover:bg-slate-700 focus:outline-none focus:ring-1 focus:ring-slate-500"
            aria-expanded={columnPanelOpen}
            aria-haspopup="true"
          >
            Columns
          </button>
          {columnPanelOpen && (
            <>
              <div
                className="fixed inset-0 z-10"
                aria-hidden="true"
                onClick={() => setColumnPanelOpen(false)}
              />
              <div className="absolute right-0 top-full z-20 mt-1 max-h-80 w-56 overflow-y-auto rounded-lg border border-slate-600 bg-slate-800 p-3 shadow-lg">
                <p className="mb-2 text-xs font-semibold uppercase text-slate-400">
                  Show / Hide columns
                </p>
                <div className="flex flex-col gap-1">
                  {ALL_COLUMNS.map((col) => (
                    <label
                      key={col.field}
                      className="flex cursor-pointer items-center gap-2 rounded px-2 py-1 text-sm text-slate-200 hover:bg-slate-700"
                    >
                      <input
                        type="checkbox"
                        checked={getColumnVisibility(col.field)}
                        onChange={(e) =>
                          handleColumnVisibilityChange(
                            col.field,
                            e.target.checked
                          )
                        }
                        className="h-4 w-4 rounded border-slate-600 bg-slate-700 text-slate-600 focus:ring-slate-500"
                      />
                      <span>{col.headerName}</span>
                    </label>
                  ))}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
      <AgGridProvider modules={[AllCommunityModule]}>
        <div
          className="ag-theme-quartz"
          style={{ height: 400, width: "100%" }}
        >
          <AgGridReact<Security>
            theme="legacy"
            columnDefs={COLUMN_DEFS}
            rowData={securities}
            rowClassRules={{
              "bg-red-950/20": (params: RowClassParams<Security>) =>
                Boolean(params.data?.price_stale),
            }}
            onGridReady={handleGridReady}
            onSortChanged={handleSortChanged}
            onFilterChanged={handleFilterChanged}
            defaultColDef={{
              sortable: true,
              filter: true,
            }}
            suppressCellFocus={true}
            domLayout="normal"
          />
        </div>
      </AgGridProvider>
      <p className="mt-3 text-sm text-slate-400">
        <span className="font-semibold text-red-400">Red symbol/row</span> means the ticker was not
        updated in the latest FMP fetch cycle and may show stale price data.
        {staleVisibleCount > 0 ? ` (${staleVisibleCount} on this page)` : ""}
      </p>
      <div className="mt-4 flex items-center justify-between text-sm text-slate-400">
        <span>
          Showing {(page - 1) * limit + 1}–
          {Math.min(page * limit, total)} of {total}
        </span>
        <div className="flex gap-2">
          <button
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            disabled={page <= 1 || loading}
            className="rounded px-3 py-1 text-slate-300 hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Previous
          </button>
          <span className="px-2 py-1">
            Page {page} of {pages}
          </span>
          <button
            onClick={() => setPage((p) => Math.min(pages, p + 1))}
            disabled={page >= pages || loading}
            className="rounded px-3 py-1 text-slate-300 hover:bg-slate-700 disabled:cursor-not-allowed disabled:opacity-50"
          >
            Next
          </button>
        </div>
      </div>
    </main>
  );
}
