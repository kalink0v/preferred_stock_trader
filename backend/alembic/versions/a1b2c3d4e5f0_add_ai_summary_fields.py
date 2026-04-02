"""add ai_summary fields to news and sec filing tables

Revision ID: a1b2c3d4e5f0
Revises: f1a2b3c4d5e6
Create Date: 2026-04-03

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a1b2c3d4e5f0"
down_revision: Union[str, None] = "f1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # news_articles — article content cache + rich AI summary fields
    op.add_column("news_articles", sa.Column("article_content", sa.Text(), nullable=True))
    op.add_column("news_articles", sa.Column("ai_summary", sa.Text(), nullable=True))
    op.add_column("news_articles", sa.Column("trader_action", sa.String(10), nullable=True))
    op.add_column("news_articles", sa.Column("common_price_impact", sa.Text(), nullable=True))
    op.add_column("news_articles", sa.Column("preferred_price_impact", sa.Text(), nullable=True))

    # sec_filing_classifications — filing content cache + rich AI summary fields
    op.add_column("sec_filing_classifications", sa.Column("filing_content_cache", sa.Text(), nullable=True))
    op.add_column("sec_filing_classifications", sa.Column("ai_summary", sa.Text(), nullable=True))
    op.add_column("sec_filing_classifications", sa.Column("trader_action", sa.String(10), nullable=True))
    op.add_column("sec_filing_classifications", sa.Column("common_price_impact", sa.Text(), nullable=True))
    op.add_column("sec_filing_classifications", sa.Column("preferred_price_impact", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("sec_filing_classifications", "preferred_price_impact")
    op.drop_column("sec_filing_classifications", "common_price_impact")
    op.drop_column("sec_filing_classifications", "trader_action")
    op.drop_column("sec_filing_classifications", "ai_summary")
    op.drop_column("sec_filing_classifications", "filing_content_cache")

    op.drop_column("news_articles", "preferred_price_impact")
    op.drop_column("news_articles", "common_price_impact")
    op.drop_column("news_articles", "trader_action")
    op.drop_column("news_articles", "ai_summary")
    op.drop_column("news_articles", "article_content")
