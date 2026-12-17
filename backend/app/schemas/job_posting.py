"""Job-posting schemas: board reads, admin writes, applications.

Two URL rules live here rather than in the database, because they are about
*shape*, not integrity:

* an external application URL must be an absolute ``http(s)`` URL with a
  host — ``javascript:``, ``data:``, protocol-relative and bare-path values
  are refused, so an administrator cannot accidentally (or maliciously)
  turn "Apply Now" into a script sink; and
* the same rule applies to the company logo/website fields, which the
  frontend renders as an ``<img src>`` / link target.

Salary ordering (``min <= max``) is enforced both here, for a field-level
error the form can bind to, and by a ``CHECK`` constraint in the database.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from app.models.job_posting import (
    ApplicationMethod,
    ApplicationStatus,
    EmploymentType,
    PostingStatus,
    ReportReason,
    ReportStatus,
    SalaryPeriod,
    WorkplaceType,
)

MAX_SKILLS_DISPLAY = 40


def validate_http_url(value: str | None, *, field: str) -> str | None:
    """Refuse anything that is not an absolute http(s) URL with a host."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(
            f"{field} must be a full http:// or https:// URL "
            "(including the host), not a path or a relative link."
        )
    if "@" in parsed.netloc:
        # userinfo in a public redirect target is a phishing smell; reject.
        raise ValueError(f"{field} must not embed credentials in the URL.")
    return cleaned


