"""
Tests for the reports / blog API router (Phase 6).

Follows the project pattern of calling async route handler functions directly
with lightweight FakeDB objects, avoiding any live DB or HTTP server overhead.
"""

from __future__ import annotations

import asyncio
from datetime import date, datetime, timezone
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import HTTPException

from routers.reports import (
    BlogPostCreate,
    BlogPostUpdate,
    _report_excerpt,
    _report_title,
    _slugify,
    create_blog_post,
    delete_blog_post,
    get_blog_item,
    get_latest_report,
    get_report_by_slug,
    list_blog,
    list_reports,
    update_blog_post,
)


# ---------------------------------------------------------------------------
# FakeDB helpers
# ---------------------------------------------------------------------------

class _FakeResult:
    """Wraps a sequence of return values for scalar / scalar_one_or_none / all."""

    def __init__(self, value: Any = None, rows: list | None = None) -> None:
        self._value = value
        self._rows = rows or []

    def scalar(self) -> Any:
        return self._value

    def scalar_one_or_none(self) -> Any:
        if self._rows:
            return self._rows[0]
        return self._value

    def all(self) -> list:
        return self._rows


class _SequentialDB:
    """Returns pre-loaded FakeResult objects in sequence across execute() calls."""

    def __init__(self, *results: _FakeResult) -> None:
        self._queue = list(results)

    async def execute(self, _stmt: Any) -> _FakeResult:
        return self._queue.pop(0)

    def add(self, obj: Any) -> None:
        pass

    async def flush(self) -> None:
        pass

    async def refresh(self, obj: Any) -> None:
        pass

    async def delete(self, obj: Any) -> None:
        pass


def _make_report(
    slug: str = "2026-04-16",
    report_date: date = date(2026, 4, 16),
    report_data: dict | None = None,
    markdown_content: str | None = "# Pre-Market Report",
    created_at: datetime | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        slug=slug,
        report_date=report_date,
        report_data=report_data or {"report_date": slug, "ex_div_today": [], "earnings_today": [], "economic_events": []},
        markdown_content=markdown_content,
        created_at=created_at or datetime(2026, 4, 16, 9, 1, tzinfo=timezone.utc),
    )


def _make_post(
    slug: str = "my-post",
    title: str = "My Post",
    excerpt: str | None = "Short excerpt",
    published_at: datetime | None = None,
    created_at: datetime | None = None,
    tags: list[str] | None = None,
    content: str | None = "Body text",
    meta_description: str | None = None,
    is_published: bool = True,
    post_id: int = 1,
) -> SimpleNamespace:
    now = datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc)
    return SimpleNamespace(
        id=post_id,
        slug=slug,
        title=title,
        excerpt=excerpt,
        published_at=published_at or now,
        created_at=created_at or now,
        tags=tags,
        content=content,
        meta_description=meta_description,
        is_published=is_published,
        updated_at=now,
    )


# ---------------------------------------------------------------------------
# Pure helper tests
# ---------------------------------------------------------------------------

def test_slugify_basic() -> None:
    assert _slugify("Hello World!") == "hello-world"


def test_slugify_strips_leading_trailing_dashes() -> None:
    assert _slugify("  --Hello--  ") == "hello"


def test_slugify_collapses_runs() -> None:
    assert _slugify("A  &  B") == "a-b"


def test_slugify_truncates_at_120_chars() -> None:
    long = "a" * 200
    assert len(_slugify(long)) <= 120


def test_report_title_format() -> None:
    assert _report_title("2026-04-16") == "Pre-Market Report — 2026-04-16"


def test_report_excerpt_empty_payload() -> None:
    assert _report_excerpt(None) is None
    assert _report_excerpt({}) is None


def test_report_excerpt_ex_div_only() -> None:
    data = {"ex_div_today": [{"symbol": "NEEPM"}, {"symbol": "BAC-L"}]}
    excerpt = _report_excerpt(data)
    assert excerpt is not None
    assert "Ex-div" in excerpt
    assert "$NEEPM" in excerpt


def test_report_excerpt_includes_overflow_count() -> None:
    syms = [{"symbol": f"T{i}"} for i in range(5)]
    data = {"ex_div_today": syms}
    excerpt = _report_excerpt(data)
    assert "+2 more" in excerpt  # 5 items, first 3 shown → +2 more


def test_report_excerpt_multi_section() -> None:
    data = {
        "ex_div_today": [{"symbol": "X"}],
        "earnings_today": [{"symbol": "BAC"}],
        "economic_events": [{"title": "CPI"}, {"title": "PPI"}],
    }
    excerpt = _report_excerpt(data)
    assert "Ex-div" in excerpt
    assert "Earnings" in excerpt
    assert "2 high-impact econ events" in excerpt


