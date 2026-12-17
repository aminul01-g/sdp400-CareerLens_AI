# API Reference

Base URL in production: `https://<api-host>`  
Local: `http://localhost:8000`  
Interactive schema: `/docs` (Swagger UI), `/redoc`, `/openapi.json`

**119 paths, 162 operations.** Generated from the live OpenAPI schema by `backend/scripts/generate_api_docs.py`, so this page cannot describe an API the application does not have. Re-run that script after changing a route.

## Conventions

**Errors.** Every error has the same envelope, whatever produced it:

```json
{
  "error": {
    "code": "validation_error",
    "message": "One or more fields are invalid.",
    "errors": [{ "field": "email", "message": "value is not a valid email address" }]
  }
}
```

| Status | `code` | When |
| --- | --- | --- |
| 400 | `bad_request` | Malformed request the schema could not reject. |
| 401 | `unauthorized` | Missing, expired or invalid token. |
| 403 | `forbidden` | Authenticated, but the role is insufficient. |
| 404 | `not_found` | Absent, **or owned by another user**. See below. |
| 409 | `conflict` | Uniqueness violation, e.g. an email already registered. |
| 422 | `validation_error` | Pydantic rejected the body; `errors` is per field. |
| 503 | `feature_disabled` | An optional feature is switched off. |

**Why a 404 and not a 403 for someone else's record.** Returning 403 would confirm the id exists, which turns the API into an enumeration oracle. Every ownership check therefore reports 404, and the tests assert it.

**Authentication.** `Authorization: Bearer <access_token>`. Tokens are JWTs, HS256, valid for `ACCESS_TOKEN_EXPIRE_MINUTES` (default 1440).

**Pagination.** List routes accept `limit` and `offset` and return `{items, total, limit, offset}`.

**CORS.** Only the origins in `ALLOWED_ORIGINS` are permitted. An empty value means no browser origin is allowed, which is the safe default.

## Endpoints

### Health

Liveness and readiness. `/health` fails when the database is unreachable.

#### `GET /`

Service banner

- Auth: public
- Success: `200`

#### `GET /health`

Liveness and database readiness

- Auth: public
- Success: `200`

#### `GET /readyz`

Readiness probe

- Auth: public
- Success: `200`

### Authentication

Session lifecycle. Every other route needs `Authorization: Bearer <token>`.

#### `POST /api/auth/forgot-password`

Ask for a password-reset link

- Auth: public
- Success: `202`
- Errors: `422, 429`

Start a password reset.

#### `POST /api/auth/guest`

Start a read-only guest demo session

- Auth: public
- Success: `200`
- Errors: `429`

Mint a session for the shared guest account. No credentials needed.

#### `POST /api/auth/login`

Exchange credentials for an access token

- Auth: public
- Success: `200`
- Errors: `401, 422, 429`

#### `POST /api/auth/logout`

End the client session

- Auth: bearer token
- Success: `204`
- Errors: `401`

Acknowledge a logout.

#### `GET /api/auth/me`

The authenticated user

- Auth: bearer token
- Success: `200`

#### `PATCH /api/auth/me`

Update name or password

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `DELETE /api/auth/me`

Delete the account and all of its data

- Auth: bearer token
- Success: `204`

Delete the authenticated user.

#### `POST /api/auth/refresh`

Issue a fresh access token

- Auth: bearer token
- Success: `200`
- Errors: `401, 422`

Re-issue a token for a still-valid subject.

#### `POST /api/auth/register`

Create an account and start a session

- Auth: public
- Success: `201`
- Errors: `409, 422, 429`

Register a new user. Returns a token so the session starts immediately.

#### `POST /api/auth/resend-verification`

Send another verification email

- Auth: bearer token
- Success: `202`

Send a fresh verification email to the signed-in user.

#### `POST /api/auth/reset-password`

Set a new password with a reset token

- Auth: public
- Success: `200`
- Errors: `422`

Consume a reset token and set a new password.

#### `POST /api/auth/verify-email`

Confirm an email address

- Auth: public
- Success: `200`
- Errors: `422`

Consume a verification token and mark the address as verified.

### Profile

The single profile a user owns, and the work history on it.

#### `GET /api/profile`

The caller's profile

- Auth: bearer token
- Success: `200`

#### `POST /api/profile`

