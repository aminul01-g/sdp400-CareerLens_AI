"""Revision 16 — job postings: real vacancies on top of the role knowledge base.

Four new tables, nothing altered:

* ``job_posting`` — a vacancy an administrator publishes (company, location,
  employment/workplace type, salary band, deadline, external apply URL),
  optionally linked to a ``job_role`` archetype with ``ON DELETE SET NULL``
  so deleting an archetype unlinks — never destroys — the vacancy.
* ``saved_job`` — a user's bookmark; the composite PK is the uniqueness rule.
* ``job_application`` — one application per (user, posting), ``ON DELETE
  RESTRICT`` from the posting so application history cannot be deleted out
  from under applicants (the service returns 409 and suggests archiving).
* ``job_view`` — signed-in view tracking for "recently viewed" and the
  admin engagement counts, which are derived from these rows at read time.

Constraint names follow ``app.db.base.NAMING_CONVENTION`` exactly, because
``test_schema_matches_models`` compares the live catalogue with the model
metadata name-for-name. Index names repeat the models' explicit names.

Revision ID: 0016_job_postings
Revises: 0015_llm_provider_config
Create Date: 2026-12-10
"""

from __future__ import annotations

from typing import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_job_postings"
down_revision: str | None = "0015_llm_provider_config"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENUMS = {
    "posting_status": ["draft", "published", "closed", "archived"],
    "employment_type": ["full_time", "part_time", "contract", "internship", "freelance"],
    "workplace_type": ["on_site", "hybrid", "remote"],
    "salary_period": ["monthly", "annual", "hourly"],
    "application_method": ["external", "internal"],
    "application_status": ["applied", "shortlisted", "interview", "offer", "rejected", "withdrawn"],
}


def _enum(name: str) -> sa.Enum:
    return sa.Enum(*ENUMS[name], name=name)


def upgrade() -> None:
    # Enum types are created by CREATE TABLE (as in 0001); creating them
    # explicitly first makes CREATE TABLE fail with DuplicateObject.
    op.create_table(
        "job_posting",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("slug", sa.String(length=180), nullable=False),
        sa.Column("company_name", sa.String(length=160), nullable=False),
        sa.Column("company_logo_url", sa.String(length=500), nullable=True),
        sa.Column("company_website", sa.String(length=500), nullable=True),
        sa.Column("job_role_id", sa.Integer(), nullable=True),
        sa.Column("category", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("location", sa.String(length=160), nullable=False),
        sa.Column("workplace_type", _enum("workplace_type"), nullable=False, server_default="on_site"),
        sa.Column("employment_type", _enum("employment_type"), nullable=False, server_default="full_time"),
        sa.Column("seniority", sa.String(length=40), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("responsibilities", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("requirements", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("skills", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="[]"),
        sa.Column("salary_min", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("salary_max", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("salary_currency", sa.String(length=3), nullable=False, server_default="BDT"),
        sa.Column("salary_period", _enum("salary_period"), nullable=False, server_default="monthly"),
        sa.Column("external_apply_url", sa.String(length=1000), nullable=True),
        sa.Column("application_deadline", sa.Date(), nullable=True),
        sa.Column("status", _enum("posting_status"), nullable=False, server_default="draft"),
        sa.Column("is_featured", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_id", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(trim(title)) > 0", name=op.f("ck_job_posting_title_not_blank")),
        sa.CheckConstraint("length(trim(company_name)) > 0", name=op.f("ck_job_posting_company_name_not_blank")),
        sa.CheckConstraint("length(trim(location)) > 0", name=op.f("ck_job_posting_location_not_blank")),
        sa.CheckConstraint("length(trim(description)) > 0", name=op.f("ck_job_posting_description_not_blank")),
        sa.CheckConstraint("salary_min IS NULL OR salary_min >= 0", name=op.f("ck_job_posting_salary_min_non_negative")),
        sa.CheckConstraint("salary_max IS NULL OR salary_max >= 0", name=op.f("ck_job_posting_salary_max_non_negative")),
        sa.CheckConstraint(
            "salary_min IS NULL OR salary_max IS NULL OR salary_min <= salary_max",
            name=op.f("ck_job_posting_salary_range_ordered"),
        ),
        sa.ForeignKeyConstraint(["created_by_id"], ["user.id"], name=op.f("fk_job_posting_created_by_id_user"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["job_role_id"], ["job_role.id"], name=op.f("fk_job_posting_job_role_id_job_role"), ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_posting")),
        sa.UniqueConstraint("slug", name=op.f("uq_job_posting_slug")),
    )
    op.create_index("ix_job_posting_company", "job_posting", ["company_name"])
    op.create_index("ix_job_posting_deadline", "job_posting", ["application_deadline"])
    op.create_index("ix_job_posting_employment_type", "job_posting", ["employment_type"])
    op.create_index("ix_job_posting_job_role", "job_posting", ["job_role_id"])
    op.create_index("ix_job_posting_location", "job_posting", ["location"])
    op.create_index("ix_job_posting_status_published", "job_posting", ["status", "published_at"])

    op.create_table(
        "saved_job",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_posting_id", sa.Integer(), nullable=False),
        sa.Column("saved_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["job_posting_id"], ["job_posting.id"], name=op.f("fk_saved_job_job_posting_id_job_posting"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name=op.f("fk_saved_job_user_id_user"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "job_posting_id", name=op.f("pk_saved_job")),
    )
    op.create_index("ix_saved_job_user_saved", "saved_job", ["user_id", "saved_at"])

    op.create_table(
        "job_application",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_posting_id", sa.Integer(), nullable=False),
        sa.Column("method", _enum("application_method"), nullable=False, server_default="internal"),
        sa.Column("status", _enum("application_status"), nullable=False, server_default="applied"),
        sa.Column("cover_message", sa.Text(), nullable=True),
        sa.Column("external_url", sa.String(length=1000), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["job_posting_id"], ["job_posting.id"], name=op.f("fk_job_application_job_posting_id_job_posting"), ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name=op.f("fk_job_application_user_id_user"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_application")),
        sa.UniqueConstraint("user_id", "job_posting_id", name="uq_job_application_user_posting"),
    )
    op.create_index("ix_job_application_posting_status", "job_application", ["job_posting_id", "status"])
    op.create_index("ix_job_application_user_applied", "job_application", ["user_id", "created_at"])

    op.create_table(
        "job_view",
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_posting_id", sa.Integer(), nullable=False),
        sa.Column("view_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("first_viewed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_viewed_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(["job_posting_id"], ["job_posting.id"], name=op.f("fk_job_view_job_posting_id_job_posting"), ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name=op.f("fk_job_view_user_id_user"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id", "job_posting_id", name=op.f("pk_job_view")),
    )
    op.create_index("ix_job_view_user_last", "job_view", ["user_id", "last_viewed_at"])


def downgrade() -> None:
    op.drop_table("job_view")
    op.drop_table("job_application")
    op.drop_table("saved_job")
    op.drop_table("job_posting")
    for name in ENUMS:
        op.execute(f"DROP TYPE IF EXISTS {name}")
