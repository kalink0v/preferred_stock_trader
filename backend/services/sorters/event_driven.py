"""
Event-driven sorters — news/filing correlation with unusual volume.

Phase 2 sorters:
  unusual_vol_news      — volume > 3x avg AND high/medium news within last 24h
  unusual_vol_no_news   — volume > 3x avg AND NO classified news in last 48h
  sec_filing_reaction   — price move > 1% on same day as high/medium SEC filing

Design notes:
  - Symbol matching uses BOTH the security's own symbol AND its common_stock_symbol
    (news and SEC filings are typically tagged to the parent common stock)
  - Time windows are generous (24h for news, 48h for no-news) to catch pre-market
    and after-hours events
  - The thin-liquidity guard (avg_volume_10d >= MIN_AVG_VOLUME) prevents noise
    from micro-cap illiquid issues
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from models.news_article import NewsArticle
from models.price import Price
from models.sec_filing_classification import SecFilingClassification
from models.security import Security
from services.sorter_engine import SorterMatch, registry

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Thresholds
# ---------------------------------------------------------------------------

MIN_AVG_VOLUME = 500

# unusual_vol_news / unusual_vol_no_news
UNUSUAL_VOL_RATIO = 3.0               # volume / avg_volume_10d threshold
NEWS_WINDOW_HOURS = 24                # hours back to look for news
NO_NEWS_WINDOW_HOURS = 48             # hours back to confirm silence

# sec_filing_reaction
SEC_PRICE_MOVE_THRESHOLD_PCT = 1.0    # |change_pct| threshold for preferred/baby bonds
SEC_FILING_WINDOW_DAYS = 1            # days back to look for a filing on "the same day"

SORTER_FAMILY = "event_driven"
SORTER_UNUSUAL_VOL_NEWS = "unusual_vol_news"
SORTER_UNUSUAL_VOL_NO_NEWS = "unusual_vol_no_news"
SORTER_SEC_FILING_REACTION = "sec_filing_reaction"


# ---------------------------------------------------------------------------
# Shared data loader
# ---------------------------------------------------------------------------


async def _load_event_driven_data(session: AsyncSession):
    """
    Load securities with unusual volume (volume > UNUSUAL_VOL_RATIO × avg_volume_10d).
    Returns:
      - unusual_vol_rows: list of (security_id, symbol, common_stock_symbol, ...)
      - symbol_set_by_sec: dict[security_id → set of symbols to look for in news/filings]
    """
    stmt = (
        select(
            Security.id.label("security_id"),
            Security.symbol,
            Security.common_stock_symbol,
            Security.company_name,
            Price.last,
            Price.change_pct,
            Price.volume,
            Price.avg_volume_10d,
        )
        .join(Price, Price.security_id == Security.id)
        .where(
            Security.is_active.is_(True),
            Price.avg_volume_10d.is_not(None),
            Price.avg_volume_10d > MIN_AVG_VOLUME,
            Price.volume.is_not(None),
            Price.volume > Price.avg_volume_10d * UNUSUAL_VOL_RATIO,
        )
    )
    return (await session.execute(stmt)).all()


# ---------------------------------------------------------------------------
# Sorter: unusual_vol_news
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_unusual_vol_news(session: AsyncSession) -> list[SorterMatch]:
    """
    Unusual Volume + News.

    Flags securities where:
      - volume > 3× avg_volume_10d today
      - At least one classified news article (high or medium impact)
        tagged to this security or its parent common, published in the last 24h

    Confidence:
      - high: impact_level = 'high'
      - medium: impact_level = 'medium'
    """
    evaluate_unusual_vol_news._sorter_id = SORTER_UNUSUAL_VOL_NEWS

    unusual_rows = await _load_event_driven_data(session)
    if not unusual_rows:
        return []

    # Build lookup: common_symbol → [security rows] and symbol → [security rows]
    sec_by_symbol: dict[str, list] = {}
    for row in unusual_rows:
        sec_by_symbol.setdefault(row.symbol, []).append(row)
        if row.common_stock_symbol:
            sec_by_symbol.setdefault(row.common_stock_symbol, []).append(row)

    # Load recent news
    cutoff = datetime.now(timezone.utc) - timedelta(hours=NEWS_WINDOW_HOURS)
    news_stmt = (
        select(
            NewsArticle.id,
            NewsArticle.headline,
            NewsArticle.tagged_symbols,
            NewsArticle.affected_preferred_tickers,
            NewsArticle.impact_level,
            NewsArticle.impact_category,
            NewsArticle.published_at,
        )
        .where(
            NewsArticle.published_at >= cutoff,
            NewsArticle.impact_level.in_(["high", "medium"]),
        )
        .order_by(NewsArticle.published_at.desc())
    )
    news_rows = (await session.execute(news_stmt)).all()

    # Build: security_id → best news hit
    best_news_by_sec: dict[int, dict] = {}
    for article in news_rows:
        all_tagged: set[str] = set()
        if article.tagged_symbols:
            all_tagged.update(s.upper() for s in article.tagged_symbols)
        if article.affected_preferred_tickers:
            all_tagged.update(s.upper() for s in article.affected_preferred_tickers)

        for tag in all_tagged:
            for sec_row in sec_by_symbol.get(tag, []):
                sec_id = sec_row.security_id
                # Keep the highest-impact article per security
                existing = best_news_by_sec.get(sec_id)
                if existing is None or (
                    article.impact_level == "high" and existing["impact_level"] != "high"
                ):
                    best_news_by_sec[sec_id] = {
                        "article_id": article.id,
                        "headline": article.headline[:200] if article.headline else None,
                        "impact_level": article.impact_level,
                        "impact_category": article.impact_category,
                        "published_at": article.published_at.isoformat(),
                        "tag_matched": tag,
                    }

    # Build matches for securities that appear in both unusual_vol and best_news
    already_seen: set[int] = set()
    matches: list[SorterMatch] = []
    for row in unusual_rows:
        sec_id = row.security_id
        if sec_id in already_seen:
            continue
        already_seen.add(sec_id)

        news_hit = best_news_by_sec.get(sec_id)
        if news_hit is None:
            continue

        vol_ratio = float(row.volume) / float(row.avg_volume_10d)
        confidence = "high" if news_hit["impact_level"] == "high" else "medium"

        matches.append(
            SorterMatch(
                security_id=sec_id,
                sorter_id=SORTER_UNUSUAL_VOL_NEWS,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata={
                    "volume_ratio": round(vol_ratio, 2),
                    "change_pct": float(row.change_pct) if row.change_pct else None,
                    "news_headline": news_hit["headline"],
                    "news_impact_level": news_hit["impact_level"],
                    "news_impact_category": news_hit["impact_category"],
                    "news_published_at": news_hit["published_at"],
                    "tag_matched": news_hit["tag_matched"],
                },
                expires_delta=timedelta(hours=12),
            )
        )

    logger.info("unusual_vol_news: %d matches", len(matches))
    return matches


evaluate_unusual_vol_news._sorter_id = SORTER_UNUSUAL_VOL_NEWS


# ---------------------------------------------------------------------------
# Sorter: unusual_vol_no_news
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_unusual_vol_no_news(session: AsyncSession) -> list[SorterMatch]:
    """
    Unusual Volume + No News — the "why?" signal.

    Flags securities where:
      - volume > 3× avg_volume_10d today
      - NO classified news (any impact level) tagged to this security or its
        parent common has appeared in the last 48h

    Confidence: always "medium" (unexplained volume spike is interesting but uncertain).
    """
    evaluate_unusual_vol_no_news._sorter_id = SORTER_UNUSUAL_VOL_NO_NEWS

    unusual_rows = await _load_event_driven_data(session)
    if not unusual_rows:
        return []

    # Build all symbols to look up in news (both preferred and common)
    all_symbols: set[str] = set()
    for row in unusual_rows:
        all_symbols.add(row.symbol.upper())
        if row.common_stock_symbol:
            all_symbols.add(row.common_stock_symbol.upper())

    # Load any recent news (regardless of impact level) for those symbols
    cutoff_48h = datetime.now(timezone.utc) - timedelta(hours=NO_NEWS_WINDOW_HOURS)
    news_stmt = (
        select(NewsArticle.tagged_symbols, NewsArticle.affected_preferred_tickers)
        .where(NewsArticle.published_at >= cutoff_48h)
    )
    news_rows = (await session.execute(news_stmt)).all()

    # Build set of symbols that DO have recent news coverage
    has_news: set[str] = set()
    for article in news_rows:
        if article.tagged_symbols:
            has_news.update(s.upper() for s in article.tagged_symbols)
        if article.affected_preferred_tickers:
            has_news.update(s.upper() for s in article.affected_preferred_tickers)

    # Flag securities where NEITHER their symbol NOR their common_stock_symbol
    # appears in the recent news set
    already_seen: set[int] = set()
    matches: list[SorterMatch] = []
    for row in unusual_rows:
        sec_id = row.security_id
        if sec_id in already_seen:
            continue
        already_seen.add(sec_id)

        sym = row.symbol.upper()
        common_sym = row.common_stock_symbol.upper() if row.common_stock_symbol else None

        if sym in has_news:
            continue
        if common_sym and common_sym in has_news:
            continue

        vol_ratio = float(row.volume) / float(row.avg_volume_10d)
        matches.append(
            SorterMatch(
                security_id=sec_id,
                sorter_id=SORTER_UNUSUAL_VOL_NO_NEWS,
                sorter_family=SORTER_FAMILY,
                confidence="medium",
                metadata={
                    "volume_ratio": round(vol_ratio, 2),
                    "change_pct": float(row.change_pct) if row.change_pct else None,
                    "last": float(row.last) if row.last else None,
                    "no_news_window_hours": NO_NEWS_WINDOW_HOURS,
                },
                expires_delta=timedelta(hours=12),
            )
        )

    logger.info("unusual_vol_no_news: %d matches", len(matches))
    return matches


evaluate_unusual_vol_no_news._sorter_id = SORTER_UNUSUAL_VOL_NO_NEWS


# ---------------------------------------------------------------------------
# Sorter: sec_filing_reaction
# ---------------------------------------------------------------------------


@registry.register
async def evaluate_sec_filing_reaction(session: AsyncSession) -> list[SorterMatch]:
    """
    SEC Filing Reaction.

    Flags securities where:
      - |change_pct| > SEC_PRICE_MOVE_THRESHOLD_PCT (1%) today
      - A high or medium impact SEC filing was classified for this security
        or its parent common within the last SEC_FILING_WINDOW_DAYS day(s)

    Confidence:
      - high: impact_level = 'high'
      - medium: impact_level = 'medium'
    """
    evaluate_sec_filing_reaction._sorter_id = SORTER_SEC_FILING_REACTION

    # Load securities with meaningful price moves today
    price_stmt = (
        select(
            Security.id.label("security_id"),
            Security.symbol,
            Security.common_stock_symbol,
            Price.last,
            Price.change_pct,
            Price.avg_volume_10d,
        )
        .join(Price, Price.security_id == Security.id)
        .where(
            Security.is_active.is_(True),
            Price.change_pct.is_not(None),
            # Use absolute value via case expression workaround (SQLAlchemy func)
        )
    )
    all_price_rows = (await session.execute(price_stmt)).all()

    # Filter to meaningful moves in Python
    moving_rows = [
        row for row in all_price_rows
        if row.change_pct is not None and abs(float(row.change_pct)) >= SEC_PRICE_MOVE_THRESHOLD_PCT
    ]
    if not moving_rows:
        return []

    # Build symbol lookup
    sec_by_symbol: dict[str, list] = {}
    for row in moving_rows:
        sec_by_symbol.setdefault(row.symbol.upper(), []).append(row)
        if row.common_stock_symbol:
            sec_by_symbol.setdefault(row.common_stock_symbol.upper(), []).append(row)

    # Load recent high/medium SEC filings
    from datetime import date
    cutoff_date = (date.today() - timedelta(days=SEC_FILING_WINDOW_DAYS)).isoformat()
    filings_stmt = (
        select(
            SecFilingClassification.id,
            SecFilingClassification.symbol,
            SecFilingClassification.form_type,
            SecFilingClassification.filing_date,
            SecFilingClassification.impact_level,
            SecFilingClassification.impact_category,
            SecFilingClassification.impact_reason,
            SecFilingClassification.affected_preferred_tickers,
        )
        .where(
            SecFilingClassification.impact_level.in_(["high", "medium"]),
            SecFilingClassification.filing_date >= cutoff_date,
        )
        .order_by(SecFilingClassification.filing_date.desc())
    )
    filing_rows = (await session.execute(filings_stmt)).all()

    # Build: security_id → best filing hit
    best_filing_by_sec: dict[int, dict] = {}
    for filing in filing_rows:
        sym = filing.symbol.upper() if filing.symbol else None

        # Match via common stock symbol
        matched_secs: list = []
        if sym:
            matched_secs.extend(sec_by_symbol.get(sym, []))

        # Also match via affected_preferred_tickers
        if filing.affected_preferred_tickers:
            for ticker in filing.affected_preferred_tickers:
                matched_secs.extend(sec_by_symbol.get(ticker.upper(), []))

        for sec_row in matched_secs:
            sec_id = sec_row.security_id
            existing = best_filing_by_sec.get(sec_id)
            if existing is None or (
                filing.impact_level == "high" and existing["impact_level"] != "high"
            ):
                best_filing_by_sec[sec_id] = {
                    "filing_id": filing.id,
                    "filing_symbol": filing.symbol,
                    "form_type": filing.form_type,
                    "filing_date": filing.filing_date,
                    "impact_level": filing.impact_level,
                    "impact_category": filing.impact_category,
                    "impact_reason": (filing.impact_reason or "")[:200] if filing.impact_reason else None,
                }

    already_seen: set[int] = set()
    matches: list[SorterMatch] = []
    for row in moving_rows:
        sec_id = row.security_id
        if sec_id in already_seen:
            continue
        already_seen.add(sec_id)

        filing_hit = best_filing_by_sec.get(sec_id)
        if filing_hit is None:
            continue

        change_pct_f = float(row.change_pct)
        confidence = "high" if filing_hit["impact_level"] == "high" else "medium"

        matches.append(
            SorterMatch(
                security_id=sec_id,
                sorter_id=SORTER_SEC_FILING_REACTION,
                sorter_family=SORTER_FAMILY,
                confidence=confidence,
                metadata={
                    "change_pct": round(change_pct_f, 4),
                    "last": float(row.last) if row.last else None,
                    "filing_symbol": filing_hit["filing_symbol"],
                    "form_type": filing_hit["form_type"],
                    "filing_date": filing_hit["filing_date"],
                    "impact_level": filing_hit["impact_level"],
                    "impact_category": filing_hit["impact_category"],
                    "impact_reason": filing_hit["impact_reason"],
                },
                expires_delta=timedelta(hours=24),
            )
        )

    logger.info("sec_filing_reaction: %d matches", len(matches))
    return matches


evaluate_sec_filing_reaction._sorter_id = SORTER_SEC_FILING_REACTION