# ---------------------------------------------------------------------------
# GET /api/reports
# ---------------------------------------------------------------------------

def test_list_reports_returns_empty_when_no_reports() -> None:
    db = _SequentialDB(
        _FakeResult(value=0),        # COUNT
        _FakeResult(rows=[]),        # SELECT rows
    )
    result = asyncio.run(list_reports(limit=20, offset=0, db=db))
    assert result.total == 0
    assert result.reports == []


def test_list_reports_returns_summaries() -> None:
    row = _make_report()
    db = _SequentialDB(
        _FakeResult(value=1),
        _FakeResult(rows=[row]),
    )
    result = asyncio.run(list_reports(limit=20, offset=0, db=db))
    assert result.total == 1
    assert len(result.reports) == 1
    assert result.reports[0].slug == "2026-04-16"
    assert result.reports[0].title == "Pre-Market Report — 2026-04-16"


def test_list_reports_respects_limit_and_offset() -> None:
    db = _SequentialDB(
        _FakeResult(value=50),
        _FakeResult(rows=[_make_report()]),
    )
    result = asyncio.run(list_reports(limit=5, offset=10, db=db))
    assert result.limit == 5
    assert result.offset == 10
    assert result.total == 50


# ---------------------------------------------------------------------------
# GET /api/reports/latest
# ---------------------------------------------------------------------------

def test_get_latest_report_raises_404_when_empty() -> None:
    db = _SequentialDB(_FakeResult(value=None))
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(get_latest_report(db=db))
    assert exc_info.value.status_code == 404


def test_get_latest_report_returns_full_detail() -> None:
    report = _make_report(
        report_data={"report_date": "2026-04-16", "ex_div_today": [{"symbol": "PFF"}]},
        markdown_content="# Pre-Market Report — 2026-04-16\n\n## Going Ex-Dividend Today",
    )
    db = _SequentialDB(_FakeResult(value=report))
    result = asyncio.run(get_latest_report(db=db))
    assert result.slug == "2026-04-16"
    assert result.report_data is not None
    assert result.markdown_content is not None
    assert result.title == "Pre-Market Report — 2026-04-16"


# ---------------------------------------------------------------------------
# GET /api/reports/{slug}
# ---------------------------------------------------------------------------

def test_get_report_by_slug_returns_detail() -> None:
    report = _make_report()
    db = _SequentialDB(_FakeResult(value=report))
    result = asyncio.run(get_report_by_slug(slug="2026-04-16", db=db))
    assert result.slug == "2026-04-16"
    assert result.report_date == "2026-04-16"


def test_get_report_by_slug_raises_404_for_unknown_slug() -> None:
    db = _SequentialDB(_FakeResult(value=None))
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(get_report_by_slug(slug="1999-01-01", db=db))
    assert exc_info.value.status_code == 404
    assert "1999-01-01" in exc_info.value.detail


# ---------------------------------------------------------------------------
# GET /api/blog
# ---------------------------------------------------------------------------

def test_list_blog_returns_empty_when_no_content() -> None:
    db = _SequentialDB(
        _FakeResult(rows=[]),   # reports
        _FakeResult(rows=[]),   # posts
    )
    result = asyncio.run(list_blog(limit=20, offset=0, db=db))
    assert result.total == 0
    assert result.posts == []


def test_list_blog_includes_reports_and_posts() -> None:
    report = _make_report(slug="2026-04-16", report_date=date(2026, 4, 16))
    post = _make_post(slug="my-post", published_at=datetime(2026, 4, 15, 12, 0, tzinfo=timezone.utc))
    db = _SequentialDB(
        _FakeResult(rows=[report]),
        _FakeResult(rows=[post]),
    )
    result = asyncio.run(list_blog(limit=20, offset=0, db=db))
    assert result.total == 2
    # Report is newer (2026-04-16) so it comes first
    assert result.posts[0].type == "report"
    assert result.posts[0].slug == "2026-04-16"
    assert result.posts[1].type == "post"
    assert result.posts[1].slug == "my-post"


def test_list_blog_pagination_offset() -> None:
    reports = [
        _make_report(slug=f"2026-04-{16 - i:02d}", report_date=date(2026, 4, 16 - i))
        for i in range(5)
    ]
    db = _SequentialDB(
        _FakeResult(rows=reports),
        _FakeResult(rows=[]),
    )
    result = asyncio.run(list_blog(limit=2, offset=1, db=db))
    assert result.total == 5
    assert len(result.posts) == 2
    # First result after skipping offset=1 is the second-newest
    assert result.posts[0].slug == "2026-04-15"


