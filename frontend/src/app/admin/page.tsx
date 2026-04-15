"use client";

import { useEffect, useRef, useState } from "react";
import { useSession } from "next-auth/react";
import RequireAdmin from "@/components/RequireAdmin";
import { apiDelete, apiGet, apiPost, apiPostForm, apiPut, buildAuthHeaders } from "@/lib/apiClient";
import AdminTabBar, { type AdminTab } from "./components/AdminTabBar";
import {
  PageShell,
  PageHeader,
  Card,
  SectionHeading,
  Button,
  Input,
  Select,
  Textarea,
  Badge,
  Table,
} from "@/components/ui";

type EtfStatusEntry = {
  etf_symbol: string;
  source: string;
  is_current: boolean;      // has data for expected_date (previous weekday)
  expected_date: string;    // the date we expect data for
  latest_date: string | null;
  row_count: number;
  is_running: boolean;
};

type EtfHoldingsStatusResponse = {
  today: string;
  expected_date: string;    // previous weekday — what all ETFs should have
  etfs: EtfStatusEntry[];
};

type EtfFetchResponse = {
  triggered: string[];
  already_running: string[];
  message: string;
};

type NewsFetchResponse = {
  symbols_queried: number;
  articles_fetched: number;
  articles_inserted: number;
  articles_updated: number;
  articles_skipped: number;
  errors: string[];
  message: string;
};

type PricesFetchResponse = {
  requested_symbols: number;
  fetched_quotes: number;
  inserted_prices: number;
  updated_prices: number;
  stored_quotes: number;
  missing_count: number;
  error_count: number;
  recalculation_symbols: number;
  message: string;
};

type DividendsFetchResponse = {
  requested_symbols: number;
  processed_symbols: number;
  failed_symbols: number;
  empty_symbols: number;
  inserted_rows: number;
  updated_rows: number;
  recalculation_symbols: number;
  error_count: number;
  message: string;
};

type DividendsBackfillResponse = {
  requested_symbols: number;
  processed_symbols: number;
  failed_symbols: number;
  empty_symbols: number;
  inserted_rows: number;
  updated_rows: number;
  error_count: number;
  message: string;
};

type PriceHistoryBackfillResponse = {
  requested_symbols: number;
  processed_symbols: number;
  failed_symbols: number;
  empty_symbols: number;
  inserted_rows: number;
  updated_rows: number;
  from_date: string;
  to_date: string;
  error_count: number;
  message: string;
};

type BenchmarksFetchResponse = {
  inserted: number;
  updated: number;
  failed: number;
  recalculation_symbols: number;
  error_count: number;
  rates: string[];
  message: string;
};

type NewsScoutResponse = {
  symbols_queried: number;
  articles_fetched: number;
  sites_seen: number;
  sites_classified: number;
  sites_unclassified: number;
  upserted: number;
  error_count: number;
  message: string;
};

type SecFilingCategoryDetail = {
  category: string;
  count: number;
  sample_symbols: string[];
};

type SecFilingClassifyResponse = {
  symbols_processed: number;
  filings_fetched: number;
  filings_classified: number;
  filings_skipped_existing: number;
  high: number;
  medium: number;
  low: number;
  errors: number;
  error_messages: string[];
  skipped_no_fmp_key: boolean;
  skipped_no_llm_key: boolean;
  category_breakdown: SecFilingCategoryDetail[];
  message: string;
};

type SyncCikMappingsResponse = {
  tickers_in_sec_file: number;
  symbols_checked: number;
  symbols_updated: number;
  symbols_already_set: number;
  symbols_not_found: number;
  errors: string[];
  message: string;
};

type CalculationsRunResponse = {
  processed: number;
  updated: number;
  created: number;
  skipped: number;
  message: string;
};

type BulkCreditRatingsUploadResponse = {
  rows_processed: number;
  rows_updated: number;
  rows_skipped: number;
  errors: string[];
};

type EarningsFetchResponse = {
  calendar_rows_fetched: number;
  symbols_matched: number;
  securities_updated: number;
  eps_backfilled: number;
  error_count: number;
  message: string;
};

type IPOScrapeResponse = {
  tickers_found: number;
  new_tickers: number;
  inserted: number;
  skipped: number;
  errors: string[];
  new_symbols: string[];
  message: string;
};

type JobLogEntry = {
  id: number;
  job_name: string;
  trigger: string;
  status: string;
  summary: Record<string, string | number | null>;
  timestamp: string;
  duration_ms: number | null;
  error_message: string | null;
};

type JobLogStats = {
  by_job: Record<string, Record<string, number>>;
  totals: { ok: number; error: number; skipped: number };
};

type SchedulerJob = {
  job_id: string;
  job_name: string;
  next_run_time: string | null;
  cron_expression: string | null;
  status: "active" | "paused" | string;
};

type SchedulerJobAction = "pause" | "resume" | "trigger" | "schedule";

type NewsPublisherAuditEntry = {
  id: number;
  site: string;
  first_seen: string;
  last_seen: string;
  article_count: number;
  example_headline: string | null;
  is_classified: boolean;
};

type NewsPublisherAuditResponse = {
  entries: NewsPublisherAuditEntry[];
  total: number;
};

type AdminSecurityResponse = {
  symbol: string;
  company_name: string;
  common_stock_symbol: string | null;
  cusip: string | null;
  sector: string | null;
  sic_classification: string | null;
  gics_industry: string | null;
  security_type: string | null;
  rate_type: string | null;
  fi_type: string | null;
  exchange: string | null;
  par: number | null;
  coupon: number | null;
  annual_amount: number | null;
  frequency: number | null;
  distribution_dates: string | null;
  call_date: string | null;
  maturity_date: string | null;
  is_cumulative: boolean;
  is_suspended: boolean;
  issue_size: number | null;
  market_cap: number | null;
  seniority: string | null;
  is_tax_deductible: boolean | null;
  sp_rating: string | null;
  sp_outlook: string | null;
  sp_date: string | null;
  moodys_rating: string | null;
  moodys_outlook: string | null;
  moodys_date: string | null;
  fitch_rating: string | null;
  fitch_outlook: string | null;
  fitch_date: string | null;
};

type SecuritySearchResult = {
  symbol: string;
  company_name: string;
};

type SecurityForm = {
  symbol: string;
  company_name: string;
  common_stock_symbol: string;
  cusip: string;
  sector: string;
  sic_classification: string;
  gics_industry: string;
  security_type: string;
  rate_type: string;
  fi_type: string;
  exchange: string;
  par: string;
  coupon: string;
  annual_amount: string;
  frequency: string;
  distribution_dates: string;
  call_date: string;
  maturity_date: string;
  issue_size: string;
  market_cap: string;
  seniority: string;
  is_cumulative: boolean;
  is_suspended: boolean;
  is_tax_deductible: boolean;
};

type RatingsForm = {
  sp_rating: string;
  sp_outlook: string;
  sp_date: string;
  moodys_rating: string;
  moodys_outlook: string;
  moodys_date: string;
  fitch_rating: string;
  fitch_outlook: string;
  fitch_date: string;
};

type NewSecurityForm = SecurityForm;

type DataQualityBucket = {
  count: number;
  symbols: SecuritySearchResult[];
};

type DataQualityResponse = {
  total_securities: number;
  missing_prices: number;
  missing_credit_ratings: number;
  missing_dividends_last_90d: number;
  suspended_dividends: number;
  stale_calculations: number;
  missing_call_date: number;
  missing_maturity_date: number;
  missing_prices_details: DataQualityBucket;
  missing_credit_ratings_details: DataQualityBucket;
  missing_dividends_last_90d_details: DataQualityBucket;
  suspended_dividends_details: DataQualityBucket;
  stale_calculations_details: DataQualityBucket;
  missing_call_date_details: DataQualityBucket;
  missing_maturity_date_details: DataQualityBucket;
};

const EMPTY_SECURITY_FORM: SecurityForm = {
  symbol: "",
  company_name: "",
  common_stock_symbol: "",
  cusip: "",
  sector: "",
  sic_classification: "",
  gics_industry: "",
  security_type: "",
  rate_type: "",
  fi_type: "",
  exchange: "",
  par: "",
  coupon: "",
  annual_amount: "",
  frequency: "",
  distribution_dates: "",
  call_date: "",
  maturity_date: "",
  issue_size: "",
  market_cap: "",
  seniority: "",
  is_cumulative: false,
  is_suspended: false,
  is_tax_deductible: false,
};

const EMPTY_RATINGS_FORM: RatingsForm = {
  sp_rating: "",
  sp_outlook: "",
  sp_date: "",
  moodys_rating: "",
  moodys_outlook: "",
  moodys_date: "",
  fitch_rating: "",
  fitch_outlook: "",
  fitch_date: "",
};

const EMPTY_NEW_SECURITY_FORM: NewSecurityForm = {
  ...EMPTY_SECURITY_FORM,
};

const SCHEDULER_JOB_TO_LOG_NAME: Record<string, string> = {
  fetch_etf_holdings_daily: "etf_holdings_fetch",
  dedupe_pff_etf_holdings_weekdays: "pff_holdings_dedupe",
  fetch_prices_market_hours: "price_fetch",
  fetch_earnings_daily: "earnings_fetch",
  fetch_dividends_daily: "dividend_fetch",
  fetch_news_5min: "news_fetch",
  scout_news_publishers_daily: "news_scout",
  classify_sec_filings_30min: "sec_filings_classify",
  poll_edgar_rss_2min: "edgar_rss_poll",
  sync_cik_mappings_daily: "sync_cik_mappings",
  classify_news_5min: "news_classify",
  purge_job_logs_daily: "job_log_purge",
  scrape_ipo_listings_daily: "ipo_scrape",
  freshness_monitor_market: "freshness_monitor",
  freshness_monitor_hourly: "freshness_monitor",
  send_alert_emails_5min: "send_alert_emails",
  send_price_alerts_5min: "send_price_alerts",
  post_twitter_alerts: "post_twitter_alerts",
};

const stringOrNull = (value: string): string | null => {
  const trimmed = value.trim();
  return trimmed ? trimmed : null;
};

const numberOrNull = (value: string): number | null => {
  const trimmed = value.trim();
  if (!trimmed) return null;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
};

const getErrorMessage = (err: unknown, fallback: string): string => {
  if (err instanceof Error) {
    const withRaw = err as Error & { rawDetail?: unknown };
    if (typeof withRaw.rawDetail === "string" && withRaw.rawDetail.trim()) {
      return withRaw.rawDetail;
    }
    return err.message;
  }
  return fallback;
};

const buildSecurityPayload = (form: SecurityForm) => ({
  symbol: stringOrNull(form.symbol),
  company_name: stringOrNull(form.company_name),
  common_stock_symbol: stringOrNull(form.common_stock_symbol),
  cusip: stringOrNull(form.cusip),
  sector: stringOrNull(form.sector),
  sic_classification: stringOrNull(form.sic_classification),
  gics_industry: stringOrNull(form.gics_industry),
  security_type: stringOrNull(form.security_type),
  rate_type: stringOrNull(form.rate_type),
  fi_type: stringOrNull(form.fi_type),
  exchange: stringOrNull(form.exchange),
  par: numberOrNull(form.par),
  coupon: numberOrNull(form.coupon),
  annual_amount: numberOrNull(form.annual_amount),
  frequency: numberOrNull(form.frequency),
  distribution_dates: stringOrNull(form.distribution_dates),
  call_date: stringOrNull(form.call_date),
  maturity_date: stringOrNull(form.maturity_date),
  issue_size: numberOrNull(form.issue_size),
  market_cap: numberOrNull(form.market_cap),
  seniority: stringOrNull(form.seniority),
  is_cumulative: form.is_cumulative,
  is_suspended: form.is_suspended,
  is_tax_deductible: form.is_tax_deductible,
});

