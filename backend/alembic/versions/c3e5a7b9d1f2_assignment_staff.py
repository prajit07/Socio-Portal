"""field staff member assigned to a complaint

Revision ID: c3e5a7b9d1f2
Revises: b2d4f6a8c0e1
"""
import sqlalchemy as sa
from alembic import op

revision = "c3e5a7b9d1f2"
down_revision = "b2d4f6a8c0e1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("complaint_assignments", sa.Column("assigned_employee_id", sa.String(20), nullable=True))
    op.create_foreign_key("fk_assignment_employee", "complaint_assignments", "office_employees", ["assigned_employee_id"], ["id"])
    op.create_index("ix_complaint_assignments_employee", "complaint_assignments", ["assigned_employee_id"])


def downgrade() -> None:
    op.drop_index("ix_complaint_assignments_employee", table_name="complaint_assignments")
    op.drop_constraint("fk_assignment_employee", "complaint_assignments", type_="foreignkey")
    op.drop_column("complaint_assignments", "assigned_employee_id")
