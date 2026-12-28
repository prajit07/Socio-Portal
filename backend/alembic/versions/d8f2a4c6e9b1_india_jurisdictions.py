"""Add states_uts, districts, and government_jurisdictions tables.

Revision ID: d8f2a4c6e9b1
Revises: c9e5a1b3d7f4
Create Date: 2026-12-28 07:45:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d8f2a4c6e9b1"
down_revision: Union[str, None] = "c9e5a1b3d7f4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "states_uts",
        sa.Column("id", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("code", sa.String(length=64), nullable=False),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("district_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_states_uts_code", "states_uts", ["code"], unique=True)

    op.create_table(
        "districts",
        sa.Column("id", sa.String(length=20), nullable=False),
        sa.Column("state_id", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("code", sa.String(length=80), nullable=False),
        sa.Column("number_in_state", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["state_id"], ["states_uts.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("state_id", "code", name="uq_district_state_code"),
    )
    op.create_index("ix_districts_state_id", "districts", ["state_id"], unique=False)

    op.create_table(
        "government_jurisdictions",
        sa.Column("id", sa.String(length=20), nullable=False),
        sa.Column("user_id", sa.String(length=20), nullable=False),
        sa.Column("level", sa.String(length=16), nullable=False),
        sa.Column("state_id", sa.String(length=20), nullable=True),
        sa.Column("district_id", sa.String(length=20), nullable=True),
        sa.Column("designation", sa.String(length=120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["district_id"], ["districts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["state_id"], ["states_uts.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id"),
    )
    op.create_index("ix_government_jurisdictions_level", "government_jurisdictions", ["level"], unique=False)
    op.create_index("ix_government_jurisdictions_state_id", "government_jurisdictions", ["state_id"], unique=False)
    op.create_index("ix_government_jurisdictions_district_id", "government_jurisdictions", ["district_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_government_jurisdictions_district_id", table_name="government_jurisdictions")
    op.drop_index("ix_government_jurisdictions_state_id", table_name="government_jurisdictions")
    op.drop_index("ix_government_jurisdictions_level", table_name="government_jurisdictions")
    op.drop_table("government_jurisdictions")
    op.drop_index("ix_districts_state_id", table_name="districts")
    op.drop_table("districts")
    op.drop_index("ix_states_uts_code", table_name="states_uts")
    op.drop_table("states_uts")
