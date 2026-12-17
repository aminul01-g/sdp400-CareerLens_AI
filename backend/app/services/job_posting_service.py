"""Job postings: the public board, saved jobs, applications, admin lifecycle.

The rules that matter, in one place:

* **Drafts are invisible.** The public board only ever returns
  ``published`` postings that have not passed their deadline. A draft,
  closed or archived posting requested by id is a 404 to an anonymous
  caller — the same anti-enumeration stance as ownership elsewhere.
* **Engagement is counted from rows.** Views/saves/applications are
  ``COUNT``\\ s over their own tables, computed per page of results in two
  queries, so the numbers an admin sees cannot drift from the records.
* **A match score is never invented.** It is the engine's stored
  compatibility from the user's latest recommendation run for the linked
  role, or — labelled as such — a weighted skill coverage computed from
  confirmed skills. Postings with no linked role have no score, and the
  UI renders nothing rather than a plausible-looking percentage.
* **Applying is idempotent.** One row per (user, posting); re-applying
  after a withdrawal reactivates it, so double-clicks and retries cannot
  create duplicate applications.
"""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from urllib.parse import urlparse

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, UnprocessableError
from app.models.job import JobRole, JobRoleSkill
from app.models.job_posting import (
    ApplicationMethod,
    ApplicationStatus,
    EmploymentType,
    JobApplication,
    JobPosting,
    JobPostingReport,
    JobView,
    PostingStatus,
    ReportStatus,
    SavedJob,
    WorkplaceType,
)
from app.models.recommendation import RecommendationResult, RecommendationRun
from app.models.skill import Skill
from app.models.user import User
from app.models.user_skill import UserSkill
from app.schemas.job import slugify
from app.schemas.job_posting import (
    ApplicationCreate,
    FacetCount,
    JobApplicationRead,
    JobPostingAdminSummary,
    JobPostingCreate,
    JobPostingRead,
    JobPostingSummary,
    JobPostingUpdate,
    MatchInfo,
    PostingFacets,
    PostingReportCreate,
    PostingReportRead,
    PostingReportUpdate,
    PostingTrust,
    TrustCheck,
)
from app.services import audit_service

logger = logging.getLogger("app.services.job_postings")

# Transparent posting checks. These are deterministic keyword / data checks,
# not a black-box fraud classifier. The UI shows every check and its detail.
SUSPICIOUS_PHRASES: tuple[str, ...] = (
    "registration fee",
    "processing fee",
    "training fee",
    "pay a fee",
    "wire transfer",
    "send money",
    "gift card",
    "application fee",
    "security deposit",
    "telegram interview",
    "whatsapp interview",
)
FRESHNESS_DAYS = 30


def _normalised_host(url: str | None) -> str:
    if not url:
        return ""
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().rstrip(".")
    return host[4:] if host.startswith("www.") else host


def build_trust(posting: JobPosting) -> PostingTrust:
    """Deterministic posting checks derived only from the posting's own data."""
    checks: list[TrustCheck] = []
    today = date.today()

    if posting.salary_min is not None or posting.salary_max is not None:
        checks.append(
            TrustCheck(
                key="salary_disclosure",
                label="Salary disclosure",
                status="pass",
                detail=f"Salary range disclosed in {posting.salary_currency} "
                f"({posting.salary_period.value}).",
            )
        )
    else:
        checks.append(
            TrustCheck(
                key="salary_disclosure",
                label="Salary disclosure",
                status="warn",
                detail="No salary range was disclosed for this posting.",
            )
        )

    if posting.application_deadline is None:
        checks.append(
            TrustCheck(
                key="deadline",
                label="Application deadline",
                status="unknown",
                detail="No application deadline is stated.",
            )
        )
    elif posting.application_deadline < today:
        checks.append(
            TrustCheck(
                key="deadline",
                label="Application deadline",
                status="warn",
                detail=f"The application deadline ({posting.application_deadline.isoformat()}) has passed.",
            )
        )
    else:
        checks.append(
            TrustCheck(
                key="deadline",
                label="Application deadline",
                status="pass",
                detail=f"Applications close on {posting.application_deadline.isoformat()}.",
            )
        )

    if posting.published_at is None:
        checks.append(
            TrustCheck(
                key="freshness",
                label="Posting freshness",
                status="unknown",
                detail="The posting has not been published yet, so freshness cannot be checked.",
            )
        )
    else:
        published = posting.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        age_days = max(0, (datetime.now(UTC) - published).days)
        if age_days <= FRESHNESS_DAYS:
            checks.append(
                TrustCheck(
                    key="freshness",
                    label="Posting freshness",
                    status="pass",
                    detail=f"Published {age_days} day(s) ago.",
                )
            )
        else:
            checks.append(
                TrustCheck(
                    key="freshness",
                    label="Posting freshness",
                    status="warn",
                    detail=f"Published {age_days} days ago; confirm the role is still open.",
                )
            )

    if posting.company_website:
        checks.append(
            TrustCheck(
                key="company_website",
                label="Company website",
                status="pass",
                detail=f"Company website provided: {_normalised_host(posting.company_website)}.",
            )
        )
    else:
        checks.append(
            TrustCheck(
                key="company_website",
                label="Company website",
                status="warn",
                detail="No company website was provided for verification.",
            )
        )

    if not posting.external_apply_url:
        checks.append(
            TrustCheck(
                key="application_destination",
                label="Application destination",
                status="pass",
                detail="Applications are collected inside CareerLens.",
            )
        )
    else:
        apply_host = _normalised_host(posting.external_apply_url)
        site_host = _normalised_host(posting.company_website)
        if not site_host:
            checks.append(
                TrustCheck(
                    key="application_destination",
                    label="Application destination",
                    status="unknown",
                    detail=f"External application link uses {apply_host}; "
                    "no company website is provided to compare against.",
                )
            )
        elif apply_host == site_host or apply_host.endswith(f".{site_host}"):
            checks.append(
                TrustCheck(
                    key="application_destination",
                    label="Application destination",
                    status="pass",
                    detail=f"Application link host ({apply_host}) matches the company website.",
                )
            )
        else:
            checks.append(
                TrustCheck(
                    key="application_destination",
                    label="Application destination",
                    status="warn",
                    detail=f"Application link host ({apply_host}) differs from the "
                    f"company website ({site_host}).",
                )
            )

    description_length = len(posting.description.strip())
    has_structure = bool(
        (posting.responsibilities or [])
        or (posting.requirements or [])
        or (posting.skills or [])
    )
    if description_length >= 200 and has_structure:
        checks.append(
            TrustCheck(
                key="description_detail",
                label="Description detail",
                status="pass",
                detail="The description is detailed and lists responsibilities, requirements or skills.",
            )
        )
    elif description_length < 200:
        checks.append(
            TrustCheck(
                key="description_detail",
                label="Description detail",
                status="warn",
                detail=f"The description is {description_length} characters; detailed postings "
                "are usually at least 200.",
            )
        )
    else:
        checks.append(
            TrustCheck(
                key="description_detail",
                label="Description detail",
                status="warn",
                detail="No responsibilities, requirements or skills were listed.",
            )
        )

    haystack = " ".join(
        [
            posting.title or "",
            posting.description or "",
            *[str(item) for item in (posting.responsibilities or [])],
            *[str(item) for item in (posting.requirements or [])],
            *[str(item) for item in (posting.skills or [])],
        ]
    ).casefold()
    found = [phrase for phrase in SUSPICIOUS_PHRASES if phrase in haystack]
    if found:
        checks.append(
            TrustCheck(
                key="suspicious_phrases",
                label="Common scam phrases",
                status="warn",
                detail="Potentially suspicious phrases found: "
                + ", ".join(f"'{phrase}'" for phrase in found)
                + ". Review carefully before applying.",
            )
        )
    else:
        checks.append(
            TrustCheck(
                key="suspicious_phrases",
                label="Common scam phrases",
                status="pass",
                detail="No common scam phrases were detected (deterministic keyword check only).",
            )
        )

    passed = sum(1 for check in checks if check.status == "pass")
    warnings = sum(1 for check in checks if check.status == "warn")
    unknown = sum(1 for check in checks if check.status == "unknown")
    return PostingTrust(
        checks=checks,
        passed=passed,
        warnings=warnings,
        unknown=unknown,
        summary=f"{passed} passed, {warnings} warning(s), {unknown} unknown.",
    )


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------
def _unique_slug(db: Session, title: str, *, exclude_id: int | None = None) -> str:
    slug = slugify(title)
    base = slug
    suffix = 2
    while True:
        stmt = select(JobPosting.id).where(JobPosting.slug == slug)
        if exclude_id is not None:
            stmt = stmt.where(JobPosting.id != exclude_id)
        if db.scalar(stmt) is None:
            return slug
        slug = f"{base}-{suffix}"
        suffix += 1


