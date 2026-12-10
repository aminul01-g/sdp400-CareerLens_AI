"""The tailored resume pack: the user's own record, ordered for one posting.

This is the "Apply Pack" document. It is generated deterministically from
structured profile rows — **no model, no rewriting, nothing invented**:

* skills the user has confirmed, ordered by the linked role's requirement
  weight (the engine's own ordering), then by proficiency;
* confirmed work history, projects, education and certifications, exactly
  as stored;
* the role's *missing* skills are reported back to the user in the response
  and deliberately kept out of the document — a resume that claims a skill
  the profile does not hold would break the truth boundary the CV advisor
  already enforces.

The markdown is stored on the tracker entry (see ``tracker_service``), so
the version that was sent stays downloadable after the profile changes.
DOCX export renders the same markdown with python-docx — headings and
bullets only, a deliberately plain single-column layout that ATS parsers
read reliably.
"""

from __future__ import annotations

import logging
from decimal import Decimal
from io import BytesIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.education import Certification, EducationRecord
from app.models.job import JobRoleSkill
from app.models.job_posting import JobPosting
from app.models.profile import Profile
from app.models.project import Project
from app.models.skill import Skill
from app.models.tracker import JobTrackerEntry, TrackerStage
from app.models.user import User
from app.models.user_skill import UserSkill
from app.models.work_history import WorkHistory
from app.schemas.tracker import ResumePackRead
from app.services import tracker_service

logger = logging.getLogger("app.services.resume_pack")

_PROFICIENCY_WORDS = {1: "basics", 2: "learning", 3: "working", 4: "strong", 5: "expert"}


def _role_weights(db: Session, job_role_id: int | None) -> dict[int, Decimal]:
    if job_role_id is None:
        return {}
    rows = db.execute(
        select(JobRoleSkill.skill_id, JobRoleSkill.weight).where(
            JobRoleSkill.job_role_id == job_role_id
        )
    ).all()
    return {int(skill_id): weight for skill_id, weight in rows}


def _ordered_skills(
    db: Session, user: User, weights: dict[int, Decimal]
) -> tuple[list[tuple[str, int]], list[str]]:
    """(held skills ordered for the role, missing skill names by weight)."""
    rows = db.execute(
        select(UserSkill, Skill)
        .join(Skill, Skill.id == UserSkill.skill_id)
        .where(UserSkill.user_id == user.id, UserSkill.confirmed.is_(True))
    ).all()
    held: list[tuple[int, str, int]] = [
        (row.skill_id, skill.name, row.proficiency) for row, skill in rows
    ]
    held_ids = {skill_id for skill_id, _name, _prof in held}

    def sort_key(item: tuple[int, str, int]) -> tuple[Decimal, int, str]:
        skill_id, name, proficiency = item
        # Role-required first (heaviest weight first), then the rest by
        # proficiency. Negated Decimals keep one ascending sort.
        return (-weights.get(skill_id, Decimal("0")), -proficiency, name.casefold())

    held_sorted = sorted(held, key=sort_key)

    missing: list[str] = []
    if weights:
        missing_ids = [sid for sid in weights if sid not in held_ids]
        if missing_ids:
            names = {
                row.id: row.name
                for row in db.scalars(select(Skill).where(Skill.id.in_(missing_ids))).all()
            }
            missing = [
                names[sid]
                for sid in sorted(missing_ids, key=lambda sid: -weights[sid])
                if sid in names
            ]
    return [(name, prof) for _sid, name, prof in held_sorted], missing