Create or replace the caller's profile

- Auth: bearer token
- Success: `201`
- Errors: `422`

Idempotent: a user who already has a profile has it updated, not duplicated.

#### `PATCH /api/profile`

Partially update the profile

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `DELETE /api/profile`

Delete the profile (account and data are kept)

- Auth: bearer token
- Success: `204`

Deletes the profile row only.

#### `GET /api/work-history`

The caller's work history

- Auth: bearer token
- Success: `200`

#### `POST /api/work-history`

Add a role to the work history

- Auth: bearer token
- Success: `201`
- Errors: `422`

#### `PATCH /api/work-history/{entry_id}`

Update Work History

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/work-history/{entry_id}`

Delete Work History

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

#### `POST /api/work-history/{entry_id}/confirm`

Accept a role the CV pipeline proposed

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Accept a proposal.

### Skills

User skills and the taxonomy they are drawn from. `POST /api/skills/confirm` is the CV confirmation gate: it is the only path from a *detected* skill to a *declared* one.

#### `GET /api/skills`

The caller's skills

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `source, category`

#### `POST /api/skills`

Add a skill from the taxonomy

- Auth: bearer token
- Success: `201`
- Errors: `409, 422`

#### `POST /api/skills/confirm`

Confirm or reject CV-detected skills

- Auth: bearer token
- Success: `200`
- Errors: `422`

Upsert accepted skills into ``user_skill``.

#### `GET /api/skills/taxonomy`

Search the skill taxonomy by name or alias

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `q, category, limit, offset`

Searching ``sklearn`` finds ``Scikit-learn`` — the alias feature made visible.

#### `GET /api/skills/taxonomy/categories`

The taxonomy's categories, for a filter that does not depend on the user

- Auth: bearer token
- Success: `200`

The distinct categories in the skill taxonomy.

#### `PATCH /api/skills/{skill_id}`

Update proficiency, years used, or confirmed state

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/skills/{skill_id}`

Remove a skill

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

### Projects, education, certifications

Full CRUD. Every row is scoped to its owner; another user's id returns 404.

#### `GET /api/certifications`

The caller's certifications

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `POST /api/certifications`

Add a certification

- Auth: bearer token
- Success: `201`
- Errors: `422`

#### `GET /api/certifications/{cert_id}`

Get Certification

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `PATCH /api/certifications/{cert_id}`

Update Certification

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/certifications/{cert_id}`

Delete Certification

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

#### `GET /api/education`

The caller's education records

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `POST /api/education`

Add a degree

- Auth: bearer token
- Success: `201`
- Errors: `422`

#### `GET /api/education/{record_id}`

Get Education

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `PATCH /api/education/{record_id}`

Update Education

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/education/{record_id}`

Delete Education

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

#### `GET /api/projects`

The caller's projects

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

Paged. The generic Page[ProjectRead] is the response model, so the

#### `POST /api/projects`

Create a project

- Auth: bearer token
- Success: `201`
- Errors: `422`

#### `GET /api/projects/{project_id}`

One project

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `PATCH /api/projects/{project_id}`

Update a project

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/projects/{project_id}`

Delete a project

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

### CV

Upload, inspect, delete. Extraction proposes skills; it never applies them.

#### `GET /api/cv`

The caller's uploads

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `POST /api/cv/upload`

Upload a CV, extract its text, and detect skills

- Auth: bearer token
- Success: `201`
- Errors: `401, 413, 415, 422, 429`

Extraction runs on upload; nothing is written to ``user_skill`` here.

#### `GET /api/cv/{upload_id}`

One upload with its detected skills

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/cv/{upload_id}`

Delete an upload and the stored file

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

Removes the row **and** the file on disk.

#### `POST /api/cv/{upload_id}/apply`

Import everything accepted from this CV into the profile

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Apply the confirmation screen's selections in one call.

#### `GET /api/cv/{upload_id}/ats-report`

ATS readability report for one upload's extracted text

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Deterministic checks over the stored text — contact details,

#### `GET /api/cv/{upload_id}/text`

The extracted plain text

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

### Recommendations

`POST` generates and stores a run. `GET /api/recommendations/runs` is a history, so the UI can list past runs without regenerating.

#### `POST /api/recommendations`

Generate a ranked, explainable set of recommendations

