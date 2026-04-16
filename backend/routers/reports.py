"""
Reports and Blog API router.

Phase 6: public endpoints for pre-market reports and the unified blog listing.
Admin endpoints for manual blog post management.

Endpoints (public, no auth required):
  GET /api/reports            — paginated list of published reports (date desc)
  GET /api/reports/latest     — most recent published report (full JSON + markdown)
  GET /api/reports/{slug}     — report by date-slug (e.g. "2026-04-16")

  GET /api/blog               — paginated union of reports + manual posts (date desc)
  GET /api/blog/{slug}        — single blog item; checks reports first, then posts

Endpoints (admin — requires is_admin=true):
  POST   /api/admin/blog      — create a manual blog post
  PUT    /api/admin/blog/{id} — update a manual blog post
  DELETE /api/admin/blog/{id} — delete a manual blog post
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from auth import get_current_user
from database import get_db
from models.blog_post import BlogPost
from models.pre_market_report import PreMarketReport
from models.user import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["reports"])

_DEFAULT_LIMIT = 20
_MAX_LIMIT = 100
_EXCERPT_MAX_TICKERS = 3


# ---------------------------------------------------------------------------
# Admin guard (local — avoids cross-router imports)
# ---------------------------------------------------------------------------

async def _require_admin(current_user: User = Depends(get_current_user)) -> User:
    if not current_user.is_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Admin access required.",
        )
    return current_user


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def _slugify(title: str) -> str:
    """Convert a title to a URL-safe slug (max 120 chars)."""
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower())
    return slug.strip("-")[:120]


def _report_title(report_date: str) -> str:
    return f"Pre-Market Report — {report_date}"


def _report_excerpt(report_data: dict[str, Any] | None) -> str | None:
    """Auto-generate a one-line excerpt from the report payload."""
    if not report_data:
        return None
    parts: list[str] = []

    ex_div: list[dict] = report_data.get("ex_div_today", [])
    if ex_div:
        syms = ", ".join(f"${item['symbol']}" for item in ex_div[:_EXCERPT_MAX_TICKERS])
        tail = f" +{len(ex_div) - _EXCERPT_MAX_TICKERS} more" if len(ex_div) > _EXCERPT_MAX_TICKERS else ""
        parts.append(f"Ex-div: {syms}{tail}")

    earnings: list[dict] = report_data.get("earnings_today", [])
    if earnings:
        syms = ", ".join(f"${item['symbol']}" for item in earnings[:_EXCERPT_MAX_TICKERS])
        tail = f" +{len(earnings) - _EXCERPT_MAX_TICKERS} more" if len(earnings) > _EXCERPT_MAX_TICKERS else ""
        parts.append(f"Earnings: {syms}{tail}")

    eco: list[dict] = report_data.get("economic_events", [])
    if eco:
        n = len(eco)
        parts.append(f"{n} high-impact econ event{'s' if n != 1 else ''}")

    return " · ".join(parts) if parts else None


def _pub_date_str(dt: datetime | None, fallback: datetime | None = None) -> str:
    """Return ISO date string from a datetime, falling back to fallback or empty."""
    ts = dt or fallback
    if ts is None:
        return ""
    if isinstance(ts, datetime):
        return ts.date().isoformat()
    return str(ts)[:10]


# ---------------------------------------------------------------------------
# Response / request schemas
# ---------------------------------------------------------------------------

class ReportSummary(BaseModel):
    slug: str
    report_date: str
    title: str
    excerpt: str | None
    created_at: datetime


class ReportDetail(BaseModel):
    slug: str
    report_date: str
    title: str
    report_data: dict[str, Any] | None
    markdown_content: str | None
    created_at: datetime


class ReportListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    reports: list[ReportSummary]


class BlogCard(BaseModel):
    type: Literal["report", "post"]
    slug: str
    title: str
    excerpt: str | None
    published_at: str
    tags: list[str] | None = None


class BlogDetail(BaseModel):
    type: Literal["report", "post"]
    slug: str
    title: str
    excerpt: str | None
    content: str | None
    report_data: dict[str, Any] | None
    published_at: str
    meta_description: str | None = None
    tags: list[str] | None = None


class BlogListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    posts: list[BlogCard]


class BlogPostCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    slug: str | None = Field(default=None, max_length=200)
    content: str | None = None
    excerpt: str | None = None
    meta_description: str | None = Field(default=None, max_length=300)
    tags: list[str] | None = None
    is_published: bool = False
    published_at: datetime | None = None


class BlogPostUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=300)
    slug: str | None = Field(default=None, max_length=200)
    content: str | None = None
    excerpt: str | None = None
    meta_description: str | None = Field(default=None, max_length=300)
    tags: list[str] | None = None
    is_published: bool | None = None
    published_at: datetime | None = None


class BlogPostResponse(BaseModel):
    id: int
    title: str
    slug: str
    excerpt: str | None
    is_published: bool
    published_at: datetime | None
    created_at: datetime
    updated_at: datetime
    meta_description: str | None
    tags: list[str] | None


# ---------------------------------------------------------------------------
# Public report endpoints
# ---------------------------------------------------------------------------

@router.get("/api/reports", response_model=ReportListResponse)
async def list_reports(
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> ReportListResponse:
    """Paginated list of published pre-market reports, most recent first."""
    count_result = await db.execute(
        select(func.count(PreMarketReport.id)).where(
            PreMarketReport.is_published.is_(True)
        )
    )
    total = count_result.scalar() or 0

    rows_result = await db.execute(
        select(
            PreMarketReport.slug,
            PreMarketReport.report_date,
            PreMarketReport.report_data,
            PreMarketReport.created_at,
        )
        .where(PreMarketReport.is_published.is_(True))
        .order_by(PreMarketReport.report_date.desc())
        .limit(limit)
        .offset(offset)
    )
    rows = rows_result.all()

    return ReportListResponse(
        total=total,
        limit=limit,
        offset=offset,
        reports=[
            ReportSummary(
                slug=r.slug,
                report_date=r.report_date.isoformat(),
                title=_report_title(r.report_date.isoformat()),
                excerpt=_report_excerpt(r.report_data),
                created_at=r.created_at,
            )
            for r in rows
        ],
    )


@router.get("/api/reports/latest", response_model=ReportDetail)
async def get_latest_report(
    db: AsyncSession = Depends(get_db),
) -> ReportDetail:
    """Most recent published report with full JSON payload and rendered markdown."""
    result = await db.execute(
        select(PreMarketReport)
        .where(PreMarketReport.is_published.is_(True))
        .order_by(PreMarketReport.report_date.desc())
        .limit(1)
    )
    report = result.scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail="No published report found.")
    date_str = report.report_date.isoformat()
    return ReportDetail(
        slug=report.slug,
        report_date=date_str,
        title=_report_title(date_str),
        report_data=report.report_data,
        markdown_content=report.markdown_content,
        created_at=report.created_at,
    )


@router.get("/api/reports/{slug}", response_model=ReportDetail)
async def get_report_by_slug(
    slug: str,
    db: AsyncSession = Depends(get_db),
) -> ReportDetail:
    """Published report by date-slug (e.g. 2026-04-16)."""
    result = await db.execute(
        select(PreMarketReport).where(
            PreMarketReport.slug == slug,
            PreMarketReport.is_published.is_(True),
        )
    )
    report = result.scalar_one_or_none()
    if report is None:
        raise HTTPException(status_code=404, detail=f"Report '{slug}' not found.")
    date_str = report.report_date.isoformat()
    return ReportDetail(
        slug=report.slug,
        report_date=date_str,
        title=_report_title(date_str),
        report_data=report.report_data,
        markdown_content=report.markdown_content,
        created_at=report.created_at,
    )


# ---------------------------------------------------------------------------
# Unified blog listing (reports + manual posts merged by date)
# ---------------------------------------------------------------------------

@router.get("/api/blog", response_model=BlogListResponse)
async def list_blog(
    limit: int = Query(default=_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> BlogListResponse:
    """
    Paginated union of published pre-market reports and manual blog posts,
    sorted by most-recent publication date first.

    Both tables are small (one report per trading day, few manual posts), so
    the merge is done in Python after two lightweight DB queries.
    """
    reports_result = await db.execute(
        select(
            PreMarketReport.slug,
            PreMarketReport.report_date,
            PreMarketReport.report_data,
        )
        .where(PreMarketReport.is_published.is_(True))
        .order_by(PreMarketReport.report_date.desc())
    )
    report_rows = reports_result.all()

    posts_result = await db.execute(
        select(
            BlogPost.slug,
            BlogPost.title,
            BlogPost.excerpt,
            BlogPost.published_at,
            BlogPost.created_at,
            BlogPost.tags,
        )
        .where(BlogPost.is_published.is_(True))
        .order_by(BlogPost.published_at.desc())
    )
    post_rows = posts_result.all()

    cards: list[tuple[str, BlogCard]] = []

    for r in report_rows:
        date_str = r.report_date.isoformat()
        cards.append((
            date_str,
            BlogCard(
                type="report",
                slug=r.slug,
                title=_report_title(date_str),
                excerpt=_report_excerpt(r.report_data),
                published_at=date_str,
                tags=None,
            ),
        ))

    for p in post_rows:
        date_str = _pub_date_str(p.published_at, p.created_at)
        cards.append((
            date_str,
            BlogCard(
                type="post",
                slug=p.slug,
                title=p.title,
                excerpt=p.excerpt,
                published_at=date_str,
                tags=list(p.tags) if p.tags else None,
            ),
        ))

    # ISO date strings sort lexicographically — stable descending sort
    cards.sort(key=lambda x: x[0], reverse=True)
    total = len(cards)
    page = cards[offset: offset + limit]

    return BlogListResponse(
        total=total,
        limit=limit,
        offset=offset,
        posts=[card for _, card in page],
    )


@router.get("/api/blog/{slug}", response_model=BlogDetail)
async def get_blog_item(
    slug: str,
    db: AsyncSession = Depends(get_db),
) -> BlogDetail:
    """
    Fetch a single blog item by slug.
    Checks pre-market reports first, then manual blog posts.
    """
    report_result = await db.execute(
        select(PreMarketReport).where(
            PreMarketReport.slug == slug,
            PreMarketReport.is_published.is_(True),
        )
    )
    report = report_result.scalar_one_or_none()
    if report is not None:
        date_str = report.report_date.isoformat()
        return BlogDetail(
            type="report",
            slug=report.slug,
            title=_report_title(date_str),
            excerpt=_report_excerpt(report.report_data),
            content=report.markdown_content,
            report_data=report.report_data,
            published_at=date_str,
        )

    post_result = await db.execute(
        select(BlogPost).where(
            BlogPost.slug == slug,
            BlogPost.is_published.is_(True),
        )
    )
    post = post_result.scalar_one_or_none()
    if post is not None:
        return BlogDetail(
            type="post",
            slug=post.slug,
            title=post.title,
            excerpt=post.excerpt,
            content=post.content,
            report_data=None,
            published_at=_pub_date_str(post.published_at, post.created_at),
            meta_description=post.meta_description,
            tags=list(post.tags) if post.tags else None,
        )

    raise HTTPException(status_code=404, detail=f"Blog item '{slug}' not found.")


# ---------------------------------------------------------------------------
# Admin blog endpoints
# ---------------------------------------------------------------------------

@router.post(
    "/api/admin/blog",
    response_model=BlogPostResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_blog_post(
    body: BlogPostCreate,
    _admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
) -> BlogPostResponse:
    """Create a manual blog post. Slug is auto-generated from the title if omitted."""
    slug = (body.slug or _slugify(body.title)).strip()
    if not slug:
        raise HTTPException(status_code=422, detail="Could not derive a valid slug from title.")

    existing = await db.execute(select(BlogPost.id).where(BlogPost.slug == slug))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status_code=409, detail=f"Slug '{slug}' already in use.")

    post = BlogPost(
        title=body.title,
        slug=slug,
        content=body.content,
        excerpt=body.excerpt,
        meta_description=body.meta_description,
        tags=body.tags,
        is_published=body.is_published,
        published_at=body.published_at,
    )
    db.add(post)
    await db.flush()
    await db.refresh(post)
    return _blog_post_response(post)


@router.put("/api/admin/blog/{post_id}", response_model=BlogPostResponse)
async def update_blog_post(
    post_id: int,
    body: BlogPostUpdate,
    _admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
) -> BlogPostResponse:
    """Update a manual blog post by ID."""
    result = await db.execute(select(BlogPost).where(BlogPost.id == post_id))
    post = result.scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=404, detail=f"Blog post {post_id} not found.")

    if body.title is not None:
        post.title = body.title
    if body.slug is not None:
        new_slug = body.slug.strip()
        if new_slug != post.slug:
            conflict = await db.execute(
                select(BlogPost.id).where(BlogPost.slug == new_slug, BlogPost.id != post_id)
            )
            if conflict.scalar_one_or_none() is not None:
                raise HTTPException(status_code=409, detail=f"Slug '{new_slug}' already in use.")
            post.slug = new_slug
    if body.content is not None:
        post.content = body.content
    if body.excerpt is not None:
        post.excerpt = body.excerpt
    if body.meta_description is not None:
        post.meta_description = body.meta_description
    if body.tags is not None:
        post.tags = body.tags
    if body.is_published is not None:
        post.is_published = body.is_published
    if body.published_at is not None:
        post.published_at = body.published_at

    await db.flush()
    await db.refresh(post)
    return _blog_post_response(post)


@router.delete("/api/admin/blog/{post_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_blog_post(
    post_id: int,
    _admin: User = Depends(_require_admin),
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a manual blog post by ID."""
    result = await db.execute(select(BlogPost).where(BlogPost.id == post_id))
    post = result.scalar_one_or_none()
    if post is None:
        raise HTTPException(status_code=404, detail=f"Blog post {post_id} not found.")
    await db.delete(post)


# ---------------------------------------------------------------------------
# Internal serialiser
# ---------------------------------------------------------------------------

def _blog_post_response(post: BlogPost) -> BlogPostResponse:
    return BlogPostResponse(
        id=post.id,
        title=post.title,
        slug=post.slug,
        excerpt=post.excerpt,
        is_published=post.is_published,
        published_at=post.published_at,
        created_at=post.created_at,
        updated_at=post.updated_at,
        meta_description=post.meta_description,
        tags=list(post.tags) if post.tags else None,
    )