def get_posting(db: Session, posting_id: int) -> JobPosting:
    posting = db.get(JobPosting, posting_id)
    if posting is None:
        raise NotFoundError("That job posting does not exist.")
    return posting


def _is_live(posting: JobPosting) -> bool:
    return posting.status == PostingStatus.PUBLISHED and not posting.is_expired


def get_public_posting(db: Session, posting_id: int) -> JobPosting:
    """A posting anyone may see: published (even if since closed/expired
    with a badge), never a draft, pending-review, archived, or a closed
    posting that was never published in the first place."""
    posting = get_posting(db, posting_id)
    if posting.status in {
        PostingStatus.DRAFT,
        PostingStatus.PENDING_REVIEW,
        PostingStatus.ARCHIVED,
    }:
        raise NotFoundError("That job posting does not exist.")
    if posting.status == PostingStatus.CLOSED and posting.published_at is None:
        raise NotFoundError("That job posting does not exist.")
    return posting


def _engagement(db: Session, posting_ids: list[int]) -> dict[int, tuple[int, int, int]]:
    """(views, saves, applications) per posting, in three grouped queries."""
    if not posting_ids:
        return {}
    views = {
        pid: int(total)
        for pid, total in db.execute(
            select(JobView.job_posting_id, func.sum(JobView.view_count))
            .where(JobView.job_posting_id.in_(posting_ids))
            .group_by(JobView.job_posting_id)
        ).all()
    }
    saves = {
        pid: int(total)
        for pid, total in db.execute(
            select(SavedJob.job_posting_id, func.count())
            .where(SavedJob.job_posting_id.in_(posting_ids))
            .group_by(SavedJob.job_posting_id)
        ).all()
    }
    apps = {
        pid: int(total)
        for pid, total in db.execute(
            select(JobApplication.job_posting_id, func.count())
            .where(
                JobApplication.job_posting_id.in_(posting_ids),
                JobApplication.status != ApplicationStatus.WITHDRAWN,
            )
            .group_by(JobApplication.job_posting_id)
        ).all()
    }
    return {pid: (views.get(pid, 0), saves.get(pid, 0), apps.get(pid, 0)) for pid in posting_ids}


def _user_flags(
    db: Session, user: User | None, posting_ids: list[int]
) -> tuple[set[int], set[int]]:
    if user is None or not posting_ids:
        return set(), set()
    saved = set(
        db.scalars(
            select(SavedJob.job_posting_id).where(
                SavedJob.user_id == user.id,
                SavedJob.job_posting_id.in_(posting_ids),
            )
        ).all()
    )
    applied = set(
        db.scalars(
            select(JobApplication.job_posting_id).where(
                JobApplication.user_id == user.id,
                JobApplication.job_posting_id.in_(posting_ids),
                JobApplication.status != ApplicationStatus.WITHDRAWN,
            )
        ).all()
    )
    return saved, applied


def _skill_names(db: Session, skill_ids: list[int]) -> dict[int, str]:
    if not skill_ids:
        return {}
    rows = db.execute(select(Skill.id, Skill.name).where(Skill.id.in_(skill_ids))).all()
    result: dict[int, str] = {}
    for skill_id, name in rows:
        result[int(skill_id)] = str(name)
    return result