- Auth: bearer token
- Success: `201`
- Errors: `401, 409, 422, 429`

Runs the deterministic engine and persists the run.

#### `GET /api/recommendations/progress`

Compatibility trend for one role across the caller's runs

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`
- Query: `job_role_id`

The closed-loop evidence, read from stored runs — never recomputed.

#### `GET /api/recommendations/runs`

The caller's run history

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `GET /api/recommendations/runs/{run_id}`

A persisted run, read from the database

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Read-only, and never recomputed — a stored run is a historical record.

#### `GET /api/recommendations/runs/{run_id}/feedback`

What the caller said about the roles in a run

- Auth: bearer token
- Success: `200`
- Errors: `422`

``job_role_id -> action`` for one of the caller's runs.

#### `POST /api/recommendations/runs/{run_id}/roles/{job_role_id}/feedback`

Record what the user did with a recommended role

- Auth: bearer token
- Success: `201`
- Errors: `401, 404, 422`

Say whether a role is worth keeping.

### Skill gap

Per-role gap analysis with tiered missing skills. The learning path is optional and off by default.

#### `GET /api/skill-gap/{job_role_id}`

Skill-gap analysis for a target role

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Reads confirmed ``user_skill`` rows only.

#### `POST /api/skill-gap/{job_role_id}/learning-path`

Optional LLM-generated learning path

- Auth: bearer token
- Success: `200`
- Errors: `422, 503`

The one route in the system that may return ``503``.

### AI assistant

The optional AI layer. Every route here answers `503 feature_disabled` when no model provider is configured, and none of them is on the path of a core feature. The engine still owns every score: the model explains, sequences, drafts and asks, and never decides.

#### `POST /api/ai/cv-advice`

Suggest how to present a CV more effectively

- Auth: bearer token
- Success: `200`
- Errors: `404, 422, 503`

Review an analysed CV and suggest clearer, more effective wording.

#### `GET /api/ai/interviews`

The user's interview history

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

Past sessions, newest first, with the practice score each one averaged.

#### `POST /api/ai/interviews`

Start a mock interview and generate its questions

- Auth: bearer token
- Success: `201`
- Errors: `422, 503`

Prepare an interview for a role or a pasted job description.

#### `GET /api/ai/interviews/{session_id}`

One interview session with its feedback

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

The session, every exchange, and the feedback given.

#### `DELETE /api/ai/interviews/{session_id}`

Delete an interview session

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

Remove the session and its exchanges.

#### `POST /api/ai/interviews/{session_id}/answers`

Submit an answer and receive structured feedback

- Auth: bearer token
- Success: `200`
- Errors: `404, 422, 503`

Assess one answer against the five-dimension rubric.

#### `POST /api/ai/interviews/{session_id}/next-question`

A follow-up question based on the previous answer

- Auth: bearer token
- Success: `200`
- Errors: `404, 422, 503`

A question that digs into what the candidate actually said.

#### `POST /api/ai/job-analysis`

Analyse a job description against the user's profile

- Auth: bearer token
- Success: `200`
- Errors: `422, 503`

Extract the requirements, normalise them, and compare them with the profile.

#### `POST /api/ai/mentor/ask`

Ask the career assistant a question

- Auth: bearer token
- Success: `200`
- Errors: `422, 503`

Answer one question, grounded in the user's verified record.

#### `GET /api/ai/providers`

List your saved LLM provider configurations

- Auth: bearer token
- Success: `200`

Your configurations, default first.

#### `POST /api/ai/providers`

Save a new LLM provider configuration

- Auth: bearer token
- Success: `201`
- Errors: `422`

Save a provider, base URL, model and (encrypted) API key.

#### `POST /api/ai/providers/list-models`

List the models a provider endpoint advertises

- Auth: bearer token
- Success: `200`
- Errors: `422`

Discover model ids from an unsaved configuration.

#### `GET /api/ai/providers/presets`

The LLM providers a user can connect

- Auth: public
- Success: `200`

Provider presets: labels, default base URLs and suggested models.

#### `POST /api/ai/providers/test`

Test a provider configuration before saving it

- Auth: bearer token
- Success: `200`
- Errors: `422`

Reach the endpoint and ask the model to answer, without saving.

#### `GET /api/ai/providers/{config_id}`

One saved provider configuration

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

One configuration. Never carries the API key.

#### `PATCH /api/ai/providers/{config_id}`

Update a saved provider configuration

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Amend a configuration. An empty api_key keeps the stored key.

#### `DELETE /api/ai/providers/{config_id}`

Delete a saved provider configuration

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

Remove a configuration, deleting its stored credential with it.

#### `POST /api/ai/providers/{config_id}/default`

Make a configuration the default provider

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

The default is the configuration every AI feature uses for this user.

#### `POST /api/ai/providers/{config_id}/models`

List the models of a saved configuration

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Discover model ids using the stored credential.

#### `POST /api/ai/providers/{config_id}/test`

Test a saved provider configuration

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Test a saved configuration and record the outcome on it.

#### `GET /api/ai/roadmaps`

The user's saved learning plans

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

The user's plans, newest first.

#### `POST /api/ai/roadmaps`

Generate a learning plan for a role and save it

- Auth: bearer token
- Success: `201`
- Errors: `422, 503`

Build a four- or six-week plan from the engine's own gap report.

#### `GET /api/ai/roadmaps/{roadmap_id}`

One saved learning plan

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

A plan and the learner's progress on it.

#### `DELETE /api/ai/roadmaps/{roadmap_id}`

Delete a saved learning plan

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

Remove a plan and its tasks.

#### `PATCH /api/ai/roadmaps/{roadmap_id}/tasks/{task_key}`

Record progress on one task

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Mark a task complete, add a note, or attach a portfolio link.

#### `POST /api/ai/roadmaps/{roadmap_id}/tasks/{task_key}/skill-outcome`

Record the skill a completed task earned, at the claimed proficiency

- Auth: bearer token
- Success: `200`
- Errors: `404, 409, 422`

Close the loop from learning to scoring.

#### `GET /api/ai/status`

Whether the AI layer is available on this deployment

- Auth: bearer token
- Success: `200`

The provider's availability, and which model is answering for this user.

### Job roles (public)

Readable without a token, so a signed-out visitor can browse.

#### `GET /api/jobs`

Browse active job roles

- Auth: public
- Success: `200`
- Errors: `422`
- Query: `family, q, page, page_size`

#### `GET /api/jobs/families`

Role families with counts

- Auth: public
- Success: `200`

#### `GET /api/jobs/{role_id}`

Get Job

- Auth: public
- Success: `200`
- Errors: `404, 422`

Includes the weighted skill set, so a user can see what a role asks for.

### Job postings

Published vacancies layered over the job-role knowledge base. Browsing is public (signed-in visitors also get match scores, trust checks and saved/applied flags); saving, applying, cover-letter drafting, reporting and view-tracking require a bearer token. Unpublished postings are 404 on the public routes.

#### `GET /api/postings`

Browse published job postings

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `q, category, location, company, employment_type, workplace_type, seniority, job_role_id, min_salary, featured_only, posted_within_days, sort, page, page_size`

#### `GET /api/postings/applications`

The caller's applications

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `POST /api/postings/applications/{application_id}/withdraw`

Withdraw one of the caller's applications

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `GET /api/postings/facets`

Filter facets with live counts

- Auth: public
- Success: `200`

#### `GET /api/postings/recent`

Recently viewed live postings

- Auth: bearer token
- Success: `200`

#### `GET /api/postings/saved`

The caller's saved jobs, newest first

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `GET /api/postings/{posting_id}`

Get Posting

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `POST /api/postings/{posting_id}/apply`

Apply — externally (returns the employer's URL) or internally

- Auth: bearer token
- Success: `201`
- Errors: `404, 409, 422`

#### `POST /api/postings/{posting_id}/cover-letter`

Generate a truth-bounded cover letter draft and store it on my tracker

- Auth: bearer token
- Success: `201`
- Errors: `404, 422`

#### `GET /api/postings/{posting_id}/cover-letter/download`

Download the stored cover letter (markdown or DOCX)

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`
- Query: `format`

