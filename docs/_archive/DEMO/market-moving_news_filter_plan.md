---
name: Market-Moving News Filter
overview: Add an LLM-powered "Market-Moving News Filter" feature that classifies news articles and SEC filings by impact level (High/Medium/Low) for preferred stock, baby bond, and ETD traders -- spanning backend classification pipeline, database schema changes, API enhancements, and frontend UI with filter toggles, color badges, and "why flagged" tooltips.
todos:
  - id: phase1-keyword
    content: "Phase 1 (39.1-39.3): Keyword pre-filter engine -- create keyword_prefilter.py, integrate into fetch_news.py, verify on live data"
    status: completed
  - id: phase2-schema
    content: "Phase 2 (39.4-39.6): Database schema -- add impact classification columns to news_articles, Alembic migration, update fetch job to store keyword results"
    status: completed
  - id: phase3-llm
    content: "Phase 3 (39.7-39.10): LLM classification service -- create llm_classifier.py with Groq/DeepSeek support, prompt templates, JSON parsing, tests"
    status: completed
  - id: phase4-pipeline
    content: "Phase 4 (39.11-39.14): Classification pipeline job -- create classify_news.py, scheduler registration, admin trigger, end-to-end test"
    status: completed
  - id: phase5-api
    content: "Phase 5 (39.15-39.18): API enhancements -- add impact filter to GET /api/news, create /api/news/market-moving endpoint, test"
    status: completed
  - id: phase6-news-ui
    content: "Phase 6 (39.19-39.24): News page frontend -- Market-Moving toggle, impact badges, Why Flagged tooltips, affected tickers, overview card, polish"
    status: completed
  - id: phase7-security
    content: "Phase 7 (39.25-39.26): Security detail page -- Market-Moving News subsection, SEC filing placeholder"
    status: completed
  - id: phase8-chart-markers
    content: "Phase 8 (39.27-39.32): Price chart event markers -- API endpoint for chart markers, PriceChart marker rendering, tooltip popover on click, date alignment, multi-event handling, polish"
    status: completed
  - id: phase9-homepage
    content: "Phase 9 (39.33-39.34): Homepage -- Market-Moving Alerts widget, badges on Latest News"
    status: completed
  - id: phase10-sec
    content: "Phase 10 (39.35-39.39): SEC filing classification -- 8-K item parser, DB table, classification job, API+UI updates, content-rule engine with SEC fetch"
    status: completed
  - id: phase11-admin
    content: "Phase 11 (39.40-39.42): Admin tools -- classification stats, manual override, audit log"
    status: pending
  - id: phase12-alerts
    content: "Phase 12 (39.43-39.45): Email/SMS alerts -- preferences model, dispatch job, settings UI (future)"
    status: pending
isProject: false
---

# Market-Moving News Filter -- Implementation Plan

This feature adds intelligent, LLM-powered classification to the existing news and SEC filings pipeline so income-focused traders can instantly spot dividend cuts, redemptions, credit downgrades, and other market-moving events for preferred stocks, baby bonds, and ETDs.

---

## Current State

- **News**: FMP stock news fetched every 5 min, stored in `news_articles` table, classified only by publisher section (SeekingAlpha, Press Releases, etc.). No relevance/impact scoring.
- **SEC Filings**: Fetched live from FMP on demand via `GET /api/edgar/filings`. No DB storage, no classification.
- **Frontend**: News page has section tabs and symbol filter. Security detail page shows 5 news + 5 filings previews. Homepage shows 10 latest news items.
- **Key files**:
  - [backend/models/news_article.py](backend/models/news_article.py) -- `NewsArticle` model
  - [backend/jobs/fetch_news.py](backend/jobs/fetch_news.py) -- news ingestion job
  - [backend/services/news_classifier.py](backend/services/news_classifier.py) -- publisher section classifier
  - [backend/routers/news.py](backend/routers/news.py) -- `GET /api/news` endpoint
  - [backend/routers/edgar.py](backend/routers/edgar.py) -- `GET /api/edgar/filings` endpoint
  - [frontend/src/app/news/page.tsx](frontend/src/app/news/page.tsx) -- news page UI

---

## Architecture Overview

