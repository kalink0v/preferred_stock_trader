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
# Prompt templates (39.8)
# ---------------------------------------------------------------------------

_NEWS_SYSTEM_PROMPT = """\
You are an expert preferred stock, baby bond, and exchange-traded debt (ETD) income investor.
Your job is to classify news articles and press releases by their potential market impact
on preferred stocks, baby bonds, and ETDs — specifically dividends, credit quality, redemptions,
and capital structure changes.

Respond ONLY with a valid JSON object. No markdown, no explanation, no code fences.
"""

_NEWS_USER_TEMPLATE = """\
Classify this news article for a preferred stock / baby bond / ETD trader.

HEADLINE: {headline}

SUMMARY (truncated): {summary}

KEYWORD SIGNALS (from pre-filter): {matched_categories}

Respond with JSON using exactly these fields:
{{
  "impact_level": "high" | "medium" | "low",
  "impact_category": "<short category, e.g. dividend_suspension, redemption_notice, credit_downgrade, new_issuance, earnings_coverage, regulatory, general>",
  "affected_tickers": ["<preferred/ETD ticker if identifiable, e.g. ABRA, AGNCZ>"],
  "expected_price_move": "<e.g. -5-10%, +2-4%, neutral, unknown>",
  "reason": "<one sentence explaining why this matters to preferred/ETD holders>"
}}

Impact level definitions:
- high: Directly affects dividend safety, redemption, or credit for preferred/ETD holders (dividend cut/suspension, redemption call, bankruptcy, credit downgrade)
- medium: Indirectly affects preferred holders (earnings miss/beat, new issuance, regulatory action, management change at a financial issuer)
- low: General market news with little direct impact on preferred/ETD income safety

ALWAYS classify as low:
- Securities class action lawsuits / shareholder litigation notices (these are lawyer advertisements, not news)
- Law firm press releases reminding investors of class action deadlines
- Analyst ratings changes on common equity with no mention of preferred dividends
- General company news unrelated to preferred/ETD income safety

Classify earnings call transcripts as earnings_coverage with medium impact if the issuer has preferred stock or baby bonds outstanding.
"""

_SEC_SYSTEM_PROMPT = """\
You are an expert preferred stock, baby bond, and exchange-traded debt (ETD) income investor
specializing in SEC filings analysis.
Your job is to classify SEC filings by their potential market impact on preferred stocks,
baby bonds, and ETDs.

Respond ONLY with a valid JSON object. No markdown, no explanation, no code fences.
"""

_SEC_USER_TEMPLATE = """\
Classify this SEC filing for a preferred stock / baby bond / ETD trader.

COMPANY: {company}
FORM TYPE: {form_type}
FILING DATE: {filing_date}
DESCRIPTION: {description}

Respond with JSON using exactly these fields:
{{
  "impact_level": "high" | "medium" | "low",
  "impact_category": "<short category, e.g. dividend_suspension, redemption_notice, new_issuance, material_agreement_termination, other_events, general>",
  "affected_tickers": ["<preferred/ETD ticker if identifiable>"],
  "expected_price_move": "<e.g. -5-10%, +2-4%, neutral, unknown>",
  "reason": "<one sentence explaining why this matters to preferred/ETD holders>"
}}

Impact level definitions:
- high: 8-K items 1.02 (termination of material agreement), 3.03 (rights modification), bankruptcy, credit event
- medium: New preferred/ETD issuance (424B5), earnings with coverage ratio data, management departure at financial firm
- low: Routine administrative filings, proxy statements, general 10-K/10-Q without preferred-specific content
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
}
_LLM_SYNONYMS_NEWS: dict[str, str] = {
    "other_event": "general",
    "other_events": "general",
}


def _normalize_impact_category(raw: str, *, domain: str) -> str:
    """Normalize LLM output to canonical snake_case keys for news vs SEC."""
    s = raw.strip().lower().replace("-", "_")
    s = re.sub(r"\s+", "_", s)
    s = re.sub(r"_+", "_", s).strip("_")
    if not s:
        s = "general"
    s = _LLM_SYNONYMS_ALL.get(s, s)
    if domain == "sec":
        s = _LLM_SYNONYMS_SEC.get(s, s)
    else:
        s = _LLM_SYNONYMS_NEWS.get(s, s)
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
        return LLMClassificationResult(
            impact_level=impact,
            impact_category=category,
            affected_tickers=[str(t).upper() for t in tickers if t],
            expected_price_move=str(data.get("expected_price_move", "unknown")),
            reason=str(data.get("reason", "")),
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
        "max_tokens": 300,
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

async def classify_article(
    headline: str,
    summary: str | None,
    matched_categories: list[str],
    *,
    client: httpx.AsyncClient | None = None,
) -> LLMClassificationResult:
    """
    Classify a news article using the configured LLM provider.

    Reads LLM_PROVIDER, LLM_API_KEY, LLM_MODEL from environment.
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

    summary_trimmed = (summary or "")[:500]
    categories_str = ", ".join(matched_categories) if matched_categories else "none"

    user_message = _NEWS_USER_TEMPLATE.format(
        headline=headline,
        summary=summary_trimmed or "(no summary)",
        matched_categories=categories_str,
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
    client: httpx.AsyncClient | None = None,
) -> LLMClassificationResult:
    """
    Classify an SEC filing using the configured LLM provider.
    Uses filing-specific prompt tuned for 8-K item numbers.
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

    user_message = _SEC_USER_TEMPLATE.format(
        company=company,
        form_type=form_type,
        filing_date=filing_date,
        description=(description or "")[:500],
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
