"""Revision 14 — user-supplied LLM provider configurations.

One table: ``llm_provider_config``. A user may save several provider
connections (provider, base URL, model, and an API key encrypted at rest with
AES-256-GCM — see ``app.core.credentials``) and picks one as the default. With
no saved row, the deployment's environment provider (``GROQ_*``) is used
exactly as before, so this revision changes nothing for existing deployments.

Two database-level guarantees are worth stating:

* a partial unique index allows at most one ``is_default`` row per user, so
  "the default" cannot become ambiguous under a race; and
* the foreign key cascades from ``user``, so deleting an account deletes its
  stored credentials in the same statement.

Nothing here is destructive: one new table, no altered columns.

Revision ID: 0014_llm_provider_config
Revises: 0013_ai_features
Create Date: 2026-12-10
"""

from __future__ import annotations

from typing import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0014_llm_provider_config"
down_revision: str | None = "0013_ai_features"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "llm_provider_config",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("provider_key", sa.String(length=40), nullable=False),
        sa.Column("label", sa.String(length=120), nullable=False),
        sa.Column("base_url", sa.String(length=500), nullable=False),
        sa.Column("model", sa.String(length=200), nullable=False),
        sa.Column(
            "api_key_encrypted", sa.Text(), nullable=False, server_default=""
        ),
        sa.Column(
            "is_default", sa.Boolean(), nullable=False, server_default="false"
        ),
        sa.Column("last_test_status", sa.String(length=20), nullable=True),
        sa.Column("last_test_message", sa.String(length=300), nullable=True),
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "provider_key IN ('groq', 'openai', 'openrouter', 'together', "
            "'deepseek', 'ollama', 'custom')",
            name=op.f("ck_llm_provider_config_provider_key_allowed"),
        ),
        sa.CheckConstraint(
            "length(trim(label)) > 0",
            name=op.f("ck_llm_provider_config_label_not_blank"),
        ),
        sa.CheckConstraint(
            "length(trim(base_url)) > 0",
            name=op.f("ck_llm_provider_config_base_url_not_blank"),
        ),
        sa.CheckConstraint(
            "length(trim(model)) > 0",
            name=op.f("ck_llm_provider_config_model_not_blank"),
        ),
        sa.CheckConstraint(
            "last_test_status IS NULL OR last_test_status IN ('ok', 'failed')",
            name=op.f("ck_llm_provider_config_last_test_status_allowed"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user.id"],
            name=op.f("fk_llm_provider_config_user_id_user"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_llm_provider_config")),
    )
    op.create_index(
        "ix_llm_provider_user", "llm_provider_config", ["user_id", "created_at"]
    )
    # One default per user. A partial index (rather than a boolean column
    # checked in application code) is what makes that true under concurrency.
    op.create_index(
        "uq_llm_provider_one_default_per_user",
        "llm_provider_config",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_default"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_llm_provider_one_default_per_user", table_name="llm_provider_config"
    )
    op.drop_index("ix_llm_provider_user", table_name="llm_provider_config")
    op.drop_table("llm_provider_config")