```mermaid
flowchart TD
    subgraph ingestion [Ingestion Layer]
        FMP[FMP News API] -->|every 5 min| FetchJob[fetch_news.py]
        FMP2[FMP SEC Filings API] -->|on demand| EdgarRouter[edgar.py]
    end

    subgraph classification [Classification Pipeline]
        FetchJob --> KWFilter[Keyword Pre-Filter]
        KWFilter -->|passes threshold| LLMClassify[LLM Classifier]
        KWFilter -->|no keywords| SkipLLM[impact_level = low]
        LLMClassify --> StoreScore[Store in DB]
        SkipLLM --> StoreScore
    end

    subgraph storage [Storage]
        StoreScore --> NewsDB[news_articles table + new columns]
    end

    subgraph api [API Layer]
        NewsDB --> NewsAPI[GET /api/news + impact filter]
        NewsDB --> SecurityAPI[GET /api/securities/symbol + flagged news]
    end

    subgraph frontend [Frontend]
        NewsAPI --> NewsPage[News Page + Market-Moving toggle]
        NewsAPI --> HomePage[Homepage + flagged badge]
        SecurityAPI --> SecurityPage[Security Detail + flagged section]
        NewsAPI -->|chart-markers endpoint| PriceChart[Price Chart + event markers]
    end
```



---

## Milestone 39: Market-Moving News Filter

### Phase 1: Keyword Pre-Filter Engine (backend only, no LLM yet)

**39.1** Create `backend/services/keyword_prefilter.py`

- Define `KEYWORD_CATEGORIES` dict mapping category names to keyword lists:
  - `dividend_action`: redeem, redemption, call, called, callable, dividend suspend, dividend cut, dividend defer, deferral, arrears, dividend resume, dividend resumption, omit, omitted, distribution suspend
  - `credit_event`: downgrade, upgrade, credit watch, creditwatch, outlook negative, outlook positive, rating change, Moody, Fitch, S&P
  - `restructuring`: bankruptcy, chapter 11, distress, restructur, reorganiz, liquidat, impair, write-down, writedown
  - `tender_exchange`: tender offer, exchange offer, consent solicitation
  - `capital_action`: new issuance, shelf registration, preferred stock offering, baby bond offering, convertible offering, ATM offering
  - `earnings_coverage`: fixed charge coverage, fixed-charge, dividend coverage, interest coverage, earnings report, EPS miss, EPS beat, revenue miss, revenue beat
  - `regulatory`: FDIC, OCC, Fed enforcement, cease and desist, capital requirement, capital ratio, tier 1, CET1
  - `series_specific`: Series [A-Z], preferred stock, baby bond, exchange-traded debt, ETD, senior note, junior subordinated, trust preferred, depositary share
- Define `prefilter_article(headline: str, summary: str | None) -> dict` returning `{"matched": bool, "matched_categories": list[str], "matched_keywords": list[str], "keyword_score": int}`
- Score: 3 points per high-impact category match, 2 per medium, 1 per edge; `keyword_score >= 3` means "send to LLM"
- Unit tests in `backend/tests/test_keyword_prefilter.py` with 10+ headline examples

**39.2** Integrate keyword pre-filter into `fetch_news.py`

- After building the `rows` list (line ~126), call `prefilter_article(headline, summary)` for each row
- Add `keyword_score`, `matched_categories`, `matched_keywords` to each row dict
- Log counts: `N of M articles passed keyword pre-filter`
- No DB changes yet -- just compute and log

**39.3** Verify keyword pre-filter on live data

- Run news fetch via admin panel (`POST /api/admin/news/fetch`)
- Check logs: confirm reasonable hit rate (expect 5-20% of articles to pass threshold)
- Tune keyword list if needed (too many false positives or too few hits)

### Phase 2: Database Schema for Impact Classification

**39.4** Add impact columns to `NewsArticle` model

- New columns on `news_articles` table:
  - `impact_level` VARCHAR(10) nullable -- 'high', 'medium', 'low', null (unclassified)
  - `impact_category` VARCHAR(100) nullable -- e.g. 'dividend_suspension', 'redemption_notice', 'credit_downgrade'
  - `impact_reason` TEXT nullable -- one-sentence LLM explanation
  - `affected_preferred_tickers` ARRAY(String) nullable -- specific preferred/ETD tickers affected
  - `expected_price_move` VARCHAR(50) nullable -- e.g. '+3-5%', '-5-10%', 'neutral'
  - `keyword_score` INTEGER nullable default 0
  - `matched_categories` ARRAY(String) nullable
  - `classified_at` TIMESTAMPTZ nullable
  - `classified_by` VARCHAR(50) nullable -- 'keyword_only', 'llm_groq', 'llm_deepseek', 'manual'
