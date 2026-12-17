# CareerLens AI

An AI-powered job and career recommendation system. Tell it what you can do; it
tells you which of 100 job roles you are a credible candidate for, shows you the
arithmetic behind every percentage, and tells you exactly which skills stand
between you and each one.

An optional **AI career assistant** sits on top of that: a conversational
mentor, four- and six-week learning roadmaps with a portfolio project, a
job-description analyser, a truthful CV advisor and a mock interview with a
visible rubric. The assistant explains and sequences; the engine still
decides every number. It is off unless a provider is configured — either by
the deployment (`GROQ_API_KEY`) or by each user in **LLM settings**, where
they can bring their own Groq, OpenAI, OpenRouter, Together, DeepSeek, local
Ollama or any other OpenAI-compatible endpoint, test the connection, and
pick their default model. Nothing in the core needs a provider.

A complete job-search workspace: explainable role matching, a vacancy board
with transparent trust checks and moderation, an application tracker with
pipeline analytics, truth-bounded cover-letter/resume tailoring, and an employer
portal — plus a read-only guest demo. Built by a team for SDP400. Runs entirely
on your machine with `docker compose up`.

---

## What it does

| | |
|---|---|
| **Profile, CV and matching, full CRUD** | Profile, skills, projects, education, certifications, CV, recommendations, skill gap, admin |
| **Knowledge base** | 250 skills resolving 1,016 normalised surface forms from 852 declared aliases; 100 job roles with 1,234 weighted requirements across 21 families |
| **Explainable scoring** | `0.6 × weighted skill coverage + 0.4 × tf-idf cosine`, both components stored and displayed |
| **Context signals** | Experience, level, per-skill recency and depth — so a junior and a principal with the same skills score differently |
| **CV extraction** | PDF and DOCX → skills and work history proposed, section by section → **the user decides** what to accept |
| **Skill gap** | Missing skills in strict weight order, tiered critical → important → desirable |
| **Learns from use** | Say whether a role is worth keeping; the aggregate moves future rankings by at most 10% |
| **Operational** | Rate limiting, email verification, password reset and a full audit log |
| **Evaluation** | 26 hand-labelled profiles; top-3 hit rate 1.000 (26/26), top-1 0.692, MRR 0.840 at a committed threshold of 0.75 — enough for a course project, not a labour-market study |
| **AI career assistant** *(optional)* | A mentor that answers from your own record, learning roadmaps with a portfolio project, a job-description analyser, a CV advisor and a mock interview — in **English or Bangla** |
| **Job board** | Real vacancies (`/jobs`) layered over the roles: search, filters, salary, deadlines, external Apply with a leaving-CareerLens confirmation, internal applications with a hiring pipeline, saved jobs and recently viewed — each linked posting shows its explainable engine match and deterministic posting checks |
| **Closed loop** | Complete a roadmap task → record the verified skill it targeted at your claimed proficiency → re-run; your progress trend reads the delta back from stored runs |
| **ATS readability** | Deterministic report on every CV upload: contact details, recognised sections, quantified results, filler phrases, length and file type — every check shows its evidence |
| **Cover letter studio** | A deterministic draft built from **confirmed** profile rows plus the posting's title and company — no invented facts; stored on the tracker entry, editable, downloadable as Markdown or DOCX |
| **Posting trust & reporting** | Explicit per-field `pass` / `warn` / `not stated` checks (salary, deadline, freshness, company website, apply destination host, detail, suspicious phrases) with no opaque score; candidates flag postings, administrators triage reports in a moderation queue |
| **Employer portal** | Self-service employer accounts submit postings to a `pending_review` queue; edits resubmit for review, nothing is public until an administrator publishes it, and employers manage applicants only on their own postings |
| **Tracker, analytics & alerts** | Personal pipeline for jobs found anywhere (stages, contacts, follow-up dates); stage funnel, explicit numerator/denominator rates, overdue follow-ups and stale applications; saved-search alerts on publish, on demand and via a cron-ready catch-up sweep; a tailored resume pack per posting generated from your confirmed record only |
| **No trained model** | A formula, chosen so every number in the UI can be checked by hand |

### The AI assistant, and what it is not

The assistant is an *enhancement*. It reads the application's own structured
data — your confirmed skills, your projects, your latest recommendation run,
your skill-gap report — and explains it. Three rules hold, and each is a test
rather than a claim:

- **The engine owns every number.** The model reports a rating per rubric
  dimension; the application adds them up. It never produces a compatibility
  score, a tier, or a skill the gap report did not.
