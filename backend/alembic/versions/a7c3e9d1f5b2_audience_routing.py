"""audience routing: who posted a problem, who it is for, and account approval

Revision ID: a7c3e9d1f5b2
Revises: c1d2e3f4a5b6
Create Date: 2026-12-27 17:00:00.000000

Text columns with check constraints are used instead of new Postgres enum
values, because enum values cannot be removed again on downgrade.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'a7c3e9d1f5b2'
down_revision: Union[str, Sequence[str], None] = 'c1d2e3f4a5b6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

CHECKS = {
    'ck_problems_source': "source IN ('citizen', 'government')",
    'ck_problems_route': "route IN ('innovation', 'government_only', 'needs_review')",
    'ck_problems_audience': "audience IN ('students', 'industry', 'both')",
    'ck_problems_route_set_by': "route_set_by IN ('ai', 'manual')",
}


def upgrade() -> None:
    # Only citizens could post before this migration, so the default is correct
    # for every existing row. `route` stays NULL until the routing script runs.
    op.add_column('problems', sa.Column('source', sa.String(length=20), server_default='citizen', nullable=False))
    op.add_column('problems', sa.Column('route', sa.String(length=20), nullable=True))
    op.add_column('problems', sa.Column('audience', sa.String(length=20), nullable=True))
    op.add_column('problems', sa.Column('route_confidence', sa.Float(), nullable=True))
    op.add_column('problems', sa.Column('route_set_by', sa.String(length=10), nullable=True))
    op.add_column('problems', sa.Column('route_updated_at', sa.DateTime(timezone=True), nullable=True))
    for name, condition in CHECKS.items():
        op.create_check_constraint(name, 'problems', condition)
    op.create_index('ix_problems_source_route', 'problems', ['source', 'route'])

    op.add_column('users', sa.Column('is_approved', sa.Boolean(), server_default=sa.true(), nullable=False))
    # Anyone could register as admin or government before this change, so those
    # accounts are not trusted until reviewed: python -m scripts.review_accounts
    op.execute("UPDATE users SET is_approved = false WHERE role IN ('ADMIN', 'GOVERNMENT')")


def downgrade() -> None:
    op.drop_column('users', 'is_approved')
    op.drop_index('ix_problems_source_route', table_name='problems')
    for name in CHECKS:
        op.drop_constraint(name, 'problems', type_='check')
    for column in ('route_updated_at', 'route_set_by', 'route_confidence', 'audience', 'route', 'source'):
        op.drop_column('problems', column)