- Add index on `impact_level`
- Add index on `classified_at`

**39.5** Create Alembic migration for new columns

- `alembic revision --autogenerate -m "add_news_impact_classification_columns"`
- Run migration, verify columns exist

**39.6** Update `fetch_news.py` to store keyword pre-filter results

- On upsert, include `keyword_score`, `matched_categories` in the row dict
- Set `classified_by = 'keyword_only'` and `classified_at = now()` for keyword-only rows
- Articles with `keyword_score < 3` get `impact_level = 'low'`, `classified_by = 'keyword_only'`
- Articles with `keyword_score >= 3` get `impact_level = null` (awaiting LLM), `classified_by = null`

### Phase 3: LLM Classification Service

**39.7** Create `backend/services/llm_classifier.py` -- LLM client abstraction

- Support multiple providers via env var `LLM_PROVIDER` (default: `groq`)
- Supported providers: `groq`, `deepseek`, `together`, `openai`
- Env vars: `LLM_API_KEY`, `LLM_MODEL` (defaults per provider: `groq` -> `llama-3.3-70b-versatile`, `deepseek` -> `deepseek-chat`, `together` -> `meta-llama/Llama-3.3-70B-Instruct-Turbo`)
- Single async function: `classify_article(headline: str, summary: str | None, matched_categories: list[str]) -> LLMClassificationResult`
- Uses `httpx.AsyncClient` (already in requirements.txt) for API calls
- Retry with exponential backoff (3 attempts, 1s/2s/4s)
- Timeout: 15 seconds per request

**39.8** Define LLM prompt templates

- **News/PR prompt**: System role is "preferred stock / baby bond / ETD trader focused on income safety". User message includes headline, summary (truncated to 500 chars), and matched keyword categories. Request JSON output with fields: `impact_level`, `impact_category`, `affected_tickers`, `expected_price_move`, `reason`
- **SEC filing prompt**: Similar but tuned for filing form types (8-K items, 10-K risk factors). Include form type and filing description in the prompt
- **Combined fallback prompt**: For edge cases where article type is ambiguous
- Store prompts as string constants in `llm_classifier.py` (not external files)

**39.9** Define `LLMClassificationResult` dataclass

- Fields: `impact_level` (high/medium/low), `impact_category` (str), `affected_tickers` (list[str]), `expected_price_move` (str), `reason` (str), `raw_response` (str), `model_used` (str), `tokens_used` (int | None), `latency_ms` (int)
- Parse JSON from LLM response with fallback handling for malformed output
- If JSON parse fails, set `impact_level = 'medium'` and `reason = 'LLM response unparseable'`

**39.10** Unit tests for LLM classifier

- Mock HTTP responses for Groq/DeepSeek
- Test JSON parsing with valid, malformed, and empty responses
- Test retry logic
- Test prompt construction with various headline/summary lengths

### Phase 4: Classification Pipeline Job

**39.11** Create `backend/jobs/classify_news.py`

- Async job: query `news_articles` where `keyword_score >= 3 AND impact_level IS NULL AND classified_at IS NULL`
- Process in batches of 10 (to manage rate limits)
- For each article: call `classify_article()`, update DB row with result
- Set `classified_at = now()`, `classified_by = 'llm_{provider}'`
- Rate limit: 1 second between LLM calls (configurable)
- Log: `Classified N articles: H high, M medium, L low, E errors`
- Return `ClassifyNewsResult` dataclass with counts

**39.12** Register classification job in scheduler

- Add to `scheduler.py`: run `classify_unprocessed_news` every 5 min (offset from news fetch by 2 min)
- Guard with `LLM_API_KEY` env var check (skip if not configured)
- Add `run_scheduled_news_classify()` wrapper function following existing pattern

**39.13** Add admin panel trigger for classification

- `POST /api/admin/news/classify` -- runs classification job once
- Shows result panel: articles_processed, high, medium, low, errors, avg_latency_ms, tokens_used
- "Run Classification" button in Admin News section

**39.14** Test classification pipeline end-to-end

- Seed 5 test articles with known high-impact headlines (e.g., "XYZ Corp Suspends Preferred Dividend")
- Run classification job
- Verify DB has correct `impact_level`, `impact_category`, `reason` for each
- Verify low-keyword articles were skipped (not sent to LLM)

