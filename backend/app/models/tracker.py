"""``JobTrackerEntry`` and ``SavedSearch`` — the seeker's own pipeline.

``JobApplication`` records an application made *through CareerLens* (internal,
or an external one CareerLens handed off). It is an auditable event owned
jointly with the employer. It is not a personal tracker: a candidate who
applied on bdjobs, a company site or LinkedIn has nowhere to keep the contact,
the follow-up date or the stage.

``JobTrackerEntry`` is that personal record. It may link to a board posting
(``job_posting_id``, ``ON DELETE SET NULL`` — deleting the vacancy must not
delete the seeker's pipeline) or stand alone for a job found anywhere else.
``tailored_resume`` holds the markdown resume pack generated for this
application, so the exact document that was sent can be re-downloaded.

``SavedSearch`` is the filter set behind a job alert. ``last_notified_at`` is
what keeps a publish-triggered alert from re-mailing the same posting: a
search only notifies about postings published after it was last checked.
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
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.models.job_posting import EmploymentType, WorkplaceType

if TYPE_CHECKING:  # pragma: no cover
    from app.models.job import JobRole
    from app.models.job_posting import JobPosting
    from app.models.user import User


def _existing_enum(name: str, enum_cls: type[StrEnum]) -> SAEnum:
    """An enum type an earlier migration already created (0015)."""
    return SAEnum(
        enum_cls,
        name=name,
        create_type=False,
        values_callable=lambda e: [m.value for m in e],
    )


class TrackerStage(StrEnum):
    """Where one tracked job sits in the seeker's own pipeline."""

    BOOKMARKED = "bookmarked"
    APPLYING = "applying"
    APPLIED = "applied"
    INTERVIEWING = "interviewing"
    OFFER = "offer"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    WITHDRAWN = "withdrawn"


class JobTrackerEntry(Base, TimestampMixin):
    __tablename__ = "job_tracker_entry"
    __table_args__ = (
        CheckConstraint("length(trim(title)) > 0", name="title_not_blank"),
        CheckConstraint("length(trim(company_name)) > 0", name="company_name_not_blank"),
        Index("ix_job_tracker_entry_user_stage", "user_id", "stage"),
        Index("ix_job_tracker_entry_user_follow_up", "user_id", "follow_up_date"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    # SET NULL: the seeker's pipeline outlives the vacancy listing.
    job_posting_id: Mapped[int | None] = mapped_column(
        ForeignKey("job_posting.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    company_name: Mapped[str] = mapped_column(String(160), nullable=False)
    location: Mapped[str | None] = mapped_column(String(160), nullable=True)
    url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    stage: Mapped[TrackerStage] = mapped_column(
        SAEnum(
            TrackerStage,
            name="tracker_stage",
            values_callable=lambda e: [m.value for m in e],
        ),
        nullable=False,
        default=TrackerStage.BOOKMARKED,
        server_default=TrackerStage.BOOKMARKED.value,
    )
    notes: Mapped[str] = mapped_column(Text, nullable=False, default="", server_default="")
    contact_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    follow_up_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    applied_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    # The tailored resume pack generated for this application, as markdown.
    # Stored so the version that was sent stays retrievable even after the
    # profile changes underneath it.
    tailored_resume: Mapped[str | None] = mapped_column(Text, nullable=True)
    # A truth-bounded cover letter draft (or the candidate's edited version),
    # stored alongside the resume pack so the sent version stays retrievable.
    cover_letter: Mapped[str | None] = mapped_column(Text, nullable=True)

    user: Mapped[User] = relationship(back_populates="tracker_entries")
    job_posting: Mapped[JobPosting | None] = relationship(lazy="joined")

    def __repr__(self) -> str:  # pragma: no cover
        return (
            f"<JobTrackerEntry id={self.id} user={self.user_id} "
            f"title={self.title!r} stage={self.stage}>"
        )


class SavedSearch(Base, TimestampMixin):
    __tablename__ = "saved_search"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
        CheckConstraint("min_salary IS NULL OR min_salary >= 0", name="min_salary_non_negative"),
        Index("ix_saved_search_user", "user_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    q: Mapped[str] = mapped_column(String(200), nullable=False, default="", server_default="")
    category: Mapped[str] = mapped_column(String(80), nullable=False, default="", server_default="")
    location: Mapped[str] = mapped_column(
        String(160), nullable=False, default="", server_default=""
    )
    employment_type: Mapped[EmploymentType | None] = mapped_column(
        _existing_enum("employment_type", EmploymentType), nullable=True
    )
    workplace_type: Mapped[WorkplaceType | None] = mapped_column(
        _existing_enum("workplace_type", WorkplaceType), nullable=True
    )
    seniority: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # SET NULL, as on the posting: retiring an archetype unlinks the search,
    # it does not delete a user's alert.
    job_role_id: Mapped[int | None] = mapped_column(
        ForeignKey("job_role.id", ondelete="SET NULL"), nullable=True
    )
    min_salary: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    featured_only: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    email_alerts: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    last_notified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    user: Mapped[User] = relationship(back_populates="saved_searches")
    job_role: Mapped[JobRole | None] = relationship(lazy="joined")

    def __repr__(self) -> str:  # pragma: no cover
        return f"<SavedSearch id={self.id} user={self.user_id} name={self.name!r}>"
