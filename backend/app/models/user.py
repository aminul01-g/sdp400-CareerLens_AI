"""``User`` — the authentication identity and the authorization role."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Index,
    Integer,
    String,
    func,
)
from sqlalchemy import (
    Enum as SAEnum,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:  # pragma: no cover
    from app.models.education import Certification, EducationRecord
    from app.models.interview import InterviewSession
    from app.models.job_posting import JobApplication, JobView, SavedJob
    from app.models.llm_provider import LlmProviderConfig
    from app.models.profile import Profile
    from app.models.project import Project
    from app.models.recommendation import RecommendationRun
    from app.models.resume import ResumeUpload
    from app.models.roadmap import LearningRoadmap
    from app.models.tracker import JobTrackerEntry, SavedSearch
    from app.models.user_skill import UserSkill


class UserRole(StrEnum):
    """Account roles.

    ``user`` is the job seeker, ``admin`` the board operator, and ``employer``
    an organisation that submits postings for review and manages applications
    to its own posts. An employer is never an admin: self-service registration
    can only choose between ``user`` and ``employer``.

    ``GUEST`` is the shared demo account: it can read everything a signed-in
    user can read, and every write is refused (see the guest guard in
    ``app/main.py`` and ``POST /api/auth/guest``). A guest account has no
    usable password and can never sign in through ``/api/auth/login``.
    """

    USER = "user"
    ADMIN = "admin"
    EMPLOYER = "employer"
    GUEST = "guest"


class User(Base, TimestampMixin):
    __tablename__ = "user"
    __table_args__ = (
        CheckConstraint("length(trim(name)) > 0", name="name_not_blank"),
        CheckConstraint("length(trim(email)) > 0", name="email_not_blank"),
        Index("ix_user_role", "role"),
        # A functional unique index on lower(email) is what actually closes
        # security finding S9: the legacy app compared raw strings, so
        # "A@B.com" and "a@b.com" became two separate accounts.
        Index("uq_user_email_lower", func.lower("email"), unique=True),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    email: Mapped[str] = mapped_column(String(320), nullable=False, index=False)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[UserRole] = mapped_column(
        SAEnum(UserRole, name="user_role", values_callable=lambda e: [m.value for m in e]),
        nullable=False,
        default=UserRole.USER,
        server_default=UserRole.USER.value,
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # Whether the address has been proven to belong to the person who
    # registered it. The gate on this is off by default — see
    # ``Settings.require_email_verification`` — because a product that locks
    # out a user who has not clicked a link reads as broken.
    is_verified: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )
    email_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # When the password last changed. Kept for the audit trail and for display.
    password_changed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # A counter, bumped whenever the sessions that were outstanding should stop
    # working. It is embedded in every token, and a token whose counter does not
    # match the user's is refused.
    #
    # A timestamp was the obvious alternative and it is subtly wrong: ``iat`` is
    # an integer number of seconds, so a token issued in the same second as a
    # password change cannot be ordered against it. Either the change is missed
    # or a user who resets their password and signs in immediately is locked
    # out. A counter has no such ambiguity.
    token_version: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )

    # Every child cascades. Deleting a user must remove the whole subtree in one
    # statement (verified by tests/test_cascade.py). passive_deletes=True tells
    # the ORM to let the database do it instead of issuing a SELECT-then-DELETE
    # per row.
    profile: Mapped[Profile | None] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True, uselist=False
    )
    skills: Mapped[list[UserSkill]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    projects: Mapped[list[Project]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    education_records: Mapped[list[EducationRecord]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    certifications: Mapped[list[Certification]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    resume_uploads: Mapped[list[ResumeUpload]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    recommendation_runs: Mapped[list[RecommendationRun]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    learning_roadmaps: Mapped[list[LearningRoadmap]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    interview_sessions: Mapped[list[InterviewSession]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    # Saved LLM provider connections, API keys included. Cascading with the
    # account is the point: deleting the account must delete the stored
    # credentials with it, in the same statement.
    llm_provider_configs: Mapped[list[LlmProviderConfig]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    # Job-board engagement. Cascades with the account like everything else:
    # deleting a user must not leave their applications behind as orphans
    # pointing at a posting an administrator can no longer attribute.
    saved_jobs: Mapped[list[SavedJob]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    job_applications: Mapped[list[JobApplication]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    job_views: Mapped[list[JobView]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    tracker_entries: Mapped[list[JobTrackerEntry]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    saved_searches: Mapped[list[SavedSearch]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )

    def __repr__(self) -> str:  # pragma: no cover
        return f"<User id={self.id} email={self.email!r} role={self.role}>"