### Phase 5: API Enhancements

**39.15** Add `impact_level` filter to `GET /api/news`

- New query param: `impact` (optional, values: `high`, `medium`, `low`, `high,medium`)
- New query param: `market_moving` (optional bool, shortcut for `impact=high,medium`)
- Include impact fields in `NewsItemResponse`: `impact_level`, `impact_category`, `impact_reason`, `affected_preferred_tickers`, `expected_price_move`

**39.16** Create `GET /api/news/market-moving` convenience endpoint

- Returns only high + medium impact articles, most recent first
- Default limit: 20, max: 100
- Supports `symbol` filter
- Used by homepage and security detail page for "Market-Moving" widgets

**39.17** Add impact fields to `GET /api/edgar/filings` response

- For now, return null impact fields (SEC filing classification comes in Phase 7)
- Add `impact_level`, `impact_category`, `impact_reason` to `FilingItemResponse`

**39.18** Test API endpoints

- Test `GET /api/news?market_moving=true` returns only classified articles
- Test `GET /api/news?impact=high` returns only high-impact articles
- Test `GET /api/news/market-moving?symbol=ABR` returns filtered results
- Test backward compatibility: existing calls without impact params still work

### Phase 6: Frontend -- News Page Enhancements

**39.19** Add "Market-Moving Only" toggle to news page header

- Toggle button next to the symbol filter input
- When active: adds `market_moving=true` to all API calls
- Persists in URL params (`?market_moving=true`) for shareability
- Toggle styling: flame icon when active, muted when off

**39.20** Add impact badges to article cards

- Color-coded badge before the headline:
  - High: red/orange badge with flame icon -- "Dividend Cut", "Redemption", "Downgrade"
  - Medium: amber badge -- "Earnings Impact", "New Issuance", "Activist Filing"
  - Low/null: no badge (as today)
- Badge text = `impact_category` formatted for display (snake_case to Title Case)

**39.21** Add "Why Flagged?" tooltip to impact badges

- Hover or click on badge shows tooltip with:
  - `impact_reason` (one-sentence LLM explanation)
  - `expected_price_move` (e.g., "-3-5%")
  - `affected_preferred_tickers` as clickable chips
- Use a simple CSS tooltip or a small popover component

**39.22** Add affected preferred ticker chips below flagged articles

- Show `affected_preferred_tickers` as additional PFD/ETD chips (separate from `related_securities`)
- Highlighted with a subtle border to distinguish from generic related securities
- Clickable, linking to `/security/{symbol}`

**39.23** Add "Market-Moving" section card to overview grid

- New section card at the top of the overview grid (full width, above the 2x2 publisher grid)
- Shows the 10 most recent high + medium impact articles
- Red/amber accent color, "Market-Moving" header
- "View All" links to full section view with `market_moving=true`

**39.24** Style polish and responsive layout

- Ensure badges don't overflow on mobile
- Dark mode badge colors tested
- Loading skeleton includes badge placeholder

### Phase 7: Security Detail Page Integration

**39.25** Add "Market-Moving News" subsection to security detail page

- Below existing News section (or replace it if market-moving articles exist)
- Query: `GET /api/news/market-moving?symbol={symbol}&limit=5`
- Show impact badges, reason tooltips, and affected tickers
- If no market-moving news, show "No flagged news" with a muted message and fall back to general news

**39.26** Add impact indicators to SEC filings section on security detail

- For now: visual placeholder ("Classification coming soon" badge on filings section)
- Prepare the UI component for when SEC filing classification is added

### Phase 8: Price Chart Event Markers

Overlay high-impact market-moving news directly on the TradingView Lightweight Charts price chart in the Security Detail page. When a trader looks at BWpA's chart and sees a red circle on a specific date, they instantly understand *why* the price dropped -- a downgrade, dividend cut, or restructuring headline is one click away.

**Technical foundation**: Lightweight Charts v5 `setMarkers()` API on `ISeriesApi` places colored shapes (circle, square, arrowUp, arrowDown) at specific `time` values above or below bars with a short text label. The current `PriceChart.tsx` component ([frontend/src/components/PriceChart.tsx](frontend/src/components/PriceChart.tsx)) already holds refs to the candlestick and line series.

**39.27** Create `GET /api/news/chart-markers` backend endpoint

