"""Job postings (0015): the vacancy board layered over the role knowledge base.

Covers the lifecycle an administrator drives (draft → published → closed /
archived), the public board's visibility and filter rules, and the signed-in
candidate actions (save, apply — internal and external — withdraw, view
tracking), plus the explainable match that distinguishes a posting linked
to a ``JobRole`` from a plain listing elsewhere.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def _token(client: TestClient, email: str) -> dict[str, str]:
    token = client.post(
        "/api/auth/login", json={"email": email, "password": "Str0ngPassw0rd"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _payload(**overrides) -> dict:
    base = {
        "title": "Machine Learning Engineer",
        "company_name": "Dhaka Data Labs",
        "location": "Dhaka",
        "workplace_type": "hybrid",
        "employment_type": "full_time",
        "description": "Build and ship ML systems for fintech products.",
        "responsibilities": ["Own model training pipelines"],
        "requirements": ["Production ML experience"],
        "skills": ["Python", "FastAPI"],
        "salary_min": 90000,
        "salary_max": 140000,
        "salary_currency": "BDT",
        "salary_period": "monthly",
        "external_apply_url": "https://example.com/apply/ml-engineer",
        "application_deadline": (date.today() + timedelta(days=30)).isoformat(),
    }
    base.update(overrides)
    return base


@pytest.fixture
def admin_and_user(client: TestClient, make_user):
    from app.models.user import UserRole

    make_user(email="board-admin@example.com", role=UserRole.ADMIN)
    make_user(email="candidate@example.com")
    return {
        "admin": _token(client, "board-admin@example.com"),
        "user": _token(client, "candidate@example.com"),
    }


def _create_draft(client: TestClient, headers, **overrides) -> dict:
    response = client.post("/api/admin/postings", json=_payload(**overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def _publish(client: TestClient, headers, posting_id: int) -> dict:
    response = client.post(f"/api/admin/postings/{posting_id}/publish", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Admin lifecycle + public visibility
# ---------------------------------------------------------------------------
def test_admin_creates_draft_that_public_cannot_see(client, admin_and_user):
    posting = _create_draft(client, admin_and_user["admin"])
    assert posting["status"] == "draft"
    assert posting["slug"]

    assert client.get("/api/postings").json()["total"] == 0
    assert client.get(f"/api/postings/{posting['id']}").status_code == 404


def test_published_posting_is_on_the_public_board(client, admin_and_user):
    posting = _create_draft(client, admin_and_user["admin"])
    published = _publish(client, admin_and_user["admin"], posting["id"])
    assert published["status"] == "published"
    assert published["published_at"]

    board = client.get("/api/postings")
    assert board.status_code == 200
    assert board.json()["total"] == 1
    item = board.json()["items"][0]
    assert item["company_name"] == "Dhaka Data Labs"
    assert item["has_external_apply"] is True
    assert item["match"] is None  # no linked role, no invented score

    detail = client.get(f"/api/postings/{posting['id']}")
    assert detail.status_code == 200
    assert detail.json()["external_apply_url"].startswith("https://")


def test_non_admin_cannot_manage_and_anonymous_cannot_write(client, admin_and_user):
    assert client.post("/api/admin/postings", json=_payload()).status_code == 401
    assert (
        client.post(
            "/api/admin/postings", json=_payload(), headers=admin_and_user["user"]
        ).status_code
        == 403
    )


def test_expired_deadline_blocks_publishing_and_hides_from_board(client, admin_and_user):
    past = (date.today() - timedelta(days=1)).isoformat()
    posting = _create_draft(client, admin_and_user["admin"], application_deadline=past)
    refused = client.post(
        f"/api/admin/postings/{posting['id']}/publish", headers=admin_and_user["admin"]
    )
    assert refused.status_code == 422

    # Even a directly-published expired posting never reaches the board list
    # but its detail page is honest about expiry instead of vanishing.
    from app.models.job_posting import JobPosting

    live = _create_draft(client, admin_and_user["admin"], title="Fresh Role")
    _publish(client, admin_and_user["admin"], live["id"])
    patch = client.patch(
        f"/api/admin/postings/{live['id']}",
        json={"application_deadline": past},
        headers=admin_and_user["admin"],
    )
    assert patch.status_code == 200
    assert client.get("/api/postings").json()["total"] == 0
    detail = client.get(f"/api/postings/{live['id']}").json()
    assert detail["is_expired"] is True
    assert JobPosting is not None  # (import exercised for type-checkers)


def test_board_filters_search_salary_company_and_type(client, admin_and_user):
    admin = admin_and_user["admin"]
    first = _create_draft(client, admin)
    _publish(client, admin, first["id"])
    second = _create_draft(
        client,
        admin,
        title="Data Analyst",
        company_name="Chattogram Analytics",
        location="Chattogram",
        employment_type="part_time",
        workplace_type="remote",
        salary_min=40000,
        salary_max=60000,
        category="Analytics",
    )
    _publish(client, admin, second["id"])

    def titles(query: str) -> list[str]:
        body = client.get(f"/api/postings?{query}").json()
        return [item["title"] for item in body["items"]]

    assert titles("q=Analytics") == ["Data Analyst"]
    assert titles("employment_type=part_time") == ["Data Analyst"]
    assert titles("workplace_type=remote") == ["Data Analyst"]
    assert titles("location=dhaka") == ["Machine Learning Engineer"]
    assert titles("min_salary=100000") == ["Machine Learning Engineer"]
    assert titles("category=analytics") == ["Data Analyst"]

    facets = client.get("/api/postings/facets").json()
    assert {f["value"] for f in facets["companies"]} == {
        "Dhaka Data Labs",
        "Chattogram Analytics",
    }


def test_close_and_archive_transitions(client, admin_and_user):
    admin = admin_and_user["admin"]
    posting = _create_draft(client, admin)
    _publish(client, admin, posting["id"])

    closed = client.post(f"/api/admin/postings/{posting['id']}/close", headers=admin).json()
    assert closed["status"] == "closed"
    assert client.get("/api/postings").json()["total"] == 0
    assert client.get(f"/api/postings/{posting['id']}").status_code == 200

    archived = client.post(f"/api/admin/postings/{posting['id']}/archive", headers=admin).json()
    assert archived["status"] == "archived"
    assert client.get(f"/api/postings/{posting['id']}").status_code == 404
    # …but an admin can still read it.
    assert client.get(f"/api/admin/postings/{posting['id']}", headers=admin).status_code == 200


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "bad_url",
    [
        "javascript:alert(1)",
        "/apply/here",
        "example.com/apply",
        "ftp://example.com/apply",
        "https://user:pass@example.com/apply",
    ],
)
def test_external_apply_url_must_be_plain_https(client, admin_and_user, bad_url):
    response = client.post(
        "/api/admin/postings",
        json=_payload(external_apply_url=bad_url),
        headers=admin_and_user["admin"],
    )
    assert response.status_code == 422


def test_salary_min_above_max_is_refused(client, admin_and_user):
    response = client.post(
        "/api/admin/postings",
        json=_payload(salary_min=200000, salary_max=100000),
        headers=admin_and_user["admin"],
    )
    assert response.status_code == 422


def test_update_rejects_inverted_salary_via_stored_value(client, admin_and_user):
    posting = _create_draft(client, admin_and_user["admin"])
    response = client.patch(
        f"/api/admin/postings/{posting['id']}",
        json={"salary_max": 1000},
        headers=admin_and_user["admin"],
    )
    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Saved jobs, views, applications
# ---------------------------------------------------------------------------
def test_save_toggle_and_saved_list(client, admin_and_user):
    admin, user = admin_and_user["admin"], admin_and_user["user"]
    posting = _create_draft(client, admin)
    _publish(client, admin, posting["id"])

    assert client.post(f"/api/postings/{posting['id']}/save").status_code == 401

    on = client.post(f"/api/postings/{posting['id']}/save", headers=user).json()
    assert on == {"job_posting_id": posting["id"], "is_saved": True}

    board = client.get("/api/postings", headers=user).json()["items"]
    assert board[0]["is_saved"] is True

    saved = client.get("/api/postings/saved", headers=user).json()
    assert saved["total"] == 1
    assert saved["items"][0]["id"] == posting["id"]

    off = client.post(f"/api/postings/{posting['id']}/save", headers=user).json()
    assert off["is_saved"] is False
    assert client.get("/api/postings/saved", headers=user).json()["total"] == 0


def test_external_apply_records_and_returns_url_idempotently(client, admin_and_user):
    admin, user = admin_and_user["admin"], admin_and_user["user"]
    posting = _create_draft(client, admin)
    _publish(client, admin, posting["id"])

    first = client.post(f"/api/postings/{posting['id']}/apply", json={}, headers=user)
    assert first.status_code == 201, first.text
    body = first.json()
    assert body["method"] == "external"
    assert body["external_url"] == "https://example.com/apply/ml-engineer"
    assert body["application"]["status"] == "applied"

    again = client.post(f"/api/postings/{posting['id']}/apply", json={}, headers=user).json()
    assert again["application"]["id"] == body["application"]["id"]

    mine = client.get("/api/postings/applications", headers=user).json()
    assert mine["total"] == 1
    assert mine["items"][0]["posting_title"] == "Machine Learning Engineer"


def test_internal_apply_with_cover_message_and_withdraw_cycle(client, admin_and_user):
    admin, user = admin_and_user["admin"], admin_and_user["user"]
    posting = _create_draft(client, admin, external_apply_url=None)
    _publish(client, admin, posting["id"])

    applied = client.post(
        f"/api/postings/{posting['id']}/apply",
        json={"cover_message": "I would love to build this with you."},
        headers=user,
    ).json()
    assert applied["method"] == "internal"
    assert applied["external_url"] is None
    assert applied["application"]["cover_message"].startswith("I would love")

    app_id = applied["application"]["id"]
    withdrawn = client.post(f"/api/postings/applications/{app_id}/withdraw", headers=user).json()
    assert withdrawn["status"] == "withdrawn"

    reapplied = client.post(
        f"/api/postings/{posting['id']}/apply", json={}, headers=user
    ).json()
    assert reapplied["application"]["id"] == app_id
    assert reapplied["application"]["status"] == "applied"


def test_apply_to_draft_is_404_and_view_tracking_counts(client, admin_and_user):
    admin, user = admin_and_user["admin"], admin_and_user["user"]
    draft = _create_draft(client, admin)
    assert client.post(f"/api/postings/{draft['id']}/apply", json={}, headers=user).status_code == 404

    _publish(client, admin, draft["id"])
    assert client.post(f"/api/postings/{draft['id']}/view", headers=user).status_code == 204
    assert client.post(f"/api/postings/{draft['id']}/view", headers=user).status_code == 204

    listing = client.get("/api/admin/postings", headers=admin).json()["items"]
    assert listing[0]["views_count"] == 2
    assert listing[0]["saves_count"] == 0


def test_admin_reviews_applications_and_delete_is_guarded(client, admin_and_user):
    admin, user = admin_and_user["admin"], admin_and_user["user"]
    posting = _create_draft(client, admin)
    _publish(client, admin, posting["id"])
    application = client.post(
        f"/api/postings/{posting['id']}/apply", json={}, headers=user
    ).json()["application"]

    inbox = client.get(f"/api/admin/postings/{posting['id']}/applications", headers=admin).json()
    assert inbox["total"] == 1
    assert inbox["items"][0]["applicant_email"] == "candidate@example.com"

    moved = client.patch(
        f"/api/admin/postings/applications/{application['id']}",
        json={"status": "shortlisted"},
        headers=admin,
    ).json()
    assert moved["status"] == "shortlisted"
    assert client.get("/api/postings/applications", headers=user).json()["items"][0][
        "status"
    ] == "shortlisted"

    refused = client.delete(f"/api/admin/postings/{posting['id']}", headers=admin)
    assert refused.status_code == 409

    listing = client.get("/api/admin/postings", headers=admin).json()["items"]
    assert listing[0]["applications_count"] == 1


def test_delete_without_applications_succeeds(client, admin_and_user):
    admin = admin_and_user["admin"]
    posting = _create_draft(client, admin)
    assert client.delete(f"/api/admin/postings/{posting['id']}", headers=admin).status_code == 204
    assert client.get(f"/api/admin/postings/{posting['id']}", headers=admin).status_code == 404


# ---------------------------------------------------------------------------
# Explainable match against the linked role
# ---------------------------------------------------------------------------
def test_match_score_uses_linked_role_weighted_coverage(db: Session, client, admin_and_user):
    from app.models.job import JobRole, JobRoleSkill
    from app.models.skill import Skill
    from app.models.user import User
    from app.models.user_skill import UserSkill

    python = Skill(name="Python", slug="python-match", category="Programming")
    docker = Skill(name="Docker", slug="docker-match", category="MLOps & Cloud")
    db.add_all([python, docker])
    db.flush()
    role = JobRole(
        title=" Posting Match Role",
        slug="posting-match-role",
        family="ML Engineer",
        description="A role used to exercise posting match.",
        is_active=True,
    )
    role.title = role.title.strip()
    db.add(role)
    db.flush()
    db.add_all(
        [
            JobRoleSkill(job_role_id=role.id, skill_id=python.id, weight=Decimal("0.90")),
            JobRoleSkill(job_role_id=role.id, skill_id=docker.id, weight=Decimal("0.60")),
        ]
    )
    candidate = db.query(User).filter_by(email="candidate@example.com").one()
    db.add(
        UserSkill(
            user_id=candidate.id, skill_id=python.id, proficiency=4, confirmed=True
        )
    )
    db.commit()

    admin, user = admin_and_user["admin"], admin_and_user["user"]
    posting = _create_draft(client, admin, job_role_id=role.id)
    assert posting["job_role_title"] == "Posting Match Role"
    _publish(client, admin, posting["id"])

    anonymous = client.get(f"/api/postings/{posting['id']}").json()
    assert anonymous["match"] is None

    mine = client.get(f"/api/postings/{posting['id']}", headers=user).json()
    assert mine["match"]["source"] == "skill_coverage"
    assert mine["match"]["score_pct"] == 60.0
    assert mine["match"]["matched_skills"] == ["Python"]
    assert mine["match"]["missing_skills"] == ["Docker"]

    # The board can sort by match for a signed-in visitor.
    board = client.get("/api/postings?sort=match", headers=user).json()
    assert board["items"][0]["match"]["score_pct"] == 60.0


def test_similar_postings_share_category(client, admin_and_user):
    admin = admin_and_user["admin"]
    first = _create_draft(client, admin, category="Data & AI")
    _publish(client, admin, first["id"])
    second = _create_draft(client, admin, title="AI Engineer", category="Data & AI")
    _publish(client, admin, second["id"])

    similar = client.get(f"/api/postings/{first['id']}/similar").json()
    assert [s["id"] for s in similar] == [second["id"]]
