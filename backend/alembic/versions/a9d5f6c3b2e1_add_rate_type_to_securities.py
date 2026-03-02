"""add_rate_type_to_securities

Revision ID: a9d5f6c3b2e1
Revises: 65a7ca6b04d7
Create Date: 2026-03-02 11:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "a9d5f6c3b2e1"
down_revision: Union[str, Sequence[str], None] = "65a7ca6b04d7"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("securities", sa.Column("rate_type", sa.String(length=20), nullable=True))
    op.create_index(op.f("ix_securities_rate_type"), "securities", ["rate_type"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_securities_rate_type"), table_name="securities")
    op.drop_column("securities", "rate_type")
