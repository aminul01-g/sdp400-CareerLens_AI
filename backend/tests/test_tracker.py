"""Personal tracker, saved-search alerts, and the tailored resume pack.

The tracker is the seeker's own pipeline (including jobs found off-board);
the resume pack is generated from confirmed profile rows only — the role's
missing skills are reported to the user and kept out of the document.
"""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session


def _token(client: TestClient, email: str) -> dict[str, str]:
    token = client.post(
        "/api/auth/login", json={"email": email, "password": "Str0ngPassw0rd"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def board(client: TestClient, make_user):
    from app.models.user import UserRole

    make_user(email="tracker-admin@example.com", role=UserRole.ADMIN)
    make_user(email="tracker-user@example.com")
    make_user(email="tracker-other@example.com")
    return {
        "admin": _token(client, "tracker-admin@example.com"),
        "user": _token(client, "tracker-user@example.com"),
        "other": _token(client, "tracker-other@example.com"),
    }


def _posting(client: TestClient, headers, *, publish: bool = True, **overrides) -> dict:
    payload = {
        "title": "Data Analyst",
        "company_name": "Dhaka Data Labs",
        "location": "Dhaka",
        "workplace_type": "hybrid",
        "employment_type": "full_time",
        "description": "Answer business questions with SQL and Python dashboards.",
        "skills": ["SQL", "Python"],
        "salary_min": 80000,
        "salary_max": 120000,
        "application_deadline": (date.today() + timedelta(days=30)).isoformat(),
    }
    payload.update(overrides)
    created = client.post("/api/admin/postings", json=payload, headers=headers)
    assert created.status_code == 201, created.text
    posting = created.json()
    if publish:
        published = client.post(
            f"/api/admin/postings/{posting['id']}/publish", headers=headers
        )
        assert published.status_code == 200, published.text
        posting = published.json()
    return posting


def test_tracking_a_posting_snapshots_it_and_is_idempotent(
    client: TestClient, board, role_seed, db: Session
) -> None:
    posting = _posting(client, board["admin"])

    first = client.post(f"/api/postings/{posting['id']}/track", headers=board["user"])
    assert first.status_code == 201, first.text
    entry = first.json()
    assert entry["title"] == "Data Analyst"
    assert entry["company_name"] == "Dhaka Data Labs"
    assert entry["job_posting_id"] == posting["id"]
    assert entry["stage"] == "bookmarked"
    assert entry["has_tailored_resume"] is False

    again = client.post(f"/api/postings/{posting['id']}/track", headers=board["user"])
    assert again.status_code == 201
    assert again.json()["id"] == entry["id"]


def test_manual_entry_pipeline_follow_up_ordering_and_ownership(
    client: TestClient, board, db: Session
) -> None:
    later = client.post(
        "/api/tracker",
        json={
            "title": "Backend Engineer",
            "company_name": "Example Co",
            "stage": "applied",
            "follow_up_date": (date.today() + timedelta(days=10)).isoformat(),
        },
        headers=board["user"],
    )
    assert later.status_code == 201, later.text
    soon = client.post(
        "/api/tracker",
        json={
            "title": "Data Analyst",
            "company_name": "Dhaka Data Labs",
            "stage": "applying",
            "follow_up_date": (date.today() + timedelta(days=1)).isoformat(),
            "url": "https://example.com/jobs/1",
        },
        headers=board["user"],
    )
    assert soon.status_code == 201, soon.text
    # Moving to Applied stamps applied_at when none was given.
    assert later.json()["applied_at"] == date.today().isoformat()

    listing = client.get("/api/tracker", headers=board["user"])
    assert listing.status_code == 200
    assert [entry["id"] for entry in listing.json()] == [soon.json()["id"], later.json()["id"]]

    # Another user cannot see or move it: 404, in the house style.
    assert client.get(f"/api/tracker/{soon.json()['id']}", headers=board["other"]).status_code == 404
    moved = client.patch(
        f"/api/tracker/{soon.json()['id']}",
        json={"stage": "interviewing"},
        headers=board["user"],
    )
    assert moved.status_code == 200
    assert moved.json()["stage"] == "interviewing"

    bad_url = client.post(
        "/api/tracker",
        json={"title": "X", "company_name": "Y", "url": "javascript:alert(1)"},
        headers=board["user"],
    )
    assert bad_url.status_code == 422

    removed = client.delete(f"/api/tracker/{later.json()['id']}", headers=board["user"])
    assert removed.status_code == 204
    assert client.get("/api/tracker", headers=board["user"]).json()[0]["id"] == soon.json()["id"]


def test_saved_search_matches_live_postings_on_demand(
    client: TestClient, board, db: Session
) -> None:
    posting = _posting(client, board["admin"])

    created = client.post(
        "/api/tracker/alerts",
        json={"name": "Dhaka data roles", "location": "Dhaka", "q": "SQL"},
        headers=board["user"],
    )
    assert created.status_code == 201, created.text

    alerts = client.get("/api/tracker/alerts", headers=board["user"])
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1
    found = alerts.json()[0]
    assert found["matching_count"] == 1
    assert found["matches"][0]["id"] == posting["id"]

    # The other user's searches are empty, and deleting ours is scoped too.
    assert client.get("/api/tracker/alerts", headers=board["other"]).json() == []
    assert (
        client.delete(f"/api/tracker/alerts/{found['id']}", headers=board["other"]).status_code
        == 404
    )
    assert client.delete(f"/api/tracker/alerts/{found['id']}", headers=board["user"]).status_code == 204


def test_saving_the_same_search_twice_is_idempotent(
    client: TestClient, board, db: Session
) -> None:
    """The board's one-click save is easy to double-click; identical alerts
    must not pile up (found live with four copies of one search)."""
    payload = {"name": "data", "q": "data", "email_alerts": True}
    first = client.post("/api/tracker/alerts", json=payload, headers=board["user"])
    assert first.status_code == 201, first.text
    again = client.post("/api/tracker/alerts", json=payload, headers=board["user"])
    assert again.status_code == 201
    assert again.json()["id"] == first.json()["id"]

    alerts = client.get("/api/tracker/alerts", headers=board["user"]).json()
    assert len(alerts) == 1


def test_publishing_notifies_matching_saved_searches_once_per_posting(
    client: TestClient, board, db: Session, monkeypatch
) -> None:
    from app.models.tracker import SavedSearch
    from app.models.user import User

    sent: list[dict] = []
    monkeypatch.setattr(
        "app.services.mail_service.send_job_alert",
        lambda to, name, **kw: sent.append({"to": to, **kw}) or "file",
    )

    client.post(
        "/api/tracker/alerts",
        json={"name": "SQL in Dhaka", "location": "Dhaka", "q": "SQL", "email_alerts": True},
        headers=board["user"],
    )
    client.post(
        "/api/tracker/alerts",
        json={"name": "Chattogram roles", "location": "Chattogram", "email_alerts": True},
        headers=board["user"],
    )

    _posting(client, board["admin"], title="SQL Data Analyst")

    user = db.scalar(select(User).where(User.email == "tracker-user@example.com"))
    searches = list(
        db.scalars(select(SavedSearch).where(SavedSearch.user_id == user.id)).all()
    )
    dhaka = next(s for s in searches if s.name == "SQL in Dhaka")
    chattogram = next(s for s in searches if s.name == "Chattogram roles")
    assert dhaka.last_notified_at is not None
    assert chattogram.last_notified_at is None
    assert len(sent) == 1
    assert sent[0]["to"] == "tracker-user@example.com"
    assert sent[0]["search_name"] == "SQL in Dhaka"


def test_failed_publish_alert_does_not_advance_the_watermark(
    client: TestClient, board, db: Session, monkeypatch
) -> None:
    from app.models.tracker import SavedSearch
    from app.models.user import User

    monkeypatch.setattr(
        "app.services.mail_service.send_job_alert",
        lambda *args, **kwargs: "failed",
    )

    client.post(
        "/api/tracker/alerts",
        json={"name": "SQL in Dhaka", "location": "Dhaka", "q": "SQL", "email_alerts": True},
        headers=board["user"],
    )
    _posting(client, board["admin"], title="SQL Data Analyst")

    user = db.scalar(select(User).where(User.email == "tracker-user@example.com"))
    search = db.scalar(select(SavedSearch).where(SavedSearch.user_id == user.id))
    db.refresh(search)
    # A failed delivery must not look like a sent one, or the catch-up sweep
    # would never retry it.
    assert search.last_notified_at is None


def test_dispatch_due_alerts_sends_one_digest_and_advances_the_watermark(
    client: TestClient, board, db: Session, monkeypatch
) -> None:
    from app.models.tracker import SavedSearch
    from app.models.user import User
    from app.services import tracker_service

    digests: list[dict] = []
    monkeypatch.setattr(
        "app.services.mail_service.send_job_alert",
        lambda *args, **kwargs: "file",
    )
    monkeypatch.setattr(
        "app.services.mail_service.send_saved_search_digest",
        lambda to, name, **kwargs: digests.append({"to": to, **kwargs}) or "file",
    )

    client.post(
        "/api/tracker/alerts",
        json={"name": "SQL in Dhaka", "location": "Dhaka", "q": "SQL", "email_alerts": True},
        headers=board["user"],
    )
    _posting(client, board["admin"], title="SQL Data Analyst")

    user = db.scalar(select(User).where(User.email == "tracker-user@example.com"))
    search = db.scalar(select(SavedSearch).where(SavedSearch.user_id == user.id))
    # Simulate a publish whose hook did not deliver: no watermark, and the
    # search predates the posting so the posting is still due.
    search.created_at = datetime.now(UTC) - timedelta(hours=1)
    search.last_notified_at = None
    db.commit()

    dry = tracker_service.dispatch_due_alerts(db, dry_run=True)
    assert dry.searches_checked == 1
    assert dry.searches_matched == 1
    assert dry.searches_notified == 0
    assert dry.postings_matched == 1
    assert digests == []
    db.refresh(search)
    assert search.last_notified_at is None

    first = tracker_service.dispatch_due_alerts(db)
    assert first.searches_notified == 1
    assert len(digests) == 1
    assert digests[0]["to"] == "tracker-user@example.com"
    assert digests[0]["matches"][0][0] == "SQL Data Analyst"
    db.refresh(search)
    assert search.last_notified_at is not None

    second = tracker_service.dispatch_due_alerts(db)
    assert second.searches_matched == 0
    assert second.searches_notified == 0
    assert len(digests) == 1


def test_dispatch_due_alerts_skips_disabled_and_non_matching_searches(
    client: TestClient, board, db: Session, monkeypatch
) -> None:
    from app.services import tracker_service

    digests: list[dict] = []
    monkeypatch.setattr(
        "app.services.mail_service.send_job_alert",
        lambda *args, **kwargs: "file",
    )
    monkeypatch.setattr(
        "app.services.mail_service.send_saved_search_digest",
        lambda to, name, **kwargs: digests.append(kwargs) or "file",
    )

    client.post(
        "/api/tracker/alerts",
        json={"name": "disabled", "q": "SQL", "email_alerts": False},
        headers=board["user"],
    )
    client.post(
        "/api/tracker/alerts",
        json={"name": "elsewhere", "q": "SQL", "location": "Chattogram", "email_alerts": True},
        headers=board["user"],
    )
    _posting(client, board["admin"], title="SQL Data Analyst")

    result = tracker_service.dispatch_due_alerts(db)
    assert result.searches_checked == 1
    assert result.searches_matched == 0
    assert result.searches_notified == 0
    assert digests == []


def test_resume_pack_uses_only_confirmed_skills_and_stores_the_version(
    client: TestClient, board, taxonomy_seed, role_seed, db: Session
) -> None:
    from app.models.skill import Skill
    from app.models.user import User
    from app.models.user_skill import UserSkill

    analyst = role_seed[2]  # requires SQL, Python, Pandas, PostgreSQL
    posting = _posting(client, board["admin"], job_role_id=analyst.id)

    user = db.scalar(select(User).where(User.email == "tracker-user@example.com"))
    python = db.scalar(select(Skill).where(Skill.slug == "python"))
    db.add(
        UserSkill(
            user_id=user.id,
            skill_id=python.id,
            proficiency=5,
            confirmed=True,
        )
    )
    db.commit()

    generated = client.post(f"/api/postings/{posting['id']}/resume-pack", headers=board["user"])
    assert generated.status_code == 201, generated.text
    pack = generated.json()
    assert "Python" in pack["matched_skills"]
    assert "Pandas" in pack["missing_skills"]
    assert pack["tracker_entry_id"] is not None
    # The missing skill is reported, never claimed in the document.
    assert "- Pandas" not in pack["markdown"]
    assert "Python (expert/5)" in pack["markdown"]

    download = client.get(
        f"/api/postings/{posting['id']}/resume-pack/download?format=md",
        headers=board["user"],
    )
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/markdown")
    assert download.text == pack["markdown"]

    docx = client.get(
        f"/api/postings/{posting['id']}/resume-pack/download?format=docx",
        headers=board["user"],
    )
    assert docx.status_code == 200
    assert docx.content[:2] == b"PK"  # a zip container, i.e. a real .docx

    # The tracker entry now knows it has a stored pack.
    entries = client.get("/api/tracker", headers=board["user"]).json()
    assert entries[0]["has_tailored_resume"] is True


def test_resume_pack_download_without_generation_is_a_404(
    client: TestClient, board, db: Session
) -> None:
    posting = _posting(client, board["admin"])
    response = client.get(
        f"/api/postings/{posting['id']}/resume-pack/download", headers=board["user"]
    )
    assert response.status_code == 404
