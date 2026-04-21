"""
EDGAR RSS poller job.

Polls 3 EDGAR Atom feeds every 2 minutes, filters entries to only those whose
CIK matches a security we track, skips accession numbers already classified,
and immediately classifies each new matching filing.

This replaces the 30-minute FMP-scan as the primary real-time SEC signal.
The FMP-based classify_sec_filings_30min job is kept as a catch-up safety net.
"""

from __future__ import annotations

import asyncio
import logging
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone

import httpx
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from config import settings
from database import job_session_maker
from jobs.post_discord_alerts import schedule_discord_dispatch
from jobs.post_twitter_alerts import schedule_dispatch
from models.sec_filing_classification import SecFilingClassification
from models.security import Security
from services.edgar_accession import extract_accession_number
from services.llm_classifier import LLMTransientError, classify_sec_filing
from services.sec_filing_classifier import classify_filing

logger = logging.getLogger(__name__)

# EDGAR Atom feeds — current filings for each form type (last 40 entries)
_EDGAR_ATOM_FEEDS = [
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=8-K&count=40&output=atom",
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=424B5&count=40&output=atom",
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=6-K&count=40&output=atom",
    "https://www.sec.gov/cgi-bin/browse-edgar?action=getcurrent&type=S-3&count=40&output=atom",
]

_ATOM_NS = "http://www.w3.org/2005/Atom"

# SEC EDGAR fair-use headers
_HEADERS = {
    "User-Agent": "PreferredStockTrader/1.0 (contact@preferredstocktrader.com)",
    "Accept-Encoding": "gzip, deflate",
    "Accept": "application/xml,application/atom+xml",
}

_SEC_LLM_CONCURRENCY = 3


@dataclass
class EdgarRssEntry:
    accession_no: str
    cik: str
    form_type: str
    filing_url: str
    filed_at: str  # ISO date string YYYY-MM-DD


@dataclass
class PollEdgarRssResult:
    feeds_fetched: int = 0
    entries_parsed: int = 0
    entries_matched_cik: int = 0
    entries_skipped_existing: int = 0
    filings_classified: int = 0
    high: int = 0
    medium: int = 0
    low: int = 0
    errors: int = 0
    error_messages: list[str] = field(default_factory=list)
    skipped_no_llm_key: bool = False


def _parse_atom_feed_entries(xml_text: str) -> list[EdgarRssEntry]:
    """
    Parse EDGAR Atom feed (getcurrent action).

    Real EDGAR entry format verified against live feed:
      <entry>
        <title>8-K - Acme Corp (0001234567) (Filer)</title>
        <link rel="alternate" type="text/html"
              href="https://www.sec.gov/Archives/edgar/data/1234567/000123456726000001/0001234567-26-000001-index.htm"/>
        <id>urn:tag:sec.gov,2008:accession-number=0001234567-26-000001</id>
        <category scheme="https://www.sec.gov/" label="form type" term="8-K"/>
        <updated>2026-04-09T14:30:00-04:00</updated>
      </entry>

    The CIK is in the <link> href path.  The <id> is a URN, not a URL.
    """
    entries: list[EdgarRssEntry] = []
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        logger.warning("poll_edgar_rss: XML parse error: %s", exc)
        return entries

    ns = {"atom": _ATOM_NS}

    for entry in root.findall("atom:entry", ns):
        link_el = entry.find("atom:link", ns)
        id_el = entry.find("atom:id", ns)
        title_el = entry.find("atom:title", ns)
        updated_el = entry.find("atom:updated", ns)
        category_el = entry.find("atom:category", ns)

        if link_el is None:
            continue

        # The Archives URL (with CIK) is in <link href>, NOT in <id>
        href = link_el.get("href", "")
        if not href or "/Archives/edgar/data/" not in href:
            continue

        # CIK from path: /Archives/edgar/data/{CIK}/...
        parts = href.split("/Archives/edgar/data/")[-1].split("/")
        if not parts or not parts[0].isdigit():
            continue
        cik = str(int(parts[0]))  # strip leading zeros

        # Accession number from <id> URN:
        # urn:tag:sec.gov,2008:accession-number=0001234567-26-000001
        id_text = (id_el.text or "").strip() if id_el is not None else ""
        accession_no = ""
        if "accession-number=" in id_text:
            accession_no = id_text.split("accession-number=")[-1].strip()
        # Fallback: derive from the index filename in the link href
        if not accession_no and len(parts) >= 3:
            filename = parts[-1]
            if filename.endswith("-index.htm"):
                accession_no = filename[: -len("-index.htm")]

        # Form type from <category term="..."> or <title>
        form_type = ""
        if category_el is not None:
            form_type = (category_el.get("term") or "").strip()
        if not form_type:
            title_text = (title_el.text or "").strip() if title_el is not None else ""
            if " - " in title_text:
                form_type = title_text.split(" - ")[0].strip()

        # Filed date from <updated>
        updated_text = (updated_el.text or "").strip() if updated_el is not None else ""
        try:
            filed_at = datetime.fromisoformat(updated_text.replace("Z", "+00:00")).strftime("%Y-%m-%d")
        except (ValueError, AttributeError):
            filed_at = updated_text[:10] if len(updated_text) >= 10 else ""

        entries.append(EdgarRssEntry(
            accession_no=accession_no or href,
            cik=cik,
            form_type=form_type,
            filing_url=href,
            filed_at=filed_at,
        ))

    return entries


