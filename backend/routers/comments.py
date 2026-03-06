"""
Comments API router.

Step 29.12: list, create, vote, and delete comments for security detail pages.

Auth note:
    Full JWT auth is planned for Milestone 31. Until then, write endpoints use
    a temporary `X-User-Id` header to identify the acting user. Admin deletes
    can additionally use the same `X-Admin-Key` header pattern as admin routes.
"""

from __future__ import annotations

import math
import os
from collections import defaultdict
from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from models.comment import Comment, CommentVote
from models.security import Security
from models.user import User

router = APIRouter(prefix="/api", tags=["comments"])

_DEFAULT_LIMIT = 20
_MAX_LIMIT = 100
_ALLOWED_SORTS = {"newest", "top"}


class CommentResponse(BaseModel):
    id: int
    user_display_name: str
    body: str
    upvotes: int
    downvotes: int
    created_at: datetime
    updated_at: datetime
    can_delete: bool = False
    replies: list["CommentResponse"] = Field(default_factory=list)


class CommentPageResponse(BaseModel):
    total: int
    page: int
    limit: int
    pages: int
    data: list[CommentResponse]


class CreateCommentRequest(BaseModel):
    body: str = Field(..., min_length=1, max_length=2000)
    parent_comment_id: int | None = None


class VoteRequest(BaseModel):
    value: int


class VoteResponse(BaseModel):
    upvotes: int
    downvotes: int


def _display_name_for_user(user: User) -> str:
    if user.display_name and user.display_name.strip():
        return user.display_name.strip()
    if user.email and "@" in user.email:
        return user.email.split("@", 1)[0]
    return f"User {user.id}"


def _is_admin_request(x_admin_key: str | None) -> bool:
    expected_key = os.getenv("ADMIN_API_KEY", "dev-admin-key-change-me")
    return bool(x_admin_key and x_admin_key == expected_key)


async def _get_security_by_symbol(db: AsyncSession, symbol: str) -> Security:
    normalized = symbol.strip().lower()
    result = await db.execute(
        select(Security).where(func.lower(Security.symbol) == normalized)
    )
    security = result.scalar_one_or_none()
    if security is None:
        raise HTTPException(status_code=404, detail=f"Security '{symbol}' not found.")
    return security


async def _get_current_user(
    db: AsyncSession,
    x_user_id: str | None,
) -> User:
    if not x_user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide X-User-Id header.",
        )

    try:
        user_id = int(x_user_id)
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid X-User-Id header.",
        ) from exc

    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found for supplied X-User-Id header.",
        )
    return user


async def _get_optional_current_user_id(
    db: AsyncSession,
    x_user_id: str | None,
) -> int | None:
    if not x_user_id:
        return None

    try:
        user_id = int(x_user_id)
    except (TypeError, ValueError):
        return None

    result = await db.execute(select(User.id).where(User.id == user_id))
    return result.scalar_one_or_none()


async def _get_comment_or_404(db: AsyncSession, comment_id: int) -> Comment:
    result = await db.execute(select(Comment).where(Comment.id == comment_id))
    comment = result.scalar_one_or_none()
    if comment is None:
        raise HTTPException(status_code=404, detail=f"Comment '{comment_id}' not found.")
    return comment


def _serialize_comment(
    comment: Comment,
    user: User,
    *,
    acting_user_id: int | None = None,
    is_admin: bool = False,
) -> CommentResponse:
    return CommentResponse(
        id=comment.id,
        user_display_name=_display_name_for_user(user),
        body=comment.body,
        upvotes=comment.upvotes,
        downvotes=comment.downvotes,
        created_at=comment.created_at,
        updated_at=comment.updated_at,
        can_delete=is_admin or (acting_user_id is not None and comment.user_id == acting_user_id),
        replies=[],
    )


async def _load_comment_response(
    db: AsyncSession,
    comment_id: int,
    *,
    acting_user_id: int | None = None,
    is_admin: bool = False,
) -> CommentResponse:
    result = await db.execute(
        select(Comment, User)
        .join(User, User.id == Comment.user_id)
        .where(Comment.id == comment_id)
    )
    row = result.one_or_none()
    if row is None:
        raise HTTPException(status_code=404, detail=f"Comment '{comment_id}' not found.")
    comment, user = row
    return _serialize_comment(
        comment,
        user,
        acting_user_id=acting_user_id,
        is_admin=is_admin,
    )