def match_for_posting(db: Session, user: User | None, posting: JobPosting) -> MatchInfo | None:
    """The explainable match, or ``None`` when there is nothing honest to show."""
    return _match_map(db, user, [posting]).get(posting.id)


def _match_map(db: Session, user: User | None, postings: list[JobPosting]) -> dict[int, MatchInfo]:
    if user is None:
        return {}
    role_ids = sorted({p.job_role_id for p in postings if p.job_role_id is not None})
    if not role_ids:
        return {}

    # 1. The engine's own stored verdict, from the user's most recent run
    #    that rated each role. This is the number on the recommendations
    #    screen, matched/missing breakdown included.
    latest: dict[int, RecommendationResult] = {}
    rows = db.execute(
        select(RecommendationResult, RecommendationRun.created_at)
        .join(RecommendationRun, RecommendationRun.id == RecommendationResult.run_id)
        .where(
            RecommendationRun.user_id == user.id,
            RecommendationResult.job_role_id.in_(role_ids),
        )
        .order_by(RecommendationRun.created_at.desc())
    ).all()
    for result, _created in rows:
        latest.setdefault(result.job_role_id, result)

    matches: dict[int, MatchInfo] = {}
    name_cache: dict[int, str] = {}

    def names(ids: list[int]) -> list[str]:
        missing = [i for i in ids if i not in name_cache]
        if missing:
            name_cache.update(_skill_names(db, missing))
        return [name_cache[i] for i in ids if i in name_cache]

    for posting in postings:
        role_id = posting.job_role_id
        if role_id is None:
            continue
        result = latest.get(role_id)
        if result is not None:
            matches[posting.id] = MatchInfo(
                score_pct=round(float(result.compatibility_score) * 100, 1),
                source="recommendation_run",
                matched_skills=names(list(result.matched_skill_ids or [])),
                missing_skills=names(list(result.missing_skill_ids or [])),
            )

    # 2. No run yet for the remaining roles: weighted coverage of confirmed
    #    skills against the role's requirement weights. Labelled honestly
    #    as coverage, not presented as the engine's compatibility score.
    uncovered_roles = [r for r in role_ids if r not in latest]
    if uncovered_roles:
        confirmed = set(
            db.scalars(
                select(UserSkill.skill_id).where(
                    UserSkill.user_id == user.id, UserSkill.confirmed.is_(True)
                )
            ).all()
        )
        req_rows = db.execute(
            select(JobRoleSkill, Skill.name)
            .join(Skill, Skill.id == JobRoleSkill.skill_id)
            .where(JobRoleSkill.job_role_id.in_(uncovered_roles))
            .order_by(JobRoleSkill.weight.desc())
        ).all()
        by_role: dict[int, list[tuple[int, str, Decimal]]] = {}
        for req, skill_name in req_rows:
            by_role.setdefault(req.job_role_id, []).append((req.skill_id, skill_name, req.weight))
        for posting in postings:
            if posting.id in matches or posting.job_role_id is None:
                continue
            reqs = by_role.get(posting.job_role_id, [])
            total_weight = sum((w for _sid, _n, w in reqs), Decimal("0"))
            if total_weight <= 0:
                continue
            matched = [(n, w) for sid, n, w in reqs if sid in confirmed]
            missing = [(n, w) for sid, n, w in reqs if sid not in confirmed]
            covered = sum((w for _n, w in matched), Decimal("0"))
            matches[posting.id] = MatchInfo(
                score_pct=round(float(covered / total_weight) * 100, 1),
                source="skill_coverage",
                matched_skills=[n for n, _w in matched],
                missing_skills=[n for n, _w in missing],
            )
    return matches


def _role_title(db: Session, posting: JobPosting) -> str | None:
    if posting.job_role_id is None:
        return None
    return db.scalar(select(JobRole.title).where(JobRole.id == posting.job_role_id))


def to_summary(
    db: Session,
    posting: JobPosting,
    *,
    user: User | None = None,
    match: MatchInfo | None = None,
    is_saved: bool = False,
    has_applied: bool = False,
    role_title: str | None = None,
) -> JobPostingSummary:
    return JobPostingSummary(
        id=posting.id,
        title=posting.title,
        slug=posting.slug,
        company_name=posting.company_name,
        company_logo_url=posting.company_logo_url,
        category=posting.category,
        location=posting.location,
        workplace_type=posting.workplace_type,
        employment_type=posting.employment_type,
        seniority=posting.seniority,
        salary_min=posting.salary_min,
        salary_max=posting.salary_max,
        salary_currency=posting.salary_currency,
        salary_period=posting.salary_period,
        application_deadline=posting.application_deadline,
        status=posting.status,
        is_featured=posting.is_featured,
        is_expired=posting.is_expired,
        has_external_apply=posting.external_apply_url is not None,
        job_role_id=posting.job_role_id,
        job_role_title=role_title if posting.job_role_id is not None else None,
        published_at=posting.published_at,
        created_at=posting.created_at,
        match=match,
        is_saved=is_saved,
        has_applied=has_applied,
    )


def to_read(db: Session, posting: JobPosting, *, user: User | None = None) -> JobPostingRead:
    saved, applied = _user_flags(db, user, [posting.id])
    summary = to_summary(
        db,
        posting,
        user=user,
        match=match_for_posting(db, user, posting),
        is_saved=posting.id in saved,
        has_applied=posting.id in applied,
        role_title=_role_title(db, posting),
    )
    return JobPostingRead(
        **summary.model_dump(),
        company_website=posting.company_website,
        description=posting.description,
        responsibilities=list(posting.responsibilities or []),
        requirements=list(posting.requirements or []),
        skills=list(posting.skills or []),
        external_apply_url=posting.external_apply_url,
        updated_at=posting.updated_at,
        trust=build_trust(posting),
    )


