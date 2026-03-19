"""
Jinja2-based email template rendering.

Templates live in ``backend/templates/emails/``. Every template extends
``base.html`` which provides the shared header, footer, and unsubscribe link.
"""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

from config import settings

_TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates" / "emails"

_env = Environment(
    loader=FileSystemLoader(str(_TEMPLATES_DIR)),
    autoescape=select_autoescape(["html"]),
    trim_blocks=True,
    lstrip_blocks=True,
)

_TAG_RE = re.compile(r"<[^>]+>")


def _html_to_plain(html: str) -> str:
    """Crude HTML-to-plaintext fallback (strip tags, collapse whitespace)."""
    text = _TAG_RE.sub("", html)
    lines = [line.strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def render(template_name: str, context: dict | None = None) -> tuple[str, str]:
    """Render an email template and return (html, plaintext).

    ``context`` is merged with global defaults (app_url, current_year, etc.).
    """
    ctx: dict = {
        "app_url": settings.app_url.rstrip("/"),
        "app_name": settings.email_from_name,
        "current_year": datetime.now(timezone.utc).year,
        "unsubscribe_url": None,
    }
    if context:
        ctx.update(context)

    template = _env.get_template(template_name)
    html = template.render(ctx)
    plain = _html_to_plain(html)
    return html, plain
