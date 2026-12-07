"""Documents record the PDF pages that have no extractable text (not searchable).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("pages_without_text", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE documents DROP COLUMN pages_without_text")
