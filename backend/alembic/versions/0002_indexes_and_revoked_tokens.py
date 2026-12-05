"""Add query indexes, auth_provider column, and revoked_tokens table.

Revision ID: 0002_indexes_and_revoked_tokens
Revises: 0001_initial_schema
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_indexes_and_revoked_tokens"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("auth_provider", sa.String(length=32), nullable=False, server_default="local"),
    )

    op.create_table(
        "revoked_tokens",
        sa.Column("jti", sa.String(length=64), nullable=False),
        sa.Column("token_type", sa.String(length=16), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("jti"),
    )
    op.create_index(op.f("ix_revoked_tokens_expires_at"), "revoked_tokens", ["expires_at"], unique=False)

    op.create_index(op.f("ix_letterhead_templates_updated_at"), "letterhead_templates", ["updated_at"], unique=False)
    op.create_index(op.f("ix_documents_created_at"), "documents", ["created_at"], unique=False)
    op.create_index(op.f("ix_documents_expires_at"), "documents", ["expires_at"], unique=False)
    op.create_index(op.f("ix_processing_jobs_created_at"), "processing_jobs", ["created_at"], unique=False)
    op.create_index(op.f("ix_processing_jobs_updated_at"), "processing_jobs", ["updated_at"], unique=False)
    op.create_index(op.f("ix_processing_jobs_expires_at"), "processing_jobs", ["expires_at"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_processing_jobs_expires_at"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_updated_at"), table_name="processing_jobs")
    op.drop_index(op.f("ix_processing_jobs_created_at"), table_name="processing_jobs")
    op.drop_index(op.f("ix_documents_expires_at"), table_name="documents")
    op.drop_index(op.f("ix_documents_created_at"), table_name="documents")
    op.drop_index(op.f("ix_letterhead_templates_updated_at"), table_name="letterhead_templates")
    op.drop_index(op.f("ix_revoked_tokens_expires_at"), table_name="revoked_tokens")
    op.drop_table("revoked_tokens")
    op.drop_column("users", "auth_provider")
