"""The personal job tracker and saved-search alerts.

Two rules carry over from the board module:

* **Ownership is scoped in the query.** Another user's entry or search id is
  a 404, not a 403 — the same anti-enumeration stance as everywhere else.
* **A posting is copied, not referenced, into the pipeline.** Title/company/
  location/url are snapshotted at track time (``job_posting_id`` keeps the
  link for navigation), so an admin edit cannot rewrite the seeker's record
  of the job they decided to chase.

Alerts are deliberately modest and honest about it: this module ships no
in-process scheduler, so a saved search is checked (a) when a posting is newly
published — matching searches with ``email_alerts`` on are mailed, once per
search because ``last_notified_at`` advances — (b) on demand, when the jobs
page asks for current matches, and (c) by the catch-up sweep
(``dispatch_due_alerts``), which an operator can schedule as a cron job to
retry deliveries the publish hook could not make. The mail transport never
raises (see ``mail_service``), and notification runs *after* the publish
commit, so an alert failure can never fail a publish.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, date, datetime

from sqlalchemy import String, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, UnprocessableError
from app.models.job import JobRole
from app.models.job_posting import JobPosting, PostingStatus
from app.models.tracker import JobTrackerEntry, SavedSearch, TrackerStage
from app.models.user import User
from app.schemas.job_posting import JobPostingSummary
from app.schemas.tracker import (
    RateMetric,
    SavedSearchCreate,
    SavedSearchRead,
    SavedSearchWithMatches,
    StageCount,
    TrackerAnalytics,
    TrackerEntryCreate,
    TrackerEntryRead,
    TrackerEntryUpdate,
    TrackerFollowUp,
    TrackerStaleEntry,
)
from app.services import job_posting_service, mail_service

logger = logging.getLogger("app.services.tracker")

STALE_THRESHOLD_DAYS = 14
_TERMINAL_STAGES = {
    TrackerStage.ACCEPTED,
    TrackerStage.REJECTED,
    TrackerStage.WITHDRAWN,
}
_SUBMITTED_STAGES = {
    TrackerStage.APPLIED,
    TrackerStage.INTERVIEWING,
    TrackerStage.OFFER,
    TrackerStage.ACCEPTED,
    TrackerStage.REJECTED,
}
_OUTCOME_STAGES = {
    TrackerStage.INTERVIEWING,
    TrackerStage.OFFER,
    TrackerStage.ACCEPTED,
    TrackerStage.REJECTED,
}
_INTERVIEW_STAGES = {
    TrackerStage.INTERVIEWING,
    TrackerStage.OFFER,
    TrackerStage.ACCEPTED,
}
_OFFER_STAGES = {TrackerStage.OFFER, TrackerStage.ACCEPTED}
_STALE_STAGES = {
    TrackerStage.APPLIED,
    TrackerStage.INTERVIEWING,
    TrackerStage.OFFER,
}


# ---------------------------------------------------------------------------
# Tracker entries
# ---------------------------------------------------------------------------
def _to_read(entry: JobTrackerEntry) -> TrackerEntryRead:
    return TrackerEntryRead(
        id=entry.id,
        job_posting_id=entry.job_posting_id,
        title=entry.title,
        company_name=entry.company_name,
        location=entry.location,
        url=entry.url,
        stage=entry.stage,
        notes=entry.notes or "",
        contact_name=entry.contact_name,
        contact_email=entry.contact_email,
        follow_up_date=entry.follow_up_date,
        applied_at=entry.applied_at,
        has_tailored_resume=bool(entry.tailored_resume),
        has_cover_letter=bool(entry.cover_letter),
        created_at=entry.created_at,
        updated_at=entry.updated_at,
    )


def get_entry(db: Session, user: User, entry_id: int) -> JobTrackerEntry:
    entry = db.scalar(
        select(JobTrackerEntry).where(
            JobTrackerEntry.id == entry_id, JobTrackerEntry.user_id == user.id
        )
    )
    if entry is None:
        raise NotFoundError("That tracked job does not exist.")
    return entry


def find_entry_for_posting(db: Session, user: User, posting_id: int) -> JobTrackerEntry | None:
    """The user's existing tracker row for one board posting, if any."""
    return db.scalar(
        select(JobTrackerEntry).where(
            JobTrackerEntry.user_id == user.id,
            JobTrackerEntry.job_posting_id == posting_id,
        )
    )