def to_admin_summary(
    db: Session,
    posting: JobPosting,
    *,
    engagement: tuple[int, int, int] = (0, 0, 0),
    role_title: str | None = None,
    employer_email: str | None = None,
) -> JobPostingAdminSummary:
    summary = to_summary(db, posting, role_title=role_title)
    views, saves, apps = engagement
    return JobPostingAdminSummary(
        **summary.model_dump(),
        views_count=views,
        saves_count=saves,
        applications_count=apps,
        updated_at=posting.updated_at,
        employer_id=posting.employer_id,
        employer_email=employer_email,
    )


def _role_titles(db: Session, postings: list[JobPosting]) -> dict[int, str]:
    role_ids = sorted({p.job_role_id for p in postings if p.job_role_id is not None})
    if not role_ids:
        return {}
    rows = db.execute(select(JobRole.id, JobRole.title).where(JobRole.id.in_(role_ids))).all()
    result2: dict[int, str] = {}
    for role_id, title in rows:
        result2[int(role_id)] = str(title)
    return result2


def _summaries(
    db: Session, postings: list[JobPosting], *, user: User | None
) -> list[JobPostingSummary]:
    matches = _match_map(db, user, postings)
    saved, applied = _user_flags(db, user, [p.id for p in postings])
    titles = _role_titles(db, postings)
    return [
        to_summary(
            db,
            p,
            user=user,
            match=matches.get(p.id),
            is_saved=p.id in saved,
            has_applied=p.id in applied,
            role_title=titles.get(p.job_role_id) if p.job_role_id else None,
        )
        for p in postings
    ]


# ---------------------------------------------------------------------------
# Public board
# ---------------------------------------------------------------------------
def list_public(
    db: Session,
    *,
    user: User | None = None,
    q: str | None = None,
    category: str | None = None,
    location: str | None = None,
    company: str | None = None,
    employment_type: EmploymentType | None = None,
    workplace_type: WorkplaceType | None = None,
    seniority: str | None = None,
    job_role_id: int | None = None,
    min_salary: Decimal | None = None,
    featured_only: bool = False,
    posted_within_days: int | None = None,
    sort: str = "newest",
    limit: int = 20,
    offset: int = 0,
) -> tuple[int, list[JobPostingSummary]]:
    today = date.today()
    conditions = [
        JobPosting.status == PostingStatus.PUBLISHED,
        or_(
            JobPosting.application_deadline.is_(None),
            JobPosting.application_deadline >= today,
        ),
    ]
    if category and category.strip():
        conditions.append(func.lower(JobPosting.category) == category.strip().lower())
    if location and location.strip():
        conditions.append(JobPosting.location.ilike(f"%{location.strip()}%"))
    if company and company.strip():
        conditions.append(JobPosting.company_name.ilike(f"%{company.strip()}%"))
    if employment_type is not None:
        conditions.append(JobPosting.employment_type == employment_type)
    if workplace_type is not None:
        conditions.append(JobPosting.workplace_type == workplace_type)
    if seniority and seniority.strip():
        conditions.append(
            func.lower(cast(JobPosting.seniority, String)) == seniority.strip().lower()
        )
    if job_role_id is not None:
        conditions.append(JobPosting.job_role_id == job_role_id)
    if min_salary is not None:
        # "Can pay at least X": a posting with no disclosed ceiling cannot
        # promise it, so it is excluded while this filter is on.
        conditions.append(
            and_(JobPosting.salary_max.is_not(None), JobPosting.salary_max >= min_salary)
        )
    if featured_only:
        conditions.append(JobPosting.is_featured.is_(True))
    if posted_within_days is not None and posted_within_days > 0:
        cutoff = datetime.now(UTC) - timedelta(days=posted_within_days)
        conditions.append(
            or_(
                JobPosting.published_at >= cutoff,
                and_(
                    JobPosting.published_at.is_(None),
                    JobPosting.created_at >= cutoff,
                ),
            )
        )
    if q and q.strip():
        needle = f"%{q.strip()}%"
        conditions.append(
            or_(
                JobPosting.title.ilike(needle),
                JobPosting.company_name.ilike(needle),
                JobPosting.location.ilike(needle),
                JobPosting.category.ilike(needle),
                JobPosting.description.ilike(needle),
                cast(JobPosting.skills, String).ilike(needle),
            )
        )

    ordered_sorts: dict[str, list] = {
        "newest": [
            JobPosting.is_featured.desc(),
            JobPosting.published_at.desc(),
            JobPosting.created_at.desc(),
            JobPosting.id.desc(),
        ],
        "deadline": [
            JobPosting.is_featured.desc(),
            JobPosting.application_deadline.asc().nulls_last(),
            JobPosting.published_at.desc(),
            JobPosting.id.desc(),
        ],
        "salary_high": [
            JobPosting.is_featured.desc(),
            JobPosting.salary_max.desc().nulls_last(),
            JobPosting.published_at.desc(),
            JobPosting.id.desc(),
        ],
    }

    if sort == "match" and user is not None:
        rows = list(db.scalars(select(JobPosting).where(*conditions)).all())
        summaries = _summaries(db, rows, user=user)
        summaries.sort(
            key=lambda s: (
                s.match.score_pct if s.match is not None else -1.0,
                s.published_at or s.created_at or datetime.min.replace(tzinfo=UTC),
            ),
            reverse=True,
        )
        return len(summaries), summaries[offset : offset + limit]

    total = int(db.scalar(select(func.count()).select_from(JobPosting).where(*conditions)) or 0)
    order = ordered_sorts.get(sort, ordered_sorts["newest"])
    rows = list(
        db.scalars(
            select(JobPosting).where(*conditions).order_by(*order).limit(limit).offset(offset)
        ).all()
    )
    return total, _summaries(db, rows, user=user)


def facets(db: Session) -> PostingFacets:
    today = date.today()
    live = and_(
        JobPosting.status == PostingStatus.PUBLISHED,
        or_(
            JobPosting.application_deadline.is_(None),
            JobPosting.application_deadline >= today,
        ),
    )

    def counts(column, extra=None):
        stmt = (
            select(column, func.count()).where(live).group_by(column).order_by(func.count().desc())
        )
        if extra is not None:
            stmt = stmt.where(extra)
        return [
            FacetCount(value=str(v), count=int(c))
            for v, c in db.execute(stmt).all()
            if v not in (None, "")
        ]

    return PostingFacets(
        categories=counts(JobPosting.category),
        locations=counts(JobPosting.location),
        employment_types=counts(JobPosting.employment_type),
        workplace_types=counts(JobPosting.workplace_type),
        companies=counts(JobPosting.company_name),
    )


