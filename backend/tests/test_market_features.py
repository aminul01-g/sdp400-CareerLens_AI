"""Market features (0017): cover letters, posting trust/reports, analytics, employers.

Each feature is tested through the HTTP API so the tests cover the schema,
service transaction boundaries and role gates together:

* **Employer portal** — self-service employer registration (never admin),
  postings born ``pending_review`` and hidden until an administrator
  publishes, ownership-scoped management and applicant pipeline updates.
* **Cover letter studio** — deterministic drafts built only from confirmed
  profile rows, stored/editable on the tracker entry, downloadable as
  Markdown/DOCX.
* **Posting trust & reports** — transparent per-check checks derived from the
  posting's own data (no opaque score), member reporting and an admin
  moderation queue.
* **Application analytics** — stage counts, rates with explicit
  numerator/denominator, overdue follow-ups and stale applications computed
  only from the caller's tracker rows.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

PASSWORD = "Str0ngPassw0rd"


def _token(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def _register(
    client: TestClient, email: str, *, account_type: str | None = None, name: str = "Test User"
) -> tuple[dict[str, str], dict]:
    payload: dict = {"name": name, "email": email, "password": PASSWORD}
    if account_type is not None:
        payload["account_type"] = account_type
    response = client.post("/api/auth/register", json=payload)
    assert response.status_code == 201, response.text
    body = response.json()
    return {"Authorization": f"Bearer {body['access_token']}"}, body["user"]


def _posting_payload(**overrides) -> dict:
    payload = {
        "title": "Machine Learning Engineer",
        "company_name": "Dhaka Data Labs",
        "company_website": "https://www.dhakadatalabs.example",
        "location": "Dhaka",
        "workplace_type": "hybrid",
        "employment_type": "full_time",
        "description": (
            "Build, evaluate and deploy machine learning systems for fintech "
            "products. You will own model pipelines, review evaluation results, "
            "and work with product teams to ship reliable features to customers. "
            "The role partners closely with analytics, platform engineering and "
            "risk teams to make every model measurable, monitored and explainable."
        ),
        "responsibilities": ["Own model training and evaluation pipelines"],
        "requirements": ["Three years of Python experience"],
        "skills": ["Python", "SQL"],
        "salary_min": 120000,
        "salary_max": 180000,
        "application_deadline": (date.today() + timedelta(days=30)).isoformat(),
        "external_apply_url": "https://jobs.dhakadatalabs.example/apply/ml",
    }
    payload.update(overrides)
    return payload


@pytest.fixture
def market_users(client: TestClient, make_user):
    from app.models.user import UserRole

    make_user(email="market-admin@example.com", name="Market Admin", role=UserRole.ADMIN)
    make_user(email="market-user@example.com", name="Market User")
    make_user(email="market-other@example.com", name="Other User")
    return {
        "admin": _token(client, "market-admin@example.com"),
        "user": _token(client, "market-user@example.com"),
        "other": _token(client, "market-other@example.com"),
    }


def _admin_publish(client: TestClient, headers: dict[str, str], **overrides) -> dict:
    created = client.post(
        "/api/admin/postings", json=_posting_payload(**overrides), headers=headers
    )
    assert created.status_code == 201, created.text
    posting = created.json()
    published = client.post(
        f"/api/admin/postings/{posting['id']}/publish", headers=headers
    )
    assert published.status_code == 200, published.text
    return published.json()


# ---------------------------------------------------------------------------
# Employer portal
# ---------------------------------------------------------------------------
def test_employer_registration_is_self_service_and_never_admin(
    client: TestClient, db: Session
) -> None:
    from app.models.user import User

    headers, user = _register(
        client, "employer@example.com", account_type="employer", name="Hiring Manager"
    )
    assert user["role"] == "employer"
    assert client.get("/api/employer/postings", headers=headers).status_code == 200

    # Default registration is still a job seeker.
    _, seeker = _register(client, "seeker@example.com")
    assert seeker["role"] == "user"

    # No public registration path can mint an administrator.
    refused = client.post(
        "/api/auth/register",
        json={
            "name": "Sneaky",
            "email": "sneaky@example.com",
            "password": PASSWORD,
            "account_type": "admin",
        },
    )
    assert refused.status_code == 422
    viewer = db.scalar(select(User).where(User.email == "employer@example.com"))
    assert viewer is not None and viewer.role.value == "employer"
    assert viewer.role.value != "admin"


def test_employer_and_admin_role_gates(
    client: TestClient, market_users, db: Session
) -> None:
    employer_headers, _ = _register(
        client, "gater@example.com", account_type="employer"
    )
    # Anonymous is 401, wrong role is 403.
    assert client.get("/api/employer/postings").status_code == 401
    assert client.get("/api/employer/postings", headers=market_users["user"]).status_code == 403
    assert client.get("/api/admin/postings", headers=employer_headers).status_code == 403
    assert client.post("/api/admin/postings", json=_posting_payload(), headers=employer_headers).status_code == 403
    assert client.get("/api/admin/posting-reports", headers=employer_headers).status_code == 403
    assert client.get("/api/admin/posting-reports", headers=market_users["user"]).status_code == 403


def test_employer_posting_is_pending_until_admin_publishes(
    client: TestClient, market_users, db: Session
) -> None:
    employer, _ = _register(client, "submitter@example.com", account_type="employer")

    submitted = client.post(
        "/api/employer/postings",
        json=_posting_payload(is_featured=True),
        headers=employer,
    )
    assert submitted.status_code == 201, submitted.text
    posting = submitted.json()
    assert posting["status"] == "pending_review"
    assert posting["is_featured"] is False  # employers cannot self-feature
    assert posting["published_at"] is None

    # Hidden from the public board and detail page while pending.
    assert client.get(f"/api/postings/{posting['id']}").status_code == 404
    assert client.get("/api/postings").json()["total"] == 0
    # Even closing before approval cannot expose a never-published posting.
    closed = client.post(f"/api/employer/postings/{posting['id']}/close", headers=employer)
    assert closed.status_code == 200
    assert client.get(f"/api/postings/{posting['id']}").status_code == 404

    # The admin queue lists it (now closed) with the employer identity.
    admin_list = client.get(
        "/api/admin/postings?status=closed", headers=market_users["admin"]
    )
    assert admin_list.status_code == 200, admin_list.text
    listed = admin_list.json()["items"]
    assert len(listed) == 1
    assert listed[0]["id"] == posting["id"]
    assert listed[0]["employer_id"] is not None
    assert listed[0]["employer_email"] == "submitter@example.com"

    published = client.post(
        f"/api/admin/postings/{posting['id']}/publish",
        headers=market_users["admin"],
    )
    assert published.status_code == 200, published.text
    assert published.json()["status"] == "published"
    assert client.get(f"/api/postings/{posting['id']}").status_code == 200
    assert client.get("/api/postings").json()["total"] == 1

    overview = client.get("/api/admin/overview", headers=market_users["admin"]).json()
    assert overview["published_postings"] == 1
    assert overview["pending_review_postings"] == 0


def test_employer_ownership_is_scoped_and_edits_resubmit_for_review(
    client: TestClient, market_users
) -> None:
    first, _ = _register(client, "first-employer@example.com", account_type="employer")
    second, _ = _register(client, "second-employer@example.com", account_type="employer")

    created = client.post(
        "/api/employer/postings", json=_posting_payload(), headers=first
    )
    assert created.status_code == 201, created.text
    posting_id = created.json()["id"]

    # Another employer sees 404 everywhere (no existence leak).
    assert client.get(f"/api/employer/postings/{posting_id}", headers=second).status_code == 404
    assert (
        client.patch(
            f"/api/employer/postings/{posting_id}",
            json={"title": "Hijacked"},
            headers=second,
        ).status_code
        == 404
    )
    assert (
        client.post(f"/api/employer/postings/{posting_id}/close", headers=second).status_code
        == 404
    )
    assert (
        client.delete(f"/api/employer/postings/{posting_id}", headers=second).status_code == 404
    )
    assert (
        client.get(
            f"/api/employer/postings/{posting_id}/applications", headers=second
        ).status_code
        == 404
    )
    assert client.get("/api/employer/postings", headers=second).json()["total"] == 0

    # The owner sees it in their list with engagement counts.
    mine = client.get("/api/employer/postings", headers=first)
    assert mine.status_code == 200
    assert mine.json()["total"] == 1
    assert mine.json()["items"][0]["views_count"] == 0

    # Owner edits, admin publishes; a later owner edit goes back for review.
    client.patch(
        f"/api/employer/postings/{posting_id}", json={"title": "ML Engineer II"}, headers=first
    )
    published = client.post(
        f"/api/admin/postings/{posting_id}/publish", headers=market_users["admin"]
    )
    assert published.status_code == 200
    edited = client.patch(
        f"/api/employer/postings/{posting_id}",
        json={"title": "Senior ML Engineer", "is_featured": True},
        headers=first,
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "pending_review"
    assert edited.json()["is_featured"] is False
    assert edited.json()["published_at"] is None
    assert client.get(f"/api/postings/{posting_id}").status_code == 404

    # With no applications, the owner can delete their posting.
    deleted = client.delete(f"/api/employer/postings/{posting_id}", headers=first)
    assert deleted.status_code == 204


def test_employer_manages_applicants_for_own_postings_only(
    client: TestClient, market_users
) -> None:
    employer, _ = _register(client, "reviewer@example.com", account_type="employer")
    other_employer, _ = _register(client, "rival@example.com", account_type="employer")

    submitted = client.post(
        "/api/employer/postings",
        json=_posting_payload(external_apply_url=None),
        headers=employer,
    )
    posting_id = submitted.json()["id"]
    assert (
        client.post(
            f"/api/admin/postings/{posting_id}/publish", headers=market_users["admin"]
        ).status_code
        == 200
    )

    applied = client.post(
        f"/api/postings/{posting_id}/apply",
        json={"method": "internal", "cover_message": "I would love to join."},
        headers=market_users["user"],
    )
    assert applied.status_code == 201, applied.text
    application_id = applied.json()["application"]["id"]

    listed = client.get(
        f"/api/employer/postings/{posting_id}/applications", headers=employer
    )
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 1
    assert body["items"][0]["applicant_email"] == "market-user@example.com"
    assert body["items"][0]["cover_message"] == "I would love to join."

    # Another employer cannot see or move the application.
    assert (
        client.get(
            f"/api/employer/postings/{posting_id}/applications", headers=other_employer
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/employer/applications/{application_id}",
            json={"status": "interview"},
            headers=other_employer,
        ).status_code
        == 404
    )

    moved = client.patch(
        f"/api/employer/applications/{application_id}",
        json={"status": "interview"},
        headers=employer,
    )
    assert moved.status_code == 200, moved.text
    assert moved.json()["status"] == "interview"

    candidate_view = client.get("/api/postings/applications", headers=market_users["user"]).json()
    assert candidate_view["items"][0]["status"] == "interview"

    # A posting with application history cannot be deleted (keep history).
    refused = client.delete(f"/api/employer/postings/{posting_id}", headers=employer)
    assert refused.status_code == 409

    # Owner can close it instead.
    closed = client.post(f"/api/employer/postings/{posting_id}/close", headers=employer)
    assert closed.status_code == 200
    assert closed.json()["status"] == "closed"


# ---------------------------------------------------------------------------
# Cover letter studio
# ---------------------------------------------------------------------------
def _seed_candidate_profile(db: Session) -> User:  # noqa: F821
    from app.models.education import EducationRecord
    from app.models.profile import Profile
    from app.models.project import Project
    from app.models.skill import Skill
    from app.models.user import User
    from app.models.user_skill import UserSkill
    from app.models.work_history import WorkHistory

    user = db.scalar(select(User).where(User.email == "letter-user@example.com"))
    assert user is not None
    profile = db.scalar(select(Profile).where(Profile.user_id == user.id))
    assert profile is not None
    profile.headline = "Data analyst focused on SQL and Python reporting"
    profile.bio = "I turn operational data into reliable dashboards for stakeholders."
    profile.location = "Dhaka"
    db.add(profile)

    python = db.scalar(select(Skill).where(Skill.slug == "python"))
    pandas = db.scalar(select(Skill).where(Skill.slug == "pandas"))
    assert python is not None and pandas is not None
    db.add(
        UserSkill(
            user_id=user.id, skill_id=python.id, proficiency=4, confirmed=True
        )
    )
    # Unconfirmed skills must never appear in the letter.
    db.add(
        UserSkill(
            user_id=user.id, skill_id=pandas.id, proficiency=5, confirmed=False
        )
    )
    db.add(
        WorkHistory(
            user_id=user.id,
            employer="Acme Analytics",
            title="Junior Data Analyst",
            start_date=date(2023, 1, 1),
            end_date=date(2025, 1, 1),
            confirmed=True,
        )
    )
    db.add(
        WorkHistory(
            user_id=user.id,
            employer="Unconfirmed Corp",
            title="Claimed Role",
            start_date=date(2020, 1, 1),
            end_date=date(2021, 1, 1),
            confirmed=False,
        )
    )
    db.add(
        Project(
            user_id=user.id,
            title="Sales Forecasting Dashboard",
            description="Built a dashboard from monthly sales data.",
            tech_stack=["python"],
        )
    )
    db.add(
        EducationRecord(
            user_id=user.id,
            institution="University of Dhaka",
            degree="BSc",
            field_of_study="Statistics",
        )
    )
    db.commit()
    return user


def test_cover_letter_is_truth_bounded_stored_editable_and_downloadable(
    client: TestClient, market_users, db: Session, role_seed
) -> None:
    letters_headers, _ = _register(
        client, "letter-user@example.com", name="Letter Writer"
    )
    db_user = _seed_candidate_profile(db)
    assert db_user.email == "letter-user@example.com"

    analyst = role_seed[2]  # SQL, Python, Pandas, PostgreSQL
    posting = _admin_publish(client, market_users["admin"], job_role_id=analyst.id)

    generated = client.post(
        f"/api/postings/{posting['id']}/cover-letter", headers=letters_headers
    )
    assert generated.status_code == 201, generated.text
    letter = generated.json()
    markdown = letter["markdown"]
    assert letter["tracker_entry_id"] is not None
    assert "Machine Learning Engineer" in markdown or "Data Analyst" in markdown
    assert "Acme Analytics" in markdown
    assert "University of Dhaka" in markdown
    assert "Sales Forecasting Dashboard" in markdown
    assert "Python" in markdown
    # The role's missing skills and unconfirmed profile rows are kept out.
    assert "Pandas" not in markdown
    assert "PostgreSQL" not in markdown
    assert "Unconfirmed Corp" not in markdown
    assert "Claimed Role" not in markdown

    entry_id = letter["tracker_entry_id"]
    stored = client.get(f"/api/tracker/{entry_id}/cover-letter", headers=letters_headers)
    assert stored.status_code == 200
    assert stored.json()["markdown"] == markdown
    entries = client.get("/api/tracker", headers=letters_headers).json()
    assert entries[0]["has_cover_letter"] is True

    # The candidate edits the draft; the edited version is what downloads.
    edited_text = "# Cover Letter\n\nThank you for your time.\n"
    updated = client.put(
        f"/api/tracker/{entry_id}/cover-letter",
        json={"markdown": edited_text},
        headers=letters_headers,
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["markdown"] == edited_text

    for url in [
        f"/api/tracker/{entry_id}/cover-letter/download?format=md",
        f"/api/postings/{posting['id']}/cover-letter/download?format=md",
    ]:
        downloaded = client.get(url, headers=letters_headers)
        assert downloaded.status_code == 200, downloaded.text
        assert downloaded.headers["content-type"].startswith("text/markdown")
        assert downloaded.text == edited_text
        assert "attachment" in downloaded.headers["content-disposition"]

    docx = client.get(
        f"/api/tracker/{entry_id}/cover-letter/download?format=docx",
        headers=letters_headers,
    )
    assert docx.status_code == 200
    assert docx.content[:2] == b"PK"
    assert ".docx" in docx.headers["content-disposition"]

    # Blank edits are rejected.
    blank = client.put(
        f"/api/tracker/{entry_id}/cover-letter",
        json={"markdown": "   "},
        headers=letters_headers,
    )
    assert blank.status_code == 422

    # Other users have no letter and no access to this tracker entry.
    assert (
        client.get(
            f"/api/tracker/{entry_id}/cover-letter", headers=market_users["other"]
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/postings/{posting['id']}/cover-letter/download", headers=market_users["other"]
        ).status_code
        == 404
    )


def test_cover_letter_generation_for_a_tracked_manual_job_and_missing_downloads(
    client: TestClient, market_users
) -> None:
    headers = market_users["user"]
    entry = client.post(
        "/api/tracker",
        json={"title": "Backend Engineer", "company_name": "Example Co", "stage": "bookmarked"},
        headers=headers,
    )
    assert entry.status_code == 201
    entry_id = entry.json()["id"]

    assert client.get(f"/api/tracker/{entry_id}/cover-letter", headers=headers).status_code == 404
    assert (
        client.get(f"/api/tracker/{entry_id}/cover-letter/download", headers=headers).status_code
        == 404
    )

    generated = client.post(f"/api/tracker/{entry_id}/cover-letter", headers=headers)
    assert generated.status_code == 201, generated.text
    assert "Example Co" in generated.json()["markdown"]
    assert "Backend Engineer" in generated.json()["markdown"]
    # Generating for a bookmarked entry moves it into the active pipeline.
    assert (
        client.get(f"/api/tracker/{entry_id}", headers=headers).json()["stage"] == "applying"
    )

    posting = _admin_publish(client, market_users["admin"], title="Unlettered Role")
    assert (
        client.get(
            f"/api/postings/{posting['id']}/cover-letter/download", headers=headers
        ).status_code
        == 404
    )


def test_cover_letter_post_requires_visible_posting_and_auth(
    client: TestClient, market_users
) -> None:
    posting = _admin_publish(client, market_users["admin"])
    draft = client.post(
        "/api/admin/postings", json=_posting_payload(title="Hidden Draft"), headers=market_users["admin"]
    ).json()
    assert client.post(f"/api/postings/{posting['id']}/cover-letter").status_code == 401
    assert (
        client.post(f"/api/postings/{draft['id']}/cover-letter", headers=market_users["user"]).status_code
        == 404
    )


# ---------------------------------------------------------------------------
# Posting trust checks & moderation reports
# ---------------------------------------------------------------------------
def test_trust_checks_are_transparent_and_derived_from_posting_data(
    client: TestClient, market_users
) -> None:
    clean = _admin_publish(client, market_users["admin"])
    detail = client.get(f"/api/postings/{clean['id']}").json()
    trust = detail["trust"]
    assert trust is not None
    checks = {check["key"]: check for check in trust["checks"]}
    assert set(checks) == {
        "salary_disclosure",
        "deadline",
        "freshness",
        "company_website",
        "application_destination",
        "description_detail",
        "suspicious_phrases",
    }
    assert all(check["status"] == "pass" for check in checks.values())
    assert trust["passed"] == 7
    assert trust["warnings"] == 0
    assert trust["unknown"] == 0
    assert "7 passed" in trust["summary"]
    assert "score" not in trust  # deliberately no opaque aggregate score

    risky = _admin_publish(
        client,
        market_users["admin"],
        title="Quick Cash Role",
        company_website=None,
        external_apply_url="https://forms.example.net/collect",
        salary_min=None,
        salary_max=None,
        application_deadline=None,
        description="Earn money fast. Pay a small registration fee to start.",
        responsibilities=[],
        requirements=[],
        skills=[],
    )
    risky_trust = client.get(f"/api/postings/{risky['id']}").json()["trust"]
    rchecks = {check["key"]: check for check in risky_trust["checks"]}
    assert rchecks["salary_disclosure"]["status"] == "warn"
    assert rchecks["deadline"]["status"] == "unknown"
    assert rchecks["company_website"]["status"] == "warn"
    assert rchecks["application_destination"]["status"] == "unknown"
    assert rchecks["description_detail"]["status"] == "warn"
    assert rchecks["suspicious_phrases"]["status"] == "warn"
    assert "registration fee" in rchecks["suspicious_phrases"]["detail"]
    assert risky_trust["warnings"] == 4
    assert risky_trust["unknown"] == 2
    assert risky_trust["passed"] == 1  # freshness only

    # An external link on a different host from the company website warns.
    mismatched = _admin_publish(
        client,
        market_users["admin"],
        title="Host Mismatch",
        external_apply_url="https://other-host.example/apply",
    )
    mchecks = {
        check["key"]: check
        for check in client.get(f"/api/postings/{mismatched['id']}").json()["trust"]["checks"]
    }
    assert mchecks["application_destination"]["status"] == "warn"
    assert "differs" in mchecks["application_destination"]["detail"]

    # A subdomain of the company website is treated as the same destination.
    subdomain = _admin_publish(
        client,
        market_users["admin"],
        title="Subdomain Apply",
        company_website="https://example.com",
        external_apply_url="https://jobs.example.com/apply",
    )
    schecks = {
        check["key"]: check
        for check in client.get(f"/api/postings/{subdomain['id']}").json()["trust"]["checks"]
    }
    assert schecks["application_destination"]["status"] == "pass"


def test_posting_report_lifecycle_and_admin_moderation_queue(
    client: TestClient, market_users
) -> None:
    posting = _admin_publish(client, market_users["admin"], title="Suspicious Role")
    draft = client.post(
        "/api/admin/postings", json=_posting_payload(title="Draft Role"), headers=market_users["admin"]
    ).json()

    assert (
        client.post(
            f"/api/postings/{posting['id']}/report",
            json={"reason": "scam"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            f"/api/postings/{draft['id']}/report",
            json={"reason": "scam"},
            headers=market_users["user"],
        ).status_code
        == 404
    )

    reported = client.post(
        f"/api/postings/{posting['id']}/report",
        json={"reason": "scam", "details": "  Asked for a payment.  "},
        headers=market_users["user"],
    )
    assert reported.status_code == 201, reported.text
    report = reported.json()
    assert report["reason"] == "scam"
    assert report["details"] == "Asked for a payment."
    assert report["status"] == "open"
    assert report["reporter_email"] == "market-user@example.com"
    assert report["posting_title"] == "Suspicious Role"

    duplicate = client.post(
        f"/api/postings/{posting['id']}/report",
        json={"reason": "misleading"},
        headers=market_users["user"],
    )
    assert duplicate.status_code == 409

    # A different user can report the same posting.
    second = client.post(
        f"/api/postings/{posting['id']}/report",
        json={"reason": "expired", "details": "   "},
        headers=market_users["other"],
    )
    assert second.status_code == 201
    assert second.json()["details"] is None

    # Only admins see or dispose of the queue.
    assert (
        client.get("/api/admin/posting-reports", headers=market_users["user"]).status_code == 403
    )
    queue = client.get("/api/admin/posting-reports", headers=market_users["admin"])
    assert queue.status_code == 200
    assert queue.json()["total"] == 2
    filtered = client.get(
        f"/api/admin/posting-reports?status=open&posting_id={posting['id']}",
        headers=market_users["admin"],
    ).json()
    assert filtered["total"] == 2
    assert filtered["items"][0]["id"] == second.json()["id"]

    resolved = client.patch(
        f"/api/admin/posting-reports/{report['id']}",
        json={"status": "resolved", "resolution_note": "Posting archived after review."},
        headers=market_users["admin"],
    )
    assert resolved.status_code == 200, resolved.text
    resolved_body = resolved.json()
    assert resolved_body["status"] == "resolved"
    assert resolved_body["resolution_note"] == "Posting archived after review."
    assert resolved_body["reviewed_by_id"] is not None
    assert resolved_body["reviewed_at"] is not None

    assert (
        client.patch(
            "/api/admin/posting-reports/999999",
            json={"status": "dismissed"},
            headers=market_users["admin"],
        ).status_code
        == 404
    )

    overview = client.get("/api/admin/overview", headers=market_users["admin"]).json()
    assert overview["open_reports"] == 1


# ---------------------------------------------------------------------------
# Application analytics
# ---------------------------------------------------------------------------
def _track(client: TestClient, headers, **payload) -> dict:
    response = client.post("/api/tracker", json=payload, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_tracker_analytics_exposes_numerators_denominators_and_lists(
    client: TestClient, market_users
) -> None:
    headers = market_users["user"]
    today = date.today()

    # Fresh user: zero entries, undefined rates (None, not 0%).
    empty = client.get("/api/tracker/analytics", headers=headers)
    assert empty.status_code == 200
    empty_body = empty.json()
    assert empty_body["total_entries"] == 0
    assert empty_body["active_entries"] == 0
    for rate in empty_body["rates"]:
        assert rate["denominator"] == 0
        assert rate["rate_pct"] is None
    assert {stage["stage"] for stage in empty_body["stages"]} == {
        "bookmarked",
        "applying",
        "applied",
        "interviewing",
        "offer",
        "accepted",
        "rejected",
        "withdrawn",
    }
    assert all(stage["count"] == 0 for stage in empty_body["stages"])

    old_date = (today - timedelta(days=30)).isoformat()
    recent_date = (today - timedelta(days=2)).isoformat()
    overdue_date = (today - timedelta(days=5)).isoformat()
    future_date = (today + timedelta(days=3)).isoformat()

    # 1. Bookmarked — not submitted.
    _track(client, headers, title="Bookmarked", company_name="A", stage="bookmarked")
    # 2. Applied long ago — stale (>14 days), no follow-up.
    _track(
        client,
        headers,
        title="Stale Applied",
        company_name="B",
        stage="applied",
        applied_at=old_date,
    )
    # 3. Interviewing — submitted, in interview, overdue follow-up.
    _track(
        client,
        headers,
        title="Interviewing",
        company_name="C",
        stage="interviewing",
        applied_at=recent_date,
        follow_up_date=overdue_date,
    )
    # 4. Offer — submitted, interview+offer, future follow-up (not overdue).
    _track(
        client,
        headers,
        title="Offer Role",
        company_name="D",
        stage="offer",
        applied_at=recent_date,
        follow_up_date=future_date,
    )
    # 5. Rejected — terminal, submitted, outcome; overdue follow-up ignored.
    _track(
        client,
        headers,
        title="Rejected Role",
        company_name="E",
        stage="rejected",
        applied_at=recent_date,
        follow_up_date=overdue_date,
    )
    # 6. Withdrawn — terminal, no applied_at, not submitted.
    _track(
        client,
        headers,
        title="Withdrawn",
        company_name="F",
        stage="withdrawn",
        follow_up_date=overdue_date,
    )

    analytics = client.get("/api/tracker/analytics", headers=headers)
    assert analytics.status_code == 200
    body = analytics.json()
    assert body["total_entries"] == 6
    # active = everything except accepted/rejected/withdrawn
    assert body["active_entries"] == 4
    stage_counts = {item["stage"]: item["count"] for item in body["stages"]}
    assert stage_counts["bookmarked"] == 1
    assert stage_counts["applied"] == 1
    assert stage_counts["interviewing"] == 1
    assert stage_counts["offer"] == 1
    assert stage_counts["rejected"] == 1
    assert stage_counts["withdrawn"] == 1

    rates = {rate["key"]: rate for rate in body["rates"]}
    # Submitted = entries with applied_at or post-application stage: entries 2,3,4,5 = 4.
    # Outcome recorded = past Applied (interviewing, offer, rejected) = 3 of 4.
    assert rates["outcome_recorded"]["numerator"] == 3
    assert rates["outcome_recorded"]["denominator"] == 4
    assert rates["outcome_recorded"]["rate_pct"] == 75.0
    # Interview or beyond = interviewing, offer = 2 of 4.
    assert rates["interview_or_beyond"]["numerator"] == 2
    assert rates["interview_or_beyond"]["denominator"] == 4
    assert rates["interview_or_beyond"]["rate_pct"] == 50.0
    # Offer or beyond = offer = 1 of 4.
    assert rates["offer_or_beyond"]["numerator"] == 1
    assert rates["offer_or_beyond"]["denominator"] == 4
    assert rates["offer_or_beyond"]["rate_pct"] == 25.0
    for rate in rates.values():
        assert rate["definition"]

    overdue = body["overdue_follow_ups"]
    assert [item["title"] for item in overdue] == ["Interviewing"]
    assert overdue[0]["days_overdue"] == 5
    assert overdue[0]["follow_up_date"] == overdue_date

    stale = body["stale_applications"]
    assert [item["title"] for item in stale] == ["Stale Applied"]
    assert stale[0]["days_stale"] == 30
    assert body["stale_threshold_days"] == 14

    # Another user's analytics are computed from their own rows only.
    other = client.get("/api/tracker/analytics", headers=market_users["other"]).json()
    assert other["total_entries"] == 0
    assert other["overdue_follow_ups"] == []
    assert other["stale_applications"] == []


def test_tracker_analytics_requires_auth_and_counts_accepted_offer(
    client: TestClient, market_users
) -> None:
    assert client.get("/api/tracker/analytics").status_code == 401
    headers = market_users["user"]
    today = date.today()
    _track(
        client,
        headers,
        title="Accepted Role",
        company_name="G",
        stage="accepted",
        applied_at=(today - timedelta(days=3)).isoformat(),
        follow_up_date=(today - timedelta(days=1)).isoformat(),
    )
    body = client.get("/api/tracker/analytics", headers=headers).json()
    assert body["total_entries"] == 1
    assert body["active_entries"] == 0
    rates = {rate["key"]: rate for rate in body["rates"]}
    assert rates["offer_or_beyond"]["numerator"] == 1
    assert rates["offer_or_beyond"]["denominator"] == 1
    assert rates["offer_or_beyond"]["rate_pct"] == 100.0
    # Terminal stage: no overdue follow-up, no stale list.
    assert body["overdue_follow_ups"] == []
    assert body["stale_applications"] == []
