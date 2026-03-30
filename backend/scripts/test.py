#!/usr/bin/env python3
"""
QA script: preferred-only securities (NULL common_stock_symbol) → FMP + classifier.

Run from the backend directory so `backend/.env` loads:

    cd backend
    python scripts/test.py

Environment:
  LIMIT   — max symbols to probe after priority list (default 35)
  LOOKBACK_DAYS — SEC filing date window (default 90)

Requires DATABASE_URL, FMP_API_KEY. LLM is optional; classification uses
rule-only when LLM_API_KEY is unset.

This script is not run by pytest (live FMP + DB).
"""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import date, timedelta
from pathlib import Path

# Resolve package root (backend/)
_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from sqlalchemy import select  # noqa: E402

from config import settings  # noqa: E402
from database import job_session_maker  # noqa: E402
from jobs.fmp_parent_symbols import effective_fmp_symbol  # noqa: E402
from models.security import Security  # noqa: E402
from services.fmp_service import FMPService, FMPServiceError  # noqa: E402
from services.sec_filing_classifier import classify_filing  # noqa: E402


def _normalize_sec_url(url: str | None) -> str:
    if not url:
        return ""
    u = url.strip()
    if u.startswith("/"):
        return "https://www.sec.gov" + u
    return u


async def _load_null_common_rows() -> list[tuple[str, str | None]]:
    async with job_session_maker() as session:
        result = await session.execute(
            select(Security.symbol, Security.company_name)
            .where(Security.common_stock_symbol.is_(None))
            .where(Security.is_active.is_(True))
            .order_by(Security.symbol)
        )
        return [(str(r[0]), r[1]) for r in result.all()]


def _priority_order(symbols: list[str]) -> list[str]:
    """User-requested tickers first (by prefix/symbol), then the rest alphabetically."""
    priority_substrings = ("SOHON", "SOHOB", "SOHOO", "PRIF")
    want_first: list[str] = []
    rest: list[str] = []
    for s in symbols:
        u = s.upper()
        if any(p in u for p in priority_substrings):
            want_first.append(s)
        else:
            rest.append(s)
    want_first = sorted(set(want_first), key=str.upper)
    rest = sorted(set(rest), key=str.upper)
    out = want_first + [x for x in rest if x not in want_first]
    return out


async def main() -> None:
    limit = int(os.environ.get("LIMIT", "35"))
    lookback = int(os.environ.get("LOOKBACK_DAYS", "90"))
    from_date = date.today() - timedelta(days=lookback)
    to_date = date.today()

    print("=== Preferred-only (NULL common) FMP QA ===\n")
    print(f"Lookback: {lookback} days ({from_date} .. {to_date})")
    print(f"FMP_API_KEY: {'set' if (settings.fmp_api_key or '').strip() else 'MISSING'}")
    print(f"LLM_API_KEY: {'set' if (settings.llm_api_key or '').strip() else 'unset (rule-only classify)'}")
    print()

    if not (settings.fmp_api_key or "").strip():
        print("Cannot call FMP without FMP_API_KEY. Set it in backend/.env")
        return

    rows = await _load_null_common_rows()
    print(f"DB: {len(rows)} active securities with common_stock_symbol IS NULL\n")

    name_by = {s: n for s, n in rows}
    symbols = [s for s, _ in rows]
    ordered = _priority_order(symbols)[:limit]

    fmp = FMPService()
    use_llm = bool((settings.llm_api_key or "").strip())

    form_types = ("8-K", "424B5", "6-K")
    first_for_classify: tuple[str, str, str, str, str | None] | None = None

    for sym in ordered:
        company = name_by.get(sym)
        eff = effective_fmp_symbol(None, sym)
        print("-" * 72)
        print(f"DB symbol={sym!r}  company={company!r}")
        print(f"  effective_fmp_symbol (for jobs) = {eff!r}")
        print(f"  _primary_fmp_symbol check        = {FMPService._primary_fmp_symbol(sym)!r}")

        # News (same path as fetch_news job)
        try:
            news = fmp.fetch_news(symbols=[sym], limit=5)
            print(f"  FMP news (stock): {len(news)} articles")
            for a in news[:2]:
                t = (a.title or "")[:72]
                print(f"    - {t!r}")
        except FMPServiceError as exc:
            print(f"  FMP news ERROR: {exc}")

        # SEC filings per form type
        total_filings = 0
        for ft in form_types:
            try:
                filings = fmp.fetch_sec_filings(
                    sym,
                    form_type=ft,
                    from_date=from_date,
                    to_date=to_date,
                    limit=8,
                )
                n = len(filings)
                total_filings += n
                print(f"  SEC {ft}: {n} filing(s)")
                for f in filings[:3]:
                    fd = (
                        f.filing_date.isoformat()
                        if f.filing_date
                        else (f.accepted_date.date().isoformat() if f.accepted_date else "?")
                    )
                    print(
                        f"    - {fd}  {(f.form_type or ft)!r}  "
                        f"{(_normalize_sec_url(f.url) or '')[:72]}"
                    )
                    if first_for_classify is None and f.url:
                        first_for_classify = (
                            eff or sym.upper(),
                            company or sym,
                            f.form_type or ft,
                            fd,
                            f.url,
                        )
            except FMPServiceError as exc:
                print(f"  SEC {ft} ERROR: {exc}")

        if total_filings == 0:
            print("  (no filings in window — issuer may be quiet, symbol may not map on FMP, or widen LOOKBACK_DAYS)")

    # Classify one sample filing (rules + optional LLM)
    if first_for_classify is None:
        print("\nNo filing with URL found to classify.")
        return

    sym_c, co_c, form_c, date_c, url_c = first_for_classify
    url_norm = _normalize_sec_url(url_c)
    print("\n" + "=" * 72)
    print("Sample classification (first filing with URL in this run)")
    print(f"  symbol={sym_c!r}  form={form_c!r}  date={date_c!r}")
    print(f"  url={url_norm[:100]}...")

    cls = await classify_filing(
        symbol=sym_c,
        company=co_c,
        form_type=form_c,
        filing_date=date_c,
        description="",
        filing_url=url_norm,
        cik=None,
        use_llm=use_llm,
    )
    print(f"  → impact_level={cls.impact_level!r}  category={cls.impact_category!r}")
    print(f"     classified_by={cls.classified_by!r}")
    if cls.impact_reason:
        print(f"     reason={cls.impact_reason[:200]!r}...")


if __name__ == "__main__":
    asyncio.run(main())
