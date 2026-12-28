"""municipal corporations of every state, and a district collectorate office for every district

Data only. Builds the MUNICIPAL_CORPORATION and DISTRICT_ADMIN office trees (app/services/office_trees.py,
data in app/data/urban_bodies.py). Safe to run on a database that already has them.

Revision ID: d4f6a8c0e2b3
Revises: c3e5a7b9d1f2
"""
from alembic import op

revision = "d4f6a8c0e2b3"
down_revision = "c3e5a7b9d1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.services.office_trees import build

    print("office trees:", build(op.get_bind()))


def downgrade() -> None:
    # Complaints may already point at these offices; removing them would orphan the complaints.
    pass
