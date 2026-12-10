"""quote_col on result / threshold (RF-INC-0001: bounded quote windows instead of whole lines).

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("result", "threshold"):
        op.add_column(table, sa.Column("quote_col", sa.Integer(), server_default="0", nullable=False))


def downgrade() -> None:
    for table in ("result", "threshold"):
        op.drop_column(table, "quote_col")
