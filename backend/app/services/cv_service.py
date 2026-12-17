"""CV upload, text extraction, and staging of detected skills.

Ordering matters and is enforced by the two-table design: **extraction happens on
upload, persistence into ``user_skill`` happens only on confirmation.** A failed
extraction therefore can never contaminate a user's profile, and a user who
dislikes the extraction can reject every skill without any cleanup.
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import (
    NotFoundError,
    PayloadTooLargeError,
    UnprocessableError,
    UnsupportedMediaTypeError,
)
from app.ml.achievements import extract_achievements
from app.ml.ats_report import analyse as analyse_ats
from app.ml.cv_sections import split_sections
from app.ml.extractor import extract_skills
from app.ml.profile_extract import (
    ProfileProposal,
    ProfileProposals,
    extract_profile_proposals,
)
from app.ml.text_loader import (
    ExtractionFailedError,
    ScannedDocumentError,
    UnsupportedDocumentError,
    extract_text,
    page_count,
)
from app.ml.work_history import extract_work_history, total_months
from app.models.education import Certification, EducationRecord
from app.models.profile import Profile
from app.models.project import Project
from app.models.resume import ResumeDetectedSkill, ResumeStatus, ResumeUpload
from app.models.skill import Skill
from app.models.user import User
from app.models.user_skill import UserSkill
from app.models.work_history import WorkHistory, WorkHistorySource
from app.schemas.cv import (
    AchievementRead,
    AtsCategoryRead,
    AtsCheckRead,
    AtsReportRead,
    CertificationProposalRead,
    CvApplyRequest,
    CvApplyResult,
    EducationProposalRead,
    ProfileProposalRead,
    ProjectProposalRead,
    ResumeUploadRead,
    UploadResponse,
    WorkHistoryRead,
)
from app.schemas.cv import DetectedSkill as DetectedSkillSchema
from app.schemas.skill import DetectedSkillConfirm

logger = logging.getLogger("app.services.cv")


def _validate_extension(filename: str) -> str:
    """Allowlist the extension. Closes finding S3.

    The legacy ``backend/utils.py:1-4`` defined ``allowed_file()`` and **never
    imported it anywhere**, so the check existed only on paper.
    """
    settings = get_settings()
    suffix = Path(filename).suffix.lower()
    if suffix not in settings.allowed_extension_list:
        raise UnsupportedMediaTypeError(
            f"'{suffix or filename}' is not a supported file type. "
            f"Upload one of: {', '.join(settings.allowed_extension_list)}."
        )
    return suffix


#: MIME spellings real browsers/OS mime databases use for the same DOCX
#: format. Linux mime-db maps .docx to the WPS variant, so a genuine Word
#: file uploaded from Linux Chrome/Firefox arrives as this type — rejecting
#: it turned away valid CVs (found by driving the UI with a real .docx).
_DOCX_CONTENT_TYPE_ALIASES = {
    "application/wps-office.docx": (
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    ),
}


def _validate_content_type(content_type: str | None) -> str:
    """Allowlist the declared MIME type as well as the extension.

    Checking only the extension is not enough: a caller controls the filename, so
    a shell script named ``resume.pdf`` would pass. Both must agree. Known
    aliases for the same underlying format (see above) are normalised first;
    the extension allowlist and the actual parser still have to agree with
    the bytes, so an alias cannot smuggle a different format through.
    """
    settings = get_settings()
    declared = (content_type or "").split(";")[0].strip().lower()
    declared = _DOCX_CONTENT_TYPE_ALIASES.get(declared, declared)
    if declared not in settings.allowed_content_type_list:
        raise UnsupportedMediaTypeError(
            f"Content type '{declared or 'unknown'}' is not supported. "
            f"Upload one of: {', '.join(settings.allowed_content_type_list)}."
        )
    return declared


def _safe_stored_path(upload_dir: Path, suffix: str) -> tuple[str, Path]:
    """Generate a UUID-based stored filename.

    The user's original filename is never used as a path component, which is what
    removes path traversal (``../../etc/passwd``) as a possibility rather than
    filtering for it. The original name is retained in the database for display.
    """
    stored_filename = f"{uuid.uuid4().hex}{suffix}"
    return stored_filename, upload_dir / stored_filename


# --------------------------------------------------------------------------- #
# Whole-profile proposals
# --------------------------------------------------------------------------- #
#
# Skills and work history were already staged for confirmation; everything
# else in the document — headline, bio, location, links, education,
# certifications, projects — was not read at all, so a user still had to type
# their profile by hand after uploading the document that contains it.
#
# The proposals are re-derived from the stored ``extracted_text`` (a pure
# function of it) rather than persisted in a second table that could drift
# from the text. Blank *profile scalars* are filled automatically on upload
# — they are narrative text, not scoring input, and filling only blanks can
# never overwrite anything the user typed. Everything else (education,
# certifications, projects, work history, skills) is applied in one explicit
# call to ``apply_import``, which is what keeps "nothing reaches a scoring
# input without the user accepting it" true.


def _proposals_for_text(text: str) -> ProfileProposals:
    """Every proposal in a document, with years derived from its work history."""
    sections = split_sections(text)
    experience = next((s for s in sections if s.kind == "experience"), None)
    entries = extract_work_history(experience.text) if experience is not None else []
    months = total_months(entries) if entries else 0
    years = months // 12 if months >= 12 else None
    return extract_profile_proposals(text, years_experience=years)


def _get_or_create_profile(db: Session, user_id: int) -> Profile:
    """Flush-only get-or-create (the profile service's version commits)."""
    profile = db.scalar(select(Profile).where(Profile.user_id == user_id))
    if profile is None:
        profile = Profile(user_id=user_id)
        db.add(profile)
        db.flush()
    return profile


_PROFILE_SCALARS = (
    "headline",
    "bio",
    "location",
    "education_level",
    "years_experience",
    "seniority",
)


def _apply_profile_fields(profile: Profile, proposal: ProfileProposal, *, mode: str) -> list[str]:
    """Apply proposal scalars to a profile row; returns the fields changed.

    ``fill_empty`` never overwrites a value the user already has;
    ``overwrite`` replaces with the proposal's non-empty values. Links merge
    per key under both modes.
    """
    changed: list[str] = []
    for field_name in _PROFILE_SCALARS:
        value = getattr(proposal, field_name, None)
        if value is None or value == "":
            continue
        current = getattr(profile, field_name, None)
        if mode == "fill_empty" and current not in (None, ""):
            continue
        if current == value:
            continue
        setattr(profile, field_name, value)
        changed.append(field_name)

    if proposal.links:
        links = dict(profile.links or {})
        link_changed = False
        for key, url in proposal.links.items():
            if mode == "fill_empty" and links.get(key):
                continue
            if links.get(key) != url:
                links[key] = url
                link_changed = True
        if link_changed:
            profile.links = links
            changed.append("links")
    return changed


def _profile_proposal_read(proposal: ProfileProposal) -> ProfileProposalRead:
    return ProfileProposalRead(
        name=proposal.name,
        headline=proposal.headline,
        bio=proposal.bio,
        location=proposal.location,
        seniority=proposal.seniority,
        education_level=proposal.education_level,
        years_experience=proposal.years_experience,
        links=dict(proposal.links),
    )


def _proposals_read(
    proposals: ProfileProposals,
) -> tuple[
    ProfileProposalRead,
    list[EducationProposalRead],
    list[CertificationProposalRead],
    list[ProjectProposalRead],
]:
    return (
        _profile_proposal_read(proposals.profile),
        [
            EducationProposalRead(
                institution=entry.institution,
                degree=entry.degree,
                field_of_study=entry.field_of_study,
                start_year=entry.start_year,
                end_year=entry.end_year,
                grade=entry.grade,
            )
            for entry in proposals.education
        ],
        [
            CertificationProposalRead(
                name=entry.name,
                issuer=entry.issuer,
                issued_on=entry.issued_on,
                credential_url=entry.credential_url,
            )
            for entry in proposals.certifications
        ],
        [
            ProjectProposalRead(
                title=entry.title,
                description=entry.description,
                tech_stack=list(entry.tech_stack),
                repo_url=entry.repo_url,
                start_date=entry.start_date,
                end_date=entry.end_date,
            )
            for entry in proposals.projects
        ],
    )


def _ats_read(text: str, content_type: str | None) -> AtsReportRead:
    """The readability report for one document's extracted text."""
    report = analyse_ats(text, content_type=content_type)
    return AtsReportRead(
        score_pct=report.score_pct,
        band=report.band,
        word_count=report.word_count,
        quantified_results=report.quantified_results,
        categories=[
            AtsCategoryRead(name=category.name, score_pct=category.score_pct)
            for category in report.categories
        ],
        checks=[
            AtsCheckRead(
                key=check.key,
                label=check.label,
                category=check.category,
                status=check.status,
                detail=check.detail,
            )
            for check in report.checks
        ],
    )


def _to_read(
    upload: ResumeUpload,
    skills: list[ResumeDetectedSkill] | None = None,
    *,
    proposals: ProfileProposals | None = None,
    work_history: list[WorkHistoryRead] | None = None,
    profile_autofilled: list[str] | None = None,
    ats_report: AtsReportRead | None = None,
) -> ResumeUploadRead:
    (
        profile_proposal,
        education_proposals,
        certification_proposals,
        project_proposals,
    ) = _proposals_read(proposals) if proposals is not None else (None, [], [], [])
    return ResumeUploadRead(
        id=upload.id,
        original_filename=upload.original_filename,
        content_type=upload.content_type,
        size_bytes=upload.size_bytes,
        status=upload.status,
        error_message=upload.error_message,
        created_at=upload.created_at,
        text_length=len(upload.extracted_text or ""),
        detected_skills=[
            DetectedSkillSchema(
                skill_id=item.skill_id,
                canonical_name=item.skill.name if item.skill else f"Skill {item.skill_id}",
                slug=item.skill.slug if item.skill else "",
                category=item.skill.category if item.skill else "",
                surface_form=item.surface_form,
                occurrence_count=item.occurrence_count,
                match_start=item.match_start,
                match_end=item.match_end,
                accepted=item.accepted,
                section=item.section,
                is_declared=item.is_declared,
            )
            for item in (skills or [])
        ],
        achievements=[
            AchievementRead(
                text=str(item.get("text", "")),
                metric=str(item.get("metric", "")),
                value=item.get("value"),
                unit=str(item.get("unit", "")),
                direction=str(item.get("direction", "")),
                attribution=str(item.get("attribution", "")),
            )
            for item in (upload.achievements or [])
        ],
        profile_proposal=profile_proposal,
        profile_autofilled=profile_autofilled or [],
        education_proposals=education_proposals,
        certification_proposals=certification_proposals,
        project_proposals=project_proposals,
        work_history=work_history or [],
        ats_report=ats_report,
    )


def upload_and_extract(
    db: Session,
    user: User,
    *,
    filename: str,
    content_type: str | None,
    data: bytes,
) -> UploadResponse:
    """Store, extract, detect, and stage. Nothing reaches ``user_skill``."""
    settings = get_settings()

    if not data:
        raise UnprocessableError("The uploaded file is empty.", code="empty_file")

    # 413 before anything is written to disk.
    if len(data) > settings.max_upload_bytes:
        raise PayloadTooLargeError(
            f"The file is {len(data) / 1024 / 1024:.1f} MB; the limit is {settings.max_upload_mb} MB."
        )

    suffix = _validate_extension(filename)
    declared_type = _validate_content_type(content_type)

    upload_dir = Path(settings.upload_dir)
    upload_dir.mkdir(parents=True, exist_ok=True)
    stored_filename, stored_path = _safe_stored_path(upload_dir, suffix)
    stored_path.write_bytes(data)

    upload = ResumeUpload(
        user_id=user.id,
        # Bound the length: the column is unconstrained text, and a pathological
        # document should not be able to write megabytes of it.
        original_filename=filename[:255],
        stored_filename=stored_filename,
        content_type=declared_type,
        size_bytes=len(data),
        status=ResumeStatus.UPLOADED.value,
    )
    db.add(upload)
    db.commit()
    db.refresh(upload)

    try:
        text = extract_text(stored_path, declared_type, max_bytes=settings.max_upload_bytes)
    except ScannedDocumentError as exc:
        # OCR is out of scope (proposal section 11). The message is the end user's
        # action, not an internal error string.
        upload.status = ResumeStatus.FAILED.value
        upload.error_message = str(exc)
        db.commit()
        logger.info("Rejected image-only upload id=%s user=%s", upload.id, user.id)
        raise UnprocessableError(str(exc), code="ocr_not_supported") from exc
    except (UnsupportedDocumentError, ExtractionFailedError) as exc:
        upload.status = ResumeStatus.FAILED.value
        upload.error_message = str(exc)
        db.commit()
        raise UnprocessableError(str(exc), code="extraction_failed") from exc

    upload.extracted_text = text[:200_000]
    upload.status = ResumeStatus.EXTRACTED.value

    detected = extract_skills(text)

    # The quantified claims the document makes, and who it says made them.
    # These are proposals for the confirmation screen, in the same way the
    # detected skills are: nothing here reaches the profile on its own.
    achievements = extract_achievements(text)
    upload.achievements = [
        {
            "text": achievement.text,
            "metric": achievement.metric,
            "value": achievement.value,
            "unit": achievement.unit,
            "direction": achievement.direction,
            "attribution": achievement.attribution,
        }
        for achievement in achievements
    ]

    # The extractor returns the taxonomy's synthetic skill ids; they must be
    # remapped onto the database's real ids before anything is persisted.
    skill_by_slug = {skill.slug: skill for skill in db.scalars(select(Skill)).all()}
    already_held = {
        row.skill_id
        for row in db.scalars(select(UserSkill).where(UserSkill.user_id == user.id)).all()
    }

    staged: list[ResumeDetectedSkill] = []
    response_skills: list[DetectedSkillSchema] = []
    already_confirmed: list[str] = []

    for found in detected:
        match = skill_by_slug.get(found.slug)
        if match is None:
            # The taxonomy is ahead of the database. Skip rather than invent an id.
            logger.warning("Detected skill %s has no database row; skipping", found.slug)
            continue
        staged.append(
            ResumeDetectedSkill(
                resume_upload_id=upload.id,
                skill_id=match.id,
                surface_form=found.surface_form[:120],
                match_start=found.match_start,
                match_end=found.match_end,
                occurrence_count=found.occurrence_count,
                accepted=False,
                section=found.section or None,
                is_declared=found.is_declared,
            )
        )
        if match.id in already_held:
            already_confirmed.append(match.name)
        response_skills.append(
            DetectedSkillSchema(
                skill_id=match.id,
                canonical_name=match.name,
                slug=match.slug,
                category=match.category,
                surface_form=found.surface_form,
                occurrence_count=found.occurrence_count,
                match_start=found.match_start,
                match_end=found.match_end,
                accepted=False,
                already_confirmed=match.id in already_held,
                section=found.section or None,
                is_declared=found.is_declared,
            )
        )

    db.add_all(staged)

    # The work history, read out of the experience section. These are
    # *proposals*: they are staged with ``confirmed = False`` and the user
    # accepts them, exactly as they accept a detected skill. Nothing here
    # reaches the profile on its own.
    #
    # Everything else the document states — headline, bio, location, links,
    # education, certifications, projects — is read by the same pass. Blank
    # profile scalars are filled immediately (they can only ever replace an
    # empty value); the record-shaped proposals wait for the one-click
    # import in ``apply_import``.
    proposals = _proposals_for_text(text)
    profile_autofilled = _apply_profile_fields(
        _get_or_create_profile(db, user.id), proposals.profile, mode="fill_empty"
    )
    proposed_history = _stage_work_history(db, user, upload, text)

    db.commit()
    db.refresh(upload)

    logger.info(
        "Processed upload id=%s user=%s chars=%s detected=%s history=%s achievements=%s "
        "education=%s certifications=%s projects=%s profile_filled=%s",
        upload.id,
        user.id,
        len(text),
        len(response_skills),
        len(proposed_history),
        len(achievements),
        len(proposals.education),
        len(proposals.certifications),
        len(proposals.projects),
        profile_autofilled,
    )
    (
        profile_proposal,
        education_proposals,
        certification_proposals,
        project_proposals,
    ) = _proposals_read(proposals)
    return UploadResponse(
        resume_upload_id=upload.id,
        status=upload.status,
        filename=upload.original_filename,
        size_bytes=upload.size_bytes,
        text_length=len(text),
        page_count=page_count(stored_path),
        detected_skills=response_skills,
        already_confirmed=sorted(set(already_confirmed)),
        work_history=proposed_history,
        achievements=[
            AchievementRead(
                text=achievement.text,
                metric=achievement.metric,
                value=achievement.value,
                unit=achievement.unit,
                direction=achievement.direction,
                attribution=achievement.attribution,
            )
            for achievement in achievements
        ],
        profile_proposal=profile_proposal,
        profile_autofilled=profile_autofilled,
        education_proposals=education_proposals,
        certification_proposals=certification_proposals,
        project_proposals=project_proposals,
        ats_report=_ats_read(text, declared_type),
        message=(
            f"Detected {len(response_skills)} skill(s)"
            + (
                f" and filled {len(profile_autofilled)} blank profile field(s)"
                if profile_autofilled
                else ""
            )
            + ". Review everything below and import the parts that are accurate."
        ),
    )


def _stage_work_history(
    db: Session, user: User, upload: ResumeUpload, text: str
) -> list[WorkHistoryRead]:
    """Read the experience section and stage what it proposes.

    Only the *experience* section is read. Passing the whole document finds
    the university, the client's name and the product, and proposes all three
    as employers.
    """
    sections = split_sections(text)
    experience = next((section for section in sections if section.kind == "experience"), None)
    if experience is None:
        return []

    entries = extract_work_history(experience.text)
    rows: list[WorkHistory] = []
    for entry in entries:
        row = WorkHistory(
            user_id=user.id,
            employer=entry.employer[:160],
            title=entry.title[:160] if entry.title else None,
            start_date=entry.start_date,
            end_date=entry.end_date,
            source=WorkHistorySource.CV_EXTRACTED.value,
            # A proposal, not a fact.
            confirmed=False,
            resume_upload_id=upload.id,
            raw_text=entry.raw_text[:2000] or None,
        )
        db.add(row)
        rows.append(row)
    db.flush()
    return [_work_history_to_read(row) for row in rows]


def _work_history_to_read(row: WorkHistory) -> WorkHistoryRead:
    return WorkHistoryRead(
        id=row.id,
        employer=row.employer,
        title=row.title,
        start_date=row.start_date,
        end_date=row.end_date,
        source=row.source,
        confirmed=row.confirmed,
        raw_text=row.raw_text,
    )


def list_uploads(
    db: Session, user: User, *, limit: int, offset: int
) -> tuple[int, list[ResumeUploadRead]]:
    from sqlalchemy import func

    total = int(
        db.scalar(
            select(func.count()).select_from(ResumeUpload).where(ResumeUpload.user_id == user.id)
        )
        or 0
    )
    uploads = list(
        db.scalars(
            select(ResumeUpload)
            .where(ResumeUpload.user_id == user.id)
            .order_by(ResumeUpload.created_at.desc(), ResumeUpload.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return total, [_to_read(upload) for upload in uploads]


def get_upload(
    db: Session, user: User, upload_id: int
) -> tuple[ResumeUpload, list[ResumeDetectedSkill]]:
    """Ownership enforced in the query — this is the S5 IDOR fix.

    The legacy ``guidance.py:31`` did ``Upload.query.get(upload_id)`` with no auth
    and no ownership check, on a sequential integer id. Anyone could read anyone
    else's CV text.
    """
    upload = db.scalar(
        select(ResumeUpload).where(ResumeUpload.id == upload_id, ResumeUpload.user_id == user.id)
    )
    if upload is None:
        raise NotFoundError("That upload does not exist.")
    staged = list(
        db.scalars(
            select(ResumeDetectedSkill)
            .where(ResumeDetectedSkill.resume_upload_id == upload.id)
            .order_by(ResumeDetectedSkill.occurrence_count.desc())
        ).all()
    )
    return upload, staged


def get_upload_read(db: Session, user: User, upload_id: int) -> ResumeUploadRead:
    """One upload with everything extracted from it, proposals included."""
    upload, staged = get_upload(db, user, upload_id)
    history_rows = list(
        db.scalars(
            select(WorkHistory)
            .where(
                WorkHistory.resume_upload_id == upload.id,
                WorkHistory.user_id == user.id,
            )
            .order_by(WorkHistory.id.asc())
        ).all()
    )
    proposals = _proposals_for_text(upload.extracted_text or "") if upload.extracted_text else None
    return _to_read(
        upload,
        staged,
        proposals=proposals,
        work_history=[_work_history_to_read(row) for row in history_rows],
        ats_report=_ats_read(upload.extracted_text or "", upload.content_type)
        if upload.extracted_text
        else None,
    )


def get_ats_report(db: Session, user: User, upload_id: int) -> AtsReportRead:
    """The readability report for one of the caller's uploads."""
    upload, _staged = get_upload(db, user, upload_id)
    if not upload.extracted_text:
        raise UnprocessableError(
            "This upload has no extracted text to report on.", code="no_extracted_text"
        )
    return _ats_read(upload.extracted_text, upload.content_type)


def apply_import(db: Session, user: User, upload_id: int, payload: CvApplyRequest) -> CvApplyResult:
    """Import everything the user accepted from one upload into their profile.

    This replaces the old flow where a CV filled in skills only: the user
    confirmed skills here, then had to re-type their headline, education,
    certifications and projects by hand, and confirm each proposed job on a
    different screen. Now one call — with per-item selections — applies the
    profile fields, education, certifications, projects, the staged work
    history and the detected skills together.

    Idempotent by construction: education/certification/project rows are
    de-duplicated against what the user already holds, already-confirmed
    work-history proposals are counted as skipped (and a staged proposal
    that duplicates a confirmed role is withdrawn), profile scalars in
    ``fill_empty`` mode only ever fill blanks, and skill confirmation is
    the existing upsert. Applying twice changes nothing the second time.
    """
    upload, _staged = get_upload(db, user, upload_id)
    if not upload.extracted_text:
        raise UnprocessableError(
            "This upload has no extracted text to import from.", code="no_extracted_text"
        )
    proposals = _proposals_for_text(upload.extracted_text)
    result = CvApplyResult()

    # --- profile scalars ------------------------------------------------- #
    if payload.profile_mode != "skip":
        profile = _get_or_create_profile(db, user.id)
        result.profile_fields_applied = _apply_profile_fields(
            profile, proposals.profile, mode=payload.profile_mode
        )

    # --- education ------------------------------------------------------- #
    existing_education = {
        (row.institution.casefold(), row.degree.casefold())
        for row in db.scalars(
            select(EducationRecord).where(EducationRecord.user_id == user.id)
        ).all()
    }
    wanted_education = (
        set(payload.education_indexes) if payload.education_indexes is not None else None
    )
    for index, entry in enumerate(proposals.education):
        if wanted_education is not None and index not in wanted_education:
            continue
        key = (entry.institution.casefold(), entry.degree.casefold())
        if key in existing_education or (
            entry.start_year is not None
            and entry.end_year is not None
            and entry.end_year < entry.start_year
        ):
            result.education_skipped += 1
            continue
        db.add(
            EducationRecord(
                user_id=user.id,
                institution=entry.institution[:180],
                degree=entry.degree[:120],
                field_of_study=entry.field_of_study[:120] if entry.field_of_study else None,
                start_year=entry.start_year,
                end_year=entry.end_year,
                grade=entry.grade[:40] if entry.grade else None,
            )
        )
        existing_education.add(key)
        result.education_added += 1

    # --- certifications -------------------------------------------------- #
    existing_certs = {
        (row.name.casefold(), row.issuer.casefold())
        for row in db.scalars(select(Certification).where(Certification.user_id == user.id)).all()
    }
    wanted_certs = (
        set(payload.certification_indexes) if payload.certification_indexes is not None else None
    )
    for index, cert_entry in enumerate(proposals.certifications):
        if wanted_certs is not None and index not in wanted_certs:
            continue
        cert_key = (cert_entry.name.casefold(), cert_entry.issuer.casefold())
        if cert_key in existing_certs:
            result.certifications_skipped += 1
            continue
        db.add(
            Certification(
                user_id=user.id,
                name=cert_entry.name[:160],
                issuer=cert_entry.issuer[:160],
                issued_on=cert_entry.issued_on,
                credential_url=cert_entry.credential_url[:400]
                if cert_entry.credential_url
                else None,
            )
        )
        existing_certs.add(cert_key)
        result.certifications_added += 1

    # --- projects -------------------------------------------------------- #
    from app.services.project_service import canonicalise_tech_stack

    existing_projects = {
        row.title.casefold()
        for row in db.scalars(select(Project).where(Project.user_id == user.id)).all()
    }
    wanted_projects = set(payload.project_indexes) if payload.project_indexes is not None else None
    for index, project_entry in enumerate(proposals.projects):
        if wanted_projects is not None and index not in wanted_projects:
            continue
        if project_entry.title.casefold() in existing_projects:
            result.projects_skipped += 1
            continue
        canonical_stack, _unrecognised = canonicalise_tech_stack(project_entry.tech_stack)
        db.add(
            Project(
                user_id=user.id,
                title=project_entry.title[:160],
                description=project_entry.description[:5000],
                tech_stack=canonical_stack,
                repo_url=project_entry.repo_url[:400] if project_entry.repo_url else None,
                start_date=project_entry.start_date,
                end_date=project_entry.end_date,
            )
        )
        existing_projects.add(project_entry.title.casefold())
        result.projects_added += 1

    # --- staged work history --------------------------------------------- #
    staged_rows = list(
        db.scalars(
            select(WorkHistory).where(
                WorkHistory.resume_upload_id == upload.id,
                WorkHistory.user_id == user.id,
            )
        ).all()
    )
    if payload.work_history_ids is not None:
        wanted_ids = set(payload.work_history_ids)
        staged_rows = [row for row in staged_rows if row.id in wanted_ids]
    confirmed_keys = {
        (row.employer.casefold(), row.start_date)
        for row in db.scalars(
            select(WorkHistory).where(
                WorkHistory.user_id == user.id, WorkHistory.confirmed.is_(True)
            )
        ).all()
    }
    for row in staged_rows:
        work_key = (row.employer.casefold(), row.start_date)
        if row.confirmed or work_key in confirmed_keys:
            if not row.confirmed:
                # A duplicate of a role already on the profile: withdraw the
                # proposal rather than listing the same job twice.
                db.delete(row)
            result.work_history_skipped += 1
            continue
        row.confirmed = True
        confirmed_keys.add(work_key)
        result.work_history_confirmed += 1

    db.flush()

    # --- skills (the existing confirmation boundary, reused verbatim) ---- #
    # ``confirm_detected_skills`` commits; everything above is flushed, so
    # it commits together. With no skills there is nothing downstream, so
    # commit here instead.
    if payload.skills:
        from app.services.skill_service import confirm_detected_skills

        confirm_result = confirm_detected_skills(
            db,
            user,
            DetectedSkillConfirm(resume_upload_id=upload.id, skills=payload.skills),
        )
        result.skills_added = confirm_result.added
        result.skills_updated = confirm_result.updated
        result.skills_skipped = confirm_result.skipped
        result.skills_declined = confirm_result.declined
        result.skills_rejected = confirm_result.rejected
    else:
        db.commit()

    if result.total_applied > 0 and upload.status != ResumeStatus.CONFIRMED.value:
        upload.status = ResumeStatus.CONFIRMED.value
        db.commit()

    logger.info(
        "Applied CV import upload=%s user=%s profile=%s education=%s certs=%s "
        "projects=%s history=%s skills_added=%s",
        upload.id,
        user.id,
        result.profile_fields_applied,
        result.education_added,
        result.certifications_added,
        result.projects_added,
        result.work_history_confirmed,
        result.skills_added,
    )
    return result


def get_text(db: Session, user: User, upload_id: int) -> str:
    upload, _ = get_upload(db, user, upload_id)
    return upload.extracted_text or ""


def delete_upload(db: Session, user: User, upload_id: int) -> None:
    """Delete the row and unlink the file.

    Proposal section 7.5 requires the ability to delete uploaded files, so the
    physical file goes too — deleting only the row would leave the user's CV text
    on disk, which is the opposite of what the requirement means.
    """
    upload, _ = get_upload(db, user, upload_id)
    settings = get_settings()
    path = Path(settings.upload_dir) / upload.stored_filename
    try:
        if path.exists():
            path.unlink()
    except OSError as exc:  # pragma: no cover - filesystem dependent
        logger.warning("Could not unlink %s: %s", path, exc, extra={"kind": "cv"})

    db.delete(upload)
    db.commit()
    logger.info("Deleted upload id=%s user=%s", upload_id, user.id)


def purge_user_files(db: Session, user: User) -> int:
    """Unlink every CV file belonging to a user. Returns how many were removed.

    The database cascades the ``resume_upload`` rows when the account is
    deleted, but a row is not a file: the CV itself would still be sitting
    in the upload directory afterwards, holding the user's name, contact
    details and employment history in plain text on disk.

    Proposal section 6.4 lists "allow deletion of files and profile" as the
    mitigation for the privacy of uploaded CVs, and section 7.5 lists it
    again as a requirement. Deleting the account is the strongest form of
    that request, so it has to take the files with it.

    Called before the user row is deleted, while the uploads are still
    reachable through the relationship. A file that cannot be removed is
    logged and skipped rather than raised: failing the account deletion
    because one file is locked would leave the user unable to delete their
    account at all, which is worse than the file remaining.
    """
    settings = get_settings()
    upload_dir = Path(settings.upload_dir)
    removed = 0
    for upload in list(user.resume_uploads):
        path = upload_dir / upload.stored_filename
        try:
            if path.exists():
                path.unlink()
                removed += 1
        except OSError as exc:  # pragma: no cover - filesystem dependent
            logger.warning(
                "Could not unlink %s during account deletion: %s",
                path,
                exc,
                extra={"kind": "cv"},
            )
    if removed:
        logger.info("Removed %d CV file(s) for user=%s", removed, user.id, extra={"kind": "cv"})
    return removed