- **The model cannot invent a link.** It is shown resource *identifiers* and
  never a URL, and its output schema has no field for one. A learning
  resource comes from a curated registry of 211 verified official documents.
- **The CV advisor cannot invent your history.** It works from your CV and
  your stored records, and where something is missing it asks rather than
  filling the gap.

Without a configured provider — neither `GROQ_API_KEY` nor a user-saved
provider — every AI route answers `503 feature_disabled` and the core is
unaffected. Provider keys are encrypted at rest when saved by a user, never
returned to the browser and never logged.

**No model is trained and none is loaded at inference time.** That is a decision,
not an omission, and it has costs. Both the reasoning and the costs are written
down in [`docs/limitations.md`](docs/limitations.md) and
[`docs/evaluation_report.md`](docs/evaluation_report.md).

---

## Quick start

```bash
# 1. Database + API
docker compose up -d
docker compose run --rm api alembic upgrade head
docker compose run --rm api python -m scripts.seed_taxonomy
docker compose run --rm api python -m scripts.seed_job_roles
docker compose run --rm api python -m scripts.seed_admin
docker compose run --rm api python -m scripts.seed_job_postings   # optional: 8 sample vacancies

# 2. Frontend, in another terminal
cd frontend && npm install
cp .env.example .env.local        # NEXT_PUBLIC_API_URL=http://localhost:8000
npm run dev
```

### Turning the AI assistant on (optional)

```bash
# backend/.env
GROQ_API_KEY=gsk_...              # from https://console.groq.com/keys
GROQ_MODEL=openai/gpt-oss-120b    # a Groq model with structured-output support
```

Nothing else changes. Without any configured provider the AI screens explain
that they are unavailable and everything else keeps working.

Individual users can instead connect their own provider in the app under
**LLM settings** (`/settings`): choose a provider, paste a base URL and (unless
it is a keyless local server such as Ollama) an API key, optionally fetch the
provider's model list, test the connection, and save. The saved default is used
for that user's AI features and overrides the deployment environment provider;
keys are encrypted at rest (AES-256-GCM, key derived from
`LLM_ENCRYPTION_KEY` or `JWT_SECRET_KEY`) and are never returned by the API.
With no saved provider, behaviour is exactly as above.

| | |
|---|---|
| Frontend | http://localhost:3000 |
| API | http://localhost:8000 |
| API docs | http://localhost:8000/docs |
| pgAdmin | http://localhost:5050 (if you started it) |

The seed scripts read `ADMIN_EMAIL` and `ADMIN_PASSWORD` from your environment.
If you have not set them, no admin account is created and the admin section is
simply absent — which is the correct behaviour for a default install.

