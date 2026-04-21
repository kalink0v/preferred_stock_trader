# Ex-Dividend Playbook — Implementation Plan

## 1. Summary

Pre-market Discord report (Mon–Fri, **7:45 AM ET**) posted to a dedicated **#ex-div-playbook** channel. For every preferred with an ex-date **today or tomorrow**, the report shows: dividend amount, last price, implied drop %, historical behavior in the **3 trading days before** and **5 trading days after** prior ex-dates, a “personality profile” (free-div rate T+5, median recovery, etc.), and a current **ETF-basket regime** tag. One LLM-generated opening paragraph provides regime context and flags red flags. The goal is to surface (a) **free-dividend candidates** — names where the dividend historically sticks — and (b) **run-up plays** — names that drift up into ex-div — with honest sample-size warnings.

## 2. Design Decisions (locked)

| Decision | Choice |
|----------|--------|
| Regime source | Basket: **PFF + PGX + FPE**, voting on each |
| Regime definition | **Bullish** if (close > SMA-20) **and** (20d SMA slope > 0); **Bearish** if (close < SMA-20) **and** (slope < 0); otherwise **Neutral** |
| Regime aggregation | 3/3 same direction = **Strong**; 2/3 = **Leaning**; mixed = **Neutral** |
| Recovery window | **T+5 only** (full first trading week) |
| P&L convention | **Raw absolute** (what the trader experiences) |
| Minimum history | ≥ **4** prior ex-dates to include in candidate ranking |
| Sample horizon | Last **12** ex-dates (~3 years), equal-weighted |
| LLM role | **Single opening paragraph**: regime context + red flags. Rest is pure data. |
| Universe filter | **All** ex-divs today/tomorrow — no exclusions |
| Special dividends | **Exclude** from stats. Detection: FMP `frequency` flag **or** amount >2× trailing 4-event median |
| Suspended dividends | Exclude (`is_suspended = true`) |

## 3. Goals & Non-Goals

### Goals

- Deliver an actionable pre-market trade-prep tool unique to preferred stocks.
- Give traders honest confidence signals (sample size, regime-conditional stats).
- Reuse existing infrastructure (Discord webhooks, APScheduler, `price_history`, `dividends`).

### Non-Goals (this milestone)

- No per-security LLM commentary (cost + predictability).
- No intraday updates — one post at 7:45 AM ET.
- No backtesting framework beyond the raw per-event history stored in `ex_div_events`.
- No webapp UI page yet (follow-up milestone).

## 4. Data Model

### 4.1 Benchmark ETF price ingestion

**Option A (recommended):** Add `PFF`, `PGX`, `FPE` as rows in `securities` with a new nullable column `security_type` (values `preferred` | `baby_bond` | `benchmark_etf`) **or** a boolean `is_benchmark_etf`. They flow through `fetch_prices` naturally; add a filter in `/api/securities` and the screener so they do not appear to end users.

**Option B:** New `benchmark_etf_prices` table. More isolation, but duplicates the `price_history` plumbing (backfill, technical metrics, freshness monitoring).

**Recommendation:** Option A — less code, reuses the existing OHLC + `technical_metrics` pipeline (SMA-20 already computed for tracked securities).

**Migration sketch:**

```sql
ALTER TABLE securities
ADD COLUMN is_benchmark_etf BOOLEAN NOT NULL DEFAULT FALSE;

INSERT INTO securities (symbol, company_name, is_benchmark_etf, ...)
VALUES ('PFF', 'iShares Preferred & Income ETF', TRUE, ...),
       ('PGX', 'Invesco Preferred ETF', TRUE, ...),
       ('FPE', 'First Trust Preferred Securities & Income ETF', TRUE, ...);
```

Update `/api/securities` list and screener query to add `WHERE is_benchmark_etf = FALSE` (default, with admin toggle).

**One-time backfill:** `backfill_price_history` for the three ETFs, ~60 trading days minimum (SMA-20 slope needs ~20 + buffer).

### 4.2 `ex_div_events` table (new)

One row per historical ex-date per security — analytical cache, computed once and reused every morning.