def create_entry(db: Session, user: User, payload: TrackerEntryCreate) -> TrackerEntryRead:
    """Create a tracker row from a posting snapshot or from raw fields."""
    title = payload.title
    company = payload.company_name
    location = payload.location
    url = payload.url

    if payload.job_posting_id is not None:
        posting = job_posting_service.get_public_posting(db, payload.job_posting_id)
        existing = find_entry_for_posting(db, user, posting.id)
        if existing is not None and payload.stage == TrackerStage.BOOKMARKED:
            # Tracking the same posting twice is not an error to shout about:
            # hand back the row that already exists (idempotent double-click).
            return _to_read(existing)
        title = title or posting.title
        company = company or posting.company_name
        location = location or posting.location
        url = url or posting.external_apply_url

    if not title or not company:
        raise UnprocessableError(
            "A tracked job needs a title and a company — or a job_posting_id " "to copy them from.",
            code="tracker_missing_title_or_company",
            errors=[
                {
                    "field": "title/company_name",
                    "message": "Provide title and company_name, or job_posting_id.",
                }
            ],
        )

    entry = JobTrackerEntry(
        user_id=user.id,
        job_posting_id=payload.job_posting_id,
        title=title[:160],
        company_name=company[:160],
        location=location[:160] if location else None,
        url=url,
        stage=payload.stage,
        notes=payload.notes or "",
        contact_name=payload.contact_name,
        contact_email=payload.contact_email,
        follow_up_date=payload.follow_up_date,
        applied_at=payload.applied_at
        or (date.today() if payload.stage == TrackerStage.APPLIED else None),
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    logger.info("Tracked job id=%s for user=%s", entry.id, user.id)
    return _to_read(entry)


def list_entries(
    db: Session,
    user: User,
    *,
    stage: TrackerStage | None = None,
    due_first: bool = True,
) -> list[TrackerEntryRead]:
    """The caller's pipeline. Follow-ups due soonest come first by default."""
    stmt = select(JobTrackerEntry).where(JobTrackerEntry.user_id == user.id)
    if stage is not None:
        stmt = stmt.where(JobTrackerEntry.stage == stage)
    if due_first:
        stmt = stmt.order_by(
            JobTrackerEntry.follow_up_date.asc().nulls_last(),
            JobTrackerEntry.updated_at.desc(),
            JobTrackerEntry.id.desc(),
        )
    else:
        stmt = stmt.order_by(JobTrackerEntry.updated_at.desc(), JobTrackerEntry.id.desc())
    return [_to_read(entry) for entry in db.scalars(stmt).all()]


def update_entry(
    db: Session, user: User, entry_id: int, payload: TrackerEntryUpdate
) -> TrackerEntryRead:
    entry = get_entry(db, user, entry_id)
    changes = payload.model_dump(exclude_unset=True)
    for field_name, value in changes.items():
        if field_name in {"title", "company_name"} and value is not None and not str(value).strip():
            raise UnprocessableError(f"{field_name} must not be blank.", code="tracker_blank_field")
        setattr(entry, field_name, value)
    if entry.stage == TrackerStage.APPLIED and entry.applied_at is None and "stage" in changes:
        entry.applied_at = date.today()
    db.commit()
    db.refresh(entry)
    return _to_read(entry)


def delete_entry(db: Session, user: User, entry_id: int) -> None:
    entry = get_entry(db, user, entry_id)
    db.delete(entry)
    db.commit()


# ---------------------------------------------------------------------------
# Application analytics
# ---------------------------------------------------------------------------
def _rate(
    key: str,
    label: str,
    numerator: int,
    denominator: int,
    definition: str,
) -> RateMetric:
    rate = round(numerator / denominator * 100, 1) if denominator else None
    return RateMetric(
        key=key,
        label=label,
        numerator=numerator,
        denominator=denominator,
        rate_pct=rate,
        definition=definition,
    )


def analytics(db: Session, user: User) -> TrackerAnalytics:
    """Compute pipeline analytics from the candidate's tracker rows only.

    Every percentage exposes its numerator and denominator, and the definition
    says exactly which rows were counted. No score or benchmark is inferred.
    """
    entries = list(
        db.scalars(
            select(JobTrackerEntry)
            .where(JobTrackerEntry.user_id == user.id)
            .order_by(JobTrackerEntry.id.asc())
        ).all()
    )
    today = date.today()
    counts = Counter(entry.stage for entry in entries)

    submitted = [
        entry
        for entry in entries
        if entry.applied_at is not None or entry.stage in _SUBMITTED_STAGES
    ]
    denominator = len(submitted)
    rates = [
        _rate(
            "outcome_recorded",
            "Outcome recorded",
            sum(1 for entry in submitted if entry.stage in _OUTCOME_STAGES),
            denominator,
            "Tracker entries currently past the Applied stage (Interviewing, Offer, "
            "Accepted or Rejected) divided by entries with an applied date or a "
            "post-application stage.",
        ),
        _rate(
            "interview_or_beyond",
            "Interview or beyond",
            sum(1 for entry in submitted if entry.stage in _INTERVIEW_STAGES),
            denominator,
            "Tracker entries currently at Interviewing, Offer or Accepted divided by "
            "entries with an applied date or a post-application stage. Based on "
            "current stage, not historical stage transitions.",
        ),
        _rate(
            "offer_or_beyond",
            "Offer or beyond",
            sum(1 for entry in submitted if entry.stage in _OFFER_STAGES),
            denominator,
            "Tracker entries currently at Offer or Accepted divided by entries with "
            "an applied date or a post-application stage.",
        ),
    ]

    overdue: list[TrackerFollowUp] = []
    for entry in entries:
        if (
            entry.follow_up_date is not None
            and entry.follow_up_date < today
            and entry.stage not in _TERMINAL_STAGES
        ):
            overdue.append(
                TrackerFollowUp(
                    id=entry.id,
                    title=entry.title,
                    company_name=entry.company_name,
                    stage=entry.stage,
                    follow_up_date=entry.follow_up_date,
                    days_overdue=(today - entry.follow_up_date).days,
                )
            )
    overdue.sort(key=lambda item: (item.follow_up_date, item.id))

    stale: list[TrackerStaleEntry] = []
    for entry in entries:
        if entry.stage not in _STALE_STAGES:
            continue
        base_date = entry.applied_at or (
            entry.updated_at.date() if entry.updated_at is not None else None
        )
        if base_date is None:
            continue
        days_stale = (today - base_date).days
        if days_stale > STALE_THRESHOLD_DAYS:
            stale.append(
                TrackerStaleEntry(
                    id=entry.id,
                    title=entry.title,
                    company_name=entry.company_name,
                    stage=entry.stage,
                    applied_at=entry.applied_at,
                    updated_at=entry.updated_at,
                    days_stale=days_stale,
                )
            )
    stale.sort(key=lambda item: (-item.days_stale, item.id))

    return TrackerAnalytics(
        total_entries=len(entries),
        active_entries=sum(
            1 for entry in entries if entry.stage not in _TERMINAL_STAGES
        ),
        stages=[StageCount(stage=stage, count=int(counts.get(stage, 0))) for stage in TrackerStage],
        rates=rates,
        overdue_follow_ups=overdue,
        stale_applications=stale,
        stale_threshold_days=STALE_THRESHOLD_DAYS,
    )


# ---------------------------------------------------------------------------
# Saved searches and alerts
# ---------------------------------------------------------------------------
def _search_conditions(search: SavedSearch, *, published_after: datetime | None = None) -> list:
    """Live-posting conditions for one saved search (mirrors the board)."""
    today = date.today()
    conditions = [
        JobPosting.status == PostingStatus.PUBLISHED,
        or_(
            JobPosting.application_deadline.is_(None),
            JobPosting.application_deadline >= today,
        ),
    ]
    if published_after is not None:
        conditions.append(
            or_(
                JobPosting.published_at > published_after,
                JobPosting.published_at.is_(None),
            )
        )
    if search.q.strip():
        needle = f"%{search.q.strip()}%"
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
    if search.category.strip():
        conditions.append(func.lower(JobPosting.category) == search.category.strip().lower())
    if search.location.strip():
        conditions.append(JobPosting.location.ilike(f"%{search.location.strip()}%"))
    if search.employment_type is not None:
        conditions.append(JobPosting.employment_type == search.employment_type)
    if search.workplace_type is not None:
        conditions.append(JobPosting.workplace_type == search.workplace_type)
    if search.seniority:
        conditions.append(
            func.lower(cast(JobPosting.seniority, String)) == search.seniority.lower()
        )
    if search.job_role_id is not None:
        conditions.append(JobPosting.job_role_id == search.job_role_id)
    if search.min_salary is not None:
        conditions.append(
            and_(
                JobPosting.salary_max.is_not(None),
                JobPosting.salary_max >= search.min_salary,
            )
        )
    if search.featured_only:
        conditions.append(JobPosting.is_featured.is_(True))
    return conditions


def matching_postings(db: Session, search: SavedSearch, *, limit: int = 20) -> list[JobPosting]:
    rows = list(
        db.scalars(
            select(JobPosting)
            .where(*_search_conditions(search))
            .order_by(JobPosting.published_at.desc(), JobPosting.id.desc())
            .limit(limit)
        ).all()
    )
    return rows


def posting_matches_search(posting: JobPosting, search: SavedSearch) -> bool:
    """In-Python twin of ``_search_conditions`` for the publish hook.

    One posting, one search — evaluating the predicate directly is cheaper
    and clearer than a query per user, and the two must agree: the tests pin
    both against the same fixtures.
    """
    if posting.status != PostingStatus.PUBLISHED or posting.is_expired:
        return False
    if search.q.strip():
        needle = search.q.strip().casefold()
        haystacks = [
            posting.title,
            posting.company_name,
            posting.location,
            posting.category,
            posting.description,
            " ".join(posting.skills or []),
        ]
        if not any(needle in (value or "").casefold() for value in haystacks):
            return False
    if (
        search.category.strip()
        and posting.category.casefold() != search.category.strip().casefold()
    ):
        return False
    if (
        search.location.strip()
        and search.location.strip().casefold() not in posting.location.casefold()
    ):
        return False
    if search.employment_type is not None and posting.employment_type != search.employment_type:
        return False
    if search.workplace_type is not None and posting.workplace_type != search.workplace_type:
        return False
    if search.seniority and (posting.seniority or "").casefold() != search.seniority.casefold():
        return False
    if search.job_role_id is not None and posting.job_role_id != search.job_role_id:
        return False
    if search.min_salary is not None and (
        posting.salary_max is None or posting.salary_max < search.min_salary
    ):
        return False
    if search.featured_only and not posting.is_featured:
        return False
    return True


def notify_new_posting(db: Session, posting: JobPosting) -> int:
    """Mail every matching saved search once; returns searches notified.

    Called after the publish commit. Never raises into the publish path:
    mail failures are swallowed by the transport, and anything else here is
    logged and counted as not notified.
    """
    try:
        searches = list(
            db.scalars(
                select(SavedSearch).where(
                    SavedSearch.email_alerts.is_(True),
                    or_(
                        SavedSearch.last_notified_at.is_(None),
                        SavedSearch.last_notified_at <= (posting.published_at or datetime.now(UTC)),
                    ),
                )
            ).all()
        )
        notified = 0
        for search in searches:
            if not posting_matches_search(posting, search):
                continue
            owner = db.get(User, search.user_id)
            if owner is None:
                continue
            transport = mail_service.send_job_alert(
                owner.email,
                owner.name,
                search_name=search.name,
                posting_title=posting.title,
                company_name=posting.company_name,
                location=posting.location,
                posting_id=posting.id,
            )
            if transport == "failed":
                # Do not mark the search notified: the catch-up sweep should
                # retry this delivery instead of silently dropping it.
                continue
            search.last_notified_at = datetime.now(UTC)
            notified += 1
        if notified:
            db.commit()
        return notified
    except Exception:  # pragma: no cover - defensive; publish must not fail
        logger.exception("Saved-search notification failed", extra={"kind": "alerts"})
        db.rollback()
        return 0


@dataclass(frozen=True)
class AlertDispatchResult:
    """What one catch-up sweep did (or would do, in a dry run)."""

    searches_checked: int
    searches_matched: int
    searches_notified: int
    postings_matched: int


def dispatch_due_alerts(
    db: Session,
    *,
    now: datetime | None = None,
    dry_run: bool = False,
    limit_per_search: int = 5,
) -> AlertDispatchResult:
    """Send one digest per saved search that has unannounced matches.

    The publish hook covers the normal path. This sweep catches what it
    missed: postings published while a mail failure, a crash, or an
    undeployed hook left ``last_notified_at`` behind. A posting is due when it
    was published after the search's last notification (or, if it has never
    been notified, after the search was created); a null ``published_at`` is
    left to the publish hook, which stamps it.
    """
    moment = now or datetime.now(UTC)
    searches = list(
        db.scalars(select(SavedSearch).where(SavedSearch.email_alerts.is_(True))).all()
    )
    checked = 0
    matched_searches = 0
    notified = 0
    matched_postings = 0

    for search in searches:
        owner = db.get(User, search.user_id)
        if owner is None:
            continue
        checked += 1
        cutoff = search.last_notified_at or search.created_at
        conditions = _search_conditions(search, published_after=cutoff)
        conditions.append(JobPosting.published_at.is_not(None))
        postings = list(
            db.scalars(
                select(JobPosting)
                .where(*conditions)
                .order_by(JobPosting.published_at.desc(), JobPosting.id.desc())
                .limit(max(1, limit_per_search))
            ).all()
        )
        if not postings:
            continue
        matched_searches += 1
        matched_postings += len(postings)
        if dry_run:
            continue
        matches = [
            (posting.title, posting.company_name, posting.location, posting.id)
            for posting in postings
        ]
        transport = mail_service.send_saved_search_digest(
            owner.email,
            owner.name,
            search_name=search.name,
            matches=matches,
        )
        if transport == "failed":
            # Leave last_notified_at unchanged so the next sweep retries.
            continue
        search.last_notified_at = moment
        notified += 1

    if notified:
        db.commit()
    return AlertDispatchResult(
        searches_checked=checked,
        searches_matched=matched_searches,
        searches_notified=notified,
        postings_matched=matched_postings,
    )


def _search_to_read(db: Session, search: SavedSearch) -> SavedSearchRead:
    title = None
    if search.job_role_id is not None:
        title = db.scalar(select(JobRole.title).where(JobRole.id == search.job_role_id))
    return SavedSearchRead(
        id=search.id,
        name=search.name,
        q=search.q or "",
        category=search.category or "",
        location=search.location or "",
        employment_type=search.employment_type,
        workplace_type=search.workplace_type,
        seniority=search.seniority,
        job_role_id=search.job_role_id,
        job_role_title=title,
        min_salary=search.min_salary,
        featured_only=search.featured_only,
        email_alerts=search.email_alerts,
        last_notified_at=search.last_notified_at,
        created_at=search.created_at,
    )


def create_saved_search(db: Session, user: User, payload: SavedSearchCreate) -> SavedSearchRead:
    if payload.job_role_id is not None and db.get(JobRole, payload.job_role_id) is None:
        raise UnprocessableError(
            "Unknown job_role_id. Link the search to an existing role.",
            code="unknown_job_role",
        )
    # Idempotent for an identical filter set: the board's one-click
    # "save these filters" is easy to click twice, and four identical
    # alerts (found in live testing) helped nobody.
    existing = db.scalar(
        select(SavedSearch).where(
            SavedSearch.user_id == user.id,
            SavedSearch.q == (payload.q or ""),
            SavedSearch.category == (payload.category or ""),
            SavedSearch.location == (payload.location or ""),
            SavedSearch.employment_type == payload.employment_type,
            SavedSearch.workplace_type == payload.workplace_type,
            SavedSearch.seniority == payload.seniority,
            SavedSearch.job_role_id == payload.job_role_id,
            SavedSearch.min_salary == payload.min_salary,
            SavedSearch.featured_only == payload.featured_only,
        )
    )
    if existing is not None:
        return _search_to_read(db, existing)
    search = SavedSearch(
        user_id=user.id,
        name=payload.name[:120],
        q=payload.q or "",
        category=payload.category or "",
        location=payload.location or "",
        employment_type=payload.employment_type,
        workplace_type=payload.workplace_type,
        seniority=payload.seniority,
        job_role_id=payload.job_role_id,
        min_salary=payload.min_salary,
        featured_only=payload.featured_only,
        email_alerts=payload.email_alerts,
    )
    db.add(search)
    db.commit()
    db.refresh(search)
    return _search_to_read(db, search)


def list_saved_searches(db: Session, user: User) -> list[SavedSearchWithMatches]:
    """The caller's searches with their *current* live matches attached.

    This is the on-demand half of alerts (the publish hook is the other):
    opening the jobs page always shows what is new against a saved search,
    mail or no mail.
    """
    rows = list(
        db.scalars(
            select(SavedSearch)
            .where(SavedSearch.user_id == user.id)
            .order_by(SavedSearch.created_at.desc(), SavedSearch.id.desc())
        ).all()
    )
    result: list[SavedSearchWithMatches] = []
    for search in rows:
        postings = matching_postings(db, search)
        summaries: list[JobPostingSummary] = job_posting_service._summaries(db, postings, user=user)
        base = _search_to_read(db, search)
        result.append(
            SavedSearchWithMatches(
                **base.model_dump(), matching_count=len(summaries), matches=summaries
            )
        )
    return result


def delete_saved_search(db: Session, user: User, search_id: int) -> None:
    search = db.scalar(
        select(SavedSearch).where(SavedSearch.id == search_id, SavedSearch.user_id == user.id)
    )
    if search is None:
        raise NotFoundError("That saved search does not exist.")
    db.delete(search)
    db.commit()


#: Public alias for the entry serializer (routes should not reach for _to_read).
to_read = _to_read


__all__ = [
    "AlertDispatchResult",
    "analytics",
    "create_entry",
    "create_saved_search",
    "delete_entry",
    "delete_saved_search",
    "dispatch_due_alerts",
    "find_entry_for_posting",
    "get_entry",
    "list_entries",
    "list_saved_searches",
    "matching_postings",
    "notify_new_posting",
    "posting_matches_search",
    "update_entry",
]
