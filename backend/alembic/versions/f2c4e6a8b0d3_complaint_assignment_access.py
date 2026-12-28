"""Add officer access grants, department category rules, complaint assignments and history.

Revision ID: f2c4e6a8b0d3
Revises: e9a1c3d5f7b2
Create Date: 2026-12-28 11:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f2c4e6a8b0d3"
down_revision: Union[str, None] = "e9a1c3d5f7b2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "officer_access_grants",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("officer_id", sa.String(20), sa.ForeignKey("officers.id", ondelete="CASCADE"), nullable=False),
        sa.Column("office_id", sa.String(20), sa.ForeignKey("department_offices.id"), nullable=False),
        sa.Column("permission", sa.String(40), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False, server_default="posting"),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("granted_by", sa.String(20), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("reason", sa.String(300), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
    )
    op.create_index("ix_officer_access_grants_officer_perm", "officer_access_grants", ["officer_id", "permission"])
    op.create_index("ix_officer_access_grants_office", "officer_access_grants", ["office_id"])

    op.create_table(
        "department_category_rules",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("department_id", sa.String(20), sa.ForeignKey("government_departments.id"), nullable=False),
        sa.Column("category_key", sa.String(100), nullable=False),
        sa.Column("keyword", sa.String(80), nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
    )

    op.create_table(
        "complaint_assignments",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("problem_id", sa.String(20), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("department_id", sa.String(20), sa.ForeignKey("government_departments.id"), nullable=True),
        sa.Column("office_id", sa.String(20), sa.ForeignKey("department_offices.id"), nullable=True),
        sa.Column("officer_id", sa.String(20), sa.ForeignKey("officers.id"), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("method", sa.String(24), nullable=False, server_default="none"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("evidence", sa.JSON(), nullable=True),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("first_response_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sla_due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
    )
    op.create_index("ix_complaint_assignments_office_status", "complaint_assignments", ["office_id", "status"])
    op.create_index("ix_complaint_assignments_officer", "complaint_assignments", ["officer_id"])

    op.create_table(
        "complaint_assignment_history",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("assignment_id", sa.String(20), sa.ForeignKey("complaint_assignments.id", ondelete="CASCADE"), nullable=False),
        sa.Column("problem_id", sa.String(20), sa.ForeignKey("problems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event", sa.String(24), nullable=False),
        sa.Column("from_office_id", sa.String(20), nullable=True),
        sa.Column("to_office_id", sa.String(20), nullable=True),
        sa.Column("from_officer_id", sa.String(20), nullable=True),
        sa.Column("to_officer_id", sa.String(20), nullable=True),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=True),
        sa.Column("actor_user_id", sa.String(20), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
    )
    op.create_index("ix_complaint_assignment_history_problem", "complaint_assignment_history", ["problem_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_complaint_assignment_history_problem", table_name="complaint_assignment_history")
    op.drop_table("complaint_assignment_history")
    op.drop_index("ix_complaint_assignments_officer", table_name="complaint_assignments")
    op.drop_index("ix_complaint_assignments_office_status", table_name="complaint_assignments")
    op.drop_table("complaint_assignments")
    op.drop_table("department_category_rules")
    op.drop_index("ix_officer_access_grants_office", table_name="officer_access_grants")
    op.drop_index("ix_officer_access_grants_officer_perm", table_name="officer_access_grants")
    op.drop_table("officer_access_grants")
