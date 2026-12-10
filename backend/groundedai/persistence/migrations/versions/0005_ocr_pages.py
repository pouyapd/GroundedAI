"""Documents record the PDF pages read by OCR and why unsearched pages were not read.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-08
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("documents", sa.Column("ocr_pages", sa.JSON(), nullable=True))
    op.add_column("documents", sa.Column("unsearched_reason", sa.String(500), nullable=True))


def downgrade() -> None:
    op.execute("ALTER TABLE documents DROP COLUMN unsearched_reason")
    op.execute("ALTER TABLE documents DROP COLUMN ocr_pages")
