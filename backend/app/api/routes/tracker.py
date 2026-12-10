"""``/api/tracker`` — the personal pipeline and saved-search alerts.

Literal segments (``/alerts``) are declared before ``/{entry_id}``; the id
is typed ``int`` regardless, so the ordering is belt-and-braces.
"""

from __future__ import annotations

from fastapi import APIRouter, Response, status

from app.api.deps import CurrentUser, DbSession
from app.models.tracker import TrackerStage
from app.schemas.tracker import (
    SavedSearchCreate,
    SavedSearchRead,
    SavedSearchWithMatches,
    TrackerEntryCreate,
    TrackerEntryRead,
    TrackerEntryUpdate,
)
from app.services import tracker_service

router = APIRouter(prefix="/tracker", tags=["tracker"])


@router.get("", response_model=list[TrackerEntryRead], summary="My tracked jobs")
def list_entries(
    db: DbSession, user: CurrentUser, stage: TrackerStage | None = None
) -> list[TrackerEntryRead]:
    return tracker_service.list_entries(db, user, stage=stage)


@router.post(
    "",
    response_model=TrackerEntryRead,
    status_code=status.HTTP_201_CREATED,
    summary="Track a job (from a board posting, or by hand)",
)
def create_entry(payload: TrackerEntryCreate, db: DbSession, user: CurrentUser) -> TrackerEntryRead:
    return tracker_service.create_entry(db, user, payload)


@router.get(
    "/alerts",
    response_model=list[SavedSearchWithMatches],
    summary="My saved searches, with current matches",
)
def list_alerts(db: DbSession, user: CurrentUser) -> list[SavedSearchWithMatches]:
    return tracker_service.list_saved_searches(db, user)


@router.post(
    "/alerts",
    response_model=SavedSearchRead,
    status_code=status.HTTP_201_CREATED,
    summary="Save a search to watch for new postings",
)
def create_alert(payload: SavedSearchCreate, db: DbSession, user: CurrentUser) -> SavedSearchRead:
    return tracker_service.create_saved_search(db, user, payload)


@router.delete(
    "/alerts/{search_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Delete one of my saved searches",
    responses={404: {"description": "No such saved search, or it belongs to another user"}},
)
def delete_alert(search_id: int, db: DbSession, user: CurrentUser) -> Response:
    tracker_service.delete_saved_search(db, user, search_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/{entry_id}",
    response_model=TrackerEntryRead,
    summary="One tracked job",
    responses={404: {"description": "No such entry, or it belongs to another user"}},
)
def get_entry(entry_id: int, db: DbSession, user: CurrentUser) -> TrackerEntryRead:
    return tracker_service.to_read(tracker_service.get_entry(db, user, entry_id))


@router.patch(
    "/{entry_id}",
    response_model=TrackerEntryRead,
    summary="Move a tracked job (stage, follow-up, contact, notes)",
    responses={404: {"description": "No such entry, or it belongs to another user"}},
)
def update_entry(
    entry_id: int, payload: TrackerEntryUpdate, db: DbSession, user: CurrentUser
) -> TrackerEntryRead:
    return tracker_service.update_entry(db, user, entry_id, payload)


@router.delete(
    "/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_class=Response,
    summary="Stop tracking a job",
    responses={404: {"description": "No such entry, or it belongs to another user"}},
)
def delete_entry(entry_id: int, db: DbSession, user: CurrentUser) -> Response:
    tracker_service.delete_entry(db, user, entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