def similar_public(
    db: Session, posting: JobPosting, *, user: User | None = None, limit: int = 4
) -> list[JobPostingSummary]:
    today = date.today()
    conditions = [
        JobPosting.id != posting.id,
        JobPosting.status == PostingStatus.PUBLISHED,
        or_(
            JobPosting.application_deadline.is_(None),
            JobPosting.application_deadline >= today,
        ),
    ]
    affinity = []
    if posting.job_role_id is not None:
        affinity.append(JobPosting.job_role_id == posting.job_role_id)
    if posting.category:
        affinity.append(func.lower(JobPosting.category) == posting.category.lower())
    if posting.company_name:
        affinity.append(func.lower(JobPosting.company_name) == posting.company_name.lower())
    if affinity:
        conditions.append(or_(*affinity))
    rows = list(
        db.scalars(
            select(JobPosting)
            .where(*conditions)
            .order_by(JobPosting.published_at.desc(), JobPosting.id.desc())
            .limit(limit)
        ).all()
    )
    return _summaries(db, rows, user=user)


# ---------------------------------------------------------------------------
# Saved / viewed / applied (signed-in user)
# ---------------------------------------------------------------------------
def record_view(db: Session, user: User, posting: JobPosting) -> None:
    existing = db.get(JobView, (user.id, posting.id))
    now = datetime.now(UTC)
    if existing is None:
        db.add(
            JobView(
                user_id=user.id,
                job_posting_id=posting.id,
                view_count=1,
                first_viewed_at=now,
                last_viewed_at=now,
            )
        )
    else:
        existing.view_count += 1
        existing.last_viewed_at = now
    db.commit()


def toggle_saved(db: Session, user: User, posting: JobPosting) -> bool:
    existing = db.get(SavedJob, (user.id, posting.id))
    if existing is not None:
        db.delete(existing)
        db.commit()
        return False
    db.add(SavedJob(user_id=user.id, job_posting_id=posting.id))
    db.commit()
    return True


