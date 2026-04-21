"""
LLM classification service for news articles.

Milestone 39.7-39.9:
- Multi-provider support via LLM_PROVIDER env var (groq, deepseek, together, openai)
- Prompt templates for news/PR articles and SEC filings
- LLMClassificationResult dataclass with JSON parsing and fallback handling
- Async HTTP via httpx with exponential-backoff retry (3 attempts)
- Timeout: 15 seconds per request

Environment variables:
    LLM_PROVIDER  -- groq | deepseek | together | openai  (default: groq)
    LLM_API_KEY   -- API key for the chosen provider
    LLM_MODEL     -- override default model for chosen provider
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass, field

import httpx

from config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Provider configuration
# ---------------------------------------------------------------------------

_PROVIDER_DEFAULTS: dict[str, dict] = {
    "groq": {
        "base_url": "https://api.groq.com/openai/v1/chat/completions",
        "model": "llama-3.3-70b-versatile",
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com/chat/completions",
        "model": "deepseek-chat",
    },
    "together": {
        "base_url": "https://api.together.xyz/v1/chat/completions",
        "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",
    },
    "openai": {
        "base_url": "https://api.openai.com/v1/chat/completions",
        "model": "gpt-4o-mini",
    },
}

_OPENAI_FAMILY_MODELS = {
    "gpt-3.5-turbo",
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4.1",
    "gpt-4.1-mini",
}

# ---------------------------------------------------------------------------
# Canonical impact category sets (1D)
# Post-parse validation maps unknown categories to "general"
# ---------------------------------------------------------------------------

SEC_CANONICAL_CATEGORIES: frozenset[str] = frozenset({
    "dividend_suspension",
    "redemption_notice",
    "preferred_issuance",
    "listed_notes",
    "unlisted_notes",
    "preferred_conversion",
    "preferred_delisting",
    "tender_offer_preferred",
    "going_private_merger",
    "earnings_coverage",
    "common_equity_offering",
    "material_agreement_termination",
    "material_agreement_entry",
    "bankruptcy_receivership",
    "default_triggering_event",
    "financial_restatement",
    "change_in_control",
    "management_departure",
    "articles_amendment",
    "shareholder_vote",
    "structured_note",
    "debt_program",
    "merger_proxy",
    "regulation_fd",
    "other_events",
    "general",
    # legacy aliases kept for backward compat
    "delisting_notice",
    "rights_modification",
    "auditor_change",
    "bylaws_amendment",
    "unregistered_equity_sale",
    "financial_statements",
    "new_issuance",
})

NEWS_CANONICAL_CATEGORIES: frozenset[str] = frozenset({
    "dividend_suspension",
    "redemption_notice",
    "credit_downgrade",
    "credit_upgrade",
    "new_issuance",
    "earnings_coverage",
    "earnings_date_announcement",  # announcing WHEN earnings will be reported — always low
    "tender_offer",
    "restructuring",
    "regulatory",
    "management_change",
    "general",
})

_SEC_CATEGORIES_STR = ", ".join(sorted(SEC_CANONICAL_CATEGORIES))
_NEWS_CATEGORIES_STR = ", ".join(sorted(NEWS_CANONICAL_CATEGORIES))

# ---------------------------------------------------------------------------
# Per-category summary instructions (2A)
# Injected into prompts for high/medium impact filings to produce richer,
# more actionable trader summaries.
# ---------------------------------------------------------------------------

_SEC_CATEGORY_SUMMARY_INSTRUCTIONS: dict[str, str] = {
    "dividend_suspension": """\
MANDATORY — extract and state ALL of the following; if an item is not stated, say "not disclosed":
1. Exact preferred series / baby bond affected (name + ticker, e.g. "Series D Preferred, ABC-D")
2. Action type: suspension (indefinite), deferral (will resume later), or omission (one-time skip)
3. Cumulative vs non-cumulative. If cumulative, state that unpaid dividends accrue and must be
   paid before any common dividend resumes (dividend stopper)
4. Missed payment date (the dividend record/payment date that will not be paid)
5. Running arrears: total dollars per share skipped to date, if stated
6. Whether common stock dividend is also being suspended/cut (stopper test signal)
7. Stated cause: covenant breach, cash shortfall, regulatory capital, Board discretion
8. Stated timeline for resumption (specific date, "when profitable", or indefinite)
9. Any effect on listing — NYSE/Nasdaq may commence delisting after 6+ quarters of missed
   cumulative dividends

TRADER ACTION:
- SELL if non-cumulative and indefinite, or if issuer is distressed (bankruptcy risk)
- HOLD if cumulative and likely to resume within 4 quarters
- WATCH if cause is temporary (covenant waiver pending, refinancing in progress)""",

    "redemption_notice": """\
CRITICAL: Extract EXACT dollar amounts from the filing text — do NOT substitute par value from
market context. The actual redemption price may differ from par, and accumulated dividends
may add to the per-share payout.

MANDATORY — extract and state:
1. Exact series / baby bond being redeemed (series name + ticker)
2. Base Redemption Price per share (exact $ stated, e.g. "$25.00 per share")
3. Accumulated / Unpaid Dividends component ($/share through redemption date if stated)
4. Total Redemption Price per share (base + accrued, e.g. "$25.00 + $0.1823 = $25.1823")
5. Redemption Date (exact date)
6. Full vs partial redemption; if partial, state method (pro rata / lot)
7. Listing status after redemption: will the series be delisted once called?
8. Any related series also being called (helps traders reposition across the cap stack)
9. Price impact — compare Total Redemption Price to last_price in market context:
   - Total > last_price: HOLD to collect (state the $ gain and %)
   - Total < last_price: SELL before redemption date (state the $ loss and %)
   - Total within 1% of last_price: HOLD

TRADER ACTION: set expected_price_move to the exact arithmetic,
e.g. "+2.3% to $25.1823 per share". State dollar amounts in ai_summary and preferred_price_impact.""",

    "earnings_coverage": """\
MANDATORY — extract and state:
1. Reporting period (Q1/Q2/Q3/Q4 YYYY, or FY YYYY)
2. EPS / net income: actual vs consensus estimate (beat, miss, in-line) with exact numbers
3. Revenue: actual vs estimate
4. Preferred-relevant metric for issuer type:
   - BDCs: Net Investment Income (NII) per share vs quarterly preferred dividend
   - mREITs: Core/Distributable EPS vs dividend, book value per share change
   - Banks: Net Interest Income / NIM, CET1 / capital ratios vs regulatory floor
   - Utilities / industrials: Fixed-Charge Coverage Ratio, EBITDA/interest