```python
class ExDivEvent(Base):
    __tablename__ = "ex_div_events"
    __table_args__ = (
        UniqueConstraint("security_id", "ex_date", name="uq_ex_div_events_sec_date"),
        Index("ix_ex_div_events_security_id", "security_id"),
        Index("ix_ex_div_events_ex_date", "ex_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    security_id: Mapped[int] = mapped_column(ForeignKey("securities.id", ondelete="CASCADE"))
    ex_date: Mapped[date] = mapped_column(Date, nullable=False)
    dividend_id: Mapped[int | None] = mapped_column(ForeignKey("dividends.id"), nullable=True)
    amount: Mapped[float] = mapped_column(Numeric(10, 6), nullable=False)

    # Price anchors (trading-day-aware)
    close_t_minus_3: Mapped[float | None] = mapped_column(Numeric(10, 4))
    close_t_minus_1: Mapped[float | None] = mapped_column(Numeric(10, 4))
    open_t0: Mapped[float | None] = mapped_column(Numeric(10, 4))
    close_t0: Mapped[float | None] = mapped_column(Numeric(10, 4))
    close_t_plus_5: Mapped[float | None] = mapped_column(Numeric(10, 4))

    # Derived metrics
    pre_runup_pct: Mapped[float | None] = mapped_column(Numeric(10, 6))
    open_drop_vs_div_ratio: Mapped[float | None] = mapped_column(Numeric(10, 6))
    close_drop_vs_div_ratio: Mapped[float | None] = mapped_column(Numeric(10, 6))
    recovery_t_plus_5_ratio: Mapped[float | None] = mapped_column(Numeric(10, 6))
    net_pnl_t_plus_5_abs: Mapped[float | None] = mapped_column(Numeric(10, 4))
    net_pnl_t_plus_5_pct: Mapped[float | None] = mapped_column(Numeric(10, 6))
    free_dividend_flag: Mapped[bool | None] = mapped_column(Boolean)  # net_pnl >= 0

    # Regime context at T-1
    pff_regime_at_t_minus_1: Mapped[str | None] = mapped_column(String(20))
    # strong_bull | leaning_bull | neutral | leaning_bear | strong_bear

    # Provenance
    is_special_dividend: Mapped[bool] = mapped_column(Boolean, default=False)
    is_complete: Mapped[bool] = mapped_column(Boolean, default=False)  # true when T+5 has closed
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

### 4.3 `ex_div_playbook_reports` table (new)

Mirrors `pre_market_reports`: one JSONB payload per day + markdown + embed cache. Enables a future `/api/ex-div-playbook` endpoint without rebuilding.

```python
class ExDivPlaybookReport(Base):
    __tablename__ = "ex_div_playbook_reports"
    id: Mapped[int] = mapped_column(...)
    report_date: Mapped[date] = mapped_column(Date, unique=True, nullable=False)
    regime_label: Mapped[str] = mapped_column(String(20))
    regime_detail_json: Mapped[dict] = mapped_column(JSONB)  # per-ETF breakdown
    today_count: Mapped[int]
    tomorrow_count: Mapped[int]
    payload_json: Mapped[dict] = mapped_column(JSONB)  # full structured payload
    markdown: Mapped[str] = mapped_column(Text)
    llm_summary: Mapped[str | None] = mapped_column(Text)
    discord_posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
