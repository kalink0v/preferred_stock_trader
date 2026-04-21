export type PageMode = "holdings" | "compare" | "weekly" | "changelog";

export type HoldingRowApi = {
  symbol: string;
  company_name: string;
  sector: string | null;
  shares: number | null;
  weight_pct: number | null;
  market_value: number | null;
  last: number | null;
  cy: number | null;
  matched: boolean;
  shares_prev: number | null;
  shares_delta: number | null;
  shares_delta_pct: number | null;
  is_cash: boolean;
};

export type HoldingsResponse = {
  etf_symbol: string;
  snapshot_date: string;
  total_holdings: number;
  data: HoldingRowApi[];
};

/** Response from `GET /api/etf-holdings/{etf}/dates` */
export type DatesResponse = {
  etf_symbol?: string;
  available_dates: string[];
};

export type EtfFundSummary = {
  etf_symbol: string;
  snapshot_date: string;
  prev_date: string | null;
  total_holdings: number;
  preferred_count: number;
  cash_count: number;
  total_market_value: number | null;
  preferred_market_value: number | null;
  cash_market_value: number | null;
  cash_pct: number | null;
  sector_breakdown: { sector: string; weight_pct: number; count: number }[];
  top_accumulations: HoldingRowApi[];
  top_distributions: HoldingRowApi[];
  added_count: number;
  removed_count: number;
  net_flow_usd: number | null;
};

export type SortableColumn =
  | "weight_pct"
  | "shares"
  | "symbol"
  | "market_value"
  | "company_name"
  | "shares_delta"
  | "shares_delta_pct"
  | "last"
  | "cy"
  | "sector";

export type ChangelogSecurityEntry = {
  symbol: string;
  company_name: string;
  shares: number | null;
  shares_delta: number | null;
};

export type ChangelogDayEntry = {
  date: string;
  prev_date: string;
  added: ChangelogSecurityEntry[];
  removed: ChangelogSecurityEntry[];
  top_increases: ChangelogSecurityEntry[];
  top_decreases: ChangelogSecurityEntry[];
  summary: {
    added_count: number;
    removed_count: number;
    increased_count: number;
    decreased_count: number;
    increased_shares?: number;
    decreased_shares?: number;
  };
};

export type ChangelogResponse = {
  etf_symbol: string;
  entries: ChangelogDayEntry[];
  has_more?: boolean;
};

export type ChangeType = "added" | "removed" | "increased" | "decreased" | "unchanged";

export type CompareRow = {
  symbol: string;
  company_name: string;
  sector: string | null;
  change: ChangeType;
  shares_a: number | null;
  shares_b: number | null;
  shares_delta: number | null;
  weight_pct_b: number | null;
};

export type CompareResponse = {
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
