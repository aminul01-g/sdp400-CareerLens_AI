"""User LLM provider configurations (LLM settings).

The properties under test, in the order they matter:

* a stored key is sealed at rest and **never** appears in a response, an
  audit row, or a log-shaped value;
* a user's saved default provider is what their AI features actually call,
  and it beats the deployment's environment provider;
* with no saved provider, the environment behaviour is unchanged;
* everything is owner-scoped: another user's configuration is a 404;
* a connection test proves reachability, credential acceptance and that the
  named model answers — and its failures are data, not provider text.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.credentials import (
    CredentialDecryptionError,
    decrypt_api_key,
    encrypt_api_key,
)
from app.ml import groq as groq_client
from app.models.audit import AuditLog
from app.models.llm_provider import LlmProviderConfig

USER_SECRET = "gsk-user-secret-that-must-not-leak-1234567890"
OTHER_SECRET = "sk-other-secret-that-must-not-leak-abcdefghij"


def _create(client: TestClient, **overrides) -> dict:
    payload = {
        "provider_key": "groq",
        "model": "openai/gpt-oss-120b",
        "api_key": USER_SECRET,
    }
    payload.update(overrides)
    response = client.post("/api/ai/providers", json=payload)
    assert response.status_code == 201, response.text
    return response.json()


def _saved(db: Session, user_id: int) -> list[LlmProviderConfig]:
    return list(
        db.scalars(
            select(LlmProviderConfig)
            .where(LlmProviderConfig.user_id == user_id)
            .order_by(LlmProviderConfig.id)
        ).all()
    )


# --------------------------------------------------------------------------- #
# Encryption at rest
# --------------------------------------------------------------------------- #
def test_a_provider_key_is_sealed_at_rest_and_round_trips() -> None:
    sealed = encrypt_api_key(USER_SECRET)
    assert sealed.startswith("v1.")
    assert USER_SECRET not in sealed
    assert decrypt_api_key(sealed) == USER_SECRET


def test_a_tampered_or_foreign_ciphertext_fails_closed() -> None:
    sealed = encrypt_api_key(USER_SECRET)
    tampered = sealed[:-4] + "AAAA"
    with pytest.raises(CredentialDecryptionError):
        decrypt_api_key(tampered)
    other = Settings(
        jwt_secret_key="a-completely-different-signing-secret-of-length-40+"
    )
    with pytest.raises(CredentialDecryptionError):
        decrypt_api_key(sealed, settings=other)


# --------------------------------------------------------------------------- #
# Presets and CRUD
# --------------------------------------------------------------------------- #
def test_presets_are_served_without_any_credential(
    client: TestClient, auth_client
) -> None:
    auth_client()
    response = client.get("/api/ai/providers/presets")
    assert response.status_code == 200
    presets = {p["key"]: p for p in response.json()}
    assert presets["groq"]["base_url"] == "https://api.groq.com/openai/v1"
    assert "openai/gpt-oss-120b" in presets["groq"]["suggested_models"]
    assert presets["ollama"]["requires_api_key"] is False
    assert USER_SECRET not in response.text


def test_the_first_saved_provider_becomes_the_default_and_never_returns_the_key(
    client: TestClient, auth_client, db: Session
) -> None:
    _auth, user = auth_client()
    created = _create(client, label="My Groq key")
    assert created["is_default"] is True
    assert created["provider_key"] == "groq"
    assert created["base_url"] == "https://api.groq.com/openai/v1"
    assert created["has_api_key"] is True
    assert created["api_key_masked"] == "••••••••"
    assert USER_SECRET not in str(created)

    rows = _saved(db, user.id)
    assert len(rows) == 1
    assert rows[0].api_key_encrypted.startswith("v1.")
    assert USER_SECRET not in rows[0].api_key_encrypted
    assert decrypt_api_key(rows[0].api_key_encrypted) == USER_SECRET


def test_saving_a_second_default_switches_the_default(
    client: TestClient, auth_client, db: Session
) -> None:
    _auth, user = auth_client()
    first = _create(client)
    second = _create(
        client,
        provider_key="openai",
        model="gpt-4o-mini",
        api_key=OTHER_SECRET,
        is_default=True,
    )
    assert second["is_default"] is True
    rows = _saved(db, user.id)
    by_id = {row.id: row for row in rows}
    assert by_id[first["id"]].is_default is False
    assert by_id[second["id"]].is_default is True

    # Exactly one default survives the switch.
    listing = client.get("/api/ai/providers").json()
    assert [c["id"] for c in listing if c["is_default"]] == [second["id"]]


def test_update_keeps_the_key_when_none_is_sent_and_rotates_when_one_is(
    client: TestClient, auth_client, db: Session
) -> None:
    _auth, user = auth_client()
    created = _create(client)

    updated = client.patch(
        f"/api/ai/providers/{created['id']}",
        json={"label": "Renamed", "model": "openai/gpt-oss-20b", "api_key": ""},
    )
    assert updated.status_code == 200, updated.text
    row = _saved(db, user.id)[0]
    assert decrypt_api_key(row.api_key_encrypted) == USER_SECRET

    rotated = client.patch(
        f"/api/ai/providers/{created['id']}", json={"api_key": OTHER_SECRET}
    )
    assert rotated.status_code == 200
    assert OTHER_SECRET not in rotated.text
    row = _saved(db, user.id)[0]
    assert decrypt_api_key(row.api_key_encrypted) == OTHER_SECRET


def test_a_keyed_provider_cannot_be_cleared_to_keyless(
    client: TestClient, auth_client
) -> None:
    auth_client()
    created = _create(client)
    response = client.patch(
        f"/api/ai/providers/{created['id']}", json={"clear_api_key": True}
    )
    assert response.status_code == 422
    errors = response.json()["error"]["errors"]
    assert any(e["field"] == "api_key" for e in errors)


def test_set_default_endpoint(client: TestClient, auth_client, db: Session) -> None:
    _auth, user = auth_client()
    first = _create(client)
    second = _create(
        client, provider_key="openai", model="gpt-4o-mini", api_key=OTHER_SECRET
    )
    response = client.post(f"/api/ai/providers/{second['id']}/default")
    assert response.status_code == 200
    assert response.json()["is_default"] is True
    rows = {row.id: row for row in _saved(db, user.id)}
    assert rows[first["id"]].is_default is False


def test_deleting_the_default_promotes_the_oldest_remaining(
    client: TestClient, auth_client, db: Session
) -> None:
    _auth, user = auth_client()
    first = _create(client)
    second = _create(
        client, provider_key="openai", model="gpt-4o-mini", api_key=OTHER_SECRET
    )
    third = _create(client, label="Spare Groq", model="openai/gpt-oss-20b")

    response = client.delete(f"/api/ai/providers/{first['id']}")
    assert response.status_code == 204
    rows = _saved(db, user.id)
    assert [row.id for row in rows] == [second["id"], third["id"]]
    assert rows[0].is_default is True

    assert client.delete(f"/api/ai/providers/{second['id']}").status_code == 204
    assert client.delete(f"/api/ai/providers/{third['id']}").status_code == 204
    assert _saved(db, user.id) == []
    # And their credentials went with them: nothing decryptable remains.
    assert client.get("/api/ai/providers").json() == []


def test_another_users_configuration_is_a_404_everywhere(
    client: TestClient, auth_client
) -> None:
    _auth, _owner = auth_client()
    created = _create(client)

    _auth2, _other = auth_client()  # fresh user, header now theirs
    assert client.get(f"/api/ai/providers/{created['id']}").status_code == 404
    assert (
        client.patch(
            f"/api/ai/providers/{created['id']}", json={"label": "Hijacked"}
        ).status_code
        == 404
    )
    assert client.post(f"/api/ai/providers/{created['id']}/default").status_code == 404
    assert client.post(f"/api/ai/providers/{created['id']}/test").status_code == 404
    assert client.delete(f"/api/ai/providers/{created['id']}").status_code == 404
    assert client.get("/api/ai/providers").json() == []


def test_creation_is_audited_without_the_credential(
    client: TestClient, auth_client, db: Session
) -> None:
    _auth, user = auth_client()
    _create(client)
    row = db.scalar(
        select(AuditLog).where(AuditLog.action == "llm_provider.created")
    )
    assert row is not None
    assert row.actor_id == user.id
    assert USER_SECRET not in str(row.changes)
    assert row.changes["provider_key"] == "groq"
    assert row.changes["has_api_key"] is True


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize(
    "payload",
    [
        {"provider_key": "not-a-provider", "model": "m", "api_key": "k"},
        {"provider_key": "groq", "model": "m"},  # key required for groq
        {"provider_key": "groq", "model": "m", "api_key": "k",
         "base_url": "http://api.groq.com/openai/v1"},  # cleartext remote
        {"provider_key": "custom", "model": "m",
         "base_url": "https://localhost:8443/v1"},  # https to localhost
        {"provider_key": "custom", "model": "m",
         "base_url": "https://169.254.169.254/latest"},  # metadata address
        {"provider_key": "custom", "model": "m",
         "base_url": "https://user:pass@api.example.com/v1"},  # credentials in URL
        {"provider_key": "custom", "model": "two words",
         "base_url": "https://api.example.com/v1"},
    ],
)
def test_invalid_configurations_are_refused(
    client: TestClient, auth_client, payload
) -> None:
    auth_client()
    response = client.post("/api/ai/providers", json=payload)
    assert response.status_code == 422, payload
    assert response.json()["error"]["code"] == "invalid_provider_config"


def test_a_local_keyless_endpoint_is_accepted(
    client: TestClient, auth_client
) -> None:
    auth_client()
    created = _create(
        client,
        provider_key="ollama",
        base_url="http://localhost:11434/v1",
        model="llama3.1",
        api_key="",
    )
    assert created["has_api_key"] is False
    assert created["api_key_masked"] == ""


def test_an_ipv6_loopback_local_endpoint_is_accepted(
    client: TestClient, auth_client
) -> None:
    """``[::1]`` is loopback for a local model server, not a reserved address."""
    auth_client()
    created = _create(
        client,
        provider_key="ollama",
        base_url="http://[::1]:11434/v1",
        model="llama3.1",
        api_key="",
    )
    assert created["base_url"] == "http://[::1]:11434/v1"


def test_a_pasted_chat_completions_url_is_trimmed_to_the_base(
    client: TestClient, auth_client
) -> None:
    auth_client()
    created = _create(
        client,
        provider_key="custom",
        base_url="https://api.example.com/v1/chat/completions",
        model="some-model",
        api_key="k",
    )
    assert created["base_url"] == "https://api.example.com/v1"


# --------------------------------------------------------------------------- #
# Connection testing and model discovery
# --------------------------------------------------------------------------- #
def test_connection_test_proves_reachability_and_the_model_answers(
    client: TestClient, auth_client, groq, monkeypatch
) -> None:
    auth_client()
    seen: dict = {}

    def _list_models(**kwargs):
        seen.update(kwargs)
        return ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]

    monkeypatch.setattr(groq_client, "list_models", _list_models)
    groq.reply("OK")

    response = client.post(
        "/api/ai/providers/test",
        json={
            "provider_key": "groq",
            "model": "openai/gpt-oss-120b",
            "api_key": USER_SECRET,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True
    assert body["status"] == "ok"
    assert body["model_listed"] is True
    assert body["models_available"] == 2
    assert body["latency_ms"] is not None
    assert seen["api_key"] == USER_SECRET
    assert USER_SECRET not in response.text
    # The named model was asked to answer, with the user's credential.
    assert groq.calls[0]["api_key"] == USER_SECRET
    assert groq.calls[0]["model"] == "openai/gpt-oss-120b"


def test_a_keyless_local_provider_can_be_tested(
    client: TestClient, auth_client, monkeypatch
) -> None:
    """A keyless endpoint (Ollama) must pass both steps without a credential.

    Regression test: ``groq.complete`` used to reject an empty key even when
    the preset declared ``requires_api_key=False``, so a reachable local model
    server failed the connection test and every generation with 503.
    """
    auth_client()
    seen: list[dict] = []

    class _FakeResponse:
        def __init__(self, payload: dict) -> None:
            self._body = json.dumps(payload).encode()

        def read(self) -> bytes:
            return self._body

        def __enter__(self):
            return self

        def __exit__(self, *exc) -> bool:
            return False

    def _open(request, timeout=None):
        seen.append(
            {
                "method": request.get_method(),
                "url": request.full_url,
                "authorization": request.get_header("Authorization"),
            }
        )
        if request.get_method() == "GET":
            return _FakeResponse({"data": [{"id": "llama3.1"}]})
        return _FakeResponse({"choices": [{"message": {"content": "OK"}}]})

    monkeypatch.setattr(groq_client, "_urlopen", _open)
    response = client.post(
        "/api/ai/providers/test",
        json={
            "provider_key": "ollama",
            "base_url": "http://localhost:11434/v1",
            "model": "llama3.1",
            "api_key": "",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is True, body
    assert body["status"] == "ok"
    assert [call["method"] for call in seen] == ["GET", "POST"]
    assert all(call["authorization"] is None for call in seen)
    assert seen[1]["url"] == "http://localhost:11434/v1/chat/completions"


def test_a_connection_test_whose_host_resolves_privately_is_refused(
    client: TestClient, auth_client, monkeypatch
) -> None:
    """A public-looking hostname that resolves inward must not be contacted."""
    auth_client()

    def _resolve(hostname, port, type=0):
        import socket

        return [
            (
                socket.AF_INET,
                socket.SOCK_STREAM,
                6,
                "",
                ("10.0.0.5", port),
            )
        ]

    def _must_not_open(*args, **kwargs):
        raise AssertionError("the opener was reached despite the address guard")

    monkeypatch.setattr(groq_client.socket, "getaddrinfo", _resolve)
    monkeypatch.setattr(groq_client._OPENER, "open", _must_not_open)
    response = client.post(
        "/api/ai/providers/test",
        json={
            "provider_key": "custom",
            "base_url": "https://internal.example/v1",
            "model": "m",
            "api_key": "k",
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ok"] is False
    assert body["status"] == "invalid_request"


def test_connection_test_reports_auth_failure_as_data(
    client: TestClient, auth_client, monkeypatch
) -> None:
    auth_client()

    def _list_models(**kwargs):
        raise groq_client.GroqAuthenticationError("provider rejected (401)")

    monkeypatch.setattr(groq_client, "list_models", _list_models)
    response = client.post(
        "/api/ai/providers/test",
        json={"provider_key": "groq", "model": "m", "api_key": "bad-key"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is False
    assert body["status"] == "authentication_failed"
    assert "bad-key" not in response.text


def test_connection_test_reports_an_unlisted_model_without_calling_it(
    client: TestClient, auth_client, groq, monkeypatch
) -> None:
    auth_client()
    monkeypatch.setattr(
        groq_client, "list_models", lambda **kw: ["some/other-model"]
    )
    response = client.post(
        "/api/ai/providers/test",
        json={
            "provider_key": "groq",
            "model": "openai/gpt-oss-120b",
            "api_key": USER_SECRET,
        },
    )
    body = response.json()
    assert body["ok"] is False
    assert body["status"] == "model_not_found"
    assert groq.calls == [], "the model was called despite not being listed"


def test_testing_a_saved_provider_records_the_outcome_on_it(
    client: TestClient, auth_client, groq, monkeypatch
) -> None:
    auth_client()
    created = _create(client)
    monkeypatch.setattr(
        groq_client, "list_models", lambda **kw: ["openai/gpt-oss-120b"]
    )
    groq.reply("OK")
    response = client.post(f"/api/ai/providers/{created['id']}/test")
    assert response.status_code == 200
    assert response.json()["ok"] is True

    reread = client.get(f"/api/ai/providers/{created['id']}").json()
    assert reread["last_test_status"] == "ok"
    assert reread["last_tested_at"] is not None


def test_model_discovery_returns_advertised_ids(
    client: TestClient, auth_client, monkeypatch
) -> None:
    auth_client()
    monkeypatch.setattr(
        groq_client,
        "list_models",
        lambda **kw: ["b-model", "a-model", "b-model"],
    )
    response = client.post(
        "/api/ai/providers/list-models",
        json={"provider_key": "groq", "api_key": USER_SECRET},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["models"] == ["b-model", "a-model"]
    assert USER_SECRET not in response.text


# --------------------------------------------------------------------------- #
# Runtime integration
# --------------------------------------------------------------------------- #
def test_ai_status_prefers_the_users_saved_provider(
    client: TestClient, auth_client, groq
) -> None:
    auth_client()
    body = client.get("/api/ai/status").json()
    assert body["source"] == "environment"
    assert body["provider_key"] == "groq"

    _create(client, model="llama-3.1-8b-instant")
    body = client.get("/api/ai/status").json()
    assert body["enabled"] is True
    assert body["source"] == "user"
    assert body["model"] == "llama-3.1-8b-instant"
    assert USER_SECRET not in str(body)


def test_the_mentor_calls_the_users_provider_with_the_users_key(
    client: TestClient, auth_client, groq
) -> None:
    """Env is also configured (the groq fixture); the user default must win."""
    auth_client()
    _create(client, model="llama-3.1-8b-instant")
    groq.reply("A thoughtful answer.")
    response = client.post("/api/ai/mentor/ask", json={"message": "What next?"})
    assert response.status_code == 200, response.text
    assert response.json()["generated_by"] == "groq:llama-3.1-8b-instant"
    assert groq.calls[0]["api_key"] == USER_SECRET
    assert groq.calls[0]["model"] == "llama-3.1-8b-instant"


def test_a_user_provider_alone_enables_ai_with_no_environment_key(
    client: TestClient, auth_client, groq_disabled, monkeypatch
) -> None:
    auth_client()
    calls: list[dict] = []

    def _complete(messages, **kwargs):
        calls.append(kwargs)
        return "Hello from the user provider."

    monkeypatch.setattr(groq_client, "complete", _complete)
    _create(client, model="llama-3.1-8b-instant")

    assert client.get("/api/ai/status").json()["enabled"] is True
    response = client.post("/api/ai/mentor/ask", json={"message": "hi"})
    assert response.status_code == 200, response.text
    assert calls[0]["api_key"] == USER_SECRET


def test_structured_features_work_on_a_plain_text_provider(
    client: TestClient, auth_client, groq_disabled, monkeypatch
) -> None:
    """Together has no strict schema mode: ask in plain text, parse, validate."""
    auth_client()
    calls: list[dict] = []

    def _complete(messages, **kwargs):
        calls.append(kwargs)
        import json

        return json.dumps(
            {
                "role_title": "Data Analyst",
                "summary": "s",
                "required_skills": [
                    {"skill": "SQL", "importance": "required", "evidence": "e"},
                    {"skill": "Python", "importance": "required", "evidence": "e"},
                ],
                "preferred_skills": [],
                "tools_and_technologies": [],
                "experience_requirement": "",
                "education_requirement": "",
                "responsibilities": [],
                "deliverables": [],
                "limitations": [],
            }
        )

    monkeypatch.setattr(groq_client, "complete", _complete)
    _create(
        client,
        provider_key="together",
        model="meta-llama/Llama-3.3-70B-Instruct-Turbo",
        api_key=OTHER_SECRET,
    )
    response = client.post(
        "/api/ai/job-analysis", json={"job_description": "x" * 400}
    )
    assert response.status_code == 200, response.text
    assert response.json()["role_title"] == "Data Analyst"
    assert response.json()["generated_by"].startswith("together:")
    assert "json_schema" not in calls[0]


def test_an_unreadable_stored_credential_fails_closed(
    client: TestClient, auth_client, groq_disabled, db: Session
) -> None:
    _auth, user = auth_client()
    created = _create(client)
    row = _saved(db, user.id)[0]
    row.api_key_encrypted = "v1.not-a-real-ciphertext"
    db.flush()

    response = client.post("/api/ai/mentor/ask", json={"message": "hi"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "provider_credential_unreadable"
    assert created["id"] == row.id
