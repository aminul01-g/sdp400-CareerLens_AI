"""The shared guest account behind ``POST /api/auth/guest``.

One account, no password, no registration: a visitor becomes the guest, sees a
realistic demo profile, and cannot change anything. The read-only half is the
guest guard in ``app/main.py``; this module is the other half — the account
itself and the demo data it shows.

The demo profile is synthetic, hand-written here from labelled evaluation
profile P17 ("LLM application engineer, retrieval focused") in
``app/ml/evaluation/labelled_profiles.jsonl``. It is deliberately imperfect —
strong on retrieval, thin on SQL and modelling depth — because a demo where
every profile matches at 95% tests nothing. The profile's bio says it is a
demo, so nobody mistakes it for a real person.

``ensure_guest_account`` is idempotent and safe to call on every guest login
and from the ``seed_guest_demo`` deployment script: it creates the account and
its demo data when they are missing, repairs the role and the demo fields when
they have drifted, and otherwise changes nothing. That is also what makes the
demo self-healing — if an admin deletes the demo rows, the next guest visit
puts them back.
"""

from __future__ import annotations

import logging
import secrets

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models.education import EducationRecord
from app.models.profile import Profile
from app.models.project import Project
from app.models.skill import Skill
from app.models.user import User, UserRole
from app.models.user_skill import SkillSource, UserSkill
from app.services import audit_service
from app.services.auth_service import get_user_by_email

logger = logging.getLogger("app.guest")

GUEST_EMAIL = "guest@careerlens.dev"
GUEST_NAME = "Demo Guest"

# The demo persona, from evaluation profile P17. Slugs must exist in the
# taxonomy; an unknown slug is skipped with a warning, never an error, so a
# taxonomy edit cannot break guest login.
GUEST_SPEC: dict = {
    "name": GUEST_NAME,
    "headline": "LLM Application Engineer",
    "career_goal": "Build retrieval systems that explain their answers.",
    "bio": "Demo profile for exploring CareerLens — synthetic data, not a real person.",
    "location": "Dhaka, Bangladesh",
    "education_level": "BSc",
    "years_experience": 2,
    "preferred_role_family": "LLM Engineer",
    "skills": {
        "python": 5,
        "transformers": 4,
        "llama": 3,
        "prompt-engineering": 5,
        "retrieval-augmented-generation": 5,
        "langchain": 4,
        "hugging-face": 4,
        "gpt": 4,
        "vector-databases": 4,
        "faiss": 3,
        "tokenization": 3,
        "natural-language-processing": 3,
        "fastapi": 4,
        "docker": 3,
        "ml-documentation": 4,
        "llamaindex": 3,
        "text-classification": 2,
    },
    "projects": [
        {
            "title": "Retrieval-augmented assistant",
            "description": "Built a RAG assistant over an internal corpus with chunking "
            "evaluation, a hallucination check, and a latency and cost budget "
            "per request.",
            "tech_stack": ["python", "langchain", "vector-databases", "fastapi"],
            "role": "Solo developer",
        }
    ],
    "education": [
        {
            "institution": "Example University",
            "degree": "BSc",
            "field_of_study": "Computer Science",
            "start_year": 2021,
            "end_year": 2025,
        }
    ],
}


def _profile_fields() -> dict:
    """The demo profile's fields, as a ``Profile`` constructor would take them."""
    spec = GUEST_SPEC
    return {
        "headline": spec["headline"],
        "career_goal": spec["career_goal"],
        "bio": spec["bio"],
        "location": spec["location"],
        "education_level": spec["education_level"],
        "years_experience": spec["years_experience"],
        "preferred_role_family": spec["preferred_role_family"],
    }


def ensure_guest_account(db: Session) -> User:
    """Get-or-create the guest account and its demo data. Idempotent.

    The password is a fresh random value on every creation, and it is never
    shown to anyone: the account is only ever entered through
    ``POST /api/auth/guest``, and ``/api/auth/login`` refuses the guest role
    outright. A leaked password would still be useless without the role
    check, and a random one means there is nothing to leak in the first
    place.
    """
    try:
        return _ensure_guest_account(db)
    except IntegrityError:
        # Two first-ever guest logins racing each other: both saw no account,
        # both inserted, one lost. Roll back and take the winner's row.
        db.rollback()
        user = get_user_by_email(db, GUEST_EMAIL)
        if user is None:  # pragma: no cover - the race above always leaves one
            raise
        return user


def _ensure_guest_account(db: Session) -> User:
    user = get_user_by_email(db, GUEST_EMAIL)

    if user is None:
        user = User(
            name=GUEST_NAME,
            email=GUEST_EMAIL,
            password_hash=hash_password(secrets.token_urlsafe(32)),
            role=UserRole.GUEST,
            is_active=True,
            is_verified=True,
        )
        db.add(user)
        db.flush()
        db.add(Profile(user_id=user.id, **_profile_fields()))
        audit_service.record(
            db,
            action="auth.guest_created",
            entity_type="auth",
            entity_id=GUEST_EMAIL,
            summary="Guest demo account created",
            actor=user,
        )
    else:
        # Repair drift: the row must stay a guest, active, and verified.
        user.role = UserRole.GUEST
        user.is_active = True
        user.is_verified = True
        if user.profile is None:
            db.add(Profile(user_id=user.id, **_profile_fields()))
        else:
            for field, value in _profile_fields().items():
                setattr(user.profile, field, value)

    _ensure_guest_skills(db, user)
    _ensure_guest_rows(db, user)
    db.commit()
    db.refresh(user)
    return user


def _ensure_guest_skills(db: Session, user: User) -> None:
    """Upsert the demo skills by (user, skill) — the safe half of the seed."""
    skills_by_slug = {skill.slug: skill for skill in db.scalars(select(Skill)).all()}
    for slug, proficiency in GUEST_SPEC["skills"].items():
        skill = skills_by_slug.get(slug)
        if skill is None:
            logger.warning("Skipping unknown skill slug %r for the guest account", slug)
            continue
        existing = db.get(UserSkill, (user.id, skill.id))
        if existing is None:
            db.add(
                UserSkill(
                    user_id=user.id,
                    skill_id=skill.id,
                    proficiency=int(proficiency),
                    source=SkillSource.MANUAL.value,
                    confirmed=True,
                )
            )
        else:
            existing.proficiency = int(proficiency)


def _ensure_guest_rows(db: Session, user: User) -> None:
    """Seed the demo project and education when the guest has none.

    Only when empty, deliberately: projects and education have no unique key
    to upsert on, so a wholesale replace on every guest login could duplicate
    them under concurrency. Seeding when empty still heals the demo after an
    admin wipes it, which is the case that matters.
    """
    if db.query(Project).filter(Project.user_id == user.id).count() == 0:
        for project in GUEST_SPEC["projects"]:
            db.add(
                Project(
                    user_id=user.id,
                    title=project["title"],
                    description=project["description"],
                    tech_stack=project["tech_stack"],
                    role=project.get("role"),
                    is_public=True,
                )
            )
    if db.query(EducationRecord).filter(EducationRecord.user_id == user.id).count() == 0:
        for record in GUEST_SPEC["education"]:
            db.add(EducationRecord(user_id=user.id, **record))
