"use client";

import {
  Badge,
  Button,
  Card,
  Input,
  PageHeader,
  PageShell,
} from "@/components/ui";
import Link from "next/link";
import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { AgGridReact } from "ag-grid-react";
import { AllCommunityModule } from "ag-grid-community";
import { AgGridProvider } from "ag-grid-react";
import type { CellClassParams, GridApi, RowClassParams } from "ag-grid-community";
import { apiGet, buildAuthHeaders } from "@/lib/apiClient";
import "ag-grid-community/styles/ag-grid.css";
import "ag-grid-community/styles/ag-theme-quartz.css";
import { useSubscription } from "@/hooks/useSubscription";
import { useSession } from "next-auth/react";
import ScreenerPaywallBanner from "@/components/ScreenerPaywallBanner";
import PaywallOverlay from "@/components/PaywallOverlay";

type Preset = {
  id: string;
  label: string;
  description: string;
  columns: string[];
  sortColId: string;
  sortOrder: "asc" | "desc";
  // AG Grid filter model applied when the preset is selected; null = clear all filters
  filterModel: Record<string, unknown> | null;
};

const PRESETS: Preset[] = [
  {
    id: "overview",
    label: "Overview",
    description: "Default view across the full universe",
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
    sortColId: "symbol",
    sortOrder: "asc",
    filterModel: null,
  },
  {
    id: "income",
    label: "Income",
    description: "Highest current yield — income-focused",
    columns: [
      "symbol",
      "last",
      "cy",
      "cy_stripped",
      "annual_amount",
      "current_annual_amount",
      "coupon",
      "par",
      "is_cumulative",
      "frequency",
      "ex_dividend",
      "days_to_ex_dividend",
    ],
    sortColId: "cy",
    sortOrder: "desc",
    filterModel: null,
  },
  {
    id: "yield_analysis",
    label: "Yield Analysis",
    description: "Full yield suite — CY, YTC, YTM, YTW, YT30",
    columns: [
      "symbol",
      "last",
      "cy",
      "ytc_xirr",
      "ytm_xirr",
      "ytw",
      "yt30",
      "coupon",
      "par",
      "call_date",
      "maturity_date",
      "years_until_call",
      "years_until_maturity",
    ],
    sortColId: "ytw",
    sortOrder: "desc",
    filterModel: null,
  },
  {
    id: "call_risk",
    label: "Call Risk",
    description: "Near-term call events sorted by call date",
    columns: [
      "symbol",
      "last",
      "par",
      "cy",
      "ytc_xirr",
      "ytc30",
      "years_until_call",
      "call_date",
      "dividends_until_call",
      "par_stripped_pct",
    ],
    sortColId: "years_until_call",
    sortOrder: "asc",
    // Only show securities that have a call date
    filterModel: {
      call_date: { filterType: "text", type: "notBlank" },
    },
  },
  {
    id: "discount",
    label: "Discount / Premium",
    description: "Value screen — price vs par (stripped)",
    columns: [
      "symbol",
      "last",
      "par",
      "par_stripped_pct",
      "last_stripped",
      "cy_stripped",
      "cy",
      "ytw",
      "coupon",
      "seniority",
    ],
    sortColId: "par_stripped_pct",
    sortOrder: "asc",
    filterModel: null,
  },
  {
    id: "dividend_calendar",
    label: "Dividend Calendar",
    description: "Upcoming ex-dates sorted chronologically",
    columns: [
      "symbol",
      "last",
      "ex_dividend",
      "days_to_ex_dividend",
      "dividend",
      "accumulated_dividend",
      "annual_amount",
      "frequency",
      "is_cumulative",
      "call_date",
    ],
    sortColId: "days_to_ex_dividend",
    sortOrder: "asc",
    // Only rows with an upcoming ex-dividend date
    filterModel: {
      ex_dividend: { filterType: "text", type: "notBlank" },
    },
  },
  {
    id: "etf_exposure",
    label: "ETF Exposure",
    description: "ETF holdings and passive flow analysis",
    columns: [
      "symbol",
      "last",
      "change_pct",
      "issue_size",
      "market_cap",
      "etf_pff",
      "etf_pff_pct",
      "etf_pgx",
      "etf_pgx_pct",
      "etf_pffd",
      "etf_pffd_pct",
      "etf_fpe",
      "etf_fpe_pct",
      "etf_pffa",
      "etf_pffa_pct",
      "etf_volume_pct",
    ],
    sortColId: "etf_pff_pct",
    sortOrder: "desc",
    filterModel: null,
  },
  {
    id: "floating_rate",
    label: "Floating Rate",
    description: "Floating / fixed-to-float — rate-sensitive",
    columns: [
      "symbol",
      "last",
      "cy",
      "rate_type",
      "benchmark_type",
      "benchmark_rate",
      "fixed_rate",
      "arrc_value",
      "min_rate",
      "max_rate",
      "coupon",
      "par",
      "current_annual_amount",
      "call_date",
    ],
    sortColId: "benchmark_rate",
    sortOrder: "desc",
    filterModel: {
      rate_type: {
        filterType: "text",
        operator: "OR",
        conditions: [
          { filterType: "text", type: "contains", filter: "Float" },
          { filterType: "text", type: "contains", filter: "float" },
        ],
      },
    },
  },
  {
    id: "credit_quality",
    label: "Credit Quality",
    description: "Credit ratings with yield — find IG at attractive yields",
    columns: [
      "symbol",
      "last",
      "cy",
      "ytw",
      "sp_rating",
      "sp_outlook",
      "moodys_rating",
      "moodys_outlook",
      "fitch_rating",
      "seniority",
      "is_cumulative",
      "sector",
      "maturity_date",
    ],
    sortColId: "sp_rating",
    sortOrder: "asc",
    filterModel: null,
  },
  {
    id: "baby_bonds",
    label: "Baby Bonds",
    description: "Exchange-Traded Debt (ETD) — $25 par, maturity date, bond-like",
    columns: [
      "symbol",
      "company_name",
      "last",
      "par",
      "cy",
      "ytm_xirr",
      "ytw",
      "coupon",
      "maturity_date",
      "years_until_maturity",
      "seniority",
      "exchange",
      "is_tax_deductible",
    ],
    sortColId: "ytm_xirr",
    sortOrder: "desc",
    filterModel: {
      fi_type: { filterType: "text", type: "equals", filter: "ETD" },
    },
  },
];

// Quick filters: client-side AG Grid filter models applied as dismissible chips.
// Filters with an `externalTest` function use AG Grid's external filter API
// (isExternalFilterPresent / doesExternalFilterPass) instead of setFilterModel,
// which allows arbitrary cross-column JS logic that the column filter model cannot express.
type QuickFilter = {
  id: string;
  label: string;
  description: string;
  // Standard AG Grid column filter model — used when externalTest is absent.
  filterModel: Record<string, unknown>;
  // Optional: JS predicate run against each row for cross-column or computed logic.
  externalTest?: (row: Security) => boolean;
};

