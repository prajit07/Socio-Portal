"""district link on offices and complaint assignments (district / state login scoping)

Revision ID: a1b3c5d7e9f0
Revises: f2c4e6a8b0d3
"""
import sqlalchemy as sa
from alembic import op

revision = "a1b3c5d7e9f0"
down_revision = "f2c4e6a8b0d3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("department_offices", "complaint_assignments"):
        op.add_column(table, sa.Column("district_id", sa.String(20), nullable=True))
        op.create_foreign_key(f"fk_{table}_district", table, "districts", ["district_id"], ["id"])
        op.create_index(f"ix_{table}_district_id", table, ["district_id"])


def downgrade() -> None:
    for table in ("complaint_assignments", "department_offices"):
        op.drop_index(f"ix_{table}_district_id", table_name=table)
        op.drop_constraint(f"fk_{table}_district", table, type_="foreignkey")
        op.drop_column(table, "district_id")
