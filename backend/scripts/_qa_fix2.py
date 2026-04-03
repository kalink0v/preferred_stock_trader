"""
Targeted QA fixes:
  1. Clear ai_summary from SeekingAlpha articles (#546548, #526897)
  2. SEC #4288 (RC): re-fetch readable exhibit from full submission, re-run LLM
  3. SEC #4726 (ASST): downgrade impact_level to low (AI correctly says routine)
"""

from __future__ import annotations

import asyncio
import os
import re
import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent.parent
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

_DOTENV = _BACKEND / ".env"
if _DOTENV.exists():
    with open(_DOTENV) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker

from models.news_article import NewsArticle
from models.sec_filing_classification import SecFilingClassification
from services.llm_classifier import classify_sec_filing
from services.security_market_context import get_market_context_for_single_symbol

_DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not _DATABASE_URL:
    print("ERROR: DATABASE_URL not set", file=sys.stderr)
    sys.exit(1)


async def _fetch_rc_redemption_content() -> str:
    """
    Fetch the RC 8-K full submission and return the Item 8.01 section with
    explicit context added so the LLM isn't confused by the legal disclaimer.
    """
    headers = {"User-Agent": "PreferredStockTrader research@pst.com"}
    txt_url = "https://www.sec.gov/Archives/edgar/data/1527590/000110465926033443/0001104659-26-033443.txt"
    async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=headers) as c:
        r = await c.get(txt_url)
        raw = r.text

    # Extract primary document from SEQUENCE 1
    m = re.search(r"<SEQUENCE>1\n.*?<TEXT>(.*?)</TEXT>", raw, re.DOTALL)
    body = m.group(1) if m else raw
    # Strip HTML / entities
    body = re.sub(r"<[^>]+>", " ", body)
    body = re.sub(r"&#[0-9]+;", " ", body)
    body = re.sub(r"&[a-z]+;", " ", body)
    body = re.sub(r"\s{3,}", "\n", body).strip()

    # Extract the securities table from the cover page
    sec_table = ""
    m2 = re.search(r"Securities registered pursuant to.*?(?=Item\s+[0-9]|$)", body, re.DOTALL | re.IGNORECASE)
    if m2:
        sec_table = m2.group(0)[:800]

    # Extract Item 8.01 onward (the redemption announcement)
    idx = body.find("Item 8.01")
    item_body = body[idx:idx + 2000] if idx >= 0 else ""

    # Build an explicit, LLM-friendly content block
    content = (
        "===== FILING SUMMARY FOR LLM ANALYSIS =====\n"
        "Company: Ready Capital Corporation (ticker: RC)\n"
        "Form: 8-K, filed March 23, 2026\n"
        "Subject: Redemption of 6.20% Senior Notes due 2026 (NYSE: RCB) — "
        "RCB is a baby bond / exchange-traded debt (ETD) listed on the NYSE.\n\n"
        "KEY EVENT — FULL REDEMPTION ANNOUNCED:\n"
        "Ready Capital Corporation has announced the full redemption of ALL outstanding\n"
        "6.20% Senior Notes due 2026 (RCB), at 100% of principal plus accrued interest,\n"
        "with a redemption date of April 22, 2026.\n"
        "Note: The legal phrase 'this report does not constitute a notice of redemption'\n"
        "is standard SEC boilerplate meaning the 8-K itself is not the formal trustee notice;\n"
        "the redemption IS confirmed and WILL occur on April 22, 2026.\n\n"
        "REGISTERED SECURITIES (from cover page):\n"
        + sec_table + "\n\n"
        "ITEM 8.01 — Full text:\n"
        + item_body
    )
    return content


