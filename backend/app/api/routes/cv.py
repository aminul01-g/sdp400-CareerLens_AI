"""``/api/cv`` — CV upload, text extraction, detected-skill review, and deletion.

**Auth is required on every route here.** The legacy equivalents used
``@jwt_required(optional=True)`` (``guidance.py:10,31``), which let anonymous
callers write unattributable upload rows and read anyone's CV text by guessing a
sequential integer id. Both are findings S4 and S5.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, Response, UploadFile, status

from app.api.deps import CurrentUser, DbSession, rate_limit
from app.schemas.cv import (
    AtsReportRead,
    CvApplyRequest,
    CvApplyResult,
    ExtractedTextResponse,
    ResumeUploadRead,
    UploadResponse,
)
from app.schemas.pagination import PageParamsDep, build_page
from app.services import cv_service

router = APIRouter(prefix="/cv", tags=["cv"])


@router.post(
    "/upload",
    response_model=UploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a CV, extract its text, and detect skills",
    dependencies=[Depends(rate_limit("upload"))],
    responses={
        401: {"description": "Authentication required"},
        413: {"description": "File too large"},
        415: {"description": "Unsupported file type"},
        422: {"description": "Empty file, or a scanned PDF (OCR is out of scope)"},
        429: {"description": "Too many uploads from this address"},
    },
)
async def upload_cv(
    db: DbSession,
    user: CurrentUser,
    file: UploadFile = File(..., description="A PDF or DOCX CV, at most 5 MB."),
) -> UploadResponse:
    """Extraction runs on upload; nothing is written to ``user_skill`` here.

    Detected skills are **staged** in ``resume_detected_skill``. They reach the
    user's profile only through confirmation (``POST /api/skills/confirm`` or
    ``POST /api/cv/{id}/apply``), which is what makes "every skill in
    ``user_skill`` is user-confirmed" a checkable invariant. Blank narrative
    profile fields (headline, bio, location, links …) are filled from the
    document automatically — they replace only empty values — while
    education, certifications, projects and work history are returned as
    proposals for the one-click import.
    """
    data = await file.read()
    return cv_service.upload_and_extract(
        db,
        user,
        filename=file.filename or "upload",
        content_type=file.content_type,
        data=data,
    )


@router.get("", summary="The caller's uploads")
def list_uploads(params: PageParamsDep, db: DbSession, user: CurrentUser):
    total, items = cv_service.list_uploads(db, user, limit=params.limit, offset=params.offset)
    return build_page(items, total, params)


@router.get(
    "/{upload_id}",
    response_model=ResumeUploadRead,
    summary="One upload with its detected skills",
    responses={404: {"description": "Does not exist, or belongs to another user"}},
)
def get_upload(upload_id: int, db: DbSession, user: CurrentUser) -> ResumeUploadRead:
    return cv_service.get_upload_read(db, user, upload_id)


@router.post(
    "/{upload_id}/apply",
    response_model=CvApplyResult,
    summary="Import everything accepted from this CV into the profile",
    responses={404: {"description": "Does not exist, or belongs to another user"}},
)
def apply_upload(
    upload_id: int, payload: CvApplyRequest, db: DbSession, user: CurrentUser
) -> CvApplyResult:
    """Apply the confirmation screen's selections in one call.

    Profile fields fill blanks (or overwrite, when asked), education /
    certifications / projects are created skipping duplicates, the staged
    work-history proposals are confirmed, and the accepted skills go through
    the same upsert as ``POST /api/skills/confirm``. Idempotent: applying
    twice changes nothing the second time.
    """
    return cv_service.apply_import(db, user, upload_id, payload)


@router.get(
    "/{upload_id}/ats-report",
    response_model=AtsReportRead,
    summary="ATS readability report for one upload's extracted text",
    responses={404: {"description": "Does not exist, or belongs to another user"}},
)
def get_ats_report(upload_id: int, db: DbSession, user: CurrentUser) -> AtsReportRead:
    """Deterministic checks over the stored text — contact details,
    recognised sections, quantified results, filler, length, file type.
    Re-derived on every call, so it cannot drift from the document."""
    return cv_service.get_ats_report(db, user, upload_id)


@router.get(
    "/{upload_id}/text",
    response_model=ExtractedTextResponse,
    summary="The extracted plain text",
    responses={404: {"description": "Does not exist, or belongs to another user"}},
)
def get_upload_text(upload_id: int, db: DbSession, user: CurrentUser) -> ExtractedTextResponse:
    text = cv_service.get_text(db, user, upload_id)
    return ExtractedTextResponse(text=text, text_length=len(text))


@router.delete(
    "/{upload_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete an upload and the stored file",
    responses={404: {"description": "Does not exist, or belongs to another user"}},
)
def delete_upload(upload_id: int, db: DbSession, user: CurrentUser) -> Response:
    """Removes the row **and** the file on disk.

    Proposal section 7.5 requires the ability to delete uploaded files; deleting
    only the row would leave the CV text sitting in the uploads directory, which
    is the opposite of what the requirement means.
    """
    cv_service.delete_upload(db, user, upload_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
