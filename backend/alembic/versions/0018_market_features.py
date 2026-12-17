"""Revision 18 — market features: cover letters, posting reports, employers.

Alters existing tables and adds one new table:

* ``job_tracker_entry.cover_letter`` — the truth-bounded cover letter draft
  (or the candidate's edited version) stored next to the resume pack.
* ``job_posting.employer_id`` — the employer account that submitted a posting
  for review. ``ON DELETE SET NULL`` keeps the vacancy and its application
  history if the employer later deletes their account.
* ``posting_status`` gains ``pending_review``: employer submissions are never
  published automatically; an administrator reviews and publishes them.
* ``user_role`` gains ``employer``: self-service registration may create a
  job-seeker or an employer account, never an administrator.
* ``job_posting_report`` — candidate reports about postings (scam, misleading,
  discriminatory, expired, other), reviewed by an administrator. The table is
  a human moderation queue, not an automated trust score.

Constraint names follow ``app.db.base.NAMING_CONVENTION`` exactly, because
``test_schema_matches_models`` compares the live catalogue with the model
metadata name-for-name.

Revision ID: 0018_market_features
Revises: 0017_tracker_and_alerts
Create Date: 2026-12-16
"""

from __future__ import annotations

from typing import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018_market_features"
down_revision: str | None = "0017_tracker_and_alerts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REPORT_REASONS = ["scam", "misleading", "discriminatory", "expired", "other"]
REPORT_STATUSES = ["open", "reviewing", "resolved", "dismissed"]


def upgrade() -> None:
    # PostgreSQL 12+ allows ADD VALUE inside a transaction; the new values are
    # not used as data in this migration, only as enum labels.
    op.execute("ALTER TYPE user_role ADD VALUE IF NOT EXISTS 'employer'")
    op.execute("ALTER TYPE posting_status ADD VALUE IF NOT EXISTS 'pending_review'")

    op.add_column("job_tracker_entry", sa.Column("cover_letter", sa.Text(), nullable=True))

    op.add_column("job_posting", sa.Column("employer_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_job_posting_employer_id_user"),
        "job_posting",
        "user",
        ["employer_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_job_posting_employer", "job_posting", ["employer_id"])

    op.create_table(
        "job_posting_report",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("job_posting_id", sa.Integer(), nullable=False),
        sa.Column("reporter_id", sa.Integer(), nullable=True),
        sa.Column(
            "reason",
            sa.Enum(*REPORT_REASONS, name="report_reason"),
            nullable=False,
        ),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.Enum(*REPORT_STATUSES, name="report_status"),
            nullable=False,
            server_default="open",
        ),
        sa.Column("resolution_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_id", sa.Integer(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "details IS NULL OR length(trim(details)) > 0",
            name=op.f("ck_job_posting_report_details_not_blank_if_present"),
        ),
        sa.ForeignKeyConstraint(
            ["job_posting_id"],
            ["job_posting.id"],
            name=op.f("fk_job_posting_report_job_posting_id_job_posting"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["reporter_id"],
            ["user.id"],
            name=op.f("fk_job_posting_report_reporter_id_user"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_id"],
            ["user.id"],
            name=op.f("fk_job_posting_report_reviewed_by_id_user"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_job_posting_report")),
        sa.UniqueConstraint(
            "reporter_id",
            "job_posting_id",
            name="uq_job_posting_report_reporter_posting",
        ),
    )
    op.create_index(
        "ix_job_posting_report_posting_status",
        "job_posting_report",
        ["job_posting_id", "status"],
    )
    op.create_index(
        "ix_job_posting_report_status_created",
        "job_posting_report",
        ["status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_job_posting_report_status_created", table_name="job_posting_report")
    op.drop_index("ix_job_posting_report_posting_status", table_name="job_posting_report")
    op.drop_table("job_posting_report")
    op.execute("DROP TYPE IF EXISTS report_status")
    op.execute("DROP TYPE IF EXISTS report_reason")

    op.drop_index("ix_job_posting_employer", table_name="job_posting")
    op.drop_constraint(
        op.f("fk_job_posting_employer_id_user"), "job_posting", type_="foreignkey"
    )
    op.drop_column("job_posting", "employer_id")
    op.drop_column("job_tracker_entry", "cover_letter")

    # PostgreSQL cannot remove enum values in place. Convert any rows that use
    # the new labels, swap the type, then drop the old one.
    op.execute("UPDATE job_posting SET status = 'draft' WHERE status = 'pending_review'")
    op.execute("UPDATE \"user\" SET role = 'user' WHERE role = 'employer'")

    op.execute("ALTER TYPE posting_status RENAME TO posting_status_old")
    op.execute("CREATE TYPE posting_status AS ENUM ('draft', 'published', 'closed', 'archived')")
    op.execute("ALTER TABLE job_posting ALTER COLUMN status DROP DEFAULT")
    op.execute(
        "ALTER TABLE job_posting ALTER COLUMN status TYPE posting_status "
        "USING status::text::posting_status"
    )
    op.execute("ALTER TABLE job_posting ALTER COLUMN status SET DEFAULT 'draft'")
    op.execute("DROP TYPE posting_status_old")

    op.execute("ALTER TYPE user_role RENAME TO user_role_old")
    op.execute("CREATE TYPE user_role AS ENUM ('user', 'admin')")
    op.execute('ALTER TABLE "user" ALTER COLUMN role DROP DEFAULT')
    op.execute(
        'ALTER TABLE "user" ALTER COLUMN role TYPE user_role USING role::text::user_role'
    )
    op.execute('ALTER TABLE "user" ALTER COLUMN role SET DEFAULT \'user\'')
    op.execute("DROP TYPE user_role_old")
