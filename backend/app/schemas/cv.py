"""CV upload, extraction result, and dashboard schemas."""

from __future__ import annotations

from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator

from app.schemas.skill import DetectedSkillConfirmItem

MAX_FILENAME = 255


class DetectedSkill(BaseModel):
    """A skill found in an uploaded document, staged for confirmation.

    Nothing here has reached ``user_skill`` yet. That is the point: the engine
    reads ``user_skill`` only, so an unconfirmed extraction cannot influence a
    recommendation in either direction.
    """

    skill_id: int
    canonical_name: str
    slug: str
    category: str
    surface_form: str = Field(..., description="The literal text found in the document.")
    occurrence_count: int
    match_start: int | None = None
    match_end: int | None = None
    accepted: bool = False
    already_confirmed: bool = Field(default=False, description="The user already holds this skill.")
    section: str | None = Field(
        default=None,
        description="The section of the CV the match was found in.",
    )
    is_declared: bool = Field(
        default=False,
        description=(
            "True when the match was found in a section where the person declares "
            "their skills, as opposed to one where it is merely mentioned."
        ),
    )


class AchievementRead(BaseModel):
    """A quantified claim the document makes.

    The extractor reads a number and a subject out of a sentence; it does not
    judge whether the claim was impressive, and it does not feed the score.
    The user sees it on the confirmation screen and decides.
    """

    text: str = Field(..., description="The sentence the claim was read from.")
    metric: str = Field(..., description="The quantity as it was written.")
    value: float | None = Field(default=None, description="The numeric part of the quantity.")
    unit: str = Field(..., description="What the quantity measures.")
    direction: str = Field(..., description="Whether the number went up, down, or neither.")
    attribution: str = Field(
        ...,
        description=(
            "Whether the sentence reads as the candidate's own work ('individual'), "
            "the team's ('team'), or does not say ('unattributed')."
        ),
    )


class ProfileProposalRead(BaseModel):
    """The narrative profile fields read out of the document.

    A proposal for the profile scalars (headline, bio, location, links …).
    Blank profile fields are filled from it automatically on upload; the
    ``POST /api/cv/{id}/apply`` endpoint can also overwrite with it.
    ``name`` is informational only — extraction never rewrites the account
    identity chosen at registration.
    """

    name: str | None = None
    headline: str | None = None
    bio: str | None = None
    location: str | None = None
    seniority: str | None = None
    education_level: str | None = None
    years_experience: int | None = None
    links: dict[str, str] = Field(default_factory=dict)


class EducationProposalRead(BaseModel):
    institution: str
    degree: str
    field_of_study: str | None = None
    start_year: int | None = None
    end_year: int | None = None
    grade: str | None = None


class CertificationProposalRead(BaseModel):
    name: str
    issuer: str = "Not specified"
    issued_on: date | None = None
    credential_url: str | None = None


class ProjectProposalRead(BaseModel):
    title: str
    description: str
    tech_stack: list[str] = Field(default_factory=list)
    repo_url: str | None = None
    start_date: date | None = None
    end_date: date | None = None


class AtsCheckRead(BaseModel):
    """One rule-based readability check on the extracted CV text."""

    key: str
    label: str
    category: str
    status: str  # "pass" | "warn" | "fail"
    detail: str


class AtsCategoryRead(BaseModel):
    """Per-category score: pass = 1, warn = 0.25, fail = 0, averaged."""

    name: str
    score_pct: int = Field(..., ge=0, le=100)


class AtsReportRead(BaseModel):
    """How an ATS is likely to read this document.

    A deterministic report over the extracted text — contact details,
    recognised sections, quantified results, filler phrases, length and
    file type — in the Jobscan shape (categories with a score each) but
    with every check's evidence shown. It is a readability report, not a
    prediction of any employer's system.
    """

    score_pct: int = Field(..., ge=0, le=100)
    band: str
    word_count: int
    quantified_results: int
    categories: list[AtsCategoryRead] = Field(default_factory=list)
    checks: list[AtsCheckRead] = Field(default_factory=list)


class ResumeUploadRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_filename: str
    content_type: str
    size_bytes: int
    status: str
    error_message: str | None = None
    created_at: datetime | None = None
    text_length: int | None = None
    detected_skills: list[DetectedSkill] = Field(default_factory=list)
    achievements: list[AchievementRead] = Field(default_factory=list)
    # Everything else the document stated, re-derived from the stored text.
    # Populated on the detail view; the list view stays light.
    profile_proposal: ProfileProposalRead | None = None
    profile_autofilled: list[str] = Field(default_factory=list)
    education_proposals: list[EducationProposalRead] = Field(default_factory=list)
    certification_proposals: list[CertificationProposalRead] = Field(default_factory=list)
    project_proposals: list[ProjectProposalRead] = Field(default_factory=list)
    work_history: list[WorkHistoryRead] = Field(default_factory=list)
    # Populated on the detail view, re-derived from the stored text.
    ats_report: AtsReportRead | None = None