def build_markdown(
    db: Session, user: User, posting: JobPosting
) -> tuple[str, list[str], list[str]]:
    """Render the pack. Returns (markdown, matched names, missing names)."""
    weights = _role_weights(db, posting.job_role_id)
    held, missing = _ordered_skills(db, user, weights)
    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))

    lines: list[str] = [f"# {user.name}"]
    headline = (profile.headline if profile else None) or posting.title
    lines.append(headline)
    contact_bits: list[str] = [user.email]
    if profile and profile.location:
        contact_bits.append(profile.location)
    if profile and profile.links:
        contact_bits.extend(f"{key}: {url}" for key, url in sorted(profile.links.items()) if url)
    lines.append(" · ".join(contact_bits))
    lines.append("")

    if profile and profile.bio:
        lines += ["## Summary", profile.bio.strip(), ""]

    if held:
        lines.append("## Skills")
        lines += [f"- {name} ({_PROFICIENCY_WORDS.get(prof, prof)}/5)" for name, prof in held]
        lines.append("")

    history = list(
        db.scalars(
            select(WorkHistory).where(
                WorkHistory.user_id == user.id, WorkHistory.confirmed.is_(True)
            )
        ).all()
    )
    if history:
        lines.append("## Experience")
        for entry in history:
            title = f"{entry.title} — " if entry.title else ""
            when = ""
            if entry.start_date or entry.end_date:
                when = f" ({entry.start_date or ''} – {entry.end_date or 'present'})"
            lines.append(f"- {title}{entry.employer}{when}")
        lines.append("")

    projects = list(db.scalars(select(Project).where(Project.user_id == user.id)).all())
    if projects:
        lines.append("## Projects")
        for project in projects:
            lines.append(f"- **{project.title}** — {project.description.strip()}")
            if project.tech_stack:
                lines.append(f"  Tech: {', '.join(project.tech_stack)}")
            if project.repo_url:
                lines.append(f"  {project.repo_url}")
        lines.append("")

    education = list(
        db.scalars(select(EducationRecord).where(EducationRecord.user_id == user.id)).all()
    )
    if education:
        lines.append("## Education")
        for record in education:
            bits = [record.degree, record.institution]
            if record.field_of_study:
                bits.append(record.field_of_study)
            years = ""
            if record.start_year or record.end_year:
                years = f" ({record.start_year or ''}–{record.end_year or ''})"
            grade = f", {record.grade}" if record.grade else ""
            lines.append(f"- {', '.join(bits)}{grade}{years}")
        lines.append("")

    certifications = list(
        db.scalars(select(Certification).where(Certification.user_id == user.id)).all()
    )
    if certifications:
        lines.append("## Certifications")
        for cert in certifications:
            suffix = f" — {cert.issuer}" if cert.issuer else ""
            lines.append(f"- {cert.name}{suffix}")
        lines.append("")

    lines.append(
        f"<!-- Tailored for {posting.title} at {posting.company_name}. "
        "Generated from the candidate's confirmed CareerLens profile; "
        "skills are ordered by this role's requirement weights. -->"
    )
    return "\n".join(lines).strip() + "\n", [name for name, _p in held], missing


def markdown_to_docx(markdown: str) -> bytes:
    """Render the pack's markdown as a plain single-column DOCX."""
    from docx import Document

    document = Document()
    for raw_line in markdown.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("<!--"):
            continue
        if line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("- "):
            document.add_paragraph(line[2:].strip(), style="List Bullet")
        else:
            document.add_paragraph(line)
    buffer = BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def _entry_for_posting(db: Session, user: User, posting: JobPosting) -> JobTrackerEntry:
    """Find or create the tracker row this pack belongs to."""
    existing = tracker_service.find_entry_for_posting(db, user, posting.id)
    if existing is not None:
        return existing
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
    return entry


def generate_for_posting(db: Session, user: User, posting: JobPosting) -> ResumePackRead:
    """Generate, store on the tracker entry, and return the pack."""
    markdown, matched, missing = build_markdown(db, user, posting)
    entry = _entry_for_posting(db, user, posting)
    entry.tailored_resume = markdown
    if entry.stage == TrackerStage.BOOKMARKED:
        entry.stage = TrackerStage.APPLYING
    db.commit()
    db.refresh(entry)
    logger.info(
        "Resume pack generated for user=%s posting=%s entry=%s",
        user.id,
        posting.id,
        entry.id,
    )
    return ResumePackRead(
        filename=f"{user.name.strip().replace(' ', '_') or 'resume'}.md",
        markdown=markdown,
        tracker_entry_id=entry.id,
        matched_skills=matched,
        missing_skills=missing,
    )


def stored_pack_markdown(db: Session, user: User, posting: JobPosting) -> str | None:
    """The stored pack for this posting, or None if none was generated."""
    entry = tracker_service.find_entry_for_posting(db, user, posting.id)
    if entry is None or not entry.tailored_resume:
        return None
    return entry.tailored_resume


__all__ = [
    "build_markdown",
    "generate_for_posting",
    "markdown_to_docx",
    "stored_pack_markdown",
]