```

## 5. Metrics Specification

All metrics computed in a pure function `backend/calculations/ex_div_metrics.py` so they are independently testable.

### 5.1 Per-event formulas

Let:

- `C_{T-3}` = close on 3rd-prior **trading** day (not calendar day)
- `C_{T-1}` = close on 1st-prior trading day
- `O_{T0}` = open on ex-date
- `C_{T0}` = close on ex-date
- `C_{T+5}` = close on 5th trading day after ex-date
- `D` = dividend amount

```
pre_runup_pct        = (C_{T-1} - C_{T-3}) / C_{T-3}
open_drop_vs_div     = (C_{T-1} - O_{T0}) / D
close_drop_vs_div    = (C_{T-1} - C_{T0}) / D
recovery_t_plus_5    = (C_{T+5} - C_{T0}) / (C_{T-1} - C_{T0})   [undefined if denominator ≤ 0]
net_pnl_t_plus_5_abs = C_{T+5} - C_{T-1} + D
net_pnl_t_plus_5_pct = (C_{T+5} - C_{T-1} + D) / C_{T-1}
free_dividend_flag   = (net_pnl_t_plus_5_abs >= 0)
```

**Guards:** skip event if any anchor price is NULL, if amount is NULL/zero, if `is_suspended`, or if flagged as special.

### 5.2 Special dividend detection

An event is tagged special (and excluded from aggregates) if **any** of:

- `dividends.frequency` indicates non-recurring (FMP sometimes provides `frequency = 0` or a special-dividend note)
- amount > 2× median of the trailing 4 non-special dividends for that security
- dividend amount > 50% of `C_{T-1}` (sanity clamp — obvious error or true special)

### 5.3 Per-security aggregates (computed on-demand in the report job)

Over the last 12 non-special ex-dates for that security:

- `sample_size` (0–12)
- `free_dividend_rate_t5` = count(`free_dividend_flag = true`) / sample_size
- `median_pre_runup_pct`
- `median_open_drop_ratio`
- `median_recovery_t5_ratio`
- `median_net_pnl_pct`
- **Regime-conditional versions:** same stats filtered to events where `pff_regime_at_t_minus_1` matches today’s regime

### 5.4 Setup tags (rule-based, applied at report time)

Applied in order; first match wins, but tags can stack:

| Tag | Condition | Badge |
|-----|-----------|-------|
| Insufficient History | sample_size < 4 | `NEW` |
| Free Div Candidate | sample_size ≥ 6 AND free_dividend_rate_t5 ≥ 0.67 | `FREE-DIV` |
| Run-Up Play | sample_size ≥ 6 AND median_pre_runup_pct > 0.01 AND last-2-day change < 0.005 | `RUNUP` |
| Dividend Trap | sample_size ≥ 6 AND free_dividend_rate_t5 ≤ 0.33 | `TRAP` |
| Pattern Break Risk | high-impact news OR SEC filing within last 7 calendar days | `FLAG` |
| Regime Favorable | current regime ∈ {strong_bull, leaning_bull} AND regime-conditional free-div rate > overall | `REGIME+` |
| Regime Unfavorable | current regime ∈ {strong_bear, leaning_bear} AND regime-conditional free-div rate < overall | `REGIME−` |

### 5.5 Regime computation (once per run, at T-1 close)

For each ETF in {PFF, PGX, FPE}:

```
etf_state = "bullish" if (close > SMA_20 AND SMA_20_slope > 0)
            "bearish" if (close < SMA_20 AND SMA_20_slope < 0)
            "neutral" otherwise
```

where `SMA_20_slope` = `SMA_20_today − SMA_20_five_days_ago`.

**Basket vote:**

- 3 bullish → `strong_bull`
- 2 bullish → `leaning_bull`
- 3 bearish → `strong_bear`
- 2 bearish → `leaning_bear`
- else → `neutral`

## 6. Jobs

### 6.1 `backfill_ex_div_events` (one-time, admin-triggered)

- Input: optional `since_date` filter
- For every `dividends` row where `ex_date <= today - 5 trading days`, `is_suspended = false`:
  - Resolve T-3, T-1, T0 anchor trading days from `price_history`
  - Resolve T+5 trading day
  - Compute regime at T-1 from benchmark ETF rows
  - Compute all metrics
  - Upsert `ex_div_events` row
- Idempotent. Safe to re-run.
- Expose via `POST /api/admin/backfill-ex-div-events`.

**Expected runtime:** Roughly ~300 securities × ~12 ex-dates, on the order of ~3,600 events. Batch-fetch price history in chunks.

### 6.2 `update_ex_div_events` (nightly, weekdays 5:00 PM ET)

- Find all `ex_div_events` rows where `is_complete = false` AND `ex_date + 5 trading days ≤ today`.
- Recompute metrics using now-available `C_{T+5}`.
- Also: compute new rows for any `dividends` where ex_date just completed its T+5 window.

### 6.3 `generate_ex_div_playbook` (weekdays, 7:45 AM ET)

**Sequence:**

1. Determine today’s date (America/New_York).
2. Query `dividends` for `ex_date IN (today, tomorrow)` that are not suspended and not special-dividend-flagged.
3. For each name, query `ex_div_events` → compute personality aggregates (overall + regime-conditional).
4. Compute today’s basket regime.
5. Apply setup tags.
6. Rank candidates: sort by `free_dividend_rate_t5` desc, tiebreaker `median_net_pnl_pct` desc.
7. Build structured payload + markdown.
8. Call LLM once for the opening paragraph (input: regime label + breakdown, count of today/tomorrow names, count of each tag, top-3 symbols + their rates).
9. Upsert `ex_div_playbook_reports`.
10. Post to `DISCORD_WEBHOOK_EX_DIV_PLAYBOOK` via `DiscordService.post_ex_div_playbook_embed`.

**Dependencies:** Runs after `fetch_dividends` (7:30 AM) and `generate_pre_market_report` (7:35 AM). No direct coupling — reads from DB.

## 7. Discord Embed Structure

```
Ex-Dividend Playbook — <Weekday> <Month> <Day>, <Year>
(embed color: green=bull, yellow=neutral, red=bear)