const QUICK_FILTERS: QuickFilter[] = [
  {
    id: "fixed_rate",
    label: "Fixed Rate",
    description: "Fixed coupon only",
    filterModel: {
      rate_type: {
        filterType: "text",
        operator: "OR",
        conditions: [
          { filterType: "text", type: "contains", filter: "Fix" },
          { filterType: "text", type: "contains", filter: "fixed" },
        ],
      },
    },
  },
  {
    id: "floating",
    label: "Floating / FTF",
    description: "Floating and fixed-to-float",
    filterModel: {
      rate_type: {
        filterType: "text",
        operator: "OR",
        conditions: [
          { filterType: "text", type: "contains", filter: "Float" },
          { filterType: "text", type: "contains", filter: "float" },
        ],
      },
    },
  },
  {
    id: "baby_bonds",
    label: "Baby Bonds",
    description: "Exchange-Traded Debt (ETD) — fi_type = ETD",
    filterModel: {
      fi_type: { filterType: "text", type: "equals", filter: "ETD" },
    },
  },
  {
    id: "preferred_only",
    label: "Preferred Stock",
    description: "Preferred stock only — excludes baby bonds",
    filterModel: {
      security_type: { filterType: "text", type: "contains", filter: "Preferred" },
    },
  },
  {
    id: "callable_now",
    label: "Callable Now",
    description: "Call date is in the past — issuer may redeem at any time",
    // AG Grid text filters don't support lessThan, so we use the external
    // filter API to compare the ISO date string directly against today.
    filterModel: {},
    externalTest: (row: Security) => {
      if (!row.call_date) return false;
      return row.call_date < new Date().toISOString().slice(0, 10);
    },
  },
  {
    id: "near_call",
    label: "Near Call (≤1yr)",
    description: "Call date within 12 months",
    filterModel: {
      years_until_call: {
        filterType: "number",
        operator: "AND",
        conditions: [
          { filterType: "number", type: "greaterThan", filter: 0 },
          { filterType: "number", type: "lessThanOrEqual", filter: 1 },
        ],
      },
    },
  },
  {
    id: "cumulative",
    label: "Cumulative",
    description: "Cumulative dividend preferred",
    filterModel: {
      is_cumulative: { filterType: "text", type: "equals", filter: "Yes" },
    },
  },
  {
    id: "nyse",
    label: "NYSE Listed",
    description: "NYSE / XNYS exchange — higher liquidity",
    filterModel: {
      exchange: {
        filterType: "text",
        operator: "OR",
        conditions: [
          { filterType: "text", type: "equals", filter: "NYSE" },
          { filterType: "text", type: "equals", filter: "XNYS" },
        ],
      },
    },
  },
  {
    id: "nasdaq",
    label: "Nasdaq Listed",
    description: "Nasdaq (XNAS / NGS) exchange",
    filterModel: {
      exchange: {
        filterType: "text",
        operator: "OR",
        conditions: [
          { filterType: "text", type: "equals", filter: "XNAS" },
          { filterType: "text", type: "equals", filter: "NGS" },
        ],
      },
    },
  },
  {
    id: "amex",
    label: "AMEX Listed",
    description: "NYSE American / XASE exchange",
    filterModel: {
      exchange: { filterType: "text", type: "equals", filter: "XASE" },
    },
  },
  {
    id: "below_par",
    label: "Below Par",
    description: "Last price is strictly below par value",
    // AG Grid column filters cannot do cross-column comparisons, so we use
    // the external filter API (isExternalFilterPresent / doesExternalFilterPass).
    filterModel: {},
    externalTest: (row: Security) =>
      row.last != null && row.par != null && row.last < row.par,
  },
  {
    id: "ex_div_week",
    label: "Ex-Div This Week",
    description: "Ex-dividend within 5 days",
    filterModel: {
      days_to_ex_dividend: {
        filterType: "number",
        operator: "AND",
        conditions: [
          { filterType: "number", type: "greaterThanOrEqual", filter: 0 },
          { filterType: "number", type: "lessThan", filter: 5 },
        ],
      },
    },
  },
];

// Step 10.10: localStorage key for saved screeners (no auth yet; API + user_id in later milestone)
const SAVED_SCREENERS_KEY = "preferred_stock_saved_screeners";

type SavedScreener = {
  id: string;
  name: string;
  filterConfig: object;
  columnState: object[];
  savedAt: string;
};

type SupportedGroupQueryParam =
  | "sector"
  | "gics_industry"
  | "security_type"
  | "fi_type"
  | "rate_type"
  | "seniority"
  | "exchange"
  | "sp_rating_bucket"
  | "benchmark_type";

type GroupPrefilter = {
  key: SupportedGroupQueryParam;
  label: string;
  value: string;
};

const GROUP_QUERY_LABELS: Record<SupportedGroupQueryParam, string> = {
  sector: "Sector",
  gics_industry: "GICS Industry",
  security_type: "Security Type",
  fi_type: "FI Type",
  rate_type: "Rate Type",
  seniority: "Seniority",
  exchange: "Exchange",
  sp_rating_bucket: "S&P Rating Bucket",
  benchmark_type: "Benchmark Type",
};