# ---------------------------------------------------------------------------
# GET /api/blog/{slug}
# ---------------------------------------------------------------------------

def test_get_blog_item_resolves_report_slug() -> None:
    report = _make_report()
    db = _SequentialDB(_FakeResult(value=report))
    result = asyncio.run(get_blog_item(slug="2026-04-16", db=db))
    assert result.type == "report"
    assert result.slug == "2026-04-16"
    assert result.content == report.markdown_content


def test_get_blog_item_falls_through_to_post() -> None:
    post = _make_post(slug="a-manual-post")
    db = _SequentialDB(
        _FakeResult(value=None),    # no report with this slug
        _FakeResult(value=post),    # manual post found
    )
    result = asyncio.run(get_blog_item(slug="a-manual-post", db=db))
    assert result.type == "post"
    assert result.slug == "a-manual-post"
    assert result.content == post.content


def test_get_blog_item_raises_404_when_not_found() -> None:
    db = _SequentialDB(
        _FakeResult(value=None),  # no report
        _FakeResult(value=None),  # no post
    )
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(get_blog_item(slug="ghost", db=db))
    assert exc_info.value.status_code == 404
    assert "ghost" in exc_info.value.detail


# ---------------------------------------------------------------------------
# Admin: POST /api/admin/blog
# ---------------------------------------------------------------------------

def test_create_blog_post_auto_slugifies_title() -> None:
    stored: list = []

    class _DB(_SequentialDB):
        def add(self, obj):  # type: ignore[override]
            stored.append(obj)

        async def refresh(self, obj) -> None:  # type: ignore[override]
            obj.id = 99
            obj.created_at = datetime(2026, 4, 16, tzinfo=timezone.utc)
            obj.updated_at = datetime(2026, 4, 16, tzinfo=timezone.utc)

    db = _DB(
        _FakeResult(value=None),  # slug uniqueness check → not found
    )
    body = BlogPostCreate(title="Hello World Post")
    result = asyncio.run(
        create_blog_post(body=body, _admin=SimpleNamespace(is_admin=True), db=db)
    )
    assert result.slug == "hello-world-post"
    assert result.title == "Hello World Post"
    assert len(stored) == 1


def test_create_blog_post_raises_409_on_duplicate_slug() -> None:
    db = _SequentialDB(
        _FakeResult(value=42),  # slug already exists
    )
    body = BlogPostCreate(title="Hello World Post", slug="hello-world-post")
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            create_blog_post(body=body, _admin=SimpleNamespace(is_admin=True), db=db)
        )
    assert exc_info.value.status_code == 409


# ---------------------------------------------------------------------------
# Admin: PUT /api/admin/blog/{id}
# ---------------------------------------------------------------------------

def test_update_blog_post_modifies_title() -> None:
    post = _make_post(post_id=7, title="Old Title")

    class _DB(_SequentialDB):
        async def refresh(self, obj) -> None:  # type: ignore[override]
            pass

    db = _DB(_FakeResult(value=post))
    body = BlogPostUpdate(title="New Title")
    result = asyncio.run(
        update_blog_post(post_id=7, body=body, _admin=SimpleNamespace(is_admin=True), db=db)
    )
    assert result.title == "New Title"


def test_update_blog_post_raises_404_when_not_found() -> None:
    db = _SequentialDB(_FakeResult(value=None))
    body = BlogPostUpdate(title="New Title")
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            update_blog_post(post_id=999, body=body, _admin=SimpleNamespace(is_admin=True), db=db)
        )
    assert exc_info.value.status_code == 404


# ---------------------------------------------------------------------------
# Admin: DELETE /api/admin/blog/{id}
# ---------------------------------------------------------------------------

def test_delete_blog_post_succeeds() -> None:
    deleted: list = []

    class _DB(_SequentialDB):
        async def delete(self, obj) -> None:  # type: ignore[override]
            deleted.append(obj)

    post = _make_post(post_id=3)
    db = _DB(_FakeResult(value=post))
    asyncio.run(
        delete_blog_post(post_id=3, _admin=SimpleNamespace(is_admin=True), db=db)
    )
    assert len(deleted) == 1


def test_delete_blog_post_raises_404_when_not_found() -> None:
    db = _SequentialDB(_FakeResult(value=None))
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            delete_blog_post(post_id=404, _admin=SimpleNamespace(is_admin=True), db=db)
        )
    assert exc_info.value.status_code == 404
