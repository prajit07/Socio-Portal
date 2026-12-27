"""faculty and university admin accounts wait for approval

Revision ID: b8d4f0a2c6e3
Revises: a7c3e9d1f5b2
Create Date: 2026-12-27 19:00:00.000000

Data only. Anyone could register with these roles before, so existing accounts
cannot log in until reviewed: python -m scripts.review_accounts
"""
from typing import Sequence, Union

from alembic import op


revision: str = 'b8d4f0a2c6e3'
down_revision: Union[str, Sequence[str], None] = 'a7c3e9d1f5b2'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("UPDATE users SET is_approved = false WHERE role IN ('FACULTY', 'UNIVERSITY_ADMIN')")


def downgrade() -> None:
    # The previous version never asked for this approval.
    op.execute("UPDATE users SET is_approved = true WHERE role IN ('FACULTY', 'UNIVERSITY_ADMIN')")