#### `POST /api/postings/{posting_id}/report`

Report a posting for moderation review

- Auth: bearer token
- Success: `201`
- Errors: `404, 409, 422`

#### `POST /api/postings/{posting_id}/resume-pack`

Generate a tailored resume pack for this posting and store it on my tracker entry

- Auth: bearer token
- Success: `201`
- Errors: `404, 422`

Deterministic: the confirmed profile ordered by this role's weights.

#### `GET /api/postings/{posting_id}/resume-pack/download`

Download the stored tailored resume pack (markdown or DOCX)

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`
- Query: `format`

The exact pack stored at generation time — not a regeneration, so

#### `POST /api/postings/{posting_id}/save`

Toggle a bookmark on this posting

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `GET /api/postings/{posting_id}/similar`

Other live openings in the same category/company/role

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `POST /api/postings/{posting_id}/track`

Add this posting to my personal job tracker

- Auth: bearer token
- Success: `201`
- Errors: `404, 422`

Snapshot the posting into the caller's pipeline. Tracking the same

#### `POST /api/postings/{posting_id}/view`

Record that the caller viewed this posting

- Auth: bearer token
- Success: `204`
- Errors: `422`

### Job tracker and alerts

The member's application tracker: stages, follow-up dates, saved searches and alert preferences, deterministic cover-letter editing and pipeline analytics. Every row is scoped to its owner.

#### `GET /api/tracker`

My tracked jobs

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `stage`

#### `POST /api/tracker`

Track a job (from a board posting, or by hand)

- Auth: bearer token
- Success: `201`
- Errors: `422`

#### `GET /api/tracker/alerts`

My saved searches, with current matches

- Auth: bearer token
- Success: `200`

#### `POST /api/tracker/alerts`

Save a search to watch for new postings

- Auth: bearer token
- Success: `201`
- Errors: `422`

#### `DELETE /api/tracker/alerts/{search_id}`

Delete one of my saved searches

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

#### `GET /api/tracker/analytics`

Pipeline analytics computed from my tracker rows

- Auth: bearer token
- Success: `200`

#### `GET /api/tracker/{entry_id}`

One tracked job

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `PATCH /api/tracker/{entry_id}`

Move a tracked job (stage, follow-up, contact, notes)

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/tracker/{entry_id}`