- New endpoint in [backend/routers/news.py](backend/routers/news.py)
- Params: `symbol` (required), `from_date` (optional ISO date), `to_date` (optional ISO date)
- Resolves preferred ticker to common stock symbol (reuse `_resolve_symbol_filter`)
- Queries `news_articles` WHERE `impact_level = 'high'` AND `tagged_symbols` contains the resolved symbol AND `published_at` between from/to dates
- Also queries articles where `affected_preferred_tickers` contains the exact preferred ticker
- Returns lightweight response (no pagination needed, expect 0-20 results per chart range):

```json
{
  "markers": [
    {
      "date": "2026-03-05",
      "impact_level": "high",
      "impact_category": "credit_downgrade",
      "headline": "As Losses Endure, Babcock & Wilcox Has A Dilution And Cash Flow Problem (Downgrade)",
      "reason": "Analyst downgrade citing ongoing losses and cash flow issues, directly threatening preferred dividend coverage",
      "expected_price_move": "-3-5%",
      "source_url": "https://...",
      "source_name": "seekingalpha.com",
      "article_id": 12345,
      "affected_tickers": ["BWpA"]
    }
  ]
}
```

- Date field: extract date-only from `published_at` (truncate to YYYY-MM-DD) so it aligns with daily candle bars
- If multiple articles on the same date: return all (frontend will stack or merge)
- Cache-Control: 120s

**39.28** Update `PriceChart.tsx` to accept and render news markers

- Add new prop: `newsMarkers?: ChartNewsMarker[]` (array of objects with `date`, `impact_category`, `headline`, `reason`, etc.)
- Map category to marker appearance:
  - `dividend_suspension` / `dividend_cut` / `dividend_deferral`: red circle, label "D"
  - `redemption_notice` / `call_notice`: orange circle, label "R"
  - `credit_downgrade`: red circle, label "CrD" (down arrow shape)
  - `credit_upgrade`: green circle, label "CrU" (up arrow shape)
  - `bankruptcy` / `restructuring`: red square, label "!"
  - `tender_offer` / `exchange_offer`: blue circle, label "T"
  - `new_issuance`: amber circle, label "N"
  - All other high-impact: red circle, label "!"
- Position: `aboveBar` for all markers
- When multiple articles share the same date, use a single marker with a count badge (e.g., label "2!" for 2 events)
- Call `candleSeriesRef.current.setMarkers(markers)` after setting candle data (markers must be set after `setData`)
- Also set on `lineSeriesRef` so markers appear in both chart modes

**39.29** Fetch markers in Security Detail page and pass to PriceChart

- In [frontend/src/app/security/[symbol]/page.tsx](frontend/src/app/security/[symbol]/page.tsx), add a `useEffect` that calls `GET /api/news/chart-markers?symbol={symbol}` when the page loads
- Pass from/to date params matching the chart's selected range (1M, 3M, 1Y, etc.)
- Re-fetch when the user changes the time range
- Pass the result as `newsMarkers` prop to `<PriceChart>`
- Handle loading/error gracefully: if markers fail to load, chart still renders normally without markers

**39.30** Add click-to-reveal tooltip/popover for marker details

- When user clicks on a candle that has a marker, show a popover/floating card anchored near the click position containing:
  - Impact badge (same color styling as news page badges)
  - Full headline (clickable link to `source_url`)
  - One-line reason from LLM
  - Expected price move
  - Affected preferred tickers as clickable chips (link to `/security/{ticker}`)
  - "View in News" link to `/news?symbol={symbol}`
- If multiple articles on the same date, show a stacked list in the popover
- Popover dismisses on click outside or Escape key
- Implementation: use Lightweight Charts `subscribeCrosshairMove` (already wired up) to detect when hovering over a marker date, then show a small React-rendered tooltip positioned via CSS `absolute`/`fixed`

**39.31** Handle edge cases

- **Weekend/holiday articles**: News published on Saturday/Sunday has no matching candle bar. Snap the marker date to the next trading day (Monday) that has a candle in the data. Backend approach: return the raw `published_at` date; frontend snaps to nearest available candle date from the loaded data
- **Multiple articles same date**: Merge into single marker with count label; popover shows all articles in a scrollable list
- **Articles outside chart range**: Backend already filters by `from_date`/`to_date`, so no extra handling needed
- **No markers**: If API returns empty array, `setMarkers([])` clears any previous markers -- chart looks exactly as before
- **Chart type switching**: Markers must be re-applied when toggling between candlestick and line mode (set on whichever series is currently visible)

