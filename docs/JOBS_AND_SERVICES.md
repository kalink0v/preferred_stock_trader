# Jobs and Services

> Last updated: April 2026 (**Pre-market report:** **`generate_pre_market_report`** Mon–Fri **7:35 AM** ET — upserts **`pre_market_reports`** (JSONB + markdown), optional **`DiscordService.post_report_embed`** when **`DISCORD_WEBHOOK_REPORTS`** is set; sections include ex-div today/tomorrow, earnings today/tomorrow (FMP calendar timing **BMO/AMC** when present), prior session **unusual volume** (top 10 vs **`prices.avg_volume_10d`**), **US + HIGH** economic events from FMP (forecast/previous/actual), and high-impact news/SEC (24h). PFF/breadth/ETF flows removed from the narrative. **Twitter/X real-time:** hybrid dispatcher + safety-net poller. Classifier commits in `classify_news`, `classify_sec_filings`, and `poll_edgar_rss` fire **`schedule_dispatch`** for every `impact_level='high'` row, sending sub-second to X via **`dispatch_high_impact_event`**. APScheduler runs the safety-net **`post_twitter_alerts`** poller every **`TWITTER_POST_CRON_MINUTE`** (default `*/10`) over a **`TWITTER_POST_MAX_LOOKBACK_HOURS`** (default 24h) window, catching anything the trigger missed via `NOT EXISTS` against **`twitter_post_log`**. Dispatcher enforces **`TWITTER_DAILY_CAP`** (default 50/24h), dedupes via the `(event_type, event_id)` unique constraint (race-safe on commit `IntegrityError`), and logs failures with `status='failed'` so the poller won't retry permanent errors. `twitter_service.post_tweet` wraps tweepy in `asyncio.to_thread` so classifier latency is unchanged. **Discord high-impact alerts:** the same classifier commits also call **`schedule_discord_dispatch`** for every **`impact_level='high'`** row; **`dispatch_high_impact_discord_event`** posts **`discord_service.post_alert_embed`** and records **`discord_post_log`** (same dedupe / race / failed-row pattern as X, **no** daily cap). When **`DISCORD_WEBHOOK_ALERTS`** is non-empty at startup, **`post_discord_alerts`** runs on **`DISCORD_ALERT_CRON_MINUTE`** (default **`*/5`**) as a safety net over **`DISCORD_ALERT_MAX_LOOKBACK_HOURS`** (default 24h). **Sub-2-minute SEC signal:** `poll_edgar_rss.py` polls **four** EDGAR Atom feeds (8-K, 424B5, 6-K, **S-3**) every **2 minutes** on weekdays 6:00–20:59 ET, matches filings to `securities.cik`, classifies new rows immediately (no FMP fetch in the poller), logs as `edgar_rss_poll`. **`sync_cik_mappings.py`** downloads SEC `company_tickers.json` and fills `securities.cik` from `common_stock_symbol`; scheduled weekdays **6:30 AM** ET; manual `POST /api/admin/sync-cik-mappings`. **`classify_sec_filings.py`** FMP full-universe run remains every **30 min** as a catch-up; LLM work inside it uses **semaphore concurrency** (3 parallel) instead of fixed inter-call sleep. **Stocksorters:** `run_stocksorters_daily` Mon–Fri **8:15 AM** ET and **`run_stocksorters_market_hours`** Mon–Fri **9:32–16:02** ET when `FMP_API_KEY` is set (`run_stocksorters` in `job_logs`). Engine runs **`new_ipo`** plus Phase 2 **behavioral** and **event-driven** sorters; timeout **180s**; intraday cadence offset **+2 min** from `fetch_prices`. After all sorters run, **`range_chop`** matches are **mutually exclusive** with **`active_buying`**, **`active_selling`**, and **`abnormal_price`** (those price-activity rows are dropped for range-bound names); **`abnormal_price`** is also dropped when **`active_buying`** / **`active_selling`** matched **unless** metadata **`reasons`** include a **52w** break. Behavioral directional sorters use a **hybrid** intraday-position **or** signed **z** gate (~**±1σ**) plus a volume floor; **`abnormal_price`** scores **ex-div-adjusted** moves and **self-derived** prior-day **52w** levels. **`fetch_prices`** upserts **`price_history`** for **today** with **open, high, low, close, volume** from the live quote (plus bid/ask when present) so intraday OHLC exists for behavioral gates; then **`run_technical_metrics_batch`** for updated symbols. **News:** `fetch_news_5min` and `classify_news_5min` run every **2 minutes** (staggered :00/:01). **News classification (preferred/baby-bond focus):** `keyword_prefilter` detects **earnings date / conference-call scheduling** press releases (no actual results) and assigns `impact_level='low'`, `keyword_score=0`, `matched_categories` containing **`earnings_date_announcement`** — **no LLM call** (calendar noise, zero expected price move). **`llm_classifier`** adds canonical news category **`earnings_date_announcement`**, tight **high / medium / low** rules (high and medium require plausible **common or preferred** price impact), and reserves **`earnings_coverage`** for **reported** financial data or transcripts — not “we will report earnings on …” notices. **SEC filing text for rules + LLM:** `sec_filing_classifier._fetch_filing_text` Range-fetches the first **50KB** of the URL. EDGAR Atom entries use a **filing index** URL (`…-index.htm`); when detected, the fetcher **parses the primary `.htm` document link** from the index HTML and **re-fetches** that document so content rules and the LLM see real prospectus / 8-K body text instead of the document table. FMP `finalLink` already points at a document URL. **XBRL preamble stripping** uses form-specific anchor phrases (8-K/6-K/10-Q plus **424B** prospectus headers, **S-3** registration, **20-F**) before regex rules. High-impact **content_rule** matches are **LLM-confirmed** before returning `high`. **`llm_classifier`** uses canonical SEC/news `impact_category` lists, category-specific summary instructions (`hint_category`), and up to **8000** chars of content in prompts (news and SEC filing paths) so late sections of press releases—e.g. **Redemption Details** with exact per-share amounts—are not truncated; `classify_sec_filings` runs a **post-rule LLM summary** when impact is high/medium but `ai_summary` is empty, appending `+summary_llm` to `classified_by` when applicable. **`classify_news`** calls **`article_fetcher`** **on-the-fly** when `article_content` is **NULL** (normal after **`fetch_news`**, which does not download wire bodies), persists fetched text back to the row, and passes an inferred **`hint_category`** (e.g. `redemption_notice`) so extraction instructions apply on the first LLM pass; **`redemption_notice`** prompts require **stated** base price, accrued dividends, and **total** per-share payout from the article—not par from market context alone. **Rule highlights:** **424B8** structured-note pricing supplements → low; **DRIP / stock purchase plan** 424B prospectuses → low; dedicated **S-3** path with cover-page offering amount extraction; **8-K Item 5.02** (management departure) → low. **Manual backfill:** `enrich_summaries` — `POST /api/admin/news/enrich-summaries` and `POST /api/admin/sec-filings/enrich-summaries`, not scheduled (targets rows with **`ai_summary` IS NULL**; does not replace the dedicated SEC summary refresh below). **`backfill_enhanced_sec_summaries.py`** — CLI from **`backend/scripts/`**: **`python scripts/backfill_enhanced_sec_summaries.py`** re-runs **`classify_sec_filing`** for **high/medium** `sec_filing_classifications` within **`--days`** (default **90**), optionally **`--symbol`**, **`--limit`**, **`--impact`**, with **`--dry-run`** for side-by-side preview; updates **`ai_summary`**, trader/price-impact fields, **`listing_status`**, **`key_dates`**, **`tender_details`**, and **`expected_price_move`** when not `unknown` — **does not** change stored **`impact_level`** or **`impact_category`**. Requires **`DATABASE_URL`** + **`LLM_API_KEY`**; sleeps **`--sleep-seconds`** between LLM calls (default **2**). Run after Alembic **`b5c8d1e2f3a4`** (adds the three columns). FMPService row: ETF holdings are scraper-only; **enhanced LLM summaries**: `article_fetcher` + `security_market_context`; `classify_news` and `classify_sec_filings` write `ai_summary`, `trader_action`, price-impact fields; `send_alert_emails` uses `/news/{id}` and `/sec/{id}` in templates; **press-release-only LLM scope** for `classify_news`.)

All scheduled background jobs and service modules in the backend. Jobs run via APScheduler (in-process, async). Services provide business logic and external API integration used by both jobs and route handlers.

---

## Scheduled Jobs

All times are **Eastern Time (America/New_York)**. Jobs are registered in `backend/jobs/scheduler.py` and run inside the FastAPI process via `AsyncIOScheduler`.

### Job Schedule

| Job ID | Schedule | Condition | Timeout | Description |
|--------|----------|-----------|---------|-------------|
| `fetch_etf_holdings_daily` | Mon--Fri 9:00 AM | Always | 600s | Fetch holdings for 5 tracked preferred-stock ETFs |
| `generate_pre_market_report` | Mon--Fri 7:35 AM | Always | 300s | Build pre-market report JSON + markdown, upsert **`pre_market_reports`**, optional Discord report webhook, optional X morning summary tweet (**`post_morning_report_tweet`**) |
| `dedupe_pff_etf_holdings_weekdays` | Mon--Fri 10:15 AM | Always | 120s | Delete duplicate PFF rows per preferred ticker per snapshot (repair) |
| `scrape_ipo_listings_daily` | Mon--Fri 8:00 AM | QOL credentials | 600s | Scrape QuantumOnline for new preferred/income IPOs |
| `run_stocksorters_daily` | Mon--Fri 8:15 AM | Always | 180s | Run Stocksorters engine (all registered sorters); upsert `sorter_results` |
| `run_stocksorters_market_hours` | Mon--Fri 9--16h at :02,:07,…,:57 | FMP key | 180s | Intraday sorter run (+2 min vs price fetch) |
| `fetch_earnings_daily` | Mon--Fri 7:00 AM | FMP key | 600s | Fetch earnings calendar, update EPS fields |
| `fetch_dividends_daily` | Mon--Fri 7:30 AM | FMP key | 600s | Fetch latest dividends for all securities |
| `fetch_prices_market_hours` | Mon--Fri every 5 min (:00) | FMP key | 300s | Fetch live prices (skips outside 9:30 AM--4:00 PM) |
| `fetch_news_5min` | Every 2 min (`*/2`) | FMP key | 300s | Fetch news articles from FMP (7 days/week) |
| `classify_news_5min` | Every 2 min (`1-59/2`) | LLM key | 300s | LLM-classify articles with keyword_score >= 3 (offset +1 min from news fetch) |
| `scout_news_publishers_daily` | Mon--Fri 9:00 AM | FMP key | 300s | Discover and audit news publisher domains |
| `classify_sec_filings_30min` | Mon--Fri 6--18h at :15/:45 | FMP key | 1200s | FMP full-universe fetch + classify recent SEC filings (catch-up safety net) |
| `poll_edgar_rss_2min` | Mon--Fri 6--20h every 2 min | FMP key * | 90s | Poll 4 EDGAR Atom feeds (8-K, 424B5, 6-K, S-3); classify new filings for tracked CIKs (`edgar_rss_poll`) |
| `sync_cik_mappings_daily` | Mon--Fri 6:30 AM | FMP key * | 60s | Refresh `securities.cik` from SEC `company_tickers.json` (`sync_cik_mappings`) |
| `purge_job_logs_daily` | Daily 2:00 AM | Always | 60s | Delete job_logs entries older than 30 days |
| `send_alert_emails_5min` | Every 5 min (:05) | RESEND key | 300s | Match classified news/SEC events to user prefs, send alert emails (see note below) |
| `send_price_alerts_5min` | Mon--Fri 9--16h every 5 min (:02) | RESEND key | 300s | Check price alerts vs latest prices, send threshold breach emails |
| `post_twitter_alerts` | Every `TWITTER_POST_CRON_MINUTE` (default `*/10`) | All four `TWITTER_*` vars | 120s | **Safety-net poller** for the real-time dispatcher. Scans high-impact news + SEC rows within `TWITTER_POST_MAX_LOOKBACK_HOURS` (default 24h) not yet in `twitter_post_log`; posts via shared `dispatch_high_impact_event`. Respects `TWITTER_DAILY_CAP` (default 50/24h). Real-time triggers fire sub-second from classifier commits. |
| `post_discord_alerts` | Every `DISCORD_ALERT_CRON_MINUTE` (default `*/5`) | `DISCORD_WEBHOOK_ALERTS` non-empty | 120s | **Safety-net poller** for Discord. Scans high-impact news + SEC rows within `DISCORD_ALERT_MAX_LOOKBACK_HOURS` (default 24h) not yet in `discord_post_log`; posts via `dispatch_high_impact_discord_event`. Real-time **`schedule_discord_dispatch`** fires from the same classifier commits as X. |
| `freshness_monitor_market` | Mon--Fri 9--16h every 15 min | Always | 30s | Check data staleness during market hours |
| `freshness_monitor_hourly` | Every hour at :00 | Always | 30s | Check data staleness (off-hours) |

\* **`poll_edgar_rss_2min`** and **`sync_cik_mappings_daily`** are registered in the same startup branch as other FMP-gated jobs when `FMP_API_KEY` is set, but **neither job calls the FMP API** — they use SEC EDGAR HTTP (`httpx`) and the SEC public `company_tickers.json` file only.

### Conditional Registration

Jobs are only registered when their required credentials are present at startup:

| Condition | Jobs affected |
|-----------|--------------|
| `FMP_API_KEY` set | prices, dividends, earnings, news fetch, news scout, SEC filings classify (FMP catch-up), EDGAR RSS poll, CIK sync, **`run_stocksorters_market_hours`** |
| `LLM_API_KEY` set | news classify |
| `QOL_USERNAME` + `QOL_PASSWORD` set | IPO scraper |
| `RESEND_API_KEY` set | alert emails, price alerts |
| `TWITTER_API_KEY` + `TWITTER_API_SECRET` + `TWITTER_ACCESS_TOKEN` + `TWITTER_ACCESS_TOKEN_SECRET` all non-empty | **`post_twitter_alerts`** (X auto-post) |
| `DISCORD_WEBHOOK_ALERTS` non-empty | **`post_discord_alerts`** (Discord high-impact webhook safety net; classifiers always invoke **`schedule_discord_dispatch`** on high commits — the dispatcher no-ops with **`not_configured`** when the webhook is absent) |
| Always registered | ETF holdings fetch, PFF holdings dedupe repair, **run_stocksorters_daily**, job log purge, freshness monitors |

**`post_twitter_alerts` (hybrid design):** Twitter/X posting is split into an **in-process real-time trigger** and a **safety-net poller** that share a single dispatcher, `dispatch_high_impact_event(event_type, event_id)`.

* **Real-time trigger.** `classify_news.py`, `classify_sec_filings.py`, and `poll_edgar_rss.py` call `schedule_dispatch("news" | "sec", id)` for every row committed at `impact_level='high'`. `schedule_dispatch` is fire-and-forget — it grabs the running event loop and spawns an `asyncio.Task`, so classifier latency is unchanged and a missing event loop is a no-op. Typical trigger-to-tweet latency is **sub-second**.
* **Safety-net poller.** The APScheduler-registered `post_twitter_alerts()` runs every `TWITTER_POST_CRON_MINUTE` (default `*/10`) and walks any `news_articles` / `sec_filing_classifications` row with `impact_level='high'` and `classified_at ≥ now - TWITTER_POST_MAX_LOOKBACK_HOURS` (default 24h) that is **not** already present in `twitter_post_log` (`NOT EXISTS` on `event_type + event_id`). For each pending row it calls the same dispatcher. This is the backstop for trigger failures, deployments, or downstream LLM classifier errors.
* **Dispatcher guarantees.** `dispatch_high_impact_event` owns **all** Twitter-side invariants:
  * **Dedupe.** Early check via a `twitter_post_log` lookup, final backstop via the `(event_type, event_id)` unique constraint — an `IntegrityError` on commit is caught and mapped to outcome `"dedup"`.
  * **Daily cap.** Refuses to call the X API once `twitter_post_log.status='sent'` rows in the last 24h reach `TWITTER_DAILY_CAP` (default 50). Returns outcome `"cap"`; no log row written, no X call made.
  * **Failures are logged.** When the X API raises, the dispatcher still inserts a `twitter_post_log` row with `status='failed'` so the poller won't retry a permanent-failure event on the next tick.
  * **Contract.** Never raises — intended for fire-and-forget callers. Returns one of `sent | dedup | cap | failed | not_high | missing | not_configured | invalid`.
* **Alert tweet formatting.** ≤280 characters: headline / form + category, ticker line with **one primary `$` cashtag** (X Basic allows only one per tweet; additional tickers are plain), **`Analysis:`** line with `APP_URL` to `/news/{id}` or `/sec/{id}`, hashtags. Under `_MAX_TWEET_LENGTH=280`, extra tickers are dropped from the tail (the primary cashtag is removed last).
* **Morning Pre-Market thread.** **`post_morning_report_tweet`** posts a **2–6 tweet marketing thread** (chained via `in_reply_to_tweet_id`) instead of a single compressed tweet. Layout: (1) **Hook** — date + counts teaser, no link, no cashtag; (2) **Ex-Dividends** → `APP_URL/calendar`; (3) **Earnings** → `APP_URL/calendar?tab=earnings`; (4) **Unusual Volume** → `APP_URL/etf-holdings`; (5) **Catalysts** (econ + news) → `APP_URL/news`; (6) **Soft CTA** → `APP_URL/pricing`. Content tweets (2–5) are skipped when their section is empty; hook + CTA only post when at least one content tweet will post. Each tweet independently respects the **one `$` cashtag per tweet** rule and the 280-char limit with **t.co URL wrapping counted as 23 chars** (via `_measure_tweet_len`). Mid-thread failure stops further replies so we never orphan a reply whose parent is missing; partial success still returns the root tweet id so `stats.tweet_posted` is set. Typical weekday = ~5 tweets → ~110 writes/month (well under the X Basic 3k/month cap).
* **Async-safe X calls.** `twitter_service.post_tweet` wraps the synchronous `tweepy.Client.create_tweet` in `asyncio.to_thread`, so dispatches fired from classifier jobs (which share the FastAPI event loop) never block the loop on HTTP I/O.
* **Observability.** Each scheduler run is logged to `job_logs` as `post_twitter_alerts` with summary counts (`news_events`, `sec_events`, `tweets_sent`, `tweets_skipped_dedup`, **`tweets_skipped_cap`**, `tweets_failed`). Admin: System Overview scheduler table + Activity Log filter `post_twitter_alerts`.

**`post_discord_alerts` (hybrid design):** Mirrors **`post_twitter_alerts`** but targets the **`DISCORD_WEBHOOK_ALERTS`** incoming webhook via **`discord_service.post_alert_embed`**.

* **Real-time trigger.** `classify_news.py`, `classify_sec_filings.py`, and `poll_edgar_rss.py` call **`schedule_discord_dispatch("news" | "sec", id)`** alongside **`schedule_dispatch`** for every **`impact_level='high'`** row committed.
* **Safety-net poller.** **`post_discord_alerts()`** walks the same high-impact window as Twitter (bounded by **`DISCORD_ALERT_MAX_LOOKBACK_HOURS`**) for rows missing from **`discord_post_log`**, calling **`dispatch_high_impact_discord_event`** per pending id.
* **Differences vs X.** No daily cap; **`discord_post_log`** stores **`status`** / **`error_message`** only (no tweet id / body). Successful and failed sends both insert a log row so the poller does not retry permanent Discord failures indefinitely.
* **Alert embed fields.** **`dispatch_high_impact_discord_event`** builds payloads with **`detail_url`** (`APP_URL` + `/news/{id}` or `/sec/{id}`), **`source_url`** (news), and **`filing_url`** (SEC). **`discord_service.post_alert_embed`** renders **Category** plus optional **Analysis** / **Source** (news) or **Analysis** / **Filing** (SEC) inline link fields.

**`send_alert_emails`:** Loads only `news_articles` and `sec_filing_classifications` rows with `impact_level` in `('high','medium')`. For each event, it matches the row’s stored `impact_category` to Pro users’ `notify_*_categories` (or treats null/empty category lists as “all categories” at the user’s enabled impact toggles). Low-impact classified rows are never emailed by this job. Email templates include: `ai_summary` (AI analysis block), `trader_action` chip (color-coded: SELL=red, HOLD=green, WATCH=orange, BUY=blue), `expected_price_move`, and two actions — **View Analysis** (in-app link to `/news/{id}` or `/sec/{id}`) and the external publisher / SEC document link.

### enrich_summaries (manual / admin only)

| | |
|---|---|
| **File** | `backend/jobs/enrich_summaries.py` |
| **Trigger** | `POST /api/admin/news/enrich-summaries` and `POST /api/admin/sec-filings/enrich-summaries` (admin UI buttons on the Classification tab) |
| **Data flow** | Selects latest N high/medium rows with `ai_summary IS NULL`, re-runs `classify_article` or `classify_sec_filing` from `llm_classifier`, writes `ai_summary`, `trader_action`, `expected_price_move` (SEC path does **not** currently persist **`listing_status`** / **`key_dates`** / **`tender_details`** — use **`scripts/backfill_enhanced_sec_summaries.py`** for those columns or rely on **`classify_sec_filings`** / **`poll_edgar_rss`** on new rows); news also appends `+enriched` to `classified_by` when appropriate. |

Not registered in APScheduler — run after deploy to backfill legacy rows that were classified before enhanced LLM fields existed. Results are logged to `job_logs` as `news_enrich_summaries` / `sec_enrich_summaries`.

### Timing Offsets

Jobs are staggered to avoid DB pool contention:

```
:00  fetch_prices_market_hours (Mon--Fri); fetch_news_5min (even minutes)
:01  classify_news_5min (odd minutes; +1 min after news fetch tick)
:02  send_price_alerts_5min (market hours)
:05  send_alert_emails_5min
*/10 post_twitter_alerts safety-net poller (default; override via TWITTER_POST_CRON_MINUTE). Real-time dispatch fires from classifier commits.
*/5 post_discord_alerts safety-net poller (default; override via DISCORD_ALERT_CRON_MINUTE). Real-time schedule_discord_dispatch fires from classifier commits.
:15  classify_sec_filings_30min (Mon--Fri 6--18h)
:30  sync_cik_mappings_daily (Mon--Fri 6:30 AM)
:45  classify_sec_filings_30min
08:15  run_stocksorters_daily (Mon--Fri ET; after 8:00 AM QOL IPO scrape)
09--16  run_stocksorters_market_hours (Mon--Fri; :02,:07,…,:57 ET; requires FMP)
*/2  poll_edgar_rss_2min (Mon--Fri 6--20h; every 2 min)
```

### Retry Strategy

| Job | Retries | Backoff | Retryable on |
|-----|---------|---------|--------------|
| Price fetch | 2 | 5s, 15s | `TransientAPIError` |
| Dividend fetch | 3 | 10s, 30s, 60s | `TransientAPIError` |
| Earnings fetch | 3 | 10s, 30s, 60s | `TransientAPIError` |
| News fetch | 2 | 5s, 15s | `TransientAPIError` |
| News scout | 2 | 10s, 30s | `TransientAPIError` |
| News classify | None (internal retries in LLM client) | -- | -- |
| SEC filings classify | None (per-symbol error handling) | -- | -- |
| EDGAR RSS poll | None (per-entry error handling) | -- | -- |
| CIK sync | None | -- | -- |
| ETF holdings | None | -- | -- |
| IPO scraper | None | -- | -- |
| Stocksorters | None | -- | -- |
| post_twitter_alerts | None (X errors logged as `status='failed'` in `twitter_post_log`; dispatcher never raises) | -- | -- |
| post_discord_alerts | None (Discord errors logged as `status='failed'` in `discord_post_log`; dispatcher never raises) | -- | -- |

### Admin Override System

Admins can override job schedules at runtime via `scheduler_overrides` table:

- **Pause/resume** individual jobs
- **Reschedule** with custom cron expressions
- **Trigger** immediate execution

Overrides are loaded from the database on application startup (`load_scheduler_overrides`) and persist across restarts.

### Job Logging

Every job execution is recorded in the `job_logs` table with:
- Job name, trigger type (`scheduled` or `manual`), status (`ok`, `error`, `skipped`)
- JSON summary with job-specific metrics (rows fetched, errors, etc.)
- Duration in milliseconds
- Error message if failed

The `purge_job_logs_daily` job maintains a 30-day rolling window.

---

## Job Details

### fetch_prices_market_hours

| | |
|---|---|
| **File** | `backend/jobs/fetch_prices.py` |
| **Service** | `FMPService` (primary), `YahooFinanceService` (fallback) |
| **Data flow** | FMP `/stable/batch-quote` → `prices` (incl. bid/ask) + **`price_history`** row for **today** (open, day high/low as intraday so far, last as close, volume, bid/ask, `source=fmp_snapshot`) + yield batch on `calculated_metrics` + **`run_technical_metrics_batch`** (RSI, SMA-20/200, spreads, rolling metrics) for symbols updated |
| **Market hours guard** | Skips if outside Mon--Fri 9:30 AM -- 4:00 PM ET (unless `force_run=True`) |

Fetches live quotes for all active securities in batches of 100. Missing symbols fall back to Yahoo Finance. After storing prices, upserts **`price_history`** for the **current calendar date** with **OHLCV** from the quote (high/low are the session day high/low to date; close is the latest last — so the row written **today** becomes **yesterday’s** `price_history` for behavioral sorters on the next run). Bid/ask snapshots still feed **`avg_bid_ask_spread_5d`**. **Admin** **`POST /api/admin/prices/fetch`** invokes the same pipeline **without** the scheduler’s market-hours skip, so OHLCV can be refreshed off-hours. Then yield recalculation and **technical metrics** run for affected securities.

### fetch_dividends_daily

| | |
|---|---|
| **File** | `backend/jobs/fetch_dividends.py` |
| **Service** | `FMPService` |
| **Data flow** | FMP historical dividends → `dividends` table + recalculate `calculated_metrics` |

Fetches dividend history for all securities, inserts new records, and updates existing ones. Triggers yield recalculation for securities with dividend changes.

### fetch_earnings_daily

| | |
|---|---|
| **File** | `backend/jobs/fetch_earnings.py` |
| **Service** | `FMPService` |
| **Data flow** | FMP earnings calendar → `securities` table (EPS fields) |

Fetches upcoming earnings calendar, matches entries to parent common stocks in the database, and updates `next_report_date`, `eps`, `eps_estimated`, `eps_surprise` fields.

### fetch_news_5min

| | |
|---|---|
| **File** | `backend/jobs/fetch_news.py` |
| **Service** | `FMPService`, `news_classifier`, `keyword_prefilter` |
| **Data flow** | FMP stock news → `news_articles` table (publisher section + keyword pre-filter / low-impact assignment) |

Fetches latest news for all DB symbols, deduplicates by `source_url`, classifies publisher sections, and upserts articles.
**`published_at`:** `FMPService` parses stock-news `publishedDate` (and aliases) into UTC. Values **without** a timezone offset are treated as **US/Eastern** wall time (FMP wire convention); naive UTC parsing previously skewed relative times by several hours. When FMP omits a wire time, ingest sets `published_at` to **`fetched_at`**. The upsert keeps the **existing** `published_at` on later fetches when the payload still has no real time (`excluded.published_at == excluded.fetched_at`), so “time ago” does not creep forward every poll; when FMP later supplies a distinct wire timestamp, the row updates normally.
Each row runs **`keyword_prefilter.prefilter_article`** first: noise hits get `keyword_score=0` and `matched_categories=['noise_blocked']`; **earnings date / call scheduling** hits get `keyword_score=0` and `matched_categories` including **`earnings_date_announcement`** (immediate **`impact_level='low'`**, **`classified_by='keyword_only'`**, no LLM queue). Otherwise scoring applies; **`keyword_score >= 3`** leaves **`impact_level` / `classified_by` null** for the classify job.
Symbol list: distinct `common_stock_symbol` when set, otherwise the preferred `symbol` (preferred-only issuers).
Scheduled every **2 minutes** (job id remains `fetch_news_5min` for backward compatibility with overrides and job logs).

### classify_news_5min

| | |
|---|---|
| **File** | `backend/jobs/classify_news.py` |
| **Service** | `article_fetcher`, `keyword_prefilter`, `llm_classifier`, `security_market_context` |
| **Data flow** | `news_articles` (unclassified, keyword_score >= 3, **press_releases only**) → optional **`article_fetcher`** when `article_content` is **NULL** → market context lookup → LLM (up to **8000** chars + inferred **`hint_category`**) → update impact fields, AI summary fields, and **`article_content`** when fetched |

Two-stage pipeline: keyword pre-filter scores articles (noise blocklist → **earnings date announcement** short-circuit → category scoring). **Earnings date announcements** never reach this job’s LLM path (already **`impact_level='low'`** from fetch). For remaining rows: **1--2** = low by keyword only; **>= 3** and **`impact_level` IS NULL** = LLM candidate. **Only articles with `publisher_section = 'press_releases'`** are sent to the LLM — SeekingAlpha, analysis, YouTube, and other third-party opinion sources are excluded; they receive keyword scoring only and will not have `ai_summary` or `trader_action` set. For LLM candidates (press releases), if **`article_content`** is **NULL**, the job **fetches full wire HTML** via **`article_fetcher`** (same wire detection as ingest), **persists** the cleaned text to **`news_articles.article_content`** for reuse, then passes up to **8000** chars into the LLM. It also infers a **`hint_category`** from headline/summary + keyword categories (e.g. **redemption** keywords → `redemption_notice`) so category-specific extraction runs before the model picks the final slug. The job looks up real-time market context (last price, par, accrued dividend, EPS, 52-week range) for all `tagged_symbols` via `security_market_context`, then sends the article with this context to the LLM. The prompt assigns **`earnings_date_announcement`** (always **low**) only when the text is **scheduling** a future earnings release or call — not when actual EPS, NII, or coverage numbers are reported (**`earnings_coverage`**, typically **medium** when material). **High** and **medium** are constrained to events with plausible price impact on common and/or preferreds. Output includes the standard impact fields plus: `ai_summary` (2–3 sentence trader summary), `trader_action` (sell/hold/watch/buy), `common_price_impact`, and `preferred_price_impact`. Uses bounded **asyncio** concurrency (semaphore, 3 parallel LLM calls per batch). After each batch commit, **`impact_level='high'`** rows fire **`schedule_dispatch`** (X) and **`schedule_discord_dispatch`** (Discord alerts webhook). Scheduled every **2 minutes** at odd minutes (`1-59/2`) so it runs **one minute after** each `fetch_news_5min` tick (job id remains `classify_news_5min`).

### classify_sec_filings_30min

| | |
|---|---|
| **File** | `backend/jobs/classify_sec_filings.py` |
| **Service** | `sec_filing_classifier`, `FMPService`, `llm_classifier`, `security_market_context` |
| **Data flow** | FMP SEC filings → SEC EDGAR (content fetch, first 50KB) → rules + LLM with market context → optional post-rule summary LLM → `sec_filing_classifications` table |

**Catch-up / full-universe scan:** fetch recent filings from FMP for every tracked symbol (multi-day lookback), filter big-bank MTN noise, apply 8-K item rules, fetch first **50KB** from SEC EDGAR for content analysis. FMP `finalLink` URLs point at the **primary filing document** (`.htm`). Fetched HTML is cleaned with **XBRL preamble stripping** (form-specific human-readable anchors — 8-K/6-K/10-Q plus 424B prospectus, S-3, 20-F headers — plus namespace residue removal) before regex event detection, reducing false positives from taxonomy text. High-impact **content_rule** paths call the LLM to **confirm** the proposed category before persisting. For high/medium results where `classify_filing` still returned an empty `ai_summary` (rule-only path), the job issues an additional `classify_sec_filing` call with **`hint_category`** set to the rule category so the model uses category-specific extraction instructions; successful backfills merge summary fields and may append `+summary_llm` to `classified_by`. Up to **10,000** cleaned chars may be stored in `filing_content_cache`. Market context is looked up via `security_market_context` before LLM calls when an API key is present.
Filings are queried per distinct `common_stock_symbol` when set, otherwise per preferred `symbol`.
**Dedupe / LLM skip:** before classifying, the job skips URLs **and** filings whose **`accession_number`** (derived from the URL via **`services.edgar_accession`**) already exists — so a row ingested first by **`poll_edgar_rss`** does not trigger a second LLM pass here. Upserts use **`ON CONFLICT (accession_number) WHERE accession_number IS NOT NULL DO UPDATE`** when the accession parses (the DB enforces accession uniqueness via a **partial** unique index, so the conflict clause must repeat the same predicate — SQLAlchemy **`index_where`** on **`pg_insert(...).on_conflict_do_update`**); otherwise **`filing_url`** (legacy URLs with no parseable accession).
**Primary low-latency path** for new filings is **`poll_edgar_rss_2min`** (EDGAR Atom feeds, no FMP listing step). This job remains a **safety net** for anything missed during downtime or edge cases. Classification work is **concurrent** across pending filings (semaphore, 3 parallel) rather than a fixed delay between LLM calls. New **`impact_level='high'`** rows invoke **`schedule_dispatch`** (X) and **`schedule_discord_dispatch`** (Discord) after insert.

### poll_edgar_rss_2min

| | |
|---|---|
| **File** | `backend/jobs/poll_edgar_rss.py` |
| **Service** | `sec_filing_classifier`, `llm_classifier` (post-rule summary path mirrors `classify_sec_filings`) |
| **Data flow** | SEC Atom feeds (8-K, 424B5, 6-K, S-3) → parse CIK + filing URL → match `securities.cik` → `classify_filing` → upsert `sec_filing_classifications` |

Polls **four** EDGAR “current filings” Atom endpoints concurrently. Each Atom entry’s **CIK** and **`filing_url`** (stored per row; FMP path uses a different URL shape for the same filing) come from the **`link` href** pointing at `/Archives/edgar/data/...`; that href is typically the **filing index** page (`…-index.htm`), not the primary document. **`sec_filing_classifier._fetch_filing_text`** detects index pages, extracts the first non-index **`.htm`** document link from the index HTML, and **re-fetches** that URL so rules and the LLM receive actual filing body text (same behavior applies to any caller passing an index URL). The **`id`** element is a SEC URN for the accession number only — if job metrics show successful fetches but **`entries_parsed` stays 0**, the feed shape likely drifted from this expectation. Entries are filtered to CIKs present on `securities.cik` (populate via **`sync_cik_mappings`** or manual data). **Skip set:** already-seen **`filing_url`** *or* existing **`accession_number`** (canonical SEC accession from the URL) — prevents duplicate LLM work when the FMP catch-up job already wrote the row. **Symbol:** when building the CIK→ticker map, the job prefers **`securities.common_stock_symbol`** over the preferred **`symbol`** when present (first row wins per CIK with common-linked rows ordered first), matching FMP **`effective_fmp_symbol`** so both paths upsert the same accession under the same display ticker. New rows run the same classifier stack as the FMP job, with semaphore-bounded concurrency for multiple new filings in one tick. Upserts **`ON CONFLICT (accession_number) WHERE accession_number IS NOT NULL DO UPDATE`** when parseable (same partial-index / **`index_where`** pattern as **`classify_sec_filings`**). **`impact_level='high'`** inserts fire **`schedule_dispatch`** and **`schedule_discord_dispatch`** (same as the FMP SEC classify job). Logs as **`edgar_rss_poll`** in `job_logs`. Does **not** call FMP.

**Historical duplicate rows** (same accession, two URLs, from before accession dedupe): run once from **`backend/`**: **`python -m scripts.dedupe_sec_filings`** (optional **`--dry-run`**). See **`DATA_DICTIONARY.md`** (`sec_filing_classifications`).

### sync_cik_mappings_daily

| | |
|---|---|
| **File** | `backend/jobs/sync_cik_mappings.py` |
| **Service** | — (httpx GET of SEC JSON + SQLAlchemy updates) |
| **Data flow** | `https://www.sec.gov/files/company_tickers.json` → match tickers to `securities.common_stock_symbol` → set `securities.cik` |

One HTTPS GET (~500 KB JSON), then bulk updates for rows whose parent common ticker appears in the SEC file. Idempotent when CIKs already match. Logs as **`sync_cik_mappings`**. Manual trigger: **`POST /api/admin/sync-cik-mappings`** (admin UI: Classification tab). Run once after deploy if `cik` is mostly null.

### fetch_etf_holdings_daily

| | |
|---|---|
| **File** | `backend/jobs/fetch_etf_holdings.py` |
| **Service** | `ishares_service`, `invesco_service`, `first_trust_service` |
| **Data flow** | ETF provider websites → `etf_holdings` table |

Fetches holdings for 5 tracked preferred-stock ETFs using official-site scrapers only. **PFF** is loaded from the iShares website: `ishares_service` first uses **httpx** with a session warmup (HTML product page, then internal JSON `.ajax` + CSV for the snapshot date), with browser-like headers on API calls. If that fails (common on some datacenter IPs), it falls back to **headless Chromium (Playwright)** and optional persisted state at `backend/.ishares_browser_state.json`. Invesco ETFs (PGX, PGF, VRP) and First Trust (FPE) use Playwright-based scrapers.

**iShares proxy support:** `ishares_service` reads `ISHARES_PROXY_MODE` and `ISHARES_PROXY_URL` at runtime (lazy import from `config`). Three modes:
- `off` (default) — direct fetch, existing behavior
- `always` — all httpx and Playwright requests for PFF are routed through the proxy from the start
- `fallback` — tries direct first; if the result has no holdings **and** has errors, retries the full chain (httpx JSON → CSV → Playwright) via proxy

No DB write occurs if holdings come back empty — the guard in `fetch_and_store_etf_holdings_snapshot` protects existing data.

### dedupe_pff_etf_holdings_weekdays

| | |
|---|---|
| **File** | `backend/jobs/dedupe_pff_etf_holdings.py` |
| **Data flow** | Reads `etf_holdings` for `etf_symbol = PFF`, groups rows per `snapshot_date` by canonical preferred ticker (matched: `Security.symbol`; unmatched: `raw_ticker`), deletes extras |

Keeps one row per ticker per snapshot: prefers matched rows (`security_id` set), then higher `market_value`, then lower `id`. Logs as `pff_holdings_dedupe` in `job_logs`. Manual repair: `POST /api/admin/etf-holdings/dedupe-pff` (same logic, blocking response). Admin **System Overview** scheduler table lists this job with standard Pause / Run Now / Edit schedule; **Run (sync)** on that row calls the blocking endpoint for immediate counts.

### scout_news_publishers_daily

| | |
|---|---|
| **File** | `backend/jobs/scout_news_publishers.py` |
| **Service** | `FMPService`, `news_classifier` |
| **Data flow** | FMP general news → `news_publisher_discoveries` table |

Scans the FMP news feed for publisher domains, tracks article counts, and flags unclassified publishers for admin review.
Uses the same distinct FMP symbol list as `fetch_news` (`common_stock_symbol` when set, else preferred `symbol`; see `backend/jobs/fmp_parent_symbols.py`).

### scrape_ipo_listings_daily

| | |
|---|---|
| **File** | `backend/jobs/scrape_ipo_listings.py` |
| **Service** | `quantumonline_service` |
| **Data flow** | QuantumOnline IPO list → detail pages → `securities` table (new entries) |

Logs into QuantumOnline, scrapes the income IPO list, fetches detail pages for new tickers, and inserts them as new securities.

### run_stocksorters (scheduled: `run_stocksorters_daily` + `run_stocksorters_market_hours`)

| | |
|---|---|
| **File** | `backend/jobs/run_stocksorters.py` |
| **Service** | `sorter_engine.run_all_sorters`; `services/sorters/lifecycle.py`, `behavioral.py`, `event_driven.py` |
| **Data flow** | Active securities + prices + `calculated_metrics` + `price_history` / `dividends` / news / SEC as needed → `SorterMatch` list → upsert **`sorter_results`** (deactivate prior active row per security/sorter, insert new) |

**Sorters (current):** **`new_ipo`** (30-day `ipo_date` window). **Behavioral:** `active_buying`, `active_selling`, `range_chop`, `abnormal_price`.

**Buying / selling** — **Hybrid gate:** FMP **`change_pct`** must agree with direction (floor **> ~0.01%**), **volume / `avg_volume_10d` ≥ 0.7**, and **either** (A) **intraday position** in today’s dayHigh–dayLow from **`price_history`** (buying: upper **≥ ~70%** of range; selling: lower **≤ ~30%**) **or** (B) **signed z-score** of **`change_pct`** vs ~**20-day** daily returns from **prior-day** closes (**≥ +1σ** buy, **≤ −1σ** sell). **Ex-div:** add dividend **dollar** amount to **`last`** when ex-date is today or within the prior **3** calendar days. **Confidence** stacks signals (e.g. meaningful **`change_pct`**, **`unusual_z_score`**, volume spike, spread vs 5d average, SMA-20, extreme intraday position). Metadata includes **`gate`**, **`intraday_pos`**, **`day_high` / `day_low`**, **`z_score`**, **`volume_ratio`**, **`signals`**, **`change_pct`**.

**`range_chop`:** last **inside** the **3-trading-day** intraday band from `price_history`, band width **≤ 0.75%**, at least **2** recent days with **high > low**, and **volume ≤ 1.2×** `avg_volume_10d` (query selects **`prices.volume`** for the ratio gate).

**`abnormal_price`:** **≥ 3σ** outlier on **ex-div-adjusted** **`change_pct`** vs ~20d returns (today’s row excluded from the close series used for returns and for self-derived 52w); **52w high/low breaks** from **self-derived** max/min of **prior-day** `price_history.close` (≥ **200** trading days; FMP yearHigh/yearLow not used for gating), with **signed** move and **min ~0.25%** on break days; metadata can include **`our_52w_high` / `our_52w_low`**, **`fmp_high_52w` / `fmp_low_52w`**, **`ex_div_adjusted`**, **`adjusted_change_pct`**, **`div_yield_pct`**, **`reasons`**, **`z_score`**.

**`sorter_engine.run_all_sorters`** **removes** `active_buying`, `active_selling`, and `abnormal_price` for any security that **also** matched **`range_chop`**; **also** removes **`abnormal_price`** when **`active_buying`** or **`active_selling`** matched **unless** **`reasons`** include **`52w_high_break`** or **`52w_low_break`**.

**Event-driven:** `unusual_vol_news`, `unusual_vol_no_news`, `sec_filing_reaction`. No external API calls in the job itself. Logs to **`job_logs`** as **`run_stocksorters`** with `total_matches` and per-sorter counts in `summary`.

**Calibration / QA:** `backend/scripts/backtest_sorters.py` (historical replay; close-based — **z-score** and **vol_ratio** gates align with production; **intraday-position** gate may differ from live dayHigh/dayLow snapshots). `scripts/_show_live_signals.py`, `scripts/_verify_exdiv.py` for spot checks.

### purge_job_logs_daily

| | |
|---|---|
| **File** | `backend/jobs/scheduler.py` (inline) |
| **Service** | `job_log` |
| **Data flow** | Delete `job_logs` rows older than 30 days |

### freshness_monitor_market / freshness_monitor_hourly

| | |
|---|---|
| **File** | `backend/jobs/monitor_data_freshness.py` |
| **Service** | `data_freshness`, `alert_sender` |
| **Data flow** | Check `prices.fetched_at`, `dividends.created_at`, etc. → alert if stale |

Checks data freshness for prices, dividends, benchmarks, and other sources. Sends webhook alerts when data is stale beyond configured thresholds.

### generate_pre_market_report

| | |
|---|---|
| **File** | `backend/jobs/generate_pre_market_report.py` |
| **Service** | `FMPService` (economic calendar, earnings-calendar timing overlay), **`DiscordService`** (optional webhook) |
| **Data flow** | **`dividends`** + **`securities`** (ex-div for today and tomorrow) → **`securities`** (`next_report_date`, `next_eps_estimated` for earnings today/tomorrow, grouped by `common_stock_symbol`) → FMP **`fetch_earnings_calendar`** for **BMO/AMC**-style timing when available → **`price_history`** + **`prices`** (latest completed session volume vs **`avg_volume_10d`**, top 10) → FMP **`fetch_economic_calendar`** filtered to **US** + **HIGH** impact for the report **date** → **`news_articles`** / **`sec_filing_classifications`** (high impact, 24h) → **`ON CONFLICT (report_date)`** upsert **`pre_market_reports`** → optional **`discord_service.post_report_embed`** |

Scheduled **Mon–Fri 7:35 AM** ET (`scheduler.py`, id **`generate_pre_market_report`**). Logs to **`job_logs`** with counts for ex-div today/tomorrow, earnings today/tomorrow, unusual volume, economic events, news/SEC, Discord success, and non-fatal error list. **`FMPEarning.time`** from FMP is parsed into human-readable **Pre-Market** / **After-Hours** when the API returns **`bmo`** / **`amc`** (etc.). Twitter morning tweet remains **Phase 5** (stub / future **`twitter_service`** hook).

### post_twitter_alerts

| | |
|---|---|
| **File** | `backend/jobs/post_twitter_alerts.py` |
| **Service** | `twitter_service` (`tweepy` → Twitter API v2; synchronous `create_tweet` call wrapped in `asyncio.to_thread`) |
| **Entry points** | **`dispatch_high_impact_event(event_type, event_id)`** (shared post-path), **`schedule_dispatch(event_type, event_id)`** (fire-and-forget trigger), **`post_twitter_alerts()`** (safety-net poller) |
| **Data flow** | **Trigger path:** `classify_news` / `classify_sec_filings` / `poll_edgar_rss` commit → `schedule_dispatch` → `dispatch_high_impact_event` → `twitter_service.post_tweet` → `twitter_post_log`. **Poller path:** `NOT EXISTS` scan of `news_articles` / `sec_filing_classifications` vs `twitter_post_log` within lookback window → dispatcher per row. Wrapper **`run_scheduled_post_twitter_alerts`** in `scheduler.py` records **`job_logs`** with `tweets_sent / tweets_skipped_dedup / tweets_skipped_cap / tweets_failed`. |

Scheduled APScheduler id **`post_twitter_alerts`** (cron minute `TWITTER_POST_CRON_MINUTE`, default `*/10`, Eastern tz). Manual run: Admin → System Overview → **Run Now** on that row, or `POST /api/admin/scheduler/jobs/post_twitter_alerts/trigger`. Requires **`tweepy`** in `requirements.txt` and all **`TWITTER_*`** env vars (`docs/ENV_REFERENCE.md`).

**Knobs** (see `config.py` / `docs/ENV_REFERENCE.md`):

* **`TWITTER_DAILY_CAP`** (default **50**) — dispatcher refuses the X call once `twitter_post_log.status='sent'` in the last 24h reaches this number; outcome is `"cap"`.
* **`TWITTER_POST_MAX_LOOKBACK_HOURS`** (default **24**, range 1–168) — how far back the safety-net poller scans for unposted high-impact events.
* **`TWITTER_POST_CRON_MINUTE`** (default **`*/10`**) — APScheduler cron-minute expression for the safety-net poller.

**Why hybrid:** the unique constraint on `twitter_post_log(event_type, event_id)` is the correctness backstop against duplicates. Whichever of the two paths (real-time trigger or safety-net poller) commits first wins; the loser sees the row already present, or catches an `IntegrityError` on commit and returns `"dedup"`.

### post_discord_alerts

| | |
|---|---|
| **File** | `backend/jobs/post_discord_alerts.py` |
| **Service** | `discord_service` (`httpx` webhook POST) |
| **Entry points** | **`dispatch_high_impact_discord_event(event_type, event_id)`**, **`schedule_discord_dispatch(event_type, event_id)`**, **`post_discord_alerts()`** (safety-net poller) |
| **Data flow** | **Trigger path:** classifier commits → `schedule_discord_dispatch` → `dispatch_high_impact_discord_event` → `discord_service.post_alert_embed` → `discord_post_log`. **Poller path:** `NOT EXISTS` scan vs `discord_post_log` within **`DISCORD_ALERT_MAX_LOOKBACK_HOURS`** → same dispatcher. Wrapper **`run_scheduled_post_discord_alerts`** in `scheduler.py` records **`job_logs`** as **`post_discord_alerts`**. |

Scheduled APScheduler id **`post_discord_alerts`** when **`DISCORD_WEBHOOK_ALERTS`** is set (cron minute **`DISCORD_ALERT_CRON_MINUTE`**, default **`*/5`**, Eastern tz). Requires migration **`discord_post_log`**. Env knobs: **`docs/ENV_REFERENCE.md`**.

### fmp_parent_symbols (shared FMP ticker list)

| | |
|---|---|
| **File** | `backend/jobs/fmp_parent_symbols.py` |
| **Purpose** | `load_fmp_query_symbols()` returns distinct tickers for FMP news and SEC filing jobs: use `common_stock_symbol` when present, otherwise the preferred `symbol`. Values are normalized with `FMPService._primary_fmp_symbol` so preferred tickers match FMP (e.g. `PRIFpJ` → `PRIF-PJ`). |
| **Used by** | `fetch_news.py`, `scout_news_publishers.py`, `classify_sec_filings.py` (FMP symbol list). **`poll_edgar_rss.py`** does not call this helper — it matches filings by **`securities.cik`** after CIK backfill. |

**Local QA:** `python scripts/test.py` from `backend/` (requires `DATABASE_URL`, `FMP_API_KEY`) prints FMP news and SEC results for active securities with NULL common.

---

## Services

All service modules live in `backend/services/`. They are used by both scheduled jobs and API route handlers.

### External API Clients

| Service | File | External API | Purpose |
|---------|------|-------------|---------|
| **FMPService** | `fmp_service.py` | FMP Cloud (`financialmodelingprep.com`) | Prices, dividends, earnings, news, SEC filings, economic calendar, company profiles. **Not used for ETF holdings** (those come from iShares / Invesco / First Trust scrapers in `fetch_etf_holdings.py`). News requests normalize tickers via `_primary_fmp_symbol` (e.g. `PRIFpJ` → `PRIF-PJ`). SEC filing search by symbol uses the same normalization. **Stock news** `publishedDate` strings without an offset are parsed as **America/New_York** then stored UTC; numeric epochs use UTC. |
| **FredService** | `fred_service.py` | FRED (`api.stlouisfed.org`) | Benchmark rates: SOFR, SOFR3M, Treasury 5Y/10Y, 3-month T-bill |
| **YahooFinanceService** | `yahoo_service.py` | Yahoo Finance (via `yahooquery`) | Fallback price provider for symbols missing from FMP |

### Classification Services

| Service | File | Purpose |
|---------|------|---------|
| **llm_classifier** | `llm_classifier.py` | Multi-provider LLM classification (Groq, DeepSeek, Together, OpenAI). Classifies news articles and SEC filings; `max_tokens` increased to 700; outputs `ai_summary`, `trader_action`, `common_price_impact`, `preferred_price_impact` in addition to impact level and category. News canonical categories include **`earnings_date_announcement`** (calendar / IR scheduling only, always **low**) vs **`earnings_coverage`** (actual reported results or transcripts, **medium** when material). **High** / **medium** definitions require plausible price impact on common and/or preferreds. **`redemption_notice`** category instructions require **exact** stated redemption amounts from the article (base per share, accrued dividends, total per share)—not substitution with par from **`market_context`**. Prompts include up to **8000** chars of article or filing text. Accepts optional `market_context` and **`hint_category`** (category-specific extraction block). |
| **keyword_prefilter** | `keyword_prefilter.py` | Zero-cost gating before LLM. **Noise** regex blocklist (class actions, law-firm spam). **Earnings date announcement** regex blocklist: “will report Q1 earnings on …”, “conference call to discuss results”, etc. — sets **`matched_categories`** to **`earnings_date_announcement`**, **`keyword_score=0`**, no LLM. Otherwise scores articles on high (3pt), medium (2pt), edge (1pt) tiers. Score >= 3 triggers LLM queue at fetch time; below is **`impact_level='low'`**, **`classified_by='keyword_only'`**. |
| **news_classifier** | `news_classifier.py` | Maps publisher domains to section slugs (`seekingalpha`, `press_releases`, `analysis`, `youtube`, `other`). |
| **sec_filing_classifier** | `sec_filing_classifier.py` | Multi-stage SEC filing pipeline: big-bank MTN filter → content fetch from EDGAR (first 50KB, 10K cleaned chars) → 8-K item rules → keyword content rules → LLM for ambiguous cases. Returns `filing_content`, `ai_summary`, `trader_action`, `common_price_impact`, `preferred_price_impact`. |
| **article_fetcher** | `article_fetcher.py` | Detects press-release wire sources (BusinessWire, PRNewswire, GlobeNewswire, AccessWire, Cision/PRWeb) and fetches + strips article content via httpx. Returns first **8,000** clean chars (captures redemption and other detail sections that appear late in releases). **`fetch_news`** does **not** populate `article_content`; **`classify_news`** calls this when `article_content` is **NULL** before the LLM (and persists the result). Admin/backfill flows may also invoke it when re-running classification. |
| **security_market_context** | `security_market_context.py` | Builds LLM market context blocks for affected securities: last price, par, coupon, accrued dividend, 52-week range, EPS surprise, distress flag. Appends a comprehensive event-benchmark table (redemption, dividend suspension, bankruptcy, credit downgrade, tender offer, going-private merger, earnings, new issuance, credit upgrade) to guide the LLM's price impact estimates. Exposes `get_market_context_for_symbols()` and `get_market_context_for_single_symbol()`. |

### Web Scraping Services

| Service | File | Target | Method |
|---------|------|--------|--------|
| **ishares_service** | `ishares_service.py` | iShares (PFF) | httpx: session warmup + JSON `.ajax` primary, CSV fallback; Playwright if HTTP blocked. Proxy support via `ISHARES_PROXY_MODE` / `ISHARES_PROXY_URL` (off/always/fallback). |
| **invesco_service** | `invesco_service.py` | Invesco ETFs | Playwright headless browser + CSV download |
| **first_trust_service** | `first_trust_service.py` | First Trust ETFs | Playwright headless browser + HTML table parsing |
| **quantumonline_service** | `quantumonline_service.py` | QuantumOnline | httpx session with login cookies + HTML scraping |

### Infrastructure Services

| Service | File | Purpose |
|---------|------|---------|
| **api_cache** | `api_cache.py` | Redis-based API response caching. Key prefixes include `api:securities:list`, `api:securities:detail`, `api:calendar:economic:*`, `api:economic-calendar:upcoming`, and `api:stock-chart:*`. Provides `get_json`, `set_json`, `delete_pattern`, and cache invalidation helpers. |
| **circuit_breaker** | `circuit_breaker.py` | Circuit breaker pattern for external API calls. States: closed → open (after N failures) → half_open (after cooldown). Prevents cascading failures. |
| **retry** | `retry.py` | Generic async retry with configurable backoff delays and retryable exception types. Used by scheduler job wrappers. |
| **alert_sender** | `alert_sender.py` | Sends operational alerts via webhook (`ALERT_WEBHOOK_URL`). Used by freshness monitor and job failure handlers. |
| **email_service** | `email_service.py` | Provider-abstracted email sender (Resend). Graceful degradation to log-only mode when `RESEND_API_KEY` absent. Injects RFC 8058 `List-Unsubscribe` headers. Used by auth/alert jobs and the public **`POST /api/contact`** handler (contact form → business inbox). |
| **email_templates** | `email_templates.py` | Jinja2-based HTML email template rendering with automatic plain-text fallback. Templates in `backend/templates/emails/`. |
| **twitter_service** | `twitter_service.py` | Twitter/X API v2 client via **`tweepy.Client`**. `post_tweet()` is `async` and wraps the synchronous `create_tweet` call in **`asyncio.to_thread`** so dispatches fired from classifier jobs never stall the FastAPI event loop on the X round-trip. No-op when any `TWITTER_*` credential is missing. Used by **`post_twitter_alerts.dispatch_high_impact_event`** (shared post-path for both the real-time trigger and the safety-net poller). |
| **discord_service** | `discord_service.py` | Discord **incoming webhook** client via **`httpx`** (no bot token). **`post_report_embed`** posts the daily pre-market summary when **`DISCORD_WEBHOOK_REPORTS`** is set; **`post_alert_embed`** posts high-impact news/SEC embeds when **`DISCORD_WEBHOOK_ALERTS`** is set (driven by **`schedule_discord_dispatch`** + **`post_discord_alerts`**). No-op when the relevant webhook URL env var is unset. See **`docs/ENV_REFERENCE.md`**. |
| **data_freshness** | `data_freshness.py` | Checks staleness of prices, dividends, benchmarks, and other data sources against configurable thresholds. Market-hours aware. |
| **health** | `health.py` | Aggregated health check: tests PostgreSQL and Redis connectivity. Returns status for the `/health` endpoint. |
| **job_log** | `job_log.py` | Async database-backed job execution logger. Records to `job_logs` table with fallback to local JSONL file. Provides `record()`, `record_nowait()`, and `purge_old()`. |
| **grouping** | `grouping.py` | Builds SQLAlchemy grouping expressions for the Groups page. Supports 9 dimensions: sector, gics_industry, security_type, fi_type, rate_type, seniority, exchange, sp_rating_bucket, benchmark_type. |
| **sorter_engine** | `sorter_engine.py` | Stocksorter registry and `run_all_sorters` orchestration; **mutual exclusion:** drops `active_buying` / `active_selling` / `abnormal_price` for securities in `range_chop`; drops redundant `abnormal_price` when `active_buying` / `active_selling` matched unless metadata **`reasons`** include a **52w** break; upserts `sorter_results`. |
| **sorters / lifecycle** | `sorters/lifecycle.py` | **`evaluate_new_ipo`** (30-day IPO window). |
| **sorters / behavioral** | `sorters/behavioral.py` | `active_buying`, `active_selling`, `range_chop`, `abnormal_price`; hybrid intraday-position **or** signed z gate + vol floor for buying/selling; `range_chop` tight band + low volume; `abnormal_price` ≥3σ on ex-div-adjusted change, self-derived prior-day 52w + ex-div yield back-out. |
| **sorters / event_driven** | `sorters/event_driven.py` | `unusual_vol_news`, `unusual_vol_no_news`, `sec_filing_reaction`. |