Stop tracking a job

- Auth: bearer token
- Success: `204`
- Errors: `404, 422`

#### `GET /api/tracker/{entry_id}/cover-letter`

Read the stored cover letter for this tracked job

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `POST /api/tracker/{entry_id}/cover-letter`

Generate a truth-bounded cover letter for this tracked job

- Auth: bearer token
- Success: `201`
- Errors: `404, 422`

#### `PUT /api/tracker/{entry_id}/cover-letter`

Save an edited cover letter on this tracked job

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `GET /api/tracker/{entry_id}/cover-letter/download`

Download the stored cover letter (markdown or DOCX)

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`
- Query: `format`

### Employer portal

Requires the `employer` role. Employers submit postings for administrator review, edit or close their own postings, and move applicants through their hiring pipeline. Ownership checks return 404.

#### `PATCH /api/employer/applications/{application_id}`

Move an applicant along the hiring pipeline (own postings only)

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `GET /api/employer/postings`

My organisation's postings, any status, with engagement counts

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `status, page, page_size`

#### `POST /api/employer/postings`

Submit a posting for admin review

- Auth: bearer token
- Success: `201`
- Errors: `422`

Employer submissions are born ``pending_review`` and never featured.

#### `GET /api/employer/postings/{posting_id}`

Get Employer Posting

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `PATCH /api/employer/postings/{posting_id}`

Edit my posting (resubmits it for admin review)

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/employer/postings/{posting_id}`

Delete my posting with no applications

- Auth: bearer token
- Success: `204`
- Errors: `404, 409, 422`

#### `GET /api/employer/postings/{posting_id}/applications`

