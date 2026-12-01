"""Guest demo sessions: minting, demo data, and the read-only guard.

The guest is the shared account behind ``POST /api/auth/guest``. A visitor
becomes the guest with no credentials, sees a realistic demo profile, and
cannot change anything — the guard in ``app/main.py`` refuses every write
except refresh and logout.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.security import decode_access_token
from app.models.user import User, UserRole
from app.services.guest_service import GUEST_EMAIL

GUEST = "/api/auth/guest"


def _guest_headers(client: TestClient) -> dict[str, str]:
    """Mint a guest session and return an Authorization header for it."""
    response = client.post(GUEST)
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


# ---------------------------------------------------------------------------
# Minting
# ---------------------------------------------------------------------------
def test_guest_endpoint_mints_a_guest_token(client: TestClient) -> None:
    response = client.post(GUEST)
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == GUEST_EMAIL
    assert body["user"]["role"] == "guest"
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert "password_hash" not in response.text

    payload = decode_access_token(body["access_token"])
    assert payload["role"] == "guest"
    assert payload["sub"] == str(body["user"]["id"])


def test_guest_endpoint_is_idempotent(client: TestClient, db: Session) -> None:
    first = client.post(GUEST).json()
    second = client.post(GUEST).json()
    assert first["user"]["id"] == second["user"]["id"]
    guests = db.query(User).filter(User.email == GUEST_EMAIL).all()
    assert len(guests) == 1
    assert guests[0].role == UserRole.GUEST


def test_guest_cannot_sign_in_with_a_password(client: TestClient) -> None:
    """The account has no usable password, and login refuses the role anyway."""
    client.post(GUEST)
    response = client.post(
        "/api/auth/login", json={"email": GUEST_EMAIL, "password": "whatever"}
    )
    assert response.status_code == 401
    assert response.json()["error"]["message"] == "Email or password is incorrect."


# ---------------------------------------------------------------------------
# Demo data
# ---------------------------------------------------------------------------
def test_guest_sees_the_demo_profile(client: TestClient, taxonomy_seed) -> None:
    """The taxonomy fixture holds 18 skills; the demo spec names 17, of which
    3 exist there. The rest are skipped with a warning, never an error, so a
    taxonomy edit cannot break guest login."""
    headers = _guest_headers(client)

    profile = client.get("/api/profile", headers=headers)
    assert profile.status_code == 200
    assert profile.json()["headline"] == "LLM Application Engineer"

    skills = client.get("/api/skills", headers=headers)
    assert skills.status_code == 200
    by_slug = {row["slug"]: row for row in skills.json()}
    assert set(by_slug) == {"python", "fastapi", "docker"}
    assert by_slug["python"]["proficiency"] == 5

    projects = client.get("/api/projects", headers=headers)
    assert projects.status_code == 200
    assert [row["title"] for row in projects.json()["items"]] == [
        "Retrieval-augmented assistant"
    ]

    education = client.get("/api/education", headers=headers)
    assert education.status_code == 200
    assert len(education.json()["items"]) == 1
    assert education.json()["items"][0]["degree"] == "BSc"


def test_guest_can_read_the_dashboard_and_runs(client: TestClient, taxonomy_seed) -> None:
    headers = _guest_headers(client)
    assert client.get("/api/dashboard/summary", headers=headers).status_code == 200
    runs = client.get("/api/recommendations/runs", headers=headers)
    assert runs.status_code == 200
    assert runs.json()["items"] == []


# ---------------------------------------------------------------------------
# The read-only guard
# ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    "method,path,body",
    [
        ("POST", "/api/skills", {"skill_id": 1, "proficiency": 4}),
        ("PATCH", "/api/auth/me", {"name": "Hacked"}),
        ("DELETE", "/api/auth/me", None),
        ("POST", "/api/feedback", {"message": "hello"}),
        ("POST", "/api/mentor/ask", {"message": "hello"}),
        ("POST", "/api/recommendations", {}),
        ("POST", "/api/skill-gap/1/learning-path", {}),
    ],
)
def test_guest_writes_are_refused(
    client: TestClient, method: str, path: str, body: dict | None
) -> None:
    """Every write is refused with the same envelope, before the route runs —
    so the body does not even need to be valid for the refusal to hold."""
    headers = _guest_headers(client)
    response = client.request(method, path, headers=headers, json=body)
    assert response.status_code == 403, response.text
    error = response.json()["error"]
    assert error["code"] == "guest_read_only"
    assert set(response.json()) == {"error"}
    assert set(error) == {"code", "message", "errors"}


def test_guest_can_refresh_and_log_out(client: TestClient) -> None:
    """The two writes a guest session needs are allowlisted: refresh keeps
    the session alive, logout ends it."""
    headers = _guest_headers(client)
    refresh = client.post("/api/auth/refresh", headers=headers, json={})
    assert refresh.status_code == 200, refresh.text
    assert refresh.json()["user"]["role"] == "guest"
    assert client.post("/api/auth/logout", headers=headers).status_code == 204


def test_a_forged_token_still_gets_401_not_403(client: TestClient) -> None:
    """The guard only reads a role it can decode. A token it cannot decode
    passes through, and the route answers 401 exactly as it does today."""
    response = client.post(
        "/api/skills",
        headers={"Authorization": "Bearer not-a-token"},
        json={"skill_id": 1, "proficiency": 4},
    )
    assert response.status_code == 401


def test_a_normal_user_can_still_write(
    client: TestClient, auth_client, taxonomy_seed
) -> None:
    """Control: the guard changes nothing for a real account."""
    authed, _user = auth_client()
    python = next(skill.id for skill in taxonomy_seed if skill.slug == "python")
    created = authed.post("/api/skills", json={"skill_id": python, "proficiency": 4})
    assert created.status_code == 201, created.text
