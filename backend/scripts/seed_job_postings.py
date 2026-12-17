"""Seed a small set of sample *published* job postings.

Run:  python -m scripts.seed_job_postings

These are demonstration vacancies for a fresh install so the board at
``/jobs`` is not empty on first run: realistic postings at fictional
employers, each linked (where the title matches) to a knowledge-base
``JobRole`` so signed-in visitors see an explainable match score. The
external apply URLs point at ``example.com`` paths — replace or delete
these postings in the admin panel before any real use.

Idempotent by slug: a posting whose slug already exists is left exactly
as an administrator may have edited it.
"""

from __future__ import annotations

import logging
import sys
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import session_scope
from app.models.job import JobRole
from app.models.job_posting import (
    EmploymentType,
    JobPosting,
    PostingStatus,
    SalaryPeriod,
    WorkplaceType,
)
from app.schemas.job import slugify

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
logger = logging.getLogger("seed_job_postings")

# (title, company, location, workplace, employment, role title or None,
#  salary_min, salary_max, currency, skills, featured, days_to_deadline)
SAMPLES: list[tuple] = [
    (
        "Machine Learning Engineer",
        "Dhaka Data Labs",
        "Dhaka",
        WorkplaceType.HYBRID,
        EmploymentType.FULL_TIME,
        "Machine Learning Engineer",
        Decimal("110000"), Decimal("160000"), "BDT",
        ["Python", "PyTorch", "Docker", "FastAPI"],
        True, 45,
    ),
    (
        "Data Scientist",
        "Delta Retail Analytics",
        "Dhaka",
        WorkplaceType.REMOTE,
        EmploymentType.FULL_TIME,
        "Data Scientist",
        Decimal("90000"), Decimal("140000"), "BDT",
        ["Python", "SQL", "Scikit-learn", "Pandas"],
        True, 30,
    ),
    (
        "Frontend Engineer (React)",
        "Studio Fern",
        "Remote (Bangladesh)",
        WorkplaceType.REMOTE,
        EmploymentType.CONTRACT,
        "Frontend Engineer",
        Decimal("70000"), Decimal("110000"), "BDT",
        ["TypeScript", "React", "Tailwind CSS"],
        False, 21,
    ),
    (
        "MLOps Engineer",
        "CloudBridge BD",
        "Dhaka",
        WorkplaceType.HYBRID,
        EmploymentType.FULL_TIME,
        "MLOps Engineer",
        Decimal("130000"), Decimal("190000"), "BDT",
        ["Kubernetes", "Docker", "AWS", "CI/CD"],
        False, 60,
    ),
    (
        "Data Analyst Intern",
        "Dhaka Data Labs",
        "Dhaka",
        WorkplaceType.ON_SITE,
        EmploymentType.INTERNSHIP,
        "Data Analyst",
        Decimal("25000"), Decimal("40000"), "BDT",
        ["SQL", "Excel", "Python"],
        False, 14,
    ),
    (
        "NLP Engineer",
        "BanglaAI",
        "Remote (Bangladesh)",
        WorkplaceType.REMOTE,
        EmploymentType.FULL_TIME,
        "NLP Engineer",
        Decimal("120000"), Decimal("180000"), "BDT",
        ["Python", "Transformers", "Hugging Face"],
        False, 38,
    ),
    (
        "Accountant",
        "Padma Textiles Ltd.",
        "Gazipur",
        WorkplaceType.ON_SITE,
        EmploymentType.FULL_TIME,
        "Accountant",
        Decimal("50000"), Decimal("80000"), "BDT",
        ["Accounting", "Excel", "Tally"],
        False, 25,
    ),
    (
        "Product Manager, AI Platform",
        "CloudBridge BD",
        "Dhaka",
        WorkplaceType.HYBRID,
        EmploymentType.FULL_TIME,
        "Machine Learning Product Manager",
        None, None, "BDT",
        ["Roadmapping", "Stakeholders", "Analytics"],
        False, 50,
    ),
]


def seed(db: Session) -> tuple[int, int]:
    created = 0
    skipped = 0
    now = datetime.now(UTC)
    for (
        title,
        company,
        location,
        workplace,
        employment,
        role_title,
        salary_min,
        salary_max,
        currency,
        skills,
        featured,
        days_left,
    ) in SAMPLES:
        slug = slugify(f"{company} {title}")
        if db.scalar(select(JobPosting.id).where(JobPosting.slug == slug)) is not None:
            skipped += 1
            continue
        role = None
        category = ""
        if role_title:
            role = db.scalar(select(JobRole).where(JobRole.title == role_title))
            if role is not None:
                category = role.family
        db.add(
            JobPosting(
                title=title,
                slug=slug,
                company_name=company,
                job_role_id=role.id if role else None,
                category=category,
                location=location,
                workplace_type=workplace,
                employment_type=employment,
                description=(
                    f"{company} is hiring a {title} in {location}. "
                    "You will work with a small, experienced team shipping "
                    "real product to real users, with mentorship and a "
                    "clear growth path. (Sample posting seeded for "
                    "demonstration — edit or archive it in the admin panel.)"
                ),
                responsibilities=[
                    "Deliver core features end to end",
                    "Write tests and review peers' code",
                    "Document decisions and learnings",
                ],
                requirements=[
                    "Strong fundamentals in the listed skills",
                    "A portfolio project or equivalent evidence of work",
                ],
                skills=skills,
                salary_min=salary_min,
                salary_max=salary_max,
                salary_currency=currency,
                salary_period=SalaryPeriod.MONTHLY,
                external_apply_url=f"https://example.com/careers/{slug}",
                application_deadline=date.today() + timedelta(days=days_left),
                status=PostingStatus.PUBLISHED,
                is_featured=featured,
                published_at=now,
            )
        )
        created += 1
    db.commit()
    return created, skipped


def main() -> int:
    logger.info("Seeding sample job postings")
    with session_scope() as db:
        created, skipped = seed(db)
    print(f"Job postings: {created} created, {skipped} already present")
    return 0


if __name__ == "__main__":
    sys.exit(main())