If you are **not** using Docker, see [`docs/tutorials.md`](docs/tutorials.md#1-set-up-the-environment-from-scratch).

---

## Verifying it works

```bash
cd backend
python -m pytest                      # 955 tests
python -m app.ml.evaluation --check   # the evaluation, as a gate
python -m scripts.check_live_provider # optional: real local/provider smoke check
python -m scripts.dispatch_alerts --dry-run  # optional: alert catch-up preview
cd .. && python scripts/verify_compliance.py
cd frontend && npm run build && npx eslint .
```

`check_live_provider` defaults to a local keyless Ollama server
(`http://127.0.0.1:11434/v1`); point it at a hosted provider with `--base-url`,
`--model` and `--api-key` (or the matching `LIVE_PROVIDER_*` variables).
`dispatch_alerts` is the scheduled catch-up for saved-search alerts: the API
notifies on publish, and running this command from cron sends one digest per
search for anything the publish hook could not deliver.

`verify_compliance.py` runs 37 repository-level assertions: no legacy code, no
tracked secrets, no mock data, no branding leakage, and the ML layer's purity.

There is a browser suite as well. It drives the real application against the
real API, so the API has to be running first:

```bash
cd backend && python -m uvicorn app.main:app --port 8000   # in another terminal
cd frontend && npx playwright install chromium              # once
npm run test:e2e                                            # 56 tests, 2 skipped without admin credentials
```

It checks the accessibility of every route with `axe-core` in both colour
schemes, walks the keyboard, measures the layout at 320 CSS pixels, and
completes the whole journey. The administrator specs are skipped unless
`E2E_ADMIN_EMAIL` and `E2E_ADMIN_PASSWORD` are set, because a repository
should not contain an administrator's password.

---

## Documentation

| Document | What it is for |
|---|---|
| [`docs/architecture.md`](docs/architecture.md) | How it fits together, and why each decision was made |
| [`docs/api.md`](docs/api.md) | API reference — **generated** from the live schema |
| [`docs/erd.md`](docs/erd.md) | Data model — **generated** from the live database |
| [`docs/user_manual.md`](docs/user_manual.md) | Using the product, and troubleshooting it |
| [`docs/tutorials.md`](docs/tutorials.md) | Task-oriented: add a skill, add a role, add an endpoint, add a screen |
| [`docs/job-postings.md`](docs/job-postings.md) | The vacancy board: lifecycle, applications, trust checks, reports, employer portal and explainable posting match |
| [`docs/market-gap-analysis.md`](docs/market-gap-analysis.md) | Sourced competitor and user-pain analysis, ranked gaps and what this pass closed |
| [`docs/evaluation_report.md`](docs/evaluation_report.md) | How good the engine is, and how that number should be read |
| [`docs/limitations.md`](docs/limitations.md) | **What this cannot do** — and what it used not to be able to do |
| [`docs/proficiency-rubric.md`](docs/proficiency-rubric.md) | What a proficiency number means, written down |
| [`docs/accessibility-audit.md`](docs/accessibility-audit.md) | What was checked for accessibility, and what was not |
| [`docs/deployment.md`](docs/deployment.md) | Production deploy, rollback, and the offline fallback |
| [`docs/legacy-freeze.md`](docs/legacy-freeze.md) | The system this replaced, its defects, and why its data was not migrated |
| [`docs/report.md`](docs/report.md) | The final project report |
| [`docs/engineering-assessment.md`](docs/engineering-assessment.md) | Independent audit: scorecard, weaknesses, fixes applied, verification evidence and remaining risks |

The two generated documents cannot drift: a test regenerates each and fails if the
committed copy differs. The same applies to the evaluation report, which the admin
UI serves from the committed file so the chart can never disagree with the text.

---

## Project layout

```
backend/
  app/
    api/routes/     HTTP shape only
    services/       Ownership, transactions, orchestration
    models/         SQLAlchemy over PostgreSQL
    ml/             The engine. Pure: no ORM, no framework, no I/O
    core/           Settings, security, logging
  data/             skills_taxonomy.json, job_roles.json — the knowledge base
  alembic/          Migrations
  tests/            pytest suite, one file per module
frontend/
  app/              Next.js App Router: (public), (app), (admin)
  src/              components, hooks, lib/api, proxy (route guards)
docs/               Everything above
scripts/            verify_compliance.py — the repository-level checks
```

The purity boundary in `backend/app/ml/` is enforced, not merely intended: a test
walks its AST and fails on any import outside the standard library. That is what
lets the evaluation run with no database and produce byte-identical output on any
machine.

---

## Technology

**Backend** — Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0, Alembic,
PostgreSQL 16, spaCy, scikit-learn, PyJWT, bcrypt.

**Frontend** — Next.js 16 (App Router), React 18, TypeScript, TanStack Query,
Tailwind v3, shadcn/ui.

**Infrastructure** — Docker, Docker Compose, Render, Vercel.

Python is pinned to 3.12 for a concrete reason: `spacy` 3.8 has no working wheel
for 3.13/3.14 and the fallback source build usually fails. The full explanation is
at the top of `backend/requirements.txt`.

---

## Engineering

- **990 backend tests**, ruff and mypy clean.
- **56 Playwright tests** (Playwright + axe) over the live application.
- **Explicit browser security headers** — a Content Security Policy, frame
  denial, MIME sniffing prevention, referrer and permissions policies — served
  by `frontend/next.config.ts`; route guards use the Next.js 16 `proxy.ts`
  convention.
- **Determinism** is a stated acceptance criterion: the same input gives the same
  output on every run, and there is a test for it.
- **The app refuses to start** without a real 32-character signing key, rather than
  falling back to a weak default.
- **Ownership violations return 404, not 403**, so the API is not an enumeration
  oracle.
- **Provider requests fail closed:** user-supplied provider URLs are validated
  at save time and re-checked after DNS resolution; HTTP redirects are refused;
  keyless local providers (Ollama) work without sending an empty credential.
- **Two bugs that only running the product found** — a container-only upload
  failure and a 404 on an admin endpoint — are documented in
  [`docs/report.md`](docs/report.md) along with the tests that now prevent them.

---

## Licence

All rights reserved. Contact the repository owner for licensing.
