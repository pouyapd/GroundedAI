"""Documents belong to a tenant; an identical file may exist once per tenant.

Existing documents move to the ``default`` tenant (the operator key's tenant), so a single-key
deployment behaves exactly as before.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-07
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("tenant_id", sa.String(40), nullable=False, server_default="default"),
    )
    op.drop_index("ix_documents_sha256", table_name="documents")
    op.create_index("ix_documents_tenant_sha256", "documents", ["tenant_id", "sha256"], unique=True)
    op.create_index("ix_documents_tenant_status", "documents", ["tenant_id", "status"])


def downgrade() -> None:
    # Fails if two tenants hold the same file, which the old schema cannot represent.
    op.drop_index("ix_documents_tenant_status", table_name="documents")
    op.drop_index("ix_documents_tenant_sha256", table_name="documents")
    op.create_index("ix_documents_sha256", "documents", ["sha256"], unique=True)
    op.execute("ALTER TABLE documents DROP COLUMN tenant_id")
