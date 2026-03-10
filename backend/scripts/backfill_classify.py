"""
One-time news classification backfill script.

Runs LLM classification on all news articles that passed the keyword
pre-filter (keyword_score >= 3) but have not yet been classified
(impact_level IS NULL).  This covers both articles inserted by the
regular scheduler and any historical articles inserted by
backfill_historical_data.py.

Run from the backend directory:
    python scripts/backfill_classify.py             # classify all pending
    python scripts/backfill_classify.py --dry-run   # count pending, no LLM calls
    python scripts/backfill_classify.py --batch-size 5  # slower, lighter on API

No existing files are modified.  The running scheduler continues
classifying in parallel — both paths are idempotent (they only touch
rows with impact_level IS NULL).
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


# ---------------------------------------------------------------------------
# Env loading (same pattern as other backfill scripts)
# ---------------------------------------------------------------------------

def _load_env() -> None:
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("backfill_classify")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def _run(args: argparse.Namespace) -> int:
    from database import async_session_maker
    from models.news_article import NewsArticle
    from sqlalchemy import func, select

    # Count pending articles first
    async with async_session_maker() as session:
        count_result = await session.execute(
            select(func.count())
            .select_from(NewsArticle)
            .where(
                NewsArticle.keyword_score >= 3,
                NewsArticle.impact_level.is_(None),
            )
        )
        pending_count = int(count_result.scalar() or 0)

    print(f"\n{'='*60}")
    print("NEWS CLASSIFICATION BACKFILL")
    print(f"{'='*60}")
    print(f"  Pending articles (keyword_score >= 3, impact_level IS NULL): {pending_count}")

    if args.dry_run:
        print("\n  [DRY RUN — no LLM calls will be made]")
        print()
        return 0

    if pending_count == 0:
        print("\n  Nothing to classify — all articles are already classified.")
        print()
        return 0

    if not os.getenv("LLM_API_KEY", "").strip():
        print("\n  ERROR: LLM_API_KEY is not set. Cannot run classification.")
        print("  Set LLM_API_KEY in your .env file and retry.")
        print()
        return 1

    estimated_minutes = (pending_count * 1.0) / 60
    print(f"  Estimated time: ~{estimated_minutes:.1f} min at 1s/article")
    print(f"  Batch size: {args.batch_size}")
    print(f"\n  Starting classification...")

    from jobs.classify_news import classify_unprocessed_news

    result = await classify_unprocessed_news(
        batch_size=args.batch_size,
        inter_call_delay=1.0,
    )

    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"  Processed:   {result.articles_processed}")
    print(f"  High impact: {result.high}")
    print(f"  Medium:      {result.medium}")
    print(f"  Low:         {result.low}")
    print(f"  Errors:      {result.errors}")
    if result.articles_processed > 0:
        print(f"  Avg latency: {result.avg_latency_ms:.0f} ms/article")
        print(f"  Total tokens:{result.total_tokens_used:,}")
    if result.error_messages:
        print(f"\n  First {min(5, len(result.error_messages))} errors:")
        for msg in result.error_messages[:5]:
            print(f"    - {msg}")
    print()
    return 0 if result.errors == 0 or result.articles_processed > 0 else 1


def main() -> int:
    _load_env()

    parser = argparse.ArgumentParser(
        description="LLM-classify all pending news articles (keyword_score >= 3, impact_level IS NULL).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Print count of pending articles without making any LLM calls.",
    )
    parser.add_argument(
        "--batch-size", type=int, default=10, metavar="N",
        help="Articles per LLM batch (default: 10).",
    )

    args = parser.parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