function buildGroupPrefilters(searchParams: { get(name: string): string | null }): GroupPrefilter[] {
  return (Object.keys(GROUP_QUERY_LABELS) as SupportedGroupQueryParam[])
    .map((key) => {
      const value = searchParams.get(key)?.trim() ?? "";
      if (!value) return null;
      return {
        key,
        label: GROUP_QUERY_LABELS[key],
        value,
      };
    })
    .filter((value): value is GroupPrefilter => value !== null);
}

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
  { field: "cusip", headerName: "CUSIP" },
  { field: "sedol", headerName: "SEDOL" },
  { field: "figi", headerName: "FIGI" },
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
  { field: "sic_classification", headerName: "SIC Classification" },
  { field: "gics_industry", headerName: "GICS Industry" },
  { field: "security_type", headerName: "Security Type" },
  { field: "rate_type", headerName: "Rate Type" },
  { field: "exchange", headerName: "Exchange" },
  { field: "distribution_dates", headerName: "Distribution Dates" },
  { field: "frequency", headerName: "Frequency" },
  { field: "is_cumulative", headerName: "Is Cumulative" },
  { field: "call_date", headerName: "Call Date" },
  { field: "maturity_date", headerName: "Maturity Date" },
  { field: "seniority", headerName: "Seniority" },
  { field: "current_annual_amount", headerName: "Current Annual Amount" },
  { field: "is_tax_deductible", headerName: "Is Tax Deductible" },
  { field: "ipo_date", headerName: "IPO" },
  { field: "years_since_ipo", headerName: "Years Since IPO" },
  { field: "fi_type", headerName: "FI Type" },
  { field: "issue_size", headerName: "Issue" },
  { field: "market_cap", headerName: "Market Cap" },
  { field: "benchmark_type", headerName: "Benchmark" },
  { field: "benchmark_rate", headerName: "Benchmark Rate" },
  { field: "fixed_rate", headerName: "Fixed Rate" },
  { field: "arrc_value", headerName: "ARRC" },
  { field: "min_rate", headerName: "Min Rate" },
  { field: "max_rate", headerName: "Max Rate" },
  { field: "pro_rata", headerName: "Pro Rata" },
  { field: "sp_rating", headerName: "S&P" },
  { field: "sp_outlook", headerName: "S&P Outlook" },
  { field: "sp_date", headerName: "S&P Dated" },
  { field: "moodys_rating", headerName: "Moody's" },
  { field: "moodys_outlook", headerName: "Moody's Outlook" },
  { field: "moodys_date", headerName: "Moody's Dated" },
  { field: "fitch_rating", headerName: "Fitch" },
  { field: "fitch_outlook", headerName: "Fitch Outlook" },
  { field: "fitch_date", headerName: "Fitch Dated" },
  { field: "eps_report_date", headerName: "EPS Report Date" },
  { field: "eps", headerName: "EPS" },
  { field: "eps_estimated", headerName: "EPS Estimated" },
  { field: "eps_surprise", headerName: "EPS Surprise" },
  { field: "eps_fiscal_period", headerName: "EPS Fiscal Period" },
  { field: "next_report_date", headerName: "Next Report Date" },
  { field: "next_eps_estimated", headerName: "Next Estimate" },
  { field: "next_fiscal_period", headerName: "Next Fiscal Period" },
  { field: "etf_pff", headerName: "PFF" },
  { field: "etf_pgx", headerName: "PGX" },
  { field: "etf_fpe", headerName: "FPE" },
  { field: "etf_pgf", headerName: "PGF" },
  { field: "etf_vrp", headerName: "VRP" },
  { field: "etf_psk", headerName: "PSK" },
  { field: "etf_pfxf", headerName: "PFXF" },
  { field: "etf_pffd", headerName: "PFFD" },
  { field: "etf_eprf", headerName: "EPRF" },
  { field: "etf_pffa", headerName: "PFFA" },
  { field: "etf_pffv", headerName: "PFFV" },
  { field: "etf_pffr", headerName: "PFFR" },
  { field: "etf_spff", headerName: "SPFF" },
  { field: "etf_pfld", headerName: "PFLD" },
  { field: "etf_pff_pct", headerName: "PFF %" },
  { field: "etf_pgx_pct", headerName: "PGX %" },
  { field: "etf_fpe_pct", headerName: "FPE %" },
  { field: "etf_pgf_pct", headerName: "PGF %" },
  { field: "etf_vrp_pct", headerName: "VRP %" },
  { field: "etf_psk_pct", headerName: "PSK %" },
  { field: "etf_pfxf_pct", headerName: "PFXF %" },
  { field: "etf_pffd_pct", headerName: "PFFD %" },
  { field: "etf_eprf_pct", headerName: "EPRF %" },
  { field: "etf_pffa_pct", headerName: "PFFA %" },
  { field: "etf_pffv_pct", headerName: "PFFV %" },
  { field: "etf_pffr_pct", headerName: "PFFR %" },
  { field: "etf_spff_pct", headerName: "SPFF %" },
  { field: "etf_pfld_pct", headerName: "PFLD %" },
  { field: "etf_pff_mv", headerName: "PFF MV" },
  { field: "etf_pgx_mv", headerName: "PGX MV" },
  { field: "etf_fpe_mv", headerName: "FPE MV" },
  { field: "etf_pgf_mv", headerName: "PGF MV" },
  { field: "etf_vrp_mv", headerName: "VRP MV" },
  { field: "etf_psk_mv", headerName: "PSK MV" },
  { field: "etf_pfxf_mv", headerName: "PFXF MV" },
  { field: "etf_pffd_mv", headerName: "PFFD MV" },
  { field: "etf_eprf_mv", headerName: "EPRF MV" },
  { field: "etf_pffa_mv", headerName: "PFFA MV" },
  { field: "etf_pffv_mv", headerName: "PFFV MV" },
  { field: "etf_pffr_mv", headerName: "PFFR MV" },
  { field: "etf_spff_mv", headerName: "SPFF MV" },
  { field: "etf_pfld_mv", headerName: "PFLD MV" },
  { field: "etf_pff_delta", headerName: "PFF Delta" },
  { field: "etf_pgx_delta", headerName: "PGX Delta" },
  { field: "etf_fpe_delta", headerName: "FPE Delta" },
  { field: "etf_pgf_delta", headerName: "PGF Delta" },
  { field: "etf_vrp_delta", headerName: "VRP Delta" },
  { field: "etf_psk_delta", headerName: "PSK Delta" },
  { field: "etf_pfxf_delta", headerName: "PFXF Delta" },
  { field: "etf_pffd_delta", headerName: "PFFD Delta" },
  { field: "etf_eprf_delta", headerName: "EPRF Delta" },
  { field: "etf_pffa_delta", headerName: "PFFA Delta" },
  { field: "etf_pffv_delta", headerName: "PFFV Delta" },
  { field: "etf_pffr_delta", headerName: "PFFR Delta" },
  { field: "etf_spff_delta", headerName: "SPFF Delta" },
  { field: "etf_pfld_delta", headerName: "PFLD Delta" },
  { field: "etf_volume_pct", headerName: "ETF % Volume" },
];