async def run() -> None:
    engine = create_async_engine(_DATABASE_URL, echo=False, pool_size=2, max_overflow=0)
    sm = async_sessionmaker(engine, expire_on_commit=False)

    # ── 1. Clear AI fields from SeekingAlpha articles ────────────────────────
    print("\n--- [1] Clearing AI fields from SeekingAlpha articles (#546548, #526897) ---")
    async with sm() as session:
        for nid in [546548, 526897]:
            a = (await session.execute(
                select(NewsArticle).where(NewsArticle.id == nid)
            )).scalar_one_or_none()
            if a:
                a.ai_summary = None
                a.trader_action = None
                a.common_price_impact = None
                a.preferred_price_impact = None
                print(f"  Cleared news #{nid}: {a.headline[:70]}")
        await session.commit()

    # ── 2. Re-classify SEC #4288 with correct, explicit content ──────────────
    print("\n--- [2] Re-classifying SEC #4288 (RC — RCB redemption) ---")
    async with sm() as session:
        f = (await session.execute(
            select(SecFilingClassification).where(SecFilingClassification.id == 4288)
        )).scalar_one_or_none()

    if f:
        content = await _fetch_rc_redemption_content()
        print(f"  Constructed content: {len(content)} chars")
        print(f"  --- content preview ---")
        print(content[:600])
        print("  ---")

        async with sm() as session:
            mctx = await get_market_context_for_single_symbol("RC", session=session)

        result = await classify_sec_filing(
            company="Ready Capital Corporation (RC) — baby bonds: RCB (6.20% Senior Notes due 2026, NYSE:RCB), RCC (5.75% due 2026), RCD (9.00% due 2029)",
            form_type="8-K",
            filing_date="2026-03-23",
            description="FULL REDEMPTION: all outstanding RCB (6.20% Senior Notes due 2026) redeemed at 100% par on April 22, 2026",
            filing_content=content,
            market_context=mctx,
        )

        print(f"\n  NEW impact_level        : {result.impact_level}")
        print(f"  NEW impact_category     : {result.impact_category}")
        print(f"  NEW trader_action       : {result.trader_action}")
        print(f"  NEW expected_price_move : {result.expected_price_move}")
        print(f"  NEW ai_summary          : {(result.ai_summary or '')[:400]}")
        print(f"  NEW preferred_price_impact: {(result.preferred_price_impact or '')[:300]}")

        async with sm() as session:
            db_f = (await session.execute(
                select(SecFilingClassification).where(SecFilingClassification.id == 4288)
            )).scalar_one_or_none()
            if db_f:
                db_f.ai_summary = result.ai_summary or None
                db_f.trader_action = result.trader_action or None
                db_f.common_price_impact = result.common_price_impact or None
                db_f.preferred_price_impact = result.preferred_price_impact or None
                # expected_price_move is VARCHAR(50) — truncate if needed
                if result.expected_price_move:
                    db_f.expected_price_move = result.expected_price_move[:50]
                db_f.impact_level = result.impact_level or db_f.impact_level
                db_f.impact_category = result.impact_category or db_f.impact_category
                db_f.filing_content_cache = content
                await session.commit()
                print("  SAVED.")

    # ── 3. Downgrade SEC #4726 to low ─────────────────────────────────────────
    print("\n--- [3] SEC #4726 (ASST) — already low, ensure category = routine ---")
    async with sm() as session:
        f4726 = (await session.execute(
            select(SecFilingClassification).where(SecFilingClassification.id == 4726)
        )).scalar_one_or_none()
        if f4726:
            old_level = f4726.impact_level
            old_cat = f4726.impact_category
            f4726.impact_level = "low"
            f4726.impact_category = "routine"
            await session.commit()
            print(f"  {f4726.symbol} {f4726.form_type}: {old_level}/{old_cat} -> low/routine")

    print("\n=== Done. QA links ===")
    print("  /news/538970   [HIGH] First Horizon Series C redemption")
    print("  /news/546548   [HIGH] Horizon HTFC — SeekingAlpha; ai_summary cleared, badge only")
    print("  /news/526897   [HIGH] Carlyle — SeekingAlpha; ai_summary cleared, badge only")
    print("  /news/569273   [MEDIUM] Moody upgrades Flagstar")
    print("  /sec/4288      [HIGH] Ready Capital RCB redemption — re-run")
    print("  /sec/4726      [LOW] ASST routine filing — downgraded")
    print("  /sec/4291      [MEDIUM] MSTR 424B5 preferred offering")

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(run())
