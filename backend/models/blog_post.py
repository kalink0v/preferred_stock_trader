"""Blog post model — manually authored content for the /blog listing."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from database import Base


class BlogPost(Base):
    """One row per manually created blog post. Reports appear separately."""

    __tablename__ = "blog_posts"
    __table_args__ = (
        UniqueConstraint("slug", name="uq_blog_posts_slug"),
        Index("ix_blog_posts_slug", "slug"),
        Index("ix_blog_posts_is_published", "is_published"),
        Index("ix_blog_posts_published_at", "published_at"),
        Index("ix_blog_posts_author_id", "author_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    title: Mapped[str] = mapped_column(Text, nullable=False)

    # URL-safe slug, auto-generated from title in the admin UI
    slug: Mapped[str] = mapped_column(Text, nullable=False)

    # Markdown body
    content: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Short teaser shown on the listing page
    excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Optional FK to the user who authored this post
    author_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )

    is_published: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false"),
    )

    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    # <meta name="description"> for SEO
    meta_description: Mapped[str | None] = mapped_column(String(300), nullable=True)

    # Free-form tags (e.g. ['preferred-stocks', 'ex-div'])
    tags: Mapped[list[str] | None] = mapped_column(ARRAY(String), nullable=True)
