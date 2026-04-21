"""
SEC filing classification pipeline job.

Milestone 39.37: Fetches recent 8-K and 424B5 filings for all DB symbols,
classifies them using sec_filing_classifier, and stores results in the
sec_filing_classifications table.

Schedule: once daily at 8:00 AM ET (configured in scheduler.py).
Only processes 8-K and 424B5 forms (most actionable for preferred traders).
Skips filings already present in sec_filing_classifications (keyed by filing_url).
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta, datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from config import settings
from database import job_session_maker
from jobs.fmp_parent_symbols import load_fmp_query_symbols
from jobs.post_discord_alerts import schedule_discord_dispatch
from jobs.post_twitter_alerts import schedule_dispatch
from models.sec_filing_classification import SecFilingClassification
from services.edgar_accession import extract_accession_number
from services.fmp_service import FMPService, FMPServiceError
from services.llm_classifier import LLMTransientError, classify_sec_filing
from services.sec_filing_classifier import classify_filing
from services.security_market_context import get_market_context_for_single_symbol

logger = logging.getLogger(__name__)

_SEC_GOV = "https://www.sec.gov"


def _normalize_sec_url(url: str | None) -> str:
    """Ensure SEC URLs always have the full hostname — FMP is inconsistent."""
    if not url:
        return ""
    url = url.strip()
    if url.startswith("/"):
        return _SEC_GOV + url
    return url

# Only these form types are worth classifying for preferred traders
# Note: FMP's form_type filter is loose — it returns mixed types even when filtered.
# We fetch broadly and filter by actual form_type after receiving results.
TARGET_FORM_TYPES = ["8-K", "424B5", "6-K"]

# Form types we actually want to classify (FMP returns these even under 8-K/424B5 filters)
CLASSIFIABLE_FORM_TYPES = frozenset({
    "8-K", "8-K/A",
    "424B5", "424B3", "424B2", "424B4", "424B7",
    "S-3", "S-3ASR", "S-1",
    "10-K", "10-Q",
    "6-K",          # foreign private issuers: redemptions, delistings, dividend events
    "20-F",         # foreign annual report: may contain preferred-relevant events
})

# Skip these — no useful signal for preferred traders, and we have no description
SKIP_FORM_TYPES = frozenset({
    "4", "3", "3/A", "4/A", "5",           # insider ownership forms
    "ARS",                                   # annual report to shareholders
    "DEF 14A", "DEFA14A", "DEFR14A",
    "PRE 14A", "DFAN14A", "DEFC14A",        # proxy / activist proxy
    "SC 13G", "SC 13G/A", "SC 13D", "SC 13D/A",  # beneficial ownership
    "FWP",                                   # free writing prospectus
    "EFFECT",                                # SEC acceleration notice
    "D",                                     # private placement notice
    "CORRESP", "UPLOAD",                     # SEC correspondence
    "S-3ASR",                                # automatic shelf — classification happens when 424B follows
    "NPORT-P", "N-PORT", "N-PORT/A",        # fund portfolio reports
    "N-CSR", "N-CSRS",                       # fund shareholder reports
    # "6-K",                                 # removed from skip — now classified via content_rule
    "13F-HR", "13F-NT",                      # institutional holdings reports
    "POS EX", "POS AM",                      # post-effective amendments (routine admin)
    "425",                                   # merger communications
    "497", "497AD", "497K", "497J",          # mutual fund prospectus filings
    "NSAR-A", "NSAR-B",                      # fund annual/semi-annual reports (old format)
    "N-2", "N-2/A",                          # closed-end fund registration (not preferred issuance)
    "8-A12B", "8-A12G",                      # registration of securities (automatic, not a new offering)
    "15-12G", "15-12B",                      # deregistration
    "SD",                                    # specialized disclosure (conflict minerals)
})

_SEC_LLM_CONCURRENCY = 3  # max parallel LLM calls (same as news classifier)
_LOOKBACK_DAYS = 2        # fetch filings from the last N days (scheduled runs)
                          # admin manual runs use 30-day lookback via override


@dataclass
class ClassifySecFilingsResult:
    symbols_processed: int = 0
    filings_fetched: int = 0
    filings_classified: int = 0
    filings_skipped_existing: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    errors: int = 0
    error_messages: list[str] = field(default_factory=list)
    skipped_no_fmp_key: bool = False
    skipped_no_llm_key: bool = False
    # Per-category counts and sample tickers (for admin display)
    category_counts: dict[str, int] = field(default_factory=dict)
    category_samples: dict[str, list[str]] = field(default_factory=dict)  # category -> [symbol, ...]


async def classify_recent_sec_filings(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    lookback_days: int = _LOOKBACK_DAYS,
    symbol_limit: int | None = None,
) -> ClassifySecFilingsResult:
    """
    Fetch and classify recent SEC filings for all securities in DB.

    - Only processes TARGET_FORM_TYPES (8-K, 424B5).
    - Skips filing URLs already in sec_filing_classifications.
    - Uses LLM when configured; falls back to rule-only if not.
    """
    result = ClassifySecFilingsResult()

    if not (settings.fmp_api_key or "").strip():
        logger.info("classify_sec_filings: FMP_API_KEY not set, skipping.")
        result.skipped_no_fmp_key = True
        return result

    use_llm = bool((settings.llm_api_key or "").strip())
    if not use_llm:
        logger.info("classify_sec_filings: LLM_API_KEY not set; using rule-only classification.")
        result.skipped_no_llm_key = True

    fmp = FMPService()
    from_date = date.today() - timedelta(days=lookback_days)
    to_date = date.today()

    symbols, symbol_map = await load_fmp_query_symbols(session_maker=session_maker)
    if symbol_limit:
        symbols = symbols[:symbol_limit]

    logger.info(
        "classify_sec_filings: will check %d FMP symbols for recent %d-day filings",
        len(symbols),
        lookback_days,
    )

    # Load already-classified filings to skip them. We key on both filing_url
    # (legacy rows) and accession_number (canonical dedupe key shared with the
    # RSS poller) so a filing already ingested via EDGAR Atom won't cost us a
    # second LLM call here.
    async with session_maker() as session:
        existing = await session.execute(
            select(
                SecFilingClassification.filing_url,
                SecFilingClassification.accession_number,
            )
            .where(SecFilingClassification.classified_at >= datetime(
                from_date.year, from_date.month, from_date.day, tzinfo=timezone.utc
            ))
        )
        known_urls: set[str] = set()
        known_accessions: set[str] = set()
        for row in existing.all():
            if row.filing_url:
                known_urls.add(row.filing_url)
            if row.accession_number:
                known_accessions.add(row.accession_number)

    # ── Fetch all filings concurrently (FMP is sync/blocking → use thread pool) ─
    # Run up to _FETCH_CONCURRENCY symbols in parallel to cut the FMP fetch phase
    # from ~440s (293 × 3 forms × ~0.5s sequential) to ~15-20s.
    _FETCH_CONCURRENCY = 20

    async def _fetch_symbol_filings(sym: str) -> list[tuple[str, str, object]]:
        """Fetch all form types for one symbol; returns list of (symbol, form_type, filing) tuples."""
        tuples = []
        for ft in TARGET_FORM_TYPES:
            try:
                filings = await asyncio.to_thread(
                    fmp.fetch_sec_filings, sym,
                    form_type=ft, from_date=from_date, to_date=to_date, limit=10,
                )
                for filing in filings:
                    tuples.append((sym, ft, filing))
            except FMPServiceError as exc:
                result.errors += 1
                result.error_messages.append(f"{sym}/{ft}: FMPServiceError: {exc}")
                logger.warning("classify_sec_filings: %s/%s: %s", sym, ft, exc)
        return tuples

    all_filing_tuples: list[tuple[str, str, object]] = []
    for i in range(0, len(symbols), _FETCH_CONCURRENCY):
        batch = symbols[i : i + _FETCH_CONCURRENCY]
        batch_results = await asyncio.gather(*[_fetch_symbol_filings(s) for s in batch])
        for tuples in batch_results:
            all_filing_tuples.extend(tuples)

    result.filings_fetched = len(all_filing_tuples)
    logger.info(
        "classify_sec_filings: FMP fetch complete — %d filings across %d symbols",
        result.filings_fetched, len(symbols),
    )

    result.symbols_processed = len(symbols)

    # ── Pre-filter tuples to skip noise form types and already-known URLs ────
    classifiable_tuples: list[tuple[str, str, str, object]] = []  # (sym, form_type, actual_form, filing)
    for sym, form_type, filing in all_filing_tuples:
        url = _normalize_sec_url(filing.url)
        if not url:
            continue
        actual_form = (filing.form_type or form_type).strip().upper()
        if actual_form in SKIP_FORM_TYPES:
            logger.debug("classify_sec_filings: skipping %s %s (noise form type)", sym, actual_form)
            continue
        if url in known_urls:
            result.filings_skipped_existing += 1
            continue
        acc = extract_accession_number(url)
        if acc and acc in known_accessions:
            # Already ingested via the RSS poller (different URL shape).
            # Skip the LLM call — the existing row is authoritative.
            result.filings_skipped_existing += 1
            continue
        classifiable_tuples.append((sym, form_type, actual_form, filing))

    # ── Classify with semaphore-bounded concurrency ───────────────────────────
    sem = asyncio.Semaphore(_SEC_LLM_CONCURRENCY)

    async def _classify_one(sym: str, form_type: str, actual_form: str, filing: object) -> None:
        company = symbol_map[sym]
        url = _normalize_sec_url(filing.url)

        if filing.filing_date:
            filing_date_str = filing.filing_date.isoformat()
        elif filing.accepted_date:
            filing_date_str = filing.accepted_date.date().isoformat()
        else:
            filing_date_str = ""

        async with sem:
            try:
                mkt_ctx: str | None = None
                if use_llm:
                    async with session_maker() as _ctx_session:
                        mkt_ctx = await get_market_context_for_single_symbol(
                            sym, session=_ctx_session
                        )

                cls = await classify_filing(
                    symbol=sym,
                    company=company,
                    form_type=actual_form,
                    filing_date=filing_date_str,
                    description="",
                    filing_url=url,
                    cik=filing.cik,
                    use_llm=use_llm,
                    market_context=mkt_ctx,
                )

                # 2C/2D: For high/medium filings that lack an AI summary (rule-only classifications),
                # trigger a targeted LLM call to generate category-specific trader summaries.
                if (
                    use_llm
                    and cls.impact_level in ("high", "medium")
                    and not cls.ai_summary
                    and cls.filing_content
                ):
                    try:
                        summary_llm = await classify_sec_filing(
                            company=company,
                            form_type=actual_form,
                            filing_date=filing_date_str,
                            description=cls.impact_reason or "",
                            filing_content=cls.filing_content,
                            market_context=mkt_ctx,
                            hint_category=cls.impact_category,
                        )
                        if summary_llm.ai_summary:
                            from dataclasses import replace as _dc_replace
                            cls = _dc_replace(
                                cls,
                                ai_summary=summary_llm.ai_summary,
                                trader_action=summary_llm.trader_action or cls.trader_action,
                                common_price_impact=summary_llm.common_price_impact or cls.common_price_impact,
                                preferred_price_impact=summary_llm.preferred_price_impact or cls.preferred_price_impact,
                                expected_price_move=summary_llm.expected_price_move if summary_llm.expected_price_move != "unknown" else cls.expected_price_move,
                                listing_status=summary_llm.listing_status or cls.listing_status,
                                key_dates=summary_llm.key_dates or cls.key_dates,
                                tender_details=summary_llm.tender_details or cls.tender_details,
                                classified_by=f"{cls.classified_by}+summary_llm",
                                llm_used=True,
                            )
                            logger.debug(
                                "classify_sec_filings: %s generated post-rule AI summary for %s/%s",
                                sym, cls.impact_level, cls.impact_category,
                            )
                    except LLMTransientError as exc:
                        logger.warning("classify_sec_filings: post-rule summary LLM failed for %s: %s", sym, exc)

                content_to_cache = cls.filing_content if cls.impact_level in ("high", "medium") else None
                accession = extract_accession_number(url)

                # Prefer the accession-number conflict target (canonical dedupe
                # key shared with poll_edgar_rss). Legacy URLs that don't parse
                # to an accession fall back to the filing_url unique index.
                #
                # accession_number is backed by a *partial* unique index
                # (WHERE accession_number IS NOT NULL). Postgres requires the
                # matching predicate on the ON CONFLICT clause, so we pass
                # index_where when targeting it.
                if accession:
                    conflict_kwargs: dict = {
                        "index_elements": ["accession_number"],
                        "index_where": SecFilingClassification.accession_number.isnot(None),
                    }
                else:
                    conflict_kwargs = {"index_elements": ["filing_url"]}

                stmt = pg_insert(SecFilingClassification).values(
                    filing_url=url,
                    accession_number=accession,
                    symbol=sym,
                    form_type=actual_form,
                    filing_date=filing_date_str or None,
                    impact_level=cls.impact_level,
                    impact_category=cls.impact_category,
                    impact_reason=cls.impact_reason,
                    affected_preferred_tickers=cls.affected_tickers or None,
                    expected_price_move=cls.expected_price_move,
                    matched_8k_items=cls.matched_8k_items or None,
                    keyword_score=cls.keyword_score,
                    matched_categories=cls.matched_categories or None,
                    classified_by=cls.classified_by,
                    classified_at=datetime.now(tz=timezone.utc),
                    filing_content_cache=content_to_cache or None,
                    ai_summary=cls.ai_summary or None,
                    trader_action=cls.trader_action or None,
                    common_price_impact=cls.common_price_impact or None,
                    preferred_price_impact=cls.preferred_price_impact or None,
                    listing_status=cls.listing_status,
                    key_dates=cls.key_dates,
                    tender_details=cls.tender_details,
                ).on_conflict_do_update(
                    **conflict_kwargs,
                    set_={
                        "impact_level": cls.impact_level,
                        "impact_category": cls.impact_category,
                        "impact_reason": cls.impact_reason,
                        "classified_by": cls.classified_by,
                        "classified_at": datetime.now(tz=timezone.utc),
                        "filing_content_cache": content_to_cache or None,
                        "ai_summary": cls.ai_summary or None,
                        "trader_action": cls.trader_action or None,
                        "common_price_impact": cls.common_price_impact or None,
                        "preferred_price_impact": cls.preferred_price_impact or None,
                        "listing_status": cls.listing_status,
                        "key_dates": cls.key_dates,
                        "tender_details": cls.tender_details,
                    },
                ).returning(SecFilingClassification.id)

                async with session_maker() as session:
                    returned = await session.execute(stmt)
                    inserted_id = returned.scalar_one_or_none()
                    await session.commit()

                known_urls.add(url)
                if accession:
                    known_accessions.add(accession)
                result.filings_classified += 1

                if cls.impact_level == "high":
                    result.high += 1
                    if inserted_id is not None:
                        schedule_dispatch("sec", int(inserted_id))
                        schedule_discord_dispatch("sec", int(inserted_id))
                elif cls.impact_level == "medium":
                    result.medium += 1
                else:
                    result.low += 1

                cat = cls.impact_category or "general"
                result.category_counts[cat] = result.category_counts.get(cat, 0) + 1
                samples = result.category_samples.setdefault(cat, [])
                if len(samples) < 3 and sym not in samples:
                    samples.append(sym)

                logger.debug(
                    "classify_sec_filings: %s %s %s -> %s (%s)",
                    sym, form_type, filing_date_str,
                    cls.impact_level, cls.impact_category,
                )

            except Exception as exc:
                result.errors += 1
                msg = f"{sym}/{form_type}/{url}: {type(exc).__name__}: {exc}"
                result.error_messages.append(msg)
                logger.error("classify_sec_filings: %s", msg)

    await asyncio.gather(*[
        _classify_one(sym, ft, af, filing)
        for sym, ft, af, filing in classifiable_tuples
    ])

    logger.info(
        "classify_sec_filings: symbols=%d fetched=%d classified=%d skipped=%d "
        "high=%d medium=%d low=%d errors=%d",
        result.symbols_processed,
        result.filings_fetched,
        result.filings_classified,
        result.filings_skipped_existing,
        result.high,
        result.medium,
        result.low,
        result.errors,
    )
    return result
