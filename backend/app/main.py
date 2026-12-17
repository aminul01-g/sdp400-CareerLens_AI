"""FastAPI application factory.

Wires configuration, logging, the database, CORS, the error envelope and every
domain router. Everything here is deliberately thin — a route belongs in
``app/api/routes/``, business logic in ``app/services/``, computation in
``app/ml/``, and none of those three import each other's concerns.
"""

from __future__ import annotations

import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.core.exceptions import ForbiddenError, register_exception_handlers
from app.core.logging import configure_logging, request_id_var
from app.core.request_context import client_ip_var, peer_ip_var, resolve_client_ip
from app.core.security import TokenError, decode_access_token
from app.db.session import check_database_connection, engine
from app.models.user import UserRole

logger = logging.getLogger("app.main")

DESCRIPTION = """
**CareerLens AI** — an AI-powered job and career recommendation system.

### What this API does

1. **Authentication** — register, log in, refresh, and manage a session with
   JWT bearer tokens and `user` / `admin` roles, plus a read-only `guest` role
   for the public demo (`POST /api/auth/guest`).
2. **Profile CRUD** — headline, career goal, bio, links, education level.
3. **Skill management** — skills are chosen from a curated taxonomy of 250
   skills (with aliases) and carry a proficiency from 1 to 5.
4. **Projects, education, certifications, work history** — full CRUD, all
   ownership-scoped.
5. **CV analysis** — upload a PDF or DOCX, extract its text, detect skills with
   spaCy phrase matching, and let the user confirm the result before anything
   reaches their profile. Every upload also gets a deterministic ATS
   readability report.
6. **Recommendation** — rank job roles from a curated catalogue of 100 roles
   with an explainable compatibility score: `w1 * weighted skill coverage + w2
   * TF-IDF cosine similarity`. A ranking run is stored so it stays explainable.
7. **Skill-gap analysis** — required skills of a target role minus the user's
   skills, ordered by importance weight.
8. **Job board, applications, tracker and alerts** — browse vacancies, apply
   with a hiring pipeline, track external applications privately, save searches
   for alerts, and generate a tailored resume pack from confirmed records.
9. **Optional AI career assistant** — a mentor, learning roadmaps, a job
   analyser, a CV advisor and a mock interview. Each user can configure their
   own OpenAI-compatible provider (hosted or a local keyless server such as
   Ollama) in LLM settings, or use the deployment's environment provider.

### Design notes

* **No trained classifier.** The engine is unsupervised similarity plus
  rule-based weighting. There is no fitted model and no training data; this is a
  deliberate design choice, disclosed in `docs/evaluation_report.md`.
* **OCR is out of scope.** An image-only PDF returns `422` with a clear message
  rather than silently detecting zero skills.
* **The optional AI assistant is off by default.** No core endpoint depends on
  it; when no provider is configured for the request, AI generation routes
  return `503 feature_disabled`.
"""


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Startup/shutdown lifecycle."""
    settings = get_settings()
    configure_logging()
    logger.info(
        "Starting %s v%s in %s mode",
        settings.app_name,
        settings.app_version,
        settings.environment,
        extra={"kind": "startup"},
    )
    if not check_database_connection():
        # Loud on purpose. A service that answers /health with 200 while unable
        # to reach its database is worse than one that refuses to start.
        raise RuntimeError(
            "Cannot reach the database. Check DATABASE_URL and that PostgreSQL is running."
        )
    logger.info("Database connection verified", extra={"kind": "startup"})
    yield
    engine.dispose()
    logger.info("Shutdown complete", extra={"kind": "shutdown"})


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application. A factory (rather than a module-level singleton) so
    tests can construct one with overridden settings."""
    settings = settings or get_settings()

    app = FastAPI(
        title="CareerLens AI API",
        version=settings.app_version,
        description=DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
        contact={"name": "CareerLens AI — SDP400, BUBT"},
        license_info={"name": "Academic project"},
    )

    # S2 fix: an explicit allowlist. The legacy app called CORS(app) with no
    # allowlist at all (backend/app.py:18).
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "X-Requested-With"],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    # Guest sessions are read-only. The guard lives here, as middleware,
    # rather than as a dependency on every mutation route, for one reason:
    # there are 38 of those routes across 16 files, and a per-route gate is
    # a gate a future route can forget. Deny-by-default at the edge means a
    # new write endpoint is closed to guests until somebody deliberately
    # opens it, which is the safe direction for a shared demo account.
    #
    # Only the role claim is read here. Signature, expiry, suspension and
    # the session counter are still enforced by ``get_current_user`` on
    # every route — a token this middleware cannot decode (expired, forged,
    # malformed) is passed through untouched, and the route answers 401
    # exactly as it does today.
    _GUEST_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
    _GUEST_WRITE_ALLOWLIST = {
        f"{settings.api_v1_prefix}/auth/refresh",
        f"{settings.api_v1_prefix}/auth/logout",
    }

    @app.middleware("http")
    async def guest_read_only(request: Request, call_next: Any) -> Any:
        if (
            request.method in _GUEST_WRITE_METHODS
            and request.url.path.startswith(settings.api_v1_prefix)
            and request.url.path not in _GUEST_WRITE_ALLOWLIST
        ):
            authorization = request.headers.get("Authorization", "")
            if authorization.lower().startswith("bearer "):
                try:
                    payload = decode_access_token(authorization[7:].strip())
                except TokenError:
                    payload = None
                if payload is not None and payload.get("role") == UserRole.GUEST.value:
                    error = ForbiddenError(
                        "Guest sessions are read-only. Create an account to save changes.",
                        code="guest_read_only",
                    )
                    return JSONResponse(
                        status_code=error.status_code, content=error.to_payload()
                    )
        return await call_next(request)

    @app.middleware("http")
    async def request_context(request: Request, call_next: Any) -> Any:
        """Attach a request id and a server-timing header to every response.

        The client's apparent address is set here too, because the audit log
        needs it and the service layer must not have to be handed a ``Request``
        to record one. See ``app/core/request_context.py``.

        The address is only taken from ``X-Forwarded-For`` when the request
        came from a proxy in ``TRUSTED_PROXY_CIDRS``. The header is
        client-supplied, and the rate limiter counts on this value: a server
        that believed it unconditionally would let a caller rotate the
        header and mint a fresh identity per request, which is what a rate
        limiter exists to prevent.
        """
        incoming = request.headers.get("X-Request-ID")
        request_id = incoming or uuid.uuid4().hex[:12]
        token = request_id_var.set(request_id)
        client_ip, peer_ip = resolve_client_ip(
            request.client.host if request.client else None,
            request.headers.get("x-forwarded-for"),
            settings.trusted_proxy_networks,
        )
        client_token = client_ip_var.set(client_ip)
        peer_token = peer_ip_var.set(peer_ip)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            peer_ip_var.reset(peer_token)
            client_ip_var.reset(client_token)
            request_id_var.reset(token)
        elapsed_ms = (time.perf_counter() - started) * 1000
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Process-Time-Ms"] = f"{elapsed_ms:.2f}"
        return response

    register_exception_handlers(app)
    app.include_router(api_router, prefix=settings.api_v1_prefix)

    @app.get("/", tags=["meta"], summary="Service banner")
    async def root() -> dict[str, str]:
        return {
            "service": settings.app_name,
            "version": settings.app_version,
            "docs": "/docs",
            "health": "/health",
            "timestamp": datetime.now(UTC).isoformat(),
        }

    @app.get(
        "/health",
        tags=["meta"],
        summary="Liveness and database readiness",
        response_description="Service and database status",
    )
    async def health() -> dict[str, Any]:
        database_ok = check_database_connection()
        return {
            "status": "ok" if database_ok else "degraded",
            "service": settings.app_name,
            "version": settings.app_version,
            "database": "ok" if database_ok else "unavailable",
            "environment": settings.environment,
            "timestamp": datetime.now(UTC).isoformat(),
        }

    @app.get("/readyz", tags=["meta"], summary="Readiness probe")
    async def readyz() -> dict[str, str]:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ready"}

    return app


app = create_app()