async def poll_edgar_rss(
    *,
    session_maker: async_sessionmaker = job_session_maker,
    http_client: httpx.AsyncClient | None = None,
) -> PollEdgarRssResult:
    """
    Poll 3 EDGAR Atom feeds, classify any new filings from tracked issuers.

    Steps:
    1. Load known CIKs from securities table
    2. Fetch 3 EDGAR Atom feeds concurrently
    3. Parse → filter by known CIK → skip already-classified URLs
    4. Classify new matches (semaphore-bounded concurrency)
    5. Upsert results to sec_filing_classifications
    """
    result = PollEdgarRssResult()

    use_llm = bool((settings.llm_api_key or "").strip())
    if not use_llm:
        result.skipped_no_llm_key = True
        logger.info("poll_edgar_rss: LLM_API_KEY not set; using rule-only classification.")

    own_client = http_client is None
    if own_client:
        http_client = httpx.AsyncClient(headers=_HEADERS, timeout=20.0)

    try:
        # 1. Load known CIKs → {cik: (symbol, company_name)}.
        #    Prefer the parent common-stock ticker when the matched Security
        #    row has one, so filings land under e.g. "SLG" instead of "SLGPI".
        #    This matches jobs.fmp_parent_symbols.effective_fmp_symbol and
        #    keeps the FMP and RSS paths aligned so the accession upsert
        #    collapses them to a single row. setdefault makes the first row
        #    win; the ORDER BY ensures common-linked rows (common_stock_symbol
        #    NOT NULL) precede preferred-only rows for the same CIK.
        async with session_maker() as session:
            rows = await session.execute(
                select(
                    Security.cik,
                    Security.symbol,
                    Security.common_stock_symbol,
                    Security.company_name,
                )
                .where(Security.cik.isnot(None))
                .order_by(
                    Security.common_stock_symbol.is_(None),
                    Security.symbol.asc(),
                )
            )
            known_ciks: dict[str, tuple[str, str]] = {}
            for row in rows.all():
                if not row.cik:
                    continue
                effective = (row.common_stock_symbol or row.symbol or "").strip().upper()
                if not effective:
                    continue
                known_ciks.setdefault(str(row.cik), (effective, row.company_name))

        if not known_ciks:
            logger.info("poll_edgar_rss: no CIKs in DB — run sync-cik-mappings first.")
            return result

        # 2. Fetch all 3 EDGAR Atom feeds concurrently
        async def _fetch_feed(url: str) -> str | None:
            try:
                resp = await http_client.get(url)
                resp.raise_for_status()
                return resp.text
            except Exception as exc:
                msg = f"Failed to fetch {url}: {exc}"
                logger.warning("poll_edgar_rss: %s", msg)
                result.error_messages.append(msg)
                result.errors += 1
                return None

        feed_texts = await asyncio.gather(*[_fetch_feed(url) for url in _EDGAR_ATOM_FEEDS])
        result.feeds_fetched = sum(1 for t in feed_texts if t is not None)

        # 3. Parse feeds and filter
        all_entries: list[EdgarRssEntry] = []
        for text in feed_texts:
            if text is None:
                continue
            all_entries.extend(_parse_atom_feed_entries(text))

        result.entries_parsed = len(all_entries)

        # Filter to only entries with a known CIK
        matched_entries = [e for e in all_entries if e.cik in known_ciks]
        result.entries_matched_cik = len(matched_entries)

        if not matched_entries:
            logger.debug(
                "poll_edgar_rss: feeds=%d entries=%d no CIK matches",
                result.feeds_fetched, result.entries_parsed,
            )
            return result

        # 4. Skip already-classified filings. We look up by both filing_url
        #    (exact URL match) and accession_number (canonical key shared with
        #    the FMP-based classify_sec_filings job), so a filing ingested via
        #    FMP's finalLink URL won't get a second LLM call here just because
        #    the Atom-index URL string differs.
        matched_urls = {e.filing_url for e in matched_entries}
        entry_accessions: dict[str, str] = {}
        for e in matched_entries:
            acc = extract_accession_number(e.filing_url) or (
                e.accession_no if "-" in e.accession_no else None
            )
            if acc:
                entry_accessions[e.filing_url] = acc

        async with session_maker() as session:
            existing_urls_res = await session.execute(
                select(SecFilingClassification.filing_url)
                .where(SecFilingClassification.filing_url.in_(matched_urls))
            )
            known_urls: set[str] = {row[0] for row in existing_urls_res.all()}

            known_accessions: set[str] = set()
            if entry_accessions:
                existing_acc_res = await session.execute(
                    select(SecFilingClassification.accession_number)
                    .where(
                        SecFilingClassification.accession_number.in_(
                            set(entry_accessions.values())
                        )
                    )
                )
                known_accessions = {
                    row[0] for row in existing_acc_res.all() if row[0]
                }

        def _is_new(entry: EdgarRssEntry) -> bool:
            if entry.filing_url in known_urls:
                return False
            acc = entry_accessions.get(entry.filing_url)
            if acc and acc in known_accessions:
                return False
            return True

        new_entries = [e for e in matched_entries if _is_new(e)]
        result.entries_skipped_existing = len(matched_entries) - len(new_entries)

        if not new_entries:
            logger.debug(
                "poll_edgar_rss: %d matched CIK entries, all already classified",
                result.entries_matched_cik,
            )
            return result

        logger.info(
            "poll_edgar_rss: %d new entries to classify (matched=%d skipped=%d)",
            len(new_entries), result.entries_matched_cik, result.entries_skipped_existing,
        )

        # 5. Classify with semaphore-bounded concurrency
        sem = asyncio.Semaphore(_SEC_LLM_CONCURRENCY)

        async def _classify_one(entry: EdgarRssEntry) -> None:
            symbol, company = known_ciks[entry.cik]
            async with sem:
                try:
                    cls = await classify_filing(
                        symbol=symbol,
                        company=company,
                        form_type=entry.form_type,
                        filing_date=entry.filed_at,
                        description="",
                        filing_url=entry.filing_url,
                        cik=entry.cik,
                        use_llm=use_llm,
                        market_context=None,
                    )

                    # Post-rule LLM summary for high/medium filings (same as FMP job)
                    if (
                        use_llm
                        and cls.impact_level in ("high", "medium")
                        and not cls.ai_summary
                        and cls.filing_content
                    ):
                        try:
                            summary_llm = await classify_sec_filing(
                                company=company,
                                form_type=entry.form_type,
                                filing_date=entry.filed_at,
                                description=cls.impact_reason or "",
                                filing_content=cls.filing_content,
                                market_context=None,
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
                                    classified_by=f"{cls.classified_by}+summary_llm",
                                    llm_used=True,
                                )
                        except LLMTransientError as exc:
                            logger.warning(
                                "poll_edgar_rss: post-rule LLM summary failed for %s/%s: %s",
                                symbol, entry.form_type, exc,
                            )

                    content_to_cache = cls.filing_content if cls.impact_level in ("high", "medium") else None
                    accession = entry_accessions.get(entry.filing_url) or extract_accession_number(entry.filing_url)

                    # accession_number is backed by a *partial* unique index
                    # (WHERE accession_number IS NOT NULL). Postgres requires
                    # the matching predicate on the ON CONFLICT clause, so we
                    # pass index_where when targeting it. Legacy rows without
                    # a parseable accession fall back to the filing_url unique
                    # index.
                    if accession:
                        conflict_kwargs: dict = {
                            "index_elements": ["accession_number"],
                            "index_where": SecFilingClassification.accession_number.isnot(None),
                        }
                    else:
                        conflict_kwargs = {"index_elements": ["filing_url"]}

                    stmt = pg_insert(SecFilingClassification).values(
                        filing_url=entry.filing_url,
                        accession_number=accession,
                        symbol=symbol,
                        form_type=entry.form_type,
                        filing_date=entry.filed_at or None,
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
                        },
                    ).returning(SecFilingClassification.id)

                    async with session_maker() as session:
                        returned = await session.execute(stmt)
                        inserted_id = returned.scalar_one_or_none()
                        await session.commit()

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

                    logger.debug(
                        "poll_edgar_rss: %s %s -> %s (%s)",
                        symbol, entry.form_type, cls.impact_level, cls.impact_category,
                    )

                except Exception as exc:
                    result.errors += 1
                    msg = f"{symbol}/{entry.form_type}/{entry.filing_url}: {type(exc).__name__}: {exc}"
                    result.error_messages.append(msg)
                    logger.error("poll_edgar_rss: %s", msg)

        await asyncio.gather(*[_classify_one(e) for e in new_entries])

    finally:
        if own_client:
            await http_client.aclose()

    logger.info(
        "poll_edgar_rss: feeds=%d entries=%d matched=%d skipped=%d classified=%d "
        "high=%d medium=%d low=%d errors=%d",
        result.feeds_fetched,
        result.entries_parsed,
        result.entries_matched_cik,
        result.entries_skipped_existing,
        result.filings_classified,
        result.high,
        result.medium,
        result.low,
        result.errors,
    )
    return result
