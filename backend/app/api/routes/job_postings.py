"""``/api/postings`` — the job board, and ``/api/admin/postings`` — its control plane.

Three routers, one prefix family, mirroring ``jobs.py``:

* **public** — browse/search/detail/facets. Optional auth: signed-in
  visitors get match scores and saved/applied flags on the same payloads.
* **member** — save, apply, withdraw, view-tracking, saved list and the
  caller's own applications. Every write requires a token.
* **admin** — create/edit/publish/close/archive/delete and application
  review, all behind ``require_role("admin")``.

Route ordering matters: literal segments (``/facets``, ``/saved``,
``/applications``) are declared before ``/{posting_id}`` so int parsing
also keeps them unambiguous.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from app.api.deps import (
    CurrentUser,
    CurrentUserOptional,
    DbSession,
    RequireAdmin,
    RequireEmployer,
)
from app.models.job_posting import (
    EmploymentType,
    PostingStatus,
    ReportStatus,
    WorkplaceType,
)
from app.schemas.job_posting import (
    ApplicationCreate,
    ApplyResponse,
    JobApplicationRead,
    JobPostingCreate,
    JobPostingRead,
    JobPostingSummary,
    JobPostingUpdate,
    PostingFacets,
    PostingReportCreate,
    PostingReportRead,
    PostingReportUpdate,
    SaveToggleResponse,
    StatusChangeRequest,
)
from app.schemas.pagination import PageParamsDep, build_page
from app.schemas.tracker import CoverLetterRead, ResumePackRead, TrackerEntryRead
from app.services import cover_letter_service, resume_pack_service, tracker_service
from app.services import job_posting_service as svc


def _cover_letter_download(
    markdown: str, *, user_name: str, company_name: str, format: str
) -> Response:
    from app.core.exceptions import NotFoundError

    if not markdown:
        raise NotFoundError("No cover letter has been generated yet.")
    stem = cover_letter_service.filename_for_name(
        user_name, company_name
    ).removesuffix(".md")
    if format == "docx":
        payload = resume_pack_service.markdown_to_docx(markdown)
        return Response(
            content=payload,
            media_type=(
                "application/vnd.openxmlformats-officedocument"
                ".wordprocessingml.document"
            ),
            headers={"Content-Disposition": f'attachment; filename="{stem}.docx"'},
        )
    return Response(
        content=markdown.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{stem}.md"'},
    )

# ---- Public board ----------------------------------------------------------
public_router = APIRouter(prefix="/postings", tags=["postings"])


@public_router.get("", summary="Browse published job postings")
def list_postings(
    params: PageParamsDep,
    db: DbSession,
    user: CurrentUserOptional,
    q: Annotated[str | None, Query(max_length=200)] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    location: Annotated[str | None, Query(max_length=160)] = None,
    company: Annotated[str | None, Query(max_length=160)] = None,
    employment_type: EmploymentType | None = None,
    workplace_type: WorkplaceType | None = None,
    seniority: Annotated[str | None, Query(max_length=40)] = None,
    job_role_id: Annotated[int | None, Query(gt=0)] = None,
    min_salary: Annotated[Decimal | None, Query(ge=0)] = None,
    featured_only: bool = False,
    posted_within_days: Annotated[int | None, Query(ge=1, le=365)] = None,
    sort: Annotated[str, Query(pattern="^(newest|deadline|salary_high|match)$")] = "newest",
) -> object:
    total, items = svc.list_public(
        db,
        user=user,
        q=q,
        category=category,
        location=location,
        company=company,
        employment_type=employment_type,
        workplace_type=workplace_type,
        seniority=seniority,
        job_role_id=job_role_id,
        min_salary=min_salary,
        featured_only=featured_only,
        posted_within_days=posted_within_days,
        sort=sort,
        limit=params.limit,
        offset=params.offset,
    )
    return build_page(items, total, params)


@public_router.get(
    "/facets", response_model=PostingFacets, summary="Filter facets with live counts"
)
def posting_facets(db: DbSession) -> PostingFacets:
    return svc.facets(db)


@public_router.get(
    "/{posting_id}",
    response_model=JobPostingRead,
    responses={404: {"description": "No such (visible) posting"}},
)
def get_posting(posting_id: int, db: DbSession, user: CurrentUserOptional) -> JobPostingRead:
    return svc.to_read(db, svc.get_public_posting(db, posting_id), user=user)


@public_router.get(
    "/{posting_id}/similar",
    response_model=list[JobPostingSummary],
    summary="Other live openings in the same category/company/role",
)
def similar_postings(
    posting_id: int, db: DbSession, user: CurrentUserOptional
) -> list[JobPostingSummary]:
    posting = svc.get_public_posting(db, posting_id)
    return svc.similar_public(db, posting, user=user)


# ---- Signed-in member actions ----------------------------------------------
member_router = APIRouter(prefix="/postings", tags=["postings/member"])


@member_router.get("/saved", summary="The caller's saved jobs, newest first")
def list_saved(params: PageParamsDep, db: DbSession, user: CurrentUser) -> object:
    total, items = svc.list_saved(db, user, limit=params.limit, offset=params.offset)
    return build_page(items, total, params)


@member_router.get("/recent", summary="Recently viewed live postings")
def recent_views(db: DbSession, user: CurrentUser) -> list[JobPostingSummary]:
    return svc.recent_views(db, user)


@member_router.get("/applications", summary="The caller's applications")
def list_applications(params: PageParamsDep, db: DbSession, user: CurrentUser) -> object:
    total, items = svc.list_applications(db, user, limit=params.limit, offset=params.offset)
    return build_page(items, total, params)


@member_router.post(
    "/applications/{application_id}/withdraw",
    response_model=JobApplicationRead,
    summary="Withdraw one of the caller's applications",
)
def withdraw_application(
    application_id: int, db: DbSession, user: CurrentUser
) -> JobApplicationRead:
    return svc.withdraw_application(db, user, application_id)


@member_router.post(
    "/{posting_id}/view",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Record that the caller viewed this posting",
)
def record_view(posting_id: int, db: DbSession, user: CurrentUser) -> Response:
    svc.record_view(db, user, svc.get_public_posting(db, posting_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@member_router.post(
    "/{posting_id}/save",
    response_model=SaveToggleResponse,
    summary="Toggle a bookmark on this posting",
)
def toggle_save(posting_id: int, db: DbSession, user: CurrentUser) -> SaveToggleResponse:
    posting = svc.get_public_posting(db, posting_id)
    is_saved = svc.toggle_saved(db, user, posting)
    return SaveToggleResponse(job_posting_id=posting.id, is_saved=is_saved)


@member_router.post(
    "/{posting_id}/apply",
    response_model=ApplyResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Apply — externally (returns the employer's URL) or internally",
    responses={
        404: {"description": "No such posting"},
        409: {"description": "Posting closed or deadline passed"},
        422: {"description": "Chosen method unavailable for this posting"},
    },
)
def apply_to_posting(
    posting_id: int, payload: ApplicationCreate, db: DbSession, user: CurrentUser
) -> ApplyResponse:
    posting = svc.get_public_posting(db, posting_id)
    application = svc.apply(db, user, posting, payload)
    return ApplyResponse(
        application=svc.to_application_read(db, application),
        external_url=application.external_url,
        method=application.method,
    )


@member_router.post(
    "/{posting_id}/track",
    response_model=TrackerEntryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Add this posting to my personal job tracker",
    responses={404: {"description": "No such (visible) posting"}},
)
def track_posting(posting_id: int, db: DbSession, user: CurrentUser) -> TrackerEntryRead:
    """Snapshot the posting into the caller's pipeline. Tracking the same
    posting twice returns the existing entry instead of a duplicate."""
    from app.schemas.tracker import TrackerEntryCreate

    posting = svc.get_public_posting(db, posting_id)
    return tracker_service.create_entry(db, user, TrackerEntryCreate(job_posting_id=posting.id))


@member_router.post(
    "/{posting_id}/resume-pack",
    response_model=ResumePackRead,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a tailored resume pack for this posting and store it on my tracker entry",
    responses={404: {"description": "No such (visible) posting"}},
)
def generate_resume_pack(posting_id: int, db: DbSession, user: CurrentUser) -> ResumePackRead:
    """Deterministic: the confirmed profile ordered by this role's weights.

    Nothing is rewritten and nothing is invented — the role's missing
    skills come back in the response and stay out of the document.
    """
    posting = svc.get_public_posting(db, posting_id)
    return resume_pack_service.generate_for_posting(db, user, posting)


@member_router.get(
    "/{posting_id}/resume-pack/download",
    summary="Download the stored tailored resume pack (markdown or DOCX)",
    responses={404: {"description": "No pack generated yet for this posting"}},
)
def download_resume_pack(
    posting_id: int,
    db: DbSession,
    user: CurrentUser,
    format: str = "md",
) -> Response:
    """The exact pack stored at generation time — not a regeneration, so
    what was sent stays what downloads after the profile changes."""
    from app.core.exceptions import NotFoundError

    posting = svc.get_public_posting(db, posting_id)
    markdown = resume_pack_service.stored_pack_markdown(db, user, posting)
    if markdown is None:
        raise NotFoundError("No resume pack has been generated for this posting yet.")
    stem = (
        f"{user.name.strip().replace(' ', '_') or 'resume'}"
        f"-{posting.company_name.strip().replace(' ', '_')}"
    )
    if format == "docx":
        payload = resume_pack_service.markdown_to_docx(markdown)
        return Response(
            content=payload,
            media_type=(
                "application/vnd.openxmlformats-officedocument" ".wordprocessingml.document"
            ),
            headers={"Content-Disposition": f'attachment; filename="{stem}.docx"'},
        )
    return Response(
        content=markdown.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{stem}.md"'},
    )


@member_router.post(
    "/{posting_id}/cover-letter",
    response_model=CoverLetterRead,
    status_code=status.HTTP_201_CREATED,
    summary="Generate a truth-bounded cover letter draft and store it on my tracker",
    responses={404: {"description": "No such (visible) posting"}},
)
def generate_cover_letter(
    posting_id: int, db: DbSession, user: CurrentUser
) -> CoverLetterRead:
    posting = svc.get_public_posting(db, posting_id)
    return cover_letter_service.generate_for_posting(db, user, posting)


@member_router.get(
    "/{posting_id}/cover-letter/download",
    summary="Download the stored cover letter (markdown or DOCX)",
    responses={404: {"description": "No cover letter generated yet for this posting"}},
)
def download_cover_letter(
    posting_id: int, db: DbSession, user: CurrentUser, format: str = "md"
) -> Response:
    posting = svc.get_public_posting(db, posting_id)
    markdown = cover_letter_service.stored_for_posting(db, user, posting)
    from app.core.exceptions import NotFoundError

    if markdown is None:
        raise NotFoundError("No cover letter has been generated for this posting yet.")
    return _cover_letter_download(
        markdown,
        user_name=user.name,
        company_name=posting.company_name,
        format=format,
    )


@member_router.post(
    "/{posting_id}/report",
    response_model=PostingReportRead,
    status_code=status.HTTP_201_CREATED,
    summary="Report a posting for moderation review",
    responses={
        404: {"description": "No such (visible) posting"},
        409: {"description": "You have already reported this posting"},
    },
)
def report_posting(
    posting_id: int,
    payload: PostingReportCreate,
    db: DbSession,
    user: CurrentUser,
) -> PostingReportRead:
    posting = svc.get_public_posting(db, posting_id)
    return svc.create_report(db, user, posting, payload)


# ---- Employer portal --------------------------------------------------------
employer_router = APIRouter(prefix="/employer", tags=["employer"])


@employer_router.get(
    "/postings",
    summary="My organisation's postings, any status, with engagement counts",
)
def list_employer_postings(
    params: PageParamsDep,
    db: DbSession,
    employer: RequireEmployer,
    status_filter: Annotated[PostingStatus | None, Query(alias="status")] = None,
) -> object:
    total, items = svc.list_employer_postings(
        db,
        employer,
        status=status_filter,
        limit=params.limit,
        offset=params.offset,
    )
    return build_page(items, total, params)


@employer_router.post(
    "/postings",
    response_model=JobPostingRead,
    status_code=status.HTTP_201_CREATED,
    summary="Submit a posting for admin review",
    responses={422: {"description": "Validation failed"}},
)
def create_employer_posting(
    payload: JobPostingCreate, db: DbSession, employer: RequireEmployer
) -> JobPostingRead:
    """Employer submissions are born ``pending_review`` and never featured."""
    return svc.create_posting(db, payload, actor=employer, employer=employer)


@employer_router.get(
    "/postings/{posting_id}",
    response_model=JobPostingRead,
    responses={404: {"description": "No such posting, or it belongs to another employer"}},
)
def get_employer_posting(
    posting_id: int, db: DbSession, employer: RequireEmployer
) -> JobPostingRead:
    return svc.to_read(db, svc.get_employer_posting(db, employer, posting_id))


@employer_router.patch(
    "/postings/{posting_id}",
    response_model=JobPostingRead,
    summary="Edit my posting (resubmits it for admin review)",
    responses={404: {"description": "No such posting, or it belongs to another employer"}},
)
def update_employer_posting(
    posting_id: int,
    payload: JobPostingUpdate,
    db: DbSession,
    employer: RequireEmployer,
) -> JobPostingRead:
    return svc.update_posting(
        db, posting_id, payload, actor=employer, employer=employer
    )


@employer_router.post(
    "/postings/{posting_id}/close",
    response_model=JobPostingRead,
    summary="Close my posting",
    responses={404: {"description": "No such posting, or it belongs to another employer"}},
)
def close_employer_posting(
    posting_id: int, db: DbSession, employer: RequireEmployer
) -> JobPostingRead:
    return svc.close_employer_posting(db, employer, posting_id)


@employer_router.delete(
    "/postings/{posting_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete my posting with no applications",
    responses={
        404: {"description": "No such posting, or it belongs to another employer"},
        409: {"description": "Posting has applications; close it instead"},
    },
)
def delete_employer_posting(
    posting_id: int, db: DbSession, employer: RequireEmployer
) -> Response:
    svc.delete_employer_posting(db, employer, posting_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@employer_router.get(
    "/postings/{posting_id}/applications",
    summary="Applications received for one of my postings",
    responses={404: {"description": "No such posting, or it belongs to another employer"}},
)
def list_employer_applications(
    posting_id: int,
    params: PageParamsDep,
    db: DbSession,
    employer: RequireEmployer,
) -> object:
    total, items = svc.list_employer_posting_applications(
        db, employer, posting_id, limit=params.limit, offset=params.offset
    )
    return build_page(items, total, params)


@employer_router.patch(
    "/applications/{application_id}",
    response_model=JobApplicationRead,
    summary="Move an applicant along the hiring pipeline (own postings only)",
    responses={404: {"description": "No such application, or another employer's posting"}},
)
def set_employer_application_status(
    application_id: int,
    payload: StatusChangeRequest,
    db: DbSession,
    employer: RequireEmployer,
) -> JobApplicationRead:
    return svc.set_employer_application_status(
        db, employer, application_id, payload.status
    )


# ---- Admin control plane ----------------------------------------------------
admin_router = APIRouter(prefix="/admin/postings", tags=["admin/postings"])
admin_reports_router = APIRouter(
    prefix="/admin/posting-reports", tags=["admin/postings"]
)


@admin_router.get("", summary="Every posting, any status, with engagement counts")
def list_postings_admin(
    params: PageParamsDep,
    db: DbSession,
    _: RequireAdmin,
    q: Annotated[str | None, Query(max_length=200)] = None,
    status_filter: Annotated[PostingStatus | None, Query(alias="status")] = None,
    category: Annotated[str | None, Query(max_length=80)] = None,
    company: Annotated[str | None, Query(max_length=160)] = None,
    featured_only: bool = False,
) -> object:
    total, items = svc.list_admin(
        db,
        q=q,
        status=status_filter,
        category=category,
        company=company,
        featured_only=featured_only,
        limit=params.limit,
        offset=params.offset,
    )
    return build_page(items, total, params)


@admin_router.post(
    "",
    response_model=JobPostingRead,
    status_code=status.HTTP_201_CREATED,
    summary="Create a draft posting",
    responses={422: {"description": "Validation failed"}},
)
def create_posting(payload: JobPostingCreate, db: DbSession, admin: RequireAdmin) -> JobPostingRead:
    return svc.create_posting(db, payload, actor=admin)


@admin_router.get("/{posting_id}/applications", summary="Applications received for one posting")
def list_posting_applications(
    posting_id: int,
    params: PageParamsDep,
    db: DbSession,
    _: RequireAdmin,
) -> object:
    total, items = svc.list_posting_applications(
        db, posting_id, limit=params.limit, offset=params.offset
    )
    return build_page(items, total, params)


@admin_router.patch(
    "/applications/{application_id}",
    response_model=JobApplicationRead,
    summary="Move an application along the hiring pipeline",
)
def set_application_status(
    application_id: int,
    payload: StatusChangeRequest,
    db: DbSession,
    admin: RequireAdmin,
) -> JobApplicationRead:
    return svc.set_application_status(db, application_id, payload.status, actor=admin)


@admin_router.get(
    "/{posting_id}",
    response_model=JobPostingRead,
    responses={404: {"description": "No such posting"}},
)
def get_posting_admin(posting_id: int, db: DbSession, _: RequireAdmin) -> JobPostingRead:
    return svc.to_read(db, svc.get_posting(db, posting_id))


@admin_router.patch(
    "/{posting_id}",
    response_model=JobPostingRead,
    responses={404: {"description": "No such posting"}},
)
def update_posting(
    posting_id: int, payload: JobPostingUpdate, db: DbSession, admin: RequireAdmin
) -> JobPostingRead:
    return svc.update_posting(db, posting_id, payload, actor=admin)


def _transition(
    posting_id: int, target: PostingStatus, db: DbSession, admin: object
) -> JobPostingRead:
    return svc.set_status(db, posting_id, target, actor=admin)  # type: ignore[arg-type]


@admin_router.post(
    "/{posting_id}/publish",
    response_model=JobPostingRead,
    summary="Publish a draft/closed/archived posting",
    responses={
        404: {"description": "No such posting"},
        422: {"description": "Deadline already passed"},
    },
)
def publish_posting(posting_id: int, db: DbSession, admin: RequireAdmin) -> JobPostingRead:
    return _transition(posting_id, PostingStatus.PUBLISHED, db, admin)


@admin_router.post(
    "/{posting_id}/unpublish",
    response_model=JobPostingRead,
    summary="Return a posting to draft (hidden from the board)",
)
def unpublish_posting(posting_id: int, db: DbSession, admin: RequireAdmin) -> JobPostingRead:
    return _transition(posting_id, PostingStatus.DRAFT, db, admin)


@admin_router.post(
    "/{posting_id}/close",
    response_model=JobPostingRead,
    summary="Close a posting (visible with a closed badge, no longer applyable)",
)
def close_posting(posting_id: int, db: DbSession, admin: RequireAdmin) -> JobPostingRead:
    return _transition(posting_id, PostingStatus.CLOSED, db, admin)


@admin_router.post(
    "/{posting_id}/archive",
    response_model=JobPostingRead,
    summary="Archive a posting (hidden everywhere except admin)",
)
def archive_posting(posting_id: int, db: DbSession, admin: RequireAdmin) -> JobPostingRead:
    return _transition(posting_id, PostingStatus.ARCHIVED, db, admin)


@admin_router.delete(
    "/{posting_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete a posting with no applications",
    responses={
        404: {"description": "No such posting"},
        409: {"description": "Posting has applications; archive instead"},
    },
)
def delete_posting(posting_id: int, db: DbSession, admin: RequireAdmin) -> Response:
    svc.delete_posting(db, posting_id, actor=admin)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@admin_reports_router.get(
    "", summary="Candidate reports about postings, newest first"
)
def list_posting_reports(
    params: PageParamsDep,
    db: DbSession,
    _: RequireAdmin,
    status_filter: Annotated[ReportStatus | None, Query(alias="status")] = None,
    posting_id: Annotated[int | None, Query(gt=0)] = None,
) -> object:
    total, items = svc.list_reports(
        db,
        status=status_filter,
        posting_id=posting_id,
        limit=params.limit,
        offset=params.offset,
    )
    return build_page(items, total, params)


@admin_reports_router.patch(
    "/{report_id}",
    response_model=PostingReportRead,
    summary="Record a moderation disposition for one report",
    responses={404: {"description": "No such report"}},
)
def update_posting_report(
    report_id: int,
    payload: PostingReportUpdate,
    db: DbSession,
    admin: RequireAdmin,
) -> PostingReportRead:
    return svc.update_report(db, report_id, payload, actor=admin)