Applications received for one of my postings

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`
- Query: `page, page_size`

#### `POST /api/employer/postings/{posting_id}/close`

Close my posting

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

### Dashboard

Real aggregates computed from the database, never a hard-coded figure.

#### `GET /api/dashboard/completeness`

0-100 profile completeness with named next steps

- Auth: bearer token
- Success: `200`

#### `GET /api/dashboard/summary`

Real counts for this user

- Auth: bearer token
- Success: `200`

### Feedback

Optional, not one of the proposal's nine modules.

#### `POST /api/feedback`

Send feedback

- Auth: bearer token
- Success: `201`
- Errors: `422`

### Admin

Requires the `admin` role. A normal user gets 403, not 404.

#### `GET /api/admin/audit`

The audit trail, newest first

- Auth: bearer token
- Success: `200`
- Errors: `401, 403, 422`
- Query: `action, entity_type, actor_id, page, page_size`

Who changed what, when, and from where.

#### `GET /api/admin/evaluation`

The committed evaluation report as JSON

- Auth: bearer token
- Success: `200`
- Errors: `404`

Serve the **committed** report rather than re-running the harness.

#### `GET /api/admin/feedback`

Submitted feedback, paged

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `category, page, page_size`

#### `GET /api/admin/health`

Lightweight admin liveness probe

- Auth: bearer token
- Success: `200`

A probe proving the role gate works end to end.

#### `GET /api/admin/jobs`

List every role, including deactivated ones

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `q, family, is_active, page, page_size`

#### `POST /api/admin/jobs`

Create a job role with its weighted required skills

- Auth: bearer token
- Success: `201`
- Errors: `409, 422`

#### `GET /api/admin/jobs/{role_id}`

Get Job Admin

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `PATCH /api/admin/jobs/{role_id}`

Update Job

- Auth: bearer token
- Success: `200`
- Errors: `404, 409, 422`

#### `DELETE /api/admin/jobs/{role_id}`

Delete a job role

- Auth: bearer token
- Success: `204`
- Errors: `404, 409, 422`

#### `PUT /api/admin/jobs/{role_id}/skills`

Atomically replace a role's weighted required-skill set

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

Full replacement, not a diff.

#### `GET /api/admin/overview`

Real system aggregates

- Auth: bearer token
- Success: `200`

#### `GET /api/admin/posting-reports`

Candidate reports about postings, newest first

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `status, posting_id, page, page_size`

#### `PATCH /api/admin/posting-reports/{report_id}`

Record a moderation disposition for one report

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `GET /api/admin/postings`

Every posting, any status, with engagement counts

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `q, status, category, company, featured_only, page, page_size`

#### `POST /api/admin/postings`

Create a draft posting

- Auth: bearer token
- Success: `201`
- Errors: `422`

#### `PATCH /api/admin/postings/applications/{application_id}`

Move an application along the hiring pipeline

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `GET /api/admin/postings/{posting_id}`

Get Posting Admin

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `PATCH /api/admin/postings/{posting_id}`

Update Posting

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `DELETE /api/admin/postings/{posting_id}`

Delete a posting with no applications

- Auth: bearer token
- Success: `204`
- Errors: `404, 409, 422`

#### `GET /api/admin/postings/{posting_id}/applications`

Applications received for one posting

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `POST /api/admin/postings/{posting_id}/archive`

Archive a posting (hidden everywhere except admin)

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `POST /api/admin/postings/{posting_id}/close`

Close a posting (visible with a closed badge, no longer applyable)

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `POST /api/admin/postings/{posting_id}/publish`

Publish a draft/closed/archived posting

- Auth: bearer token
- Success: `200`
- Errors: `404, 422`

#### `POST /api/admin/postings/{posting_id}/unpublish`

Return a posting to draft (hidden from the board)

- Auth: bearer token
- Success: `200`
- Errors: `422`

#### `GET /api/admin/taxonomy`

Browse the skill taxonomy

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `q, category, page, page_size`

#### `POST /api/admin/taxonomy`

Add a skill to the taxonomy

- Auth: bearer token
- Success: `201`
- Errors: `409, 422`

#### `PATCH /api/admin/taxonomy/{skill_id}`

Update Skill

- Auth: bearer token
- Success: `200`
- Errors: `404, 409, 422`

#### `DELETE /api/admin/taxonomy/{skill_id}`

Delete Skill

- Auth: bearer token
- Success: `204`
- Errors: `404, 409, 422`

#### `GET /api/admin/users`

Paged user list (never includes password_hash)

- Auth: bearer token
- Success: `200`
- Errors: `422`
- Query: `page, page_size`

#### `PATCH /api/admin/users/{user_id}/role`

Promote or demote

- Auth: bearer token
- Success: `200`
- Errors: `422`

An admin cannot demote themselves.

## Every other operation

None. Every published operation appears in a group above.

## Verifying this document

```bash
cd backend && python scripts/generate_api_docs.py && git diff --exit-code docs/api.md
```

A non-empty diff means the routes changed and this page was not regenerated. `tests/test_api_docs.py` runs exactly that check.

