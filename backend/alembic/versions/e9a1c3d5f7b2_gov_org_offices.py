"""Add departments, office tree, places, location rules and officers.

Revision ID: e9a1c3d5f7b2
Revises: d8f2a4c6e9b1
Create Date: 2026-12-28 09:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e9a1c3d5f7b2"
down_revision: Union[str, None] = "d8f2a4c6e9b1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

_NOW = sa.text("now()")


def upgrade() -> None:
    op.create_table(
        "government_departments",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("parent_id", sa.String(20), sa.ForeignKey("government_departments.id"), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("verification_status", sa.String(16), nullable=False, server_default="unverified"),
        sa.Column("is_dev_seed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
    )
    op.create_index("ix_government_departments_code", "government_departments", ["code"], unique=True)

    op.create_table(
        "department_offices",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("department_id", sa.String(20), sa.ForeignKey("government_departments.id"), nullable=False),
        sa.Column("parent_id", sa.String(20), sa.ForeignKey("department_offices.id"), nullable=True),
        sa.Column("level", sa.String(24), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("name_key", sa.String(200), nullable=False),
        sa.Column("path_key", sa.String(300), nullable=False, unique=True),
        sa.Column("source", sa.String(60), nullable=False, server_default="manual"),
        sa.Column("verification_status", sa.String(16), nullable=False, server_default="unverified"),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("office_email", sa.String(255), nullable=True),
        sa.Column("is_dev_seed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
    )
    op.create_index("ix_department_offices_parent_id", "department_offices", ["parent_id"])
    op.create_index("ix_department_offices_name_key", "department_offices", ["name_key"])
    op.create_index("ix_department_offices_dept_level", "department_offices", ["department_id", "level"])

    op.create_table(
        "places",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("kind", sa.String(24), nullable=False),
        sa.Column("code", sa.String(40), nullable=False),
        sa.Column("code_type", sa.String(16), nullable=False),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("name_key", sa.String(200), nullable=False),
        sa.Column("block_name", sa.String(160), nullable=True),
        sa.Column("district_name", sa.String(120), nullable=True),
        sa.Column("district_key", sa.String(120), nullable=True),
        sa.Column("district_id", sa.String(20), sa.ForeignKey("districts.id"), nullable=True),
        sa.Column("source", sa.String(60), nullable=False, server_default="tngis_excel"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
        sa.UniqueConstraint("kind", "code", name="uq_place_kind_code"),
    )
    op.create_index("ix_places_name_key", "places", ["name_key"])
    op.create_index("ix_places_district_key", "places", ["district_key"])

    op.create_table(
        "office_location_rules",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("department_id", sa.String(20), sa.ForeignKey("government_departments.id"), nullable=False),
        sa.Column("office_id", sa.String(20), sa.ForeignKey("department_offices.id"), nullable=False),
        sa.Column("place_id", sa.String(20), sa.ForeignKey("places.id"), nullable=True),
        sa.Column("match_key", sa.String(200), nullable=False),
        sa.Column("match_method", sa.String(16), nullable=False, server_default="name"),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(12), nullable=False, server_default="proposed"),
        sa.Column("created_by", sa.String(12), nullable=False, server_default="auto"),
        sa.Column("note", sa.String(300), nullable=True),
        sa.Column("verified_by", sa.String(20), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
        sa.UniqueConstraint("office_id", "match_key", name="uq_rule_office_key"),
    )
    op.create_index("ix_office_location_rules_key", "office_location_rules", ["department_id", "match_key"])

    op.create_table(
        "officers",
        sa.Column("id", sa.String(20), primary_key=True),
        sa.Column("user_id", sa.String(20), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("department_id", sa.String(20), sa.ForeignKey("government_departments.id"), nullable=False),
        sa.Column("office_id", sa.String(20), sa.ForeignKey("department_offices.id"), nullable=False),
        sa.Column("designation", sa.String(120), nullable=False),
        sa.Column("employee_id", sa.String(40), nullable=True),
        sa.Column("official_email", sa.String(255), nullable=True),
        sa.Column("active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("verification_status", sa.String(16), nullable=False, server_default="unverified"),
        sa.Column("effective_from", sa.Date(), nullable=True),
        sa.Column("effective_to", sa.Date(), nullable=True),
        sa.Column("is_dev_seed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=_NOW, nullable=False),
    )
    op.create_index("ix_officers_office_id", "officers", ["office_id"])


def downgrade() -> None:
    op.drop_index("ix_officers_office_id", table_name="officers")
    op.drop_table("officers")
    op.drop_index("ix_office_location_rules_key", table_name="office_location_rules")
    op.drop_table("office_location_rules")
    op.drop_index("ix_places_district_key", table_name="places")
    op.drop_index("ix_places_name_key", table_name="places")
    op.drop_table("places")
    op.drop_index("ix_department_offices_dept_level", table_name="department_offices")
    op.drop_index("ix_department_offices_name_key", table_name="department_offices")
    op.drop_index("ix_department_offices_parent_id", table_name="department_offices")
    op.drop_table("department_offices")
    op.drop_index("ix_government_departments_code", table_name="government_departments")
    op.drop_table("government_departments")
