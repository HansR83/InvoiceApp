"""Invoice language per relation.

Revision ID: 0004
Revises: 0003
"""
import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("relations", sa.Column("language", sa.String(2), nullable=False, server_default="nl"))
    op.create_check_constraint("ck_relations_language", "relations", "language IN ('nl', 'en', 'de')")


def downgrade() -> None:
    op.drop_constraint("ck_relations_language", "relations", type_="check")
    op.drop_column("relations", "language")
