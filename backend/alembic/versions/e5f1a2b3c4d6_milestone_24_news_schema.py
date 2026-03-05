"""milestone_24_news_schema

Adds publisher_section column + new indexes to news_articles.
Creates news_publisher_discoveries audit table.
Renames source_name to VARCHAR(200) (was 100).
Drops unused category column.

Revision ID: e5f1a2b3c4d6
Revises: d1e2f3a4b5c6
Create Date: 2026-03-04 00:00:00.000000

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e5f1a2b3c4d6"
down_revision: Union[str, Sequence[str], None] = "d1e2f3a4b5c6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""

    # ── news_articles: add publisher_section column ──────────────────────
    op.add_column(
        "news_articles",
        sa.Column("publisher_section", sa.String(length=50), nullable=True),
    )

    # ── news_articles: widen source_name to VARCHAR(200) ────────────────
    op.alter_column(
        "news_articles",
        "source_name",
        existing_type=sa.String(length=100),
        type_=sa.String(length=200),
        existing_nullable=True,
    )

    # ── news_articles: drop unused category column ───────────────────────
    op.drop_column("news_articles", "category")

    # ── news_articles: add new indexes ───────────────────────────────────
    op.create_index(
        "ix_news_articles_publisher_section",
        "news_articles",
        ["publisher_section"],
        unique=False,
    )
    op.create_index(
        "ix_news_articles_source_name",
        "news_articles",
        ["source_name"],
        unique=False,
    )

    # ── Create news_publisher_discoveries table ───────────────────────────
    op.create_table(
        "news_publisher_discoveries",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("site", sa.Text(), nullable=False),
        sa.Column(
            "first_seen",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_seen",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("article_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("example_headline", sa.Text(), nullable=True),
        sa.Column("is_classified", sa.Boolean(), nullable=False, server_default="false"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("site", name="uq_news_publisher_discoveries_site"),
    )
    op.create_index(
        "ix_news_publisher_discoveries_last_seen",
        "news_publisher_discoveries",
        ["last_seen"],
        unique=False,
    )
    op.create_index(
        "ix_news_publisher_discoveries_is_classified",
        "news_publisher_discoveries",
        ["is_classified"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""

    # Drop news_publisher_discoveries
    op.drop_index(
        "ix_news_publisher_discoveries_is_classified",
        table_name="news_publisher_discoveries",
    )
    op.drop_index(
        "ix_news_publisher_discoveries_last_seen",
        table_name="news_publisher_discoveries",
    )
    op.drop_table("news_publisher_discoveries")

    # Revert news_articles changes
    op.drop_index("ix_news_articles_source_name", table_name="news_articles")
    op.drop_index("ix_news_articles_publisher_section", table_name="news_articles")
    op.drop_column("news_articles", "publisher_section")
    op.alter_column(
        "news_articles",
        "source_name",
        existing_type=sa.String(length=200),
        type_=sa.String(length=100),
        existing_nullable=True,
    )
    op.add_column(
        "news_articles",
        sa.Column("category", sa.String(length=50), nullable=True),
    )