@router.get("/securities/{symbol}/comments", response_model=CommentPageResponse)
async def list_comments(
    symbol: str,
    sort: str = Query("newest", description="Sort order: newest or top"),
    page: int = Query(1, ge=1),
    limit: int = Query(_DEFAULT_LIMIT, ge=1, le=_MAX_LIMIT),
    db: AsyncSession = Depends(get_db),
    x_user_id: str | None = Header(None, alias="X-User-Id"),
    x_admin_key: str | None = Header(None, alias="X-Admin-Key"),
) -> CommentPageResponse:
    security = await _get_security_by_symbol(db, symbol)
    acting_user_id = await _get_optional_current_user_id(db, x_user_id)
    is_admin = _is_admin_request(x_admin_key)

    normalized_sort = sort.strip().lower()
    if normalized_sort not in _ALLOWED_SORTS:
        valid = ", ".join(sorted(_ALLOWED_SORTS))
        raise HTTPException(
            status_code=422,
            detail=f"Invalid sort '{sort}'. Valid values: {valid}",
        )

    total_stmt = select(func.count(Comment.id)).where(
        Comment.security_id == security.id,
        Comment.parent_comment_id.is_(None),
    )
    total = (await db.execute(total_stmt)).scalar_one()

    score_expr = Comment.upvotes - Comment.downvotes
    order_by = (
        [Comment.created_at.desc(), Comment.id.desc()]
        if normalized_sort == "newest"
        else [score_expr.desc(), Comment.upvotes.desc(), Comment.created_at.desc(), Comment.id.desc()]
    )

    stmt = (
        select(Comment, User)
        .join(User, User.id == Comment.user_id)
        .where(
            Comment.security_id == security.id,
            Comment.parent_comment_id.is_(None),
        )
        .order_by(*order_by)
        .offset((page - 1) * limit)
        .limit(limit)
    )
    top_rows = (await db.execute(stmt)).all()

    top_comments = [
        _serialize_comment(
            comment,
            user,
            acting_user_id=acting_user_id,
            is_admin=is_admin,
        )
        for comment, user in top_rows
    ]
    top_ids = [comment.id for comment, _user in top_rows]

    replies_by_parent: dict[int, list[CommentResponse]] = defaultdict(list)
    if top_ids:
        reply_stmt = (
            select(Comment, User)
            .join(User, User.id == Comment.user_id)
            .where(Comment.parent_comment_id.in_(top_ids))
            .order_by(Comment.created_at.asc(), Comment.id.asc())
        )
        reply_rows = (await db.execute(reply_stmt)).all()
        for reply, user in reply_rows:
            if reply.parent_comment_id is not None:
                replies_by_parent[reply.parent_comment_id].append(
                    _serialize_comment(
                        reply,
                        user,
                        acting_user_id=acting_user_id,
                        is_admin=is_admin,
                    )
                )

    for comment in top_comments:
        comment.replies = replies_by_parent.get(comment.id, [])

    return CommentPageResponse(
        total=total,
        page=page,
        limit=limit,
        pages=math.ceil(total / limit) if total else 0,
        data=top_comments,
    )


@router.post(
    "/securities/{symbol}/comments",
    response_model=CommentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_comment(
    symbol: str,
    body: CreateCommentRequest,
    db: AsyncSession = Depends(get_db),
    x_user_id: str | None = Header(None, alias="X-User-Id"),
) -> CommentResponse:
    security = await _get_security_by_symbol(db, symbol)
    user = await _get_current_user(db, x_user_id)

    cleaned_body = body.body.strip()
    if not cleaned_body:
        raise HTTPException(status_code=400, detail="Comment body cannot be empty.")

    parent_comment_id = body.parent_comment_id
    if parent_comment_id is not None:
        parent = await _get_comment_or_404(db, parent_comment_id)
        if parent.security_id != security.id:
            raise HTTPException(
                status_code=400,
                detail="Parent comment does not belong to this security.",
            )
        if parent.parent_comment_id is not None:
            raise HTTPException(
                status_code=400,
                detail="Replies can only be added to top-level comments.",
            )

    comment = Comment(
        security_id=security.id,
        user_id=user.id,
        parent_comment_id=parent_comment_id,
        body=cleaned_body,
    )
    db.add(comment)
    await db.flush()
    await db.refresh(comment)

    return _serialize_comment(comment, user, acting_user_id=user.id)


@router.post("/comments/{comment_id}/vote", response_model=VoteResponse)
async def vote_on_comment(
    comment_id: int,
    body: VoteRequest,
    db: AsyncSession = Depends(get_db),
    x_user_id: str | None = Header(None, alias="X-User-Id"),
) -> VoteResponse:
    if body.value not in (-1, 1):
        raise HTTPException(status_code=400, detail="Vote value must be 1 or -1.")

    user = await _get_current_user(db, x_user_id)
    comment = await _get_comment_or_404(db, comment_id)

    existing_vote = (
        await db.execute(
            select(CommentVote).where(
                CommentVote.comment_id == comment.id,
                CommentVote.user_id == user.id,
            )
        )
    ).scalar_one_or_none()

    if existing_vote is None:
        db.add(
            CommentVote(
                comment_id=comment.id,
                user_id=user.id,
                vote_value=body.value,
            )
        )
        if body.value == 1:
            comment.upvotes += 1
        else:
            comment.downvotes += 1
    elif existing_vote.vote_value == body.value:
        await db.delete(existing_vote)
        if body.value == 1:
            comment.upvotes = max(0, comment.upvotes - 1)
        else:
            comment.downvotes = max(0, comment.downvotes - 1)
    else:
        previous_value = existing_vote.vote_value
        existing_vote.vote_value = body.value
        if previous_value == 1:
            comment.upvotes = max(0, comment.upvotes - 1)
            comment.downvotes += 1
        else:
            comment.downvotes = max(0, comment.downvotes - 1)
            comment.upvotes += 1

    await db.flush()
    await db.refresh(comment)

    return VoteResponse(upvotes=comment.upvotes, downvotes=comment.downvotes)


@router.delete("/comments/{comment_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_comment(
    comment_id: int,
    db: AsyncSession = Depends(get_db),
    x_user_id: str | None = Header(None, alias="X-User-Id"),
    x_admin_key: str | None = Header(None, alias="X-Admin-Key"),
) -> Response:
    comment = await _get_comment_or_404(db, comment_id)
    is_admin = _is_admin_request(x_admin_key)

    if not is_admin:
        user = await _get_current_user(db, x_user_id)
        if comment.user_id != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You may only delete your own comments unless you are an admin.",
            )

    await db.delete(comment)
    await db.flush()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
