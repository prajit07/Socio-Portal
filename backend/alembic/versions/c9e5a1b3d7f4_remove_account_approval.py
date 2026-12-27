"""remove account approval: every registered account can log in

Revision ID: c9e5a1b3d7f4
Revises: b8d4f0a2c6e3
Create Date: 2026-12-27 21:00:00.000000

Accounts that were blocked by the two previous migrations can log in again,
except admin accounts, which the app no longer accepts at all.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'c9e5a1b3d7f4'
down_revision: Union[str, Sequence[str], None] = 'b8d4f0a2c6e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.drop_column('users', 'is_approved')


def downgrade() -> None:
    op.add_column('users', sa.Column('is_approved', sa.Boolean(), server_default=sa.true(), nullable=False))