class JobPostingBase(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    title: Annotated[str, Field(min_length=1, max_length=160)]
    company_name: Annotated[str, Field(min_length=1, max_length=160)]
    company_logo_url: Annotated[str | None, Field(max_length=500)] = None
    company_website: Annotated[str | None, Field(max_length=500)] = None
    job_role_id: Annotated[int | None, Field(gt=0)] = None
    category: Annotated[str, Field(max_length=80)] = ""
    location: Annotated[str, Field(min_length=1, max_length=160)]
    workplace_type: WorkplaceType = WorkplaceType.ON_SITE
    employment_type: EmploymentType = EmploymentType.FULL_TIME
    seniority: Annotated[str | None, Field(max_length=40)] = None
    description: Annotated[str, Field(min_length=1, max_length=12000)]
    responsibilities: Annotated[list[str], Field(max_length=30)] = Field(
        default_factory=list
    )
    requirements: Annotated[list[str], Field(max_length=30)] = Field(
        default_factory=list
    )
    skills: Annotated[list[str], Field(max_length=MAX_SKILLS_DISPLAY)] = Field(
        default_factory=list
    )
    salary_min: Annotated[Decimal | None, Field(ge=0)] = None
    salary_max: Annotated[Decimal | None, Field(ge=0)] = None
    salary_currency: Annotated[str, Field(min_length=3, max_length=3)] = "BDT"
    salary_period: SalaryPeriod = SalaryPeriod.MONTHLY
    external_apply_url: Annotated[str | None, Field(max_length=1000)] = None
    application_deadline: date | None = None
    is_featured: bool = False

    @field_validator("external_apply_url", "company_logo_url", "company_website")
    @classmethod
    def _http_urls(cls, value: str | None, info: ValidationInfo) -> str | None:
        return validate_http_url(value, field=info.field_name or "URL")

    @field_validator("salary_currency")
    @classmethod
    def _currency_code(cls, value: str) -> str:
        return value.strip().upper()

    @field_validator("skills", "requirements", "responsibilities")
    @classmethod
    def _clean_string_lists(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        for entry in value:
            item = entry.strip()
            if item and item not in cleaned:
                cleaned.append(item[:200])
        return cleaned

    @model_validator(mode="after")
    def _salary_ordered(self) -> JobPostingBase:
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_min > self.salary_max
        ):
            raise ValueError("salary_min must not exceed salary_max.")
        return self


class JobPostingCreate(JobPostingBase):
    """Admin create. A posting is born a **draft**; publishing is explicit."""


class JobPostingUpdate(BaseModel):
    """Partial admin update. Absent fields are left untouched."""

    model_config = ConfigDict(str_strip_whitespace=True)

    title: Annotated[str | None, Field(min_length=1, max_length=160)] = None
    company_name: Annotated[str | None, Field(min_length=1, max_length=160)] = None
    company_logo_url: Annotated[str | None, Field(max_length=500)] = None
    company_website: Annotated[str | None, Field(max_length=500)] = None
    job_role_id: Annotated[int | None, Field(gt=0)] = None
    category: Annotated[str | None, Field(max_length=80)] = None
    location: Annotated[str | None, Field(min_length=1, max_length=160)] = None
    workplace_type: WorkplaceType | None = None
    employment_type: EmploymentType | None = None
    seniority: Annotated[str | None, Field(max_length=40)] = None
    description: Annotated[str | None, Field(min_length=1, max_length=12000)] = None
    responsibilities: Annotated[list[str], Field(max_length=30)] | None = None
    requirements: Annotated[list[str], Field(max_length=30)] | None = None
    skills: Annotated[list[str], Field(max_length=MAX_SKILLS_DISPLAY)] | None = None
    salary_min: Annotated[Decimal | None, Field(ge=0)] = None
    salary_max: Annotated[Decimal | None, Field(ge=0)] = None
    salary_currency: Annotated[str | None, Field(min_length=3, max_length=3)] = None
    salary_period: SalaryPeriod | None = None
    external_apply_url: Annotated[str | None, Field(max_length=1000)] = None
    application_deadline: date | None = None
    is_featured: bool | None = None

    @field_validator("external_apply_url", "company_logo_url", "company_website")
    @classmethod
    def _http_urls(cls, value: str | None, info: ValidationInfo) -> str | None:
        return validate_http_url(value, field=info.field_name or "URL")

    @field_validator("salary_currency")
    @classmethod
    def _currency_code(cls, value: str | None) -> str | None:
        return value.strip().upper() if value else value

    @field_validator("skills", "requirements", "responsibilities")
    @classmethod
    def _clean_string_lists(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned: list[str] = []
        for entry in value:
            item = entry.strip()
            if item and item not in cleaned:
                cleaned.append(item[:200])
        return cleaned

    @model_validator(mode="after")
    def _salary_not_emptied_below_zero(self) -> JobPostingUpdate:
        fields = self.model_fields_set
        if "description" in fields and self.description is not None and not self.description.strip():
            raise ValueError("description must not be blank.")
        return self


class StatusChangeRequest(BaseModel):
    """Body for admin application-status updates."""

    status: ApplicationStatus


class ApplicationCreate(BaseModel):
    """A candidate's application.

    ``method`` defaults from the posting (external when the employer
    provides a URL, internal otherwise) but a candidate may choose the
    internal route even for an external posting — CareerLens then records
    the application here *and* hands back the employer's URL.
    """

    model_config = ConfigDict(str_strip_whitespace=True)

    method: ApplicationMethod | None = None
    cover_message: Annotated[str | None, Field(max_length=2000)] = None


class MatchInfo(BaseModel):
    """Explainable match for one signed-in user against one posting."""

    #: 0..100, the engine's compatibility percentage for the linked role,
    #: or the weighted skill coverage when no recommendation run exists yet.
    score_pct: float = Field(ge=0, le=100)
    #: Where the number came from — stated so the UI never overclaims.
    source: str  # "recommendation_run" | "skill_coverage"
    matched_skills: list[str] = Field(default_factory=list)
    missing_skills: list[str] = Field(default_factory=list)


class TrustCheck(BaseModel):
    """One transparent, deterministic check on a posting's own data.

    There is deliberately no aggregate "trust score": a single opaque number
    would hide which facts were checked. The UI shows each check and detail.
    """

    key: str
    label: str
    status: Literal["pass", "warn", "unknown"]
    detail: str


class PostingTrust(BaseModel):
    """The complete set of posting checks, with counts and a plain summary."""

    checks: list[TrustCheck] = Field(default_factory=list)
    passed: int = 0
    warnings: int = 0
    unknown: int = 0
    summary: str = ""


class PostingReportCreate(BaseModel):
    """A candidate's report about a posting."""

    model_config = ConfigDict(str_strip_whitespace=True)

    reason: ReportReason
    details: Annotated[str | None, Field(max_length=2000)] = None

    @field_validator("details")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class PostingReportRead(BaseModel):
    id: int
    job_posting_id: int
    posting_title: str = ""
    company_name: str = ""
    posting_slug: str = ""
    reporter_id: int | None = None
    reporter_name: str = ""
    reporter_email: str = ""
    reason: ReportReason
    details: str | None = None
    status: ReportStatus
    resolution_note: str | None = None
    reviewed_by_id: int | None = None
    reviewed_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PostingReportUpdate(BaseModel):
    """Admin disposition of one report."""

    model_config = ConfigDict(str_strip_whitespace=True)

    status: ReportStatus
    resolution_note: Annotated[str | None, Field(max_length=2000)] = None

    @field_validator("resolution_note")
    @classmethod
    def _blank_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class JobPostingSummary(BaseModel):
    """Board/card shape. Carries the per-user flags when signed in."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    slug: str
    company_name: str
    company_logo_url: str | None = None
    category: str = ""
    location: str
    workplace_type: WorkplaceType
    employment_type: EmploymentType
    seniority: str | None = None
    salary_min: Decimal | None = None
    salary_max: Decimal | None = None
    salary_currency: str = "BDT"
    salary_period: SalaryPeriod = SalaryPeriod.MONTHLY
    application_deadline: date | None = None
    status: PostingStatus
    is_featured: bool = False
    is_expired: bool = False
    has_external_apply: bool = False
    job_role_id: int | None = None
    job_role_title: str | None = None
    published_at: datetime | None = None
    created_at: datetime | None = None
    match: MatchInfo | None = None
    is_saved: bool = False
    has_applied: bool = False


class JobPostingRead(JobPostingSummary):
    """Full detail shape — the posting page, and the admin editor."""

    company_website: str | None = None
    description: str = ""
    responsibilities: list[str] = Field(default_factory=list)
    requirements: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    external_apply_url: str | None = None
    updated_at: datetime | None = None
    trust: PostingTrust | None = None


class JobPostingAdminSummary(JobPostingSummary):
    """Admin list shape — adds the engagement numbers a board owner needs."""

    views_count: int = 0
    saves_count: int = 0
    applications_count: int = 0
    updated_at: datetime | None = None
    employer_id: int | None = None
    employer_email: str | None = None


class JobApplicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_posting_id: int
    posting_title: str = ""
    company_name: str = ""
    posting_slug: str = ""
    applicant_name: str = ""
    applicant_email: str = ""
    method: ApplicationMethod
    status: ApplicationStatus
    cover_message: str | None = None
    external_url: str | None = None
    application_deadline: date | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class ApplyResponse(BaseModel):
    """Return of a successful application.

    ``external_url`` is where the candidate's browser should go next when
    the method is external; the UI shows a "you are leaving CareerLens"
    confirmation before opening it.
    """

    application: JobApplicationRead
    external_url: str | None = None
    method: ApplicationMethod


class SaveToggleResponse(BaseModel):
    job_posting_id: int
    is_saved: bool


class FacetCount(BaseModel):
    value: str
    count: int


class PostingFacets(BaseModel):
    categories: list[FacetCount] = Field(default_factory=list)
    locations: list[FacetCount] = Field(default_factory=list)
    employment_types: list[FacetCount] = Field(default_factory=list)
    workplace_types: list[FacetCount] = Field(default_factory=list)
    companies: list[FacetCount] = Field(default_factory=list)


class PostingStatusRequest(BaseModel):
    """Explicit lifecycle transitions are dedicated endpoints; this shape
    exists so an admin client cannot invent a status string."""

    status: PostingStatus
