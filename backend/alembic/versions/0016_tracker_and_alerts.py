"""Revision 16 — the personal job tracker and saved-search alerts.

Two new tables, nothing altered:

* ``job_tracker_entry`` — a job in the seeker's *own* pipeline (stage,
  contact, follow-up date, the tailored resume that was sent). It may link
  to a board posting with ``ON DELETE SET NULL``: the pipeline outlives the
  listing. ``JobApplication`` stays the auditable record of applications
  made through CareerLens; this table is the personal CRM around all of
  them, including jobs found elsewhere.
* ``saved_search`` — the filter set behind a job alert, with
  ``last_notified_at`` so a publish-triggered alert never re-mails a posting
  the search has already reported. The employment/workplace columns reuse
  the enum types 0015 created (``create_type=False``).

Constraint names follow ``app.db.base.NAMING_CONVENTION`` exactly, because
``test_schema_matches_models`` compares the live catalogue with the model
metadata name-for-name.

Revision ID: 0016_tracker_and_alerts
Revises: 0015_job_postings
Create Date: 2026-12-10
"""

from __future__ import annotations

from typing import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0016_tracker_and_alerts"
down_revision: str | None = "0015_job_postings"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TRACKER_STAGES = [
    "bookmarked",
    "applying",
    "applied",
    "interviewing",
    "offer",
    "accepted",
    "rejected",
    "withdrawn",
]


def upgrade() -> None:
    op.create_table(
        "job_tracker_entry",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_posting_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("company_name", sa.String(length=160), nullable=False),
        sa.Column("location", sa.String(length=160), nullable=True),
        sa.Column("url", sa.String(length=1000), nullable=True),
        sa.Column(
            "stage",
            sa.Enum(*TRACKER_STAGES, name="tracker_stage"),
            nullable=False,
            server_default="bookmarked",
        ),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("contact_name", sa.String(length=120), nullable=True),
        sa.Column("contact_email", sa.String(length=320), nullable=True),
        sa.Column("follow_up_date", sa.Date(), nullable=True),
        sa.Column("applied_at", sa.Date(), nullable=True),
        sa.Column("tailored_resume", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(trim(title)) > 0", name=op.f("ck_job_tracker_entry_title_not_blank")),
        sa.CheckConstraint(
            "length(trim(company_name)) > 0",
            name=op.f("ck_job_tracker_entry_company_name_not_blank"),
        ),
        sa.ForeignKeyConstraint(["job_posting_id"], ["job_posting.id"], name=op.f("fk_job_tracker_entry_job_posting_id_job_posting"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name=op.f("fk_job_tracker_entry_user_id_user"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_tracker_entry")),
    )
    op.create_index("ix_job_tracker_entry_user_stage", "job_tracker_entry", ["user_id", "stage"])
    op.create_index(
        "ix_job_tracker_entry_user_follow_up", "job_tracker_entry", ["user_id", "follow_up_date"]
    )

    # employment_type / workplace_type types already exist (created by 0015).
    op.create_table(
        "saved_search",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("job_role_id", sa.Integer(), nullable=True),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("q", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("category", sa.String(length=80), nullable=False, server_default=""),
        sa.Column("location", sa.String(length=160), nullable=False, server_default=""),
        sa.Column(
            "employment_type",
            postgresql.ENUM("full_time", "part_time", "contract", "internship", "freelance", name="employment_type", create_type=False),
            nullable=True,
        ),
        sa.Column(
            "workplace_type",
            postgresql.ENUM("on_site", "hybrid", "remote", name="workplace_type", create_type=False),
            nullable=True,
        ),
        sa.Column("seniority", sa.String(length=40), nullable=True),
        sa.Column("min_salary", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("featured_only", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("email_alerts", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_notified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("length(trim(name)) > 0", name=op.f("ck_saved_search_name_not_blank")),
        sa.CheckConstraint(
            "min_salary IS NULL OR min_salary >= 0",
            name=op.f("ck_saved_search_min_salary_non_negative"),
        ),
        sa.ForeignKeyConstraint(["job_role_id"], ["job_role.id"], name=op.f("fk_saved_search_job_role_id_job_role"), ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], name=op.f("fk_saved_search_user_id_user"), ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_search")),
    )
    op.create_index("ix_saved_search_user", "saved_search", ["user_id", "created_at"])


def downgrade() -> None:
    op.drop_table("saved_search")
    op.drop_table("job_tracker_entry")
    op.execute("DROP TYPE IF EXISTS tracker_stage")
