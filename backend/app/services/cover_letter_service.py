"""Truth-bounded cover letter studio.

The generator drafts a cover letter from the candidate's **confirmed** profile
rows only — no model, no rewriting, no invented achievements:

* confirmed skills, ordered by the linked role's requirement weights when the
  job maps to an archetype;
* confirmed work history, projects and education, exactly as stored;
* the role's missing skills are deliberately kept out of the letter. The
  candidate can edit the stored draft on their tracker entry before sending
  it; the version stored is the version that downloads.
"""

from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.education import EducationRecord
from app.models.job_posting import JobPosting
from app.models.profile import Profile
from app.models.project import Project
from app.models.tracker import JobTrackerEntry, TrackerStage
from app.models.user import User
from app.models.work_history import WorkHistory
from app.schemas.tracker import CoverLetterRead, CoverLetterUpdate
from app.services import resume_pack_service, tracker_service

logger = logging.getLogger("app.services.cover_letter")


def _safe_name(value: str, fallback: str) -> str:
    cleaned = "_".join(value.strip().split())
    return cleaned or fallback


def filename_for_name(candidate_name: str, company_name: str) -> str:
    return (
        f"{_safe_name(candidate_name, 'candidate')}-"
        f"{_safe_name(company_name, 'company')}-cover-letter.md"
    )


def filename_for(user: User, company_name: str) -> str:
    return filename_for_name(user.name, company_name)


def build_markdown(
    db: Session,
    user: User,
    *,
    title: str,
    company_name: str,
    posting: JobPosting | None = None,
) -> tuple[str, list[str]]:
    """Render a deterministic draft. Returns (markdown, confirmed skill names)."""
    weights = resume_pack_service._role_weights(
        db, posting.job_role_id if posting is not None else None
    )
    held, _missing = resume_pack_service._ordered_skills(db, user, weights)
    skills_used = [name for name, _proficiency in held]

    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))

    lines: list[str] = ["# Cover Letter", "", f"Dear {company_name} Hiring Team,", ""]
    lines.append(f"I am writing to apply for the {title} position at {company_name}.")

    if profile and profile.headline:
        lines.append(
            f"My professional focus is: {profile.headline.strip()}."
        )
    if profile and profile.bio and profile.bio.strip():
        lines.append("")
        lines.append(profile.bio.strip())

    if skills_used:
        shown = skills_used[:8]
        lines.append("")
        lines.append(
            "My confirmed skills include "
            + ", ".join(shown)
            + "."
        )

    history = list(
        db.scalars(
            select(WorkHistory)
            .where(WorkHistory.user_id == user.id, WorkHistory.confirmed.is_(True))
            .order_by(WorkHistory.id.asc())
        ).all()
    )
    if history:
        lines.append("")
        lines.append("My confirmed experience includes:")
        for entry in history[:4]:
            role_title = entry.title or "a role"
            when = ""
            if entry.start_date or entry.end_date:
                when = f" ({entry.start_date or ''} – {entry.end_date or 'present'})"
            lines.append(f"- {role_title} at {entry.employer}{when}")

    projects = list(
        db.scalars(
            select(Project).where(Project.user_id == user.id).order_by(Project.id.asc())
        ).all()
    )
    if projects:
        lines.append("")
        project_bits: list[str] = []
        for project in projects[:3]:
            tech = f" ({', '.join(project.tech_stack)})" if project.tech_stack else ""
            project_bits.append(f"**{project.title}**{tech}")
        lines.append("Projects I have built include " + ", ".join(project_bits) + ".")

    education = list(
        db.scalars(
            select(EducationRecord)
            .where(EducationRecord.user_id == user.id)
            .order_by(EducationRecord.id.asc())
        ).all()
    )
    if education:
        record = education[0]
        bits = [record.degree]
        if record.field_of_study:
            bits.append(f"in {record.field_of_study}")
        if record.institution:
            bits.append(f"from {record.institution}")
        lines.append("")
        lines.append("I hold a " + " ".join(bits) + ".")

    lines.append("")
    lines.append(
        "Thank you for considering my application. I would welcome the "
        "opportunity to discuss how my confirmed skills and experience fit this role."
    )
    lines.append("")
    lines.append("Sincerely,")
    lines.append(user.name)
    contact_bits: list[str] = [user.email]
    if profile and profile.location:
        contact_bits.append(profile.location)
    if profile and profile.links:
        contact_bits.extend(
            f"{key}: {url}" for key, url in sorted(profile.links.items()) if url
        )
    lines.append(" · ".join(contact_bits))
    lines.append("")
    lines.append(
        f"<!-- Deterministic draft generated from {user.name}'s confirmed CareerLens "
        f"profile for {title} at {company_name}. Review and edit before sending. -->"
    )
    return "\n".join(lines).strip() + "\n", skills_used


def _to_read(user: User, entry: JobTrackerEntry, markdown: str) -> CoverLetterRead:
    return CoverLetterRead(
        filename=filename_for(user, entry.company_name),
        markdown=markdown,
        tracker_entry_id=entry.id,
    )


def generate_for_entry(
    db: Session,
    user: User,
    entry: JobTrackerEntry,
    *,
    posting: JobPosting | None = None,
) -> CoverLetterRead:
    posting = posting or entry.job_posting
    markdown, _skills = build_markdown(
        db,
        user,
        title=entry.title,
        company_name=entry.company_name,
        posting=posting,
    )
    entry.cover_letter = markdown
    if entry.stage == TrackerStage.BOOKMARKED:
        entry.stage = TrackerStage.APPLYING
    db.commit()
    db.refresh(entry)
    logger.info(
        "Cover letter generated for user=%s entry=%s", user.id, entry.id
    )
    return _to_read(user, entry, markdown)


def generate_for_posting(
    db: Session, user: User, posting: JobPosting
) -> CoverLetterRead:
    existing = tracker_service.find_entry_for_posting(db, user, posting.id)
    if existing is not None:
        return generate_for_entry(db, user, existing, posting=posting)
    entry = JobTrackerEntry(
        user_id=user.id,
        job_posting_id=posting.id,
        title=posting.title,
        company_name=posting.company_name,
        location=posting.location,
        url=posting.external_apply_url,
        stage=TrackerStage.APPLYING,
    )
    db.add(entry)
    db.flush()
    return generate_for_entry(db, user, entry, posting=posting)


def get_for_entry(db: Session, user: User, entry_id: int) -> CoverLetterRead:
    entry = tracker_service.get_entry(db, user, entry_id)
    if not entry.cover_letter:
        raise NotFoundError("No cover letter has been generated for this tracked job yet.")
    return _to_read(user, entry, entry.cover_letter)


def update_for_entry(
    db: Session, user: User, entry_id: int, payload: CoverLetterUpdate
) -> CoverLetterRead:
    entry = tracker_service.get_entry(db, user, entry_id)
    entry.cover_letter = payload.markdown
    db.commit()
    db.refresh(entry)
    return _to_read(user, entry, entry.cover_letter or "")


def stored_for_posting(db: Session, user: User, posting: JobPosting) -> str | None:
    entry = tracker_service.find_entry_for_posting(db, user, posting.id)
    if entry is None or not entry.cover_letter:
        return None
    return entry.cover_letter


__all__ = [
    "build_markdown",
    "filename_for",
    "filename_for_name",
    "generate_for_entry",
    "generate_for_posting",
    "get_for_entry",
    "stored_for_posting",
    "update_for_entry",
]
