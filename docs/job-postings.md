# Job Postings — the vacancy board

CareerLens always had a *knowledge base* of job **roles**: 100 career
archetypes with weighted required skills, which the recommendation engine
scores users against. What it did not have was the thing candidates
actually apply to — a **vacancy** at a company, in a place, for a salary,
before a deadline. This document describes the posting layer (migration
`0015_job_postings`, extended by `0016_tracker_and_alerts` and
`0017_market_features`) that sits on top of the role engine without changing
it.

## The core idea: a posting linked to a role carries an explainable match

Every posting may link to one `JobRole`. When it does, a signed-in
candidate sees a match percentage on the board card and the detail page —
and that number is **the engine's own compatibility score** for that role
from their latest recommendation run, with the matched/missing skills
listed. From there it is one click to the skill-gap report and the
learning roadmap for exactly the skills the employer needs.

The large job boards (LinkedIn, Indeed) offer opaque "your profile
matches" signals. CareerLens' differentiator is that the score opens up:
*which* skills, at *what* weight, and *what to learn next*. Two honesty
rules guard the number:

- With a stored recommendation run, the score is that run's compatibility
  (`source: "recommendation_run"`).
- Without one, it falls back to weighted coverage of the candidate's
  confirmed skills against the role's requirements, labelled as such
  (`source: "skill_coverage"`) — never dressed up as the engine's score.
- A posting with **no linked role has no score at all**. The UI renders
  nothing rather than inventing a percentage.

## Lifecycle

```
admin draft ──publish──► published ──close──► closed
  ▲                      │                   │
  └──── unpublish ───────┘                   │
                      published ──archive──► archived

employer submission ──► pending_review ──publish──► published
        ▲                    │                    │
        └── edit/resubmit ───┴── reject/close/delete
```

- Administrator-created postings are **born drafts**. Employer submissions are
  born `pending_review`, can never self-feature, and stay hidden from every
  public route until an administrator publishes them. Editing an employer
  posting resubmits it for review. Publishing sets `published_at` and makes the
  posting visible on the public board.
- Publishing a posting whose deadline has already passed is refused
  (422) — extend the deadline first.
