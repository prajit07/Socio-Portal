"""college registry columns, head claim and who created each member

Revision ID: e5a7c9b1d3f4
Revises: d4f6a8c0e2b3
"""
import sqlalchemy as sa
from alembic import op

revision = "e5a7c9b1d3f4"
down_revision = "d4f6a8c0e2b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("universities", sa.Column("source", sa.String(20), nullable=True))
    op.add_column("universities", sa.Column("aishe_code", sa.String(40), nullable=True))
    op.add_column("universities", sa.Column("institution_type", sa.String(80), nullable=True))
    op.add_column("universities", sa.Column("website", sa.String(300), nullable=True))
    op.add_column("universities", sa.Column("domains", sa.JSON(), nullable=True))
    op.add_column("universities", sa.Column("verification_status", sa.String(20), nullable=False, server_default="unclaimed"))
    op.add_column("universities", sa.Column("head_user_id", sa.String(20), nullable=True))
    op.create_foreign_key("fk_universities_head", "universities", "users", ["head_user_id"], ["id"])
    op.create_index("ix_universities_state_name", "universities", ["state", "name"])
    op.add_column("university_members", sa.Column("added_by", sa.String(20), nullable=True))
    # Institutes that already have an admin were set up by hand before the registry: keep them working.
    op.execute(
        "UPDATE universities SET verification_status = 'legacy', verified = TRUE "
        "WHERE id IN (SELECT university_id FROM university_members WHERE member_role = 'admin')"
    )


def downgrade() -> None:
    op.drop_column("university_members", "added_by")
    op.drop_index("ix_universities_state_name", table_name="universities")
    op.drop_constraint("fk_universities_head", "universities", type_="foreignkey")
    for c in ("head_user_id", "verification_status", "domains", "website", "institution_type", "aishe_code", "source"):
        op.drop_column("universities", c)
