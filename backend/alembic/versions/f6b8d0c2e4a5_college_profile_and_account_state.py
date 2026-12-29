"""college tree + departments + faculty expertise; switch-off and forced password change

Revision ID: f6b8d0c2e4a5
Revises: e5a7c9b1d3f4
"""
import sqlalchemy as sa
from alembic import op

revision = "f6b8d0c2e4a5"
down_revision = "e5a7c9b1d3f4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("users", sa.Column("must_change_password", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column("universities", sa.Column("parent_id", sa.String(20), nullable=True))
    op.create_foreign_key("fk_universities_parent", "universities", "universities", ["parent_id"], ["id"])
    op.add_column("university_members", sa.Column("expertise", sa.JSON(), nullable=True))
    op.create_table(
        "university_departments",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("university_id", sa.String(20), sa.ForeignKey("universities.id"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("research_areas", sa.JSON(), nullable=True),
    )
    op.create_index("ix_university_departments_university_id", "university_departments", ["university_id"])


def downgrade() -> None:
    op.drop_index("ix_university_departments_university_id", table_name="university_departments")
    op.drop_table("university_departments")
    op.drop_column("university_members", "expertise")
    op.drop_constraint("fk_universities_parent", "universities", type_="foreignkey")
    op.drop_column("universities", "parent_id")
    op.drop_column("users", "must_change_password")
    op.drop_column("users", "is_active")
