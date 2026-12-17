"""Tracker, saved-search and resume-pack schemas.

The URL rule is the posting schema's, imported rather than restated: a
tracker URL is a place a browser will be sent, so it must be an absolute
http(s) URL with a host and no embedded credentials.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.models.job_posting import EmploymentType, WorkplaceType
from app.models.tracker import TrackerStage
from app.schemas.job_posting import JobPostingSummary, validate_http_url


class TrackerEntryCreate(BaseModel):
    """Add a job to the personal pipeline.

    Either ``job_posting_id`` (a board posting — title/company/location/url
    are copied from it) or an explicit title + company for a job found
    anywhere else. Both together are allowed; explicit values win.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    job_posting_id: Annotated[int | None, Field(gt=0)] = None
    title: Annotated[str | None, Field(max_length=160)] = None
    company_name: Annotated[str | None, Field(max_length=160)] = None
    location: Annotated[str | None, Field(max_length=160)] = None
    url: Annotated[str | None, Field(max_length=1000)] = None
    stage: TrackerStage = TrackerStage.BOOKMARKED
    notes: Annotated[str, Field(max_length=4000)] = ""
    contact_name: Annotated[str | None, Field(max_length=120)] = None
    contact_email: Annotated[str | None, Field(max_length=320)] = None
    follow_up_date: date | None = None
    applied_at: date | None = None

    @field_validator("url")
    @classmethod
    def _http_url(cls, value: str | None, info: ValidationInfo) -> str | None:
        return validate_http_url(value, field=info.field_name or "url")

    @field_validator("title", "company_name")
    @classmethod
    def _not_blank_when_present(cls, value: str | None) -> str | None:
        if value is not None and not value.strip():
            raise ValueError("Must not be blank when given.")
        return value


class TrackerEntryUpdate(BaseModel):
    """Partial update. Absent fields are left untouched; an explicit null
    clears ``follow_up_date`` / contact fields / dates."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: Annotated[str | None, Field(max_length=160)] = None
    company_name: Annotated[str | None, Field(max_length=160)] = None
    location: Annotated[str | None, Field(max_length=160)] = None
    url: Annotated[str | None, Field(max_length=1000)] = None
    stage: TrackerStage | None = None
    notes: Annotated[str | None, Field(max_length=4000)] = None
    contact_name: Annotated[str | None, Field(max_length=120)] = None
    contact_email: Annotated[str | None, Field(max_length=320)] = None
    follow_up_date: date | None = None
    applied_at: date | None = None

    @field_validator("url")
    @classmethod
    def _http_url(cls, value: str | None, info: ValidationInfo) -> str | None:
        return validate_http_url(value, field=info.field_name or "url")


class TrackerEntryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_posting_id: int | None = None
    title: str
    company_name: str
    location: str | None = None
    url: str | None = None
    stage: TrackerStage
    notes: str = ""
    contact_name: str | None = None
    contact_email: str | None = None
    follow_up_date: date | None = None
    applied_at: date | None = None
    #: True once a tailored resume pack has been generated and stored.
    has_tailored_resume: bool = False
    #: True once a cover letter draft or edit has been stored.
    has_cover_letter: bool = False
    created_at: datetime | None = None
    updated_at: datetime | None = None


class SavedSearchCreate(BaseModel):
    """A named filter set to watch. Empty fields mean "anything"."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=120)]
    q: Annotated[str, Field(max_length=200)] = ""
    category: Annotated[str, Field(max_length=80)] = ""
    location: Annotated[str, Field(max_length=160)] = ""
    employment_type: EmploymentType | None = None
    workplace_type: WorkplaceType | None = None
    seniority: Annotated[str | None, Field(max_length=40)] = None
    job_role_id: Annotated[int | None, Field(gt=0)] = None
    min_salary: Annotated[Decimal | None, Field(ge=0)] = None
    featured_only: bool = False
    email_alerts: bool = True


class SavedSearchRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    q: str = ""
    category: str = ""
    location: str = ""
    employment_type: EmploymentType | None = None
    workplace_type: WorkplaceType | None = None
    seniority: str | None = None
    job_role_id: int | None = None
    job_role_title: str | None = None
    min_salary: Decimal | None = None
    featured_only: bool = False
    email_alerts: bool = True
    last_notified_at: datetime | None = None
    created_at: datetime | None = None


class SavedSearchWithMatches(SavedSearchRead):
    """One saved search plus the live postings it currently matches."""

    matching_count: int = 0
    matches: list[JobPostingSummary] = Field(default_factory=list)


class ResumePackRead(BaseModel):
    """A tailored resume generated from the user's own confirmed record.

    ``missing_skills`` are the linked role's requirements the user does not
    yet hold. They are reported to the user here and deliberately *not*
    written into the resume — the pack contains only what the profile
    actually states.
    """

    filename: str
    markdown: str
    tracker_entry_id: int | None = None
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)


class CoverLetterRead(BaseModel):
    """A stored cover letter draft or the candidate's edited version."""

    filename: str
    markdown: str
    tracker_entry_id: int | None = None


class CoverLetterUpdate(BaseModel):
    """Save the candidate's edited cover letter on a tracker entry."""

    markdown: Annotated[str, Field(min_length=1, max_length=20000)]

    @field_validator("markdown")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Cover letter must not be blank.")
        return value


class StageCount(BaseModel):
    stage: TrackerStage
    count: int


class RateMetric(BaseModel):
    """A rate that always exposes its numerator and denominator."""

    key: str
    label: str
    numerator: int
    denominator: int
    rate_pct: float | None = None
    definition: str


class TrackerFollowUp(BaseModel):
    id: int
    title: str
    company_name: str
    stage: TrackerStage
    follow_up_date: date
    days_overdue: int


class TrackerStaleEntry(BaseModel):
    id: int
    title: str
    company_name: str
    stage: TrackerStage
    applied_at: date | None = None
    updated_at: datetime | None = None
    days_stale: int


class TrackerAnalytics(BaseModel):
    """Computed from the candidate's tracker rows only — no inferred scores."""

    total_entries: int
    active_entries: int
    stages: list[StageCount] = Field(default_factory=list)
    rates: list[RateMetric] = Field(default_factory=list)
    overdue_follow_ups: list[TrackerFollowUp] = Field(default_factory=list)
    stale_applications: list[TrackerStaleEntry] = Field(default_factory=list)
    stale_threshold_days: int = 14