**39.32** Visual polish and testing

- Ensure markers don't overlap with OHLCV hover legend
- Test with BWpA (known high-impact article), verify marker appears on correct date
- Test with a stock that has no flagged news -- verify clean chart with no markers
- Test range changes (1M -> 1Y) -- markers should reload for the new range
- Test dark mode marker colors for visibility against dark background
- Ensure mobile: markers are still visible on small screens; popover doesn't overflow viewport

### Phase 9: Homepage Integration

**39.33** Add "Market-Moving Alerts" widget to homepage

- New widget in Row 6 (next to or replacing Latest News)
- Shows 5 most recent high-impact articles with badges and reason
- If no high-impact articles in last 24h, show top 5 medium-impact
- "View All" links to `/news?market_moving=true`

**39.34** Update existing "Latest News" widget

- Add subtle impact badges to articles that have been classified
- No other changes to layout

### Phase 10: SEC Filing Classification ✅ COMPLETED

**39.35** Create `backend/services/sec_filing_classifier.py`

Full content-aware classification pipeline with three layers:

**Layer 1 — Big-bank MTN blocklist (zero cost)**

- `_BIG_BANK_MTN_CIKS`: frozenset of 16 known MTN-program CIK numbers (Citi, BAC, JPM, GS, MS, WFC, Barclays, Deutsche Bank, UBS, BNP, Nomura, etc.)
- `_MTN_URL_RE`: regex matching Donnelley Financial / Toppan Merrill filing-agent URLs and generic `form424b2.htm` filenames
- `_is_big_bank_mtn(cik, url)`: fires if either signal matches → classify `low/structured_note`, no HTTP, no LLM

**Layer 2 — SEC content fetch + keyword rules (~85% of cases, zero LLM cost)**

- `_fetch_filing_text(url)`: Range request fetching first 12KB of filing HTML, strips iXBRL/XML tags, decodes HTML entities, returns up to 4000 chars of cleaned text
- SEC fair-use respected: 10 req/sec max; actual job rate is far lower
- *424B content rules** (applied to fetched text):
  - `preferred_issuance` HIGH: "depositary shares", "non-cumulative perpetual preferred", "liquidation preference per share"
  - `listed_notes` HIGH: "notes due YYYY" + exchange listing mention (Nasdaq/NYSE)
  - `unlisted_notes` LOW: "InterNotes", "notes will not be listed"
  - `common_equity_offering` MEDIUM: "common stock" / "ordinary shares" offering
  - `merger_proxy` LOW: "joint proxy statement", "supplement to the...proxy"
  - `structured_note` LOW: "global medium-term note", "covered bond", AT&T-style global notes
- **Event rules** for 8-K Item 8.01 / 6-K (applied after item-number extraction):
  - `dividend_suspension` HIGH: dividend suspended/deferred/omitted on preferred series
  - `redemption_notice` HIGH: "elected to redeem all outstanding", "$25 liquidation preference", "full redemption and exchange"
  - `preferred_conversion` HIGH: preferred shares converted to common (also fires on Item 3.03 + conversion language)
  - `preferred_delisting` HIGH: voluntary delisting from NYSE/Nasdaq
  - `tender_offer_preferred` HIGH: tender offer or repurchase program for preferred stock
  - `going_private_merger` HIGH: "Agreement and Plan of Merger", going-private / take-private

**Layer 3 — LLM with extracted content as description (~15% ambiguous cases)**

- Only fires when content fetch returned text but keyword rules were inconclusive
- Extracted text passed as `description` to existing `classify_sec_filing()` prompt
- `classified_by` = `"content+llm_{provider}"`

**8-K item-number rule map** (unchanged from original plan):

- Item 1.02 → `high/material_agreement_termination`
- Item 1.03 → `high/bankruptcy_receivership`
- Item 2.04 → `high/default_triggering_event`
- Item 3.01 → `high/delisting_notice`
- Item 3.03 → `high/rights_modification` (+ conversion check upgrades to `preferred_conversion`)
- Item 4.02 → `high/financial_restatement`
- Item 5.01 → `high/change_in_control`
- Item 4.01 → `medium/auditor_change`
- Item 5.02 → `medium/management_departure`
- Item 5.03 → `medium/articles_amendment`
- Items 7.01, 9.01, 3.02, 1.01 → `low`
- Item 8.01 → content fetch + event rules → LLM fallback

