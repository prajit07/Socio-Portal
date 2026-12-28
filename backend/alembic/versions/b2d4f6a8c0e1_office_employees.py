"""office employees roster (sweepers, linemen, ...)

Revision ID: b2d4f6a8c0e1
Revises: a1b3c5d7e9f0
"""
import sqlalchemy as sa
from alembic import op

revision = "b2d4f6a8c0e1"
down_revision = "a1b3c5d7e9f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "office_employees",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("office_id", sa.String(20), sa.ForeignKey("department_offices.id"), nullable=False),
        sa.Column("department_id", sa.String(20), sa.ForeignKey("government_departments.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("employee_type", sa.String(40), nullable=False),
        sa.Column("employee_code", sa.String(40), nullable=True),
        sa.Column("phone", sa.String(32), nullable=True),
        sa.Column("notes", sa.String(300), nullable=True),
        sa.Column("active", sa.Boolean, nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.String(20), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_office_employees_office", "office_employees", ["office_id", "active"])


def downgrade() -> None:
    op.drop_index("ix_office_employees_office", table_name="office_employees")
    op.drop_table("office_employees")
