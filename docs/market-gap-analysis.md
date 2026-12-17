# Market Gap Analysis

**Prepared:** 16 December 2026  
**Scope:** CareerLens AI as a commercial job-search product, not a proposal
deliverable. This analysis drops the academic feature boundary and compares the
product with tools candidates and employers can actually buy today.

## Method

Competitor capabilities and pricing were read from the vendors' own public pages
on 16 December 2026. Candidate pain points come from Huntr's Q1 2026 report,
which publishes its sample sizes and method. Sources are listed at the end.
Where a claim could not be verified on a primary page it is not used as a
requirement.

Two rules apply to anything built from this analysis:

1. Do not imitate a metric we cannot compute honestly. Jobscan and Teal sell
   proprietary ATS match scores; CareerLens can expose deterministic checks and
   explainable skill coverage, but must not label them as an ATS score.
2. Do not ship AI-generated claims about a candidate. Cover-letter drafting is
   therefore deterministic and truth-bounded to confirmed profile data.

## What the market already ships

| Capability | Teal | Jobscan | Huntr | Careerflow | Rezi | Simplify | CareerLens (before this pass) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Resume/ATS match analysis | Keyword matching; top 5 free, unlimited on Teal+ | ATS match rate, ATS-specific advice | Basic free, advanced scoring on Pro | ATS score checker | Rezi Score, keyword targeting | Resume tailoring | Skill overlap, missing skills and deterministic resume pack per posting |
| Cover letter | 2 free AI credits, unlimited on Teal+ | AI cover-letter generator | Unlimited AI cover letters on Pro | AI cover letter (Premium) | Cover letter builder/Pro | Not the focus | **Missing** |
| Application tracker | Unlimited on free | Included | Free tracks 100 jobs | Free, Kanban, reminders, notes, contacts, analytics | — | Free tracker | Stages, follow-up date, notes, saved searches, alerts |
| Analytics / follow-ups | Job-search tools | — | Job Search Metrics (Pro) | Tracker analytics, reminders | — | — | **Missing** |
| Browser autofill/clipper | Mentioned in market comparisons | Auto Apply (paid) | Chrome clipper + autofill | Extension, autofill | Chrome extension | Copilot autofill | **Missing** |
| Interview practice | Interview tracker | AI interview practice | — | AI mock interview | AI interview | Conversational AI interviews for employers | Mock interview with rubric (AI provider optional) |
| LinkedIn optimization | LinkedIn review and generators | Premium LinkedIn optimizer | LinkedIn resume tools | Free LinkedIn optimizer | — | — | **Missing** |
| Truth/trust signals on postings | — | — | — | — | — | — | **Missing** |
| Employer-side workflow | — | — | Career-center/org plans | Org plans | Enterprise sourcing/parsing APIs | Employer sourcing + branding | Admin-created postings only |

Sources: Teal pricing, Jobscan homepage and LinkedIn page, Huntr pricing,
Careerflow FAQ, Rezi pricing, Simplify homepage (URLs below).

## What candidates are telling the market

Huntr's Q1 2026 report (139,927 applications from 25,635 job seekers plus a
593-respondent survey) found:

- **93%** of surveyed job seekers had applied to or suspected a ghost job.
- **72%** had encountered a fraudulent posting, fake recruiter, payment request
  or other job scam.
- Only **1%** completely trust online job listings; **47%** trust them "a little"
  or "not at all".
- Tailored resumes converted at **4.23%** per application versus **2.07%** for
  base resumes — roughly a 2× difference.
- Users applying to 11–20 roles interviewed at **9.25%** per application versus
  **2.58%** for 100+ applications, which is the argument for a small, disciplined
  pipeline rather than spray-and-pray volume.

The report is platform telemetry and self-reported survey data, not a controlled
experiment; treat it as directional. Together with the competitor table it still
identifies four concrete gaps CareerLens could close in one pass without
pretending to be a resume design studio or a browser extension.

## Ranked gaps