**Content item rule** (new): When FMP provides no description (empty string), item numbers are extracted from fetched HTML and the rule map is applied. Only runs after event detection finds nothing.

**Form type handling**:

- `8-K`, `424B2`, `424B3`, `424B5`, `424B7`, `6-K`, `20-F`: fully classified
- `10-K`, `10-Q`: keyword-only scan on description; if preferred keywords found → `high/earnings_coverage`; else `low/routine_report`
- All others: keyword scan, `medium/general` or `low/general`

**Noise form types skipped** (28 types including Form 4, SC 13G, DEF 14A, ARS, NPORT-P, FWP, etc.)

**Test suite**: `backend/tests/TEST_sec_content_rules.py` — 15 real-world SEC filings tested and passing, including all QA filings provided during development.

**39.36** Create `sec_filing_classifications` table and Alembic migration

- New table `sec_filing_classifications`: `id`, `filing_url` (unique), `symbol`, `form_type`, `filing_date`, `impact_level`, `impact_category`, `impact_reason`, `affected_preferred_tickers` (ARRAY), `expected_price_move`, `matched_8k_items` (ARRAY), `keyword_score`, `matched_categories` (ARRAY), `classified_at`, `classified_by`
- Indexes: `filing_url` (unique), `symbol`, `impact_level`, `classified_at`
- Alembic migration: `44aca01b335c_add_sec_filing_classifications_table`

**39.37** Create `backend/jobs/classify_sec_filings.py` and scheduler registration

- Fetches `TARGET_FORM_TYPES = ["8-K", "424B5", "6-K"]` for all 293 DB common-stock symbols
- 30-day lookback window for manual admin runs; 7-day for scheduled runs
- URL normalization: `_normalize_sec_url()` ensures all stored and queried URLs have full `https://www.sec.gov` hostname (FMP inconsistently returns relative paths)
- Noise form-type filter: 28 types skipped before classification
- Per-category counts and sample tickers tracked in `ClassifySecFilingsResult` for admin display
- Registered in APScheduler: daily at 8:00 AM ET (`classify_sec_filings_daily`)
- Admin trigger: `POST /api/admin/sec-filings/classify` (default lookback=30 days)

**39.38** Update `GET /api/edgar/filings` to include impact classification

- Joins `sec_filing_classifications` by normalized URL
- Returns 7 new fields: `impact_level`, `impact_category`, `impact_reason`, `affected_preferred_tickers`, `expected_price_move`, `matched_8k_items`, `classified_by`
- URL normalization applied at both store time and query time to ensure joins succeed

**39.39** Update SEC filings page and security detail page with impact badges

- `/sec-filings` page: red/amber impact badges with click-to-expand tooltip (reason, expected move, 8-K items, affected tickers); High/Medium count chips in header
- Security detail page: removed "Classification coming soon" placeholder; high/medium filings show color-coded row borders, inline reason text, and clickable affected ticker chips
- Admin panel: new "SEC Filing Classification" section with per-category breakdown table showing count + 2-3 sample tickers per category (clickable links to `/sec-filings?symbol=X`)

**Cost analysis (actual data)**:

- Big-bank 424B2: 0 cost (rule-only, ~90% of 424B* volume)
- Content rule resolution: 1 SEC HTTP request per non-big-bank 424B* filing (~0 cost)
- LLM fallback: ~15% of non-big-bank 424B* filings → estimated 0-5 LLM calls/day
- Total daily cost: negligible (well within Groq free tier)

### Phase 11: Admin Tools and Monitoring

**39.40** Add classification stats to admin panel

- New "News Classification" section showing:
  - Total classified articles (today, this week, all time)
  - Breakdown by impact_level (high/medium/low)
  - Breakdown by classified_by (keyword_only, llm_groq, etc.)
  - Average LLM latency, total tokens used
  - Last classification run timestamp

**39.41** Add manual override capability in admin

- "Reclassify" button per article: sends article back through LLM
- "Override Impact" dropdown: manually set impact_level for an article
- Sets `classified_by = 'manual'`

**39.42** Add classification audit log

- `GET /api/admin/news/classification-audit` -- recent classifications with before/after
- Useful for tuning prompts and reviewing LLM accuracy

### Phase 12: Email/SMS Alerts (future)

**39.43** Create alert preferences model