- A published posting past its deadline leaves the board list
  automatically (expiry is derived from today's date, not a nightly job)
  and its detail page shows a "deadline passed" state.
- **Closed** postings stay readable with a closed badge; **archived**
  postings are admin-only. Drafts are 404 to everyone but admins.
- Deleting is refused (409) while any application records exist —
  archive instead, so applicants keep their history. Deleting a
  `JobRole` archetype *unlinks* its postings (`ON DELETE SET NULL`); the
  vacancy survives, it only loses its calculated match.

## Applying: external and internal

A posting either carries an `external_apply_url` or it doesn't.

- **External.** The administrator supplies the employer's own application
  URL, validated to a plain absolute `http(s)` URL with a host — no
  `javascript:`, `data:`, relative paths, or credential-embedded URLs
  (schema-level validator, mirrored in the admin form). For the
  candidate, "Apply Now" opens a *“You are leaving CareerLens”*
  confirmation naming the destination host; confirming records the
  application here first, then opens the employer's page in a new tab
  (`noopener,noreferrer`). The URL is snapshotted onto the application
  row, so a later admin edit doesn't rewrite where past applicants were
  sent.
- **Internal.** No external URL (or the candidate chooses *"apply through
  CareerLens"* even when one exists): the candidate writes an optional
  note and submits in-app. The application appears in the admin panel
  (`/admin/postings/{id}`) where it can be worked along the pipeline:
  `applied → shortlisted → interview → offer`, or `rejected` /
  `withdrawn`. Candidates see status changes under **My applications**.

One row per (user, posting) — enforced by a unique constraint — so
double-clicks cannot double-apply, and re-applying after withdrawing
reactivates the same auditable record.

## The board

`/jobs` is **public**, like Indeed and LinkedIn: anyone may browse before
creating an account. Signed-in visitors additionally get match scores,
saved state, applied state, a *Recently viewed* strip, and
sorting by **Best match for me**.

- **Search** matches title, company, location, category, description and
  the posting's skill labels.
- **Filters**: location, category (with live facet counts), employment
  type, workplace type (on-site / hybrid / remote), seniority, linked
  role, minimum salary (a posting must disclose a ceiling at or above
  the floor — undisclosed pay is excluded while the filter is on), and
  featured-only.
- **Sort**: newest (featured first), closing soonest, highest salary,
  best match.
- Every card shows the company (logo image when an administrator supplied
  one, monogram otherwise), location and workplace badges, salary band,
  deadline urgency ("Closes in 3 days"), and how long ago it was posted.

Signed-in actions: **save/bookmark** (the bookmark on every card),
**view tracking** (powers Recently viewed and admin view counts;
anonymous views are deliberately not recorded), **apply** as above, and
**withdraw** from My applications.

## Admin operations

`/admin/postings` lists every posting in every state with derived
engagement counts — views, saves, applications — computed from the
engagement tables at read time (no denormalised counters to drift).
Create/edit uses one form covering title, company, logo and website
URLs, linked role, category, location, workplace/employment type,
seniority, salary band with currency and period, deadline, external
apply URL, description, responsibilities, requirements, display skills,
and the featured flag. Lifecycle buttons (publish / unpublish / close /
archive / guarded delete) and the per-posting application pipeline live
on the list and detail screens. Every transition is audit-logged
(`job_posting.*`, `job_application.*`).

The admin overview gains live board aggregates: published postings, drafts,
pending-review postings, total applications, saves, views and open reports.

## Employer portal, trust checks, reports and moderation

- **Employer portal** (`/api/employer/postings...`, `/api/employer/applications/{id}`,
  `/employer`). Self-service registration with `account_type=employer` creates
  an `employer` role — public registration can never mint an administrator.
  Employers create, edit, close and delete their own postings and move
  applicants through their own hiring pipeline. Ownership violations return 404.
- **Posting checks.** `GET /api/postings/{id}` includes `trust` with explicit
  per-field checks: salary disclosure, deadline, freshness, company website,
  application destination host match, description detail and suspicious payment
  phrases. Each check is `pass`, `warn` or `unknown`; there is **no aggregate
  score** and no claim that a posting is safe. The UI shows every check and its
  evidence.
- **Reporting and moderation.** Signed-in candidates can report a posting as
  `scam`, `misleading`, `discriminatory`, `expired` or `other` with optional
  details (one report per reporter and posting). Administrators triage reports
  at `/admin/reports` (`open → reviewing → resolved`/`dismissed`) with a
  resolution note and audit entries. A report never auto-deletes a posting.
- **Cover letter studio.** `POST /api/postings/{id}/cover-letter` and tracker
  cover-letter routes generate a deterministic draft from confirmed profile
  rows, store it on the tracker entry and let the candidate edit it or download
  it as Markdown/DOCX.

## Sample data

```bash
python -m scripts.seed_job_postings   # 8 published sample postings, idempotent by slug
```

Fictional employers, `example.com` apply URLs, deadlines computed from
today. Delete or archive them before any real use.

## API summary

| Area | Endpoints |
|---|---|
| Public | `GET /api/postings`, `GET /api/postings/facets`, `GET /api/postings/{id}`, `GET /api/postings/{id}/similar` |
| Member | `POST /{id}/view`, `POST /{id}/save`, `GET /saved`, `GET /recent`, `POST /{id}/apply`, `GET /applications`, `POST /applications/{id}/withdraw`, `POST /{id}/track`, `POST /{id}/resume-pack`, `GET /{id}/resume-pack/download`, `POST /{id}/cover-letter`, `GET /{id}/cover-letter/download`, `POST /{id}/report` |
| Tracker | `GET/POST /api/tracker`, `GET/PATCH/DELETE /api/tracker/{id}`, `GET /api/tracker/analytics`, `GET/POST/DELETE /api/tracker/{id}/cover-letter`, `GET /api/tracker/{id}/cover-letter/download`, `GET/POST /api/tracker/alerts`, `DELETE /api/tracker/alerts/{id}` |
| Employer | `GET/POST /api/employer/postings`, `GET/PATCH/DELETE /api/employer/postings/{id}`, `POST /api/employer/postings/{id}/close`, `GET /api/employer/postings/{id}/applications`, `PATCH /api/employer/applications/{id}` |
| Admin | `GET/POST /api/admin/postings`, `GET/PATCH/DELETE /{id}`, `POST /{id}/publish|unpublish|close|archive`, `GET /{id}/applications`, `PATCH /applications/{id}`, `GET /api/admin/posting-reports`, `PATCH /api/admin/posting-reports/{id}` |

Full reference: [`docs/api.md`](api.md) (generated). Schema:
[`docs/erd.md`](erd.md) (generated, 32 tables).

## Tracker, alerts and the resume pack

Three candidate-side additions sit on top of the board:

- **Personal job tracker** (`job_tracker_entry`, `/api/tracker`). A job in
  the seeker's own pipeline — stage (`bookmarked → applying → applied →
  interviewing → offer/accepted`, or rejected/withdrawn), contact,
  follow-up date, notes, applied date. A board posting is snapshotted into
  the tracker (`POST /api/postings/{id}/track`, idempotent per posting);
  jobs found anywhere else are added by hand with an optional URL (the
  posting schema's http(s) rule applies). The link back to the posting is
  `ON DELETE SET NULL`: the pipeline outlives the listing.
- **Saved-search alerts** (`saved_search`, `/api/tracker/alerts`). A named
  filter set (keyword, category, location, type, workplace, seniority,
  role, minimum salary, featured). Current matches are checkable on demand
  (the tracker page and the jobs page's "save these filters as an alert"),
  and publishing a posting mails every matching search whose
  `email_alerts` is on — once per search, because `last_notified_at`
  advances after the publish commit, so an alert failure can never fail a
  publish. A failed delivery leaves the watermark unchanged so the catch-up
  sweep (`python -m scripts.dispatch_alerts`) can retry it; the sweep sends
  one digest per search and is idempotent. There is no in-process scheduler:
  delivery is publish-triggered, on-demand, or run by that command.
- **Tailored resume pack** (`POST /api/postings/{id}/resume-pack`). A
  deterministic document built from the confirmed profile — skills ordered
  by the linked role's weights, then experience, projects, education and
  certifications exactly as stored. The role's missing skills are returned
  to the user and kept out of the document. The markdown is stored on the
  tracker entry and stays downloadable (Markdown or DOCX) as the version
  that was sent.

## Known limitations / future work

- **No built-in scheduler.** The catch-up sweep sends one digest per search
  and can be previewed with `python -m scripts.dispatch_alerts --dry-run`,
  but the deployment must schedule it (a Render cron job or system cron); the
  API process runs no timer of its own.
- **Employer identity is not independently verified.** Every posting still
  passes an administrator review, but a reviewed posting is not an identity
  check or an endorsement of the company.
- **Posting checks are not a guarantee.** They derive only from the posting's
  own fields, so a convincing scam or a legitimate posting with sparse fields
  can be misclassified; there is deliberately no opaque safety score.
- **Reports require a person.** The moderation queue triages flags but ships no
  automated removal or classifier.
- **Match only via linked role.** An unlinked posting has no score (see
  above). Admins are nudged to link in the form.
- **Anonymous engagement is uncounted** by design (see *view tracking*).
- **One application per posting per user**, ever (reactivation after
  withdrawal keeps the original `applied_at` lineage in one row).