class WorkHistoryRead(BaseModel):
    """One proposed job, read out of a CV.

    A proposal until the user confirms it. ``confirmed`` is false for every row
    the pipeline stages.
    """

    id: int
    employer: str
    title: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    source: str
    confirmed: bool
    raw_text: str | None = None


class UploadResponse(BaseModel):
    """``POST /api/cv/upload`` — extraction happened on upload."""

    resume_upload_id: int
    status: str
    filename: str
    size_bytes: int
    text_length: int
    page_count: int | None = None
    detected_skills: list[DetectedSkill]
    already_confirmed: list[str] = Field(default_factory=list)
    # The jobs the experience section proposed. Proposals, not facts.
    work_history: list[WorkHistoryRead] = Field(default_factory=list)
    # The quantified claims the document makes. Proposals, not facts.
    achievements: list[AchievementRead] = Field(default_factory=list)
    # Everything else the document stated about the candidate's profile,
    # education, certifications and projects. Blank profile fields have
    # already been filled from ``profile_proposal`` (see
    # ``profile_autofilled``); the rest is applied in one call to
    # ``POST /api/cv/{id}/apply``.
    profile_proposal: ProfileProposalRead | None = None
    profile_autofilled: list[str] = Field(default_factory=list)
    education_proposals: list[EducationProposalRead] = Field(default_factory=list)
    certification_proposals: list[CertificationProposalRead] = Field(default_factory=list)
    project_proposals: list[ProjectProposalRead] = Field(default_factory=list)
    ats_report: AtsReportRead | None = None
    message: str


class CvApplyRequest(BaseModel):
    """``POST /api/cv/{upload_id}/apply`` — import the CV into the profile.

    One call applies every section the user accepted on the confirmation
    screen: profile fields, education, certifications, projects, the staged
    work-history rows and the detected skills. Omitting a list applies every
    proposal in that section; sending an empty list applies none. Skills are
    itemised exactly as in ``POST /api/skills/confirm`` so the existing
    confirmation panel and this endpoint share one vocabulary.
    """

    profile_mode: str = Field(
        default="fill_empty",
        pattern="^(fill_empty|overwrite|skip)$",
        description="fill_empty: only blank fields · overwrite: replace with the CV's · skip: leave the profile alone",
    )
    education_indexes: list[int] | None = None
    certification_indexes: list[int] | None = None
    project_indexes: list[int] | None = None
    work_history_ids: list[int] | None = None
    skills: list[DetectedSkillConfirmItem] = Field(default_factory=list, max_length=200)


class CvApplyResult(BaseModel):
    """What the import changed — per section, so the UI can say exactly that."""

    profile_fields_applied: list[str] = Field(default_factory=list)
    education_added: int = 0
    education_skipped: int = 0
    certifications_added: int = 0
    certifications_skipped: int = 0
    projects_added: int = 0
    projects_skipped: int = 0
    work_history_confirmed: int = 0
    work_history_skipped: int = 0
    skills_added: int = 0
    skills_updated: int = 0
    skills_skipped: int = 0
    skills_declined: int = 0
    skills_rejected: list[int] = Field(default_factory=list)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def total_applied(self) -> int:
        return (
            len(self.profile_fields_applied)
            + self.education_added
            + self.certifications_added
            + self.projects_added
            + self.work_history_confirmed
            + self.skills_added
            + self.skills_updated
        )


class ExtractedTextResponse(BaseModel):
    text: str
    text_length: int
    page_count: int | None = None


class FeedbackCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    category: Annotated[str, Field(max_length=60)] = "general"
    message: Annotated[str, Field(min_length=5, max_length=4000)]
    rating: Annotated[int | None, Field(ge=1, le=5)] = None

    @field_validator("category")
    @classmethod
    def _category_allowed(cls, value: str) -> str:
        allowed = {"general", "bug", "feature", "ui", "data", "other"}
        if value not in allowed:
            raise ValueError(f"Category must be one of: {', '.join(sorted(allowed))}")
        return value


class FeedbackRead(BaseModel):
    """A stored feedback entry.

    Not one of the proposal's nine modules; retained because the UI for it already
    existed in the predecessor app. ``user_id`` is not exposed in the read model,
    since an admin listing has no need for it.
    """

    model_config = ConfigDict(from_attributes=True)

    id: int
    category: str
    message: str
    rating: int | None = None
    created_at: datetime | None = None


class OnboardingStep(BaseModel):
    key: str
    label: str
    completed: bool
    href: str
    hint: str


class ProfileCompleteness(BaseModel):
    """A 0-100 score derived from real field presence — not an invented constant."""

    score: int = Field(..., ge=0, le=100)
    completed_fields: int
    total_fields: int
    steps: list[OnboardingStep]
    next_action: OnboardingStep | None = None
