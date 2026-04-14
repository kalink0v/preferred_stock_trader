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
For this dividend suspension/deferral/omission, extract and state clearly:
1. Which specific preferred series had dividends suspended/deferred/omitted
2. Is this a suspension (indefinite), deferral (will resume), or omission (one-time skip)?
3. Is the preferred cumulative? If yes, dividends accumulate and remain owed.
4. What caused the suspension (covenant breach, cash shortfall, strategic decision)?
5. Any stated timeline for resumption?
6. Trader action: sell if suspension is indefinite and non-cumulative; hold if cumulative and likely to resume.""",

    "redemption_notice": """\
CRITICAL: Extract EXACT dollar amounts from the article text — do NOT use par value from market context as a substitute for the stated redemption price. The actual redemption price may differ from par, and accumulated dividends may add to the per-share payout.

Extract and state clearly:
1. Which specific preferred series or baby bond is being redeemed (exact series name and ticker)
2. Base Redemption Price per share — the exact dollar amount stated in the article (e.g. "$25.25 per share"), NOT the database par value
3. Accumulated/Unpaid Dividends component — any stated per-share dividend amount added to the redemption price (e.g. "$2.27 per share through redemption date")
4. Total Redemption Price per share — base + dividends (e.g. "$25.25 + $2.27 = $27.52 per share total"). If only one total is given, use that.
5. Redemption Date (exact date stated)
6. Full or partial redemption?
7. Price impact — compare Total Redemption Price to last_price from market context:
   - Total > last_price: price rises to Total Redemption Price → HOLD to collect (state the gain)
   - Total < last_price: capital loss → SELL before redemption date (state the loss)
   - Total ≈ last_price (within 1%): HOLD
Use the exact stated dollar amounts in ai_summary and preferred_price_impact.
In expected_price_move, show: e.g. "+2.3% to $27.52 total per share".""",

    "earnings_coverage": """\
For this earnings release, extract and state clearly:
1. EPS actual vs estimate — was it a beat or miss?
2. Net investment income or net interest income vs quarterly preferred dividend (for BDCs/mREITs/banks)
3. Dividend coverage ratio if stated — is it above 1.0x?
4. Any management commentary on dividend sustainability or preferred dividend safety
5. Is coverage trending up or down vs prior quarter?""",

    "preferred_issuance": """\
For this new preferred stock offering, extract and state clearly:
1. Series name and ticker (if stated)
2. Dividend rate (fixed or floating) and type (cumulative/non-cumulative)
3. Liquidation preference per share (typically $25.00)
4. Call date / first redemption date
5. Use of proceeds — does this strengthen or weaken the issuer's balance sheet?
6. Impact on existing preferred series (dilution, covenant changes)""",

    "going_private_merger": """\
For this merger/going-private transaction, extract and state clearly:
1. Terms for preferred holders — are they being cashed out, converted, or rolled over?
2. Per-share consideration for each preferred series affected
3. Timeline to closing
4. Any change of control provisions that affect preferred terms
5. Is the merger consideration above or below current trading price?""",

    "preferred_conversion": """\
For this preferred-to-common conversion, extract and state clearly:
1. Which preferred series is being converted and the conversion ratio
2. Is conversion mandatory or optional?
3. Value of common shares received vs current preferred price
4. Impact on income: preferred dividends stop at conversion — income loss per share
5. Timeline for conversion""",

    "bankruptcy_receivership": """\
For this bankruptcy/receivership filing, extract and state clearly:
1. Chapter type (7 liquidation vs 11 reorganization)
2. Impact on preferred dividends — expect immediate suspension
3. Recovery estimates for preferred holders in the capital structure
4. Any debtor-in-possession financing that primes existing preferred
5. Estimated timeline for resolution""",

    "default_triggering_event": """\
For this default triggering event, extract and state clearly:
1. Nature of the default (covenant breach, missed payment, cross-default)
2. Which debt obligations are in default
3. Likelihood of preferred dividend suspension as a result
4. Cure period or waiver possibility
5. Creditor remedies that could affect preferred holders""",

    "tender_offer_preferred": """\
For this tender offer for preferred stock, extract and state clearly:
1. Tender price vs current market price — is it at a premium or discount?
2. Which series is targeted and how many shares
3. Is participation voluntary or part of a forced conversion/redemption?
4. Deadline for tendering
5. What happens to non-tendered shares?""",

    "preferred_delisting": """\
For this delisting of preferred stock or baby bond, extract and state clearly:
1. Which securities are being delisted and from which exchange
2. Reason for delisting (voluntary vs forced)
3. Will securities trade OTC after delisting? (significant liquidity risk)
4. Impact on price — illiquid OTC markets typically cause 10-30% discount
5. Any redemption offer accompanying the delisting?""",

    "credit_downgrade": """\
For this credit rating downgrade, extract and state clearly:
1. Rating agency, previous rating, and new rating
2. Is the issuer now below investment grade (fallen angel)?
3. Direct impact: are any preferred covenants or dividend stoppers triggered?
4. Expected price move for preferred — typically -3-8% per notch at junk threshold
5. Outlook: Stable, Negative, or Watch Negative?""",

    "credit_upgrade": """\
For this credit rating upgrade, extract and state clearly:
1. Rating agency, previous rating, and new rating
2. Does this strengthen dividend coverage confidence?
3. Expected price move — credit upgrades are generally positive for preferred
4. Are any call options more likely now that issuer creditworthiness improved?""",

    "earnings_date_announcement": """\
This article is ONLY announcing the date/time when earnings will be reported or scheduling a
conference call. There is no financial data, no EPS, no dividend coverage information.
Impact: always low. Price move: neutral. Trader action: hold.
ai_summary: State the company name, the date earnings will be reported, and note that no
financial results have been released yet.""",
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
{market_context_block}{category_instructions}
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
  "reason": "<one sentence explaining why this matters to preferred/ETD holders>"
}}

Impact level definitions:
- high: 8-K items 1.02 (termination of material agreement), 3.03 (rights modification), bankruptcy, credit event, dividend suspension, redemption notice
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
    raw_response: str = ""
    model_used: str = ""
    tokens_used: int | None = None
    latency_ms: int = 0
    parse_error: bool = False   # True if JSON parsing failed and we used fallback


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


async def classify_sec_filing(
    company: str,
    form_type: str,
    filing_date: str,
    description: str,
    *,
    filing_content: str | None = None,
    market_context: str | None = None,
    hint_category: str | None = None,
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

    market_context_block = f"\n{market_context}\n" if market_context else ""
    category_instructions = _build_category_instructions(hint_category, domain="sec")

    user_message = _SEC_USER_TEMPLATE.format(
        company=company,
        form_type=form_type,
        filing_date=filing_date,
        content=content_for_prompt,
        market_context_block=market_context_block,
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
        return _parse_llm_response(raw, model, latency_ms, tokens, domain="sec")

    except Exception as exc:
        logger.error("classify_sec_filing failed (will retry on next run): %s", exc)
        raise LLMTransientError(str(exc)) from exc
