# Data Dictionary

> **Purpose of this file**: Complete reference for every column in the database. Any agent
> implementing models, migrations, the CSV importer, or API serializers should use this as
> the single source of truth for column names, types, constraints, and meaning.
>
> Related docs: ARCHITECTURE.md (system overview), FORMULAS.md (how calculated fields are derived)

---

## Table of Contents

1. [securities](#1-securities)
2. [floating_rate_params](#2-floating_rate_params)
3. [prices](#3-prices)
4. [dividends](#4-dividends)
5. [benchmark_rates](#5-benchmark_rates)
5a. [rate_reset_schedule](#5a-rate_reset_schedule)
6. [credit_ratings](#6-credit_ratings)
7. [etf_holdings](#7-etf_holdings)
8. [calculated_metrics](#8-calculated_metrics)
9. [users](#9-users)
10. [portfolios](#10-portfolios)
11. [portfolio_holdings](#11-portfolio_holdings)
12. [news_articles](#12-news_articles)
12b. [news_publisher_discoveries](#12b-news_publisher_discoveries)
13. [saved_screeners](#13-saved_screeners)
14. [comments](#14-comments)
15. [comment_votes](#15-comment_votes)

---

## CSV Column Name Mapping

The source CSV (`Screener_fullDB_filled_with_data_24.02.2026.csv`) uses human-friendly column names.
The database uses `snake_case`. This mapping table is the authoritative translation used by the
importer (`backend/scripts/import_csv.py`).

| CSV Column | DB Table | DB Column |
|------------|----------|-----------|
| Symbol | securities | symbol |
| Company Name | securities | company_name |
| CIK | securities | cik |
| Common Stock | securities | common_stock_symbol |
| CUSIP | securities | cusip |
| SEDOL | securities | sedol |
| FIGI | securities | figi |
| Sector | securities | sector |
| SIC Classification | securities | sic_classification |
| GICS Industry | securities | gics_industry |
| Annual Amount | securities | annual_amount |
| Par | securities | par |
| Coupon | securities | coupon |
| Is Tax Deductable | securities | is_tax_deductible |
| Seniority | securities | seniority |
| IPO | securities | ipo_date |
| Years Since IPO | calculated_metrics | years_since_ipo |
| Security Type | securities | security_type |
| FI Type | securities | fi_type |
| Rate Type | securities | rate_type |
| Issue | securities | issue_size |
| Market Cap | securities | market_cap |
| Exchange | securities | exchange |
| Suspended | securities | is_suspended |
| Cumulative | securities | is_cumulative |
| Distribution Dates | securities | distribution_dates |
| Frequency | securities | frequency |
| Benchmark | floating_rate_params | benchmark_type |
| Benchmark Rate | floating_rate_params | benchmark_rate |
| Fixed Rate | floating_rate_params | fixed_rate |
| Fixed Rate | floating_rate_params | fixed_rate |
| Min Rate | floating_rate_params | min_rate |
| Max Rate | floating_rate_params | max_rate |
| ARRC | floating_rate_params | arrc_value |
| Pro Rata | floating_rate_params | is_pro_rata |
| Last | prices | last |
| Net | prices | net_change |
| Change | prices | change_pct |
| Volume | prices | volume |
| Close | prices | close |
| Avg Vol | prices | avg_volume_10d |
| Ex-Dividend | dividends | ex_date |
| Days to Ex-Dividend | dividends | days_to_ex_dividend |
| Dividend | dividends | amount |
| Ex-Dividend declared date | dividends | declared_date |
| Furthest declared Ex-Dividend | dividends | furthest_declared_date |
| Accumulated Dividend | calculated_metrics | accumulated_dividend |
| Last Stripped | calculated_metrics | last_stripped |
| Par Stripped % | calculated_metrics | par_stripped_pct |
| CY | calculated_metrics | cy |
| CY DIV | calculated_metrics | cy_div |
| CY Stripped | calculated_metrics | cy_stripped |
| YTC Simple | calculated_metrics | ytc_simple |
| YTC | calculated_metrics | ytc_xirr |
| YTC30 | calculated_metrics | ytc30 |
| Dividend Until Call | calculated_metrics | dividends_until_call |
| Call Date | securities | call_date |
| Years Until Call | calculated_metrics | years_until_call |
| YTM Simple | calculated_metrics | ytm_simple |
| YTM | calculated_metrics | ytm_xirr |
| Dividend Until Maturity | calculated_metrics | dividends_until_maturity |
| Maturity Date | securities | maturity_date |
| Years Until Maturity | calculated_metrics | years_until_maturity |
| YT30 | calculated_metrics | yt30 |
| Dividend Until 30 Days | calculated_metrics | dividends_until_30 |
| YTW | calculated_metrics | ytw |
| Current Annual Amount | calculated_metrics | current_annual_amount |
| RSI | calculated_metrics | rsi_14 |
| 52W HL | calculated_metrics | hl_52w_pct |
| VWAP 30 | calculated_metrics | vwap_30 |
| Spread | calculated_metrics | bid_ask_spread |
| S&P | credit_ratings | sp_rating |
| Moody's | credit_ratings | moodys_rating |
| Fitch | credit_ratings | fitch_rating |
| S&P Dated | credit_ratings | sp_date |
| S&P Outlook | credit_ratings | sp_outlook |
| Moody's Dated | credit_ratings | moodys_date |
| Moody's Outlook | credit_ratings | moodys_outlook |
| Fitch Dated | credit_ratings | fitch_date |
| Fitch Outlook | credit_ratings | fitch_outlook |
| EPS Report Date | securities | eps_report_date |
| EPS | securities | eps |
| EPS Estimated | securities | eps_estimated |
| EPS Surprise | securities | eps_surprise |
| EPS Fiscal Period | securities | eps_fiscal_period |
| Next Report Date | securities | next_report_date |
| Next Estimatee | securities | next_eps_estimated |
| Next Fiscal Period | securities | next_fiscal_period |
| PFF–PFLD (14 columns) | etf_holdings | shares (per ETF per symbol per date) |
| PFF %–PFLD % (14 columns) | etf_holdings | weight_pct |
| PFF MV–PFLD MV (14 columns) | etf_holdings | market_value |
| PFF Delta–PFLD Delta (14 columns) | etf_holdings | delta_10d (future — requires ≥2 snapshots) |
| ETF % volume | calculated_metrics | etf_volume_pct |

---

## 1. securities

Core static data about each preferred stock or baby bond. Rarely changes (call dates get removed
when called, otherwise stays stable). One row per traded symbol.

**Primary key**: `id` (integer, auto-increment)
**Unique constraint**: `symbol`

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `id` | INTEGER | NO | — | Auto-increment primary key |
| `symbol` | VARCHAR(20) | NO | Symbol | Exchange ticker (e.g., `ABRpD`, `ACGLN`). Preferred stocks use lowercase `p` as series separator (ABRpD = ABR Series D). Baby bonds use all caps (ACGLN). |
| `company_name` | TEXT | NO | Company Name | Full legal name of the preferred issue as listed on the exchange (e.g., `"Arbor Realty Trust, Inc. 6.375% Series D Cumulative Redeemable Preferred Stock, Liquidation Preference $25.00 per Share"`) |
| `cik` | VARCHAR(20) | YES | CIK | SEC Central Index Key for the issuing parent company. Used to fetch EDGAR filings. |
| `common_stock_symbol` | VARCHAR(10) | YES | Common Stock | Ticker of the parent company's common stock (e.g., `ABR` for all ABR preferred series). |
| `cusip` | VARCHAR(9) | YES | CUSIP | 9-character CUSIP identifier. Standard US securities identifier. |
| `sedol` | VARCHAR(7) | YES | SEDOL | 7-character SEDOL identifier. Used mainly for international cross-referencing. |
| `figi` | VARCHAR(12) | YES | FIGI | Financial Instrument Global Identifier (12 characters). Bloomberg-issued. |
| `sector` | VARCHAR(50) | YES | Sector | Broad business sector of the parent company. Common values: `MORTGAGE`, `BANKING`, `UTILITIES`, `INSURANCE`, `REAL ESTATE`. |
| `sic_classification` | VARCHAR(100) | YES | SIC Classification | Industry description from the SIC (Standard Industrial Classification) system (e.g., `"Real Estate"`). |
| `gics_industry` | VARCHAR(100) | YES | GICS Industry | GICS industry sub-classification (e.g., `"REIT - Mortgage"`, `"Banks - Regional"`). More granular than sector. |
| `annual_amount` | DECIMAL(10,4) | YES | Annual Amount | Total annual dividend in dollars at the fixed (stated) coupon rate. Formula: `Par × Coupon / 100`. For ABRpD: `25 × 6.375 / 100 = 1.5938`. This is the *stated* amount — for floaters it may differ from what is actually being paid. |
| `par` | DECIMAL(10,4) | YES | Par | Liquidation preference per share in dollars. Almost always `25.00` for NYSE/NASDAQ listed preferreds and baby bonds. Occasionally `10.00` or `50.00`. |
| `coupon` | DECIMAL(8,4) | YES | Coupon | Stated coupon rate as a percentage (e.g., `6.375` means 6.375%). For fixed-to-floating: the fixed-period coupon. For pure floaters: the spread above the benchmark. |
| `is_tax_deductible` | BOOLEAN | YES | Is Tax Deductable | `true` if dividends are treated as interest (deductible by the issuer). Common for baby bonds and certain ETDs. `false` for traditional preferreds. Note: column name in CSV has a typo ("Deductable"); use correct spelling in DB. |
| `seniority` | VARCHAR(50) | YES | Seniority | Position in the capital structure on liquidation. Values: `"Senior"`, `"Senior Subordinated"`, `"Subordinated"`, `"Junior Subordinated"`. |
| `ipo_date` | DATE | YES | IPO | Date the security first traded on the exchange. Stored as a date (strip time component from CSV). |
| ~~`years_since_ipo`~~ | — | — | — | **Moved to `calculated_metrics` table.** Computed daily as `(today - ipo_date) / 365.25`. See `calculated_metrics.years_since_ipo`. |
| `security_type` | VARCHAR(50) | YES | Security Type | Broad security classification. Values: `"Traditional Preferred Stock, PFD"`, `"Exchange-Traded Debt, ETD"`, `"Baby Bond"`. |
| `fi_type` | VARCHAR(50) | YES | FI Type | Legacy fixed-income sub-type. Values: `"Fixed"`, `"Fixed-to-Float"`, `"Floating"`. Kept for compatibility; phase-aware calculations now prefer `rate_type` when present. |
| `rate_type` | VARCHAR(20) | YES | — | Canonical rate classification imported from `Sentian/rate_type.csv`. Allowed values: `"Fix"`, `"Float"`, `"Fix-Float"`, `"Fix-Reset"`, `"Special"`. Preferred for downstream filtering/classification because CSV source data may not normalize `fi_type`. |
| `issue_size` | BIGINT | YES | Issue | Total number of shares/units outstanding for this preferred issue. |
| `market_cap` | DECIMAL(18,2) | YES | Market Cap | Market capitalization = `last_price × issue_size`. Recalculated when price updates. |
| `exchange` | VARCHAR(10) | YES | Exchange | Exchange MIC code where the security trades. Values: `"XNYS"` (NYSE), `"XNAS"` (NASDAQ). |
| `call_date` | DATE | YES | Call Date | First date on which the issuer may redeem (call) the security at par. `NULL` if not callable. Used by YTC Simple/XIRR. YTC30 uses a fixed 30-day assumed redemption horizon. |
| `maturity_date` | DATE | YES | Maturity Date | Date when the security legally matures and must be redeemed at par. `NULL` for perpetual preferred stocks (no legal maturity). Always populated for baby bonds. |
| `is_suspended` | BOOLEAN | NO | Suspended | `true` if the issuer has suspended dividend payments. Affects yield calculations (treat as zero income). Default `false`. |
| `is_cumulative` | BOOLEAN | NO | Cumulative | `true` if missed dividends accumulate and must be paid before common stock dividends can resume. Traditional preferreds are often cumulative; baby bonds always are (as debt obligations). |
| `distribution_dates` | VARCHAR(200) | YES | Distribution Dates | Human-readable description of dividend payment months and days (e.g., `"1/30, 4/30, 7/30 & 10/30"` for quarterly on Jan/Apr/Jul/Oct 30th). Used to determine next payment date. |
| `frequency` | INTEGER | YES | Frequency | Number of dividend payments per year. Values: `12` (monthly), `4` (quarterly), `2` (semi-annual), `1` (annual). Used in all yield and accrual calculations. |
| `eps_report_date` | DATE | YES | EPS Report Date | Date of the most recent parent company earnings report. |
| `eps` | DECIMAL(10,4) | YES | EPS | Actual EPS from the most recent earnings report. |
| `eps_estimated` | DECIMAL(10,4) | YES | EPS Estimated | Analyst consensus EPS estimate for the reported period. |
| `eps_surprise` | DECIMAL(10,4) | YES | EPS Surprise | Difference between actual and estimated EPS (`EPS - EPS Estimated`). |
| `eps_fiscal_period` | VARCHAR(20) | YES | EPS Fiscal Period | Fiscal quarter/year label for the reported earnings (e.g., `"Q3 2024"`). |
| `next_report_date` | DATE | YES | Next Report Date | Expected date of the next parent company earnings announcement. |
| `next_eps_estimated` | DECIMAL(10,4) | YES | Next Estimatee | Analyst consensus EPS estimate for the upcoming earnings period. |
| `next_fiscal_period` | VARCHAR(20) | YES | Next Fiscal Period | Fiscal quarter/year label for the upcoming earnings (e.g., `"Q4 2024"`). |
| `created_at` | TIMESTAMPTZ | NO | — | Row creation timestamp (set on insert). |
| `updated_at` | TIMESTAMPTZ | NO | — | Row last-update timestamp (updated by trigger or ORM). |

---

## 2. floating_rate_params

Parameters that define variable or reset coupon behavior.
Most often populated for symbols where `securities.rate_type IN ('Float', 'Fix-Float', 'Fix-Reset')`.

**Primary key**: `id`
**Foreign key**: `security_id → securities.id` (one-to-one)

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `id` | INTEGER | NO | — | Auto-increment primary key |
| `security_id` | INTEGER | NO | — | Foreign key to `securities.id` |
| `benchmark_type` | VARCHAR(20) | YES | Benchmark | The floating rate benchmark. Values: `"SOFR3M"` (90-day avg SOFR, `SOFR90DAYAVG` on FRED), `"SOFR"` (overnight SOFR), `"TY5Y"` (5-year Treasury, `DGS5` on FRED), `"TY10Y"` (10-year Treasury, `DGS10` on FRED), `"TB3M"` (3-month T-bill, `DTB3` on FRED), `"LIBOR3M"` (legacy). |
| `benchmark_rate` | DECIMAL(8,4) | YES | Benchmark Rate | Most recently fetched value of the benchmark rate (%). Populated from `benchmark_rates` table. Shown in screener for reference. |
| `fixed_rate` | DECIMAL(8,4) | YES | Fixed Rate | The spread (%) added to the benchmark rate after the security converts to floating. This is the key input for floating-rate yield calculations: `Effective Rate = Benchmark + Fixed Rate + ARRC`. Matches the "Fixed Rate" column in Sentian CSV exports. For `Fix-Float`: the spread used post-call date. For `Fix-Reset`: the spread added to benchmark at each reset (post-call reset rate = `TY5Y + fixed_rate`). |
| `arrc_value` | DECIMAL(8,4) | YES | ARRC | ARRC adjustment spread (%). Added to SOFR benchmarks as part of the LIBOR transition. Typically small (e.g., `0.26161` for 3-month SOFR). `0` if not applicable. |
| `min_rate` | DECIMAL(8,4) | YES | Min Rate | Floor coupon rate (%). The effective rate will never fall below this. `NULL` if no floor. |
| `max_rate` | DECIMAL(8,4) | YES | Max Rate | Cap coupon rate (%). The effective rate will never exceed this. `NULL` if no cap. |
| `day_count_convention` | VARCHAR(20) | YES | — | Day count convention for dividend calculation. Values: `"actual/360"` for most SOFR-linked pro rata floaters, `NULL` for standard 30/360. Determines how per-period dividends are calculated for pro rata floaters. |
| `is_pro_rata` | BOOLEAN | YES | Pro Rata | `true` if dividends are calculated using actual/360 day count convention (SOFR-linked). `false` (or NULL) for standard 30/360. Affects accumulated dividend calculation. |

---

## 3. prices

Latest market data for each security. Updated by the FMP API price-fetch job. One row per
security (most recent snapshot). Historical prices are not retained in this table.

**Primary key**: `id`
**Foreign key**: `security_id → securities.id` (one-to-one)
**Index**: `security_id`, `fetched_at`

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `id` | INTEGER | NO | — | Auto-increment primary key |
| `security_id` | INTEGER | NO | — | Foreign key to `securities.id` |
| `last` | DECIMAL(10,4) | YES | Last | Most recent trade price (intraday). This is the price used in ALL yield calculations. |
| `close` | DECIMAL(10,4) | YES | Close | Previous session's closing price. |
| `net_change` | DECIMAL(10,4) | YES | Net | Dollar change from previous close (`last - close`). |
| `change_pct` | DECIMAL(8,4) | YES | Change | Percentage change from previous close (`net_change / close × 100`). |
| `volume` | BIGINT | YES | Volume | Number of shares traded in the current/most recent session. |
| `avg_volume_10d` | DECIMAL(14,2) | YES | Avg Vol | Average daily volume over the trailing 10 trading days. Used for "unusual volume" detection. |
| `bid` | DECIMAL(10,4) | YES | — | Current best bid price. Used for spread calculation (`ask - bid`). |
| `ask` | DECIMAL(10,4) | YES | — | Current best ask price. |
| `high_52w` | DECIMAL(10,4) | YES | — | Highest traded price in the past 52 weeks. |
| `low_52w` | DECIMAL(10,4) | YES | — | Lowest traded price in the past 52 weeks. |
| `fetched_at` | TIMESTAMPTZ | NO | — | Timestamp when this price data was retrieved from FMP API. |

---

## 4. dividends

Dividend event records. Each row is one ex-dividend event for one security.
Multiple rows per security (historical + future declared events).

**Primary key**: `id`
**Foreign key**: `security_id → securities.id`
**Index**: `security_id, ex_date DESC`

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `id` | INTEGER | NO | — | Auto-increment primary key |
| `security_id` | INTEGER | NO | — | Foreign key to `securities.id` |
| `ex_date` | DATE | NO | Ex-Dividend | The ex-dividend date. An investor must own shares before this date to receive the dividend. |
| `declared_date` | DATE | YES | Ex-Dividend declared date | Date when the board of directors officially declared the dividend. |
| `payment_date` | DATE | YES | — | Date when cash is actually paid to shareholders. Typically 2–4 weeks after ex-date. Used for accumulated dividend calculation. |
| `amount` | DECIMAL(10,6) | YES | Dividend | Per-share dividend amount in dollars for this period. For quarterly: `annual_amount / 4`. |
| `frequency` | INTEGER | YES | Frequency | Dividend frequency at the time of declaration (usually matches `securities.frequency` but can differ during rate changes). |
| `is_suspended` | BOOLEAN | NO | — | `true` if this event records a dividend suspension (amount = 0). |
| `source` | VARCHAR(20) | YES | — | Data source: `"fmp"`, `"manual"`, or `"csv_import"`. |
| `created_at` | TIMESTAMPTZ | NO | — | Row creation timestamp. |

**Helper columns derived in queries (not stored)**:

| Derived | Description |
|---------|-------------|
| `days_to_ex_dividend` | `ex_date - CURRENT_DATE` for the next upcoming ex-date |
| `furthest_declared_date` | Maximum `ex_date` among all declared (not yet paid) events for a security |

---

## 5. benchmark_rates

Historical and current values of floating rate benchmarks. Updated daily by the FRED service.
One row per benchmark per date.

**Primary key**: `id`
**Unique constraint**: `(benchmark_type, rate_date)`
**Index**: `benchmark_type, rate_date DESC`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `benchmark_type` | VARCHAR(20) | NO | Benchmark identifier. Values: `"SOFR3M"`, `"SOFR"`, `"TY5Y"`, `"TY10Y"`, `"TB3M"`, `"PRIME"`. Must match values used in `floating_rate_params.benchmark_type`. Fetched daily from FRED: SOFR (`SOFR`), SOFR3M (`SOFR90DAYAVG`), TY5Y (`DGS5`), TY10Y (`DGS10`), TB3M (`DTB3`). |
| `rate_date` | DATE | NO | The date this rate value was in effect. |
| `rate_value` | DECIMAL(8,4) | NO | The benchmark rate as a percentage (e.g., `4.3168` means 4.3168%). Fetched from FRED API. |
| `source` | VARCHAR(20) | YES | Data source: `"fred"` or `"manual"`. |
| `created_at` | TIMESTAMPTZ | NO | Row creation timestamp. |

**Querying the current rate**: Always fetch the row with the maximum `rate_date` for the given `benchmark_type`:

```sql
SELECT rate_value FROM benchmark_rates
WHERE benchmark_type = 'SOFR3M'
ORDER BY rate_date DESC LIMIT 1;
```

---

## 5a. rate_reset_schedule

Date-tiered benchmark/spread schedule for securities whose post-call rate changes over
multiple eras (e.g., AQNB-like special terms).

**Primary key**: `id`  
**Foreign key**: `security_id -> securities.id` (one-to-many)  
**Index**: `security_id, effective_from`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `security_id` | INTEGER | NO | Foreign key to `securities.id` |
| `effective_from` | DATE | NO | Start date (inclusive) when this benchmark/spread tier becomes active |
| `effective_to` | DATE | YES | End date (inclusive). `NULL` means open-ended |
| `benchmark_type` | VARCHAR(20) | YES | Benchmark used by this tier (e.g., `SOFR3M`) |
| `spread_pct` | DECIMAL(8,4) | NO | Spread (%) applied for this tier |

**Usage notes**:
- Used only when schedule rows exist for a symbol; otherwise calculations fall back to
  `floating_rate_params`.
- Enables special symbols where spread changes at multiple future reset dates.
- AQNB seed example is provided by `backend/scripts/seed_rate_reset_schedule.py`.

---

## 6. credit_ratings

Credit ratings from the three major agencies. One row per security (latest known rating per agency).

**Primary key**: `id`
**Foreign key**: `security_id → securities.id` (one-to-one, but may need one-to-many for history)
**Index**: `security_id`

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `id` | INTEGER | NO | — | Auto-increment primary key |
| `security_id` | INTEGER | NO | — | Foreign key to `securities.id` |
| `sp_rating` | VARCHAR(10) | YES | S&P | S&P Global rating (e.g., `"BB+"`, `"BBB-"`, `"NR"`). `NULL` if unrated by S&P. |
| `sp_outlook` | VARCHAR(20) | YES | S&P Outlook | S&P rating outlook: `"Stable"`, `"Positive"`, `"Negative"`, `"Developing"`, `"Watch Positive"`, `"Watch Negative"`. |
| `sp_date` | DATE | YES | S&P Dated | Date S&P last changed or confirmed this rating. |
| `moodys_rating` | VARCHAR(10) | YES | Moody's | Moody's rating (e.g., `"Ba1"`, `"Baa2"`, `"NR"`). `NULL` if unrated. |
| `moodys_outlook` | VARCHAR(20) | YES | Moody's Outlook | Moody's rating outlook. Same values as S&P. |
| `moodys_date` | DATE | YES | Moody's Dated | Date Moody's last changed or confirmed this rating. |
| `fitch_rating` | VARCHAR(10) | YES | Fitch | Fitch rating (e.g., `"BB"`, `"BBB"`, `"NR"`). `NULL` if unrated. |
| `fitch_outlook` | VARCHAR(20) | YES | Fitch Outlook | Fitch rating outlook. Same values as S&P. |
| `fitch_date` | DATE | YES | Fitch Dated | Date Fitch last changed or confirmed this rating. |
| `updated_at` | TIMESTAMPTZ | NO | — | Timestamp of last data update (manual entry or bulk import). |

**Rating scale reference**:

| Grade | S&P | Moody's | Fitch |
|-------|-----|---------|-------|
| Investment Grade | AAA → BBB- | Aaa → Baa3 | AAA → BBB- |
| Speculative Grade | BB+ → D | Ba1 → C | BB+ → D |
| Not Rated | NR | NR | NR |

---

## 7. etf_holdings

Daily snapshots of ETF holdings for each of the 14 tracked ETFs.
Scraped directly from official fund provider websites — no API key required.

**Data flow**: Official website scraper → `ishares_service` / `invesco_service` / … → CUSIP matching
against `securities` table → store all holdings (matched + unmatched) in this table.

Each row is either:
- **Matched**: `security_id` is set → links to a known security in our database
- **Unmatched**: `security_id` is NULL → foreign-domiciled preferred, cash, or holding not yet in our database; stored with raw fields for display purposes

**Primary key**: `id`
**Foreign key**: `security_id → securities.id` (nullable)
**Unique indexes**:
- `uq_etf_holdings_matched` on `(etf_symbol, security_id, snapshot_date)` WHERE `security_id IS NOT NULL`
- `uq_etf_holdings_unmatched` on `(etf_symbol, raw_ticker, snapshot_date)` WHERE `security_id IS NULL`
**Index**: `etf_symbol, snapshot_date DESC`, `security_id, snapshot_date DESC`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `etf_symbol` | VARCHAR(10) | NO | The ETF ticker. One of the 14 tracked ETFs. |
| `security_id` | INTEGER | YES | FK to `securities.id`. NULL for unmatched holdings. |
| `snapshot_date` | DATE | NO | Date this holding snapshot was taken (from the fund provider, not today's date). |
| `shares` | BIGINT | YES | Number of shares held by the ETF on this date. |
| `weight_pct` | DECIMAL(8,4) | YES | This holding's weight as a percentage of the ETF's total AUM. |
| `market_value` | DECIMAL(18,2) | YES | Market value (USD) of this position as reported by the fund provider. |
| `delta_10d` | DECIMAL(14,2) | YES | Reserved for future use. Change in shares vs. 10 trading days prior. Not currently populated — requires multiple stored snapshots. |
| `source` | VARCHAR(20) | YES | Scraper source: `"ishares"`, `"invesco"`, `"first_trust"`, `"ssga"`. |
| `raw_ticker` | VARCHAR(20) | YES | Ticker as reported by the fund provider. Populated for unmatched rows; also used for deduplication. |
| `raw_name` | VARCHAR(200) | YES | Security name as reported by the fund provider. |
| `raw_cusip` | VARCHAR(20) | YES | CUSIP as reported by the fund provider (9-digit, leading-zero padded). |

**ETF Reference List**:

| Symbol | Full Name | Provider |
|--------|-----------|----------|
| PFF | iShares Preferred & Income Securities ETF | BlackRock |
| PGX | Invesco Preferred ETF | Invesco |
| FPE | First Trust Preferred Securities & Income ETF | First Trust |
| PGF | Invesco Financial Preferred ETF | Invesco |
| VRP | Invesco Variable Rate Preferred ETF | Invesco |
| PSK | SPDR ICE Preferred Securities ETF | State Street |
| PFXF | VanEck Preferred Securities ex-Financials ETF | VanEck |
| PFFD | Global X U.S. Preferred ETF | Global X |
| EPRF | Innovator Preferred Securities and Income ETF | Innovator |
| PFFA | Virtus InfraCap U.S. Preferred Stock ETF | Virtus |
| PFFV | iShares ESG Aware Preferred Securities ETF | BlackRock |
| PFFR | InfraCap REIT Preferred ETF | Virtus |
| SPFF | Global X SuperDividend Preferred ETF | Global X |
| PFLD | AAM Low Duration Preferred & Income Securities ETF | Advisors Asset Management |

**Auth approach**: The ETF Holdings page is publicly visible to all users. Full ETF holdings data is available to Basic+ subscribers. Free-tier users see the page with a banner prompting them to upgrade for full access.

---

## 8. calculated_metrics

All computed values for a security. Recalculated whenever prices or benchmark rates change.
One row per security (latest values only).

**Primary key**: `id`
**Foreign key**: `security_id → securities.id` (one-to-one)
**Index**: `security_id`

### Yield Calculations

See `FORMULAS.md` for the exact formulas behind each of these fields.

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `accumulated_dividend` | DECIMAL(10,6) | YES | Accumulated Dividend | Dollar amount of dividend accrued since the last payment date. Zero between ex-date and payment date. |
| `last_stripped` | DECIMAL(10,4) | YES | Last Stripped | `last_price - accumulated_dividend`. Approximates the "pure" price of the security without accrued income. |
| `par_stripped_pct` | DECIMAL(8,4) | YES | Par Stripped % | `last_stripped / par × 100`. Shows premium/discount to par on a stripped basis. |
| `cy` | DECIMAL(8,4) | YES | CY | Current Yield. Selected from CY FIXED, CY DIV, or CY FLOAT based on active phase regime (`rate_type` + `call_date`, with `fi_type` fallback) and whether a dividend has been declared. |
| `cy_fixed` | DECIMAL(8,4) | YES | — | CY computed from stated annual amount: `annual_amount / last × 100`. |
| `cy_div` | DECIMAL(8,4) | YES | CY DIV | CY computed from most recently declared dividend: `(dividend × frequency) / last × 100`. Used for floaters with a known declared amount. |
| `cy_float` | DECIMAL(8,4) | YES | — | CY computed from variable-rate formula path: `(benchmark + spread) × par / last × 100`. For floating issues uses `benchmark_type + fixed_rate`; for post-call Fix-Reset uses `TY5Y + fixed_rate`. Does NOT include ARRC in CY_FLOAT path (per FORMULAS.md). |
| `cy_stripped` | DECIMAL(8,4) | YES | CY Stripped | `(annual_distribution - accumulated_dividend) / last_stripped × 100`. For fixed-rate: `annual_distribution = annual_amount`. For floating-rate: `annual_distribution = dividend × frequency` (last declared dividend annualized). |
| `current_annual_amount` | DECIMAL(10,4) | YES | Current Annual Amount | Effective annual dividend based on active phase. Fixed phase uses `annual_amount`; floating phase uses `effective_floating_rate × par`; reset phase uses `(TY5Y + fixed_rate) × par` (with floor/cap when provided). |
| `ytc_simple` | DECIMAL(8,4) | YES | YTC Simple | Simple (non-XIRR) Yield to Call: `((par - last + dividends_until_call) / years_until_call) / last × 100`. |
| `ytc_xirr` | DECIMAL(8,4) | YES | YTC | Yield to Call using XIRR (internal rate of return on cash flows). More accurate than simple. |
| `ytc30` | DECIMAL(8,4) | YES | YTC30 | Non-annualized 30-day raw return (%): assumes redemption at par in 30 days and includes projected dividends/accrual to that date. |
| `dividends_until_call` | DECIMAL(10,4) | YES | Dividend Until Call | Total projected dividends from today until the call date. |
| `years_until_call` | DECIMAL(8,4) | YES | Years Until Call | Fractional years between today and `call_date`. |
| `ytm_simple` | DECIMAL(8,4) | YES | YTM Simple | Simple Yield to Maturity (same formula as YTC Simple but using maturity date). `NULL` if no maturity date (perpetual). |
| `ytm_xirr` | DECIMAL(8,4) | YES | YTM | Yield to Maturity using XIRR. `NULL` if no maturity date. |
| `dividends_until_maturity` | DECIMAL(10,4) | YES | Dividend Until Maturity | Total projected dividends from today until maturity date. For Fix-Float/Fix-Reset, projections are phase-split when the horizon crosses `call_date` (fixed before call, variable/reset after call). `NULL` if perpetual. |
| `years_until_maturity` | DECIMAL(8,4) | YES | Years Until Maturity | Fractional years to maturity date. `NULL` if perpetual. |
| `yt30` | DECIMAL(8,4) | YES | YT30 | Yield assuming redemption at par exactly 30 days from today. |
| `dividends_until_30` | DECIMAL(10,4) | YES | Dividend Until 30 Days | Projected dividends over the next 30 days. |
| `ytw` | DECIMAL(8,4) | YES | YTW | Yield to Worst: `min(ytc_xirr, ytm_xirr, yt30, cy)` ignoring `NULL` values. |

### Technical Indicators

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `rsi_14` | DECIMAL(6,2) | YES | RSI | Relative Strength Index over 14 periods. Range 0–100. Above 70 = overbought, below 30 = oversold. |
| `hl_52w_pct` | DECIMAL(8,4) | YES | 52W HL | Position within the 52-week range: `(last - low_52w) / (high_52w - low_52w) × 100`. 0% = at 52W low, 100% = at 52W high. |
| `vwap_30` | DECIMAL(10,4) | YES | VWAP 30 | Volume-Weighted Average Price over the trailing 30 trading days. |
| `bid_ask_spread` | DECIMAL(8,4) | YES | Spread | `ask - bid`. Measures liquidity; narrow spread = liquid, wide = illiquid. |

### ETF Aggregate Metrics

| Column | Type | Nullable | CSV Column | Description |
|--------|------|----------|------------|-------------|
| `etf_volume_pct` | DECIMAL(8,4) | YES | ETF % volume | ETF trading volume as a percentage of the security's own daily volume. Signals when ETF rebalancing is driving price movements. |
| `years_since_ipo` | DECIMAL(6,2) | YES | Years Since IPO | Floating-point years from `securities.ipo_date` to today: `(today - ipo_date) / 365.25`. Recalculated daily. |
| `sma_20` | DECIMAL(10,4) | YES | — | 20-day simple moving average of closing price. Used by the homepage market breadth indicator (Above/Below SMA20). |
| `sma_200` | DECIMAL(10,4) | YES | — | 200-day simple moving average of closing price. Used by the homepage market breadth indicator (Above/Below SMA200). |

### Metadata

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `calculated_at` | TIMESTAMPTZ | NO | Timestamp of the most recent calculation run. |
| `calculation_version` | INTEGER | YES | Version counter for the calculation engine. Allows detecting which securities have stale calculations. |

---

## 9. users

User accounts for authentication and subscription management. Populated by the registration flow.

**Primary key**: `id`
**Unique constraints**: `email`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `email` | VARCHAR(255) | NO | User's email address (login identifier) |
| `hashed_password` | VARCHAR(255) | NO | bcrypt-hashed password. Never store plain text. |
| `display_name` | VARCHAR(100) | YES | Optional display name shown in the header |
| `is_admin` | BOOLEAN | NO | `true` grants access to the Admin panel. Default `false`. |
| `subscription_tier` | VARCHAR(20) | NO | Current tier: `"free"`, `"basic"`, `"pro"`. Default `"free"`. |
| `stripe_customer_id` | VARCHAR(50) | YES | Stripe customer ID (cus_xxx). Used to manage subscriptions via the Stripe API. |
| `stripe_subscription_id` | VARCHAR(50) | YES | Active Stripe subscription ID (sub_xxx). `NULL` if on free tier. |
| `subscription_valid_until` | TIMESTAMPTZ | YES | When the current subscription period ends. Used as a fallback if Stripe webhooks are missed. |
| `created_at` | TIMESTAMPTZ | NO | Account creation timestamp |
| `last_login_at` | TIMESTAMPTZ | YES | Last successful login timestamp |

---

## 10. portfolios

A user-created group of positions. One user may have multiple portfolios.

**Primary key**: `id`
**Foreign key**: `user_id → users.id`
**Index**: `user_id`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `user_id` | INTEGER | NO | Foreign key to `users.id` |
| `name` | VARCHAR(100) | NO | Portfolio name chosen by the user (e.g., `"Income Portfolio"`) |
| `description` | TEXT | YES | Optional notes about the portfolio's strategy or purpose |
| `created_at` | TIMESTAMPTZ | NO | Portfolio creation timestamp |
| `updated_at` | TIMESTAMPTZ | NO | Last modification timestamp |

---

## 11. portfolio_holdings

Individual positions within a portfolio.

**Primary key**: `id`
**Foreign keys**: `portfolio_id → portfolios.id`, `security_id → securities.id`
**Unique constraint**: `(portfolio_id, security_id)`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `portfolio_id` | INTEGER | NO | Foreign key to `portfolios.id` |
| `security_id` | INTEGER | NO | Foreign key to `securities.id` |
| `shares` | DECIMAL(14,4) | NO | Number of shares held. Supports fractional shares. |
| `cost_basis_per_share` | DECIMAL(10,4) | YES | Average cost per share paid. Used to calculate unrealized P&L. |
| `added_at` | TIMESTAMPTZ | NO | When this position was added to the portfolio |
| `notes` | TEXT | YES | Optional notes about this position |

**Derived columns (computed in queries)**:

| Derived | Formula | Description |
|---------|---------|-------------|
| `current_value` | `shares × prices.last` | Current market value of the position |
| `unrealized_pnl` | `(prices.last - cost_basis_per_share) × shares` | Unrealized gain or loss |
| `unrealized_pnl_pct` | `unrealized_pnl / (cost_basis_per_share × shares) × 100` | P&L as a percentage |
| `annual_income` | `shares × calculated_metrics.current_annual_amount` | Expected annual dividend income from this position |

---

## 12. news_articles

Financial news articles fetched from FMP every 5 minutes and stored for fast DB-served delivery on both the News page and the Security Detail page. Filtered by preferred stock parent company symbols. Publisher section is computed at insert time by `news_classifier.py`.

**Primary key**: `id`
**Unique constraint**: `source_url` (deduplicate identical articles)
**Indexes**: `published_at DESC`, `publisher_section`, `source_name`, `tagged_symbols`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `headline` | TEXT | NO | Article headline |
| `summary` | TEXT | YES | Article text/body snippet (first paragraph or full text, from FMP `text` field) |
| `source_name` | VARCHAR(200) | YES | Publisher domain as returned by FMP `site` field (e.g. `"seekingalpha.com"`, `"businesswire.com"`) |
| `source_url` | TEXT | NO | Full URL to the article. Used for deduplication and linking. |
| `published_at` | TIMESTAMPTZ | NO | Article publication timestamp |
| `tagged_symbols` | VARCHAR[] | YES | Array of common stock symbols from FMP (one per article from FMP's `symbol` field, e.g. `{ABR}`). Used to join `securities` for `related_securities` (preferred/ETD/convertible tickers) in the API. |
| `publisher_section` | VARCHAR(50) | YES | Section slug assigned by classifier: `seekingalpha`, `press_releases`, `analysis`, `youtube`, `other` |
| `fetched_at` | TIMESTAMPTZ | NO | When the article was retrieved from FMP (server default: `now()`) |

---

## 12b. news_publisher_discoveries

Audit table populated by the `scout_news_publishers` job (runs 3×/day weekdays). Tracks the publisher landscape over time so new unclassified sites can be added to `PUBLISHER_SECTION_MAP`. Viewable in the Admin panel under **News Publisher Audit** (`GET /api/admin/news-publisher-audit`).

**Primary key**: `id`
**Unique constraint**: `site`
**Index**: `last_seen DESC`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `site` | VARCHAR(200) | NO | Publisher domain string as returned by FMP (e.g. `"defenseworld.net"`) |
| `first_seen` | TIMESTAMPTZ | NO | When this publisher was first observed in the feed |
| `last_seen` | TIMESTAMPTZ | NO | Most recent observation (updated on each scout run) |
| `article_count` | INTEGER | NO | Cumulative article count seen across all scout runs |
| `example_headline` | TEXT | YES | Most recent article headline from this publisher |
| `is_classified` | BOOLEAN | NO | `true` if this site is in `PUBLISHER_SECTION_MAP`, `false` if new/unknown |

---

## 13. saved_screeners

User-saved screener configurations (filter state + column visibility + sort order).

**Primary key**: `id`
**Foreign key**: `user_id → users.id`
**Index**: `user_id`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `user_id` | INTEGER | NO | Foreign key to `users.id` |
| `name` | VARCHAR(100) | NO | Name for the saved screener (e.g., `"High Yield BBs"`) |
| `filter_config` | JSONB | NO | AG Grid filter model serialized as JSON. Applied when the screener is loaded. |
| `column_config` | JSONB | YES | AG Grid column state serialized as JSON (visibility, order, widths). |
| `sort_config` | JSONB | YES | AG Grid sort model serialized as JSON. |
| `created_at` | TIMESTAMPTZ | NO | Save timestamp |
| `updated_at` | TIMESTAMPTZ | NO | Last update timestamp |

---

## 14. comments

User comments on security detail pages. Threaded (1 level deep: top-level comments can have replies, replies cannot have replies).

**Primary key**: `id`
**Foreign keys**: `security_id → securities.id`, `user_id → users.id`, `parent_comment_id → comments.id` (self-referencing, nullable)
**Index**: `security_id, created_at DESC`

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `security_id` | INTEGER | NO | Foreign key to `securities.id`. The security this comment is about. |
| `user_id` | INTEGER | NO | Foreign key to `users.id`. The comment author. |
| `parent_comment_id` | INTEGER | YES | Foreign key to `comments.id`. `NULL` for top-level comments. Set to a comment ID for replies (1 level deep only). |
| `body` | TEXT | NO | Comment text. Plain text only (no markdown, no HTML). Max 2000 characters. |
| `upvotes` | INTEGER | NO | Count of upvotes. Default `0`. Denormalized from `comment_votes` for fast read. |
| `downvotes` | INTEGER | NO | Count of downvotes. Default `0`. Denormalized from `comment_votes` for fast read. |
| `created_at` | TIMESTAMPTZ | NO | Comment creation timestamp. |
| `updated_at` | TIMESTAMPTZ | NO | Last edit timestamp. |

---

## 15. comment_votes

Tracks individual upvotes/downvotes per user per comment. Ensures one vote per user per comment.

**Primary key**: `id`
**Foreign keys**: `comment_id → comments.id`, `user_id → users.id`
**Unique constraint**: `(comment_id, user_id)` -- one vote per user per comment

| Column | Type | Nullable | Description |
|--------|------|----------|-------------|
| `id` | INTEGER | NO | Auto-increment primary key |
| `comment_id` | INTEGER | NO | Foreign key to `comments.id`. |
| `user_id` | INTEGER | NO | Foreign key to `users.id`. |
| `vote_value` | SMALLINT | NO | `+1` for upvote, `-1` for downvote. |
| `created_at` | TIMESTAMPTZ | NO | Vote timestamp. |

---

## Key Design Decisions

### Why `calculated_metrics` is a separate table

Yield calculations are CPU-intensive and depend on live price data. Storing results separately means:
- The screener can query pre-computed values with a simple JOIN (fast)
- The calculation engine can update a single row without touching the `securities` table
- It is easy to track when calculations are stale (`calculated_at < prices.fetched_at`)

### Why `etf_holdings` stores one row per (etf, security, date)

This enables:
- Historical lookups (what did PFF hold 30 days ago?)
- Delta computation (compare today vs. 10 days ago)
- Efficient querying by ETF, by security, or by date

### Why `floating_rate_params` is one-to-one with `securities`

Each security has at most one active floating rate specification. A separate table (rather than
adding columns directly to `securities`) keeps the `securities` table manageable and makes it
clear which securities have floating-rate data.

### Timestamp convention

All timestamps use `TIMESTAMPTZ` (timestamp with time zone) stored in UTC.
The application converts to local time for display only.

### NULL vs 0 for yield fields

A `NULL` yield means the calculation cannot be performed (e.g., `ytm_xirr = NULL` for a perpetual
preferred with no maturity date). A `0` would be misleading (it implies 0% yield, not "N/A").
Always distinguish between "not applicable" (NULL) and "zero" (0).
