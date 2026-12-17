# CareerLens AI — Engineering Assessment

**Audit date:** 2026-12-16
**Repository:** `/home/aminul/Development/sdp400` (branch `feat/frontend-redesign`)
**Scope:** end-to-end review of backend, frontend, tests, security boundaries, evaluation, documentation, CI and deployment configuration, followed by targeted fixes and verification. A later market-gap pass (migration `0018_market_features`) added the employer portal, posting trust checks/reports with admin moderation, tracker analytics and the cover-letter studio; final figures below reflect the post-market workspace.

This is an evidence-based evaluation. Scores are the auditor's judgement, not a
measured metric; every claim about tests or commands below was observed in this
audit. Anything not verified is named in [Remaining issues](#6-remaining-issues).

---

## 1. Initial evaluation

### 1.1 What the repository is

CareerLens AI is a substantial full-stack system:

- **Backend:** ~30,600 lines of Python across 135 modules; FastAPI, SQLAlchemy 2,
  Pydantic v2, Alembic (17 migrations, 32 tables), PostgreSQL.
- **Matching engine:** a pure, stdlib-only `app/ml/` layer over 250 skills and
  100 job roles with 1,234 weighted requirements. No trained classifier is
  claimed or loaded; the score is an inspectable formula.
- **Frontend:** Next.js 16.3.7 App Router, React 18, TypeScript; ~24,400 lines
  across 153 TS/TSX files and 44 `page.tsx` screens in three route groups.
- **Optional AI assistant:** provider-agnostic OpenAI-compatible client with
  per-user encrypted credentials, hosted and local/keyless provider presets.
- **Operational surface:** JWT auth, ownership-scoped CRUD, rate limiting,
  audit log, email verification/reset, job board, tracker/alerts, resume packs,
  cover letters, employer portal, posting checks and report moderation.
- **Verification:** 56 backend test files, 7 Playwright spec/setup files, CI with
  backend/frontend/browser jobs, generated API/ERD docs, golden evaluation
  report, a 37-assertion repository compliance script, a repeatable live-provider
  smoke script and a cron-ready saved-search alert sweep.

### 1.2 Baseline evidence (before this audit's code changes)

| Gate | Observed baseline |
|---|---|
| Backend tests | **931 passed** in 311 s |
| Backend statement coverage | **91%** (10,274 statements, 891 missed) |
| Ruff (`app tests scripts`) | Pass |
| Mypy (`app`) | Pass, 134 source files |
| Compliance script | **37 passed, 0 failed** |
| Evaluation gate | top-1 0.692, top-3 1.000 (target 0.75), MRR 0.840, weights 0.60/0.40 |
| Frontend lint / typecheck / build | Pass (Next.js 16.3.7) |

The browser suite was not executed in the baseline phase; it was run after the
fixes (the frontend source was unchanged), with results in section 5.

### 1.3 Scorecard (baseline)

| Area | Score | Basis |
|---|---:|---|
| Architecture & modularity | 8.2 / 10 | Clear layers, pure ML boundary enforced by AST and compliance checks, typed schemas/services; no gratuitous framework sprawl |
| Correctness & robustness | 7.0 / 10 | Broad CRUD and error-envelope coverage, but a real keyless-provider bug broke advertised Ollama/local support |
| Security | 7.2 / 10 | Strong JWT/secret/ownership/key-handling controls; SSRF guard was incomplete at request time and allowed redirects |
| Testing & verification | 8.4 / 10 | 931 tests, high coverage, CI gates, Playwright suite, determinism checks; service-level mocks hid the client bug |
| Frontend & accessibility | 8.3 / 10 | 44 screens, design system, axe/keyboard/reflow tests passing; token storage and proxy presence-check are documented trade-offs |
| ML / evaluation integrity | 7.5 / 10 | Honest linear/TF-IDF formula and deterministic golden report; labels are knowledge-base-derived and only 26 synthetic profiles |
| Documentation & truthfulness | 6.2 / 10 | Unusually rich documentation, but many published test/coverage/route/migration counts were stale or contradictory |
| Operations & deployment | 7.4 / 10 | Compose/Render/Vercel configs and CI exist; deployed services not provisioned, and Docker path could not be revalidated here |

**Overall baseline: 7.5 / 10** — a genuinely strong engineering project with
real production-relevant defects in provider transport and in documentation
truthfulness.

---

## 2. Weakness report

Prioritized by user and security impact.

| ID | Severity | Finding | Evidence | Status |
|---|---|---|---|---|
| W1 | **High** | **Keyless local providers were advertised as supported but rejected or skipped.** `ResolvedProvider.is_usable` is true for keyless `ollama`/`custom`, but `app/ml/groq.py:complete()` raised `GroqConfigError` on an empty key. Generation routes returned `503 feature_disabled`/`provider_error`; connection tests returned generic `provider_error`; an empty `Authorization` header would also be malformed. In addition, the learning-path endpoint resolved a usable keyless provider but `build_learning_path` treated the empty key as "no provider" and silently returned the deterministic fallback without calling it. | Reproduced directly with a keyless `ResolvedProvider`; code inspection of `complete()`, `run_chat`/`run_structured`, `run_connection_test`, and `skill_gap` → `build_learning_path` | **Fixed** |
| W2 | **High** | **SSRF guard was bypassable after URL validation.** `validate_base_url` checked literal IPs/localhost/metadata hosts but did not resolve hostnames at request time; `urllib.request.urlopen` followed redirects. A user-supplied provider URL whose DNS later resolved inward, or that returned a 3xx, could reach internal/metadata targets. | Code inspection of `validate_base_url` and `_send`; no request-time address check; redirect-following default opener | **Fixed (with residual DNS-rebinding TOCTOU noted in §6)** |
| W3 | **Medium** | **Test doubles hid the keyless defect.** `conftest.py`'s provider fake replaced `groq.complete` itself, so service tests never exercised the real client's credential check; tests also patched `urllib.request.urlopen` directly rather than a named transport seam, making the client's real limits hard to pin. | `tests/conftest.py`, `tests/test_groq_service.py`, `tests/test_learning_path.py` | **Fixed** |
| W4 | **Medium** | **Documentation drift and self-contradiction.** README/CI/docs quoted 929/702/831 tests, 47 browser tests, 34 assertions, eight migrations, 24 tables, 27 screens, 56 paths/80 operations, wrong frontend route/component counts, Tailwind v4 instead of v3; the evaluation report quoted 656 tests / 92% coverage; the compliance matrix simultaneously claimed a Playwright browser suite and “no real-browser pass”. | Direct count from `pytest --collect-only`, `app.openapi()`, coverage run, Playwright `--list`/run, file tree, compliance output | **Fixed for all measured claims** |
| W5 | **Medium** | **Evaluation is internally consistent but not externally validated.** Labels were written from the same knowledge base and weights the engine scores against; 26 synthetic profiles cannot establish career-advice quality. Top-1 is 0.692. This is disclosed in the report, but remains the largest evidentiary limitation. | `docs/evaluation_report.md`, `app/ml/evaluation/labelled_profiles.jsonl` | **Mitigated in reporting; limitation remains** |
| W6 | **Medium** | **CI and documentation coverage are uneven.** The browser suite runs in CI only with a CI-only admin password; locally the admin spec skips without credentials. Generated docs and evaluation artifacts have drift tests, but README/CI numeric claims have no automated measurement gate. | `.github/workflows/ci.yml`, `tests/test_evaluation.py::test_reported_figures_are_not_drifted` (checks constants appear, not live suite count) | **Partially addressed; recommendation open** |
| W7 | **Low** | **Frontend session trade-offs and deprecated route guard.** Access token lives in `localStorage` for the fetch client and is dual-written to a cookie for the route guard, which only checks presence; server layouts revalidate. No explicit CSP/security headers were found in `next.config.ts`, and route guards used the deprecated Next.js 16 `middleware.ts` convention. | `frontend/src/lib/auth/session.ts`, `frontend/src/lib/api/config.ts`, `frontend/src/proxy.ts`, `frontend/app/(app)/layout.tsx`, `frontend/next.config.ts` | **Partially fixed in follow-up:** `proxy.ts` migration and CSP/baseline security headers added; `localStorage` trade-off remains documented |
| W8 | **Low** | **Repository/operational hygiene observations.** An untracked, empty `CareerLens Production.session.sql` sits in the working tree (left untouched); local Docker daemon was unavailable so the container build/run path was not re-executed; Render/Vercel deployment is config-only, not provisioned. | `git status`, environment checks, deployment docs | **Open / environment-dependent** |

### Non-findings worth recording

- No tracked `.env` files or provider secrets were found; `backend/.env`,
  `frontend/.env.local`, the Playwright auth state and mailbox artifacts are
  gitignored.
- API keys are encrypted at rest for user-saved providers and never returned by
  response schemas.
- Ownership violations return 404 rather than 403; ownership tests exist.
- The ML layer purity rule is enforced by AST tests and by
  `scripts/verify_compliance.py`, not merely documented.

---

## 3. Implementation summary

The fixes were deliberately narrow. No rewrite, no new dependency and no schema
or migration change. Frontend changes were limited to the Next.js 16 proxy
convention migration and explicit security headers; no screen or data flow was
rewritten.

### 3.1 Code changes

- **`backend/app/ml/groq.py`**
  - Added keyword-only `requires_api_key: bool = True` to `complete()`;
    `complete_json()` forwards keyword arguments to it. `complete()` now rejects
    an empty key only when the provider requires one, and sends `Authorization`
    only when a key is present.
  - Added `GroqEndpointError`.
  - Added a single transport seam `_urlopen(request, timeout)` used by `_send()`.
  - Before opening a request, `_ensure_safe_endpoint()` resolves the hostname at
    request time and enforces the network policy: metadata/link-local/multicast/
    reserved/unspecified refused always; `https` must resolve only to global
    addresses; cleartext `http` only for loopback/private addresses
    (local model servers). Invalid ports are converted to `GroqEndpointError`.
  - Added `_NoRedirectHandler` and a module-level `_OPENER` built without
    redirect following; 3xx responses map to `GroqEndpointError`.
  - All new imports are standard-library (`ipaddress`, `socket`,
    `urllib.parse`), preserving the pure-ML boundary.
- **`backend/app/services/groq_service.py`** — passes
  `requires_api_key=resolved.requires_api_key` through `run_chat`,
  `run_structured` (schema and plain-text branches, including `complete_json`).
- **`backend/app/ml/learning_path.py`** and
  **`backend/app/api/routes/skill_gap.py`** — carry an explicit
  `requires_api_key` flag through `build_learning_path()` and `_call_provider()`;
  the route passes the resolved provider's capability flag so a keyless local
  provider is actually called instead of being mistaken for "no provider".
- **`backend/app/services/llm_provider_service.py`** — passes
  `requires_api_key=preset.requires_api_key` in `run_connection_test`; maps
  `GroqEndpointError` to a sanitized `invalid_request` test result; clarifies
  the URL-validation docstring about request-time DNS and redirect checks.
- **`backend/app/main.py`** — replaced the stale API description (AI/ML-only,
  `LLM_ENABLED=false` wording) with the current product surface: 250 skills,
  100 roles, job board/tracker, per-user providers including keyless local
  servers, and provider-conditional `503 feature_disabled`.
- **`backend/app/services/tracker_service.py`**, **`mail_service.py`** and
  **`backend/scripts/dispatch_alerts.py`** — closed the alert-retry gap: a
  failed publish-hook delivery no longer advances `last_notified_at`, and
  `dispatch_due_alerts()` sends one digest per saved search for any unannounced
  matches. `python -m scripts.dispatch_alerts [--dry-run]` is the cron-ready
  entry point; no in-process scheduler was added.
- **`backend/scripts/check_live_provider.py`** — repeatable live smoke check
  through the real client and service layers (`list_models`, `run_chat`,
  `run_structured`) against an OpenAI-compatible server; defaults to keyless
  local Ollama and accepts `--base-url`, `--model`, `--api-key` or
  `LIVE_PROVIDER_*` variables without printing the key.
- **`frontend/src/proxy.ts`** — migrated from the deprecated
  `frontend/src/middleware.ts`; the export is now `proxy` (Next.js 16
  convention). Cookie-presence semantics and server-layout revalidation are
  unchanged.
- **`frontend/next.config.ts`** — added a Content Security Policy plus
  `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
  `Permissions-Policy` and production-only HSTS on every route. `connect-src`
  derives from `NEXT_PUBLIC_API_URL` at build time; `script-src` keeps
  `'unsafe-inline'` because public routes are statically rendered.

### 3.2 Regression tests added or updated

- `backend/tests/test_groq_service.py`
  - Keyless `complete()` succeeds and omits `Authorization`.
  - Keyless structured completion succeeds directly and through the real
    `run_structured` service path with a keyless `ResolvedProvider`.
  - Real `run_chat` through a keyless provider sends the expected model and no
    credential.
  - Redirect refusal is not retried; `_NoRedirectHandler` refuses a redirect to
    a metadata target; 3xx maps to `GroqEndpointError`.
  - Endpoint guard allows `http://localhost`, allows public `https`, rejects
    `https` to loopback, rejects public `http`, rejects metadata literals, and
    rejects a hostname resolving to a private address.
  - Existing transport monkeypatches retargeted to `groq._urlopen`.
- `backend/tests/test_llm_providers.py`
  - End-to-end `POST /api/ai/providers/test` for keyless `ollama`: GET models +
    POST completion succeed with no Authorization header.
  - A connection test whose hostname resolves to `10.0.0.5` is refused before
    opening a socket and returns `ok: false`, `status: invalid_request`.
- `backend/tests/test_learning_path.py` — transport monkeypatches retargeted to
  `groq._urlopen`; added an end-to-end test saving a keyless Ollama provider and
  calling `/api/skill-gap/{role_id}/learning-path`, asserting `generated_by`
  starts with `llm:`, the provider's guidance is returned, and no
  `Authorization` header is sent.
- `backend/tests/test_determinism.py` — stdlib allowlist updated to include
  `ipaddress` and `socket` with a comment explaining the provider client's use.
- `backend/tests/test_tracker.py` — added regression tests for failed publish
  alerts leaving the watermark untouched and for `dispatch_due_alerts` dry-run,
  digest delivery, idempotence and filtering (10 tracker tests total).
- `frontend/e2e/security.spec.ts` — asserts the served CSP and baseline
  security headers on `/` and that the landing page renders with no CSP console
  violation.
- `backend/app/ml/evaluation/harness.py` — measured constants updated:
  `TEST_SUITE_SIZE = 955`, `TEST_COVERAGE_PCT = 92`,
  `HARNESS_COVERAGE_PCT = 95`, `LEARNING_PATH_COVERAGE_PCT = 93`.
  `GENERATED_AT = "2026-09-30"` remains the fixed reference date required to
  match `signal_study.EVALUATION_TODAY` (the full suite surfaced that mismatch
  during verification). Regenerated `backend/app/ml/evaluation/report.json` and
  `docs/evaluation_report.md`; the prose now notes the separate opt-in live
  smoke check alongside the stubbed automated transport.

### 3.3 Documentation and CI updates

Updated measured counts and claims in `README.md`, `.github/workflows/ci.yml`,
`frontend/README.md`, `docs/architecture.md`, `docs/report.md`,
`docs/tutorials.md`, `docs/presentation_outline.md`,
`docs/compliance-matrix.md`, `docs/legacy-freeze.md`,
`docs/deployment.md`, `docs/accessibility-audit.md`, `docs/limitations.md`,
`docs/user_manual.md`, and regenerated `docs/api.md`. Fixed the compliance
matrix's contradictory browser-testing row, reconciled its summary table with
the actual row statuses (77 met, 5 implemented-but-unverified, 2 not done, 3
verified absent), and corrected remaining "key-only" AI wording to reflect
deployment-wide and per-user providers. Added this report to the README
documentation table.

---

## 4. Architecture improvements

1. **One enforced egress boundary for provider calls.** Every provider HTTP call
   goes through `_send()` → `_urlopen()` → `_ensure_safe_endpoint()` → the
   no-redirect opener. This is an improvement in both structure and coverage:
   `list_models`, chat completions, structured completions and the optional
   learning path share the same guard, and tests can replace one named
   transport seam without bypassing the client's real credential/serialization
   logic. Provider capability (`requires_api_key`) is threaded through every
   generation entry point rather than inferred from an empty key.
2. **Validation belongs in two places for two purposes.** The service layer
   still validates the URL early for clear 422 form errors; the pure ML client
   re-resolves and enforces the address/redirect policy at request time, which
   is where DNS rebinding and redirect bypasses actually occur. The ML layer
   remains stdlib-only and dependency-free.
3. **Capabilities are explicit, not inferred.** `requires_api_key` is a flag on
   the provider preset/resolved provider and is passed explicitly to the client.
   This removes the implicit assumption that every OpenAI-compatible endpoint
   has a credential and makes keyless local servers a first-class case.
4. **Typed failure taxonomy with safe surfaces.** `GroqEndpointError` joins the
   existing typed errors; HTTP error bodies and URLs are never returned to
   clients; the connection-test result gets a sanitized `invalid_request`
   message; provider error text remains suppressed.
5. **Truthful artifacts are tested, and now measured.** Generated API/ERD docs
   and the golden evaluation report remain byte-checked. The evaluation report
   constants now match the observed suite (955 tests, 92% coverage) instead of
   stale values. Architectural trade-off: numeric claims in prose docs still
   lack an automated drift test (see §6).
6. **Periodic work stays outside the web process.** The alert catch-up task is
   an idempotent service function plus a CLI entry point rather than an
   in-process timer, so single/unreplicated API processes do not double-send and
   scheduling remains an explicit deployment choice.
7. **Security headers are explicit, and their limits are stated.** `next.config.ts`
   serves CSP and baseline headers on every route, but static public pages keep
   `'unsafe-inline'` for scripts; this narrows resource origins without fixing
   the `localStorage` session exposure. Moving to httpOnly cookies with CSRF
   handling remains the stronger design and is documented as still open.

No architectural rewrite was warranted; the existing layering, pure-engine
separation, schema validation, migrations and ownership model are sound.

---

## 5. Testing report

All commands below were executed in this audit on 2026-12-16 unless labelled
baseline. The final backend run is the authoritative count.

### 5.1 Backend final verification

| Check | Command | Observed result |
|---|---|---|
| Backend suite + coverage | `cd backend && .venv/bin/python -m pytest --cov=app --cov-report=term-missing -q` | See final log below |
| Targeted final checks | `pytest -q tests/test_signal_study.py tests/test_evaluation.py tests/test_compliance_matrix.py tests/test_learning_path.py tests/test_groq_service.py tests/test_llm_providers.py tests/test_api_docs.py tests/test_erd.py tests/test_determinism.py tests/test_ai_trust_boundary.py tests/test_tracker.py` | **211 passed** in 65.55 s |
| Live provider smoke | `cd backend && python -m scripts.check_live_provider` (local Ollama `http://127.0.0.1:11434/v1`, model `qwen2.5:3b`) | **Pass** — 3 models listed; chat PASS (5 chars, 0.30s); structured PASS (`answer='ready'`, 0.96s) |
| Alert sweep preview | `cd backend && python -m scripts.dispatch_alerts --dry-run` | **Pass** — `checked=0 matched=0 notified=0 postings=0` against the local DB (no due searches at the time) |
| Lint | `.venv/bin/ruff check app tests scripts` | **All checks passed** |
| Types | `.venv/bin/mypy app` | **Success: no issues in 134 source files** |
| Compliance | `backend/.venv/bin/python scripts/verify_compliance.py` | **37 passed, 0 failed** |
| Evaluation gate | `cd backend && .venv/bin/python -m app.ml.evaluation --check` | top-1 0.692, top-3 1.000 (target 0.75), MRR 0.840, weights 0.60/0.40, 12 signal pairs (12 directional, 0 rank regressions), mean margin delta +0.033, 26/26 silence-neutral |

**Final full backend run (observed on the finalized workspace): 955 passed, 0 failed in 437.81 s (7:17); 10,892 statements, 892 missed, 92% statement coverage; harness 95%, learning path 93%.**

Additional focused evidence from the regression tests:

- Keyless `POST /api/ai/providers/test` (`ollama`, empty key, `http://localhost:11434/v1`)
  returns HTTP 200, `ok: true`, `status: "ok"`, with GET models followed by POST
  chat and no `Authorization` header.
- Keyless `run_chat` and `run_structured` complete through the real
  `groq.complete`/`complete_json` client (only the transport is faked).
- A saved keyless `ollama` provider generates `/api/skill-gap/{role_id}/learning-path`
  through the real client and transport seam: `generated_by` is
  `llm:llama3.1`, the provider's guidance is returned, and no `Authorization`
  header is sent.
- A hostname resolving to private `10.0.0.5` is refused before the opener is
  reached and the API returns `ok: false`, `status: "invalid_request"`.
- Redirect refusal is not retried; the no-redirect handler raises
  `HTTPError` for a redirect to a metadata target.
- Live keyless provider check (observed 2026-12-16): `python -m
  scripts.check_live_provider` listed 3 models from local Ollama
  (`qwen2.5:3b`, `lfm3:1.7b`, `nomic-embed-text:latest`), completed prose chat
  through `groq_service.run_chat`, and validated a JSON answer through
  `groq_service.run_structured` with no API key and no `Authorization` header.
  This is a real local server, not a hosted commercial provider; the script
  accepts hosted credentials via CLI/env for the same check.

### 5.2 Frontend and browser verification

| Check | Command | Observed result |
|---|---|---|
| Lint | `cd frontend && npm run lint` | Pass |
| Types | `npm run typecheck` | Pass |
| Production build | `npm run build` | Exit 0; Next.js 16.3.7 production build compiled and generated static pages |
| Playwright suite | `npx playwright test` (against local `uvicorn` API + built Next server + local PostgreSQL) | **56 tests total: 54 passed, 2 skipped, 0 failed, 1.4 m** |

The two skipped tests are the administrator accessibility spec and the
administrator report/review queue spec, skipped because `E2E_ADMIN_PASSWORD` is
intentionally not committed; the CI configuration supplies an ephemeral CI-only
admin credential. The run covered public, signed-in, dark-theme, axe WCAG 2.2
A/AA, keyboard, reflow/zoom, journey, AI-workspace, market features (posting
checks, cover-letter drafting, reporting, tracker analytics, stored cover-letter
editing/download and employer registration/review gate), language and
served-security-header checks (`security.spec.ts` verified the CSP and baseline
headers and saw no CSP console violations on `/`).
The Next.js 16 production build included the `proxy.ts` route guard.
The API was started with `RATE_LIMIT_ENABLED=false` for this local browser run
to avoid unrelated local rate-limit state.

### 5.3 Reproduction

```bash
# Backend
cd backend
.venv/bin/python -m pytest --cov=app --cov-report=term-missing
.venv/bin/ruff check app tests scripts
.venv/bin/mypy app
.venv/bin/python -m app.ml.evaluation --check
.venv/bin/python -m scripts.check_live_provider          # optional; default local Ollama
.venv/bin/python -m scripts.dispatch_alerts --dry-run     # optional; preview alert catch-up
cd .. && backend/.venv/bin/python scripts/verify_compliance.py

# Frontend
cd frontend
npm run lint && npm run typecheck && npm run build

# Browser suite (API on :8000 and a seeded database required)
npx playwright test
```

### 5.4 What testing did not cover

- The automated suite does not call a live provider (transport is stubbed for
  determinism). A separate opt-in script was observed against local keyless
  Ollama (`qwen2.5:3b`), but no hosted commercial provider (Groq or other) was
  called in this audit; hosted-provider quirks, commercial quota/rate-limit
  behavior and model quality remain unverified.
- The alert catch-up sweep was observed only as a `--dry-run` against the local
  database with no due searches; its send, watermark, failure-retry and
  idempotence paths are covered by unit/API tests, and no deployment scheduler
  is configured or observed.
- Docker image build/run and Compose smoke test were not re-run because the
  Docker daemon was not running in this environment; local PostgreSQL and local
  uvicorn/Next were used.
- The local browser run skipped the admin spec; the CI workflow is configured
  to run it with ephemeral admin credentials, not observed here.
- No human screen-reader audit, penetration test, dependency CVE scan or load
  test was performed.

---

## 6. Remaining issues

Ordered by importance for follow-up work.

1. **Residual SSRF surface (Medium).** Request-time DNS validation blocks
   metadata/link-local and mixed public/private `https` answers and removes the
   redirect bypass, but:
   - **DNS rebinding TOCTOU remains** because `_ensure_safe_endpoint` resolves
     the hostname and `urllib` resolves it again when connecting. A resolver
     that changes its answer between checks can still rebind. Full pinning
     (custom connection/SNI to the validated address) is the next hardening step.
   - **Local/private HTTP is allowed by design** for Ollama-style servers. Any
     authenticated user who can save a provider can point at an arbitrary
     loopback/private literal address. For untrusted user populations, gate
     custom provider URLs behind a deployment flag, an allowlist, or admin-only
     configuration; for trusted single-tenant use the current policy is a
     reasonable trade-off.
2. **Evaluation validity ceiling (Medium).** Top-3 1.000 is measured against 26
   hand-written profiles labelled from the same role catalogue, and Top-1 is
   0.692. Independent practitioner labels or outcome data are required before
   claiming career-advice quality; 26 synthetic profiles cannot establish it.
3. **Prose numeric drift is still possible (Medium).** Generated API/ERD and the
   golden evaluation report are guarded; README/CI/docs counts are not
   automatically compared to live collection/coverage. Add a small CI check that
   reads `pytest --collect-only`/coverage and updates or fails stale prose (or
   generate the counts from a single metadata source).
4. **Frontend session hardening remains incomplete (Low–Medium).** Follow-up
   work migrated the route guard to the Next.js 16 `proxy.ts` convention and
   added explicit CSP plus baseline security headers (verified in Playwright).
   Access tokens still live in `localStorage` and are readable by XSS; the proxy
   checks cookie presence only while server layouts revalidate; and `script-src`
   keeps `'unsafe-inline'` because public routes are statically rendered. Moving
   the session to an httpOnly cookie with CSRF protection (and a nonce-based CSP
   if routes are made dynamic) remains the stronger design and is not done.
5. **Operational verification gaps (Low–Medium).** Render/Vercel are
   configuration-complete but not provisioned; Docker was not re-run in this
   audit. The provider path was exercised against a real local keyless Ollama
   server, but no hosted commercial provider was called, and commercial SMTP
   delivery, production rate limiting/DB behavior and an actually scheduled
   alert sweep remain unverified outside tests/CI.
6. **Documentation cleanup (Low).** Some historical documents still contain
   narrative sections describing earlier limitations or manual checks that are
   now superseded by the Playwright suite. Automated generated docs and the key
   metrics are corrected, but a human pass over narrative docs is worthwhile.
7. **Working-tree hygiene (Low).** The untracked empty file
   `CareerLens Production.session.sql` was preserved untouched; remove/ignore it
   if it is a stray editor artifact.

---

## 7. Final evaluation

| Area | Baseline | Final | Change / evidence |
|---|---:|---:|---|
| Architecture & modularity | 8.2 | 8.5 | Single provider egress seam, explicit capability flag, cron-ready alert sweep outside the web process, no new deps or rewrite |
| Correctness & robustness | 7.0 | 8.8 | Keyless generation/test fixed end-to-end and observed against local Ollama; alert retry watermark fixed; typed endpoint errors; regression tests |
| Security | 7.2 | 8.6 | Request-time DNS/address policy, redirect refusal, safe error mapping, explicit CSP/baseline headers and Next 16 proxy migration; residual TOCTOU/private-HTTP/localStorage trade-offs disclosed |
| Testing & verification | 8.4 | 9.2 | 955 tests, 92% coverage, 56 Playwright tests (54 pass/2 admin skips over the live app), market feature browser coverage, live-provider smoke check, CI gates and all linters/types clean |
| Frontend & accessibility | 8.3 | 8.8 | Next.js 16 `proxy.ts` migration, CSP/security headers with browser test, no source regression; production build/lint/types pass; browser suite passed across access/theme/keyboard/reflow checks |
| ML / evaluation integrity | 7.5 | 7.8 | Evaluation report figures truthful and regenerated; circular-label limitation unchanged |
| Documentation & truthfulness | 6.2 | 8.6 | Measured counts corrected across README/CI/docs; backend README AI/status claims refreshed; generated API docs refreshed; compliance matrix contradiction resolved |
| Operations & deployment | 7.4 | 7.7 | CI covers backend/frontend/browser; alert catch-up script documented for cron/scheduler; local verification done; deployment still unprovisioned and Docker not re-run |
| **Overall judgement** | **7.5** | **8.5** | Material improvement in real defects and truthfulness, plus follow-up closure of provider-smoke, alert-retry, proxy and security-header gaps; remaining ceiling is evaluation validity, hosted-provider proof and production hardening |

### Verdict

This is a well-architected, unusually thoroughly documented and exceptionally
well-tested academic project for its size. The keyless-provider bug was real and
would have broken a headline advertised workflow (local Ollama support); the
SSRF/redirect gap was a legitimate security weakness in a feature that makes
server-side requests to user-supplied URLs. Both are now fixed with regression
tests that exercise the real client path rather than a provider fake. The
evaluation is honest about its circular labels and small synthetic sample, and
that honesty should be preserved rather than optimized away.

Follow-up work after the initial audit also ran the real client and service
layers against a local keyless Ollama server (listing models, prose chat and
schema-validated structured output), added a retryable alert catch-up sweep,
migrated route guards to the Next.js 16 proxy convention and added explicit
CSP/baseline security headers with a browser check. It still did not call a
hosted commercial provider, provision the cloud deployment or complete a human
accessibility audit.

The project is **demo / academic-submission ready** and is **conditionally
ready for controlled internal production**, provided the residual SSRF
trade-off (especially private-address access for untrusted users) and DNS
pinning are addressed, a hosted-provider smoke check is run before relying on
one, and a manual accessibility review is scheduled. It is not yet ready to be
presented as a high-assurance or externally validated career advice product.

---

## 8. Readiness assessment

| Context | Readiness | Conditions / caveats |
|---|---|---|
| SDP400 demonstration / grading | **Ready** | All measured gates green; 955 backend tests, 54/56 browser checks pass locally (2 admin specs skipped without credentials; CI config supplies credentials), frontend build/lint/typecheck pass, local keyless live-provider smoke check passes, security headers verified in browser, market features covered in backend and browser tests, docs refreshed |
| Internal / single-tenant deployment | **Conditionally ready** | Provider URL SSRF trade-off acceptable only for trusted users, or restrict custom provider URLs; provision Render/Vercel, configure real `JWT_SECRET_KEY`, `LLM_ENCRYPTION_KEY`, `ALLOWED_ORIGINS`, SMTP, schedule `scripts.dispatch_alerts` if catch-up is wanted, run an authenticated smoke test and a hosted-provider check if using a hosted model |
| Multi-tenant public SaaS | **Not yet ready** | Pin DNS answers to the validated IP, gate/allowlist-local provider endpoints, move session storage to httpOnly cookies/CSRF strategy (and tighten CSP beyond `'unsafe-inline'` if public routes become dynamic), perform human accessibility and penetration review, hosted-provider/load testing, schedule alert catch-up |
| Research claim of career-advice validity | **Not ready** | Replace knowledge-base-derived labels with independent practitioner labels or outcome data and enlarge the evaluation beyond 26 synthetic profiles |

---

## 9. Deliverables and README update

- Updated [`README.md`](../README.md), [`backend/README.md`](../backend/README.md)
  and [`frontend/README.md`](../frontend/README.md): test/browser counts, provider
  capability and security notes, documentation link to this assessment, proxy
  and CSP notes, and verification commands.
- Added `backend/scripts/check_live_provider.py`,
  `backend/scripts/dispatch_alerts.py`, `frontend/e2e/security.spec.ts`,
  `frontend/src/proxy.ts` (replacing `middleware.ts`) and updated
  `frontend/next.config.ts` / `frontend/vercel.json`.
- Updated this comprehensive assessment: `docs/engineering-assessment.md`.
- Code, tests, docs and evaluation artifacts listed in section 3 are present in
  the working tree; generated docs (`docs/api.md`) and evaluation artifacts
  (`docs/evaluation_report.md`, `backend/app/ml/evaluation/report.json`) were
  regenerated and pass their drift tests.

### Final verification summary

- **Backend:** full suite **955 passed, 0 failed** (437.81 s), **92%** statement coverage (10,892 statements, 892 missed); market-feature targeted suite passed; `ruff` clean; `mypy` clean across 135 app source files; migration `0018_market_features` applied locally.
- **Live provider and alerts:** `python -m scripts.check_live_provider` passed against local keyless Ollama (`qwen2.5:3b`) for `list_models`, chat and structured output; `python -m scripts.dispatch_alerts --dry-run` ran cleanly against the local database.
- **Repository gates:** `verify_compliance.py` **37 passed, 0 failed**; `python -m app.ml.evaluation --check` passes with top-1 0.692, top-3 1.000, MRR 0.840, 12 signal pairs and 26/26 silence-neutral; generated API docs (118 paths, 161 operations), ERD (32 tables) and evaluation report (955 tests, 92%) pass their drift tests; `git diff --check` clean.
- **Frontend/browser:** `npm run lint`, `npm run typecheck` and `npm run build` pass; Playwright live-app run **56 tests: 54 passed, 2 skipped (administrator accessibility and moderation specs without local credentials), 0 failed**; served CSP and baseline security headers were asserted by `security.spec.ts`; employer registration, posting checks, cover letter studio, reporting and tracker analytics were exercised in `market.spec.ts`.
- **Hygiene:** API/frontend test servers stopped (ports 3000/8000 free); the untracked empty `CareerLens Production.session.sql` was left untouched; all changes remain uncommitted in the working tree.