type Security = {
  id: number;
  symbol: string;
  company_name: string;
  cusip: string | null;
  sedol: string | null;
  figi: string | null;
  par: number | null;
  coupon: number | null;
  annual_amount: number | null;
  security_type: string | null;
  rate_type: string | null;
  exchange: string | null;
  sector: string | null;
  sic_classification: string | null;  // Step 20.1: Classification
  gics_industry: string | null;       // Step 20.1: Classification
  is_cumulative: boolean;
  distribution_dates: string | null;
  frequency: number | null;
  call_date: string | null;
  maturity_date: string | null;
  seniority: string | null;
  is_tax_deductible: boolean | null;   // Step 20.2: Fundamentals
  ipo_date: string | null;              // Step 20.2: IPO
  years_since_ipo: number | null;       // Step 20.2: from calculated_metrics
  current_annual_amount: number | null; // Step 20.2: from calculated_metrics (floaters)
  fi_type: string | null;                // Step 20.2: Fundamentals
  issue_size: number | null;             // Step 20.2: Issue
  market_cap: number | null;             // Step 20.2: Market Cap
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
  // Step 20.3: Float (from floating_rate_params)
  benchmark_type: string | null;
  benchmark_rate: number | null;
  fixed_rate: number | null;
  arrc_value: number | null;
  min_rate: number | null;
  max_rate: number | null;
  pro_rata: boolean | null;
  // Step 20.4: Ratings (from credit_ratings)
  sp_rating: string | null;
  sp_outlook: string | null;
  sp_date: string | null;
  moodys_rating: string | null;
  moodys_outlook: string | null;
  moodys_date: string | null;
  fitch_rating: string | null;
  fitch_outlook: string | null;
  fitch_date: string | null;
  // Step 20.5: Earnings (parent company EPS)
  eps_report_date: string | null;
  eps: number | null;
  eps_estimated: number | null;
  eps_surprise: number | null;
  eps_fiscal_period: string | null;
  next_report_date: string | null;
  next_eps_estimated: number | null;
  next_fiscal_period: string | null;
  // Step 20.6: ETF Holdings (shares for 14 ETFs)
  etf_pff: number | null;
  etf_pgx: number | null;
  etf_fpe: number | null;
  etf_pgf: number | null;
  etf_vrp: number | null;
  etf_psk: number | null;
  etf_pfxf: number | null;
  etf_pffd: number | null;
  etf_eprf: number | null;
  etf_pffa: number | null;
  etf_pffv: number | null;
  etf_pffr: number | null;
  etf_spff: number | null;
  etf_pfld: number | null;
  // Step 20.7: ETF % of Issue (shares / issue_size × 100)
  etf_pff_pct: number | null;
  etf_pgx_pct: number | null;
  etf_fpe_pct: number | null;
  etf_pgf_pct: number | null;
  etf_vrp_pct: number | null;
  etf_psk_pct: number | null;
  etf_pfxf_pct: number | null;
  etf_pffd_pct: number | null;
  etf_eprf_pct: number | null;
  etf_pffa_pct: number | null;
  etf_pffv_pct: number | null;
  etf_pffr_pct: number | null;
  etf_spff_pct: number | null;
  etf_pfld_pct: number | null;
  // Step 20.8: ETF Market Value (shares × last price)
  etf_pff_mv: number | null;
  etf_pgx_mv: number | null;
  etf_fpe_mv: number | null;
  etf_pgf_mv: number | null;
  etf_vrp_mv: number | null;
  etf_psk_mv: number | null;
  etf_pfxf_mv: number | null;
  etf_pffd_mv: number | null;
  etf_eprf_mv: number | null;
  etf_pffa_mv: number | null;
  etf_pffv_mv: number | null;
  etf_pffr_mv: number | null;
  etf_spff_mv: number | null;
  etf_pfld_mv: number | null;
  // Step 20.9: ETF 10-Day Delta (change in shares vs 10 trading days ago)
  etf_pff_delta: number | null;
  etf_pgx_delta: number | null;
  etf_fpe_delta: number | null;
  etf_pgf_delta: number | null;
  etf_vrp_delta: number | null;
  etf_psk_delta: number | null;
  etf_pfxf_delta: number | null;
  etf_pffd_delta: number | null;
  etf_eprf_delta: number | null;
  etf_pffa_delta: number | null;
  etf_pffv_delta: number | null;
  etf_pffr_delta: number | null;
  etf_spff_delta: number | null;
  etf_pfld_delta: number | null;
  // Step 20.10: ETF % Volume (from calculated_metrics)
  etf_volume_pct: number | null;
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

// Symbol cell: link to security detail. Uses design tokens so it adapts to light/dark AG Grid theme.
function SymbolCellRenderer(props: { value?: string; data?: Security }) {
  const value = props.value ?? props.data?.symbol ?? "";
  if (!value) return null;
  const isStale = props.data?.price_stale;
  return (
    <Link
      href={`/security/${value}`}
      onClick={(e) => e.stopPropagation()}
      className={`font-semibold cursor-pointer text-[var(--ds-text-primary)] hover:underline hover:text-[var(--ds-text-accent)] ${isStale ? "!text-[var(--ds-status-error)]" : ""}`}
    >
      {value}
    </Link>
  );
}

// Step 10.4: Column grouping headers (ID, Price, Fundamentals)
const COLUMN_DEFS = [
  {
    headerName: "ID",
    children: [
      {
        colId: "symbol",
        field: "symbol" as const,
        headerName: "Symbol",
        width: 105,
        minWidth: 90,
        maxWidth: 120,
        pinned: "left" as const,
        cellClass: (p: CellClassParams<Security>) =>
          p.data?.price_stale ? "text-[var(--ds-status-error)] font-semibold" : "font-semibold",
        cellRenderer: SymbolCellRenderer,
      },
      {
        colId: "company_name",
        field: "company_name" as const,
        headerName: "Company Name",
        flex: 2,
        minWidth: 180,
      },
      {
        colId: "cusip",
        field: "cusip" as const,
        headerName: "CUSIP",
        flex: 1,
        minWidth: 110,
      },
      {
        colId: "sedol",
        field: "sedol" as const,
        headerName: "SEDOL",
        flex: 1,
        minWidth: 95,
      },
      {
        colId: "figi",
        field: "figi" as const,
        headerName: "FIGI",
        flex: 1,
        minWidth: 115,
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
        headerTooltip:
          "Par Stripped % = ((Last Stripped - Par) / Par) × 100.",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "cy_stripped",
        field: "cy_stripped" as const,
        headerName: "CY Stripped",
        headerTooltip:
          "Current Yield (Stripped) = (Annual Amount / Last Stripped) × 100.",
        flex: 1,
        minWidth: 100,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
    ],
  },
  {
    headerName: "Yield",
    children: [
      {
        colId: "cy",
        field: "cy" as const,
        headerName: "CY",
        headerTooltip: "Current Yield = (Annual Amount / Last Price) × 100.",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "ytw",
        field: "ytw" as const,
        headerName: "YTW",
        headerTooltip:
          "Yield to Worst = minimum of call/maturity-based yield scenarios.",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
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
    headerName: "Classification",
    children: [
      {
        colId: "sector",
        field: "sector" as const,
        headerName: "Sector",
        flex: 1,
        minWidth: 120,
      },
      {
        colId: "sic_classification",
        field: "sic_classification" as const,
        headerName: "SIC Classification",
        flex: 1,
        minWidth: 140,
      },
      {
        colId: "gics_industry",
        field: "gics_industry" as const,
        headerName: "GICS Industry",
        flex: 1,
        minWidth: 140,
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
        colId: "current_annual_amount",
        field: "current_annual_amount" as const,
        headerName: "Current Annual Amount",
        headerTooltip: "Current annual dividend (fixed or floating effective rate × Par).",
        flex: 1,
        minWidth: 150,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(4) : "—",
      },
      {
        colId: "is_tax_deductible",
        field: "is_tax_deductible" as const,
        headerName: "Is Tax Deductible",
        flex: 1,
        minWidth: 120,
        valueFormatter: (p: { value: boolean | null }) =>
          p.value == null ? "—" : p.value ? "Yes" : "No",
      },
      {
        colId: "ipo_date",
        field: "ipo_date" as const,
        headerName: "IPO",
        flex: 1,
        minWidth: 100,
      },
      {
        colId: "years_since_ipo",
        field: "years_since_ipo" as const,
        headerName: "Years Since IPO",
        flex: 1,
        minWidth: 120,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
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
        colId: "fi_type",
        field: "fi_type" as const,
        headerName: "FI Type",
        flex: 1,
        minWidth: 100,
      },
      {
        colId: "issue_size",
        field: "issue_size" as const,
        headerName: "Issue",
        headerTooltip: "Issue size (number of shares or units).",
        flex: 1,
        minWidth: 100,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toLocaleString() : "—",
      },
      {
        colId: "market_cap",
        field: "market_cap" as const,
        headerName: "Market Cap",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toLocaleString(undefined, { maximumFractionDigits: 0 }) : "—",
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
  {
    headerName: "Float",
    children: [
      {
        colId: "benchmark_type",
        field: "benchmark_type" as const,
        headerName: "Benchmark",
        headerTooltip: "Floating rate benchmark (e.g. SOFR3M, SOFR, TY5Y, TY10Y, PRIME).",
        flex: 1,
        minWidth: 90,
      },
      {
        colId: "benchmark_rate",
        field: "benchmark_rate" as const,
        headerName: "Benchmark Rate",
        headerTooltip: "Current benchmark rate (%) from benchmark_rates.",
        flex: 1,
        minWidth: 115,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "fixed_rate",
        field: "fixed_rate" as const,
        headerName: "Fixed Rate",
        headerTooltip: "Pre-conversion fixed coupon or post-call reset spread.",
        flex: 1,
        minWidth: 95,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "fixed_rate",
        field: "fixed_rate" as const,
        headerName: "Fixed Rate",
        headerTooltip: "Fixed Rate (%) added to benchmark for the floating period.",
        flex: 1,
        minWidth: 90,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "min_rate",
        field: "min_rate" as const,
        headerName: "Min Rate",
        headerTooltip: "Floor coupon rate (%).",
        flex: 1,
        minWidth: 85,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "max_rate",
        field: "max_rate" as const,
        headerName: "Max Rate",
        headerTooltip: "Cap coupon rate (%).",
        flex: 1,
        minWidth: 85,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "arrc_value",
        field: "arrc_value" as const,
        headerName: "ARRC",
        headerTooltip: "ARRC adjustment spread (%) for SOFR benchmarks.",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
      },
      {
        colId: "pro_rata",
        field: "pro_rata" as const,
        headerName: "Pro Rata",
        headerTooltip: "Actual/360 day count for dividends.",
        flex: 1,
        minWidth: 85,
        valueFormatter: (p: { value: boolean | null }) =>
          p.value == null ? "—" : p.value ? "Yes" : "No",
      },
    ],
  },
  {
    headerName: "Ratings",
    children: [
      {
        colId: "sp_rating",
        field: "sp_rating" as const,
        headerName: "S&P",
        flex: 1,
        minWidth: 80,
      },
      {
        colId: "sp_outlook",
        field: "sp_outlook" as const,
        headerName: "S&P Outlook",
        flex: 1,
        minWidth: 100,
      },
      {
        colId: "sp_date",
        field: "sp_date" as const,
        headerName: "S&P Dated",
        flex: 1,
        minWidth: 100,
      },
      {
        colId: "moodys_rating",
        field: "moodys_rating" as const,
        headerName: "Moody's",
        flex: 1,
        minWidth: 85,
      },
      {
        colId: "moodys_outlook",
        field: "moodys_outlook" as const,
        headerName: "Moody's Outlook",
        flex: 1,
        minWidth: 115,
      },
      {
        colId: "moodys_date",
        field: "moodys_date" as const,
        headerName: "Moody's Dated",
        flex: 1,
        minWidth: 110,
      },
      {
        colId: "fitch_rating",
        field: "fitch_rating" as const,
        headerName: "Fitch",
        flex: 1,
        minWidth: 80,
      },
      {
        colId: "fitch_outlook",
        field: "fitch_outlook" as const,
        headerName: "Fitch Outlook",
        flex: 1,
        minWidth: 100,
      },
      {
        colId: "fitch_date",
        field: "fitch_date" as const,
        headerName: "Fitch Dated",
        flex: 1,
        minWidth: 100,
      },
    ],
  },
  {
    headerName: "Earnings",
    children: [
      {
        colId: "eps_report_date",
        field: "eps_report_date" as const,
        headerName: "EPS Report Date",
        flex: 1,
        minWidth: 120,
      },
      {
        colId: "eps",
        field: "eps" as const,
        headerName: "EPS",
        flex: 1,
        minWidth: 80,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "eps_estimated",
        field: "eps_estimated" as const,
        headerName: "EPS Estimated",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "eps_surprise",
        field: "eps_surprise" as const,
        headerName: "EPS Surprise",
        flex: 1,
        minWidth: 105,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "eps_fiscal_period",
        field: "eps_fiscal_period" as const,
        headerName: "EPS Fiscal Period",
        flex: 1,
        minWidth: 120,
      },
      {
        colId: "next_report_date",
        field: "next_report_date" as const,
        headerName: "Next Report Date",
        flex: 1,
        minWidth: 125,
      },
      {
        colId: "next_eps_estimated",
        field: "next_eps_estimated" as const,
        headerName: "Next Estimate",
        flex: 1,
        minWidth: 110,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? p.value.toFixed(2) : "—",
      },
      {
        colId: "next_fiscal_period",
        field: "next_fiscal_period" as const,
        headerName: "Next Fiscal Period",
        flex: 1,
        minWidth: 125,
      },
    ],
  },
  {
    headerName: "ETF Holdings",
    children: [
      { colId: "etf_pff", field: "etf_pff" as const, headerName: "PFF", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pgx", field: "etf_pgx" as const, headerName: "PGX", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_fpe", field: "etf_fpe" as const, headerName: "FPE", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pgf", field: "etf_pgf" as const, headerName: "PGF", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_vrp", field: "etf_vrp" as const, headerName: "VRP", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_psk", field: "etf_psk" as const, headerName: "PSK", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pfxf", field: "etf_pfxf" as const, headerName: "PFXF", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pffd", field: "etf_pffd" as const, headerName: "PFFD", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_eprf", field: "etf_eprf" as const, headerName: "EPRF", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pffa", field: "etf_pffa" as const, headerName: "PFFA", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pffv", field: "etf_pffv" as const, headerName: "PFFV", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pffr", field: "etf_pffr" as const, headerName: "PFFR", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_spff", field: "etf_spff" as const, headerName: "SPFF", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
      { colId: "etf_pfld", field: "etf_pfld" as const, headerName: "PFLD", flex: 1, minWidth: 85, valueFormatter: (p: { value: number | null }) => p.value != null ? p.value.toLocaleString() : "—" },
    ],
  },
  {
    headerName: "ETF % of Issue",
    children: [
      { colId: "etf_pff_pct", field: "etf_pff_pct" as const, headerName: "PFF %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pgx_pct", field: "etf_pgx_pct" as const, headerName: "PGX %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_fpe_pct", field: "etf_fpe_pct" as const, headerName: "FPE %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pgf_pct", field: "etf_pgf_pct" as const, headerName: "PGF %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_vrp_pct", field: "etf_vrp_pct" as const, headerName: "VRP %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_psk_pct", field: "etf_psk_pct" as const, headerName: "PSK %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pfxf_pct", field: "etf_pfxf_pct" as const, headerName: "PFXF %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pffd_pct", field: "etf_pffd_pct" as const, headerName: "PFFD %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_eprf_pct", field: "etf_eprf_pct" as const, headerName: "EPRF %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pffa_pct", field: "etf_pffa_pct" as const, headerName: "PFFA %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pffv_pct", field: "etf_pffv_pct" as const, headerName: "PFFV %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pffr_pct", field: "etf_pffr_pct" as const, headerName: "PFFR %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_spff_pct", field: "etf_spff_pct" as const, headerName: "SPFF %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
      { colId: "etf_pfld_pct", field: "etf_pfld_pct" as const, headerName: "PFLD %", flex: 1, minWidth: 80, valueFormatter: (p: { value: number | null }) => p.value != null ? `${p.value.toFixed(2)}%` : "—" },
    ],
  },
  {
    headerName: "ETF MV",
    children: [
      { colId: "etf_pff_mv", field: "etf_pff_mv" as const, headerName: "PFF MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pgx_mv", field: "etf_pgx_mv" as const, headerName: "PGX MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_fpe_mv", field: "etf_fpe_mv" as const, headerName: "FPE MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pgf_mv", field: "etf_pgf_mv" as const, headerName: "PGF MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_vrp_mv", field: "etf_vrp_mv" as const, headerName: "VRP MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_psk_mv", field: "etf_psk_mv" as const, headerName: "PSK MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pfxf_mv", field: "etf_pfxf_mv" as const, headerName: "PFXF MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pffd_mv", field: "etf_pffd_mv" as const, headerName: "PFFD MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_eprf_mv", field: "etf_eprf_mv" as const, headerName: "EPRF MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pffa_mv", field: "etf_pffa_mv" as const, headerName: "PFFA MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pffv_mv", field: "etf_pffv_mv" as const, headerName: "PFFV MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pffr_mv", field: "etf_pffr_mv" as const, headerName: "PFFR MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_spff_mv", field: "etf_spff_mv" as const, headerName: "SPFF MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
      { colId: "etf_pfld_mv", field: "etf_pfld_mv" as const, headerName: "PFLD MV", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? `$${p.value.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—" },
    ],
  },
  {
    headerName: "ETF Deltas",
    headerTooltip: "Change in shares held vs 10 trading days ago. Green = ETF bought, red = ETF sold.",
    children: [
      { colId: "etf_pff_delta", field: "etf_pff_delta" as const, headerName: "PFF Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pgx_delta", field: "etf_pgx_delta" as const, headerName: "PGX Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_fpe_delta", field: "etf_fpe_delta" as const, headerName: "FPE Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pgf_delta", field: "etf_pgf_delta" as const, headerName: "PGF Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_vrp_delta", field: "etf_vrp_delta" as const, headerName: "VRP Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_psk_delta", field: "etf_psk_delta" as const, headerName: "PSK Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pfxf_delta", field: "etf_pfxf_delta" as const, headerName: "PFXF Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pffd_delta", field: "etf_pffd_delta" as const, headerName: "PFFD Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_eprf_delta", field: "etf_eprf_delta" as const, headerName: "EPRF Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pffa_delta", field: "etf_pffa_delta" as const, headerName: "PFFA Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pffv_delta", field: "etf_pffv_delta" as const, headerName: "PFFV Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pffr_delta", field: "etf_pffr_delta" as const, headerName: "PFFR Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_spff_delta", field: "etf_spff_delta" as const, headerName: "SPFF Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
      { colId: "etf_pfld_delta", field: "etf_pfld_delta" as const, headerName: "PFLD Delta", flex: 1, minWidth: 95, valueFormatter: (p: { value: number | null }) => p.value != null ? (p.value >= 0 ? `+${p.value.toLocaleString()}` : p.value.toLocaleString()) : "—", cellClass: (p: CellClassParams<Security>) => p.value != null ? (p.value >= 0 ? "text-green-400" : "text-red-400") : "" },
    ],
  },
  {
    headerName: "ETF Aggregate",
    children: [
      {
        colId: "etf_volume_pct",
        field: "etf_volume_pct" as const,
        headerName: "ETF % Volume",
        headerTooltip: "ETF trading volume as % of security's daily volume. From calculated_metrics.",
        flex: 1,
        minWidth: 115,
        valueFormatter: (p: { value: number | null }) =>
          p.value != null ? `${p.value.toFixed(2)}%` : "—",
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
  filterModel: object | null,
  groupPrefilters: GroupPrefilter[]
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
  groupPrefilters.forEach((prefilter) => {
    params.set(prefilter.key, prefilter.value);
  });
  return `/api/securities?${params.toString()}`;
}

function ScreenerPageContent() {
  const searchParams = useSearchParams();
  const searchParamsKey = searchParams.toString();
  const { isPro } = useSubscription();
  const { data: session, status: sessionStatus } = useSession();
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
  const [activeQuickFilterId, setActiveQuickFilterId] = useState<string | null>(null);
  const gridApiRef = useRef<GridApi<Security> | null>(null);
  const searchDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const filterDebounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  // Ref used by defaultColDef cellClass so it reads the latest sort column
  // without needing to recreate columnDefs on every sort change.
  const sortColumnRef = useRef<string>("symbol");
  // Holds the active external-filter test function (for cross-column filters like Below Par).
  const externalFilterRef = useRef<((row: Security) => boolean) | null>(null);

  // Stable AG Grid prop objects — must not be recreated on each render or AG Grid
  // will call updateGridOptions internally, which dismisses any open filter popup.
  const defaultColDef = useMemo(() => ({
    sortable: true,
    filter: true,
    wrapHeaderText: true,
    autoHeaderHeight: true,
    cellClass: (p: CellClassParams<Security>) => {
      const classes: string[] = [];
      if (p.colDef.colId === sortColumnRef.current || p.colDef.field === sortColumnRef.current) {
        classes.push("text-[var(--ds-text-accent)]");
      }
      return classes.join(" ") || undefined;
    },
  }), []); // sortColumnRef is a ref — always fresh at call time, safe with empty deps

  const defaultColGroupDef = useMemo(() => ({
    wrapHeaderText: true,
    autoHeaderHeight: true,
  }), []);

  const rowClassRules = useMemo(() => ({
    "bg-red-950/20": (params: RowClassParams<Security>) =>
      Boolean(params.data?.price_stale),
  }), []);

  const isExternalFilterPresent = useCallback(
    () => externalFilterRef.current !== null,
    []
  );

  const doesExternalFilterPass = useCallback(
    (node: { data: Security | undefined }) =>
      node.data && externalFilterRef.current ? externalFilterRef.current(node.data) : true,
    []
  );

  const [total, setTotal] = useState(0);
  const [pages, setPages] = useState(1);
  const [limit, setLimit] = useState(50);
  const displayedSecurities = useMemo(
    () => (isPro ? securities : securities.slice(0, 50)),
    [isPro, securities]
  );
  const staleVisibleCount = displayedSecurities.filter((row) => row.price_stale).length;

  // T6E.5.3: AG Grid theme switches with app dark/light mode
  const [agTheme, setAgTheme] = useState("ag-theme-quartz");
  useEffect(() => {
    const applyAgTheme = () => {
      const isDark = typeof document !== "undefined" && document.documentElement.classList.contains("dark");
      setAgTheme(isDark ? "ag-theme-quartz-dark" : "ag-theme-quartz");
    };
    applyAgTheme();
    const observer = new MutationObserver((mutations) => {
      mutations.forEach((m) => {
        if (m.attributeName === "class") applyAgTheme();
      });
    });
    if (typeof document !== "undefined") {
      observer.observe(document.documentElement, { attributes: true });
      return () => observer.disconnect();
    }
  }, []);
  const groupPrefilters = useMemo(() => buildGroupPrefilters(searchParams), [searchParamsKey]);
  const groupPrefilterKey = groupPrefilters
    .map((prefilter) => `${prefilter.key}:${prefilter.value}`)
    .join("|");

  // Keep ref in sync with state so defaultColDef.cellClass reads the latest value.
  useEffect(() => {
    sortColumnRef.current = sortColumn;
    // Refresh cells so the accent colour updates immediately after a sort change.
    gridApiRef.current?.refreshCells({ force: true });
  }, [sortColumn]);

  const fetchSecurities = useCallback(() => {
    if (sessionStatus === "loading") return;
    setLoading(true);
    const url = buildSecuritiesUrl(
      page,
      limit,
      sortColumn,
      sortOrder,
      searchQuery || null,
      filterModel,
      groupPrefilters
    );
    apiGet<PaginatedResponse>(url, { headers: buildAuthHeaders(session?.accessToken) })
      .then((res) => {
        setSecurities(res.data);
        setTotal(res.total);
        setPages(res.pages);
      })
      .catch((err) => setError(err instanceof Error ? err.message : "Failed to load"))
      .finally(() => setLoading(false));
  }, [page, limit, sortColumn, sortOrder, searchQuery, filterModel, groupPrefilters, session, sessionStatus]);

  useEffect(() => {
    fetchSecurities();
  }, [fetchSecurities]);

  useEffect(() => {
    setPage(1);
  }, [groupPrefilterKey]);

  useEffect(() => {
    setPage(1);
  }, [limit]);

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
      sort: c.colId === preset.sortColId ? preset.sortOrder : null,
    }));
    e.api.applyColumnState({ state: newState, defaultState: { sort: null } });
    if (preset.filterModel) {
      e.api.setFilterModel(preset.filterModel);
    }
  }, []);

  const applyPreset = useCallback(
    (preset: Preset) => {
      const api = gridApiRef.current;
      if (!api) return;
      const state = api.getColumnState();
      const visibleSet = new Set<string>(preset.columns);
      const newState = state.map((c) => ({
        ...c,
        hide: !visibleSet.has(String(c.colId)),
        sort: c.colId === preset.sortColId ? preset.sortOrder : null,
      }));
      api.applyColumnState({ state: newState, defaultState: { sort: null } });
      // Apply or clear the preset's built-in filter model
      api.setFilterModel(preset.filterModel ?? {});
      const model = api.getFilterModel();
      setFilterModel(Object.keys(model).length > 0 ? model : null);
      setSortColumn(preset.sortColId);
      setSortOrder(preset.sortOrder);
      setPage(1);
      setPresetId(preset.id);
      externalFilterRef.current = null;
      api.onFilterChanged();
      setActiveQuickFilterId(null);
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
      setActiveQuickFilterId(null);
      setColumnVisibilityVersion((v) => v + 1); // Force re-render to update checkboxes, keep panel open
    },
    []
  );

  const applyQuickFilter = useCallback(
    (qf: QuickFilter) => {
      const api = gridApiRef.current;
      if (!api) return;
      if (activeQuickFilterId === qf.id) {
        // Toggle off: clear the filter
        externalFilterRef.current = null;
        api.onFilterChanged();
        api.setFilterModel({});
        setFilterModel(null);
        setActiveQuickFilterId(null);
        setPage(1);
        return;
      }
      if (qf.externalTest) {
        // External filter path — clear any column filter model first, then
        // install the predicate and notify AG Grid.
        api.setFilterModel({});
        setFilterModel(null);
        externalFilterRef.current = qf.externalTest;
        api.onFilterChanged();
      } else {
        externalFilterRef.current = null;
        api.onFilterChanged();
        api.setFilterModel(qf.filterModel);
        const model = api.getFilterModel();
        setFilterModel(Object.keys(model).length > 0 ? model : null);
      }
      setActiveQuickFilterId(qf.id);
      setPresetId("custom");
      setPage(1);
    },
    [activeQuickFilterId]
  );

  const clearQuickFilter = useCallback(() => {
    const api = gridApiRef.current;
    if (!api) return;
    externalFilterRef.current = null;
    api.onFilterChanged();
    api.setFilterModel({});
    setFilterModel(null);
    setActiveQuickFilterId(null);
    setPage(1);
  }, []);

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
      setActiveQuickFilterId(null);
      externalFilterRef.current = null;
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
    return <PageShell variant="full-width"><div className="p-6 text-slate-300">Loading...</div></PageShell>;
  if (error && sessionStatus === "unauthenticated")
    return <PageShell variant="full-width"><PaywallOverlay reason="unauthenticated" featureName="Screener" /></PageShell>;
  if (error)
    return <PageShell variant="full-width"><div className="p-6 text-red-400">Error: {error}</div></PageShell>;

  return (
    <PageShell variant="full-width">
      <PageHeader title="Screener" />
      {groupPrefilters.length > 0 && (
        <Card className="mb-4 flex flex-wrap items-center gap-3 border-sky-800 bg-sky-950/30 px-4 py-3 text-sm text-sky-100">
          <span className="font-medium">Applied group filter:</span>
          {groupPrefilters.map((prefilter) => (
            <Badge key={`${prefilter.key}:${prefilter.value}`} variant="status" className="rounded border-sky-700 bg-sky-900/40 px-2 py-1 text-xs">
              {prefilter.label}: {prefilter.value}
            </Badge>
          ))}
          <Link href="/screener" className="text-sky-300 underline hover:text-sky-200">
            Clear
          </Link>
        </Card>
      )}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <Input
          type="search"
          placeholder="Search by symbol or company name..."
          value={searchInput}
          onChange={(e) => handleSearchInput(e.target.value)}
          className="max-w-md"
          aria-label="Search securities by symbol or company name"
        />
        <div className="relative">
          <Button
            variant="secondary"
            size="md"
            onClick={() => setPresetDropdownOpen((o) => !o)}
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
          </Button>
          {presetDropdownOpen && (
            <>
              <div
                className="fixed inset-0 z-10"
                aria-hidden="true"
                onClick={() => setPresetDropdownOpen(false)}
              />
              <ul
                className="absolute left-0 top-full z-20 mt-1 min-w-[14rem] rounded-lg border border-slate-600 bg-slate-800 py-1 shadow-lg"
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
                    <span className="block font-medium">{preset.label}</span>
                    <span className="block text-xs text-slate-400">{preset.description}</span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
        <Button
          variant="secondary"
          size="md"
          onClick={handleSaveScreener}
          title="Save current filters, columns, and sort"
        >
          Save Screener
        </Button>
        <div className="relative">
          <Button
            variant="secondary"
            size="md"
            onClick={() => setLoadDropdownOpen((o) => !o)}
            aria-expanded={loadDropdownOpen}
            aria-haspopup="listbox"
          >
            <span>Load Saved</span>
            <span className="text-slate-400">▾</span>
          </Button>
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
          <Button
            variant="secondary"
            size="md"
            onClick={() => setColumnPanelOpen((o) => !o)}
            aria-expanded={columnPanelOpen}
            aria-haspopup="true"
          >
            Columns
          </Button>
          {columnPanelOpen && (
            <>
              <div
                className="fixed inset-0 z-10"
                aria-hidden="true"
                onClick={() => setColumnPanelOpen(false)}
              />
              <div className="absolute left-0 top-full z-20 mt-1 max-h-80 w-56 overflow-y-auto rounded-lg border border-slate-600 bg-slate-800 p-3 shadow-lg md:left-auto md:right-0">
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
      {/* Quick Filters chip row */}
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-slate-400">
          Quick Filters:
        </span>
        {QUICK_FILTERS.map((qf) => {
          const isActive = activeQuickFilterId === qf.id;
          return (
            <button
              key={qf.id}
              type="button"
              title={qf.description}
              onClick={() => applyQuickFilter(qf)}
              className={`inline-flex items-center gap-1 rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                isActive
                  ? "border-sky-500 bg-sky-900/60 text-sky-200"
                  : "border-slate-600 bg-slate-800 text-slate-300 hover:border-slate-400 hover:bg-slate-700 hover:text-slate-100"
              }`}
            >
              {qf.label}
              {isActive && (
                <span className="ml-1 text-sky-400" aria-hidden="true">×</span>
              )}
            </button>
          );
        })}
        {activeQuickFilterId && (
          <button
            type="button"
            onClick={clearQuickFilter}
            className="text-xs text-slate-400 underline hover:text-slate-200"
          >
            Clear filter
          </button>
        )}
      </div>
      <AgGridProvider modules={[AllCommunityModule]}>
        <div
          className={agTheme}
          style={{ height: 560, width: "100%" }}
        >
          <AgGridReact<Security>
            theme="legacy"
            columnDefs={COLUMN_DEFS}
            rowData={displayedSecurities}
            getRowId={(params) => String(params.data?.id)}
            rowHeight={44}
            rowClassRules={rowClassRules}
            onGridReady={handleGridReady}
            onSortChanged={handleSortChanged}
            onFilterChanged={handleFilterChanged}
            isExternalFilterPresent={isExternalFilterPresent}
            doesExternalFilterPass={doesExternalFilterPass}
            defaultColDef={defaultColDef}
            defaultColGroupDef={defaultColGroupDef}
            suppressCellFocus={true}
            domLayout="normal"
          />
        </div>
      </AgGridProvider>
      {!isPro && <ScreenerPaywallBanner />}
      <p className="mt-3 text-sm text-slate-400">
        <span className="font-semibold text-red-400">Red symbol/row</span> means the ticker was not
        updated in the latest FMP fetch cycle and may show stale price data.
        {staleVisibleCount > 0 ? ` (${staleVisibleCount} on this page)` : ""}
      </p>
      <div className="mt-4 flex items-center justify-between text-sm text-slate-400">
        <span>
          {isPro
            ? `Showing ${(page - 1) * limit + 1}–${Math.min(page * limit, total)} of ${total}`
            : `Showing 50 of ${total}+ securities`}
        </span>
        {isPro && (
          <div className="flex items-center gap-3">
            <div className="flex items-center gap-1.5">
              <span className="text-xs text-slate-500">Rows:</span>
              {([50, 100, 200] as const).map((n) => (
                <button
                  key={n}
                  type="button"
                  onClick={() => setLimit(n)}
                  className={`rounded px-2 py-0.5 text-xs font-medium transition-colors ${
                    limit === n
                      ? "bg-slate-600 text-white"
                      : "text-slate-400 hover:text-slate-200"
                  }`}
                >
                  {n}
                </button>
              ))}
            </div>
            <div className="flex gap-2">
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page <= 1 || loading}
              >
                Previous
              </Button>
              <span className="px-2 py-1">
                Page {page} of {pages}
              </span>
              <Button
                variant="ghost"
                size="sm"
                onClick={() => setPage((p) => Math.min(pages, p + 1))}
                disabled={page >= pages || loading}
              >
                Next
              </Button>
            </div>
          </div>
        )}
      </div>
    </PageShell>
  );
}

export default function ScreenerPage() {
  return (
    <Suspense fallback={<PageShell variant="full-width"><div className="p-6 text-slate-300">Loading screener...</div></PageShell>}>
      <ScreenerPageContent />
    </Suspense>
  );
}