def list_saved(
    db: Session, user: User, *, limit: int = 20, offset: int = 0
) -> tuple[int, list[JobPostingSummary]]:
    total = int(
        db.scalar(select(func.count()).select_from(SavedJob).where(SavedJob.user_id == user.id))
        or 0
    )
    rows = list(
        db.scalars(
            select(JobPosting)
            .join(SavedJob, SavedJob.job_posting_id == JobPosting.id)
            .where(SavedJob.user_id == user.id)
            .order_by(SavedJob.saved_at.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return total, _summaries(db, rows, user=user)


def recent_views(db: Session, user: User, *, limit: int = 5) -> list[JobPostingSummary]:
    rows = list(
        db.scalars(
            select(JobPosting)
            .join(JobView, JobView.job_posting_id == JobPosting.id)
            .where(
                JobView.user_id == user.id,
                JobPosting.status == PostingStatus.PUBLISHED,
            )
            .order_by(JobView.last_viewed_at.desc())
            .limit(limit)
        ).all()
    )
    return _summaries(db, rows, user=user)


def apply(
    db: Session, user: User, posting: JobPosting, payload: ApplicationCreate
) -> JobApplication:
    if posting.status == PostingStatus.PUBLISHED and posting.is_expired:
        raise ConflictError(
            "The application deadline for this posting has passed.",
            code="posting_expired",
        )
    if posting.status != PostingStatus.PUBLISHED:
        raise ConflictError(
            "This posting is not currently accepting applications.",
            code="posting_not_open",
        )
    method = payload.method
    if method is None:
        method = (
            ApplicationMethod.EXTERNAL if posting.external_apply_url else ApplicationMethod.INTERNAL
        )
    if method == ApplicationMethod.EXTERNAL and not posting.external_apply_url:
        raise UnprocessableError(
            "This posting has no external application link; apply internally instead.",
            code="no_external_apply_url",
        )

    existing = db.scalar(
        select(JobApplication).where(
            JobApplication.user_id == user.id,
            JobApplication.job_posting_id == posting.id,
        )
    )
    if existing is None:
        application = JobApplication(
            user_id=user.id,
            job_posting_id=posting.id,
            method=method,
            status=ApplicationStatus.APPLIED,
            cover_message=payload.cover_message,
            external_url=posting.external_apply_url
            if method == ApplicationMethod.EXTERNAL
            else None,
        )
        db.add(application)
        db.flush()
        application_id = application.id
    else:
        application = existing
        application.method = method
        application.status = ApplicationStatus.APPLIED
        if payload.cover_message is not None:
            application.cover_message = payload.cover_message
        application.external_url = (
            posting.external_apply_url if method == ApplicationMethod.EXTERNAL else None
        )
        application_id = application.id
    audit_service.record(
        db,
        action="job_application.submitted",
        entity_type="job_application",
        entity_id=application_id,
        summary=f"{user.email} applied to '{posting.title}' at {posting.company_name} ({method.value})",
        actor=user,
        changes={"method": method.value, "job_posting_id": posting.id},
    )
    db.commit()
    db.refresh(application)
    return application


def to_application_read(db: Session, application: JobApplication) -> JobApplicationRead:
    posting = db.get(JobPosting, application.job_posting_id)
    applicant = db.get(User, application.user_id)
    return JobApplicationRead(
        id=application.id,
        job_posting_id=application.job_posting_id,
        posting_title=posting.title if posting else "",
        company_name=posting.company_name if posting else "",
        posting_slug=posting.slug if posting else "",
        applicant_name=applicant.name if applicant else "",
        applicant_email=applicant.email if applicant else "",
        method=application.method,
        status=application.status,
        cover_message=application.cover_message,
        external_url=application.external_url,
        application_deadline=posting.application_deadline if posting else None,
        created_at=application.created_at,
        updated_at=application.updated_at,
    )


def list_applications(
    db: Session, user: User, *, limit: int = 20, offset: int = 0
) -> tuple[int, list[JobApplicationRead]]:
    total = int(
        db.scalar(
            select(func.count())
            .select_from(JobApplication)
            .where(JobApplication.user_id == user.id)
        )
        or 0
    )
    rows = list(
        db.scalars(
            select(JobApplication)
            .where(JobApplication.user_id == user.id)
            .order_by(JobApplication.created_at.desc(), JobApplication.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return total, [to_application_read(db, a) for a in rows]


def withdraw_application(db: Session, user: User, application_id: int) -> JobApplicationRead:
    application = db.scalar(
        select(JobApplication).where(
            JobApplication.id == application_id,
            JobApplication.user_id == user.id,
        )
    )
    if application is None:
        raise NotFoundError("That application does not exist.")
    if application.status == ApplicationStatus.WITHDRAWN:
        return to_application_read(db, application)
    application.status = ApplicationStatus.WITHDRAWN
    audit_service.record(
        db,
        action="job_application.withdrawn",
        entity_type="job_application",
        entity_id=application.id,
        summary=f"{user.email} withdrew an application",
        actor=user,
        changes={"job_posting_id": application.job_posting_id},
    )
    db.commit()
    db.refresh(application)
    return to_application_read(db, application)


# ---------------------------------------------------------------------------
# Admin lifecycle
# ---------------------------------------------------------------------------
def _validate_role_link(db: Session, job_role_id: int | None) -> None:
    if job_role_id is not None and db.get(JobRole, job_role_id) is None:
        raise UnprocessableError(
            f"Unknown job_role_id {job_role_id}. Link the posting to an existing role.",
            code="unknown_job_role",
        )


def create_posting(
    db: Session,
    payload: JobPostingCreate,
    *,
    actor: User | None = None,
    employer: User | None = None,
) -> JobPostingRead:
    _validate_role_link(db, payload.job_role_id)
    category = payload.category
    if not category and payload.job_role_id is not None:
        role = db.get(JobRole, payload.job_role_id)
        category = role.family if role else ""
    status = PostingStatus.PENDING_REVIEW if employer is not None else PostingStatus.DRAFT
    posting = JobPosting(
        title=payload.title,
        slug=_unique_slug(db, f"{payload.company_name} {payload.title}"),
        company_name=payload.company_name,
        company_logo_url=payload.company_logo_url,
        company_website=payload.company_website,
        job_role_id=payload.job_role_id,
        category=category,
        location=payload.location,
        workplace_type=payload.workplace_type,
        employment_type=payload.employment_type,
        seniority=payload.seniority,
        description=payload.description,
        responsibilities=payload.responsibilities,
        requirements=payload.requirements,
        skills=payload.skills,
        salary_min=payload.salary_min,
        salary_max=payload.salary_max,
        salary_currency=payload.salary_currency,
        salary_period=payload.salary_period,
        external_apply_url=payload.external_apply_url,
        application_deadline=payload.application_deadline,
        status=status,
        # Employers never self-feature a posting.
        is_featured=False if employer is not None else payload.is_featured,
        created_by_id=actor.id if actor else None,
        employer_id=employer.id if employer is not None else None,
    )
    db.add(posting)
    db.flush()
    audit_service.record(
        db,
        action="job_posting.created",
        entity_type="job_posting",
        entity_id=posting.id,
        summary=f"Created {status.value.replace('_', ' ')} posting '{posting.title}' "
        f"at {posting.company_name}",
        actor=actor,
        changes={
            "title": posting.title,
            "company": posting.company_name,
            "status": status.value,
        },
    )
    db.commit()
    db.refresh(posting)
    logger.info("Created job posting id=%s slug=%s", posting.id, posting.slug)
    return to_read(db, posting)


def update_posting(
    db: Session,
    posting_id: int,
    payload: JobPostingUpdate,
    *,
    actor: User | None = None,
    employer: User | None = None,
) -> JobPostingRead:
    posting = get_posting(db, posting_id)
    if employer is not None and posting.employer_id != employer.id:
        raise NotFoundError("That job posting does not exist.")
    changes = payload.model_dump(exclude_unset=True)
    if employer is not None:
        # Employers cannot feature their own posting; editing a submitted or
        # published posting sends it back for review.
        changes.pop("is_featured", None)
    if not changes:
        return to_read(db, posting)
    if "job_role_id" in changes:
        _validate_role_link(db, changes["job_role_id"])
    if (posting.salary_min is not None or "salary_min" in changes) and (
        posting.salary_max is not None or "salary_max" in changes
    ):
        new_min = changes.get("salary_min", posting.salary_min)
        new_max = changes.get("salary_max", posting.salary_max)
        if new_min is not None and new_max is not None and new_min > new_max:
            raise UnprocessableError(
                "salary_min must not exceed salary_max.", code="salary_range_inverted"
            )
    before = {field: getattr(posting, field, None) for field in changes}
    for field, value in changes.items():
        setattr(posting, field, value)
    if "title" in changes or "company_name" in changes:
        posting.slug = _unique_slug(
            db, f"{posting.company_name} {posting.title}", exclude_id=posting.id
        )
    if employer is not None:
        posting.status = PostingStatus.PENDING_REVIEW
        posting.published_at = None
    audit_service.record(
        db,
        action="job_posting.updated",
        entity_type="job_posting",
        entity_id=posting.id,
        summary=(
            f"Updated posting '{posting.title}' and submitted it for review"
            if employer is not None
            else f"Updated posting '{posting.title}'"
        ),
        actor=actor,
        changes={
            "before": {k: str(v) for k, v in before.items()},
            "after": {k: str(v) for k, v in changes.items()},
        },
    )
    db.commit()
    db.refresh(posting)
    return to_read(db, posting)


def get_employer_posting(db: Session, employer: User, posting_id: int) -> JobPosting:
    """Ownership is scoped in the query; another employer's posting is a 404."""
    posting = db.scalar(
        select(JobPosting).where(
            JobPosting.id == posting_id, JobPosting.employer_id == employer.id
        )
    )
    if posting is None:
        raise NotFoundError("That job posting does not exist.")
    return posting


def list_employer_postings(
    db: Session,
    employer: User,
    *,
    status: PostingStatus | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[int, list[JobPostingAdminSummary]]:
    return list_admin(
        db,
        employer_id=employer.id,
        status=status,
        limit=limit,
        offset=offset,
    )


def close_employer_posting(
    db: Session, employer: User, posting_id: int
) -> JobPostingRead:
    posting = get_employer_posting(db, employer, posting_id)
    return set_status(db, posting.id, PostingStatus.CLOSED, actor=employer)


def delete_employer_posting(db: Session, employer: User, posting_id: int) -> None:
    posting = get_employer_posting(db, employer, posting_id)
    delete_posting(db, posting.id, actor=employer)


def list_employer_posting_applications(
    db: Session,
    employer: User,
    posting_id: int,
    *,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[JobApplicationRead]]:
    posting = get_employer_posting(db, employer, posting_id)
    return list_posting_applications(db, posting.id, limit=limit, offset=offset)


def set_employer_application_status(
    db: Session,
    employer: User,
    application_id: int,
    status: ApplicationStatus,
) -> JobApplicationRead:
    application = db.scalar(
        select(JobApplication)
        .join(JobPosting, JobPosting.id == JobApplication.job_posting_id)
        .where(
            JobApplication.id == application_id,
            JobPosting.employer_id == employer.id,
        )
    )
    if application is None:
        raise NotFoundError("That application does not exist.")
    return set_application_status(db, application.id, status, actor=employer)


def set_status(
    db: Session, posting_id: int, target: PostingStatus, *, actor: User | None = None
) -> JobPostingRead:
    posting = get_posting(db, posting_id)
    was_published = posting.status == PostingStatus.PUBLISHED
    if target == PostingStatus.PUBLISHED:
        if posting.is_expired:
            raise UnprocessableError(
                "This posting's application deadline has already passed. "
                "Extend the deadline before publishing.",
                code="deadline_passed",
            )
        posting.published_at = datetime.now(UTC)
    posting.status = target
    audit_service.record(
        db,
        action="job_posting.status_changed",
        entity_type="job_posting",
        entity_id=posting.id,
        summary=f"Posting '{posting.title}' moved to {target.value}",
        actor=actor,
        changes={"status": target.value},
    )
    db.commit()
    db.refresh(posting)
    if target == PostingStatus.PUBLISHED and not was_published:
        # After the commit, on purpose: an alert failure must never fail a
        # publish, and last_notified_at advancing is its own transaction.
        from app.services import tracker_service

        tracker_service.notify_new_posting(db, posting)
    return to_read(db, posting)


def delete_posting(db: Session, posting_id: int, *, actor: User | None = None) -> None:
    posting = get_posting(db, posting_id)
    applications = int(
        db.scalar(
            select(func.count())
            .select_from(JobApplication)
            .where(JobApplication.job_posting_id == posting.id)
        )
        or 0
    )
    if applications:
        raise ConflictError(
            f"'{posting.title}' has {applications} application record(s). "
            "Archive it instead of deleting it, so applicants keep their history.",
            code="posting_in_use",
        )
    audit_service.record(
        db,
        action="job_posting.deleted",
        entity_type="job_posting",
        entity_id=posting.id,
        summary=f"Deleted posting '{posting.title}'",
        actor=actor,
        changes={"title": posting.title, "company": posting.company_name},
    )
    db.delete(posting)
    db.commit()


def list_admin(
    db: Session,
    *,
    q: str | None = None,
    status: PostingStatus | None = None,
    category: str | None = None,
    company: str | None = None,
    featured_only: bool = False,
    employer_id: int | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[int, list[JobPostingAdminSummary]]:
    conditions = []
    if status is not None:
        conditions.append(JobPosting.status == status)
    if category and category.strip():
        conditions.append(func.lower(JobPosting.category) == category.strip().lower())
    if company and company.strip():
        conditions.append(JobPosting.company_name.ilike(f"%{company.strip()}%"))
    if featured_only:
        conditions.append(JobPosting.is_featured.is_(True))
    if employer_id is not None:
        conditions.append(JobPosting.employer_id == employer_id)
    if q and q.strip():
        needle = f"%{q.strip()}%"
        conditions.append(
            or_(
                JobPosting.title.ilike(needle),
                JobPosting.company_name.ilike(needle),
                JobPosting.location.ilike(needle),
                JobPosting.slug.ilike(needle),
            )
        )
    total = int(db.scalar(select(func.count()).select_from(JobPosting).where(*conditions)) or 0)
    rows = list(
        db.scalars(
            select(JobPosting)
            .where(*conditions)
            .order_by(JobPosting.updated_at.desc(), JobPosting.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    engagement = _engagement(db, [r.id for r in rows])
    titles = _role_titles(db, rows)
    employer_ids = sorted({r.employer_id for r in rows if r.employer_id is not None})
    employer_emails: dict[int, str] = {}
    if employer_ids:
        employer_emails = {
            int(uid): str(email)
            for uid, email in db.execute(
                select(User.id, User.email).where(User.id.in_(employer_ids))
            ).all()
        }
    return total, [
        to_admin_summary(
            db,
            r,
            engagement=engagement.get(r.id, (0, 0, 0)),
            role_title=titles.get(r.job_role_id) if r.job_role_id else None,
            employer_email=employer_emails.get(r.employer_id) if r.employer_id else None,
        )
        for r in rows
    ]


def list_posting_applications(
    db: Session, posting_id: int, *, limit: int = 50, offset: int = 0
) -> tuple[int, list[JobApplicationRead]]:
    get_posting(db, posting_id)
    total = int(
        db.scalar(
            select(func.count())
            .select_from(JobApplication)
            .where(JobApplication.job_posting_id == posting_id)
        )
        or 0
    )
    rows = list(
        db.scalars(
            select(JobApplication)
            .where(JobApplication.job_posting_id == posting_id)
            .order_by(JobApplication.created_at.desc(), JobApplication.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return total, [to_application_read(db, a) for a in rows]


def set_application_status(
    db: Session, application_id: int, status: ApplicationStatus, *, actor: User | None = None
) -> JobApplicationRead:
    application = db.get(JobApplication, application_id)
    if application is None:
        raise NotFoundError("That application does not exist.")
    previous = application.status
    application.status = status
    audit_service.record(
        db,
        action="job_application.status_changed",
        entity_type="job_application",
        entity_id=application.id,
        summary=f"Application {application.id} moved from {previous.value} to {status.value}",
        actor=actor,
        changes={"before": previous.value, "after": status.value},
    )
    db.commit()
    db.refresh(application)
    return to_application_read(db, application)


def admin_stats(db: Session) -> dict[str, int]:
    """Board-wide numbers for the admin overview strip."""
    today = date.today()
    live = and_(
        JobPosting.status == PostingStatus.PUBLISHED,
        or_(
            JobPosting.application_deadline.is_(None),
            JobPosting.application_deadline >= today,
        ),
    )
    counts: dict[str, int] = {}
    for key, value in db.execute(
        select(JobPosting.status, func.count()).group_by(JobPosting.status)
    ).all():
        counts[key.value if isinstance(key, PostingStatus) else str(key)] = int(value)
    return {
        "published_postings": int(
            db.scalar(select(func.count()).select_from(JobPosting).where(live)) or 0
        ),
        "draft_postings": int(counts.get(PostingStatus.DRAFT.value, 0)),
        "pending_review_postings": int(counts.get(PostingStatus.PENDING_REVIEW.value, 0)),
        "closed_postings": int(counts.get(PostingStatus.CLOSED.value, 0)),
        "archived_postings": int(counts.get(PostingStatus.ARCHIVED.value, 0)),
        "applications_total": int(
            db.scalar(
                select(func.count())
                .select_from(JobApplication)
                .where(JobApplication.status != ApplicationStatus.WITHDRAWN)
            )
            or 0
        ),
        "saves_total": int(db.scalar(select(func.count()).select_from(SavedJob)) or 0),
        "views_total": int(db.scalar(select(func.sum(JobView.view_count))) or 0),
        "open_reports": int(
            db.scalar(
                select(func.count())
                .select_from(JobPostingReport)
                .where(
                    JobPostingReport.status.in_(
                        [ReportStatus.OPEN, ReportStatus.REVIEWING]
                    )
                )
            )
            or 0
        ),
    }


# ---------------------------------------------------------------------------
# Posting trust reports and moderation
# ---------------------------------------------------------------------------
def _report_to_read(db: Session, report: JobPostingReport) -> PostingReportRead:
    posting = db.get(JobPosting, report.job_posting_id)
    reporter = db.get(User, report.reporter_id) if report.reporter_id else None
    return PostingReportRead(
        id=report.id,
        job_posting_id=report.job_posting_id,
        posting_title=posting.title if posting else "",
        company_name=posting.company_name if posting else "",
        posting_slug=posting.slug if posting else "",
        reporter_id=report.reporter_id,
        reporter_name=reporter.name if reporter else "",
        reporter_email=reporter.email if reporter else "",
        reason=report.reason,
        details=report.details,
        status=report.status,
        resolution_note=report.resolution_note,
        reviewed_by_id=report.reviewed_by_id,
        reviewed_at=report.reviewed_at,
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def create_report(
    db: Session, user: User, posting: JobPosting, payload: PostingReportCreate
) -> PostingReportRead:
    existing = db.scalar(
        select(JobPostingReport).where(
            JobPostingReport.reporter_id == user.id,
            JobPostingReport.job_posting_id == posting.id,
        )
    )
    if existing is not None:
        raise ConflictError(
            "You have already reported this posting; it is in the moderation queue.",
            code="report_exists",
        )
    report = JobPostingReport(
        job_posting_id=posting.id,
        reporter_id=user.id,
        reason=payload.reason,
        details=payload.details,
        status=ReportStatus.OPEN,
    )
    db.add(report)
    db.flush()
    audit_service.record(
        db,
        action="job_posting.reported",
        entity_type="job_posting_report",
        entity_id=report.id,
        summary=f"{user.email} reported '{posting.title}' ({payload.reason.value})",
        actor=user,
        changes={"job_posting_id": posting.id, "reason": payload.reason.value},
    )
    db.commit()
    db.refresh(report)
    return _report_to_read(db, report)


def list_reports(
    db: Session,
    *,
    status: ReportStatus | None = None,
    posting_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[int, list[PostingReportRead]]:
    conditions = []
    if status is not None:
        conditions.append(JobPostingReport.status == status)
    if posting_id is not None:
        conditions.append(JobPostingReport.job_posting_id == posting_id)
    total = int(
        db.scalar(select(func.count()).select_from(JobPostingReport).where(*conditions)) or 0
    )
    rows = list(
        db.scalars(
            select(JobPostingReport)
            .where(*conditions)
            .order_by(JobPostingReport.created_at.desc(), JobPostingReport.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return total, [_report_to_read(db, report) for report in rows]


def update_report(
    db: Session,
    report_id: int,
    payload: PostingReportUpdate,
    *,
    actor: User,
) -> PostingReportRead:
    report = db.get(JobPostingReport, report_id)
    if report is None:
        raise NotFoundError("That report does not exist.")
    previous = report.status
    report.status = payload.status
    report.resolution_note = payload.resolution_note
    report.reviewed_by_id = actor.id
    if payload.status in {ReportStatus.RESOLVED, ReportStatus.DISMISSED}:
        report.reviewed_at = datetime.now(UTC)
    else:
        report.reviewed_at = None
    audit_service.record(
        db,
        action="job_posting_report.updated",
        entity_type="job_posting_report",
        entity_id=report.id,
        summary=f"Report {report.id} moved from {previous.value} to {payload.status.value}",
        actor=actor,
        changes={"before": previous.value, "after": payload.status.value},
    )
    db.commit()
    db.refresh(report)
    return _report_to_read(db, report)