export default function AdminPage() {
  const { data: session } = useSession();
  const accessToken = session?.accessToken;
  const canUseAdminApi = Boolean(session?.user?.isAdmin && accessToken);

  // Tab state — persisted in URL hash (e.g. /admin#data-feeds)
  const [activeTab, setActiveTab] = useState<AdminTab>("system-overview");
  useEffect(() => {
    const hash = window.location.hash.replace("#", "") as AdminTab;
    const valid: AdminTab[] = ["system-overview", "data-feeds", "classification", "securities", "users", "activity-log"];
    if (valid.includes(hash)) setActiveTab(hash);
  }, []);
  const handleTabChange = (tab: AdminTab) => {
    setActiveTab(tab);
    window.location.hash = tab;
  };

  const [symbolInput, setSymbolInput] = useState("");
  const [searchResults, setSearchResults] = useState<SecuritySearchResult[]>([]);
  const [searchLoading, setSearchLoading] = useState(false);
  const [activeSymbol, setActiveSymbol] = useState<string | null>(null);
  const [securityForm, setSecurityForm] = useState<SecurityForm>(EMPTY_SECURITY_FORM);
  const [ratingsForm, setRatingsForm] = useState<RatingsForm>(EMPTY_RATINGS_FORM);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  // New Security section
  const [newSecurityForm, setNewSecurityForm] = useState<NewSecurityForm>(EMPTY_NEW_SECURITY_FORM);
  const [createSecurityLoading, setCreateSecurityLoading] = useState(false);
  const [createSecurityError, setCreateSecurityError] = useState<string | null>(null);
  const [createSecuritySuccess, setCreateSecuritySuccess] = useState<string | null>(null);
  const [deleteSecurityLoading, setDeleteSecurityLoading] = useState(false);

  // ETF Holdings section
  const [etfStatus, setEtfStatus] = useState<EtfHoldingsStatusResponse | null>(null);
  const [etfStatusLoading, setEtfStatusLoading] = useState(false);
  const [etfError, setEtfError] = useState<string | null>(null);
  const [etfSuccess, setEtfSuccess] = useState<string | null>(null);
  const etfPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // News Fetch (manual run) section
  const [newsFetchRunning, setNewsFetchRunning] = useState(false);
  const [newsFetchResult, setNewsFetchResult] = useState<NewsFetchResponse | null>(null);
  const [newsFetchError, setNewsFetchError] = useState<string | null>(null);

  // News Reset Noise section
  const [resetNoiseRunning, setResetNoiseRunning] = useState(false);
  const [resetNoiseResult, setResetNoiseResult] = useState<{ noise_reset: number; error_reset: number; message: string } | null>(null);
  const [resetNoiseError, setResetNoiseError] = useState<string | null>(null);

  // 39.48: Classification stats
  type ClassificationStats = {
    total_classified: number;
    classified_today: number;
    classified_this_week: number;
    by_impact_level: Record<string, number>;
    by_classified_by: Record<string, number>;
    awaiting_llm: number;
    last_classified_at: string | null;
  };
  const [classStats, setClassStats] = useState<ClassificationStats | null>(null);
  const [classStatsLoading, setClassStatsLoading] = useState(false);
  const [classStatsError, setClassStatsError] = useState<string | null>(null);

  // 39.49: Override / reclassify
  const [overrideArticleId, setOverrideArticleId] = useState("");
  const [overrideLevel, setOverrideLevel] = useState("low");
  const [overrideCategory, setOverrideCategory] = useState("");
  const [overrideReason, setOverrideReason] = useState("");
  const [overrideRunning, setOverrideRunning] = useState(false);
  const [overrideResult, setOverrideResult] = useState<string | null>(null);
  const [overrideError, setOverrideError] = useState<string | null>(null);
  const [reclassifyId, setReclassifyId] = useState("");
  const [reclassifyRunning, setReclassifyRunning] = useState(false);
  const [reclassifyResult, setReclassifyResult] = useState<string | null>(null);
  const [reclassifyError, setReclassifyError] = useState<string | null>(null);

  // 39.50: Audit log
  type AuditItem = {
    id: number;
    headline: string;
    source_url: string;
    source_name: string | null;
    published_at: string | null;
    impact_level: string | null;
    impact_category: string | null;
    impact_reason: string | null;
    expected_price_move: string | null;
    classified_by: string | null;
    classified_at: string | null;
    keyword_score: number | null;
    matched_categories: string[];
  };
  const [auditItems, setAuditItems] = useState<AuditItem[]>([]);
  const [auditTotal, setAuditTotal] = useState(0);
  const [auditLoading2, setAuditLoading2] = useState(false);
  const [auditError2, setAuditError2] = useState<string | null>(null);
  const [auditImpactFilter, setAuditImpactFilter] = useState("");
  const [auditClassifiedByFilter, setAuditClassifiedByFilter] = useState("");
  const [auditPage, setAuditPage] = useState(1);
  const [auditSearch, setAuditSearch] = useState("");
  const AUDIT_PAGE_SIZE = 50;

  // News Publisher Audit section
  const [auditData, setAuditData] = useState<NewsPublisherAuditResponse | null>(null);
  const [auditLoading, setAuditLoading] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  // Bulk CSV ratings upload
  const [ratingsCsvFile, setRatingsCsvFile] = useState<File | null>(null);
  const [ratingsCsvUploading, setRatingsCsvUploading] = useState(false);
  const [ratingsCsvResult, setRatingsCsvResult] = useState<BulkCreditRatingsUploadResponse | null>(null);
  const [ratingsCsvError, setRatingsCsvError] = useState<string | null>(null);

  // Data quality dashboard
  const [dataQuality, setDataQuality] = useState<DataQualityResponse | null>(null);
  const [dataQualityLoading, setDataQualityLoading] = useState(false);
  const [dataQualityError, setDataQualityError] = useState<string | null>(null);

  // Prices Fetch section
  const [pricesFetchRunning, setPricesFetchRunning] = useState(false);
  const [pricesFetchResult, setPricesFetchResult] = useState<PricesFetchResponse | null>(null);
  const [pricesFetchError, setPricesFetchError] = useState<string | null>(null);

  // Dividends Fetch section
  const [dividendsFetchRunning, setDividendsFetchRunning] = useState(false);
  const [dividendsFetchResult, setDividendsFetchResult] = useState<DividendsFetchResponse | null>(null);
  const [dividendsFetchError, setDividendsFetchError] = useState<string | null>(null);

  // Dividends Backfill section
  const [dividendsBackfillRunning, setDividendsBackfillRunning] = useState(false);
  const [dividendsBackfillResult, setDividendsBackfillResult] = useState<DividendsBackfillResponse | null>(null);
  const [dividendsBackfillError, setDividendsBackfillError] = useState<string | null>(null);

  // Price History Backfill section
  const [priceHistoryFromDate, setPriceHistoryFromDate] = useState("");
  const [priceHistoryToDate, setPriceHistoryToDate] = useState("");
  const [priceHistoryRunning, setPriceHistoryRunning] = useState(false);
  const [priceHistoryResult, setPriceHistoryResult] = useState<PriceHistoryBackfillResponse | null>(null);
  const [priceHistoryError, setPriceHistoryError] = useState<string | null>(null);

  // Benchmarks Fetch section
  const [benchmarksFetchRunning, setBenchmarksFetchRunning] = useState(false);
  const [benchmarksFetchResult, setBenchmarksFetchResult] = useState<BenchmarksFetchResponse | null>(null);
  const [benchmarksFetchError, setBenchmarksFetchError] = useState<string | null>(null);

  // News Scout section
  const [newsScoutRunning, setNewsScoutRunning] = useState(false);
  const [newsScoutResult, setNewsScoutResult] = useState<NewsScoutResponse | null>(null);
  const [newsScoutError, setNewsScoutError] = useState<string | null>(null);

  // SEC Filing Classify section
  const [secFilingClassifyRunning, setSecFilingClassifyRunning] = useState(false);
  const [secFilingClassifyResult, setSecFilingClassifyResult] = useState<SecFilingClassifyResponse | null>(null);
  const [secFilingClassifyError, setSecFilingClassifyError] = useState<string | null>(null);

  // Sync CIK Mappings section
  const [syncCikRunning, setSyncCikRunning] = useState(false);
  const [syncCikResult, setSyncCikResult] = useState<SyncCikMappingsResponse | null>(null);
  const [syncCikError, setSyncCikError] = useState<string | null>(null);

  // News Enrich Summaries section
  type EnrichSummariesResult = { enriched: number; skipped: number; errors: number; duration_ms: number; message: string };
  const [newsEnrichRunning, setNewsEnrichRunning] = useState(false);
  const [newsEnrichResult, setNewsEnrichResult] = useState<EnrichSummariesResult | null>(null);
  const [newsEnrichError, setNewsEnrichError] = useState<string | null>(null);

  // SEC Enrich Summaries section
  const [secEnrichRunning, setSecEnrichRunning] = useState(false);
  const [secEnrichResult, setSecEnrichResult] = useState<EnrichSummariesResult | null>(null);
  const [secEnrichError, setSecEnrichError] = useState<string | null>(null);

  // SEC Filing Classification Stats
  type SecFilingStats = {
    total_classified: number;
    classified_today: number;
    classified_this_week: number;
    by_impact_level: Record<string, number>;
    by_classified_by: Record<string, number>;
    by_form_type: Record<string, number>;
    last_classified_at: string | null;
  };
  const [secStats, setSecStats] = useState<SecFilingStats | null>(null);
  const [secStatsLoading, setSecStatsLoading] = useState(false);
  const [secStatsError, setSecStatsError] = useState<string | null>(null);

  // SEC Filing Override / Reclassify
  const [secOverrideFilingId, setSecOverrideFilingId] = useState("");
  const [secOverrideLevel, setSecOverrideLevel] = useState("low");
  const [secOverrideCategory, setSecOverrideCategory] = useState("");
  const [secOverrideReason, setSecOverrideReason] = useState("");
  const [secOverrideRunning, setSecOverrideRunning] = useState(false);
  const [secOverrideResult, setSecOverrideResult] = useState<string | null>(null);
  const [secOverrideError, setSecOverrideError] = useState<string | null>(null);
  const [secReclassifyId, setSecReclassifyId] = useState("");
  const [secReclassifyRunning, setSecReclassifyRunning] = useState(false);
  const [secReclassifyResult, setSecReclassifyResult] = useState<string | null>(null);
  const [secReclassifyError, setSecReclassifyError] = useState<string | null>(null);

  // SEC Filing Audit Log
  type SecAuditItem = {
    id: number;
    symbol: string;
    form_type: string | null;
    filing_date: string | null;
    filing_url: string;
    impact_level: string | null;
    impact_category: string | null;
    impact_reason: string | null;
    expected_price_move: string | null;
    classified_by: string | null;
    classified_at: string | null;
    matched_8k_items: string[];
    affected_preferred_tickers: string[];
  };
  const [secAuditItems, setSecAuditItems] = useState<SecAuditItem[]>([]);
  const [secAuditTotal, setSecAuditTotal] = useState(0);
  const [secAuditLoading, setSecAuditLoading] = useState(false);
  const [secAuditError, setSecAuditError] = useState<string | null>(null);
  const [secAuditImpactFilter, setSecAuditImpactFilter] = useState("");
  const [secAuditFormTypeFilter, setSecAuditFormTypeFilter] = useState("");
  const [secAuditPage, setSecAuditPage] = useState(1);
  const [secAuditSearch, setSecAuditSearch] = useState("");
  const SEC_AUDIT_PAGE_SIZE = 50;

  // Calculations section
  const [calcSymbolsInput, setCalcSymbolsInput] = useState("");
  const [calcRunning, setCalcRunning] = useState(false);
  const [calcResult, setCalcResult] = useState<CalculationsRunResponse | null>(null);
  const [calcError, setCalcError] = useState<string | null>(null);

  // Earnings Fetch section
  const [earningsFetchRunning, setEarningsFetchRunning] = useState(false);
  const [earningsFetchResult, setEarningsFetchResult] = useState<EarningsFetchResponse | null>(null);
  const [earningsFetchError, setEarningsFetchError] = useState<string | null>(null);

  const [ipoScrapeRunning, setIpoScrapeRunning] = useState(false);
  const [ipoScrapeResult, setIpoScrapeResult] = useState<IPOScrapeResponse | null>(null);
  const [ipoScrapeError, setIpoScrapeError] = useState<string | null>(null);

  // Users management section
  type AdminUser = {
    id: number;
    email: string;
    display_name: string | null;
    is_admin: boolean;
    subscription_tier: string;
    stripe_customer_id: string | null;
    stripe_subscription_id: string | null;
    subscription_valid_until: string | null;
    created_at: string;
    last_login_at: string | null;
  };
  const [usersList, setUsersList] = useState<AdminUser[]>([]);
  const [usersLoading, setUsersLoading] = useState(false);
  const [usersError, setUsersError] = useState<string | null>(null);
  const [usersSearch, setUsersSearch] = useState("");
  const [editingUserId, setEditingUserId] = useState<number | null>(null);
  const [editTier, setEditTier] = useState("free");
  const [editValidUntil, setEditValidUntil] = useState("");
  const [editSaving, setEditSaving] = useState(false);
  const [usersSuccess, setUsersSuccess] = useState<string | null>(null);

  // Activity Log section
  const [jobLog, setJobLog] = useState<JobLogEntry[] | null>(null);
  const [jobLogLoading, setJobLogLoading] = useState(false);
  const [jobLogError, setJobLogError] = useState<string | null>(null);
  const jobLogPollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const [jobLogStats, setJobLogStats] = useState<JobLogStats | null>(null);
  const [jobLogFilterName, setJobLogFilterName] = useState("");
  const [jobLogFilterStatus, setJobLogFilterStatus] = useState("");
  const [jobLogFilterFrom, setJobLogFilterFrom] = useState("");
  const [jobLogFilterTo, setJobLogFilterTo] = useState("");
  const [jobLogPage, setJobLogPage] = useState(0);
  const JOB_LOG_PAGE_SIZE = 50;
  const [schedulerJobs, setSchedulerJobs] = useState<SchedulerJob[]>([]);
  const [schedulerLoading, setSchedulerLoading] = useState(false);
  const [schedulerError, setSchedulerError] = useState<string | null>(null);
  const [schedulerSuccess, setSchedulerSuccess] = useState<string | null>(null);
  const [schedulerActionByJob, setSchedulerActionByJob] = useState<Record<string, SchedulerJobAction | null>>({});
  const [scheduleEditorJobId, setScheduleEditorJobId] = useState<string | null>(null);
  const [scheduleEditorValue, setScheduleEditorValue] = useState("");
  const [scheduleEditorError, setScheduleEditorError] = useState<string | null>(null);

  type PffHoldingsDedupeResponse = {
    snapshot_dates_checked: number;
    duplicate_groups_found: number;
    rows_deleted: number;
    deleted_row_ids_sample: number[];
    duration_ms: number;
    message: string;
  };
  const [pffDedupeRunning, setPffDedupeRunning] = useState(false);
  const [pffDedupeResult, setPffDedupeResult] = useState<PffHoldingsDedupeResponse | null>(null);
  const [pffDedupeError, setPffDedupeError] = useState<string | null>(null);

  useEffect(() => {
    const query = symbolInput.trim();
    if (!canUseAdminApi || query.length < 2) {
      setSearchResults([]);
      setSearchLoading(false);
      return;
    }

    const timeoutId = setTimeout(async () => {
      setSearchLoading(true);
      try {
        const results = await apiGet<SecuritySearchResult[]>(
          `/api/admin/securities/search?q=${encodeURIComponent(query)}&limit=8`,
          { headers: buildAuthHeaders(accessToken) }
        );
        setSearchResults(results);
      } catch {
        setSearchResults([]);
      } finally {
        setSearchLoading(false);
      }
    }, 250);

    return () => clearTimeout(timeoutId);
  }, [symbolInput, canUseAdminApi, accessToken]);

  const authHeaders = buildAuthHeaders(accessToken);

  const applyResponseToForms = (data: AdminSecurityResponse) => {
    setActiveSymbol(data.symbol);
    setSymbolInput(data.symbol);
    setSecurityForm({
      symbol: data.symbol ?? "",
      company_name: data.company_name ?? "",
      common_stock_symbol: data.common_stock_symbol ?? "",
      cusip: data.cusip ?? "",
      sector: data.sector ?? "",
      sic_classification: data.sic_classification ?? "",
      gics_industry: data.gics_industry ?? "",
      security_type: data.security_type ?? "",
      rate_type: data.rate_type ?? "",
      fi_type: data.fi_type ?? "",
      exchange: data.exchange ?? "",
      par: data.par != null ? String(data.par) : "",
      coupon: data.coupon != null ? String(data.coupon) : "",
      annual_amount: data.annual_amount != null ? String(data.annual_amount) : "",
      frequency: data.frequency != null ? String(data.frequency) : "",
      distribution_dates: data.distribution_dates ?? "",
      call_date: data.call_date ?? "",
      maturity_date: data.maturity_date ?? "",
      issue_size: data.issue_size != null ? String(data.issue_size) : "",
      market_cap: data.market_cap != null ? String(data.market_cap) : "",
      seniority: data.seniority ?? "",
      is_cumulative: data.is_cumulative,
      is_suspended: data.is_suspended,
      is_tax_deductible: Boolean(data.is_tax_deductible),
    });
    setRatingsForm({
      sp_rating: data.sp_rating ?? "",
      sp_outlook: data.sp_outlook ?? "",
      sp_date: data.sp_date ?? "",
      moodys_rating: data.moodys_rating ?? "",
      moodys_outlook: data.moodys_outlook ?? "",
      moodys_date: data.moodys_date ?? "",
      fitch_rating: data.fitch_rating ?? "",
      fitch_outlook: data.fitch_outlook ?? "",
      fitch_date: data.fitch_date ?? "",
    });
  };

  // ── ETF Holdings helpers ──────────────────────────────────────────────────

  const loadEtfStatus = async () => {
    if (!authHeaders) return;
    setEtfStatusLoading(true);
    try {
      const data = await apiGet<EtfHoldingsStatusResponse>(
        "/api/admin/etf-holdings/status",
        { headers: authHeaders }
      );
      setEtfStatus(data);
    } catch (err) {
      setEtfError(err instanceof Error ? err.message : "Failed to load ETF status.");
    } finally {
      setEtfStatusLoading(false);
    }
  };

  const triggerEtfFetch = async (symbols?: string[]) => {
    if (!authHeaders) {
      setEtfError("Your admin session is not ready.");
      return;
    }
    setEtfError(null);
    setEtfSuccess(null);
    try {
      const resp = await apiPost<EtfFetchResponse, { etf_symbols?: string[] }>(
        "/api/admin/etf-holdings/fetch",
        symbols ? { etf_symbols: symbols } : {},
        { headers: authHeaders }
      );
      setEtfSuccess(resp.message);
      // Refresh status immediately, then poll while fetches are running
      await loadEtfStatus();
      startEtfPoll();
    } catch (err) {
      setEtfError(err instanceof Error ? err.message : "Fetch trigger failed.");
    }
  };

  const startEtfPoll = () => {
    if (etfPollRef.current) return;
    etfPollRef.current = setInterval(async () => {
      if (!authHeaders) return;
      try {
        const data = await apiGet<EtfHoldingsStatusResponse>(
          "/api/admin/etf-holdings/status",
          { headers: authHeaders }
        );
        setEtfStatus(data);
        const anyRunning = data.etfs.some((e) => e.is_running);
        if (!anyRunning) {
          clearInterval(etfPollRef.current!);
          etfPollRef.current = null;
        }
      } catch {
        clearInterval(etfPollRef.current!);
        etfPollRef.current = null;
      }
    }, 4000);
  };

  // ── News Fetch (manual run) helpers ────────────────────────────────────────

  const runNewsFetch = async () => {
    if (!authHeaders) {
      setNewsFetchError("Your admin session is not ready.");
      return;
    }
    setNewsFetchError(null);
    setNewsFetchResult(null);
    setNewsFetchRunning(true);
    try {
      const data = await apiPost<NewsFetchResponse, void>(
        "/api/admin/news/fetch",
        undefined,
        { headers: authHeaders }
      );
      setNewsFetchResult(data);
      loadJobLog();
    } finally {
      setNewsFetchRunning(false);
    }
  };

  const runResetNoise = async () => {
    if (!authHeaders) {
      setResetNoiseError("Your admin session is not ready.");
      return;
    }
    setResetNoiseError(null);
    setResetNoiseResult(null);
    setResetNoiseRunning(true);
    try {
      const data = await apiPost<{ noise_reset: number; error_reset: number; message: string }, void>(
        "/api/admin/news/reset-noise",
        undefined,
        { headers: authHeaders }
      );
      setResetNoiseResult(data);
    } catch (err) {
      setResetNoiseError(err instanceof Error ? err.message : "Reset failed.");
    } finally {
      setResetNoiseRunning(false);
    }
  };

  // ── 39.48: Classification Stats ───────────────────────────────────────────

  const loadClassStats = async () => {
    if (!authHeaders) return;
    setClassStatsError(null);
    setClassStatsLoading(true);
    try {
      const data = await apiGet<ClassificationStats>(
        "/api/admin/news/classification-stats",
        { headers: authHeaders }
      );
      setClassStats(data);
    } catch (err) {
      setClassStatsError(err instanceof Error ? err.message : "Failed to load stats.");
    } finally {
      setClassStatsLoading(false);
    }
  };

  // ── 39.49: Override / Reclassify ──────────────────────────────────────────

  const runOverride = async () => {
    if (!authHeaders) return;
    const id = parseInt(overrideArticleId, 10);
    if (isNaN(id)) { setOverrideError("Enter a valid article ID."); return; }
    setOverrideError(null);
    setOverrideResult(null);
    setOverrideRunning(true);
    try {
      const data = await apiPost<{ article_id: number; message: string }, object>(
        "/api/admin/news/override",
        { article_id: id, impact_level: overrideLevel, impact_category: overrideCategory || undefined, reason: overrideReason || undefined },
        { headers: authHeaders }
      );
      setOverrideResult(data.message);
    } catch (err) {
      setOverrideError(err instanceof Error ? err.message : "Override failed.");
    } finally {
      setOverrideRunning(false);
    }
  };

  const runReclassify = async () => {
    if (!authHeaders) return;
    const id = parseInt(reclassifyId, 10);
    if (isNaN(id)) { setReclassifyError("Enter a valid article ID."); return; }
    setReclassifyError(null);
    setReclassifyResult(null);
    setReclassifyRunning(true);
    try {
      const data = await apiPost<{ article_id: number; message: string }, void>(
        `/api/admin/news/reclassify/${id}`,
        undefined,
        { headers: authHeaders }
      );
      setReclassifyResult(data.message);
    } catch (err) {
      setReclassifyError(err instanceof Error ? err.message : "Reclassify failed.");
    } finally {
      setReclassifyRunning(false);
    }
  };

  // ── 39.50: Classification Audit Log ──────────────────────────────────────

  const loadAuditLog = async (page = auditPage) => {
    if (!authHeaders) return;
    setAuditError2(null);
    setAuditLoading2(true);
    try {
      const params = new URLSearchParams({
        limit: String(AUDIT_PAGE_SIZE),
        offset: String((page - 1) * AUDIT_PAGE_SIZE),
      });
      if (auditImpactFilter) params.set("impact", auditImpactFilter);
      if (auditClassifiedByFilter) params.set("classified_by", auditClassifiedByFilter);
      if (auditSearch.trim()) params.set("search", auditSearch.trim());
      const data = await apiGet<{ total: number; items: AuditItem[] }>(
        `/api/admin/news/classification-audit?${params.toString()}`,
        { headers: authHeaders }
      );
      setAuditItems(data.items);
      setAuditTotal(data.total);
      setAuditPage(page);
    } catch (err) {
      setAuditError2(err instanceof Error ? err.message : "Failed to load audit log.");
    } finally {
      setAuditLoading2(false);
    }
  };

  // ── News Publisher Audit helpers ───────────────────────────────────────────

  const loadAudit = async () => {
    if (!authHeaders) return;
    setAuditLoading(true);
    setAuditError(null);
    try {
      const data = await apiGet<NewsPublisherAuditResponse>(
        "/api/admin/news-publisher-audit",
        { headers: authHeaders }
      );
      setAuditData(data);
    } catch (err) {
      setAuditError(err instanceof Error ? err.message : "Failed to load audit.");
    } finally {
      setAuditLoading(false);
    }
  };

  // ── SEC Filing Classify helpers ─────────────────────────────────────────

  const runSecFilingClassify = async () => {
    if (!authHeaders) { setSecFilingClassifyError("Your admin session is not ready."); return; }
    setSecFilingClassifyError(null);
    setSecFilingClassifyResult(null);
    setSecFilingClassifyRunning(true);
    try {
      const data = await apiPost<SecFilingClassifyResponse, void>(
        "/api/admin/sec-filings/classify", undefined, { headers: authHeaders }
      );
      setSecFilingClassifyResult(data);
      loadJobLog();
    } catch (err) {
      setSecFilingClassifyError(err instanceof Error ? err.message : "SEC filing classify failed.");
    } finally {
      setSecFilingClassifyRunning(false);
    }
  };

  // ── Sync CIK Mappings helper ─────────────────────────────────────────────

  const runSyncCik = async () => {
    if (!authHeaders) { setSyncCikError("Your admin session is not ready."); return; }
    setSyncCikError(null);
    setSyncCikResult(null);
    setSyncCikRunning(true);
    try {
      const data = await apiPost<SyncCikMappingsResponse, void>(
        "/api/admin/sync-cik-mappings", undefined, { headers: authHeaders }
      );
      setSyncCikResult(data);
      loadJobLog();
    } catch (err) {
      setSyncCikError(err instanceof Error ? err.message : "CIK sync failed.");
    } finally {
      setSyncCikRunning(false);
    }
  };

  // ── Enrich Summary handlers ───────────────────────────────────────────────

  const runNewsEnrich = async () => {
    if (!authHeaders) { setNewsEnrichError("Your admin session is not ready."); return; }
    setNewsEnrichError(null);
    setNewsEnrichResult(null);
    setNewsEnrichRunning(true);
    try {
      const data = await apiPost<EnrichSummariesResult, void>(
        "/api/admin/news/enrich-summaries", undefined, { headers: authHeaders }
      );
      setNewsEnrichResult(data);
      loadJobLog();
    } catch (err) {
      setNewsEnrichError(err instanceof Error ? err.message : "News enrich failed.");
    } finally {
      setNewsEnrichRunning(false);
    }
  };

  const runSecEnrich = async () => {
    if (!authHeaders) { setSecEnrichError("Your admin session is not ready."); return; }
    setSecEnrichError(null);
    setSecEnrichResult(null);
    setSecEnrichRunning(true);
    try {
      const data = await apiPost<EnrichSummariesResult, void>(
        "/api/admin/sec-filings/enrich-summaries", undefined, { headers: authHeaders }
      );
      setSecEnrichResult(data);
      loadJobLog();
    } catch (err) {
      setSecEnrichError(err instanceof Error ? err.message : "SEC enrich failed.");
    } finally {
      setSecEnrichRunning(false);
    }
  };

  // ── SEC Filing Classification Stats ──────────────────────────────────────

  const loadSecStats = async () => {
    if (!authHeaders) return;
    setSecStatsError(null);
    setSecStatsLoading(true);
    try {
      const data = await apiGet<SecFilingStats>(
        "/api/admin/sec-filings/classification-stats", { headers: authHeaders }
      );
      setSecStats(data);
    } catch (err) {
      setSecStatsError(err instanceof Error ? err.message : "Failed to load SEC stats.");
    } finally {
      setSecStatsLoading(false);
    }
  };

  // ── SEC Filing Override / Reclassify ─────────────────────────────────────

  const runSecOverride = async () => {
    if (!authHeaders) return;
    const id = parseInt(secOverrideFilingId, 10);
    if (isNaN(id)) { setSecOverrideError("Enter a valid filing ID."); return; }
    setSecOverrideError(null);
    setSecOverrideResult(null);
    setSecOverrideRunning(true);
    try {
      const data = await apiPost<{ filing_id: number; message: string }, object>(
        "/api/admin/sec-filings/override",
        { filing_id: id, impact_level: secOverrideLevel, impact_category: secOverrideCategory || undefined, reason: secOverrideReason || undefined },
        { headers: authHeaders }
      );
      setSecOverrideResult(data.message);
    } catch (err) {
      setSecOverrideError(err instanceof Error ? err.message : "Override failed.");
    } finally {
      setSecOverrideRunning(false);
    }
  };

  const runSecReclassify = async () => {
    if (!authHeaders) return;
    const id = parseInt(secReclassifyId, 10);
    if (isNaN(id)) { setSecReclassifyError("Enter a valid filing ID."); return; }
    setSecReclassifyError(null);
    setSecReclassifyResult(null);
    setSecReclassifyRunning(true);
    try {
      const data = await apiPost<{ filing_id: number; message: string }, void>(
        `/api/admin/sec-filings/reclassify/${id}`, undefined, { headers: authHeaders }
      );
      setSecReclassifyResult(data.message);
    } catch (err) {
      setSecReclassifyError(err instanceof Error ? err.message : "Reclassify failed.");
    } finally {
      setSecReclassifyRunning(false);
    }
  };

  // ── SEC Filing Audit Log ──────────────────────────────────────────────────

  const loadSecAuditLog = async (page = secAuditPage) => {
    if (!authHeaders) return;
    setSecAuditError(null);
    setSecAuditLoading(true);
    try {
      const params = new URLSearchParams({
        limit: String(SEC_AUDIT_PAGE_SIZE),
        offset: String((page - 1) * SEC_AUDIT_PAGE_SIZE),
      });
      if (secAuditImpactFilter) params.set("impact", secAuditImpactFilter);
      if (secAuditFormTypeFilter) params.set("form_type", secAuditFormTypeFilter);
      if (secAuditSearch.trim()) params.set("search", secAuditSearch.trim());
      const data = await apiGet<{ total: number; items: SecAuditItem[] }>(
        `/api/admin/sec-filings/classification-audit?${params.toString()}`,
        { headers: authHeaders }
      );
      setSecAuditItems(data.items);
      setSecAuditTotal(data.total);
      setSecAuditPage(page);
    } catch (err) {
      setSecAuditError(err instanceof Error ? err.message : "Failed to load SEC audit log.");
    } finally {
      setSecAuditLoading(false);
    }
  };

  const loadDataQuality = async () => {
    setDataQualityError(null);
    try {
      const data = await apiGet<DataQualityResponse>(
        "/api/admin/data-quality",
        { headers: authHeaders }
      );
      setDataQuality(data);
    } catch (err) {
      setDataQualityError(err instanceof Error ? err.message : "Failed to load data quality.");
    } finally {
      setDataQualityLoading(false);
    }
  };

  // Load admin data when an authenticated admin session is available
  useEffect(() => {
    if (canUseAdminApi) {
      loadEtfStatus();
      loadAudit();
      loadDataQuality();
      loadJobLog();
      loadSchedulerJobs();
    }
    return () => {
      if (etfPollRef.current) {
        clearInterval(etfPollRef.current);
        etfPollRef.current = null;
      }
      if (jobLogPollRef.current) {
        clearInterval(jobLogPollRef.current);
        jobLogPollRef.current = null;
      }
    };
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [canUseAdminApi]);

  // ── Prices Fetch helpers ────────────────────────────────────────────────

  const runPricesFetch = async () => {
    if (!authHeaders) { setPricesFetchError("Your admin session is not ready."); return; }
    setPricesFetchError(null);
    setPricesFetchResult(null);
    setPricesFetchRunning(true);
    try {
      const data = await apiPost<PricesFetchResponse, void>(
        "/api/admin/prices/fetch", undefined, { headers: authHeaders }
      );
      setPricesFetchResult(data);
      loadJobLog();
    } catch (err) {
      setPricesFetchError(err instanceof Error ? err.message : "Prices fetch failed.");
    } finally {
      setPricesFetchRunning(false);
    }
  };

  // ── Dividends Fetch helpers ─────────────────────────────────────────────

  const runDividendsFetch = async () => {
    if (!authHeaders) { setDividendsFetchError("Your admin session is not ready."); return; }
    setDividendsFetchError(null);
    setDividendsFetchResult(null);
    setDividendsFetchRunning(true);
    try {
      const data = await apiPost<DividendsFetchResponse, void>(
        "/api/admin/dividends/fetch", undefined, { headers: authHeaders }
      );
      setDividendsFetchResult(data);
      loadJobLog();
    } catch (err) {
      setDividendsFetchError(err instanceof Error ? err.message : "Dividends fetch failed.");
    } finally {
      setDividendsFetchRunning(false);
    }
  };

  // ── Dividends Backfill helpers ──────────────────────────────────────────

  const runDividendsBackfill = async () => {
    if (!authHeaders) { setDividendsBackfillError("Your admin session is not ready."); return; }
    setDividendsBackfillError(null);
    setDividendsBackfillResult(null);
    setDividendsBackfillRunning(true);
    try {
      const data = await apiPost<DividendsBackfillResponse, void>(
        "/api/admin/dividends/backfill", undefined, { headers: authHeaders }
      );
      setDividendsBackfillResult(data);
      loadJobLog();
    } catch (err) {
      setDividendsBackfillError(err instanceof Error ? err.message : "Dividends backfill failed.");
    } finally {
      setDividendsBackfillRunning(false);
    }
  };

  // ── Price History Backfill helpers ─────────────────────────────────────

  const runPriceHistoryBackfill = async () => {
    if (!authHeaders) { setPriceHistoryError("Your admin session is not ready."); return; }
    setPriceHistoryError(null);
    setPriceHistoryResult(null);
    setPriceHistoryRunning(true);
    try {
      const data = await apiPost<PriceHistoryBackfillResponse, { from_date?: string; to_date?: string }>(
        "/api/admin/price-history/backfill",
        {
          from_date: priceHistoryFromDate.trim() || undefined,
          to_date: priceHistoryToDate.trim() || undefined,
        },
        { headers: authHeaders }
      );
      setPriceHistoryResult(data);
      loadJobLog();
    } catch (err) {
      setPriceHistoryError(err instanceof Error ? err.message : "Price history backfill failed.");
    } finally {
      setPriceHistoryRunning(false);
    }
  };

  // ── Benchmarks Fetch helpers ────────────────────────────────────────────

  const runBenchmarksFetch = async () => {
    if (!authHeaders) { setBenchmarksFetchError("Your admin session is not ready."); return; }
    setBenchmarksFetchError(null);
    setBenchmarksFetchResult(null);
    setBenchmarksFetchRunning(true);
    try {
      const data = await apiPost<BenchmarksFetchResponse, void>(
        "/api/admin/benchmarks/fetch", undefined, { headers: authHeaders }
      );
      setBenchmarksFetchResult(data);
      loadJobLog();
    } catch (err) {      setBenchmarksFetchError(err instanceof Error ? err.message : "Benchmarks fetch failed.");
    } finally {
      setBenchmarksFetchRunning(false);
    }
  };

  // ── News Scout helpers ──────────────────────────────────────────────────

  const runNewsScout = async () => {
    if (!authHeaders) { setNewsScoutError("Your admin session is not ready."); return; }
    setNewsScoutError(null);
    setNewsScoutResult(null);
    setNewsScoutRunning(true);
    try {
      const data = await apiPost<NewsScoutResponse, void>(
        "/api/admin/news/scout", undefined, { headers: authHeaders }
      );
      setNewsScoutResult(data);
      loadJobLog();
    } catch (err) {
      setNewsScoutError(err instanceof Error ? err.message : "News scout failed.");
    } finally {
      setNewsScoutRunning(false);
    }
  };

  // ── Calculations helpers ────────────────────────────────────────────────

  const runCalculations = async () => {
    if (!authHeaders) { setCalcError("Your admin session is not ready."); return; }
    setCalcError(null);
    setCalcResult(null);
    setCalcRunning(true);
    try {
      const symbols = calcSymbolsInput.trim()
        ? calcSymbolsInput.split(/[\s,]+/).map((s) => s.trim().toUpperCase()).filter(Boolean)
        : null;
      const data = await apiPost<CalculationsRunResponse, { symbols: string[] | null }>(
        "/api/admin/calculations/run",
        { symbols },
        { headers: authHeaders }
      );
      setCalcResult(data);
      loadJobLog();
    } catch (err) {
      setCalcError(err instanceof Error ? err.message : "Calculations run failed.");
    } finally {
      setCalcRunning(false);
    }
  };

  const runEarningsFetch = async () => {
    if (!authHeaders) { setEarningsFetchError("Your admin session is not ready."); return; }
    setEarningsFetchError(null);
    setEarningsFetchResult(null);
    setEarningsFetchRunning(true);
    try {
      const data = await apiPost<EarningsFetchResponse, void>(
        "/api/admin/earnings/fetch",
        undefined,
        { headers: authHeaders }
      );
      setEarningsFetchResult(data);
      loadJobLog();
    } catch (err) {
      setEarningsFetchError(err instanceof Error ? err.message : "Earnings fetch failed.");
    } finally {
      setEarningsFetchRunning(false);
    }
  };

  const runIpoScrape = async () => {
    if (!authHeaders) { setIpoScrapeError("Your admin session is not ready."); return; }
    setIpoScrapeError(null);
    setIpoScrapeResult(null);
    setIpoScrapeRunning(true);
    try {
      const data = await apiPost<IPOScrapeResponse, void>(
        "/api/admin/ipo-scraper/run",
        undefined,
        { headers: authHeaders }
      );
      setIpoScrapeResult(data);
      loadJobLog();
    } catch (err) {
      setIpoScrapeError(err instanceof Error ? err.message : "IPO scrape failed.");
    } finally {
      setIpoScrapeRunning(false);
    }
  };

  const loadUsers = async (search?: string) => {
    if (!authHeaders) return;
    setUsersLoading(true);
    setUsersError(null);
    try {
      const params = new URLSearchParams({ limit: "200", offset: "0" });
      if (search) params.set("q", search);
      const data = await apiGet<AdminUser[]>(`/api/admin/users?${params}`, { headers: authHeaders });
      setUsersList(data);
    } catch (err) {
      setUsersError(err instanceof Error ? err.message : "Failed to load users.");
    } finally {
      setUsersLoading(false);
    }
  };

  const saveSubscriptionOverride = async (userId: number) => {
    if (!authHeaders) return;
    setEditSaving(true);
    setUsersError(null);
    setUsersSuccess(null);
    try {
      const body: { subscription_tier: string; subscription_valid_until: string | null } = {
        subscription_tier: editTier,
        subscription_valid_until: editValidUntil || null,
      };
      const res = await apiPut<{ message: string }, typeof body>(
        `/api/admin/users/${userId}/subscription`,
        body,
        { headers: authHeaders },
      );
      setUsersSuccess(res.message);
      setEditingUserId(null);
      await loadUsers(usersSearch);
    } catch (err) {
      setUsersError(err instanceof Error ? err.message : "Failed to update subscription.");
    } finally {
      setEditSaving(false);
    }
  };

  const loadJobLog = async (page = jobLogPage) => {
    if (!authHeaders) return;
    setJobLogLoading(true);
    setJobLogError(null);
    try {
      const params = new URLSearchParams({
        limit: String(JOB_LOG_PAGE_SIZE),
        offset: String(page * JOB_LOG_PAGE_SIZE),
      });
      if (jobLogFilterName) params.set("job_name", jobLogFilterName);
      if (jobLogFilterStatus) params.set("status", jobLogFilterStatus);
      if (jobLogFilterFrom) params.set("from_date", new Date(jobLogFilterFrom).toISOString());
      if (jobLogFilterTo) params.set("to_date", new Date(jobLogFilterTo + "T23:59:59").toISOString());
      const [data, stats] = await Promise.all([
        apiGet<JobLogEntry[]>(`/api/admin/job-log?${params}`, { headers: authHeaders }),
        apiGet<JobLogStats>(`/api/admin/job-log/stats`, { headers: authHeaders }),
      ]);
      setJobLog(data);
      setJobLogStats(stats);
    } catch (err) {
      setJobLogError(err instanceof Error ? err.message : "Failed to load job log.");
    } finally {
      setJobLogLoading(false);
    }
  };

  const loadSchedulerJobs = async () => {
    if (!authHeaders) return;
    setSchedulerLoading(true);
    setSchedulerError(null);
    try {
      const data = await apiGet<SchedulerJob[]>("/api/admin/scheduler/jobs", { headers: authHeaders });
      setSchedulerJobs(data);
    } catch (err) {
      setSchedulerError(err instanceof Error ? err.message : "Failed to load scheduler jobs.");
    } finally {
      setSchedulerLoading(false);
    }
  };

  const runPffHoldingsDedupe = async () => {
    if (!authHeaders) {
      setPffDedupeError("Your admin session is not ready.");
      return;
    }
    setPffDedupeError(null);
    setPffDedupeResult(null);
    setPffDedupeRunning(true);
    try {
      const data = await apiPost<PffHoldingsDedupeResponse, void>(
        "/api/admin/etf-holdings/dedupe-pff",
        undefined,
        { headers: authHeaders }
      );
      setPffDedupeResult(data);
      await loadJobLog(0);
      await loadSchedulerJobs();
    } catch (err) {
      setPffDedupeError(err instanceof Error ? err.message : "PFF dedupe failed.");
    } finally {
      setPffDedupeRunning(false);
    }
  };

  const runSchedulerAction = async (jobId: string, action: SchedulerJobAction) => {
    if (!authHeaders) {
      setSchedulerError("Your admin session is not ready.");
      return;
    }
    setSchedulerError(null);
    setSchedulerSuccess(null);
    setSchedulerActionByJob((prev) => ({ ...prev, [jobId]: action }));
    try {
      if (action === "pause") {
        await apiPost<{ job_id: string; status: string }, void>(
          `/api/admin/scheduler/jobs/${encodeURIComponent(jobId)}/pause`,
          undefined,
          { headers: authHeaders }
        );
        setSchedulerSuccess(`Paused ${jobId}.`);
      } else if (action === "resume") {
        await apiPost<{ job_id: string; status: string }, void>(
          `/api/admin/scheduler/jobs/${encodeURIComponent(jobId)}/resume`,
          undefined,
          { headers: authHeaders }
        );
        setSchedulerSuccess(`Resumed ${jobId}.`);
      } else if (action === "trigger") {
        await apiPost<{ job_id: string; triggered: boolean }, void>(
          `/api/admin/scheduler/jobs/${encodeURIComponent(jobId)}/trigger`,
          undefined,
          { headers: authHeaders }
        );
        setSchedulerSuccess(`Triggered ${jobId} for immediate run.`);
      }
      await Promise.all([loadSchedulerJobs(), loadJobLog(0)]);
    } catch (err) {
      setSchedulerError(err instanceof Error ? err.message : `Failed to ${action} ${jobId}.`);
    } finally {
      setSchedulerActionByJob((prev) => ({ ...prev, [jobId]: null }));
    }
  };

  const openScheduleEditor = (job: SchedulerJob) => {
    setScheduleEditorJobId(job.job_id);
    setScheduleEditorValue(job.cron_expression ?? "* * * * *");
    setScheduleEditorError(null);
  };

  const saveScheduleUpdate = async () => {
    if (!scheduleEditorJobId || !authHeaders) return;
    setScheduleEditorError(null);
    setSchedulerError(null);
    setSchedulerSuccess(null);
    setSchedulerActionByJob((prev) => ({ ...prev, [scheduleEditorJobId]: "schedule" }));
    try {
      await apiPut<SchedulerJob, { cron_expression: string }>(
        `/api/admin/scheduler/jobs/${encodeURIComponent(scheduleEditorJobId)}/schedule`,
        { cron_expression: scheduleEditorValue.trim() },
        { headers: authHeaders }
      );
      setSchedulerSuccess(`Updated schedule for ${scheduleEditorJobId}.`);
      setScheduleEditorJobId(null);
      setScheduleEditorValue("");
      await loadSchedulerJobs();
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to update schedule.";
      setScheduleEditorError(message);
      setSchedulerError(message);
    } finally {
      setSchedulerActionByJob((prev) => ({ ...prev, [scheduleEditorJobId]: null }));
    }
  };

  const clearJobLog = async () => {
    if (!authHeaders) return;
    try {
      await fetch("/api/admin/job-log", { method: "DELETE", headers: authHeaders });
      setJobLog([]);
      setJobLogStats(null);
      setJobLogPage(0);
    } catch {
      // silent — not critical
    }
  };

  const loadSymbol = async () => {
    const symbol = symbolInput.trim().toUpperCase();
    if (!symbol) {
      setError("Enter a symbol to load.");
      return;
    }
    if (!authHeaders) {
      setError("Your admin session is not ready.");
      return;
    }

    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      const data = await apiGet<AdminSecurityResponse>(
        `/api/admin/securities/${encodeURIComponent(symbol)}`,
        { headers: authHeaders }
      );
      applyResponseToForms(data);
      setSuccess(`Loaded ${data.symbol}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load symbol.");
    } finally {
      setLoading(false);
    }
  };

  const createSecurity = async () => {
    if (!authHeaders) {
      setCreateSecurityError("Your admin session is not ready.");
      return;
    }

    setCreateSecurityLoading(true);
    setCreateSecurityError(null);
    setCreateSecuritySuccess(null);
    try {
      const payload = buildSecurityPayload(newSecurityForm);
      const created = await apiPost<AdminSecurityResponse, typeof payload>(
        "/api/admin/securities",
        payload,
        { headers: authHeaders }
      );
      applyResponseToForms(created);
      setSymbolInput(created.symbol);
      setSearchResults([]);
      setNewSecurityForm(EMPTY_NEW_SECURITY_FORM);
      setCreateSecuritySuccess(`Created ${created.symbol} and loaded it into the editor.`);
      await loadDataQuality();
    } catch (err) {
      setCreateSecurityError(err instanceof Error ? err.message : "Failed to create security.");
    } finally {
      setCreateSecurityLoading(false);
    }
  };

  const saveSecurityFields = async () => {
    if (!activeSymbol) {
      setError("Load a symbol first.");
      return;
    }
    if (!authHeaders) {
      setError("Your admin session is not ready.");
      return;
    }

    if (!securityForm.symbol.trim()) {
      setError("Symbol cannot be empty.");
      return;
    }

    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      const payload = buildSecurityPayload(securityForm);
      const updated = await apiPut<AdminSecurityResponse, typeof payload>(
        `/api/admin/securities/${encodeURIComponent(activeSymbol)}`,
        payload,
        { headers: authHeaders }
      );
      applyResponseToForms(updated);
      setSuccess(`Updated security fields for ${updated.symbol}.`);
      await loadDataQuality();
    } catch (err) {
      setError(getErrorMessage(err, "Failed to save security fields."));
    } finally {
      setLoading(false);
    }
  };

  const deleteSecurity = async () => {
    if (!activeSymbol) {
      setError("Load a symbol first.");
      return;
    }
    if (!authHeaders) {
      setError("Your admin session is not ready.");
      return;
    }
    const sym = activeSymbol;
    if (
      !window.confirm(
        `Permanently delete ${sym} and ALL related data? This cannot be undone.`,
      )
    ) {
      return;
    }

    setDeleteSecurityLoading(true);
    setError(null);
    setSuccess(null);
    try {
      await apiDelete(`/api/admin/securities/${encodeURIComponent(sym)}`, {
        headers: authHeaders,
      });
      setActiveSymbol(null);
      setSymbolInput("");
      setSearchResults([]);
      setSecurityForm(EMPTY_SECURITY_FORM);
      setRatingsForm(EMPTY_RATINGS_FORM);
      setSuccess(`Deleted security ${sym}.`);
      await loadDataQuality();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete security.");
    } finally {
      setDeleteSecurityLoading(false);
    }
  };

  const saveRatings = async () => {
    if (!activeSymbol) {
      setError("Load a symbol first.");
      return;
    }
    if (!authHeaders) {
      setError("Your admin session is not ready.");
      return;
    }

    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      const payload = {
        sp_rating: stringOrNull(ratingsForm.sp_rating),
        sp_outlook: stringOrNull(ratingsForm.sp_outlook),
        sp_date: stringOrNull(ratingsForm.sp_date),
        moodys_rating: stringOrNull(ratingsForm.moodys_rating),
        moodys_outlook: stringOrNull(ratingsForm.moodys_outlook),
        moodys_date: stringOrNull(ratingsForm.moodys_date),
        fitch_rating: stringOrNull(ratingsForm.fitch_rating),
        fitch_outlook: stringOrNull(ratingsForm.fitch_outlook),
        fitch_date: stringOrNull(ratingsForm.fitch_date),
      };
      const updated = await apiPut<AdminSecurityResponse, typeof payload>(
        `/api/admin/credit-ratings/${encodeURIComponent(activeSymbol)}`,
        payload,
        { headers: authHeaders }
      );
      applyResponseToForms(updated);
      setSuccess(`Updated credit ratings for ${updated.symbol}.`);
      await loadDataQuality();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save ratings.");
    } finally {
      setLoading(false);
    }
  };

  const uploadRatingsCsv = async () => {
    if (!authHeaders) {
      setRatingsCsvError("Your admin session is not ready.");
      return;
    }
    if (!ratingsCsvFile) {
      setRatingsCsvError("Choose a CSV file first.");
      return;
    }

    setRatingsCsvUploading(true);
    setRatingsCsvError(null);
    setRatingsCsvResult(null);
    try {
      const formData = new FormData();
      formData.append("file", ratingsCsvFile);
      const result = await apiPostForm<BulkCreditRatingsUploadResponse>(
        "/api/admin/credit-ratings/bulk",
        formData,
        { headers: authHeaders }
      );
      setRatingsCsvResult(result);
      await loadDataQuality();
    } catch (err) {
      setRatingsCsvError(err instanceof Error ? err.message : "CSV upload failed.");
    } finally {
      setRatingsCsvUploading(false);
    }
  };

  return (
    <RequireAdmin
      redirectPath="/admin"
      title="Admin Panel"
      description="Log in with an admin account to access admin tools."
    >
      <PageShell variant="tool">
        <PageHeader
          title="Admin Panel"
          subtitle="Protected data correction workspace for admin accounts."
        />

        <AdminTabBar activeTab={activeTab} onChange={handleTabChange} />

        {/* ── System Overview Tab ──────────────────────────────────────────────── */}
        <div className={`mt-6 space-y-6 ${activeTab === "system-overview" ? "" : "hidden"}`}>
          <Card className="p-6">
            <SectionHeading
              heading="System Overview"
              subtitle="Monitor all scheduler jobs, run jobs manually, and adjust cron schedules."
              action={
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => loadSchedulerJobs()}
                  disabled={!canUseAdminApi || schedulerLoading}
                >
                  {schedulerLoading ? "Refreshing..." : "Refresh Jobs"}
                </Button>
              }
            />

            {schedulerError ? <p className="mb-3 text-sm text-[var(--ds-status-error)]">{schedulerError}</p> : null}
            {schedulerSuccess ? <p className="mb-3 text-sm text-[var(--ds-status-success)]">{schedulerSuccess}</p> : null}

            <div className="overflow-x-auto">
            <Table density="compact" hoverable className="mt-4">
              <Table.Table>
                <Table.Head>
                  <tr>
                    <Table.HeaderCell>Job</Table.HeaderCell>
                    <Table.HeaderCell>Cron</Table.HeaderCell>
                    <Table.HeaderCell>Next Run (Local)</Table.HeaderCell>
                    <Table.HeaderCell>Status</Table.HeaderCell>
                    <Table.HeaderCell>Last Result</Table.HeaderCell>
                    <Table.HeaderCell>Actions</Table.HeaderCell>
                  </tr>
                </Table.Head>
                <Table.Body>
                  {schedulerJobs.length === 0 ? (
                    <Table.Row>
                      <Table.Cell colSpan={6} className="py-5 text-center text-[var(--ds-text-muted)]">
                        {schedulerLoading ? "Loading scheduler jobs..." : "No scheduler jobs found."}
                      </Table.Cell>
                    </Table.Row>
                  ) : (
                    schedulerJobs
                      .slice()
                      .sort((a, b) => a.job_id.localeCompare(b.job_id))
                      .map((job) => {
                        const runningAction = schedulerActionByJob[job.job_id];
                        const logName = SCHEDULER_JOB_TO_LOG_NAME[job.job_id] ?? job.job_id;
                        const latestEntry = jobLog?.find((entry) => entry.job_name === logName);
                        const nextRunLocal = job.next_run_time
                          ? new Date(job.next_run_time).toLocaleString()
                          : "—";

                        return (
                          <Table.Row key={job.job_id} className="align-top">
                            <Table.Cell>
                              <p className="font-medium text-[var(--ds-text-primary)]">{job.job_id}</p>
                              <p className="mt-1 text-xs text-[var(--ds-text-muted)]">{job.job_name}</p>
                            </Table.Cell>
                            <Table.Cell className="font-mono text-xs">
                              {job.cron_expression ?? "n/a"}
                            </Table.Cell>
                            <Table.Cell>{nextRunLocal}</Table.Cell>
                            <Table.Cell>
                              <Badge
                                variant={job.status === "active" ? "gain" : "neutral"}
                                className={job.status !== "active" ? "!bg-amber-900/40 !text-amber-300 !border-amber-700/40" : ""}
                              >
                                {job.status}
                              </Badge>
                            </Table.Cell>
                            <Table.Cell className="text-xs text-[var(--ds-text-muted)]">
                              {latestEntry ? (
                                <div className="space-y-1">
                                  <p>
                                    <span className="font-semibold text-[var(--ds-text-secondary)]">{latestEntry.status.toUpperCase()}</span>{" "}
                                    {new Date(latestEntry.timestamp).toLocaleString()}
                                  </p>
                                  {latestEntry.error_message ? (
                                    <p className="max-w-[28ch] truncate text-[var(--ds-status-error)]">{latestEntry.error_message}</p>
                                  ) : null}
                                </div>
                              ) : (
                                "No runs logged yet"
                              )}
                            </Table.Cell>
                            <Table.Cell>
                              <div className="flex flex-wrap gap-2">
                                <Button
                                  type="button"
                                  variant="secondary"
                                  size="sm"
                                  onClick={() => runSchedulerAction(job.job_id, job.status === "paused" ? "resume" : "pause")}
                                  disabled={!canUseAdminApi || Boolean(runningAction)}
                                  className="text-xs"
                                >
                                  {runningAction === "pause"
                                    ? "Pausing..."
                                    : runningAction === "resume"
                                      ? "Resuming..."
                                      : job.status === "paused"
                                        ? "Resume"
                                        : "Pause"}
                                </Button>
                                <Button
                                  type="button"
                                  variant="primary"
                                  size="sm"
                                  onClick={() => runSchedulerAction(job.job_id, "trigger")}
                                  disabled={!canUseAdminApi || Boolean(runningAction)}
                                  className="text-xs"
                                >
                                  {runningAction === "trigger" ? "Triggering..." : "Run Now"}
                                </Button>
                                <Button
                                  type="button"
                                  variant="primary"
                                  size="sm"
                                  onClick={() => openScheduleEditor(job)}
                                  disabled={!canUseAdminApi || Boolean(runningAction)}
                                  className="text-xs"
                                >
                                  Edit Schedule
                                </Button>
                                {job.job_id === "dedupe_pff_etf_holdings_weekdays" && (
                                  <Button
                                    type="button"
                                    variant="secondary"
                                    size="sm"
                                    onClick={() => void runPffHoldingsDedupe()}
                                    disabled={!canUseAdminApi || pffDedupeRunning}
                                    className="text-xs"
                                  >
                                    {pffDedupeRunning ? "Running…" : "Run (sync)"}
                                  </Button>
                                )}
                              </div>
                              {job.job_id === "dedupe_pff_etf_holdings_weekdays" && pffDedupeResult && (
                                <p className="mt-1 text-xs text-[var(--ds-status-success)]">{pffDedupeResult.message}</p>
                              )}
                              {job.job_id === "dedupe_pff_etf_holdings_weekdays" && pffDedupeError && (
                                <p className="mt-1 text-xs text-[var(--ds-status-error)]">{pffDedupeError}</p>
                              )}
                            </Table.Cell>
                          </Table.Row>
                        );
                      })
                  )}
                </Table.Body>
              </Table.Table>
            </Table>
            </div>
            <p className="mt-3 text-xs text-[var(--ds-text-muted)]">
              Cron format: minute hour day month day_of_week (example: <span className="font-mono">*/5 * * * *</span>)
            </p>
          </Card>
        </div>

        {scheduleEditorJobId ? (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-4">
            <Card className="w-full max-w-xl p-5 shadow-lg">
              <h3 className="text-lg font-semibold text-[var(--ds-text-primary)]">Edit Job Schedule</h3>
              <p className="mt-1 text-sm text-[var(--ds-text-muted)]">
                Job: <span className="font-mono text-[var(--ds-text-secondary)]">{scheduleEditorJobId}</span>
              </p>

              <label className="mt-4 block">
                <span className="mb-1 block text-sm text-[var(--ds-text-secondary)]">Cron Expression</span>
                <Input
                  type="text"
                  value={scheduleEditorValue}
                  onChange={(e) => setScheduleEditorValue(e.target.value)}
                  placeholder="*/5 * * * *"
                />
              </label>
              <p className="mt-2 text-xs text-[var(--ds-text-muted)]">
                Use 5 fields: minute hour day month day_of_week
              </p>
              {scheduleEditorError ? (
                <p className="mt-3 text-sm text-[var(--ds-status-error)]">{scheduleEditorError}</p>
              ) : null}

              <div className="mt-4 flex justify-end gap-2">
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  onClick={() => {
                    setScheduleEditorJobId(null);
                    setScheduleEditorValue("");
                    setScheduleEditorError(null);
                  }}
                >
                  Cancel
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  onClick={saveScheduleUpdate}
                  disabled={!scheduleEditorValue.trim() || schedulerActionByJob[scheduleEditorJobId] === "schedule"}
                >
                  {schedulerActionByJob[scheduleEditorJobId] === "schedule" ? "Saving..." : "Save Schedule"}
                </Button>
              </div>
            </Card>
          </div>
        ) : null}

        <Card className={`p-4 ${activeTab === "securities" ? "" : "hidden"}`}>
        <div className="mb-3 flex items-center justify-between">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">New Security Entry</h2>
            <p className="mt-1 text-xs text-slate-400">
              Add a newly listed preferred stock or baby bond, then continue editing it below.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => {
                setNewSecurityForm(EMPTY_NEW_SECURITY_FORM);
                setCreateSecurityError(null);
                setCreateSecuritySuccess(null);
              }}
              className="rounded bg-slate-700 px-4 py-2 text-sm font-medium text-slate-100 hover:bg-slate-600"
            >
              Clear
            </button>
            <button
              type="button"
              onClick={createSecurity}
              disabled={!canUseAdminApi || createSecurityLoading}
              className="rounded bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-60"
            >
              {createSecurityLoading ? "Creating..." : "Create Security"}
            </button>
          </div>
        </div>
        {createSecurityError ? <p className="mb-3 text-sm text-red-400">{createSecurityError}</p> : null}
        {createSecuritySuccess ? <p className="mb-3 text-sm text-green-400">{createSecuritySuccess}</p> : null}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          <label>
            <span className="mb-1 block text-sm text-slate-300">Symbol</span>
            <input
              type="text"
              value={newSecurityForm.symbol}
              onChange={(e) =>
                setNewSecurityForm((prev) => ({ ...prev, symbol: e.target.value }))
              }
              className="w-full rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
              placeholder="ABRPD"
            />
          </label>
          {(
            [
              ["company_name", "Company Name"],
              ["common_stock_symbol", "Common Stock Symbol"],
              ["cusip", "CUSIP"],
              ["sector", "Sector"],
              ["sic_classification", "SIC Classification"],
              ["gics_industry", "GICS Industry"],
              ["security_type", "Security Type"],
              ["rate_type", "Rate Type"],
              ["fi_type", "FI Type"],
              ["exchange", "Exchange"],
              ["par", "Par"],
              ["coupon", "Coupon"],
              ["annual_amount", "Annual Amount"],
              ["frequency", "Frequency"],
              ["distribution_dates", "Distribution Dates"],
              ["call_date", "Call Date (YYYY-MM-DD)"],
              ["maturity_date", "Maturity Date (YYYY-MM-DD)"],
              ["issue_size", "Issue Size"],
              ["market_cap", "Market Cap"],
              ["seniority", "Seniority"],
            ] as Array<[keyof SecurityForm, string]>
          ).map(([key, label]) => (
            <label key={key}>
              <span className="mb-1 block text-sm text-slate-300">{label}</span>
              <input
                type="text"
                value={String(newSecurityForm[key])}
                onChange={(e) =>
                  setNewSecurityForm((prev) => ({ ...prev, [key]: e.target.value }))
                }
                className="w-full rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
              />
            </label>
          ))}
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              checked={newSecurityForm.is_cumulative}
              onChange={(e) =>
                setNewSecurityForm((prev) => ({ ...prev, is_cumulative: e.target.checked }))
              }
            />
            Is Cumulative
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              checked={newSecurityForm.is_suspended}
              onChange={(e) =>
                setNewSecurityForm((prev) => ({ ...prev, is_suspended: e.target.checked }))
              }
            />
            Is Suspended
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              checked={newSecurityForm.is_tax_deductible}
              onChange={(e) =>
                setNewSecurityForm((prev) => ({
                  ...prev,
                  is_tax_deductible: e.target.checked,
                }))
              }
            />
            Is Tax Deductible
          </label>
        </div>
      </Card>

      <Card className={`p-4 ${activeTab === "securities" ? "" : "hidden"}`}>
        <h2 className="mb-3 text-lg font-semibold text-slate-100">Load Security</h2>
        <div className="flex flex-wrap items-end gap-3">
          <label className="min-w-[240px]">
            <span className="mb-1 block text-sm text-slate-300">Symbol</span>
            <input
              type="text"
              value={symbolInput}
              onChange={(e) => setSymbolInput(e.target.value.toUpperCase())}
              className="w-56 rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
              placeholder="ABRPD"
            />
            {searchLoading ? (
              <p className="mt-2 text-xs text-slate-400">Searching...</p>
            ) : null}
            {searchResults.length > 0 ? (
              <div className="mt-2 max-h-48 overflow-y-auto rounded border border-slate-700 bg-slate-800">
                {searchResults.map((item) => (
                  <button
                    key={item.symbol}
                    type="button"
                    className="block w-full border-b border-slate-700 px-3 py-2 text-left text-xs text-slate-200 last:border-b-0 hover:bg-slate-700"
                    onClick={() => {
                      setSymbolInput(item.symbol);
                      setSearchResults([]);
                    }}
                  >
                    <span className="font-semibold">{item.symbol}</span>{" "}
                    <span className="text-slate-400">{item.company_name}</span>
                  </button>
                ))}
              </div>
            ) : null}
          </label>
          <button
            type="button"
            onClick={loadSymbol}
            disabled={loading}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-60"
          >
            {loading ? "Loading..." : "Load"}
          </button>
          {activeSymbol ? (
            <span className="text-sm text-slate-300">Active: {activeSymbol}</span>
          ) : null}
        </div>
        {activeSymbol ? (
          <div className="mt-4 rounded border border-red-900/60 bg-slate-900/40 p-4">
            <p className="mb-2 text-sm font-medium text-red-300">Danger zone</p>
            <p className="mb-3 text-xs text-slate-400">
              Permanently remove this security and all related prices, dividends, holdings, and
              classifications (cascade).
            </p>
            <button
              type="button"
              onClick={() => void deleteSecurity()}
              disabled={!canUseAdminApi || deleteSecurityLoading}
              className="rounded bg-red-800 px-4 py-2 text-sm font-medium text-white hover:bg-red-700 disabled:opacity-60"
            >
              {deleteSecurityLoading ? "Deleting…" : "Delete Security"}
            </button>
          </div>
        ) : null}
      </Card>

      {error ? <p className="text-sm text-red-400">{error}</p> : null}
      {success ? <p className="text-sm text-green-400">{success}</p> : null}

      <Card className={`p-4 ${activeTab === "securities" ? "" : "hidden"}`}>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-100">Security Field Corrections</h2>
          <button
            type="button"
            onClick={saveSecurityFields}
            disabled={!activeSymbol || loading}
            className="rounded bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-60"
          >
            Save Security Fields
          </button>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {(
            [
              ["symbol", "Symbol (Ticker)"],
              ["company_name", "Company Name"],
              ["common_stock_symbol", "Common Stock Symbol"],
              ["cusip", "CUSIP"],
              ["sector", "Sector"],
              ["sic_classification", "SIC Classification"],
              ["gics_industry", "GICS Industry"],
              ["security_type", "Security Type"],
              ["rate_type", "Rate Type"],
              ["fi_type", "FI Type"],
              ["exchange", "Exchange"],
              ["par", "Par"],
              ["coupon", "Coupon"],
              ["annual_amount", "Annual Amount"],
              ["frequency", "Frequency"],
              ["distribution_dates", "Distribution Dates"],
              ["call_date", "Call Date (YYYY-MM-DD)"],
              ["maturity_date", "Maturity Date (YYYY-MM-DD)"],
              ["issue_size", "Issue Size"],
              ["market_cap", "Market Cap"],
              ["seniority", "Seniority"],
            ] as Array<[keyof SecurityForm, string]>
          ).map(([key, label]) => (
            <label key={key}>
              <span className="mb-1 block text-sm text-slate-300">{label}</span>
              <input
                type="text"
                value={String(securityForm[key])}
                onChange={(e) =>
                  setSecurityForm((prev) => ({
                    ...prev,
                    [key]: e.target.value,
                  }))
                }
                className="w-full rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
                disabled={!activeSymbol}
              />
            </label>
          ))}
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              checked={securityForm.is_cumulative}
              onChange={(e) =>
                setSecurityForm((prev) => ({ ...prev, is_cumulative: e.target.checked }))
              }
              disabled={!activeSymbol}
            />
            Is Cumulative
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              checked={securityForm.is_suspended}
              onChange={(e) =>
                setSecurityForm((prev) => ({ ...prev, is_suspended: e.target.checked }))
              }
              disabled={!activeSymbol}
            />
            Is Suspended
          </label>
          <label className="flex items-center gap-2 text-sm text-slate-200">
            <input
              type="checkbox"
              checked={securityForm.is_tax_deductible}
              onChange={(e) =>
                setSecurityForm((prev) => ({
                  ...prev,
                  is_tax_deductible: e.target.checked,
                }))
              }
              disabled={!activeSymbol}
            />
            Is Tax Deductible
          </label>
        </div>
      </Card>

      <Card className={`p-4 ${activeTab === "securities" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Data Quality Dashboard</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Summary counts for missing prices, ratings, dividends, dates, and stale calculations.
            </p>
          </div>
          <button
            type="button"
            onClick={() => loadDataQuality()}
            disabled={!canUseAdminApi || dataQualityLoading}
            className="rounded bg-slate-700 px-3 py-2 text-sm font-medium text-slate-100 hover:bg-slate-600 disabled:opacity-50"
          >
            {dataQualityLoading ? "Refreshing…" : "Refresh"}
          </button>
        </div>

        {dataQualityError ? <p className="mb-3 text-sm text-red-400">{dataQualityError}</p> : null}

        {dataQuality ? (
          <>
            <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-2 md:grid-cols-4">
              {[
                ["Total Securities", dataQuality.total_securities, "text-slate-100"],
                ["Missing Prices", dataQuality.missing_prices, "text-amber-300"],
                ["Missing Ratings", dataQuality.missing_credit_ratings, "text-amber-300"],
                ["Missing Dividends (90d)", dataQuality.missing_dividends_last_90d, "text-amber-300"],
                ["Suspended Dividends", dataQuality.suspended_dividends, "text-red-300"],
                ["Stale Calculations", dataQuality.stale_calculations, "text-amber-300"],
                ["Missing Call Date", dataQuality.missing_call_date, "text-slate-300"],
                ["Missing Maturity Date", dataQuality.missing_maturity_date, "text-slate-300"],
              ].map(([label, value, valueClass]) => (
                <div key={label} className="rounded border border-slate-700 bg-slate-800/60 p-3">
                  <div className="text-xs uppercase tracking-wide text-slate-500">{label}</div>
                  <div className={`mt-2 text-2xl font-semibold ${valueClass}`}>{value}</div>
                </div>
              ))}
            </div>

            <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
              {[
                { label: "Missing Prices", bucket: dataQuality.missing_prices_details },
                { label: "Missing Credit Ratings", bucket: dataQuality.missing_credit_ratings_details },
                { label: "Missing Dividends (Last 90d)", bucket: dataQuality.missing_dividends_last_90d_details },
                { label: "Suspended Dividends", bucket: dataQuality.suspended_dividends_details },
                { label: "Stale Calculations", bucket: dataQuality.stale_calculations_details },
                { label: "Missing Call Date", bucket: dataQuality.missing_call_date_details },
                { label: "Missing Maturity Date", bucket: dataQuality.missing_maturity_date_details },
              ].map(({ label, bucket }) => (
                <div key={label} className="rounded border border-slate-700 bg-slate-800/40 p-3">
                  <div className="mb-2 flex items-center justify-between gap-3">
                    <h3 className="text-sm font-semibold text-slate-200">{label}</h3>
                    <span className="text-xs text-slate-500">{bucket.count} total</span>
                  </div>
                  {bucket.symbols.length > 0 ? (
                    <div className="max-h-56 overflow-auto">
                      <table className="w-full border-collapse text-sm">
                        <thead>
                          <tr className="border-b border-slate-700">
                            <th className="py-2 pr-3 text-left font-medium text-slate-400">Symbol</th>
                            <th className="py-2 text-left font-medium text-slate-400">Company</th>
                          </tr>
                        </thead>
                        <tbody>
                          {bucket.symbols.map((item: SecuritySearchResult) => (
                            <tr key={`${label}-${item.symbol}`} className="border-b border-slate-800 last:border-b-0">
                              <td className="py-2 pr-3 font-mono text-slate-200">{item.symbol}</td>
                              <td className="py-2 text-slate-400">{item.company_name}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">No symbols in this bucket.</p>
                  )}
                </div>
              ))}
            </div>
          </>
        ) : canUseAdminApi ? (
          <p className="text-sm text-slate-400">Loading data quality…</p>
        ) : (
          <p className="text-sm text-slate-500">Checking admin access…</p>
        )}
      </Card>

      {/* ── ETF Holdings ──────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">ETF Holdings Data</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Scraper-sourced ETFs (PFF, PGX, PGF, VRP). Today:{" "}
              <span className="font-medium text-slate-300">{etfStatus?.today ?? "—"}</span>
              {" · "}Expected data for:{" "}
              <span className="font-medium text-slate-300">
                {etfStatus?.expected_date ?? "—"}
              </span>
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => loadEtfStatus()}
              disabled={!canUseAdminApi || etfStatusLoading}
              className="rounded bg-slate-700 px-3 py-2 text-sm font-medium text-slate-100 hover:bg-slate-600 disabled:opacity-50"
            >
              {etfStatusLoading ? "Refreshing…" : "Refresh Status"}
            </button>
            <button
              type="button"
              onClick={() => triggerEtfFetch()}
              disabled={!canUseAdminApi || (etfStatus?.etfs.every((e) => e.is_running) ?? false)}
              className="rounded bg-blue-700 px-3 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50"
            >
              Fetch All Now
            </button>
          </div>
        </div>

        {etfError ? (
          <p className="mb-3 text-sm text-red-400">{etfError}</p>
        ) : null}
        {etfSuccess ? (
          <p className="mb-3 text-sm text-green-400">{etfSuccess}</p>
        ) : null}

        {etfStatus ? (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-slate-700">
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">ETF</th>
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">Source</th>
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">Latest Date</th>
                  <th className="py-2 pr-4 text-right font-medium text-slate-400">Rows</th>
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">Status</th>
                  <th className="py-2 text-left font-medium text-slate-400">Action</th>
                </tr>
              </thead>
              <tbody>
                {etfStatus.etfs.map((etf) => (
                  <tr
                    key={etf.etf_symbol}
                    className="border-b border-slate-800 last:border-b-0"
                  >
                    <td className="py-2 pr-4 font-semibold text-slate-100">
                      {etf.etf_symbol}
                    </td>
                    <td className="py-2 pr-4 text-slate-400">{etf.source}</td>
                    <td className="py-2 pr-4 font-mono text-slate-300">
                      {etf.latest_date ?? "—"}
                    </td>
                    <td className="py-2 pr-4 text-right font-mono text-slate-300">
                      {etf.is_current ? etf.row_count.toLocaleString() : "—"}
                    </td>
                    <td className="py-2 pr-4">
                      {etf.is_running ? (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-yellow-900/50 px-2 py-0.5 text-xs font-medium text-yellow-300">
                          <span className="inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-yellow-400" />
                          Running
                        </span>
                      ) : etf.is_current ? (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-emerald-900/50 px-2 py-0.5 text-xs font-medium text-emerald-300">
                          <span className="inline-block h-1.5 w-1.5 rounded-full bg-emerald-400" />
                          Up to date
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 rounded-full bg-red-900/40 px-2 py-0.5 text-xs font-medium text-red-300">
                          <span className="inline-block h-1.5 w-1.5 rounded-full bg-red-400" />
                          Missing {etf.expected_date}
                        </span>
                      )}
                    </td>
                    <td className="py-2">
                      <button
                        type="button"
                        onClick={() => triggerEtfFetch([etf.etf_symbol])}
                        disabled={!canUseAdminApi || etf.is_running}
                        className="rounded bg-slate-700 px-3 py-1.5 text-xs font-medium text-slate-100 hover:bg-slate-600 disabled:opacity-50"
                      >
                        {etf.is_running ? "Running…" : "Fetch Now"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : canUseAdminApi ? (
          <p className="text-sm text-slate-400">Loading ETF status…</p>
        ) : (
          <p className="text-sm text-slate-500">Checking admin access…</p>
        )}
      </Card>

      {/* ── News Fetch ─────────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">News Fetch</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Run the news fetch job once: fetches FMP stock news for all DB common-stock symbols and upserts into <code className="rounded bg-slate-800 px-1 text-slate-300">news_articles</code>. Same as the scheduled job (every 5 min).
            </p>
          </div>
          <button
            type="button"
            onClick={runNewsFetch}
            disabled={!canUseAdminApi || newsFetchRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {newsFetchRunning ? "Running…" : "Run News Fetch"}
          </button>
        </div>
        {newsFetchError ? (
          <p className="mb-3 text-sm text-red-400">{newsFetchError}</p>
        ) : null}
        {newsFetchResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{newsFetchResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
              <div>
                <dt className="text-slate-500">Symbols queried</dt>
                <dd className="text-slate-200">{newsFetchResult.symbols_queried}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Articles fetched</dt>
                <dd className="text-slate-200">{newsFetchResult.articles_fetched}</dd>
              </div>
              <div>
                <dt className="text-slate-500">New (inserted)</dt>
                <dd className="text-emerald-400">{newsFetchResult.articles_inserted}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Updated</dt>
                <dd className="text-sky-400">{newsFetchResult.articles_updated}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Skipped</dt>
                <dd className="text-slate-400">{newsFetchResult.articles_skipped}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Errors</dt>
                <dd className={newsFetchResult.errors.length > 0 ? "text-amber-400" : "text-slate-400"}>
                  {newsFetchResult.errors.length}
                </dd>
              </div>
            </dl>
            {newsFetchResult.errors.length > 0 ? (
              <div className="mt-3 max-h-32 overflow-y-auto rounded bg-slate-900/80 p-2 text-xs text-amber-300">
                {newsFetchResult.errors.slice(0, 10).map((e, i) => (
                  <div key={i} className="break-all">{e}</div>
                ))}
                {newsFetchResult.errors.length > 10 ? (
                  <div className="mt-1 text-slate-500">… and {newsFetchResult.errors.length - 10} more</div>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : null}
      </Card>

      {/* ── News Reset Noise ─────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Reset Misclassified News</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Scan recent medium/high articles and reset those matching the noise blocklist
              (class action notices, law firm press releases) or classification errors to
              <code className="rounded bg-slate-800 px-1 text-slate-300">low</code> impact.
              Run after updating the noise blocklist to fix historical articles.
            </p>
          </div>
          <button
            type="button"
            onClick={runResetNoise}
            disabled={!canUseAdminApi || resetNoiseRunning}
            className="rounded bg-amber-700 px-4 py-2 text-sm font-medium text-white hover:bg-amber-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {resetNoiseRunning ? "Running…" : "Reset Noise Articles"}
          </button>
        </div>
        {resetNoiseError ? (
          <p className="mb-3 text-sm text-red-400">{resetNoiseError}</p>
        ) : null}
        {resetNoiseResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{resetNoiseResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1">
              <div>
                <dt className="text-slate-500">Noise blocked reset</dt>
                <dd className="text-amber-400">{resetNoiseResult.noise_reset}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Error articles reset</dt>
                <dd className="text-sky-400">{resetNoiseResult.error_reset}</dd>
              </div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── Enrich News Summaries ─────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Enrich News Summaries (last 20)</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Run the LLM on the latest 20 high/medium news articles with no AI summary yet and write back
              <code className="rounded bg-slate-800 px-1 text-slate-300">ai_summary</code>,{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">trader_action</code>, and{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">expected_price_move</code>.
            </p>
          </div>
          <button
            type="button"
            onClick={runNewsEnrich}
            disabled={!canUseAdminApi || newsEnrichRunning}
            className="rounded bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {newsEnrichRunning ? "Running…" : "Enrich News Summaries"}
          </button>
        </div>
        {newsEnrichError ? (
          <p className="mb-3 text-sm text-red-400">{newsEnrichError}</p>
        ) : null}
        {newsEnrichResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{newsEnrichResult.message}</p>
            <dl className="grid grid-cols-3 gap-x-4 gap-y-1">
              <div><dt className="text-slate-500">Enriched</dt><dd className="text-emerald-400">{newsEnrichResult.enriched}</dd></div>
              <div><dt className="text-slate-500">Skipped</dt><dd className="text-slate-400">{newsEnrichResult.skipped}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={newsEnrichResult.errors > 0 ? "text-amber-400" : "text-slate-400"}>{newsEnrichResult.errors}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── 39.48: News Classification Stats ────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">News Classification Stats</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Aggregated statistics from the <code className="rounded bg-slate-800 px-1 text-slate-300">news_articles</code> classification pipeline.
            </p>
          </div>
          <button
            type="button"
            onClick={loadClassStats}
            disabled={!canUseAdminApi || classStatsLoading}
            className="rounded bg-slate-700 px-4 py-2 text-sm font-medium text-white hover:bg-slate-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {classStatsLoading ? "Loading…" : "Load Stats"}
          </button>
        </div>
        {classStatsError && <p className="mb-3 text-sm text-red-400">{classStatsError}</p>}
        {classStats && (
          <div className="space-y-4 font-mono text-sm">
            {/* Top row: totals */}
            <dl className="grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-4">
              <div><dt className="text-slate-500">All time</dt><dd className="text-slate-200">{classStats.total_classified.toLocaleString()}</dd></div>
              <div><dt className="text-slate-500">This week</dt><dd className="text-slate-200">{classStats.classified_this_week.toLocaleString()}</dd></div>
              <div><dt className="text-slate-500">Today</dt><dd className="text-slate-200">{classStats.classified_today.toLocaleString()}</dd></div>
              <div><dt className="text-slate-500">Awaiting LLM</dt><dd className={classStats.awaiting_llm > 0 ? "text-amber-400" : "text-slate-400"}>{classStats.awaiting_llm}</dd></div>
            </dl>
            {/* Impact breakdown */}
            <div>
              <p className="text-slate-500 text-xs mb-1.5 uppercase tracking-wide">By Impact Level</p>
              <div className="flex flex-wrap gap-3">
                {["high", "medium", "low", "unclassified"].map((lvl) => (
                  <div key={lvl} className="flex items-center gap-1.5">
                    <span className={`w-2 h-2 rounded-full flex-shrink-0 ${lvl === "high" ? "bg-red-500" : lvl === "medium" ? "bg-amber-500" : lvl === "low" ? "bg-slate-500" : "bg-slate-700"}`} />
                    <span className="text-slate-400 capitalize">{lvl}:</span>
                    <span className="text-slate-200">{(classStats.by_impact_level[lvl] ?? 0).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
            {/* Classified by breakdown */}
            <div>
              <p className="text-slate-500 text-xs mb-1.5 uppercase tracking-wide">By Classifier</p>
              <div className="flex flex-wrap gap-3">
                {Object.entries(classStats.by_classified_by).sort(([, a], [, b]) => b - a).map(([k, v]) => (
                  <div key={k} className="flex items-center gap-1.5">
                    <span className="text-slate-400 text-xs">{k}:</span>
                    <span className="text-slate-200">{v.toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
            {classStats.last_classified_at && (
              <p className="text-xs text-slate-500">Last run: {new Date(classStats.last_classified_at).toLocaleString()}</p>
            )}
          </div>
        )}
      </Card>

      {/* ── 39.49: Manual Override & Reclassify ──────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4">
          <h2 className="text-lg font-semibold text-slate-100">Manual Classification Override</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Override the impact level of a specific article, or re-queue it for LLM re-classification. Find article IDs in the Audit Log below.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          {/* Override panel */}
          <div className="space-y-3">
            <p className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Set Impact Level</p>
            <div className="flex flex-wrap gap-2">
              <input
                type="number"
                placeholder="Article ID"
                value={overrideArticleId}
                onChange={(e) => setOverrideArticleId(e.target.value)}
                className="w-28 rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500"
              />
              <select
                value={overrideLevel}
                onChange={(e) => setOverrideLevel(e.target.value)}
                className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200"
              >
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <input
              type="text"
              placeholder="Category (optional)"
              value={overrideCategory}
              onChange={(e) => setOverrideCategory(e.target.value)}
              className="w-full rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500"
            />
            <input
              type="text"
              placeholder="Reason (optional)"
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              className="w-full rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500"
            />
            <button
              type="button"
              onClick={runOverride}
              disabled={!canUseAdminApi || overrideRunning || !overrideArticleId}
              className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {overrideRunning ? "Saving…" : "Apply Override"}
            </button>
            {overrideError && <p className="text-xs text-red-400">{overrideError}</p>}
            {overrideResult && <p className="text-xs text-emerald-400">{overrideResult}</p>}
          </div>
          {/* Reclassify panel */}
          <div className="space-y-3">
            <p className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Re-queue for LLM</p>
            <p className="text-xs text-slate-500">Resets impact_level to NULL so the article is picked up on the next classification run (~5 min).</p>
            <div className="flex flex-wrap gap-2">
              <input
                type="number"
                placeholder="Article ID"
                value={reclassifyId}
                onChange={(e) => setReclassifyId(e.target.value)}
                className="w-28 rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500"
              />
              <button
                type="button"
                onClick={runReclassify}
                disabled={!canUseAdminApi || reclassifyRunning || !reclassifyId}
                className="rounded bg-violet-700 px-4 py-2 text-sm font-medium text-white hover:bg-violet-600 disabled:opacity-50 disabled:cursor-not-allowed"
              >
                {reclassifyRunning ? "Resetting…" : "Re-queue"}
              </button>
            </div>
            {reclassifyError && <p className="text-xs text-red-400">{reclassifyError}</p>}
            {reclassifyResult && <p className="text-xs text-emerald-400">{reclassifyResult}</p>}
          </div>
        </div>
      </Card>

      {/* ── 39.50: Classification Audit Log ──────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Classification Audit Log</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Recent classified articles. Use to review LLM accuracy and find article IDs for overrides.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 items-center">
            <input
              type="text"
              placeholder="Search headline…"
              value={auditSearch}
              onChange={(e) => setAuditSearch(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { setAuditPage(1); loadAuditLog(1); } }}
              className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-xs text-slate-200 placeholder-slate-500 w-44"
            />
            <select
              value={auditImpactFilter}
              onChange={(e) => setAuditImpactFilter(e.target.value)}
              className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-xs text-slate-200"
            >
              <option value="">All levels</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <select
              value={auditClassifiedByFilter}
              onChange={(e) => setAuditClassifiedByFilter(e.target.value)}
              className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-xs text-slate-200"
            >
              <option value="">All classifiers</option>
              <option value="keyword_only">keyword_only</option>
              <option value="llm_groq">llm_groq</option>
              <option value="llm_deepseek">llm_deepseek</option>
              <option value="manual">manual</option>
            </select>
            <button
              type="button"
              onClick={() => { setAuditPage(1); loadAuditLog(1); }}
              disabled={!canUseAdminApi || auditLoading2}
              className="rounded bg-slate-700 px-4 py-2 text-sm font-medium text-white hover:bg-slate-600 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              {auditLoading2 ? "Loading…" : "Load Audit Log"}
            </button>
          </div>
        </div>
        {auditError2 && <p className="mb-3 text-sm text-red-400">{auditError2}</p>}
        {auditItems.length > 0 && (
          <div>
            <div className="flex items-center justify-between mb-2">
              <p className="text-xs text-slate-500">
                Showing {((auditPage - 1) * AUDIT_PAGE_SIZE) + 1}–{Math.min(auditPage * AUDIT_PAGE_SIZE, auditTotal)} of {auditTotal.toLocaleString()} articles
              </p>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => loadAuditLog(1)}
                  disabled={auditPage === 1 || auditLoading2}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >«</button>
                <button
                  type="button"
                  onClick={() => loadAuditLog(auditPage - 1)}
                  disabled={auditPage === 1 || auditLoading2}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >‹</button>
                <span className="text-xs text-slate-400 px-1">
                  Page {auditPage} / {Math.max(1, Math.ceil(auditTotal / AUDIT_PAGE_SIZE))}
                </span>
                <button
                  type="button"
                  onClick={() => loadAuditLog(auditPage + 1)}
                  disabled={auditPage >= Math.ceil(auditTotal / AUDIT_PAGE_SIZE) || auditLoading2}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >›</button>
                <button
                  type="button"
                  onClick={() => loadAuditLog(Math.ceil(auditTotal / AUDIT_PAGE_SIZE))}
                  disabled={auditPage >= Math.ceil(auditTotal / AUDIT_PAGE_SIZE) || auditLoading2}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >»</button>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-700">
                    <th className="pb-1.5 pr-3 font-medium">ID</th>
                    <th className="pb-1.5 pr-3 font-medium">Level</th>
                    <th className="pb-1.5 pr-3 font-medium">Category</th>
                    <th className="pb-1.5 pr-3 font-medium w-64">Headline</th>
                    <th className="pb-1.5 pr-3 font-medium">Classifier</th>
                    <th className="pb-1.5 pr-3 font-medium">Classified</th>
                    <th className="pb-1.5 font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {auditItems.map((item) => {
                    const lvlCls = item.impact_level === "high" ? "text-red-400" : item.impact_level === "medium" ? "text-amber-400" : "text-slate-500";
                    return (
                      <tr key={item.id} className="hover:bg-slate-800/40">
                        <td className="py-2 pr-3 font-mono text-slate-400">{item.id}</td>
                        <td className={`py-2 pr-3 font-medium capitalize ${lvlCls}`}>{item.impact_level ?? "—"}</td>
                        <td className="py-2 pr-3 text-slate-400">{item.impact_category ?? "—"}</td>
                        <td className="py-2 pr-3 max-w-xs">
                          {item.impact_level ? (
                            <a href={`/news/${item.id}`} className="text-slate-200 hover:text-sky-300 line-clamp-2 leading-snug" title={item.headline}>
                              {item.headline}
                            </a>
                          ) : (
                            <a href={item.source_url} target="_blank" rel="noopener noreferrer" className="text-slate-200 hover:text-sky-300 line-clamp-2 leading-snug" title={item.headline}>
                              {item.headline}
                            </a>
                          )}
                        </td>
                        <td className="py-2 pr-3 text-slate-500 font-mono">{item.classified_by ?? "—"}</td>
                        <td className="py-2 pr-3 text-slate-500 whitespace-nowrap">{item.classified_at ? new Date(item.classified_at).toLocaleDateString() : "—"}</td>
                        <td className="py-2">
                          <button
                            type="button"
                            onClick={() => { setReclassifyId(String(item.id)); }}
                            className="text-violet-400 hover:text-violet-300 text-[10px] transition-colors"
                            title="Copy ID to re-queue field"
                          >
                            Re-queue
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      {/* ── Sync CIK Mappings ─────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Sync CIK Mappings</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Downloads SEC&apos;s <code className="rounded bg-slate-800 px-1 text-slate-300">company_tickers.json</code> and populates{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">securities.cik</code> for all symbols with a{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">common_stock_symbol</code>. Run once after deploy,
              then daily (scheduled 6:30 AM ET). Required for the EDGAR RSS poller to filter by issuer.
            </p>
          </div>
          <button
            type="button"
            onClick={runSyncCik}
            disabled={!canUseAdminApi || syncCikRunning}
            className="rounded bg-teal-700 px-4 py-2 text-sm font-medium text-white hover:bg-teal-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {syncCikRunning ? "Running…" : "Sync CIK Mappings"}
          </button>
        </div>
        {syncCikError ? (
          <p className="mb-3 text-sm text-red-400">{syncCikError}</p>
        ) : null}
        {syncCikResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-3 font-semibold text-slate-200">{syncCikResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3">
              <div><dt className="text-slate-500">SEC tickers</dt><dd className="text-slate-200">{syncCikResult.tickers_in_sec_file.toLocaleString()}</dd></div>
              <div><dt className="text-slate-500">Symbols checked</dt><dd className="text-slate-200">{syncCikResult.symbols_checked}</dd></div>
              <div><dt className="text-slate-500">Updated</dt><dd className="text-emerald-400">{syncCikResult.symbols_updated}</dd></div>
              <div><dt className="text-slate-500">Already set</dt><dd className="text-slate-400">{syncCikResult.symbols_already_set}</dd></div>
              <div><dt className="text-slate-500">Not found in SEC</dt><dd className="text-slate-400">{syncCikResult.symbols_not_found}</dd></div>
            </dl>
            {syncCikResult.errors.length > 0 && (
              <div className="mt-3 max-h-24 overflow-y-auto rounded bg-slate-900/80 p-2 text-xs text-amber-300">
                {syncCikResult.errors.slice(0, 5).map((e, i) => (
                  <div key={i} className="break-all">{e}</div>
                ))}
              </div>
            )}
          </div>
        ) : null}
      </Card>

      {/* ── SEC Filing Classification (FMP catch-up) ────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">SEC Filing Classification <span className="ml-2 text-xs font-normal text-slate-500">(FMP catch-up)</span></h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Fetches recent 8-K, 424B*, and 6-K filings via FMP for all DB symbols and classifies them.
              Runs every 30 min as a catch-up safety net — the primary real-time signal is the EDGAR RSS poller
              (every 2 min, scheduled automatically). Manual run uses a 30-day window.
              Results stored in <code className="rounded bg-slate-800 px-1 text-slate-300">sec_filing_classifications</code>.
            </p>
          </div>
          <button
            type="button"
            onClick={runSecFilingClassify}
            disabled={!canUseAdminApi || secFilingClassifyRunning}
            className="rounded bg-purple-700 px-4 py-2 text-sm font-medium text-white hover:bg-purple-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {secFilingClassifyRunning ? "Running…" : "Run SEC Filing Classify"}
          </button>
        </div>
        {secFilingClassifyError ? (
          <p className="mb-3 text-sm text-red-400">{secFilingClassifyError}</p>
        ) : null}
        {secFilingClassifyResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-3 font-semibold text-slate-200">{secFilingClassifyResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4 mb-3">
              <div><dt className="text-slate-500">Symbols</dt><dd className="text-slate-200">{secFilingClassifyResult.symbols_processed}</dd></div>
              <div><dt className="text-slate-500">Filings fetched</dt><dd className="text-slate-200">{secFilingClassifyResult.filings_fetched}</dd></div>
              <div><dt className="text-slate-500">Classified</dt><dd className="text-emerald-400">{secFilingClassifyResult.filings_classified}</dd></div>
              <div><dt className="text-slate-500">Skipped (existing)</dt><dd className="text-slate-400">{secFilingClassifyResult.filings_skipped_existing}</dd></div>
              <div><dt className="text-slate-500">High Impact</dt><dd className="text-red-400">{secFilingClassifyResult.high}</dd></div>
              <div><dt className="text-slate-500">Medium Impact</dt><dd className="text-amber-400">{secFilingClassifyResult.medium}</dd></div>
              <div><dt className="text-slate-500">Low Impact</dt><dd className="text-slate-400">{secFilingClassifyResult.low}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={secFilingClassifyResult.errors > 0 ? "text-amber-400" : "text-slate-400"}>{secFilingClassifyResult.errors}</dd></div>
            </dl>

            {secFilingClassifyResult.category_breakdown.length > 0 && (
              <div className="mt-3">
                <p className="text-xs font-semibold uppercase tracking-wide text-slate-400 mb-2">Category Breakdown</p>
                <div className="space-y-1.5">
                  {secFilingClassifyResult.category_breakdown.map((cat) => {
                    const isHigh = ["dividend_suspension","redemption_notice","preferred_conversion","preferred_delisting","preferred_issuance","listed_notes","rights_modification","bankruptcy_receivership","default_triggering_event","delisting_notice","financial_restatement","change_in_control","material_agreement_termination"].includes(cat.category);
                    const isMedium = ["common_equity_offering","management_departure","articles_amendment","auditor_change","new_issuance","earnings_coverage"].includes(cat.category);
                    const countColor = isHigh ? "text-red-400" : isMedium ? "text-amber-400" : "text-slate-400";
                    const label = cat.category.replace(/_/g, " ").replace(/\b\w/g, c => c.toUpperCase());
                    return (
                      <div key={cat.category} className="flex items-center gap-3 text-xs">
                        <span className={`w-5 text-right font-semibold ${countColor}`}>{cat.count}</span>
                        <span className="text-slate-300 w-48">{label}</span>
                        <div className="flex gap-1.5 flex-wrap">
                          {cat.sample_symbols.map(sym => (
                            <a
                              key={sym}
                              href={`/sec-filings?symbol=${sym}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="rounded border border-sky-700 bg-sky-900/30 px-1.5 py-0.5 text-sky-300 hover:text-sky-200 font-mono"
                            >
                              {sym}
                            </a>
                          ))}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {secFilingClassifyResult.skipped_no_llm_key && (
              <p className="mt-2 text-xs text-amber-400">Note: LLM_API_KEY not configured — rule-only classification used.</p>
            )}
            {secFilingClassifyResult.error_messages.length > 0 ? (
              <div className="mt-3 max-h-32 overflow-y-auto rounded bg-slate-900/80 p-2 text-xs text-amber-300">
                {secFilingClassifyResult.error_messages.slice(0, 10).map((e, i) => (
                  <div key={i} className="break-all">{e}</div>
                ))}
              </div>
            ) : null}
          </div>
        ) : null}
      </Card>

      {/* ── Enrich SEC Summaries ──────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Enrich SEC Summaries (last 20)</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Run the LLM on the latest 20 high/medium SEC filing classifications with no AI summary yet and write back
              <code className="rounded bg-slate-800 px-1 text-slate-300">ai_summary</code>,{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">trader_action</code>, and{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">expected_price_move</code>.
            </p>
          </div>
          <button
            type="button"
            onClick={runSecEnrich}
            disabled={!canUseAdminApi || secEnrichRunning}
            className="rounded bg-sky-700 px-4 py-2 text-sm font-medium text-white hover:bg-sky-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {secEnrichRunning ? "Running…" : "Enrich SEC Summaries"}
          </button>
        </div>
        {secEnrichError ? (
          <p className="mb-3 text-sm text-red-400">{secEnrichError}</p>
        ) : null}
        {secEnrichResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{secEnrichResult.message}</p>
            <dl className="grid grid-cols-3 gap-x-4 gap-y-1">
              <div><dt className="text-slate-500">Enriched</dt><dd className="text-emerald-400">{secEnrichResult.enriched}</dd></div>
              <div><dt className="text-slate-500">Skipped</dt><dd className="text-slate-400">{secEnrichResult.skipped}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={secEnrichResult.errors > 0 ? "text-amber-400" : "text-slate-400"}>{secEnrichResult.errors}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── SEC Filing Classification Stats ─────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">SEC Filing Classification Stats</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Aggregated metrics from the <code className="rounded bg-slate-800 px-1 text-slate-300">sec_filing_classifications</code> table.
              Scheduled every 30 min Mon–Fri 6AM–6PM ET.
            </p>
          </div>
          <button
            type="button"
            onClick={loadSecStats}
            disabled={!canUseAdminApi || secStatsLoading}
            className="rounded bg-slate-700 px-4 py-2 text-sm font-medium text-white hover:bg-slate-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {secStatsLoading ? "Loading…" : "Load Stats"}
          </button>
        </div>
        {secStatsError && <p className="mb-3 text-sm text-red-400">{secStatsError}</p>}
        {secStats && (
          <div className="space-y-4 font-mono text-sm">
            <dl className="grid grid-cols-2 gap-x-6 gap-y-1 sm:grid-cols-3">
              <div><dt className="text-slate-500">All time</dt><dd className="text-slate-200">{secStats.total_classified.toLocaleString()}</dd></div>
              <div><dt className="text-slate-500">This week</dt><dd className="text-slate-200">{secStats.classified_this_week.toLocaleString()}</dd></div>
              <div><dt className="text-slate-500">Today</dt><dd className="text-slate-200">{secStats.classified_today.toLocaleString()}</dd></div>
            </dl>
            <div>
              <p className="text-slate-500 text-xs mb-1.5 uppercase tracking-wide">By Impact Level</p>
              <div className="flex flex-wrap gap-3">
                {["high", "medium", "low", "unclassified"].map((lvl) => (
                  <div key={lvl} className="flex items-center gap-1.5">
                    <span className={`w-2 h-2 rounded-full flex-shrink-0 ${lvl === "high" ? "bg-red-500" : lvl === "medium" ? "bg-amber-500" : lvl === "low" ? "bg-slate-500" : "bg-slate-700"}`} />
                    <span className="text-slate-400 capitalize">{lvl}:</span>
                    <span className="text-slate-200">{(secStats.by_impact_level[lvl] ?? 0).toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <p className="text-slate-500 text-xs mb-1.5 uppercase tracking-wide">By Form Type</p>
              <div className="flex flex-wrap gap-3">
                {Object.entries(secStats.by_form_type).sort(([, a], [, b]) => b - a).map(([k, v]) => (
                  <div key={k} className="flex items-center gap-1.5">
                    <span className="text-slate-400 text-xs">{k}:</span>
                    <span className="text-slate-200">{v.toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
            <div>
              <p className="text-slate-500 text-xs mb-1.5 uppercase tracking-wide">By Classifier</p>
              <div className="flex flex-wrap gap-3">
                {Object.entries(secStats.by_classified_by).sort(([, a], [, b]) => b - a).map(([k, v]) => (
                  <div key={k} className="flex items-center gap-1.5">
                    <span className="text-slate-400 text-xs">{k}:</span>
                    <span className="text-slate-200">{v.toLocaleString()}</span>
                  </div>
                ))}
              </div>
            </div>
            {secStats.last_classified_at && (
              <p className="text-xs text-slate-500">Last run: {new Date(secStats.last_classified_at).toLocaleString()}</p>
            )}
          </div>
        )}
      </Card>

      {/* ── SEC Filing Manual Override & Reclassify ──────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4">
          <h2 className="text-lg font-semibold text-slate-100">SEC Filing Classification Override</h2>
          <p className="mt-0.5 text-xs text-slate-400">
            Override the impact level of a specific filing, or delete its classification so it is re-processed on the next 30-min run. Find filing IDs in the Audit Log below.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-6 sm:grid-cols-2">
          <div className="space-y-3">
            <p className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Set Impact Level</p>
            <div className="flex flex-wrap gap-2">
              <input type="number" placeholder="Filing ID" value={secOverrideFilingId} onChange={(e) => setSecOverrideFilingId(e.target.value)}
                className="w-28 rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500" />
              <select value={secOverrideLevel} onChange={(e) => setSecOverrideLevel(e.target.value)}
                className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200">
                <option value="high">High</option>
                <option value="medium">Medium</option>
                <option value="low">Low</option>
              </select>
            </div>
            <input type="text" placeholder="Category (optional)" value={secOverrideCategory} onChange={(e) => setSecOverrideCategory(e.target.value)}
              className="w-full rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500" />
            <input type="text" placeholder="Reason (optional)" value={secOverrideReason} onChange={(e) => setSecOverrideReason(e.target.value)}
              className="w-full rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500" />
            <button type="button" onClick={runSecOverride} disabled={!canUseAdminApi || secOverrideRunning || !secOverrideFilingId}
              className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed">
              {secOverrideRunning ? "Saving…" : "Apply Override"}
            </button>
            {secOverrideError && <p className="text-xs text-red-400">{secOverrideError}</p>}
            {secOverrideResult && <p className="text-xs text-emerald-400">{secOverrideResult}</p>}
          </div>
          <div className="space-y-3">
            <p className="text-xs font-semibold text-slate-300 uppercase tracking-wide">Re-queue for Classification</p>
            <p className="text-xs text-slate-500">Deletes the classification row so it is re-fetched and re-classified on the next scheduled run (~30 min).</p>
            <div className="flex flex-wrap gap-2">
              <input type="number" placeholder="Filing ID" value={secReclassifyId} onChange={(e) => setSecReclassifyId(e.target.value)}
                className="w-28 rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-sm text-slate-200 placeholder-slate-500" />
              <button type="button" onClick={runSecReclassify} disabled={!canUseAdminApi || secReclassifyRunning || !secReclassifyId}
                className="rounded bg-violet-700 px-4 py-2 text-sm font-medium text-white hover:bg-violet-600 disabled:opacity-50 disabled:cursor-not-allowed">
                {secReclassifyRunning ? "Deleting…" : "Re-queue"}
              </button>
            </div>
            {secReclassifyError && <p className="text-xs text-red-400">{secReclassifyError}</p>}
            {secReclassifyResult && <p className="text-xs text-emerald-400">{secReclassifyResult}</p>}
          </div>
        </div>
      </Card>

      {/* ── SEC Filing Classification Audit Log ──────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">SEC Filing Classification Audit Log</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Recent classified SEC filings. Use to review classifier accuracy and find filing IDs for overrides.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 items-center">
            <input
              type="text"
              placeholder="Search symbol…"
              value={secAuditSearch}
              onChange={(e) => setSecAuditSearch(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") { setSecAuditPage(1); loadSecAuditLog(1); } }}
              className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-xs text-slate-200 placeholder-slate-500 w-32"
            />
            <select value={secAuditImpactFilter} onChange={(e) => setSecAuditImpactFilter(e.target.value)}
              className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-xs text-slate-200">
              <option value="">All levels</option>
              <option value="high">High</option>
              <option value="medium">Medium</option>
              <option value="low">Low</option>
            </select>
            <select value={secAuditFormTypeFilter} onChange={(e) => setSecAuditFormTypeFilter(e.target.value)}
              className="rounded border border-slate-600 bg-slate-800 px-2 py-1.5 text-xs text-slate-200">
              <option value="">All forms</option>
              <option value="8-K">8-K</option>
              <option value="424B5">424B5</option>
              <option value="424B2">424B2</option>
              <option value="10-K">10-K</option>
              <option value="10-Q">10-Q</option>
              <option value="6-K">6-K</option>
            </select>
            <button type="button" onClick={() => { setSecAuditPage(1); loadSecAuditLog(1); }} disabled={!canUseAdminApi || secAuditLoading}
              className="rounded bg-slate-700 px-4 py-2 text-sm font-medium text-white hover:bg-slate-600 disabled:opacity-50 disabled:cursor-not-allowed">
              {secAuditLoading ? "Loading…" : "Load Audit Log"}
            </button>
          </div>
        </div>
        {secAuditError && <p className="mb-3 text-sm text-red-400">{secAuditError}</p>}
        {secAuditItems.length > 0 && (
          <div>
            <div className="flex items-center justify-between mb-2">
              <p className="text-xs text-slate-500">
                Showing {((secAuditPage - 1) * SEC_AUDIT_PAGE_SIZE) + 1}–{Math.min(secAuditPage * SEC_AUDIT_PAGE_SIZE, secAuditTotal)} of {secAuditTotal.toLocaleString()} filings
              </p>
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => loadSecAuditLog(1)}
                  disabled={secAuditPage === 1 || secAuditLoading}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >«</button>
                <button
                  type="button"
                  onClick={() => loadSecAuditLog(secAuditPage - 1)}
                  disabled={secAuditPage === 1 || secAuditLoading}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >‹</button>
                <span className="text-xs text-slate-400 px-1">
                  Page {secAuditPage} / {Math.max(1, Math.ceil(secAuditTotal / SEC_AUDIT_PAGE_SIZE))}
                </span>
                <button
                  type="button"
                  onClick={() => loadSecAuditLog(secAuditPage + 1)}
                  disabled={secAuditPage >= Math.ceil(secAuditTotal / SEC_AUDIT_PAGE_SIZE) || secAuditLoading}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >›</button>
                <button
                  type="button"
                  onClick={() => loadSecAuditLog(Math.ceil(secAuditTotal / SEC_AUDIT_PAGE_SIZE))}
                  disabled={secAuditPage >= Math.ceil(secAuditTotal / SEC_AUDIT_PAGE_SIZE) || secAuditLoading}
                  className="rounded px-2 py-1 text-xs bg-slate-700 text-slate-300 hover:bg-slate-600 disabled:opacity-40 disabled:cursor-not-allowed"
                >»</button>
              </div>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-left text-slate-500 border-b border-slate-700">
                    <th className="pb-1.5 pr-3 font-medium">ID</th>
                    <th className="pb-1.5 pr-3 font-medium">Symbol</th>
                    <th className="pb-1.5 pr-3 font-medium">Form</th>
                    <th className="pb-1.5 pr-3 font-medium">Filed</th>
                    <th className="pb-1.5 pr-3 font-medium">Level</th>
                    <th className="pb-1.5 pr-3 font-medium">Category</th>
                    <th className="pb-1.5 pr-3 font-medium">Classifier</th>
                    <th className="pb-1.5 pr-3 font-medium">Classified</th>
                    <th className="pb-1.5 font-medium">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800">
                  {secAuditItems.map((item) => {
                    const lvlCls = item.impact_level === "high" ? "text-red-400" : item.impact_level === "medium" ? "text-amber-400" : "text-slate-500";
                    return (
                      <tr key={item.id} className="hover:bg-slate-800/40">
                        <td className="py-2 pr-3 font-mono text-slate-400">{item.id}</td>
                        <td className="py-2 pr-3 font-mono font-medium text-sky-400">
                          <a href={`/sec-filings?symbol=${item.symbol}`} className="hover:underline">{item.symbol}</a>
                        </td>
                        <td className="py-2 pr-3 font-mono text-slate-300">{item.form_type ?? "—"}</td>
                        <td className="py-2 pr-3 text-slate-500 whitespace-nowrap">{item.filing_date ?? "—"}</td>
                        <td className={`py-2 pr-3 font-medium capitalize ${lvlCls}`}>{item.impact_level ?? "—"}</td>
                        <td className="py-2 pr-3 text-slate-400 max-w-[140px] truncate" title={item.impact_category ?? ""}>{item.impact_category ?? "—"}</td>
                        <td className="py-2 pr-3 text-slate-500 font-mono">{item.classified_by ?? "—"}</td>
                        <td className="py-2 pr-3 text-slate-500 whitespace-nowrap">{item.classified_at ? new Date(item.classified_at).toLocaleDateString() : "—"}</td>
                        <td className="py-2 flex gap-2">
                          <a href={`/sec/${item.id}`} className="text-slate-500 hover:text-slate-300 text-[10px]">View ↗</a>
                          <a href={item.filing_url} target="_blank" rel="noopener noreferrer" className="text-slate-500 hover:text-slate-300 text-[10px]">SEC ↗</a>
                          <button type="button" onClick={() => { setSecReclassifyId(String(item.id)); }}
                            className="text-violet-400 hover:text-violet-300 text-[10px] transition-colors" title="Copy ID to re-queue field">
                            Re-queue
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Card>

      {/* ── News Publisher Audit ───────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "classification" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">News Publisher Audit</h2>
          </div>
          <button
            type="button"
            onClick={() => loadAudit()}
            disabled={!canUseAdminApi || auditLoading}
            className="rounded bg-slate-700 px-3 py-2 text-sm font-medium text-slate-100 hover:bg-slate-600 disabled:opacity-50"
          >
            {auditLoading ? "Refreshing…" : "Refresh"}
          </button>
        </div>

        {auditError ? (
          <p className="mb-3 text-sm text-red-400">{auditError}</p>
        ) : null}

        {auditData ? (
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-slate-700">
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">Site</th>
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">First Seen</th>
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">Last Seen</th>
                  <th className="py-2 pr-4 text-right font-medium text-slate-400">Articles</th>
                  <th className="py-2 pr-4 text-left font-medium text-slate-400">Classified</th>
                  <th className="py-2 text-left font-medium text-slate-400">Example Headline</th>
                </tr>
              </thead>
              <tbody>
                {auditData.entries.map((row) => (
                  <tr
                    key={row.id}
                    className="border-b border-slate-800 last:border-b-0"
                  >
                    <td className="py-2 pr-4 font-mono text-slate-200">{row.site}</td>
                    <td className="py-2 pr-4 text-slate-400">
                      {row.first_seen ? new Date(row.first_seen).toLocaleString() : "—"}
                    </td>
                    <td className="py-2 pr-4 text-slate-400">
                      {row.last_seen ? new Date(row.last_seen).toLocaleString() : "—"}
                    </td>
                    <td className="py-2 pr-4 text-right font-mono text-slate-300">
                      {row.article_count.toLocaleString()}
                    </td>
                    <td className="py-2 pr-4">
                      {row.is_classified ? (
                        <span className="inline-flex rounded-full bg-emerald-900/50 px-2 py-0.5 text-xs font-medium text-emerald-300">
                          Yes
                        </span>
                      ) : (
                        <span className="inline-flex rounded-full bg-amber-900/50 px-2 py-0.5 text-xs font-medium text-amber-300">
                          No
                        </span>
                      )}
                    </td>
                    <td className="max-w-[320px] truncate py-2 text-slate-400" title={row.example_headline ?? undefined}>
                      {row.example_headline ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-2 text-xs text-slate-500">
              {auditData.total} publisher(s) total
            </p>
          </div>
        ) : canUseAdminApi ? (
          <p className="text-sm text-slate-400">Loading audit…</p>
        ) : (
          <p className="text-sm text-slate-500">Checking admin access…</p>
        )}
      </Card>

      <Card className={`p-4 ${activeTab === "securities" ? "" : "hidden"}`}>
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-lg font-semibold text-slate-100">Credit Ratings</h2>
          <button
            type="button"
            onClick={saveRatings}
            disabled={!activeSymbol || loading}
            className="rounded bg-emerald-700 px-4 py-2 text-sm font-medium text-white hover:bg-emerald-600 disabled:opacity-60"
          >
            Save Credit Ratings
          </button>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
          {(
            [
              ["sp_rating", "S&P Rating"],
              ["sp_outlook", "S&P Outlook"],
              ["sp_date", "S&P Date (YYYY-MM-DD)"],
              ["moodys_rating", "Moody's Rating"],
              ["moodys_outlook", "Moody's Outlook"],
              ["moodys_date", "Moody's Date (YYYY-MM-DD)"],
              ["fitch_rating", "Fitch Rating"],
              ["fitch_outlook", "Fitch Outlook"],
              ["fitch_date", "Fitch Date (YYYY-MM-DD)"],
            ] as Array<[keyof RatingsForm, string]>
          ).map(([key, label]) => (
            <label key={key}>
              <span className="mb-1 block text-sm text-slate-300">{label}</span>
              <input
                type="text"
                value={ratingsForm[key]}
                onChange={(e) =>
                  setRatingsForm((prev) => ({ ...prev, [key]: e.target.value }))
                }
                className="w-full rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
                disabled={!activeSymbol}
              />
            </label>
          ))}
        </div>
      </Card>

      <Card className={`p-4 ${activeTab === "securities" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Bulk Ratings CSV Upload</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Upload a UTF-8 CSV with a <code className="rounded bg-slate-800 px-1 text-slate-300">symbol</code> column plus any rating columns:
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">sp_rating</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">sp_outlook</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">sp_date</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">moodys_rating</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">moodys_outlook</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">moodys_date</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">fitch_rating</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">fitch_outlook</code>,
              {" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">fitch_date</code>.
            </p>
          </div>
          <button
            type="button"
            onClick={uploadRatingsCsv}
            disabled={!canUseAdminApi || ratingsCsvUploading}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50"
          >
            {ratingsCsvUploading ? "Uploading…" : "Upload CSV"}
          </button>
        </div>
        <div className="mb-3">
          <input
            type="file"
            accept=".csv,text/csv"
            onChange={(e) => setRatingsCsvFile(e.target.files?.[0] ?? null)}
            className="block w-full text-sm text-slate-300 file:mr-4 file:rounded file:border-0 file:bg-slate-700 file:px-3 file:py-2 file:text-sm file:font-medium file:text-slate-100 hover:file:bg-slate-600"
          />
        </div>
        {ratingsCsvError ? <p className="mb-3 text-sm text-red-400">{ratingsCsvError}</p> : null}
        {ratingsCsvResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">CSV upload complete.</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
              <div><dt className="text-slate-500">Rows processed</dt><dd className="text-slate-200">{ratingsCsvResult.rows_processed}</dd></div>
              <div><dt className="text-slate-500">Rows updated</dt><dd className="text-emerald-400">{ratingsCsvResult.rows_updated}</dd></div>
              <div><dt className="text-slate-500">Rows skipped</dt><dd className="text-amber-400">{ratingsCsvResult.rows_skipped}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={ratingsCsvResult.errors.length > 0 ? "text-red-400" : "text-slate-400"}>{ratingsCsvResult.errors.length}</dd></div>
            </dl>
            {ratingsCsvResult.errors.length > 0 ? (
              <div className="mt-3 max-h-32 overflow-y-auto rounded bg-slate-900/80 p-2 text-xs text-red-300">
                {ratingsCsvResult.errors.slice(0, 20).map((entry, index) => (
                  <div key={`${entry}-${index}`} className="break-all">{entry}</div>
                ))}
                {ratingsCsvResult.errors.length > 20 ? (
                  <div className="mt-1 text-slate-500">… and {ratingsCsvResult.errors.length - 20} more</div>
                ) : null}
              </div>
            ) : null}
          </div>
        ) : null}
      </Card>

      {/* ── Prices Fetch ────────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Prices Fetch</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Fetch latest quotes for all securities from FMP and upsert into the{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">prices</code> table.
              Triggers CY recalculation automatically.
            </p>
          </div>
          <button
            type="button"
            onClick={runPricesFetch}
            disabled={!canUseAdminApi || pricesFetchRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {pricesFetchRunning ? "Running…" : "Run Prices Fetch"}
          </button>
        </div>
        {pricesFetchError ? <p className="mb-3 text-sm text-red-400">{pricesFetchError}</p> : null}
        {pricesFetchResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{pricesFetchResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3 lg:grid-cols-4">
              <div><dt className="text-slate-500">Symbols requested</dt><dd className="text-slate-200">{pricesFetchResult.requested_symbols}</dd></div>
              <div><dt className="text-slate-500">Quotes fetched</dt><dd className="text-slate-200">{pricesFetchResult.fetched_quotes}</dd></div>
              <div><dt className="text-slate-500">Inserted</dt><dd className="text-emerald-400">{pricesFetchResult.inserted_prices}</dd></div>
              <div><dt className="text-slate-500">Updated</dt><dd className="text-sky-400">{pricesFetchResult.updated_prices}</dd></div>
              <div><dt className="text-slate-500">Missing</dt><dd className={pricesFetchResult.missing_count > 0 ? "text-amber-400" : "text-slate-400"}>{pricesFetchResult.missing_count}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={pricesFetchResult.error_count > 0 ? "text-red-400" : "text-slate-400"}>{pricesFetchResult.error_count}</dd></div>
              <div><dt className="text-slate-500">Recalculated</dt><dd className="text-slate-200">{pricesFetchResult.recalculation_symbols}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── Dividends Fetch ──────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Dividends Fetch</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Fetch recent dividend history for every symbol and upsert to{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">dividends</code>.
              Same as the daily scheduled job. Triggers CY recalculation for changed symbols.
            </p>
          </div>
          <button
            type="button"
            onClick={runDividendsFetch}
            disabled={!canUseAdminApi || dividendsFetchRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {dividendsFetchRunning ? "Running…" : "Run Dividends Fetch"}
          </button>
        </div>
        {dividendsFetchError ? <p className="mb-3 text-sm text-red-400">{dividendsFetchError}</p> : null}
        {dividendsFetchResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{dividendsFetchResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3 lg:grid-cols-4">
              <div><dt className="text-slate-500">Symbols requested</dt><dd className="text-slate-200">{dividendsFetchResult.requested_symbols}</dd></div>
              <div><dt className="text-slate-500">Processed</dt><dd className="text-slate-200">{dividendsFetchResult.processed_symbols}</dd></div>
              <div><dt className="text-slate-500">Inserted</dt><dd className="text-emerald-400">{dividendsFetchResult.inserted_rows}</dd></div>
              <div><dt className="text-slate-500">Updated</dt><dd className="text-sky-400">{dividendsFetchResult.updated_rows}</dd></div>
              <div><dt className="text-slate-500">Empty symbols</dt><dd className="text-slate-400">{dividendsFetchResult.empty_symbols}</dd></div>
              <div><dt className="text-slate-500">Failed</dt><dd className={dividendsFetchResult.failed_symbols > 0 ? "text-amber-400" : "text-slate-400"}>{dividendsFetchResult.failed_symbols}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={dividendsFetchResult.error_count > 0 ? "text-red-400" : "text-slate-400"}>{dividendsFetchResult.error_count}</dd></div>
              <div><dt className="text-slate-500">Recalculated</dt><dd className="text-slate-200">{dividendsFetchResult.recalculation_symbols}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── Dividends Backfill ───────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Dividends Backfill</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Full dividend history backfill from FMP for all symbols. Use to initially
              populate or repair the{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">dividends</code> table.
              This can take several minutes.
            </p>
          </div>
          <button
            type="button"
            onClick={runDividendsBackfill}
            disabled={!canUseAdminApi || dividendsBackfillRunning}
            className="rounded bg-amber-700 px-4 py-2 text-sm font-medium text-white hover:bg-amber-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {dividendsBackfillRunning ? "Running…" : "Run Dividends Backfill"}
          </button>
        </div>
        {dividendsBackfillError ? <p className="mb-3 text-sm text-red-400">{dividendsBackfillError}</p> : null}
        {dividendsBackfillResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{dividendsBackfillResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3 lg:grid-cols-4">
              <div><dt className="text-slate-500">Symbols requested</dt><dd className="text-slate-200">{dividendsBackfillResult.requested_symbols}</dd></div>
              <div><dt className="text-slate-500">Processed</dt><dd className="text-slate-200">{dividendsBackfillResult.processed_symbols}</dd></div>
              <div><dt className="text-slate-500">Inserted</dt><dd className="text-emerald-400">{dividendsBackfillResult.inserted_rows}</dd></div>
              <div><dt className="text-slate-500">Updated</dt><dd className="text-sky-400">{dividendsBackfillResult.updated_rows}</dd></div>
              <div><dt className="text-slate-500">Empty</dt><dd className="text-slate-400">{dividendsBackfillResult.empty_symbols}</dd></div>
              <div><dt className="text-slate-500">Failed</dt><dd className={dividendsBackfillResult.failed_symbols > 0 ? "text-amber-400" : "text-slate-400"}>{dividendsBackfillResult.failed_symbols}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={dividendsBackfillResult.error_count > 0 ? "text-red-400" : "text-slate-400"}>{dividendsBackfillResult.error_count}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── Price History Backfill ───────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Price History Backfill</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Backfill daily OHLC price history from FMP into{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">price_history</code>.
              Defaults to the last 52 weeks if dates are left blank.
            </p>
          </div>
        </div>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <label>
            <span className="mb-1 block text-sm text-slate-300">From Date (YYYY-MM-DD)</span>
            <input
              type="text"
              value={priceHistoryFromDate}
              onChange={(e) => setPriceHistoryFromDate(e.target.value)}
              placeholder="e.g. 2025-01-01 (optional)"
              className="w-52 rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
            />
          </label>
          <label>
            <span className="mb-1 block text-sm text-slate-300">To Date (YYYY-MM-DD)</span>
            <input
              type="text"
              value={priceHistoryToDate}
              onChange={(e) => setPriceHistoryToDate(e.target.value)}
              placeholder="e.g. 2025-12-31 (optional)"
              className="w-52 rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
            />
          </label>
          <button
            type="button"
            onClick={runPriceHistoryBackfill}
            disabled={!canUseAdminApi || priceHistoryRunning}
            className="rounded bg-amber-700 px-4 py-2 text-sm font-medium text-white hover:bg-amber-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {priceHistoryRunning ? "Running…" : "Run Price History Backfill"}
          </button>
        </div>
        {priceHistoryError ? <p className="mb-3 text-sm text-red-400">{priceHistoryError}</p> : null}
        {priceHistoryResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{priceHistoryResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3 lg:grid-cols-4">
              <div><dt className="text-slate-500">Range</dt><dd className="text-slate-200">{priceHistoryResult.from_date} → {priceHistoryResult.to_date}</dd></div>
              <div><dt className="text-slate-500">Symbols requested</dt><dd className="text-slate-200">{priceHistoryResult.requested_symbols}</dd></div>
              <div><dt className="text-slate-500">Processed</dt><dd className="text-slate-200">{priceHistoryResult.processed_symbols}</dd></div>
              <div><dt className="text-slate-500">Inserted rows</dt><dd className="text-emerald-400">{priceHistoryResult.inserted_rows}</dd></div>
              <div><dt className="text-slate-500">Updated rows</dt><dd className="text-sky-400">{priceHistoryResult.updated_rows}</dd></div>
              <div><dt className="text-slate-500">Empty</dt><dd className="text-slate-400">{priceHistoryResult.empty_symbols}</dd></div>
              <div><dt className="text-slate-500">Failed</dt><dd className={priceHistoryResult.failed_symbols > 0 ? "text-amber-400" : "text-slate-400"}>{priceHistoryResult.failed_symbols}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={priceHistoryResult.error_count > 0 ? "text-red-400" : "text-slate-400"}>{priceHistoryResult.error_count}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── Benchmarks Fetch ────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Benchmark Rates Fetch</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Fetch SOFR, SOFR3M, TY5Y, and TY10Y rates from FRED and upsert into{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">benchmark_rates</code>.
              Triggers CY recalculation for all floating-rate securities.
            </p>
          </div>
          <button
            type="button"
            onClick={runBenchmarksFetch}
            disabled={!canUseAdminApi || benchmarksFetchRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {benchmarksFetchRunning ? "Running…" : "Run Benchmarks Fetch"}
          </button>
        </div>
        {benchmarksFetchError ? <p className="mb-3 text-sm text-red-400">{benchmarksFetchError}</p> : null}
        {benchmarksFetchResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{benchmarksFetchResult.message}</p>
            <dl className="mb-3 grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
              <div><dt className="text-slate-500">Inserted</dt><dd className="text-emerald-400">{benchmarksFetchResult.inserted}</dd></div>
              <div><dt className="text-slate-500">Updated</dt><dd className="text-sky-400">{benchmarksFetchResult.updated}</dd></div>
              <div><dt className="text-slate-500">Failed</dt><dd className={benchmarksFetchResult.failed > 0 ? "text-red-400" : "text-slate-400"}>{benchmarksFetchResult.failed}</dd></div>
              <div><dt className="text-slate-500">Floaters recalculated</dt><dd className="text-slate-200">{benchmarksFetchResult.recalculation_symbols}</dd></div>
            </dl>
            {benchmarksFetchResult.rates.length > 0 ? (
              <div>
                <p className="mb-1 text-xs text-slate-500">Rates fetched:</p>
                <ul className="space-y-0.5">
                  {benchmarksFetchResult.rates.map((r) => (
                    <li key={r} className="text-slate-300">{r}</li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        ) : null}
      </Card>

      {/* ── Batch yield calculations (CY, accumulated dividend, stripped, etc.) ─ */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Batch yield calculations</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Runs <code className="rounded bg-slate-800 px-1 text-slate-300">run_cy_batch</code>{" "}
              (current yield, accumulated dividend, stripped price, CY stripped, YTC/YTM/YTW, etc.)
              and writes to{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">calculated_metrics</code>.
              Leave symbols blank to refresh all securities, or enter one or more symbols (comma or space).
            </p>
          </div>
        </div>
        <div className="mb-4 flex flex-wrap items-end gap-3">
          <label className="min-w-[280px] flex-1">
            <span className="mb-1 block text-sm text-slate-300">
              Symbols (comma or space separated — leave blank for all)
            </span>
            <input
              type="text"
              value={calcSymbolsInput}
              onChange={(e) => setCalcSymbolsInput(e.target.value.toUpperCase())}
              placeholder="e.g. JXNPA, ABRPD (blank = all)"
              className="w-full rounded border border-slate-600 bg-slate-800 px-3 py-2 text-sm text-slate-100"
            />
          </label>
          <button
            type="button"
            onClick={runCalculations}
            disabled={!canUseAdminApi || calcRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:cursor-not-allowed disabled:opacity-50"
          >
            {calcRunning ? "Running…" : "Run calculations"}
          </button>
        </div>
        {calcError ? <p className="mb-3 text-sm text-red-400">{calcError}</p> : null}
        {calcResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{calcResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
              <div>
                <dt className="text-slate-500">Processed</dt>
                <dd className="text-slate-200">{calcResult.processed}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Updated</dt>
                <dd className="text-sky-400">{calcResult.updated}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Created</dt>
                <dd className="text-emerald-400">{calcResult.created}</dd>
              </div>
              <div>
                <dt className="text-slate-500">Skipped</dt>
                <dd className="text-slate-400">{calcResult.skipped}</dd>
              </div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── News Scout ──────────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">News Publisher Scout</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Fetch a large batch of FMP news, tally publishers, and upsert into{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">news_publisher_discoveries</code>.
              Same as the scheduled job (3×/day). Use to refresh the publisher audit table above.
            </p>
          </div>
          <button
            type="button"
            onClick={runNewsScout}
            disabled={!canUseAdminApi || newsScoutRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {newsScoutRunning ? "Running…" : "Run News Scout"}
          </button>
        </div>
        {newsScoutError ? <p className="mb-3 text-sm text-red-400">{newsScoutError}</p> : null}
        {newsScoutResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{newsScoutResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-3 lg:grid-cols-4">
              <div><dt className="text-slate-500">Symbols queried</dt><dd className="text-slate-200">{newsScoutResult.symbols_queried}</dd></div>
              <div><dt className="text-slate-500">Articles fetched</dt><dd className="text-slate-200">{newsScoutResult.articles_fetched}</dd></div>
              <div><dt className="text-slate-500">Sites seen</dt><dd className="text-slate-200">{newsScoutResult.sites_seen}</dd></div>
              <div><dt className="text-slate-500">Classified</dt><dd className="text-emerald-400">{newsScoutResult.sites_classified}</dd></div>
              <div><dt className="text-slate-500">Unclassified</dt><dd className={newsScoutResult.sites_unclassified > 0 ? "text-amber-400" : "text-slate-400"}>{newsScoutResult.sites_unclassified}</dd></div>
              <div><dt className="text-slate-500">Upserted</dt><dd className="text-slate-200">{newsScoutResult.upserted}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={newsScoutResult.error_count > 0 ? "text-red-400" : "text-slate-400"}>{newsScoutResult.error_count}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── Earnings Fetch ───────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Earnings Fetch</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Run the earnings calendar fetch: pulls upcoming earnings from FMP and updates{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">next_report_date</code> /{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">eps</code> fields. Same as the scheduled job (Mon–Fri 7:00 AM ET).
            </p>
          </div>
          <button
            type="button"
            onClick={runEarningsFetch}
            disabled={!canUseAdminApi || earningsFetchRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {earningsFetchRunning ? "Running…" : "Run Earnings Fetch"}
          </button>
        </div>
        {earningsFetchError ? <p className="mb-3 text-sm text-red-400">{earningsFetchError}</p> : null}
        {earningsFetchResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{earningsFetchResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
              <div><dt className="text-slate-500">Calendar rows</dt><dd className="text-slate-200">{earningsFetchResult.calendar_rows_fetched}</dd></div>
              <div><dt className="text-slate-500">Symbols matched</dt><dd className="text-slate-200">{earningsFetchResult.symbols_matched}</dd></div>
              <div><dt className="text-slate-500">Securities updated</dt><dd className="text-emerald-400">{earningsFetchResult.securities_updated}</dd></div>
              <div><dt className="text-slate-500">EPS backfilled</dt><dd className="text-sky-400">{earningsFetchResult.eps_backfilled}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={earningsFetchResult.error_count > 0 ? "text-red-400" : "text-slate-400"}>{earningsFetchResult.error_count}</dd></div>
            </dl>
          </div>
        ) : null}
      </Card>

      {/* ── IPO Scanner ──────────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "data-feeds" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">IPO Scanner</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Scrape the QuantumOnline IPO list for new preferred and income securities, then
              fetch detail pages and insert new records into{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">securities</code> +{" "}
              <code className="rounded bg-slate-800 px-1 text-slate-300">credit_ratings</code>.
              Requires QOL_USERNAME / QOL_PASSWORD. Same as the scheduled job (Mon–Fri 8:00 AM ET).
            </p>
          </div>
          <button
            type="button"
            onClick={runIpoScrape}
            disabled={!canUseAdminApi || ipoScrapeRunning}
            className="rounded bg-blue-700 px-4 py-2 text-sm font-medium text-white hover:bg-blue-600 disabled:opacity-50 disabled:cursor-not-allowed"
          >
            {ipoScrapeRunning ? "Running…" : "Run IPO Scanner"}
          </button>
        </div>
        {ipoScrapeError ? <p className="mb-3 text-sm text-red-400">{ipoScrapeError}</p> : null}
        {ipoScrapeResult ? (
          <div className="rounded border border-slate-700 bg-slate-800/60 p-4 font-mono text-sm">
            <p className="mb-2 font-semibold text-slate-200">{ipoScrapeResult.message}</p>
            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 sm:grid-cols-4">
              <div><dt className="text-slate-500">Tickers found</dt><dd className="text-slate-200">{ipoScrapeResult.tickers_found}</dd></div>
              <div><dt className="text-slate-500">New tickers</dt><dd className="text-slate-200">{ipoScrapeResult.new_tickers}</dd></div>
              <div><dt className="text-slate-500">Inserted</dt><dd className="text-emerald-400">{ipoScrapeResult.inserted}</dd></div>
              <div><dt className="text-slate-500">Skipped</dt><dd className="text-slate-400">{ipoScrapeResult.skipped}</dd></div>
              <div><dt className="text-slate-500">Errors</dt><dd className={ipoScrapeResult.errors.length > 0 ? "text-red-400" : "text-slate-400"}>{ipoScrapeResult.errors.length}</dd></div>
            </dl>
            {ipoScrapeResult.new_symbols.length > 0 ? (
              <div className="mt-3">
                <p className="mb-1 text-xs text-slate-400">New securities inserted:</p>
                <div className="flex flex-wrap gap-1">
                  {ipoScrapeResult.new_symbols.map((sym) => (
                    <span key={sym} className="rounded bg-emerald-900/50 px-2 py-0.5 text-xs font-mono text-emerald-300">{sym}</span>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </Card>

      {/* ── Users Management ────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "users" ? "" : "hidden"}`}>
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">User Management</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              View registered users and override subscription tiers for beta testers.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <Input
              placeholder="Search by email…"
              value={usersSearch}
              onChange={(e) => setUsersSearch(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter") void loadUsers(usersSearch); }}
              className="w-56"
            />
            <Button
              size="sm"
              onClick={() => void loadUsers(usersSearch)}
              disabled={!canUseAdminApi || usersLoading}
            >
              {usersLoading ? "Loading…" : "Load Users"}
            </Button>
          </div>
        </div>

        {usersError ? <p className="mb-3 text-sm text-red-400">{usersError}</p> : null}
        {usersSuccess ? <p className="mb-3 text-sm text-green-400">{usersSuccess}</p> : null}

        {usersList.length > 0 ? (
          <div className="overflow-x-auto">
            <Table>
              <thead>
                <tr>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">ID</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Email</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Name</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Tier</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Valid Until</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Stripe Customer</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Admin</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Created</th>
                  <th className="px-3 py-2 text-left text-xs font-medium text-slate-400">Actions</th>
                </tr>
              </thead>
              <tbody>
                {usersList.map((u) => (
                  <tr key={u.id} className="border-t border-slate-700/50">
                    <td className="px-3 py-2 text-xs text-slate-300">{u.id}</td>
                    <td className="px-3 py-2 text-xs text-slate-200">{u.email}</td>
                    <td className="px-3 py-2 text-xs text-slate-400">{u.display_name ?? "—"}</td>
                    <td className="px-3 py-2">
                      <Badge variant={u.subscription_tier === "pro" ? "gain" : "neutral"}>
                        {u.subscription_tier}
                      </Badge>
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-400">
                      {u.subscription_valid_until
                        ? new Date(u.subscription_valid_until).toLocaleDateString()
                        : u.subscription_tier === "pro" ? "Indefinite" : "—"}
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-500 font-mono">
                      {u.stripe_customer_id ? u.stripe_customer_id.slice(0, 18) + "…" : "—"}
                    </td>
                    <td className="px-3 py-2 text-xs">
                      {u.is_admin ? <Badge variant="status">Admin</Badge> : "—"}
                    </td>
                    <td className="px-3 py-2 text-xs text-slate-500">
                      {new Date(u.created_at).toLocaleDateString()}
                    </td>
                    <td className="px-3 py-2">
                      {editingUserId === u.id ? (
                        <div className="flex flex-col gap-2">
                          <Select
                            value={editTier}
                            onChange={(e) => setEditTier(e.target.value)}
                          >
                            <option value="free">free</option>
                            <option value="pro">pro</option>
                          </Select>
                          <Input
                            type="datetime-local"
                            value={editValidUntil}
                            onChange={(e) => setEditValidUntil(e.target.value)}
                            placeholder="Valid until (empty = indefinite)"
                            className="text-xs"
                          />
                          <div className="flex gap-1">
                            <Button
                              size="sm"
                              onClick={() => void saveSubscriptionOverride(u.id)}
                              disabled={editSaving}
                            >
                              {editSaving ? "Saving…" : "Save"}
                            </Button>
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => setEditingUserId(null)}
                            >
                              Cancel
                            </Button>
                          </div>
                        </div>
                      ) : (
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => {
                            setEditingUserId(u.id);
                            setEditTier(u.subscription_tier);
                            setEditValidUntil(
                              u.subscription_valid_until
                                ? u.subscription_valid_until.slice(0, 16)
                                : "",
                            );
                            setUsersSuccess(null);
                            setUsersError(null);
                          }}
                        >
                          Edit
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        ) : (
          !usersLoading && (
            <p className="text-sm text-slate-500">
              Click &quot;Load Users&quot; to view registered users.
            </p>
          )
        )}
      </Card>

      {/* ── Activity Log ─────────────────────────────────────────────────────── */}
      <Card className={`p-4 ${activeTab === "activity-log" ? "" : "hidden"}`}>
        {/* Header */}
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-slate-100">Activity Log</h2>
            <p className="mt-0.5 text-xs text-slate-400">
              Persistent log of all scheduled and manually-triggered job runs. Survives server restarts. 30-day rolling window.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => { setJobLogPage(0); loadJobLog(0); }}
              disabled={!canUseAdminApi || jobLogLoading}
              className="rounded bg-slate-700 px-3 py-1.5 text-sm font-medium text-slate-200 hover:bg-slate-600 disabled:opacity-50"
            >
              {jobLogLoading ? "Loading…" : "Refresh"}
            </button>
            <button
              type="button"
              onClick={clearJobLog}
              disabled={!canUseAdminApi}
              className="rounded bg-slate-800 border border-slate-600 px-3 py-1.5 text-sm font-medium text-slate-400 hover:text-red-400 hover:border-red-500 disabled:opacity-50"
            >
              Clear All
            </button>
          </div>
        </div>

        {/* Stats Summary */}
        {jobLogStats && (
          <div className="mb-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-md bg-emerald-950/40 border border-emerald-800/40 px-3 py-2 text-center">
              <div className="text-xl font-bold text-emerald-400">{jobLogStats.totals.ok}</div>
              <div className="text-xs text-slate-400 mt-0.5">OK</div>
            </div>
            <div className="rounded-md bg-red-950/40 border border-red-800/40 px-3 py-2 text-center">
              <div className="text-xl font-bold text-red-400">{jobLogStats.totals.error}</div>
              <div className="text-xs text-slate-400 mt-0.5">Errors</div>
            </div>
            <div className="rounded-md bg-slate-800/60 border border-slate-700 px-3 py-2 text-center">
              <div className="text-xl font-bold text-slate-400">{jobLogStats.totals.skipped}</div>
              <div className="text-xs text-slate-400 mt-0.5">Skipped</div>
            </div>
          </div>
        )}

        {/* Filters */}
        <div className="mb-4 flex flex-wrap gap-2">
          <select
            value={jobLogFilterName}
            onChange={e => setJobLogFilterName(e.target.value)}
            className="rounded bg-slate-800 border border-slate-600 px-2 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-sky-500"
          >
            <option value="">All Jobs</option>
            <option value="price_fetch">price_fetch</option>
            <option value="dividend_fetch">dividend_fetch</option>
            <option value="earnings_fetch">earnings_fetch</option>
            <option value="etf_holdings_fetch">etf_holdings_fetch</option>
            <option value="pff_holdings_dedupe">pff_holdings_dedupe</option>
            <option value="news_fetch">news_fetch</option>
            <option value="news_classify">news_classify</option>
            <option value="news_scout">news_scout</option>
            <option value="sec_filings_classify">sec_filings_classify</option>
            <option value="edgar_rss_poll">edgar_rss_poll</option>
            <option value="sync_cik_mappings">sync_cik_mappings</option>
            <option value="ipo_scrape">ipo_scrape</option>
            <option value="run_stocksorters">run_stocksorters</option>
            <option value="send_alert_emails">send_alert_emails</option>
            <option value="send_price_alerts">send_price_alerts</option>
            <option value="post_twitter_alerts">post_twitter_alerts</option>
            <option value="freshness_monitor">freshness_monitor</option>
            <option value="job_log_purge">job_log_purge</option>
          </select>
          <select
            value={jobLogFilterStatus}
            onChange={e => setJobLogFilterStatus(e.target.value)}
            className="rounded bg-slate-800 border border-slate-600 px-2 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-sky-500"
          >
            <option value="">All Statuses</option>
            <option value="ok">ok</option>
            <option value="error">error</option>
            <option value="skipped">skipped</option>
          </select>
          <input
            type="date"
            value={jobLogFilterFrom}
            onChange={e => setJobLogFilterFrom(e.target.value)}
            placeholder="From date"
            className="rounded bg-slate-800 border border-slate-600 px-2 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-sky-500"
          />
          <input
            type="date"
            value={jobLogFilterTo}
            onChange={e => setJobLogFilterTo(e.target.value)}
            placeholder="To date"
            className="rounded bg-slate-800 border border-slate-600 px-2 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-sky-500"
          />
          <button
            type="button"
            onClick={() => { setJobLogPage(0); loadJobLog(0); }}
            disabled={!canUseAdminApi || jobLogLoading}
            className="rounded bg-sky-700 px-3 py-1.5 text-xs font-medium text-white hover:bg-sky-600 disabled:opacity-50"
          >
            Apply
          </button>
          {(jobLogFilterName || jobLogFilterStatus || jobLogFilterFrom || jobLogFilterTo) && (
            <button
              type="button"
              onClick={() => {
                setJobLogFilterName("");
                setJobLogFilterStatus("");
                setJobLogFilterFrom("");
                setJobLogFilterTo("");
                setJobLogPage(0);
                setTimeout(() => loadJobLog(0), 0);
              }}
              className="rounded border border-slate-600 px-3 py-1.5 text-xs text-slate-400 hover:text-slate-200"
            >
              Clear Filters
            </button>
          )}
        </div>

        {jobLogError ? <p className="mb-3 text-sm text-red-400">{jobLogError}</p> : null}
        {jobLog === null ? (
          <p className="text-sm text-slate-500">Click Refresh to load the activity log.</p>
        ) : jobLog.length === 0 ? (
          <p className="text-sm text-slate-500">No job runs match the current filters.</p>
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full border-collapse font-mono text-xs">
                <thead>
                  <tr className="border-b border-slate-700 text-left text-slate-400">
                    <th className="py-1.5 pr-4 font-medium">Time (UTC)</th>
                    <th className="py-1.5 pr-4 font-medium">Job</th>
                    <th className="py-1.5 pr-4 font-medium">Trigger</th>
                    <th className="py-1.5 pr-4 font-medium">Status</th>
                    <th className="py-1.5 pr-4 font-medium">Duration</th>
                    <th className="py-1.5 font-medium">Summary / Error</th>
                  </tr>
                </thead>
                <tbody>
                  {jobLog.map((entry) => {
                    const ts = new Date(entry.timestamp);
                    const timeStr = ts.toISOString().replace("T", " ").slice(0, 19);
                    const statusColor =
                      entry.status === "ok" ? "text-emerald-400" :
                      entry.status === "error" ? "text-red-400" :
                      "text-slate-400";
                    const triggerColor =
                      entry.trigger === "manual" ? "text-sky-400" : "text-slate-400";
                    const summaryStr = entry.error_message
                      ? entry.error_message
                      : Object.entries(entry.summary)
                          .filter(([, v]) => v !== null && v !== undefined)
                          .map(([k, v]) => `${k}=${v}`)
                          .join("  ");
                    const durationStr = entry.duration_ms != null
                      ? entry.duration_ms >= 1000
                        ? `${(entry.duration_ms / 1000).toFixed(1)}s`
                        : `${entry.duration_ms}ms`
                      : "—";
                    return (
                      <tr key={entry.id} className="border-b border-slate-800 hover:bg-slate-800/40">
                        <td className="py-1.5 pr-4 text-slate-400 whitespace-nowrap">{timeStr}</td>
                        <td className="py-1.5 pr-4 text-slate-200 whitespace-nowrap">{entry.job_name}</td>
                        <td className={`py-1.5 pr-4 whitespace-nowrap ${triggerColor}`}>{entry.trigger}</td>
                        <td className={`py-1.5 pr-4 whitespace-nowrap font-semibold ${statusColor}`}>{entry.status}</td>
                        <td className="py-1.5 pr-4 text-slate-400 whitespace-nowrap">{durationStr}</td>
                        <td className={`py-1.5 break-all ${entry.error_message ? "text-red-300" : "text-slate-300"}`}>
                          {summaryStr}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {/* Pagination */}
            <div className="mt-3 flex items-center gap-3">
              <button
                type="button"
                onClick={() => { const p = Math.max(0, jobLogPage - 1); setJobLogPage(p); loadJobLog(p); }}
                disabled={jobLogPage === 0 || jobLogLoading}
                className="rounded bg-slate-800 border border-slate-600 px-3 py-1 text-xs text-slate-300 hover:bg-slate-700 disabled:opacity-40"
              >
                ← Prev
              </button>
              <span className="text-xs text-slate-400">
                Page {jobLogPage + 1} · showing {jobLog.length} entries
              </span>
              <button
                type="button"
                onClick={() => { const p = jobLogPage + 1; setJobLogPage(p); loadJobLog(p); }}
                disabled={jobLog.length < JOB_LOG_PAGE_SIZE || jobLogLoading}
                className="rounded bg-slate-800 border border-slate-600 px-3 py-1 text-xs text-slate-300 hover:bg-slate-700 disabled:opacity-40"
              >
                Next →
              </button>
            </div>
          </>
        )}
      </Card>
      </PageShell>
    </RequireAdmin>
  );
}
