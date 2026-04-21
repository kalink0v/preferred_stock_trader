# Data Dictionary

> Last updated: April 2026 (**`sec_filing_classifications.accession_number`:** canonical SEC accession for deduping FMP vs EDGAR Atom rows; **partial** unique index (`WHERE accession_number IS NOT NULL`) — job upserts use **`ON CONFLICT … WHERE accession_number IS NOT NULL`** (SQLAlchemy **`index_where`**) so Postgres can match the index; one-shot CLI **`python -m scripts.dedupe_sec_filings`** in **`backend/`**. **`discord_post_log`:** audit trail for **`post_discord_alerts`** / **`schedule_discord_dispatch`** — **`event_type`** (`news` / `sec`), **`event_id`** (e.g. `news_42`), **`status`** (`sent` / `failed`), **`error_message`**; unique **`(event_type, event_id)`**. **`pre_market_reports`:** daily pre-market job output — **`report_date`** (unique), **`slug`**, **`report_data`** (JSONB sections: ex-div today/tomorrow; earnings today/tomorrow + optional FMP **BMO/AMC** timing; unusual volume vs avg volume; US **HIGH** economic events with forecast/previous/actual; single combined **high-impact news & SEC** list when items exist), **`markdown_content`** (same sections only), **`is_published`**. **`blog_posts`:** manual posts exposed via **`GET /api/blog`**, **`GET /api/blog/{slug}`**, and admin **`POST` / `PUT` / `DELETE /api/admin/blog`** (**`author_id`** → **`users.id`**, **`tags`** `ARRAY(String)`); Phase 7 Next.js **`/blog`** UI consumes the same APIs.) **`news_articles.published_at`:** FMP **`publishedDate`** parsed to UTC; naive timestamps = **US/Eastern**; upsert preserves first placeholder when FMP still omits wire time — see **`fetch_news`** / **`FMPService._to_datetime_fmp_news_published`**. **`securities.cik`:** populated from SEC [`company_tickers.json`](https://www.sec.gov/files/company_tickers.json) via `sync_cik_mappings` job / `POST /api/admin/sync-cik-mappings`, matching `common_stock_symbol` to SEC tickers; required for **`poll_edgar_rss`** to filter EDGAR Atom filings by issuer. **`sorter_results`:** Stocksorter output — one logical active match per (`security_id`, `sorter_id`) with history kept via `is_active`; jobs evaluate **`new_ipo`**, **behavioral** (`active_buying`, `active_selling`, `range_chop`, `abnormal_price`), and **event-driven** (`unusual_vol_news`, `unusual_vol_no_news`, `sec_filing_reaction`). **`active_buying`** / **`active_selling`** use a **hybrid gate** (intraday position in today’s range **or** signed **`z_score`** ~**±1σ** vs ~20-day returns) and **`volume_ratio`** ≥ **0.7**; metadata includes **`gate`**, **`intraday_pos`**, **`z_score`**, etc. **`abnormal_price`** uses **ex-div-adjusted** moves, **self-derived prior-day** 52w levels, and can expose **`our_52w_*`** / ex-div fields in **`metadata_json`**. After each run, **`range_chop`** is **mutually exclusive** with the other price-activity sorters (engine drops **`active_buying`**, **`active_selling`**, **`abnormal_price`** when a name is range-bound); **`abnormal_price`** is also dropped when directional sorters matched **unless** **`reasons`** include a **52w** break. **`price_history`:** each scheduled or admin **`fetch_prices`** run **upserts today’s row** with **`open` / `high` / `low` / `close` / `volume`** from the live quote (plus optional **`bid`** / **`ask`**) — behavioral sorters use **today’s** intraday OHLC for buying/selling / `range_chop`, and **prior-day** closes for return baselines / self-derived 52w (today’s row is excluded where noted in code); spread averages still use bid/ask when present. **`calculated_metrics`:** **`avg_bid_ask_spread_5d`**, **`change_pct_stddev_20d`**, plus populated RSI/SMA/spread fields from **`run_technical_metrics_batch`** after price updates. `sec_filing_classifications.classified_by` may include composite values such as `content_rule+llm_groq`, `8k_rule+content_escalation+llm_groq`, or `…+summary_llm` after post-rule summary backfill; `news_articles.classified_by` may end with `+enriched` after admin **Enrich News Summaries**. **`news_articles.matched_categories`** may include **`earnings_date_announcement`** when **`keyword_prefilter`** detects a wire item that only schedules an earnings release or call (no results yet); those rows are **`impact_level='low'`**, **`classified_by='keyword_only'`**, and typically **`impact_category` IS NULL** until a manual reclassify or LLM pass. etf_holdings: 5 scrapers-only — PFF, PGX, FPE, PGF, VRP. **Enhanced LLM summaries**: `ai_summary`, `trader_action`, price-impact fields, **`sec_filing_classifications.listing_status`**, **`key_dates`** (JSONB array), **`tender_details`** (JSONB object) — trader-scannable structured facts (listing / tender dates / offer terms) populated from **`_extract_deterministic_flags`** + SEC **`classify_sec_filing`** output; `article_content` (wire text up to ~8k chars; **`fetch_news`** leaves this **NULL**—**`classify_news`** fills it via **`article_fetcher`** on the first LLM pass for wire URLs) / `filing_content_cache`; **`filing_content_cache`** is built after resolving EDGAR **index** URLs to the primary document and stripping XBRL preamble (see `sec_filing_classifications.filing_url` column); public APIs expose `GET /api/sec-filings/{id}` (`filing_excerpt` plus the structured fields above) and `GET /api/news/{id}.classified_by`. **`securities.symbol`:** stores the canonical UI/API ticker **with original casing** (uniqueness is case-insensitive); admins may rename via `PUT /api/admin/securities/{symbol}` or remove a row via `DELETE /api/admin/securities/{symbol}`.)

All PostgreSQL 16 database models defined in `backend/models/`. Each table is documented with column name, SQL type, nullability, default value, constraints, and description.

**Conventions:**
- All primary keys are auto-incrementing integers unless noted otherwise.
- `DateTime(tz)` means `TIMESTAMP WITH TIME ZONE`.
- `FK → table.col` means a foreign key with `ON DELETE CASCADE`.
- Numeric types show `(precision, scale)`.

---

## Table of Contents

1. [users](#users) -- User accounts and subscription state
2. [securities](#securities) -- Preferred stocks and baby bonds
3. [prices](#prices) -- Latest market snapshot (1:1 with securities)
4. [price_history](#price_history) -- Daily historical OHLCV
5. [dividends](#dividends) -- Dividend payment records
6. [calculated_metrics](#calculated_metrics) -- Pre-computed yields and technicals (1:1 with securities)
7. [credit_ratings](#credit_ratings) -- S&P, Moody's, Fitch ratings
8. [floating_rate_params](#floating_rate_params) -- Floating rate benchmark parameters (1:1 with securities)
9. [rate_reset_schedule](#rate_reset_schedule) -- Date-tiered rate reset rules
10. [benchmark_rates](#benchmark_rates) -- SOFR, Treasury, PRIME rates
11. [portfolios](#portfolios) -- User-created portfolios
12. [portfolio_holdings](#portfolio_holdings) -- Individual positions within portfolios
13. [comments](#comments) -- User comments on security pages
14. [comment_votes](#comment_votes) -- Per-user upvote/downvote tracking
15. [news_articles](#news_articles) -- Fetched and classified news articles
16. [news_publisher_discoveries](#news_publisher_discoveries) -- Publisher domain audit trail
17. [sec_filing_classifications](#sec_filing_classifications) -- Classified SEC filings
18. [etf_holdings](#etf_holdings) -- Daily ETF constituent snapshots
19. [job_logs](#job_logs) -- Scheduler job execution log
20. [twitter_post_log](#twitter_post_log) -- Twitter/X auto-post audit (dedupe)
21. [discord_post_log](#discord_post_log) -- Discord high-impact alert webhook audit (dedupe)
22. [saved_screeners](#saved_screeners) -- User-saved screener configurations
23. [scheduler_overrides](#scheduler_overrides) -- Admin job schedule overrides
24. [sorter_results](#sorter_results) -- Stocksorter classifications (active + history)
25. [pre_market_reports](#pre_market_reports) -- Daily pre-market report (JSON + markdown)
26. [blog_posts](#blog_posts) -- Manual blog posts (API + Phase 7 `/blog` UI)

---

## Entity Relationship Overview

```
users ─────────┬── portfolios ── portfolio_holdings ──┐
               ├── comments ── comment_votes          │
               ├── blog_posts                         │
               └── saved_screeners                    │
                                                      │
securities ────┬── prices (1:1)                       │
               ├── price_history                      │
               ├── dividends                     ◄────┘
               ├── calculated_metrics (1:1)
               ├── credit_ratings
               ├── floating_rate_params (1:1)
               ├── rate_reset_schedule
               ├── etf_holdings
               ├── sorter_results
               └── comments

benchmark_rates          (standalone)
news_articles            (standalone)
news_publisher_discoveries (standalone)
sec_filing_classifications (standalone)
job_logs                 (standalone)
twitter_post_log         (standalone)
scheduler_overrides      (standalone)
pre_market_reports       (standalone)
```

---

## users

User accounts for authentication and subscription management.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| email | String(255) | no | | UNIQUE, INDEX | Login identifier |
| hashed_password | String(255) | no | | | bcrypt hash |
| display_name | String(100) | yes | | | User-chosen display name |
| is_admin | Boolean | no | `false` | | Admin role flag |
| subscription_tier | String(20) | no | `'free'` | | `free` or `pro` |
| stripe_customer_id | String(50) | yes | | | Stripe Customer ID (`cus_...`) |
| stripe_subscription_id | String(50) | yes | | | Stripe Subscription ID (`sub_...`) |
| subscription_valid_until | DateTime(tz) | yes | | | Subscription expiry (null = never set) |
| created_at | DateTime(tz) | no | `now()` | | Account creation time |
| last_login_at | DateTime(tz) | yes | | | Most recent login |
| notify_news_enabled | Boolean | no | `false` | | News alert opt-in |
| notify_news_impact_high | Boolean | no | `true` | | Receive high-impact news alerts |
| notify_news_impact_medium | Boolean | no | `false` | | Receive medium-impact news alerts |
| notify_news_categories | ARRAY(String) | yes | | | Optional allowlist of news `impact_category` keys (see `GET /api/auth/notification-categories`). **Null or empty** means all categories at the impact levels you enabled. Values must match classifier output on `news_articles.impact_category`. |
| notify_sec_enabled | Boolean | no | `false` | | SEC filing alert opt-in |
| notify_sec_impact_high | Boolean | no | `true` | | Receive high-impact filing alerts |
| notify_sec_impact_medium | Boolean | no | `false` | | Receive medium-impact filing alerts |
| notify_sec_categories | ARRAY(String) | yes | | | Optional allowlist of SEC `impact_category` keys (same endpoint as above). **Null or empty** means all categories at the enabled impact levels. Values match `sec_filing_classifications.impact_category`. |
| notify_price_enabled | Boolean | no | `false` | | Price alert opt-in |

**Property:** `effective_tier` -- if `subscription_tier != "pro"`, returns the stored tier; if Pro with `subscription_valid_until` still `NULL`, returns `"pro"` (brief window around checkout); if Pro with a date, returns `"free"` only after **period end + 3-day grace**, otherwise `"pro"`.

---

## securities

Preferred stocks and baby bonds. Central entity referenced by most other tables.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| symbol | String(20) | no | | UNIQUE, INDEX | Trading ticker as stored for the app (e.g. `PFF-A`, `NEEpV`). **Casing matters** for external quote/chart providers; admin rename/create enforces **case-insensitive** uniqueness in application logic. |
| company_name | Text | no | | | Issuer name |
| cik | String(20) | yes | | | SEC Central Index Key (numeric string, no leading-zero padding). Backfilled from SEC `company_tickers.json` by **`sync_cik_mappings`** / admin **`POST /api/admin/sync-cik-mappings`**, keyed off **`common_stock_symbol`**. Used by **`poll_edgar_rss`** to match EDGAR Atom entries to tracked issuers. |
| common_stock_symbol | String(10) | yes | | | Parent common stock ticker. When **NULL** (preferred-only issuer in our DB), background jobs and FMP use the preferred `symbol` for news and SEC filing lookups; see `backend/jobs/fmp_parent_symbols.py`. |
| cusip | String(9) | yes | | | CUSIP identifier |
| sedol | String(7) | yes | | | SEDOL identifier |
| figi | String(12) | yes | | | FIGI identifier |
| sector | String(50) | yes | | | Industry sector |
| sic_classification | String(100) | yes | | | SIC industry classification |
| gics_industry | String(100) | yes | | | GICS industry name |
| annual_amount | Numeric(10,4) | yes | | | Annual dividend amount ($) |
| par | Numeric(10,4) | yes | | | Par / liquidation value ($) |
| coupon | Numeric(8,4) | yes | | | Coupon rate (%) |
| is_tax_deductible | Boolean | yes | | | Qualified dividend indicator |
| seniority | String(50) | yes | | | Seniority in capital structure |
| ipo_date | Date | yes | | | Issue date |
| security_type | String(50) | yes | | | e.g. `Preferred Stock`, `Baby Bond` |
| fi_type | String(50) | yes | | | Fixed income sub-type |
| rate_type | String(20) | yes | | INDEX | `Fixed`, `Floating`, `Fixed-to-Float` |
| issue_size | BIGINT | yes | | | Total shares/units outstanding |
| market_cap | Numeric(18,2) | yes | | | Market capitalization ($) |
| exchange | String(10) | yes | | | Exchange code (NYSE, NASDAQ, etc.) |
| call_date | Date | yes | | | First callable date |
| maturity_date | Date | yes | | | Maturity date (null = perpetual) |
| is_suspended | Boolean | no | `false` | | Dividend suspension flag |
| is_active | Boolean | no | `true` | | Active trading status |
| notes | Text | yes | | | Admin notes |
| is_cumulative | Boolean | no | `false` | | Cumulative dividend feature |
| distribution_dates | String(200) | yes | | | Payment schedule (e.g. `1/15, 4/15, 7/15, 10/15`) |
| frequency | Integer | yes | | | Payments per year (4 = quarterly) |
| eps_report_date | Date | yes | | | Most recent earnings date (parent company) |
| eps | Numeric(10,4) | yes | | | Reported EPS |
| eps_estimated | Numeric(10,4) | yes | | | Analyst estimate EPS |
| eps_surprise | Numeric(10,4) | yes | | | Earnings surprise |
| eps_fiscal_period | String(20) | yes | | | e.g. `Q1 2026` |
| next_report_date | Date | yes | | | Next expected earnings date |
| next_eps_estimated | Numeric(10,4) | yes | | | Next period EPS estimate |
| next_fiscal_period | String(20) | yes | | | e.g. `Q2 2026` |
| created_at | DateTime(tz) | no | `now()` | | Row creation time |
| updated_at | DateTime(tz) | no | `now()` | | Last update time (auto-updated) |

---

## prices

Latest market snapshot. One row per security (1:1 relationship).

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | UNIQUE, INDEX, FK → securities.id | |
| last | Numeric(10,4) | yes | | | Last traded price |
| close | Numeric(10,4) | yes | | | Previous close |
| net_change | Numeric(10,4) | yes | | | Price change ($) |
| change_pct | Numeric(8,4) | yes | | | Price change (%) |
| volume | BIGINT | yes | | | Day volume |
| avg_volume_10d | Numeric(14,2) | yes | | | 10-day average volume |
| bid | Numeric(10,4) | yes | | | Best bid |
| ask | Numeric(10,4) | yes | | | Best ask |
| high_52w | Numeric(10,4) | yes | | | 52-week high |
| low_52w | Numeric(10,4) | yes | | | 52-week low |
| fetched_at | DateTime(tz) | no | `now()` | INDEX | Last fetch timestamp |

---

## price_history

Daily historical OHLCV data for charting and technical analysis.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | INDEX, FK → securities.id | |
| price_date | Date | no | | INDEX | Trading date |
| open | Numeric(10,4) | yes | | | Opening price |
| high | Numeric(10,4) | yes | | | Day high (intraday high from the quote at fetch time when populated by `fetch_prices`; backfills may differ) |
| low | Numeric(10,4) | yes | | | Day low (intraday low from the quote at fetch time when populated by `fetch_prices`) |
| close | Numeric(10,4) | yes | | | Closing / last price for that `price_date` (during the session, usually the latest **last** from the quote) |
| volume | BIGINT | yes | | | Day volume |
| vwap | Numeric(10,4) | yes | | | Volume-weighted average price |
| bid | Numeric(10,4) | yes | | | Bid snapshot from the same `fetch_prices` run as OHLCV (when the quote includes bid) |
| ask | Numeric(10,4) | yes | | | Ask snapshot from the same `fetch_prices` run as OHLCV (when the quote includes ask) |
| source | String(20) | yes | | | Data source (e.g. `fmp`, `yahoo`, `fmp_snapshot`) |
| fetched_at | DateTime(tz) | no | `now()` | | Fetch timestamp |

**Unique constraint:** `(security_id, price_date)`

---

## dividends

Individual dividend payment events.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | INDEX, FK → securities.id | |
| ex_date | Date | no | | | Ex-dividend date |
| declared_date | Date | yes | | | Declaration date |
| payment_date | Date | yes | | | Payment date |
| amount | Numeric(10,6) | yes | | | Dividend amount per share ($) |
| frequency | Integer | yes | | | Payment frequency at time of record |
| is_suspended | Boolean | no | `false` | | Suspension indicator |
| source | String(20) | yes | | | Data source |
| created_at | DateTime(tz) | no | `now()` | | Row creation time |

**Composite index:** `(security_id, ex_date)`

---

## calculated_metrics

Pre-computed yield, technical, and ETF-derived metrics. One row per security (1:1). Recalculated when prices or benchmark rates change.

| Column | Type | Null | Description |
|--------|------|------|-------------|
| id | Integer | no | PK |
| security_id | Integer | no | UNIQUE, INDEX, FK → securities.id |
| **Yield calculations** | | | |
| accumulated_dividend | Numeric(10,6) | yes | Accrued unpaid dividend from last ex-date toward the next period; period length is calendar ex-to-ex when the next ex is known, else frequency defaults (e.g. 90 quarterly, 30 monthly) — see FORMULAS.md §1 |
| last_stripped | Numeric(10,4) | yes | Price minus accumulated dividend ($) |
| par_stripped_pct | Numeric(8,4) | yes | Stripped price as % of par |
| cy | Numeric(8,4) | yes | Selected current yield (%) -- best of fixed/float/div |
| cy_fixed | Numeric(8,4) | yes | Fixed current yield: annual_amount / last_price (%) |
| cy_div | Numeric(8,4) | yes | Dividend-based current yield (%) |
| cy_float | Numeric(8,4) | yes | Floating rate current yield (%) |
| cy_stripped | Numeric(8,4) | yes | Current yield on stripped price (%) |
| current_annual_amount | Numeric(10,4) | yes | Effective annual distribution ($) |
| ytc_simple | Numeric(8,4) | yes | Yield to call -- simple method (%) |
| ytc_xirr | Numeric(8,4) | yes | Yield to call -- XIRR method (%) |
| ytc30 | Numeric(8,4) | yes | Yield to call with 30-year horizon (%) |
| dividends_until_call | Numeric(10,4) | yes | Total dividends from now until call date ($) |
| years_until_call | Numeric(8,4) | yes | Years remaining until first call date |
| ytm_simple | Numeric(8,4) | yes | Yield to maturity -- simple method (%) |
| ytm_xirr | Numeric(8,4) | yes | Yield to maturity -- XIRR method (%) |
| dividends_until_maturity | Numeric(10,4) | yes | Total dividends until maturity ($) |
| years_until_maturity | Numeric(8,4) | yes | Years remaining until maturity |
| yt30 | Numeric(8,4) | yes | Yield assuming 30-year perpetuity horizon (%) |
| dividends_until_30 | Numeric(10,4) | yes | Total dividends over 30-year horizon ($) |
| ytw | Numeric(8,4) | yes | Yield to worst -- min of YTC, YTM (%) |
| **Technical indicators** | | | |
| rsi_14 | Numeric(6,2) | yes | 14-day Relative Strength Index |
| hl_52w_pct | Numeric(8,4) | yes | Position within 52-week high/low range (%) |
| vwap_30 | Numeric(10,4) | yes | 30-day volume-weighted average price ($) |
| bid_ask_spread | Numeric(8,4) | yes | Bid-ask spread (%) |
| avg_bid_ask_spread_5d | Numeric(8,4) | yes | 5-trading-day average bid-ask spread (%) from `price_history` bid/ask when available |
| change_pct_stddev_20d | Numeric(8,4) | yes | Population stddev of daily `change_pct` over ~20 sessions (behavioral / abnormal-price helper) |
| **ETF / derived** | | | |
| etf_volume_pct | Numeric(8,4) | yes | ETF-attributed volume as % of total volume |
| years_since_ipo | Numeric(6,2) | yes | Years since IPO date |
| sma_20 | Numeric(10,4) | yes | 20-day simple moving average ($) |
| sma_200 | Numeric(10,4) | yes | 200-day simple moving average ($) |
| **Metadata** | | | |
| calculated_at | DateTime(tz) | no | Last calculation timestamp (default `now()`) |
| calculation_version | Integer | yes | Calculation algorithm version |

---

## credit_ratings

S&P, Moody's, and Fitch credit ratings per security.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | INDEX, FK → securities.id | |
| sp_rating | String(10) | yes | | | S&P rating (e.g. `BBB-`) |
| sp_outlook | String(20) | yes | | | S&P outlook (e.g. `Stable`) |
| sp_date | Date | yes | | | S&P rating date |
| moodys_rating | String(10) | yes | | | Moody's rating (e.g. `Baa3`) |
| moodys_outlook | String(20) | yes | | | Moody's outlook |
| moodys_date | Date | yes | | | Moody's rating date |
| fitch_rating | String(10) | yes | | | Fitch rating |
| fitch_outlook | String(20) | yes | | | Fitch outlook |
| fitch_date | Date | yes | | | Fitch rating date |
| updated_at | DateTime(tz) | no | `now()` | | Last update (auto-updated) |

---

## floating_rate_params

Floating rate benchmark parameters for fixed-to-float and floating securities. One row per security (1:1).

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | UNIQUE, INDEX, FK → securities.id | |
| benchmark_type | String(20) | yes | | | Benchmark name (e.g. `SOFR`, `SOFR3M`, `TY5Y`, `TY10Y`, `TB3M`) |
| benchmark_rate | Numeric(8,4) | yes | | | Current benchmark rate (%) |
| fixed_rate | Numeric(8,4) | yes | | | Spread added to benchmark (%) |
| arrc_value | Numeric(8,4) | yes | | | ARRC transition adjustment (%) |
| min_rate | Numeric(8,4) | yes | | | Floor rate (%) |
| max_rate | Numeric(8,4) | yes | | | Cap rate (%) |
| day_count_convention | String(20) | yes | | | e.g. `ACT/360`, `30/360` |
| is_pro_rata | Boolean | yes | | | Pro-rata day counting |

---

## rate_reset_schedule

Date-tiered benchmark/spread rules for special variable-rate issues.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | INDEX, FK → securities.id | |
| effective_from | Date | no | | | Tier start date |
| effective_to | Date | yes | | | Tier end date (null = ongoing) |
| benchmark_type | String(20) | yes | | | Benchmark for this period |
| spread_pct | Numeric(8,4) | no | | | Spread over benchmark (%) |

**Composite index:** `(security_id, effective_from)`

---

## benchmark_rates

Historical and current floating rate benchmark values. Updated daily by the FRED service. The current scheduled fetch populates `SOFR`, `SOFR3M`, `TY5Y`, `TY10Y`, and `TB3M`; other benchmark types may still exist in the table if inserted manually or retained from older data.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| benchmark_type | String(20) | no | | INDEX | `SOFR`, `SOFR3M`, `TY5Y`, `TY10Y`, `TB3M` (and legacy/manual values such as `PRIME` if present) |
| rate_date | Date | no | | | Observation date |
| rate_value | Numeric(8,4) | no | | | Rate value (%) |
| source | String(20) | yes | | | e.g. `fred` |
| created_at | DateTime(tz) | no | `now()` | | Row creation time |

**Unique constraint:** `(benchmark_type, rate_date)`

---

## portfolios

User-created portfolios. A user may have multiple portfolios.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| user_id | Integer | no | | INDEX, FK → users.id | |
| name | String(100) | no | | | Portfolio name |
| description | Text | yes | | | User description |
| created_at | DateTime(tz) | no | `now()` | | |
| updated_at | DateTime(tz) | no | `now()` | | Auto-updated |

---

## portfolio_holdings

Individual positions within a portfolio.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| portfolio_id | Integer | no | | INDEX, FK → portfolios.id | |
| security_id | Integer | no | | INDEX, FK → securities.id | |
| shares | Numeric(14,4) | no | | | Number of shares (supports fractional) |
| cost_basis_per_share | Numeric(10,4) | yes | | | Cost basis per share ($) |
| added_at | DateTime(tz) | no | `now()` | | When the holding was added |
| notes | Text | yes | | | User notes |

**Unique constraint:** `(portfolio_id, security_id)`

---

## comments

User comments on security detail pages. Supports threaded replies.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | FK → securities.id | |
| user_id | Integer | no | | INDEX, FK → users.id | |
| parent_comment_id | Integer | yes | | FK → comments.id | Reply-to (null = top-level) |
| body | Text | no | | CHECK: length <= 2000 | Comment text |
| upvotes | Integer | no | `0` | CHECK: >= 0 | Upvote count |
| downvotes | Integer | no | `0` | CHECK: >= 0 | Downvote count |
| created_at | DateTime(tz) | no | `now()` | | |
| updated_at | DateTime(tz) | no | `now()` | | Auto-updated |

**Composite indexes:** `(security_id, created_at)`, `(parent_comment_id, created_at)`

---

## comment_votes

Per-user upvote/downvote tracking. One vote per user per comment.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| comment_id | Integer | no | | FK → comments.id | |
| user_id | Integer | no | | INDEX, FK → users.id | |
| vote_value | SmallInteger | no | | CHECK: IN (-1, 1) | `1` = upvote, `-1` = downvote |
| created_at | DateTime(tz) | no | `now()` | | |

**Unique constraint:** `(comment_id, user_id)`

---

## news_articles

Fetched and classified news articles. Deduplicated by `source_url`.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| headline | Text | no | | | Article headline |
| summary | Text | yes | | | Article summary |
| source_name | String(200) | yes | | INDEX | Publisher name |
| source_url | Text | no | | UNIQUE | Original article URL (dedup key) |
| published_at | DateTime(tz) | no | | INDEX | Publication time from FMP (`publishedDate` / aliases), stored UTC. **Naive** API timestamps are interpreted as **US/Eastern** (not UTC). If FMP omits a wire time, ingest may set this to **`fetched_at`**; **`fetch_news`** upsert then **preserves** the first stored value while the API still yields only a fetch-time placeholder, and updates when a distinct wire time appears. |
| tagged_symbols | ARRAY(String) | yes | | | Tickers mentioned in the article |
| publisher_section | String(50) | yes | | INDEX | e.g. `seekingalpha`, `press_releases` |
| fetched_at | DateTime(tz) | no | `now()` | | When we fetched the article |
| impact_level | String(10) | yes | | INDEX | `high`, `medium`, `low`, or null |
| impact_category | String(100) | yes | | | LLM or admin: e.g. `dividend_suspension`, `credit_downgrade`, `earnings_coverage`, **`earnings_date_announcement`** (calendar / call scheduling only). Keyword-only low rows may have this **NULL** while **`matched_categories`** still tags the pre-filter reason. |
| impact_reason | Text | yes | | | LLM-generated explanation |
| affected_preferred_tickers | ARRAY(String) | yes | | | Specific preferred tickers affected |
| expected_price_move | String(50) | yes | | | e.g. `+3-5%`, `-5-10%`, `neutral` |
| keyword_score | Integer | yes | `0` | | Pre-filter keyword match score |
| matched_categories | ARRAY(String) | yes | | | Keyword pre-filter categories (e.g. `dividend_action`, `series_specific`, **`earnings_date_announcement`**, `noise_blocked`). Not the same as **`impact_category`** (LLM canonical slug on the article). |
| classified_at | DateTime(tz) | yes | | INDEX | When classification last ran |
| classified_by | String(50) | yes | | | e.g. `keyword_only`, `llm_groq`, `manual`; after admin **Enrich News Summaries**, may end with `+enriched` |
| article_content | Text | yes | | | Full fetched article text (press-release wire sources only). **`fetch_news`** does **not** set this column. On the first **`classify_news`** run for a wire URL, **`article_fetcher`** downloads and strips HTML, saves up to **~8000** cleaned characters here, and passes the same text to the LLM so late sections (e.g. redemption pricing) are grounded. May also be set by admin reclassification / backfill paths that re-run the classifier. |
| ai_summary | Text | yes | | | Enriched 2–3 sentence trader-specific action summary from LLM (populated for high/medium after enhanced classification) |
| trader_action | String(10) | yes | | | LLM-recommended trader signal: `sell`, `hold`, `watch`, or `buy` |
| common_price_impact | Text | yes | | | LLM one-liner on common stock price effect |
| preferred_price_impact | Text | yes | | | LLM one-liner on preferred/baby bond price effect |

---

## news_publisher_discoveries

Publisher domain audit trail. One row per unique publisher site seen in the FMP news feed.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| site | Text | no | | UNIQUE | Publisher domain |
| first_seen | DateTime(tz) | no | `now()` | | First appearance in feed |
| last_seen | DateTime(tz) | no | `now()` | INDEX | Most recent appearance |
| article_count | Integer | no | `0` | | Total articles observed |
| example_headline | Text | yes | | | Sample headline for review |
| is_classified | Boolean | no | `false` | INDEX | Whether publisher has been categorized |

---

## sec_filing_classifications

Classified SEC filings. **Canonical dedupe** is the SEC **`accession_number`** (`XXXXXXXXXX-XX-XXXXXX`) when parseable from the stored URL: the same physical filing ingested via FMP (`finalLink`, primary-document path) and via EDGAR Atom (`…-index.htm`) collapses to **one row** on upsert, avoiding duplicate LLM work and duplicate feed entries. `filing_url` remains **UNIQUE** (each ingestion path still stores its own URL string). Rows with unparseable URLs may have `accession_number` NULL and dedupe only on `filing_url`. **Inserts** from **`classify_sec_filings`** and **`poll_edgar_rss`** use PostgreSQL **`INSERT … ON CONFLICT`**: when `accession_number` is set, the conflict target is the partial unique index on `accession_number`, so the generated SQL includes **`WHERE accession_number IS NOT NULL`** on the conflict clause (SQLAlchemy **`pg_insert` + `on_conflict_do_update(..., index_where=...)`**). After deploying the accession migration, run **`python -m scripts.dedupe_sec_filings`** from **`backend/`** once to merge historical duplicates (supports **`--dry-run`**); see **`JOBS_AND_SERVICES.md`**.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| filing_url | Text | no | | UNIQUE, INDEX | SEC EDGAR URL for this row — from FMP this is usually the **primary document** (`finalLink`); from EDGAR Atom RSS this is typically the **filing index** page (`…-index.htm`). Classification always fetches text via `sec_filing_classifier._fetch_filing_text`, which **follows** index pages to the first primary `.htm` in the submission for rules and LLM input. |
| accession_number | String(25) | yes | | INDEX (partial UNIQUE where NOT NULL) | Canonical SEC accession derived from `filing_url` by `services.edgar_accession.extract_accession_number`; **partial unique** index enforces at most one row per accession when set. Upserts that key on this column must use the same **`WHERE accession_number IS NOT NULL`** predicate as the index (see section intro). |
| symbol | String(20) | no | | INDEX | Display / query ticker: parent **`securities.common_stock_symbol`** when the matched security row has one (RSS path aligns with FMP **`effective_fmp_symbol`**); otherwise the preferred or standalone ticker (e.g. `PRIF-PJ` when there is no linked common). |
| form_type | String(20) | yes | | | e.g. `8-K`, `10-K`, `424B5` |
| filing_date | String(10) | yes | | | ISO date string `YYYY-MM-DD` |
| impact_level | String(10) | yes | | INDEX | `high`, `medium`, `low`; used by the SEC Filings page global impact feed, the Home dashboard SEC filings panel, and issuer-specific filters |
| impact_category | String(100) | yes | | | e.g. `redemption_notice`, `new_issuance` |
| impact_reason | Text | yes | | | LLM-generated explanation |
| affected_preferred_tickers | ARRAY(String) | yes | | | Specific preferred tickers affected |
| expected_price_move | String(50) | yes | | | e.g. `+3-5%`, `neutral` |
| matched_8k_items | ARRAY(String) | yes | | | 8-K item numbers (e.g. `["3.03", "5.02"]`) |
| keyword_score | Integer | yes | `0` | | Pre-filter keyword match score |
| matched_categories | ARRAY(String) | yes | | | Keyword categories matched |
| classified_at | DateTime(tz) | no | `now()` | INDEX | Classification timestamp |
| classified_by | String(50) | yes | | | e.g. `8k_rule`, `content_rule`, `content_rule+llm_groq`, `…+summary_llm` — rule path plus optional LLM confirmation or post-rule summary suffix |
| filing_content_cache | Text | yes | | | Cleaned text from the first **50KB** Range-fetch of the **resolved** filing document (index URLs are transparently followed to the primary `.htm`), after **XBRL preamble stripping** using form-specific anchors (424B / S-3 / 20-F / 8-K / etc.); populated for high/medium; API returns first 2k chars as `filing_excerpt` on detail |
| ai_summary | Text | yes | | | Enriched 2–3 sentence trader-specific action summary from LLM |
| trader_action | String(10) | yes | | | LLM-recommended trader signal: `sell`, `hold`, `watch`, or `buy` |
| common_price_impact | Text | yes | | | LLM one-liner on common stock price effect |
| preferred_price_impact | Text | yes | | | LLM one-liner on preferred/baby bond price effect |
| listing_status | String(100) | yes | | | Compact listing token: e.g. `unlisted` (issuer disclaims exchange listing), `listed:NYSE:ABC-J`, `delisting_intent`, `listed` (listed but exchange/ticker not resolved), or free-text fallback — see `sec_filing_classifier._extract_deterministic_flags` |
| key_dates | JSONB | yes | | | Array of objects with `label`, `date`, and optional `time` — expiration, early tender, withdrawal deadline, redemption date, etc. |
| tender_details | JSONB | yes | | | Object with string values when present: e.g. `tender_price_per_share`, `early_tender_premium`, `pro_ration`, `min_condition`, `post_tender_listing` — only attached when filing text looks like a tender or exchange offer |

---

## etf_holdings

Daily snapshots of ETF constituent holdings. Unmatched holdings (not in our securities table) are stored with `security_id = NULL` and raw fields for display.

**Data sources — all 5 tracked ETFs use official-site scrapers only (no FMP):**
- **PFF** (iShares): ingested via `ishares_service` (`source = 'ishares'`). Hits BlackRock’s internal JSON endpoint for full CUSIP/ISIN; falls back to Playwright (headless Chromium) if the site returns HTTP 403.
- **PGX, PGF, VRP** (Invesco): Playwright-based scraper via `invesco_service` (`source = 'invesco'`).
- **FPE** (First Trust): Playwright-based scraper via `first_trust_service` (`source = 'first_trust'`).

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| etf_symbol | String(10) | no | | INDEX | ETF ticker (e.g. `PFF`, `PGX`) |
| security_id | Integer | yes | | INDEX, FK → securities.id | Matched security (null if unmatched) |
| snapshot_date | Date | no | | | Holdings date |
| shares | BIGINT | yes | | | Shares held |
| weight_pct | Numeric(8,4) | yes | | | Portfolio weight (%) |
| market_value | Numeric(18,2) | yes | | | Market value ($) |
| delta_10d | Numeric(14,2) | yes | | | 10-day share count change |
| source | String(20) | yes | | | Data source (e.g. `ishares`, `invesco`) |
| raw_ticker | String(20) | yes | | | Raw ticker for unmatched holdings |
| raw_name | String(200) | yes | | | Raw name for unmatched holdings |
| raw_cusip | String(20) | yes | | | Raw CUSIP for unmatched holdings |

**Composite indexes:** `(etf_symbol, snapshot_date)`, `(security_id, snapshot_date)`

---

## job_logs

Scheduler job execution log. 30-day rolling window maintained by a daily purge job.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| job_name | String(100) | no | | INDEX | Job identifier |
| trigger | String(20) | no | | | `scheduled` or `manual` |
| status | String(20) | no | | INDEX | `ok`, `error`, or `skipped` |
| summary | JSONB | no | `{}` | | Job-specific result data |
| timestamp | DateTime(tz) | no | `now()` | INDEX | Execution start time |
| duration_ms | Integer | yes | | | Execution duration (ms) |
| error_message | Text | yes | | | Error details (when status = `error`) |

---

## twitter_post_log

Audit trail for **`post_twitter_alerts`**. One row per logical event (**news** or **sec** filing). **Unique** on **`(event_type, event_id)`** so the job never posts duplicate tweets for the same article or filing.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| event_type | String(10) | no | | | `news` or `sec` |
| event_id | String(50) | no | | | e.g. `news_42`, `sec_7` (matches job’s string) |
| tweet_id | String(30) | yes | | | X/Twitter tweet id when **`status='sent'`** |
| tweet_text | Text | no | | | Full posted text (≤280 chars at post time) |
| status | String(10) | no | | | `sent` or `failed` |
| error_message | Text | yes | | | Provider / exception message when **`failed`** |
| created_at | DateTime(tz) | no | `now()` | | Row creation time |

**Unique constraint:** `(event_type, event_id)` as **`uq_twitter_post_log_event`**

---

## discord_post_log

Audit trail for **`post_discord_alerts`** and in-process **`schedule_discord_dispatch`**. One row per logical event (**news** or **sec** filing). **Unique** on **`(event_type, event_id)`** so Discord never double-posts the same article or filing. Unlike **`twitter_post_log`**, there is no tweet id or body column — embed payload is built at send time from the live ORM row.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| event_type | String(10) | no | | | `news` or `sec` |
| event_id | String(50) | no | | | e.g. `news_42`, `sec_7` |
| status | String(10) | no | | | `sent` or `failed` |
| error_message | Text | yes | | | Discord / exception message when **`failed`** |
| created_at | DateTime(tz) | no | `now()` | | Row creation time |

**Unique constraint:** `(event_type, event_id)` as **`uq_discord_post_log_event`**

---

## saved_screeners

User-saved screener configurations (filters, columns, sort order).

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| user_id | Integer | no | | INDEX, FK → users.id | |
| name | String(100) | no | | | Screener name |
| filter_config | JSONB | no | | | AG Grid filter model |
| column_config | JSONB | yes | | | Column visibility/order state |
| sort_config | JSONB | yes | | | Sort model state |
| created_at | DateTime(tz) | no | `now()` | | |
| updated_at | DateTime(tz) | no | `now()` | | Auto-updated |

---

## scheduler_overrides

Admin-driven scheduler overrides. Persisted so custom cron schedules and pause states survive server restarts.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| job_id | String(100) | no | | **PK** | Scheduler job identifier |
| cron_expression | String(200) | yes | | | Custom cron (null = use default) |
| is_paused | Boolean | no | `false` | | Whether the job is paused |
| updated_at | DateTime(tz) | no | `now()` | | Last override change |

**Note:** This table uses `job_id` as a natural primary key (not auto-increment integer).

---

## sorter_results

Stocksorter engine output: which securities currently match each registered sorter, plus historical rows when a match is superseded. **`security_id`** references `securities.id` in application logic (no ORM relationship). Upserts **deactivate** prior active rows for the same (`security_id`, `sorter_id`) before inserting a new active row.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| security_id | Integer | no | | INDEX | FK target: `securities.id` |
| sorter_id | String(50) | no | | INDEX | e.g. `new_ipo`, `active_buying`, `unusual_vol_news` |
| sorter_family | String(50) | no | | INDEX | `lifecycle`, `behavioral`, `event_driven`, `relative_value`, `preferred_specific` |
| confidence | String(10) | no | `medium` | INDEX | `high`, `medium`, `low` |
| metadata_json | JSONB | yes | | | Sorter-specific fields (e.g. IPO: `days_since_ipo`, `par`, …; **buying/selling:** `gate`, `intraday_pos`, `day_high` / `day_low`, `change_pct`, **`z_score`**, **`volume_ratio`**, `signals`, spread/SMA fields; **`range_chop`:** `high_3d`, `low_3d`, `range_pct_3d`, `volume_ratio`, …; **`abnormal_price`:** `reasons` (`statistical_outlier`, `52w_high_break`, `52w_low_break`), `z_score`, `change_pct`, `last`, **`our_52w_high` / `our_52w_low`**, `history_days`, optional `fmp_high_52w` / `fmp_low_52w`, and when ex-div applies: `ex_div_adjusted`, `ex_date`, `div_amount`, `div_yield_pct`, `adjusted_change_pct`) |
| detected_at | DateTime(tz) | no | `now()` | INDEX | When this row was computed |
| expires_at | DateTime(tz) | yes | | INDEX | Optional stale time; API excludes expired actives |
| is_active | Boolean | no | `true` | INDEX | `false` = superseded history |

**Indexes:** See model `__table_args__` in `backend/models/sorter_result.py` — includes composite indexes for family/active/confidence and query patterns used by `GET /api/stocksorters`.

---

## pre_market_reports

One row per **report calendar date** (trading-day snapshot in Eastern time). Written by **`generate_pre_market_report`** (`ON CONFLICT (report_date) DO UPDATE`). Consumed by public **`GET /api/reports`**, **`/api/reports/latest`**, **`/api/reports/{slug}`**, and the unified **`GET /api/blog`** / **`GET /api/blog/{slug}`** (see **`docs/API_REFERENCE.md`**); optional Discord report embed, optional X **`post_morning_report_tweet`** (link uses **`APP_URL`**), and Phase 7 **`/blog`** UI.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| report_date | Date | no | | UNIQUE (`uq_pre_market_reports_date`), INDEX | Calendar date of the report (ET “today” when the job runs) |
| slug | Text | no | | UNIQUE (`uq_pre_market_reports_slug`), INDEX | URL slug — conventionally the ISO **`report_date`** string |
| report_data | JSONB | yes | | | Structured payload (ex-div today/tomorrow; earnings today/tomorrow + timing; unusual volume; US high-impact econ; combined high-impact news & SEC when non-empty) |
| markdown_content | Text | yes | | | Rendered markdown mirroring the same sections as **`report_data`** |
| is_published | Boolean | no | `false` | INDEX | Job sets **`true`** on successful upsert |
| created_at | DateTime(tz) | no | `now()` | INDEX | Insert time |

---

## blog_posts

Manually authored content merged into **`GET /api/blog`** with system-generated **`pre_market_reports`**. Admin CRUD: **`POST` / `PUT` / `DELETE /api/admin/blog`** (`backend/routers/reports.py`). Phase 7 Next.js **`/blog`** routes consume the same public APIs.

| Column | Type | Null | Default | Constraints | Description |
|--------|------|------|---------|-------------|-------------|
| id | Integer | no | auto | PK | |
| title | Text | no | | | Post title |
| slug | Text | no | | UNIQUE (`uq_blog_posts_slug`), INDEX | URL slug |
| content | Text | yes | | | Markdown body |
| excerpt | Text | yes | | | Listing teaser |
| author_id | Integer | yes | | INDEX, FK → users.id ON DELETE SET NULL | Optional author |
| is_published | Boolean | no | `false` | INDEX | |
| published_at | DateTime(tz) | yes | | INDEX | |
| created_at | DateTime(tz) | no | `now()` | | |
| updated_at | DateTime(tz) | no | `now()` | | Auto-updated |
| meta_description | String(300) | yes | | | SEO meta description |
| tags | ARRAY(String) | yes | | | Free-form tags |
