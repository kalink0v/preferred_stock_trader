"""
Discord webhook service.

Posts rich embeds to Discord via webhook URLs — no bot library or Developer
Portal registration required. Create two webhooks in your Discord server
(Settings → Integrations → Webhooks) and set:

    DISCORD_WEBHOOK_REPORTS=https://discord.com/api/webhooks/...
    DISCORD_WEBHOOK_ALERTS=https://discord.com/api/webhooks/...

Both methods gracefully no-op when the respective URL is absent, mirroring
the TwitterService pattern so jobs can run safely in unconfigured environments.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from config import settings

logger = logging.getLogger(__name__)

_DISCORD_COLOR_BLUE = 0x3498DB    # report embed (neutral info)
_DISCORD_COLOR_ORANGE = 0xE67E22  # SEC filings
_DISCORD_COLOR_GOLD = 0xF1C40F    # news alerts


class DiscordService:
    """Thin httpx wrapper for Discord webhook embeds."""

    def __init__(self) -> None:
        self._reports_url: str | None = (settings.discord_webhook_reports or "").strip() or None
        self._alerts_url: str | None = (settings.discord_webhook_alerts or "").strip() or None

    @property
    def is_configured(self) -> bool:
        return bool(self._reports_url or self._alerts_url)

    @property
    def reports_configured(self) -> bool:
        return bool(self._reports_url)

    @property
    def alerts_configured(self) -> bool:
        return bool(self._alerts_url)

    # -----------------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------------

    async def post_report_embed(self, report: dict[str, Any]) -> bool:
        """
        Post the daily pre-market report as a rich Discord embed.
        Returns True on success, False on no-op or error.
        """
        if not self._reports_url:
            logger.debug("DISCORD_WEBHOOK_REPORTS not configured; skipping report embed.")
            return False

        embed = _build_report_embed(report)
        return await self._post(self._reports_url, embed)

    async def post_alert_embed(self, event_type: str, item: dict[str, Any]) -> bool:
        """
        Post a real-time news or SEC alert as a Discord embed.

        Args:
            event_type: "news" or "sec"
            item: the NewsArticle or SecFilingClassification dict
        Returns True on success, False on no-op or error.
        """
        if not self._alerts_url:
            logger.debug("DISCORD_WEBHOOK_ALERTS not configured; skipping alert embed.")
            return False

        if event_type == "news":
            embed = _build_news_alert_embed(item)
        elif event_type == "sec":
            embed = _build_sec_alert_embed(item)
        else:
            logger.warning("Unknown Discord alert event_type '%s'; skipping.", event_type)
            return False

        return await self._post(self._alerts_url, embed)

    # -----------------------------------------------------------------------
    # Internal helpers
    # -----------------------------------------------------------------------

    async def _post(self, url: str, embed: dict) -> bool:
        """POST a single embed to a Discord webhook URL."""
        payload = {"embeds": [embed]}
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code in (200, 204):
                    logger.info("Discord embed posted (status=%s).", resp.status_code)
                    return True
                logger.warning(
                    "Discord webhook returned unexpected status %s: %s",
                    resp.status_code,
                    resp.text[:200],
                )
                return False
        except httpx.HTTPError as exc:
            logger.error("Discord webhook HTTP error: %s", exc)
            return False
        except Exception as exc:
            logger.error("Unexpected error posting Discord embed: %s", exc)
            return False


# ---------------------------------------------------------------------------
# Embed builders
# ---------------------------------------------------------------------------

def _fmt_ex_div_line(d: dict) -> str:
    amt = f" (${d['amount']:.4f})" if d.get("amount") else ""
    return f"**{d['symbol']}**{amt}"


def _fmt_earnings_line(e: dict) -> str:
    timing = e.get("timing")
    badge = f" _[{timing}]_" if timing else ""
    return f"**{e['symbol']}**{badge}"


def _fmt_econ_value(v: float | None) -> str:
    if v is None:
        return "—"
    av = abs(v)
    if av >= 1_000_000:
        return f"{v / 1_000_000:.2f}M"
    if av >= 1_000:
        return f"{v / 1_000:.1f}K"
    if av >= 10:
        return f"{v:.1f}"
    return f"{v:.2f}"


def _build_report_embed(report: dict[str, Any]) -> dict:
    """Build a rich embed for the daily pre-market report."""
    report_date = report.get("report_date", "")
    ex_div_today = report.get("ex_div_today", [])
    ex_div_tomorrow = report.get("ex_div_tomorrow", [])
    earnings_today = report.get("earnings_today", [])
    earnings_tomorrow = report.get("earnings_tomorrow", [])
    unusual_volume = report.get("unusual_volume", [])
    eco = report.get("economic_events", [])
    news = report.get("high_impact_news", [])
    sec = report.get("high_impact_sec", [])

    ex_div_today_str = ", ".join(_fmt_ex_div_line(d) for d in ex_div_today[:8]) or "_None_"
    ex_div_tomorrow_str = ", ".join(_fmt_ex_div_line(d) for d in ex_div_tomorrow[:8]) or "_None_"
    earnings_today_str = ", ".join(_fmt_earnings_line(e) for e in earnings_today[:8]) or "_None_"
    earnings_tomorrow_str = ", ".join(_fmt_earnings_line(e) for e in earnings_tomorrow[:8]) or "_None_"

    # Unusual volume (top 5 for the embed)
    uv_lines = []
    for item in unusual_volume[:5]:
        ratio = item.get("ratio")
        ratio_str = f"{ratio:.1f}x" if ratio is not None else "—"
        vol = item.get("volume") or 0
        uv_lines.append(f"• **{item['symbol']}** — {vol:,} ({ratio_str} avg)")
    uv_str = "\n".join(uv_lines) or "_No data_"

    # US high-impact economic events with forecast/previous
    eco_lines = []
    for ev in eco[:5]:
        t = ev.get("time") or "TBD"
        forecast = _fmt_econ_value(ev.get("forecast"))
        previous = _fmt_econ_value(ev.get("previous"))
        eco_lines.append(
            f"• {t} ET — **{ev['title']}** (Fcst: {forecast} | Prev: {previous})"
        )
    eco_str = "\n".join(eco_lines) or "_None_"

    fields = [
        {"name": "💸 Ex-Dividend Today", "value": ex_div_today_str, "inline": False},
        {"name": "💸 Ex-Dividend Tomorrow", "value": ex_div_tomorrow_str, "inline": False},
        {"name": "📋 Earnings Today", "value": earnings_today_str, "inline": False},
        {"name": "📋 Earnings Tomorrow", "value": earnings_tomorrow_str, "inline": False},
        {"name": "🔊 Unusual Volume (Yesterday)", "value": uv_str, "inline": False},
        {"name": "🇺🇸 US Economic Events (High)", "value": eco_str, "inline": False},
    ]

    if news:
        news_lines = [f"• {item['headline'][:100]}" for item in news[:5]]
        fields.append({"name": "🔴 High-Impact News", "value": "\n".join(news_lines), "inline": False})
    if sec:
        sec_lines = [
            f"• {item['symbol']} ({item.get('form_type', '')}) — {item['headline'][:80]}"
            for item in sec[:5]
        ]
        fields.append({"name": "📁 High-Impact SEC Filings", "value": "\n".join(sec_lines), "inline": False})

    return {
        "title": f"🌅 Pre-Market Report — {report_date}",
        "color": _DISCORD_COLOR_BLUE,
        "fields": fields,
        "footer": {"text": "Preferred Stock Trader • Pre-Market Report"},
    }


def _truncate_url(url: str, max_len: int = 500) -> str:
    return url[:max_len] if len(url) > max_len else url


def _build_news_alert_embed(item: dict[str, Any]) -> dict:
    """Build a compact Discord embed for a high-impact news alert."""
    headline = (item.get("headline") or "")[:256]
    tickers = item.get("affected_tickers") or item.get("affected_preferred_tickers") or []
    category = item.get("impact_category") or item.get("category") or ""

    ticker_str = " ".join(f"`{t}`" for t in tickers[:8]) if tickers else "_No tickers_"

    fields: list[dict[str, Any]] = [
        {"name": "Category", "value": category or "_unclassified_", "inline": True},
    ]
    detail_url = item.get("detail_url")
    if detail_url:
        du = _truncate_url(str(detail_url))
        fields.append(
            {"name": "Analysis", "value": f"[Open in app]({du})", "inline": True}
        )
    source_url = item.get("source_url")
    if source_url:
        su = _truncate_url(str(source_url))
        fields.append(
            {"name": "Source", "value": f"[Original article]({su})", "inline": True}
        )

    return {
        "title": "🔴 High-Impact News Alert",
        "description": f"**{headline}**\n\n{ticker_str}",
        "color": _DISCORD_COLOR_GOLD,
        "fields": fields,
        "footer": {"text": "Preferred Stock Trader • News Alert"},
    }


def _build_sec_alert_embed(item: dict[str, Any]) -> dict:
    """Build a compact Discord embed for a high-impact SEC filing alert."""
    symbol = item.get("symbol") or "—"
    form_type = item.get("form_type") or "Filing"
    headline = (item.get("headline") or f"{symbol} — {form_type}")[:256]
    tickers = item.get("affected_tickers") or item.get("affected_preferred_tickers") or []
    category = item.get("impact_category") or item.get("category") or ""

    ticker_str = " ".join(f"`{t}`" for t in tickers[:8]) if tickers else "_No tickers_"

    fields: list[dict[str, Any]] = [
        {"name": "Category", "value": category or "_unclassified_", "inline": True},
    ]
    detail_url = item.get("detail_url")
    if detail_url:
        du = _truncate_url(str(detail_url))
        fields.append(
            {"name": "Analysis", "value": f"[Open in app]({du})", "inline": True}
        )
    filing_url = item.get("filing_url")
    if filing_url:
        fu = _truncate_url(str(filing_url))
        fields.append(
            {"name": "Filing", "value": f"[View on EDGAR]({fu})", "inline": True}
        )

    return {
        "title": f"📁 SEC Filing Alert — {symbol} ({form_type})",
        "description": f"**{headline}**\n\n{ticker_str}",
        "color": _DISCORD_COLOR_ORANGE,
        "fields": fields,
        "footer": {"text": "Preferred Stock Trader • SEC Alert"},
    }


discord_service = DiscordService()
