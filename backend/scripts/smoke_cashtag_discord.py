"""
Local smoke test (no network): exercises cashtag + Discord link behavior.

Run from the backend directory:

    python scripts/smoke_cashtag_discord.py

Requires backend imports (config, jobs, services). Uses your .env for APP_URL
only where URLs are formatted; does not call Twitter or Discord APIs.

Checks:
  1) Morning report thread: every tweet has at most one '$' cashtag, fits
     the 280-char X limit (with URLs counted as 23 chars), and deep-links to
     the right section of the webapp.
  2) High-impact alert tweet builders: exactly one '$' in news + SEC samples.
  3) Discord alert embeds: Analysis / Source (news) and Analysis / Filing (SEC).
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

_BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))


def _assert_one_dollar(name: str, text: str) -> None:
    n = text.count("$")
    if n != 1:
        raise SystemExit(f"[FAIL] {name}: expected exactly one '$' in body, got {n}:\n{text!r}")


def _assert_at_most_one_dollar(name: str, text: str) -> None:
    n = text.count("$")
    if n > 1:
        raise SystemExit(
            f"[FAIL] {name}: expected at most one '$' in body, got {n}:\n{text!r}"
        )


def _smoke_morning_report_thread() -> list[str]:
    from services.twitter_service import TwitterService, _TWEET_LIMIT, _measure_tweet_len

    async def _run() -> list[str]:
        captured: list[str] = []

        svc = TwitterService()
        svc._client = object()

        async def _capture_post_tweet(
            text: str, in_reply_to_tweet_id: str | None = None
        ) -> str:
            captured.append(text)
            return f"smoke-{len(captured)}"

        svc.post_tweet = _capture_post_tweet  # type: ignore[method-assign]

        report = {
            "report_date": "2026-04-17",
            "ex_div_today": [{"symbol": "SBpC"}, {"symbol": "SBpD"}, {"symbol": "NEEPM"}],
            "ex_div_tomorrow": [{"symbol": "MSpI"}],
            "earnings_today": [
                {"symbol": "JPM", "timing": "Pre-Market"},
                {"symbol": "BAC", "timing": "After-Market"},
                {"symbol": "C", "timing": ""},
            ],
            "earnings_tomorrow": [],
            "unusual_volume": [
                {"symbol": "ABR-F", "volume": 142_000, "ratio": 3.2},
                {"symbol": "BAC-L", "volume": 89_000, "ratio": 2.8},
            ],
            "economic_events": [
                {"title": "CPI YoY", "time": "08:30"},
                {"title": "Fed Minutes", "time": "14:00"},
            ],
            "high_impact_news": [
                {"headline": "Fed signals cut path", "affected_tickers": ["SPY"]}
            ],
            "high_impact_sec": [],
        }
        await svc.post_morning_report_tweet(report)
        if not captured:
            raise SystemExit("[FAIL] morning report thread: no tweets were posted")

        for i, body in enumerate(captured, start=1):
            _assert_at_most_one_dollar(f"morning report tweet {i}", body)
            effective_len = _measure_tweet_len(body)
            if effective_len > _TWEET_LIMIT:
                raise SystemExit(
                    f"[FAIL] morning report tweet {i}: {effective_len} chars "
                    f"(t.co-adjusted) exceeds {_TWEET_LIMIT}:\n{body!r}"
                )

        # Deep-link sanity: the thread should contain each section's route.
        joined = "\n\n".join(captured)
        expected_routes = [
            "/calendar",
            "tab=earnings",
            "/etf-holdings",
            "/news",
            "/pricing",
        ]
        for route in expected_routes:
            if route not in joined:
                raise SystemExit(
                    f"[FAIL] morning report thread: missing expected route {route!r}"
                )

        return captured

    return asyncio.run(_run())


def _smoke_alert_tweets() -> None:
    from jobs.post_twitter_alerts import _build_news_tweet, _build_sec_tweet

    news = SimpleNamespace(
        id=1,
        headline="Sample headline for smoke",
        tagged_symbols=["SB", "FOO"],
        affected_preferred_tickers=["SBpC", "SBpD"],
    )
    news_tweet = _build_news_tweet(news)
    print("\n--- News alert tweet ---\n", news_tweet, sep="")
    _assert_one_dollar("news alert tweet", news_tweet)

    sec = SimpleNamespace(
        id=2,
        symbol="SB",
        form_type="8-K",
        impact_category="test_category",
        affected_preferred_tickers=["SBpC", "SBpD"],
    )
    sec_tweet = _build_sec_tweet(sec)
    print("\n--- SEC alert tweet ---\n", sec_tweet, sep="")
    _assert_one_dollar("SEC alert tweet", sec_tweet)


def _smoke_discord_embeds() -> None:
    from config import settings

    from services.discord_service import _build_news_alert_embed, _build_sec_alert_embed

    base = settings.app_url.rstrip("/")
    news_item = {
        "id": 101,
        "headline": "Smoke headline",
        "affected_preferred_tickers": ["ZZ-A"],
        "impact_category": "redemption_notice",
        "detail_url": f"{base}/news/101",
        "source_url": "https://example.com/original-article",
    }
    news_embed = _build_news_alert_embed(news_item)
    print("\n--- Discord news embed (JSON) ---\n", json.dumps(news_embed, indent=2), sep="")

    fields = {f["name"]: f["value"] for f in news_embed.get("fields", [])}
    for key in ("Analysis", "Source"):
        if key not in fields:
            raise SystemExit(f"[FAIL] news embed: missing field {key!r}")
    if "Open in app" not in fields["Analysis"]:
        raise SystemExit("[FAIL] news embed: Analysis should link to the app")
    if "Original article" not in fields["Source"]:
        raise SystemExit("[FAIL] news embed: Source should link to the wire URL")

    sec_item = {
        "id": 202,
        "symbol": "ZZ",
        "form_type": "8-K",
        "headline": "Smoke SEC headline",
        "affected_preferred_tickers": ["ZZ-A"],
        "impact_category": "redemption_notice",
        "detail_url": f"{base}/sec/202",
        "filing_url": "https://www.sec.gov/Archives/edgar/smoke.htm",
    }
    sec_embed = _build_sec_alert_embed(sec_item)
    print("\n--- Discord SEC embed (JSON) ---\n", json.dumps(sec_embed, indent=2), sep="")

    sfields = {f["name"]: f["value"] for f in sec_embed.get("fields", [])}
    for key in ("Analysis", "Filing"):
        if key not in sfields:
            raise SystemExit(f"[FAIL] SEC embed: missing field {key!r}")
    if "View on EDGAR" not in sfields["Filing"]:
        raise SystemExit("[FAIL] SEC embed: Filing should link to EDGAR")


def main() -> None:
    # Windows consoles often default to cp1252; tweet body includes emoji.
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except Exception:
            pass

    print("=== 1) Morning report thread ===")
    tweets = _smoke_morning_report_thread()
    for idx, body in enumerate(tweets, start=1):
        print(f"\n--- Tweet {idx}/{len(tweets)} ---")
        print(body)
    print(
        f"\n(ok) {len(tweets)} tweets posted; each ≤ 280 chars (t.co-adjusted); "
        "at most one '$' per tweet; section deep-links present"
    )

    print("\n=== 2) Alert tweet builders ===")
    _smoke_alert_tweets()
    print("\n(ok) single cashtag on each")

    print("\n=== 3) Discord alert embeds ===")
    _smoke_discord_embeds()
    print("\n(ok) Analysis + Source / Filing fields present")

    print("\nAll smoke checks passed.")


if __name__ == "__main__":
    main()
