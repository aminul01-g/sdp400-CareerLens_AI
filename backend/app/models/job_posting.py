"""``JobPosting`` — a real vacancy, as distinct from a ``JobRole``.

A ``JobRole`` is a career *archetype* in the knowledge base ("ML Engineer",
with a weighted required-skill set) that the recommendation engine scores
users against. A ``JobPosting`` is a concrete opening at a concrete company
that an administrator publishes: title, company, location, employment type,
salary band, deadline, and — usually — an external application URL.

The two are linked, not merged, on purpose:

* ``job_role_id`` is optional and ``ON DELETE SET NULL``. Deleting an
  archetype must not destroy a live vacancy; it merely loses its calculated
  match score.
* When a posting *is* linked, a signed-in user's match percentage is the
  engine's own compatibility with that role — the same number, with the same
  matched/missing-skill breakdown, shown on the recommendations screen.
  That explainability is the one thing the large job boards cannot offer:
  their score is a black box, this one links straight to the skill-gap
  report that produced it.

Engagement is stored as rows, never as denormalised counters:
``job_view`` / ``saved_job`` / ``job_application`` are the source of truth,
counts are derived with ``COUNT`` at read time, and there is no counter to
drift out of sync with the rows it summarises.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:  # pragma: no cover
    from app.models.job import JobRole
    from app.models.user import User


def _enum(name: str, enum_cls: type[StrEnum]) -> SAEnum:
    return SAEnum(
        enum_cls,
        name=name,
        values_callable=lambda e: [m.value for m in e],
    )


class PostingStatus(StrEnum):
    DRAFT = "draft"
    PENDING_REVIEW = "pending_review"
    PUBLISHED = "published"
    CLOSED = "closed"
    ARCHIVED = "archived"


class EmploymentType(StrEnum):
    FULL_TIME = "full_time"
    PART_TIME = "part_time"
    CONTRACT = "contract"
    INTERNSHIP = "internship"
    FREELANCE = "freelance"


class WorkplaceType(StrEnum):
    ON_SITE = "on_site"
    HYBRID = "hybrid"
    REMOTE = "remote"


class SalaryPeriod(StrEnum):
    MONTHLY = "monthly"
    ANNUAL = "annual"
    HOURLY = "hourly"


class ApplicationMethod(StrEnum):
    EXTERNAL = "external"
    INTERNAL = "internal"


class ApplicationStatus(StrEnum):
    APPLIED = "applied"
    SHORTLISTED = "shortlisted"
    INTERVIEW = "interview"
    OFFER = "offer"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class ReportReason(StrEnum):
    SCAM = "scam"
    MISLEADING = "misleading"
    DISCRIMINATORY = "discriminatory"
    EXPIRED = "expired"
    OTHER = "other"


class ReportStatus(StrEnum):
    OPEN = "open"
    REVIEWING = "reviewing"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class JobPosting(Base, TimestampMixin):
    __tablename__ = "job_posting"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="title_not_blank"),
        CheckConstraint("length(trim(company_name)) > 0", name="company_name_not_blank"),
        CheckConstraint("length(trim(location)) > 0", name="location_not_blank"),
        CheckConstraint("length(trim(description)) > 0", name="description_not_blank"),
        CheckConstraint(
            "salary_min IS NULL OR salary_min >= 0", name="salary_min_non_negative"
        ),
        CheckConstraint(
            "salary_max IS NULL OR salary_max >= 0", name="salary_max_non_negative"
        ),
        CheckConstraint(
            "salary_min IS NULL OR salary_max IS NULL OR salary_min <= salary_max",
            name="salary_range_ordered",
        ),
        Index("ix_job_posting_status_published", "status", "published_at"),
        Index("ix_job_posting_company", "company_name"),
        Index("ix_job_posting_location", "location"),
        Index("ix_job_posting_job_role", "job_role_id"),
        Index("ix_job_posting_employment_type", "employment_type"),
        Index("ix_job_posting_deadline", "application_deadline"),
        Index("ix_job_posting_employer", "employer_id"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    company_logo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    company_website: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # The archetype this vacancy maps to, when the administrator linked one.
    # SET NULL (not CASCADE, not RESTRICT): a vacancy outlives the archetype;
    # it only loses its calculated match score.
    job_role_id: Mapped[int | None] = mapped_column(
        ForeignKey("job_role.id", ondelete="SET NULL"), nullable=True
    )
    # A free-text classification shown as the posting's category chip.
    # Denormalised from the linked role's family at create time when the
    # administrator does not type one.
    category: Mapped[str] = mapped_column(
        String(80), nullable=False, default="", server_default=""
    )
    location: Mapped[str] = mapped_column(String(160), nullable=False)
    workplace_type: Mapped[WorkplaceType] = mapped_column(
        _enum("workplace_type", WorkplaceType),
        nullable=False,
        default=WorkplaceType.ON_SITE,
        server_default=WorkplaceType.ON_SITE.value,
    )
    employment_type: Mapped[EmploymentType] = mapped_column(
        _enum("employment_type", EmploymentType),
        nullable=False,
        default=EmploymentType.FULL_TIME,
        server_default=EmploymentType.FULL_TIME.value,
    )
    seniority: Mapped[str | None] = mapped_column(String(40), nullable=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    responsibilities: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    requirements: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    # Display/search skill labels typed by the administrator ("Python",
    # "FastAPI"). Distinct from the linked role's *weighted* requirements,
    # which drive the match score; these are what a reader scans.
    skills: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    salary_min: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    salary_max: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    salary_currency: Mapped[str] = mapped_column(
        String(3), nullable=False, default="BDT", server_default="BDT"
    )
    salary_period: Mapped[SalaryPeriod] = mapped_column(
        _enum("salary_period", SalaryPeriod),
        nullable=False,
        default=SalaryPeriod.MONTHLY,
        server_default=SalaryPeriod.MONTHLY.value,
    )
    # Where "Apply Now" sends the candidate. Null means applications are
    # taken internally (``JobApplication`` rows) instead of on the employer's
    # own site. Validated to be an http(s) URL at the schema layer; the
    # browser is always told it is leaving CareerLens before the redirect.
    external_apply_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    application_deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[PostingStatus] = mapped_column(
        _enum("posting_status", PostingStatus),
        nullable=False,
        default=PostingStatus.DRAFT,
        server_default=PostingStatus.DRAFT.value,
    )
    is_featured: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    # Set when an employer account submitted the posting; NULL for admin-created
    # listings. SET NULL keeps the vacancy (and its application history) when
    # the employer closes their account.
    employer_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )

    job_role: Mapped[JobRole | None] = relationship(back_populates="job_postings")
    creator: Mapped[User | None] = relationship(foreign_keys=[created_by_id])
    employer: Mapped[User | None] = relationship(foreign_keys=[employer_id])
    saved_by: Mapped[list[SavedJob]] = relationship(
        back_populates="job_posting", cascade="all, delete-orphan", passive_deletes=True
    )
    applications: Mapped[list[JobApplication]] = relationship(
        back_populates="job_posting", cascade="all, delete-orphan", passive_deletes=True
    )
    views: Mapped[list[JobView]] = relationship(
        back_populates="job_posting", cascade="all, delete-orphan", passive_deletes=True
    )
    reports: Mapped[list[JobPostingReport]] = relationship(
        back_populates="job_posting", cascade="all, delete-orphan", passive_deletes=True
    )

    @property
    def is_expired(self) -> bool:
        """A published posting past its deadline is no longer applyable.

        Derived, not stored: expiry is a function of today's date, so a
        stored flag would need a nightly job to stay true.
        """
        return (
            self.application_deadline is not None
            and self.application_deadline < date.today()
        )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<JobPosting id={self.id} title={self.title!r} status={self.status}>"


class SavedJob(Base):
    """A user's bookmark. The composite PK *is* the uniqueness rule."""

    __tablename__ = "saved_job"
    __table_args__ = (Index("ix_saved_job_user_saved", "user_id", "saved_at"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    job_posting_id: Mapped[int] = mapped_column(
        ForeignKey("job_posting.id", ondelete="CASCADE"), primary_key=True
    )
    saved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="saved_jobs")
    job_posting: Mapped[JobPosting] = relationship(back_populates="saved_by")


class JobApplication(Base, TimestampMixin):
    """One user's application to one posting.

    ``UNIQUE(user_id, job_posting_id)`` makes "apply twice" impossible at the
    database level; re-applying after a withdrawal reactivates the same row,
    so the apply/withdraw cycle a job seeker actually performs stays one
    auditable record rather than a pile of duplicates.

    ``external_url`` snapshots the employer's URL at apply time: if an admin
    later edits the posting's link, the record of where this applicant was
    sent does not silently change underneath them.
    """

    __tablename__ = "job_application"
    __table_args__ = (
        UniqueConstraint("user_id", "job_posting_id", name="uq_job_application_user_posting"),
        Index("ix_job_application_posting_status", "job_posting_id", "status"),
        Index("ix_job_application_user_applied", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=False
    )
    # RESTRICT at the FK level is enforced in the service (409 with an
    # actionable message); CASCADE here would let an admin delete a posting
    # and take its application history with it.
    job_posting_id: Mapped[int] = mapped_column(
        ForeignKey("job_posting.id", ondelete="RESTRICT"), nullable=False
    )
    method: Mapped[ApplicationMethod] = mapped_column(
        _enum("application_method", ApplicationMethod),
        nullable=False,
        default=ApplicationMethod.INTERNAL,
        server_default=ApplicationMethod.INTERNAL.value,
    )
    status: Mapped[ApplicationStatus] = mapped_column(
        _enum("application_status", ApplicationStatus),
        nullable=False,
        default=ApplicationStatus.APPLIED,
        server_default=ApplicationStatus.APPLIED.value,
    )
    cover_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    external_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    user: Mapped[User] = relationship(back_populates="job_applications")
    job_posting: Mapped[JobPosting] = relationship(back_populates="applications")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<JobApplication id={self.id} user={self.user_id} "
            f"posting={self.job_posting_id} status={self.status}>"
        )


class JobPostingReport(Base, TimestampMixin):
    """A candidate's report about a posting, reviewed by an administrator.

    One report per (reporter, posting): duplicate reports return the existing
    row rather than inflating the moderation queue. ``reporter_id`` is SET NULL
    on account deletion so the safety record outlives the account. No score is
    stored or inferred here — a human reviews the report and records a
    disposition.
    """

    __tablename__ = "job_posting_report"
    __table_args__ = (
        UniqueConstraint(
            "reporter_id",
            "job_posting_id",
            name="uq_job_posting_report_reporter_posting",
        ),
        CheckConstraint(
            "details IS NULL OR length(trim(details)) > 0",
            name="details_not_blank_if_present",
        ),
        Index("ix_job_posting_report_posting_status", "job_posting_id", "status"),
        Index("ix_job_posting_report_status_created", "status", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_posting_id: Mapped[int] = mapped_column(
        ForeignKey("job_posting.id", ondelete="CASCADE"), nullable=False
    )
    reporter_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    reason: Mapped[ReportReason] = mapped_column(
        _enum("report_reason", ReportReason), nullable=False
    )
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[ReportStatus] = mapped_column(
        _enum("report_status", ReportStatus),
        nullable=False,
        default=ReportStatus.OPEN,
        server_default=ReportStatus.OPEN.value,
    )
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    job_posting: Mapped[JobPosting] = relationship(back_populates="reports")
    reporter: Mapped[User | None] = relationship(foreign_keys=[reporter_id])
    reviewed_by: Mapped[User | None] = relationship(foreign_keys=[reviewed_by_id])

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<JobPostingReport id={self.id} posting={self.job_posting_id} "
            f"reason={self.reason} status={self.status}>"
        )


class JobView(Base):
    """A signed-in user's view of a posting, counted.

    Anonymous browsing is deliberately not recorded row-by-row: it would be
    unbounded, unattributable, and useless for the "recently viewed by you"
    list, which is the only feature that needs this table.
    """

    __tablename__ = "job_view"
    __table_args__ = (Index("ix_job_view_user_last", "user_id", "last_viewed_at"),)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), primary_key=True
    )
    job_posting_id: Mapped[int] = mapped_column(
        ForeignKey("job_posting.id", ondelete="CASCADE"), primary_key=True
    )
    view_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=1, server_default="1"
    )
    first_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_viewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="job_views")
    job_posting: Mapped[JobPosting] = relationship(back_populates="views")