- `user_alert_preferences` table: user_id, alert_categories (array), alert_impact_levels (array), delivery_method (email/sms), enabled (bool)

**39.44** Create alert dispatch job

- After classification, check if any new high-impact articles match user preferences
- Queue email/SMS via SendGrid or Twilio

**39.45** Add alert settings UI in user profile

---

## Tech Choices

- **LLM Provider (primary)**: Groq (free tier: 30 req/min, fast inference on Llama 3.3 70B) -- cheapest for low volume
- **LLM Provider (fallback)**: DeepSeek API ($0.14/M input tokens) -- cheapest paid option
- **Pre-filter**: Pure Python regex/keyword matching -- zero cost, instant
- **Cost estimate at 1000 articles/day**: ~15-20% pass keyword filter = 150-200 LLM calls/day. At Groq free tier (14,400 req/day limit) this is well within limits. At DeepSeek paid: ~$0.05-0.10/day
- **Actual production cost (293 symbols, observed)**: ~8 LLM calls/weekday for news; ~0-5 LLM calls/day for SEC filings. Total ~$0.00 on Groq free tier. Monthly: <$0.02 even on paid DeepSeek.
- **SEC content fetch**: 1 HTTP Range request per non-big-bank 424B* filing. SEC fair-use policy: 10 req/sec. Actual rate: far under 1/sec. Zero cost.

---

## Risks and Mitigations

- **LLM hallucination on tickers**: Validate `affected_tickers` against DB `securities` table before storing; discard unknown tickers
- **Rate limits**: Groq free tier is 30 req/min; batch processing with 2s delays stays under. Add backoff on 429 responses
- **Cost creep**: Keyword pre-filter keeps LLM calls to 15-20% of volume. Monitor token usage in admin panel
- **Stale classifications**: Articles classified once; if LLM improves, add "reclassify all" admin action
- **Long SEC filings**: Never send full filing text to LLM; classify based on form type + description only (8-K item numbers are very reliable signals)
- **Migration safety**: All new columns are nullable with defaults; no breaking changes to existing queries

---

## Future Improvements (post-MVP)

### 424B2 Signal/Noise Finer Separation

**Context**: 424B2 is a catch-all prospectus form covering both (a) big-bank MTN structured note programs (dozens/day — noise) and (b) real preferred stock / common equity / baby bond offerings by smaller issuers (signal). The current approach uses a CIK blocklist + filing-agent URL pattern to suppress big-bank noise, with all other issuers sent to LLM.

**The remaining gap**: When a blocklisted institution (e.g., Citigroup) does a rare true preferred or baby bond offering, it will be suppressed as noise. This is acceptable at MVP scale.

**If the app gains traction, implement one of these improvements:**

1. **SEC EDGAR filing index scrape** — fetch `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=424B2&dateb=&owner=include&count=1` and parse the filing index page title, which contains the instrument name ("Depositary Shares", "Preferred Stock Series D", "Market-Linked Notes due 2027", etc.). Zero LLM cost, highly reliable. Rate-limit: 10 req/sec per SEC fair-use policy.
2. **FMP description field** — FMP may eventually populate a `description` field in the filings list API. Monitor and use it if/when available.
3. **Expand CIK blocklist dynamically** — count 424B2 filings per issuer per week. If any issuer hits >5/week consistently for 4+ weeks, auto-add its CIK to the blocklist and flag for human review.

**Estimated effort**: 1 day. Tracked here for future sprint planning.

### Major Asset Sale Detection

**Context**: 8-K filings announcing large asset sales (e.g., UScellular selling wireless ops to T-Mobile for $4.4B) are relevant to preferred holders because they change the issuer's debt capacity and coverage ratios. However, a reliable regex is difficult because:

- Large amounts written as digits (`$4,400,000,000`) vs. words (`$4.4 billion`) need different patterns
- Minority stake purchases (`"The Bank of Nova Scotia would make a strategic minority investment...approximately $2.8 billion"`) use similar language
- False positives (flagging non-events as medium) are worse than misses

**Current state**: `_MAJOR_ASSET_SALE_RE` is defined in `sec_filing_classifier.py` but intentionally excluded from `_classify_event_from_content()`.

**If the app gains traction, implement**: Use LLM for Item 8.01 filings from large-cap preferred issuers where the content mentions "$X billion" sale. The LLM can reliably distinguish "sale of operating assets" from "minority investment" given 500 chars of context.

**Estimated effort**: 0.5 days.