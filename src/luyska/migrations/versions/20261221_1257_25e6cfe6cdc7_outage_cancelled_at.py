"""Withdrawn planned outages: outage.cancelled_at (LUY-131, D-060)

Additive: a nullable column, no data to move. A planned outage the source withdrew before it
began gets the time of the run that found it gone; listed again, it is cleared. Plain ALTERs,
not batch mode: SQLite (3.35+) adds and drops a column in place, so a downgrade restores the
table exactly, where a batch rebuild rewrites its CREATE TABLE.

Revision ID: 25e6cfe6cdc7
Revises: d78b90f2b4bb
Create Date: 2026-12-21 12:57:37.588745
"""

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision = "25e6cfe6cdc7"
down_revision = "d78b90f2b4bb"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("outage", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("outage", "cancelled_at")