Market Regime: <STRONG BULL | LEANING BULL | NEUTRAL | LEANING BEAR | STRONG BEAR>
PFF: <up / down / flat>  PGX: <up / down / flat>  FPE: <up / down / flat>

Summary (1 paragraph, LLM)
"With the basket leaning bullish, free-dividend setups carry a tailwind today."

─────────────────────────────

EX-DIV TODAY (N names)

Example — tagged name:
  ABC-A  $0.4375 (implied drop 1.72%)  —  FREE-DIV · REGIME+
  Last $25.43 · Sample 11/12 · Free-div rate T+5: 82%
  Median recovery T+5: 0.91 · Median net P&L: +0.18%
  Pre-run-up (prior events, avg): +0.22%

Example — trap + flag:
  XYZ-B  $0.3281 (implied drop 1.31%)  —  TRAP · FLAG
  Last $25.08 · Sample 12/12 · Free-div rate T+5: 25%
  Median recovery T+5: 0.38 · Median net P&L: −0.47%
  Warning: S&P downgraded 2024-11-08 (5 days ago)

(… all other today names, compact rows for non-tagged ones …)

─────────────────────────────

EX-DIV TOMORROW (M names)
<same layout>

─────────────────────────────

Footer: Preferred Stock Trader • Ex-Div Playbook • 3y window • Not investment advice
```

**Character budget:** Discord embeds cap at 6,000 characters across all fields (plus 1,024 per field). If N+M > ~20 names, collapse non-tagged names into a compact table and spill the rest into a follow-up message.

## 8. LLM Integration

- **Model:** `gpt-4o-mini` or equivalent (cheap tier). Single call per report.
- **Prompt input (structured JSON):**
  - Today’s regime label + per-ETF states
  - Count of today names, count of tomorrow names
  - Count of each tag (FREE-DIV, TRAP, RUNUP, FLAG, REGIME+, REGIME−)
  - Top-3 free-div candidates with symbol + rate + sample
  - Any names with FLAG (category of news/SEC event)
- **Prompt output:** 2–4 sentences, plain text. No links, no markdown beyond basic emphasis.
- **Guard:** if LLM call fails, post the embed without the summary field. Never block the report.
- **Cost:** ~500 tokens in + 150 tokens out × 21 trading days — trivial.

## 9. Environment Variables

Add to `backend/config.py` (Pydantic Settings):

```python
discord_webhook_ex_div_playbook: str | None = None
ex_div_playbook_enabled: bool = True
ex_div_playbook_cron_hour: int = 7
ex_div_playbook_cron_minute: int = 45
ex_div_playbook_min_sample: int = 4
ex_div_playbook_candidate_window_events: int = 12
```

Update `docs/ENV_REFERENCE.md` when implemented.

## 10. Phased Rollout

| Phase | Scope |
|-------|--------|
| **Phase 1 — Data foundation (week 1)** | Migration: `is_benchmark_etf` on `securities`; seed PFF/PGX/FPE rows. Backfill ~90 days of `price_history` for the three ETFs. Confirm `technical_metrics` picks them up (SMA-20 populated). Filter benchmark ETFs out of screener + `/api/securities` list. |
| **Phase 2 — Events table + backfill (week 1)** | Migration: `ex_div_events`. Build `backend/calculations/ex_div_metrics.py` (pure functions + unit tests). Build `backfill_ex_div_events` job. Run backfill; spot-check rows manually. |
| **Phase 3 — Report generation (week 2)** | Migration: `ex_div_playbook_reports`. Build `update_ex_div_events` nightly job. Build `generate_ex_div_playbook` job (without Discord first — upsert + log). Build `DiscordService.post_ex_div_playbook_embed`. Register cron. Dry-run 2–3 days. Add LLM summary call. |
| **Phase 4 — Polish (week 2–3)** | Admin: `POST /api/admin/regenerate-ex-div-playbook`. Public API: `GET /api/reports/ex-div-playbook/latest` and `/ex-div-playbook/{date}`. Alert on job failure (reuse `alert_sender`). |
| **Phase 5 — Webapp (later)** | `/ex-div-playbook` page (Pro). Per-security “Ex-Div Personality” widget on security detail page. |

## 11. Edge Cases & Risks

| Risk | Mitigation |
|------|------------|
| `price_history` missing T-3, T-1, T+5 anchor | Store anchor dates actually used; skip event if any anchor is NULL; log skipped count per backfill run |
| Ex-date on Monday → T-3 is prior Wednesday | Use strict trading-day counting against `price_history` presence, not calendar math |
| Benchmark ETF data gap on T-1 | Degrade regime: skip that ETF from vote; if 2+ ETFs missing, label regime `insufficient_data` |
| New issue with <4 prior ex-dates | Tag `INSUFFICIENT HISTORY`; still show in report; not ranked as candidate |
| Dividend suspension / rate cut | `is_suspended` filter + data quality check on amount |
| Special dividend in universe today | Post normally but tag `SPECIAL`; suppress setup tags |
| FOMC / high-impact event | `FLAG` tag from news/SEC; LLM summary can call it out |
| Near-call preferred | Low priority v1; defer “Call Risk” overlay |
| Dividend amount typo in FMP | >50% of price sanity clamp auto-flags as special |
| Time-zone confusion | `ex_date` is `Date` (no TZ); reuse pre-market report ET helpers |
| Discord rate limits | Single post/day per channel |

## 12. Testing Strategy

**Unit tests** (`backend/tests/test_ex_div_metrics.py`)

- Hand-crafted fixtures: known anchor prices → known metric values
- Boundary conditions: zero dividend, NULL anchors, missing T+5
- Special-dividend detection (median + 50% clamp)
- Regime computation: 3-ETF voting table

**Integration tests**

- `test_backfill_ex_div_events.py`: seed dividends + `price_history`, run job, assert row count + sample metrics
- `test_generate_ex_div_playbook.py`: seed events + today’s dividends, run job, assert embed structure + payload shape

**Manual verification**

- 3-day dry-run: job upserts report but Discord webhook unset. Spot-check 2–3 known preferreds: verify free-div rate by hand

## 13. Open Questions (before coding)

1. **Benchmark ETF price source** — Confirm daily OHLC for PFF/PGX/FPE via existing `fmp_service` without quirks.
2. **PGF / VRP in v2?** — May behave differently (floating-rate bias). Leave out of v1 regime vote.
3. **Report timing** — 7:45 AM ET vs 8:30 AM ET if audience prefers slightly later pre-market.
4. **Channel strategy** — Pro-only with weekly public teaser vs fully public funnel (product decision).

## 14. Post-Launch Metrics

- Discord channel growth
- Report-to-subscription funnel (UTM CTAs in footer later)
- Accuracy: actual T+5 outcome vs “Free Div Candidate” label — publish hit rate monthly as social proof

---

*Document status: planning. Implementation starts with Phase 1 (ETF ingestion + schema migration).*