| Rank | Gap | User impact | Feasibility in this codebase | Differentiation | Decision |
| --- | --- | --- | --- | --- | --- |
| 1 | Cover-letter drafting, editing and document download | Table stakes for applying; Tailored resumes convert better | High: confirmed profile + posting + existing Markdown→DOCX helper | **Truth-bounded**: deterministic facts only, no fabricated experience | **Built** |
| 2 | Posting trust checks + candidate reporting + moderation | Directly addresses ghost-job and scam distrust | High: all checks derive from posting fields | **Transparent checks, not a black-box scam score**; human moderation queue | **Built** |
| 3 | Tracker analytics: stage funnel, explicit rates, overdue follow-ups, stale applications | Turns the tracker into a decision tool | High: SQL over existing tracker rows | **Explicit numerator/denominator and definitions**, no invented benchmark | **Built** |
| 4 | Employer portal with review gate and applicant pipeline | Two-sided supply; employers need a reason to post | Medium: role migration, posting submission, applicant status updates | Review gate catches low-quality submissions; ownership-scoped | **Built** |
| 5 | LinkedIn visibility check | Recruiters search skills; several competitors ship it | Medium: deterministic checklist from profile fields works without OAuth scraping | Truth-bounded, no LinkedIn scraping | Deferred (next candidate) |
| 6 | Contacts / networking CRM | Teal, Huntr and Careerflow all treat contacts as core | Medium: new table + UI | Modest | Deferred |
| 7 | Browser extension / autofill | Biggest workflow time-saver in Simplify/Huntr/Careerflow | Low inside this repository: browser extension, broad host permissions, security review | Not addressed | Deferred; needs separate product/security track |
| 8 | ATS-parser-specific scoring | Jobscan's core selling point | Low without parser research and labelled outcomes | Risk of false precision | Deferred; keep explainable skill coverage instead |
| 9 | Resume templates and PDF/design editor | Rezi/Huntr/Teal parity | Medium-high design effort | Not a differentiator for this codebase | Deferred |
| 10 | Billing/paywall | Commercial operation | Not started | — | Deferred |

## What this pass closes

### 1. Cover Letter Studio

- `POST /api/postings/{id}/cover-letter` and the tracker routes generate a
  deterministic draft from **confirmed** profile rows (headline, summary,
  confirmed skills, confirmed work history, education, projects) plus the
  posting's title and company.
- The draft is stored on `job_tracker_entry.cover_letter`, editable in the
  tracker, and downloadable as Markdown or DOCX using the same converter as the
  resume pack.
- Missing facts are not invented. Regenerating after editing overwrites the
  draft, so the UI labels the action "Regenerate" and warns the user.

### 2. Posting Trust and Reporting

- Every public posting detail includes explicit `pass` / `warn` / `unknown`
  checks: salary disclosure, application deadline, freshness, company website,
  application destination host match, description detail and suspicious payment
  phrases. There is **no aggregate score**.
- Signed-in candidates can report a posting as scam, misleading, discriminatory,
  expired or other, with free text. One report per reporter per posting.
- Administrators triage reports (`open` → `reviewing` → `resolved` /
  `dismissed`) with a resolution note and audit entry. A report never
  auto-deletes a posting.

### 3. Application Analytics

- `GET /api/tracker/analytics` returns total/active counts, a count for every
  tracker stage, and two rates with explicit numerator, denominator and
  definition: *outcome recorded* and *interview or beyond*, plus overdue
  follow-ups and applications with no movement for more than 14 days.
- Computed only from the caller's tracker rows. No external benchmark is
  implied.

### 4. Employer Portal

- Self-service registration with `account_type=employer` creates an
  `employer` role; public registration can never mint an administrator.
- Employer submissions are created as `pending_review`, cannot self-feature,
  and are hidden from public routes until an administrator publishes them.
  Editing a submitted or published posting returns it to `pending_review`.
- Employers manage only their own postings and applicants. Administrators see
  the employer identity in the review queue and can publish, close, archive or
  delete.

## Remaining gaps and honest limits

- **No browser extension/autofill, contacts CRM, LinkedIn scan, resume design
  templates or billing.** Competitors are ahead on those; this pass closes the
  four highest-impact, highest-feasibility gaps.
- **No ATS score.** Deterministic checks and explainable match scores are not a
  prediction of any vendor's parser.
- **No employer identity verification** beyond administrator review of each
  submission; a reviewed posting is not an endorsement.
- **Cover letters are template-composed, not generative.** That is deliberate
  for truthfulness, but it will read more formulaic than a paid AI writer until
  an opt-in model-assisted rewrite with a strict fact-allowlist is designed.
- **Analytics arrive without a benchmark or cohort comparison.** They tell a
  candidate their own pipeline numbers; they do not claim what "good" is.

## Sources

All accessed 16 December 2026.

1. Teal, *Pricing Plans* — https://www.tealhq.com/pricing
2. Jobscan, *ATS Resume Checker / platform* — https://www.jobscan.co/
3. Jobscan, *LinkedIn Profile Optimization* — https://www.jobscan.co/linkedin-optimization
4. Huntr, *Pricing Plans: Free and Pro* — https://huntr.co/pricing
5. Huntr, *The Q1 2026 Job Search Trends Report* — https://huntr.co/research/job-search-trends-q1-2026
6. Careerflow, *Frequently Asked Questions* — https://www.careerflow.ai/faq
7. Rezi, *Pricing* — https://rezi.ai/pricing
8. Simplify, *Your AI Agent for the Job Search* — https://simplify.jobs/
