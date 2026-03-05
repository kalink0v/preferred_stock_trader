"""rename_fixed_spread_to_fixed_rate_and_normalize_benchmark_types

Revision ID: 853d7958de2e
Revises: e5f1a2b3c4d6
Create Date: 2026-03-05 23:33:56.025324

Changes:
- floating_rate_params: drop old `fixed_rate` column (redundant — equals coupon on security),
  rename `fixed_spread` → `fixed_rate` (the spread over benchmark after conversion, matching CSV).
- benchmark_rates: rename benchmark_type 'T5Y' → 'TY5Y' and 'T10Y' → 'TY10Y' to match CSV naming.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '853d7958de2e'
down_revision: Union[str, Sequence[str], None] = 'e5f1a2b3c4d6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # floating_rate_params: drop old fixed_rate column, rename fixed_spread -> fixed_rate
    op.drop_column('floating_rate_params', 'fixed_rate')
    op.alter_column('floating_rate_params', 'fixed_spread', new_column_name='fixed_rate')

    # Normalize benchmark type names in both tables: T5Y -> TY5Y, T10Y -> TY10Y
    op.execute("UPDATE benchmark_rates SET benchmark_type = 'TY5Y'  WHERE benchmark_type = 'T5Y'")
    op.execute("UPDATE benchmark_rates SET benchmark_type = 'TY10Y' WHERE benchmark_type = 'T10Y'")
    op.execute("UPDATE floating_rate_params SET benchmark_type = 'TY5Y'  WHERE benchmark_type = 'T5Y'")
    op.execute("UPDATE floating_rate_params SET benchmark_type = 'TY10Y' WHERE benchmark_type = 'T10Y'")


def downgrade() -> None:
    # Restore benchmark_rates names
    op.execute("UPDATE benchmark_rates SET benchmark_type = 'T5Y'  WHERE benchmark_type = 'TY5Y'")
    op.execute("UPDATE benchmark_rates SET benchmark_type = 'T10Y' WHERE benchmark_type = 'TY10Y'")

    # Restore floating_rate_params: rename fixed_rate -> fixed_spread, re-add fixed_rate column
    op.alter_column('floating_rate_params', 'fixed_rate', new_column_name='fixed_spread')
    op.add_column('floating_rate_params', sa.Column('fixed_rate', sa.Numeric(8, 4), nullable=True))