5. Dividend coverage ratio (numeric, if stated) — above or below 1.0x?
6. Trend: coverage vs prior quarter — improving or deteriorating?
7. Management commentary on preferred or baby bond dividend sustainability
8. Any guidance cut or strategic actions (dividend reductions, asset sales) that hit coverage

TRADER ACTION:
- SELL if coverage < 1.0x and trending down, or guidance cut
- WATCH if coverage is declining but still > 1.0x
- HOLD if stable coverage > 1.2x
- BUY if results materially beat and coverage improving""",

    "preferred_issuance": """\
MANDATORY — extract and state ALL of the following; missing items hurt trader usability, so
say "not disclosed" rather than skip them:
1. Exact security name and series (e.g. "Depositary Shares representing Series K Non-Cumulative
   Preferred Stock") + proposed or assigned ticker
2. ** LISTING STATUS — CRITICAL, never omit **:
   - If listing is planned: name the exchange (NYSE / Nasdaq / NYSE American) and ticker
   - If NOT listed: EXPLICITLY state the issuer "does not intend to apply for listing on any
     securities exchange or inclusion in any automated dealer quotation system". Flag this
     as a SIGNIFICANT LIQUIDITY RISK — unlisted preferred shares trade OTC at wider spreads,
     may be illiquid, and are harder to exit. Most retail-preferred investors expect listing.
   - Check the DETERMINISTIC FLAGS block above; if listing_status=unlisted, you MUST surface
     the non-listing disclosure in ai_summary and preferred_price_impact.
3. Deal size: number of shares / depositary shares + aggregate dollar amount
4. Dividend / coupon rate: fixed % or floating (e.g. "3M SOFR + 3.25%"); cumulative vs
   non-cumulative
5. Liquidation preference per share (typically $25.00 retail or $1,000.00 institutional)
6. First call date + any step-down call price schedule
7. Maturity (for baby bonds / ETDs) — state "perpetual" for straight preferred
8. Ranking: parity, junior, or senior vs existing preferred series
9. Use of proceeds: general corporate, refinancing, acquisition, preferred redemption
10. Impact on existing same-family preferred (supply pressure, potential for issuer to call
    higher-coupon existing series with proceeds)

TRADER ACTION:
- WATCH if listed and priced near par ($25) with attractive coupon
- SELL adjacent existing same-issuer preferred if the new issue is being used to refinance
  lower-coupon series (issuer may call your series next)
- Avoid buying unlisted retail preferred unless you understand the liquidity constraint""",

    "going_private_merger": """\
MANDATORY — extract and state:
1. Acquirer + target names, deal structure (merger, tender, scheme of arrangement)
2. Announcement date + expected closing quarter
3. Treatment of EACH preferred series individually:
   - Cashed out at par? At a premium? At a discount?
   - Rolled into acquirer (same terms / modified terms)?
   - Converted to common or new security?
4. Per-share consideration for each preferred series, with $ amount vs current market price
5. Change-of-control (CoC) put rights: do existing preferred holders have a put at par or
   101% if the deal closes?
6. Timing of payment (at closing, escrow, contingent)
7. Required approvals: shareholder vote, regulatory, antitrust
8. Deal financing: debt used to fund the buyout (LBO) can stress preferred coverage post-close
9. Listing status post-close: expected delisting of common and preferred; when and how

TRADER ACTION:
- BUY if preferred consideration > current market and closing is near-term
- SELL if preferred is being forcibly converted at a discount
- WATCH if terms unclear pending definitive proxy""",

    "preferred_conversion": """\
MANDATORY — extract and state:
1. Series being converted + exact conversion ratio (preferred shares → common shares)
2. Mandatory vs optional (holder-elected)
3. Trigger event (date-based, price-based, stock-milestone, corporate action)
4. Implied value: conversion ratio × current common stock price → per-share common value
5. Compare to current preferred price → accretive or dilutive to preferred holder
6. Income loss: preferred dividend per year you give up at conversion (state $ / share / year)
7. Listing status of the common stock you receive (and whether it has a liquid float)
8. Tax treatment: taxable event or tax-free reorg, if stated
9. Timeline for conversion (record date, conversion date, settlement)

TRADER ACTION:
- SELL if conversion is mandatory and implied common value is below current preferred price
- HOLD if optional and the new income floor is acceptable
- BUY if implied common value is clearly above current preferred price (arbitrage)""",

    "bankruptcy_receivership": """\
MANDATORY — extract and state:
1. Debtor (legal entity name) and chapter: Chapter 7 (liquidation) vs Chapter 11 (reorg)
   vs receivership / administration (non-US)
2. Petition date + court / docket number
3. Whether subsidiaries vs parent filed (matters hugely for preferred seniority — preferred
   at a non-filing parent may be unaffected; preferred at the filing debtor is stressed)
4. Preferred / baby bond position in the capital stack (junior to all debt; senior to common)
5. Immediate dividend impact — expect automatic suspension at petition date
6. Debtor-in-possession (DIP) financing: amount + whether it primes existing preferred
7. Restructuring support agreement (RSA) terms — does the RSA include preferred recovery?
8. Estimated recovery for preferred holders (cents on the dollar, if stated or inferable)
9. Listing consequences: NYSE/Nasdaq typically delist within days; preferred moves to OTC
   (expect 20-60% price drop on delisting alone)
10. Estimated timeline to plan confirmation

TRADER ACTION: almost always SELL immediately for non-distressed holders; distressed-debt
investors may BUY post-filing drop if recovery estimates justify.""",

    "default_triggering_event": """\
MANDATORY — extract and state:
1. Nature of default: missed interest, missed principal, covenant breach, cross-default,
   failure to file financials, ratings trigger
2. Which instruments are in default (credit facility, senior notes, specific series)
3. Dollar amounts: principal in default, missed interest amount
4. Grace / cure period length and end date
5. Waiver or forbearance being negotiated? state likelihood
6. Cross-default: does the default trigger other obligations (preferred, indentures)?
7. Likelihood of preferred dividend suspension — typically HIGH if senior debt is in default
8. Ratings agency response expected (Moody's / S&P / Fitch downgrade to CC/C probable)
9. Exchange listing risk: continued listing standards for preferred may be breached if
   payment defaults persist > 30 days (NYSE / Nasdaq listing rules)
10. Creditor remedies that could accelerate debt and cascade to preferred

TRADER ACTION: SELL if cure looks unlikely; WATCH if a waiver is imminent.""",

    "tender_offer_preferred": """\
MANDATORY — a tender / exchange offer filing is one of the most time-sensitive events for
preferred and baby bond holders. Extract and state EVERY item below. If an item is not
disclosed, say "not disclosed" — do NOT skip it silently.

1. Target security: exact series / CUSIP / ticker being tendered (e.g. "6.50% Notes due 2056,
   CUSIP 123456AB7, CTBB")
2. Tender price per share / per $1,000 principal:
   - Base tender consideration
   - Early-tender premium ($ / share or $ / $1,000)
   - Total consideration for holders tendering before the early deadline
   - Accrued interest / dividends paid on top (yes / no)
3. ** KEY DATES — state all as month/day/year + time zone (usually "5:00 p.m., New York
   City time") **:
   - Commencement date
   - Early Tender Deadline
   - Withdrawal Rights Deadline
   - Expiration Date
   - Expected Settlement / Payment Date
4. Pro-ration and caps:
   - Maximum aggregate dollar cap, if any
   - Pro-ration rules if tendered amount exceeds cap
5. Minimum tender condition (e.g. "at least 75% of outstanding" / "no minimum")
6. Financing / funding source (cash on hand, new debt, exchange for new notes)
7. If EXCHANGE offer: terms of the NEW security received (coupon, maturity, ranking, listing,
   CUSIP). Identify listing status of the new notes (listed on NYSE? unlisted 144A? important
   for liquidity).
8. ** LISTING STATUS of the EXISTING security **:
   - Currently listed? on which exchange and under which ticker?
   - Will the issuer seek to DELIST the security after the tender closes (e.g. if tender
     hits 95% acceptance threshold or triggers reduced public float)?
   - If DETERMINISTIC FLAGS shows listing_status=delisting_intent, emphasize this — holders
     who do not tender could be stuck with illiquid OTC securities.
9. Consequences of NOT tendering: reduced liquidity, covenant stripping, indenture changes
   (exit consents), loss of indenture protections, forced redemption via cleanup call
10. Compare tender premium vs current market: premium % to last_price; attractive or weak?

TRADER ACTION:
- BUY if current market price is meaningfully below the early-tender consideration (arbitrage
  between now and early deadline)
- SELL in the open market if the stated tender price is below current market and you prefer
  certainty over participation
- HOLD / TENDER if the tender premium is attractive and you accept the settlement timing
- Specifically flag the early-tender deadline in ai_summary so traders do not miss the
  premium by waiting until expiration.""",

    "preferred_delisting": """\
MANDATORY — extract and state:
1. Security / series being delisted (name, ticker, CUSIP)
2. Exchange being left (NYSE / Nasdaq / NYSE American)
3. Voluntary (issuer-initiated via Form 25) vs forced (exchange-initiated)
4. Reason given: going-private, consolidation, failure to meet continued-listing standards,
   cost reduction, M&A
5. Last trading day on the exchange
6. Post-delisting market: OTC Pink, Expert Market, or no quotation at all
   - Expert Market is severely illiquid — only qualified broker-dealers can trade
7. Liquidity impact: expect 10-30% price drop on OTC transition; 30-60% if moved to Expert Market
8. Companion redemption or tender offer (many delistings come with a call at par or premium)
9. SEC deregistration timeline (Form 15 filing) — once deregistered, public reporting stops
10. Implication for tax-advantaged accounts: some IRAs and pension funds cannot hold OTC
    securities, forcing institutional selling pressure

TRADER ACTION: SELL before last trading day unless a redemption offer at par/premium is
pending, in which case tender to the offer.""",

    "credit_downgrade": """\
MANDATORY — extract and state:
1. Rating agency issuing the action (Moody's, S&P, Fitch, KBRA)
2. Previous rating → new rating (for both issuer and any preferred-specific rating)
3. Investment grade threshold: did this cross BBB-/Baa3 into junk (fallen angel)?
   - Fallen angel triggers forced selling from IG-only mandate funds (-5-15% typical)
4. Outlook: Stable / Negative / Watch Negative / CreditWatch
5. Rationale: leverage, coverage, liquidity, regulatory, industry stress
6. Direct impact on preferred / baby bond covenants:
   - Coupon step-up triggers (some baby bonds pay +0.25–0.50% on downgrade)
   - Dividend stopper risk (not usually triggered by rating alone, but indirect signal)
7. Any related obligations placed on watch (indicator of cascade)
8. Expected price move: -1-3% per notch within IG, -5-15% on junk crossover
9. Likelihood of follow-on actions from other agencies

TRADER ACTION:
- SELL if crossing into junk and you hold in an IG-only vehicle
- WATCH if within IG and the outlook is Stable
- BUY any forced-selling dislocation if fundamentals are intact""",

    "credit_upgrade": """\
MANDATORY — extract and state:
1. Rating agency, previous rating, new rating (issuer + preferred-specific where applicable)
2. Crossed INTO investment grade? (rising star — triggers IG-mandate buying, +3-10%)
3. Outlook: Stable / Positive
4. Rationale cited: deleveraging, coverage improvement, strategic actions, regulatory relief
5. Impact on dividend coverage confidence
6. Call / redemption likelihood: upgrades often make issuers more likely to refinance
   higher-coupon preferred at lower rates — flag which existing series is most at risk
7. Expected price move: +1-3% per notch within IG, +5-12% on rising-star transition

TRADER ACTION:
- BUY on announcement if priced below call price
- HOLD / TRIM if the issuer's existing high-coupon preferred trades well above par — a call
  is increasingly likely""",

    "earnings_date_announcement": """\
This filing ONLY announces the date/time when earnings will be reported or schedules a
conference call. There is no financial data, no EPS, no dividend coverage information, no
new material events.

Impact: ALWAYS low. Expected price move: neutral. Trader action: hold.

ai_summary must state: the company name, the date/time earnings will be reported, and that
no financial results have been released yet. Do not speculate about results.""",

    # ----- Categories newly getting explicit instructions ------------------

    "common_equity_offering": """\
MANDATORY — extract and state:
1. Exact deal type: underwritten follow-on, ATM (at-the-market), registered direct, PIPE
2. Deal size: number of shares + aggregate dollar amount + pricing (if stated)
3. Book runners / sales agents (for ATMs)
4. Use of proceeds — be specific: general corporate, acquisition, preferred redemption, debt
   repayment. Redemption of outstanding preferred with proceeds is HIGH relevance for
   preferred holders (positive: balance sheet deleveraging; negative: forced call event).
5. Dilution: shares outstanding before vs after
6. Listing status: presumed listed same as existing common; confirm
7. Impact on preferred holders:
   - Positive: more equity buffer below preferred in cap stack (thicker equity cushion)
   - Positive: improved coverage ratios if proceeds reduce debt
   - Neutral if proceeds used for acquisitions with uncertain accretion
   - Watch for language like "redeem outstanding preferred stock" — that is an explicit call

TRADER ACTION for preferred:
- HOLD / BUY if proceeds fund preferred redemption at a premium to market
- HOLD if proceeds deleverage the balance sheet (credit-positive)
- WATCH if proceeds fund an aggressive acquisition""",

    "structured_note": """\
This filing is a pricing supplement for a retail structured note (equity-linked, futures-linked,
commodity-linked, market-linked CD, or similar) typically issued under a big-bank Medium-Term
Note program.

Impact: ALWAYS low for preferred / baby bond / ETD traders.
- These notes are not exchange-listed (they trade only on the issuing bank's secondary desk
  at discretion) and are not preferred stock or ETDs
- They have no effect on the issuer's preferred securities supply or credit profile at scale
- Retail investors targeted by these notes are NOT our audience

ai_summary should briefly state: issuer bank, product type (e.g. "S&P 500-linked autocallable
notes"), and that this is structured retail paper with no relevance to preferred / baby bond
holders. Trader action: hold.""",
}

# ---------------------------------------------------------------------------
# Prompt templates (39.8, updated for 1D/2A)
# ---------------------------------------------------------------------------

_NEWS_SYSTEM_PROMPT = """\
You are a professional preferred stock, baby bond, and exchange-traded debt (ETD) trader
and income investor. You help active traders understand the direct price and income impact
of news events on preferred stocks, baby bonds, and ETDs.

Your analysis must be precise, actionable, and trader-focused:
- State the specific dollar/percentage impact on preferred stock price
- Assess dividend safety: Is the next dividend at risk?
- Flag redemption risk: Is the issuer likely to call in the preferred?
- Give a concrete trader action: sell now, hold, watch, or buy the dip

Respond ONLY with a valid JSON object. No markdown, no explanation, no code fences.
"""

_NEWS_USER_TEMPLATE = """\
Classify this news article for an active preferred stock / baby bond / ETD trader.

HEADLINE: {headline}

ARTICLE CONTENT:
{content}

KEYWORD SIGNALS (from pre-filter): {matched_categories}
{market_context_block}{category_instructions}
Respond with JSON using exactly these fields:
{{
  "impact_level": "high" | "medium" | "low",
  "impact_category": "<one of: {news_categories}>",
  "affected_tickers": ["<preferred/ETD ticker if identifiable, e.g. ABRA, AGNCZ>"],
  "expected_price_move": "<e.g. -5-10%, +2-4%, neutral, unknown>",
  "common_price_impact": "<one sentence on how this affects the common stock price>",
  "preferred_price_impact": "<one sentence on how this directly affects preferred stock / baby bond / ETD price>",
  "trader_action": "sell" | "hold" | "watch" | "buy",
  "ai_summary": "<2-3 sentence trader-focused summary: what happened, what it means for preferred holders, what action to take>",
  "reason": "<one sentence explaining why this matters to preferred/ETD holders>"
}}

--- IMPACT LEVEL RULES ---

HIGH — use ONLY when at least one of these is confirmed in the article:
- Dividend explicitly suspended, cut, deferred, or omitted for a specific preferred series
- Redemption / call notice issued for a specific preferred series or baby bond
- Bankruptcy, Chapter 11, receivership, or liquidation filing
- Credit downgrade crossing into non-investment-grade territory (fallen angel)
- Confirmed missed payment or payment default on preferred dividends or debt
- Tender offer for preferred stock at below-market price (forced loss of capital)

MEDIUM — use when HIGH does not apply but at least one of these is present:
- Actual earnings results containing real financial data: EPS figures, net investment income, net interest income, dividend coverage ratios, or payout ratio — AND the issuer has preferred stock or baby bonds outstanding
- Earnings call transcript with management commentary on dividend sustainability
- New preferred stock or baby bond issuance announced (direct supply impact on existing series)
- Credit rating change (upgrade or downgrade) that stays within investment grade
- Regulatory enforcement action (consent order, cease-and-desist, capital requirement) affecting an issuer with preferred outstanding
- Management departure at a financial institution with explicit connection to capital or dividend strategy

LOW — use for everything else, including:
- Earnings date / conference call announcements (just scheduling, no actual financial results)
- Press releases announcing WHEN a company will report earnings
- Invitations to attend a future conference call or webcast
- Quarterly earnings date calendars
- General corporate press releases without specific financial data
- Analyst ratings changes on common equity only (no mention of preferred dividends)
- Securities class action lawsuits, shareholder litigation notices, law firm advertisements
- General market commentary with no issuer-specific preferred dividend implications
- Management changes at non-financial companies with no capital structure impact

--- CATEGORY DISPATCH RULES ---

earnings_date_announcement (always low):
  Use when the article ONLY announces the date/time that earnings will be reported or schedules
  a conference call. These have zero price impact on preferred or common stock.
  Trigger phrases: "will report Q[1-4] earnings", "scheduled to report earnings", "to host a conference
  call to discuss results", "announces earnings call date", "will release its ... results on".

earnings_coverage (medium only):
  Use ONLY when the article contains actual reported financial results: EPS numbers, net income,
  NII, coverage ratios, or management commentary on dividend safety. A full earnings call transcript
  qualifies. A press release merely announcing a future call date does NOT.

general (low):
  Use when no other category fits and the article does not move preferred prices.
"""

_SEC_SYSTEM_PROMPT = """\
You are a professional preferred stock, baby bond, and exchange-traded debt (ETD) trader
and income investor specializing in SEC filings analysis.
You help active traders understand the direct price and income impact of SEC filings
on preferred stocks, baby bonds, and ETDs.

Your analysis must be precise, actionable, and trader-focused:
- State the specific dollar/percentage impact on preferred stock price
- Assess dividend safety: Is the next dividend at risk?
- Flag redemption risk: Is the issuer likely to call in the preferred?
- Give a concrete trader action: sell now, hold, watch, or buy the dip

Respond ONLY with a valid JSON object. No markdown, no explanation, no code fences.
"""

_SEC_USER_TEMPLATE = """\
Classify this SEC filing for an active preferred stock / baby bond / ETD trader.

COMPANY: {company}
FORM TYPE: {form_type}
FILING DATE: {filing_date}

FILING CONTENT:
{content}
{market_context_block}{deterministic_flags_block}{category_instructions}
Respond with JSON using exactly these fields:
{{
  "impact_level": "high" | "medium" | "low",
  "impact_category": "<one of: {sec_categories}>",
  "affected_tickers": ["<preferred/ETD ticker if identifiable>"],
  "expected_price_move": "<e.g. -5-10%, +2-4%, neutral, unknown>",
  "common_price_impact": "<one sentence on how this affects the common stock price>",
  "preferred_price_impact": "<one sentence on how this directly affects preferred stock / baby bond / ETD price>",
  "trader_action": "sell" | "hold" | "watch" | "buy",
  "ai_summary": "<2-3 sentence trader-focused summary: what the filing contains, what it means for preferred holders, what action to take>",
  "reason": "<one sentence explaining why this matters to preferred/ETD holders>",
  "listing_status": "<one short token or omit: 'listed:<EXCHANGE>:<TICKER>' e.g. 'listed:NYSE:SCHW-J', or 'unlisted' (NOT intended for listing), or 'delisting_intent' (will be delisted), or 'unknown' when not stated>",
  "key_dates": [
    {{"label": "<e.g. Expiration | Early tender | Withdrawal deadline | Redemption date | Record date | Settlement>", "date": "<YYYY-MM-DD or 'Month D, YYYY'>", "time": "<e.g. '5:00 p.m. ET' or omit>"}}
  ],
  "tender_details": {{
    "tender_price_per_share": "<e.g. '$25.00 per share' or '$1,012.50 per $1,000 principal'>",
    "early_tender_premium": "<e.g. '$0.50 per share' or omit>",
    "pro_ration": "<e.g. 'subject to $500M cap with pro-ration' or omit>",
    "min_condition": "<e.g. 'at least 75% of outstanding must be tendered' or omit>",
    "post_tender_listing": "<e.g. 'will delist from NYSE upon completion' or 'remains listed' or omit>"
  }}
}}

Rules for the three STRUCTURED fields above:
- Include listing_status whenever the filing offers new securities, lists/delists existing securities, or calls for redemption. Omit it for pure earnings filings or generic 10-K/10-Q.
- Include key_dates whenever specific dates matter for the trader (tender offers, redemptions, vote dates, settlement). Use an empty array [] (NOT null) when no dates apply.
- Include tender_details ONLY for tender / exchange-offer filings. Use {{}} for non-tender filings.
- If a DETERMINISTIC FLAGS block is present above, copy those facts into the corresponding fields exactly — do not contradict them.

Impact level definitions:
- high: 8-K items 1.02 (termination of material agreement), 3.03 (rights modification), bankruptcy, credit event, dividend suspension, redemption notice, tender offer on outstanding preferred/notes
- medium: New preferred/ETD issuance (424B5), earnings with coverage ratio data, management departure at financial firm
- low: Routine administrative filings, proxy statements, general 10-K/10-Q without preferred-specific content

Trader action definitions:
- sell: Immediate income or capital risk (dividend cut, redemption below market, bankruptcy)
- hold: Situation is monitored but no immediate action needed
- watch: Developing situation — re-evaluate in 1-3 days when more information is available
- buy: Overreaction creates an attractive entry point

CRITICAL for 424B filings: If the prospectus supplement offers COMMON STOCK (look for "shares of
common stock" or "at-the-market offering of common stock" in the offering title), classify as
"common_equity_offering" (medium) — NOT "preferred_issuance" — even if the issuer also has
preferred stock outstanding. The issuer having preferred stock does not make this a preferred_issuance.

CRITICAL for preferred issuance: If the filing states the new depositary shares / preferred
"will NOT be listed" or the issuer "does not intend to apply for listing", you MUST flag this
as a significant liquidity risk in ai_summary and preferred_price_impact, and set
listing_status="unlisted". Most retail preferred investors expect exchange listing — omitting
this fact would be a material error.
"""

# ---------------------------------------------------------------------------
# Result dataclass (39.9)
# ---------------------------------------------------------------------------

_VALID_IMPACT_LEVELS = {"high", "medium", "low"}

# Map LLM prompt drift / synonyms to canonical keys (see notification_category_catalog).
_LLM_SYNONYMS_ALL: dict[str, str] = {
    "regulatory_action": "regulatory",
}
_LLM_SYNONYMS_SEC: dict[str, str] = {
    "other_event": "other_events",
    "delisting": "preferred_delisting",
    "going_private": "going_private_merger",
    "dividend_cut": "dividend_suspension",
    "dividend_omission": "dividend_suspension",
}
_LLM_SYNONYMS_NEWS: dict[str, str] = {
    "other_event": "general",
    "other_events": "general",
    "dividend_cut": "dividend_suspension",
    "dividend_omission": "dividend_suspension",
    "credit_rating_downgrade": "credit_downgrade",
    "credit_rating_upgrade": "credit_upgrade",
    "earnings_announcement": "earnings_date_announcement",
    "earnings_call_announcement": "earnings_date_announcement",
    "earnings_date": "earnings_date_announcement",
    "earnings_call_date": "earnings_date_announcement",
    "conference_call_announcement": "earnings_date_announcement",
}


def _normalize_impact_category(raw: str, *, domain: str) -> str:
    """
    Normalize LLM output to canonical snake_case keys for news vs SEC.
    Post-parse validation: if the result is not in the canonical set, map to 'general'.
    """
    s = raw.strip().lower().replace("-", "_")
    s = re.sub(r"\s+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        return "general"
    s = _LLM_SYNONYMS_ALL.get(s, s)
    if domain == "sec":
        s = _LLM_SYNONYMS_SEC.get(s, s)
        # Post-parse canonical validation — unknown categories fall back to general
        if s not in SEC_CANONICAL_CATEGORIES:
            logger.debug("_normalize_impact_category: unknown SEC category %r -> general", s)
            return "general"
    else:
        s = _LLM_SYNONYMS_NEWS.get(s, s)
        # Post-parse canonical validation — unknown categories fall back to general
        if s not in NEWS_CANONICAL_CATEGORIES:
            logger.debug("_normalize_impact_category: unknown news category %r -> general", s)
            return "general"
    return s


class LLMTransientError(RuntimeError):
    """
    Raised by classify_article / classify_sec_filing when the LLM call fails
    due to a transient condition (network error, rate limit, HTTP 5xx).

    The calling job should NOT write impact_level to the DB so the article
    stays in the NULL queue and is retried on the next scheduler run.
    """


@dataclass
class LLMClassificationResult:
    impact_level: str           # 'high', 'medium', or 'low'
    impact_category: str        # e.g. 'dividend_suspension'
    affected_tickers: list[str] = field(default_factory=list)
    expected_price_move: str = "unknown"
    reason: str = ""
    # Enhanced summary fields (plan: enhanced_llm_summaries)
    ai_summary: str = ""
    trader_action: str = ""         # 'sell', 'hold', 'watch', or 'buy'
    common_price_impact: str = ""
    preferred_price_impact: str = ""
    # Structured facts (plan: sec-filing-summary-quality)
    # Short machine-parseable listing token, e.g. 'listed:NYSE:SCHW-J',
    # 'unlisted', 'delisting_intent', 'unknown'. None when not inferable.
    listing_status: str | None = None
    # list of {"label": str, "date": str, "time": str | None}
    key_dates: list[dict] | None = None
    # dict of tender-offer terms (see sec_filing_classifier._extract_deterministic_flags)
    tender_details: dict | None = None
    raw_response: str = ""
    model_used: str = ""
    tokens_used: int | None = None
    latency_ms: int = 0
    parse_error: bool = False   # True if JSON parsing failed and we used fallback


def _coerce_listing_status(value: object) -> str | None:
    """
    Normalize an LLM-supplied ``listing_status`` value.

    Accepts short tokens like ``listed:NYSE:SCHW-J``, ``unlisted``,
    ``delisting_intent``, ``unknown``.  Rejects empty strings and obviously
    invalid shapes (dicts, lists). Returns None when the value is absent or
    not a recognizable token.
    """
    if value is None:
        return None
    if not isinstance(value, str):
        return None
    s = value.strip()
    if not s:
        return None
    # Keep only the first line, strip trailing punctuation
    s = s.splitlines()[0].strip().strip(".,;")
    if len(s) > 100:
        s = s[:100]
    return s


def _coerce_key_dates(value: object) -> list[dict] | None:
    """
    Normalize an LLM-supplied ``key_dates`` value into a list of
    ``{label, date, time?}`` dicts.

    Drops entries that lack both ``label`` and ``date``. Returns None when the
    value is missing or empty so the API/UI can cleanly hide the card.
    """
    if not isinstance(value, list):
        return None
    out: list[dict] = []
    for entry in value:
        if not isinstance(entry, dict):
            continue
        label = str(entry.get("label", "")).strip()
        date = str(entry.get("date", "")).strip()
        time = entry.get("time")
        if not label and not date:
            continue
        normalized: dict = {"label": label or "Date", "date": date}
        if isinstance(time, str) and time.strip():
            normalized["time"] = time.strip()
        out.append(normalized)
    return out or None


def _coerce_tender_details(value: object) -> dict | None:
    """
    Normalize an LLM-supplied ``tender_details`` value. Accepts a dict with
    string keys; coerces all values to strings; drops empty / null values.
    Returns None when the result would be empty.
    """
    if not isinstance(value, dict):
        return None
    out: dict = {}
    for k, v in value.items():
        if v is None:
            continue
        if not isinstance(k, str):
            continue
        sv = str(v).strip()
        if not sv or sv.lower() in ("null", "none", "n/a", "not disclosed", "unknown"):
            continue
        out[k.strip()] = sv
    return out or None


def _parse_llm_response(
    raw: str,
    model: str,
    latency_ms: int,
    tokens: int | None,
    *,
    domain: str | None = None,
) -> LLMClassificationResult:
    """
    Parse JSON from LLM response. Returns a fallback result if parsing fails.
    Strips markdown code fences if the model returned them despite instructions.
    """
    text = raw.strip()

    # Strip ```json ... ``` or ``` ... ``` wrappers
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    text = text.strip()

    # Extract first {...} block if there's surrounding text
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if match:
        text = match.group(0)

    try:
        data = json.loads(text)
        impact = str(data.get("impact_level", "")).lower().strip()
        if impact not in _VALID_IMPACT_LEVELS:
            impact = "medium"  # safe default if LLM returned something unexpected

        tickers = data.get("affected_tickers", [])
        if not isinstance(tickers, list):
            tickers = []

        raw_cat = str(data.get("impact_category", "general"))
        category = (
            _normalize_impact_category(raw_cat, domain=domain)
            if domain in ("news", "sec")
            else raw_cat
        )
        _valid_trader_actions = {"sell", "hold", "watch", "buy"}
        raw_action = str(data.get("trader_action", "")).lower().strip()
        trader_action = raw_action if raw_action in _valid_trader_actions else ""

        # --- Structured facts (optional, domain=sec only) -------------------
        listing_status = _coerce_listing_status(data.get("listing_status"))
        key_dates = _coerce_key_dates(data.get("key_dates"))
        tender_details = _coerce_tender_details(data.get("tender_details"))

        return LLMClassificationResult(
            impact_level=impact,
            impact_category=category,
            affected_tickers=[str(t).upper() for t in tickers if t],
            expected_price_move=str(data.get("expected_price_move", "unknown")),
            reason=str(data.get("reason", "")),
            ai_summary=str(data.get("ai_summary", "")),
            trader_action=trader_action,
            common_price_impact=str(data.get("common_price_impact", "")),
            preferred_price_impact=str(data.get("preferred_price_impact", "")),
            listing_status=listing_status,
            key_dates=key_dates,
            tender_details=tender_details,
            raw_response=raw,
            model_used=model,
            tokens_used=tokens,
            latency_ms=latency_ms,
            parse_error=False,
        )
    except (json.JSONDecodeError, ValueError, KeyError) as exc:
        logger.warning("LLM response JSON parse failed: %s | raw=%r", exc, raw[:200])
        return LLMClassificationResult(
            impact_level="medium",
            impact_category="general",
            reason="LLM response unparseable",
            raw_response=raw,
            model_used=model,
            tokens_used=tokens,
            latency_ms=latency_ms,
            parse_error=True,
        )


# ---------------------------------------------------------------------------
# HTTP client and retry logic (39.7)
# ---------------------------------------------------------------------------

_REQUEST_TIMEOUT = 15.0   # seconds
_RETRY_DELAYS = [1.0, 2.0, 4.0]  # exponential backoff


async def _call_llm(
    *,
    system_prompt: str,
    user_message: str,
    provider: str,
    api_key: str,
    model: str,
    client: httpx.AsyncClient | None = None,
) -> tuple[str, int | None, int]:
    """
    Call the LLM API and return (raw_text, tokens_used, latency_ms).
    Retries up to 3 times on transient errors or rate limits (429).

    Pass a pre-built ``client`` to reuse TCP connections across calls;
    when omitted a throwaway client is created per invocation.
    """
    import asyncio

    base_url = _PROVIDER_DEFAULTS[provider]["base_url"]
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        "temperature": 0.1,
        "max_tokens": 700,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    owns_client = client is None
    if owns_client:
        client = httpx.AsyncClient(timeout=_REQUEST_TIMEOUT)

    last_exc: Exception | None = None
    try:
        for attempt, delay in enumerate([0.0] + _RETRY_DELAYS):
            if delay:
                await asyncio.sleep(delay)
            t0 = time.monotonic()
            try:
                resp = await client.post(base_url, json=payload, headers=headers)
                latency_ms = int((time.monotonic() - t0) * 1000)

                if resp.status_code == 429:
                    logger.warning("LLM rate limit (attempt %d/%d)", attempt + 1, len(_RETRY_DELAYS) + 1)
                    last_exc = httpx.HTTPStatusError(
                        "429 Rate Limited", request=resp.request, response=resp
                    )
                    continue

                resp.raise_for_status()
                body = resp.json()
                raw = body["choices"][0]["message"]["content"]
                tokens = body.get("usage", {}).get("total_tokens")
                return raw, tokens, latency_ms

            except (httpx.HTTPStatusError, httpx.TimeoutException, httpx.ConnectError, httpx.RemoteProtocolError) as exc:
                latency_ms = int((time.monotonic() - t0) * 1000)
                logger.warning("LLM request error (attempt %d/%d): %s", attempt + 1, len(_RETRY_DELAYS) + 1, exc)
                last_exc = exc
                continue
    finally:
        if owns_client:
            await client.aclose()

    raise RuntimeError(f"LLM call failed after {len(_RETRY_DELAYS) + 1} attempts: {last_exc}") from last_exc


def _resolve_provider_and_model() -> tuple[str, str]:
    """
    Resolve provider/model from settings with safe fallbacks.

    Prevent common misconfiguration where provider is non-OpenAI (e.g. groq)
    but model is left as an OpenAI-only default like gpt-4o-mini.
    """
    provider = (settings.llm_provider or "openai").strip().lower()
    model = (settings.llm_model or "").strip()

    if provider not in _PROVIDER_DEFAULTS:
        logger.warning(
            "Unknown LLM_PROVIDER=%r; falling back to openai defaults.",
            provider,
        )
        provider = "openai"

    provider_default_model = _PROVIDER_DEFAULTS[provider]["model"]
    if not model:
        return provider, provider_default_model

    if provider != "openai" and model.lower() in _OPENAI_FAMILY_MODELS:
        logger.warning(
            "LLM_MODEL=%r looks OpenAI-specific for provider=%s; "
            "falling back to provider default %r.",
            model,
            provider,
            provider_default_model,
        )
        return provider, provider_default_model

    return provider, model


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def _build_category_instructions(category: str | None, *, domain: str) -> str:
    """
    Return category-specific extraction instructions for the given impact category.
    Injected into the prompt so the LLM knows exactly what trader-relevant details
    to extract for this event type.  Returns empty string for unknown/general categories.
    """
    if not category:
        return ""
    lookup_key = category
    if domain == "news":
        # Map news categories to nearest SEC instruction where applicable
        _news_to_sec_map = {
            "dividend_suspension": "dividend_suspension",
            "redemption_notice": "redemption_notice",
            "credit_downgrade": "credit_downgrade",
            "credit_upgrade": "credit_upgrade",
            "earnings_coverage": "earnings_coverage",
            "earnings_date_announcement": "earnings_date_announcement",
            "tender_offer": "tender_offer_preferred",
        }
        lookup_key = _news_to_sec_map.get(category, category)
    instructions = _SEC_CATEGORY_SUMMARY_INSTRUCTIONS.get(lookup_key, "")
    if not instructions:
        return ""
    return f"\nSUMMARY EXTRACTION GUIDE for {category}:\n{instructions}\n"


async def classify_article(
    headline: str,
    summary: str | None,
    matched_categories: list[str],
    *,
    article_content: str | None = None,
    market_context: str | None = None,
    hint_category: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> LLMClassificationResult:
    """
    Classify a news article using the configured LLM provider.

    Reads LLM_PROVIDER, LLM_API_KEY, LLM_MODEL from environment.
    Pass ``article_content`` to include full article text (up to 8000 chars) in the
    prompt — improves summary quality significantly for press-release wire articles.
    Pass ``market_context`` to include factual price/dividend data from our DB so the
    LLM can compute precise price-move estimates (especially for redemptions).
    Pass ``hint_category`` to inject category-specific extraction instructions when
    the category is already known from a prior rule-based pass.
    Pass ``client`` to reuse a shared httpx connection pool.

    Returns a LLMClassificationResult on success or permanent config failure.
    Raises LLMTransientError on API/network errors so the caller can leave
    impact_level=NULL in the DB and retry on the next scheduler run.
    """
    provider, model = _resolve_provider_and_model()
    api_key = settings.llm_api_key or ""

    if not api_key:
        logger.warning("classify_article: LLM_API_KEY not set, returning low fallback")
        return LLMClassificationResult(
            impact_level="low",
            impact_category="general",
            reason="LLM_API_KEY not configured",
            parse_error=True,
        )

    # Prefer full article_content (up to 8000 chars for richer summaries); fall back to FMP summary snippet.
    # 8000 chars is needed to capture redemption detail sections and financial tables
    # that often appear 3000-6000 chars into a press release.
    if article_content and article_content.strip():
        content_for_prompt = article_content.strip()[:8000]
    else:
        content_for_prompt = (summary or "")[:500] or "(no content available)"

    categories_str = ", ".join(matched_categories) if matched_categories else "none"
    market_context_block = f"\n{market_context}\n" if market_context else ""
    category_instructions = _build_category_instructions(hint_category, domain="news")

    user_message = _NEWS_USER_TEMPLATE.format(
        headline=headline,
        content=content_for_prompt,
        matched_categories=categories_str,
        market_context_block=market_context_block,
        category_instructions=category_instructions,
        news_categories=_NEWS_CATEGORIES_STR,
    )

    try:
        raw, tokens, latency_ms = await _call_llm(
            system_prompt=_NEWS_SYSTEM_PROMPT,
            user_message=user_message,
            provider=provider,
            api_key=api_key,
            model=model,
            client=client,
        )
        logger.debug("LLM classify: provider=%s model=%s latency=%dms tokens=%s", provider, model, latency_ms, tokens)
        return _parse_llm_response(raw, model, latency_ms, tokens, domain="news")

    except Exception as exc:
        logger.error("classify_article failed (will retry on next run): %s", exc)
        raise LLMTransientError(str(exc)) from exc


def _format_deterministic_flags_block(flags: dict | None) -> str:
    """
    Render rule-extracted deterministic flags as a compact block the LLM prompt
    can include. Returns empty string when no flags supplied.
    """
    if not flags:
        return ""
    lines: list[str] = [
        "DETERMINISTIC FLAGS (extracted from filing text — you MUST preserve these facts):"
    ]
    if flags.get("listing_status"):
        lines.append(f"- listing_status: {flags['listing_status']}")
    if flags.get("key_dates"):
        parts: list[str] = []
        for d in flags["key_dates"]:
            t = f" {d['time']}" if d.get("time") else ""
            parts.append(f"{d.get('label', 'Date')}: {d.get('date', '')}{t}")
        lines.append("- key_dates: " + "; ".join(parts))
    if flags.get("tender_details"):
        for k, v in flags["tender_details"].items():
            lines.append(f"- tender_{k}: {v}")
    return "\n" + "\n".join(lines) + "\n"


async def classify_sec_filing(
    company: str,
    form_type: str,
    filing_date: str,
    description: str,
    *,
    filing_content: str | None = None,
    market_context: str | None = None,
    hint_category: str | None = None,
    deterministic_flags: dict | None = None,
    client: httpx.AsyncClient | None = None,
) -> LLMClassificationResult:
    """
    Classify an SEC filing using the configured LLM provider.
    Uses filing-specific prompt tuned for 8-K item numbers.
    Pass ``filing_content`` to include full filing text (up to 4000 chars) for
    richer, more actionable trader summaries.
    Pass ``market_context`` to include factual price/dividend data from our DB so the
    LLM can compute precise price-move estimates (especially for redemptions).
    Pass ``hint_category`` to inject category-specific extraction instructions when
    the category is already known from a prior rule-based pass.
    Pass ``deterministic_flags`` to inject a DETERMINISTIC FLAGS block above the
    JSON schema (produced by ``sec_filing_classifier._extract_deterministic_flags``).
    The LLM is instructed to preserve those facts in its structured output.
    Pass ``client`` to reuse a shared httpx connection pool.

    Raises LLMTransientError on API/network errors so the caller can skip
    storing the result and retry on the next scheduled run.
    """
    provider, model = _resolve_provider_and_model()
    api_key = settings.llm_api_key or ""

    if not api_key:
        return LLMClassificationResult(
            impact_level="low",
            impact_category="general",
            reason="LLM_API_KEY not configured",
            parse_error=True,
        )

    # Prefer full filing_content (up to 8000 chars for detailed summaries); fall back to description snippet
    if filing_content and filing_content.strip():
        content_for_prompt = filing_content.strip()[:8000]
    else:
        content_for_prompt = (description or "")[:500] or "(no content available)"

    # Auto-extract deterministic flags from filing content if caller didn't provide any.
    # Local import avoids a circular dependency with sec_filing_classifier, which imports
    # classify_sec_filing from this module.
    if deterministic_flags is None and filing_content and filing_content.strip():
        try:
            from services.sec_filing_classifier import _extract_deterministic_flags
            deterministic_flags = _extract_deterministic_flags(
                filing_content, form_type=form_type
            )
        except Exception as exc:
            logger.debug("Deterministic flag extraction failed: %s", exc)
            deterministic_flags = None

    market_context_block = f"\n{market_context}\n" if market_context else ""
    category_instructions = _build_category_instructions(hint_category, domain="sec")
    deterministic_flags_block = _format_deterministic_flags_block(deterministic_flags)

    user_message = _SEC_USER_TEMPLATE.format(
        company=company,
        form_type=form_type,
        filing_date=filing_date,
        content=content_for_prompt,
        market_context_block=market_context_block,
        deterministic_flags_block=deterministic_flags_block,
        category_instructions=category_instructions,
        sec_categories=_SEC_CATEGORIES_STR,
    )

    try:
        raw, tokens, latency_ms = await _call_llm(
            system_prompt=_SEC_SYSTEM_PROMPT,
            user_message=user_message,
            provider=provider,
            api_key=api_key,
            model=model,
            client=client,
        )
        result = _parse_llm_response(raw, model, latency_ms, tokens, domain="sec")

        # Deterministic-flag backstop: if the LLM dropped listing_status even though
        # we detected it via regex, overlay the rule value. Rule extraction is a
        # safety net — never silently lose safety-critical facts.
        if deterministic_flags:
            if not result.listing_status and deterministic_flags.get("listing_status"):
                result.listing_status = deterministic_flags["listing_status"]
            if not result.key_dates and deterministic_flags.get("key_dates"):
                result.key_dates = list(deterministic_flags["key_dates"])
            if not result.tender_details and deterministic_flags.get("tender_details"):
                result.tender_details = dict(deterministic_flags["tender_details"])

        return result

    except Exception as exc:
        logger.error("classify_sec_filing failed (will retry on next run): %s", exc)
        raise LLMTransientError(str(exc)) from exc
