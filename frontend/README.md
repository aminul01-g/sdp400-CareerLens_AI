# CareerLens AI — Frontend

Next.js 16 App Router client for CareerLens AI. Forty-four `page.tsx` screens across
three route groups, all rendering, no mock data anywhere in the tree. Candidate
screens include a vacancy board with posting checks and reporting, a tracker with
pipeline analytics and a cover-letter studio; employers get a self-service portal
and administrators a moderation queue.

Five of them are the AI workspace — a career mentor, learning roadmaps, a job
analyser, a mock interview and a CV advisor. They live under their own
sub-navigation and are reached from one **AI Assistant** entry in the header,
because the header already carries ten links and swaps them for the admin
links on the wide layout.

## Requirements

Node.js 20.9 or newer (Next.js 16's floor). Developed against 26.

## Setup

```bash
npm install
cp .env.example .env.local
```

Edit `.env.local`:

```
NEXT_PUBLIC_API_URL=http://localhost:8000
```

> **`NEXT_PUBLIC_*` values are inlined at build time.** Setting one after a build
> has already happened requires a rebuild, not just a restart. This is the single
> most common reason a deployed frontend is still pointing at localhost.

The backend must be running and reachable. Check
`http://localhost:8000/health` reports `"database": "ok"` before starting here.

## Run

```bash
npm run dev        # http://localhost:3000
```

## Build and verify

```bash
npm run build      # production build
npx tsc --noEmit   # type check
npx eslint .       # lint
```

`npm run build` matters more than `npm run dev`: it exercises the server component
boundaries and the proxy, which a dev server tolerates and a build does not.

## Scripts

| Command | What |
|---|---|
| `npm run dev` | Development server with hot reload |
| `npm run build` | Production build |
| `npm run start` | Serve the production build |
| `npm run lint` | ESLint |

## Routes

The filesystem *is* the authorisation model. Three route groups, each with its own
layout, guard and data rules:

| Group | Access | Contents |
|---|---|---|
| `app/(public)/` | Anyone | Landing, about, features, job board, feedback, login, register, password reset and email verification |
| `app/(app)/` | Signed in | Dashboard, profile, skills, projects, education, certifications, CV, AI workspace, LLM settings, recommendations, skill gap, job tracker and analytics, employer portal (`/employer`, `/employer/new`, `/employer/postings/[id]`) |
| `app/(admin)/` | Admin role | Overview, users, job postings (including the pending-review queue), posting reports moderation, job roles and weights, taxonomy, feedback, audit log, evaluation |

Shared screens live at `src/components/`. The 25 shadcn/ui components in
`src/components/ui/` are preserved **byte-identically** from the original design
system — do not reformat them; they are not ours to churn.

`src/proxy.ts` (the Next.js 16 Proxy convention, which replaces the deprecated
`middleware.ts` file) guards the route tree. It can only check for the *presence*
of a token, because it runs server-side and only sees cookies. The server layouts
revalidate the session against the API, so **the layout check is the security
boundary** and the proxy is a fast rejection. A client that forges the cookie
still gets a 401 from the server-side check.

`next.config.ts` serves a Content Security Policy and baseline security headers
(`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`,
`Permissions-Policy`, and HSTS in production) on every route. The policy's
`connect-src` is built from `NEXT_PUBLIC_API_URL`, so rebuild after changing the
API origin. Because the public routes are statically rendered, `script-src` keeps
`'unsafe-inline'`; a nonce policy would require making every route dynamic.

## The session, and why it is in a cookie

The token is written to both `localStorage` and a cookie. The cookie exists
purely so the proxy can read it; without the mirror, the proxy guards would be
dead code that let an anonymous visitor into `/dashboard`, which is the defect
they exist to prevent.

## Data layer

```
src/lib/api/
  client.ts        fetch wrapper, ApiError, token handling
  types.ts         hand-mirrored Pydantic types
  <domain>.ts      one module per domain
src/lib/validation/  zod schemas for forms
src/hooks/           React Query hooks
```

**Types are mirrored by hand, not generated.** A generated client would let a
schema change reach the browser untyped and unnoticed. The cost is that the
mirrors can drift, so server 422 field errors are merged into the same zod
schemas — **the server stays the authority**, and a client that disagrees with it
is wrong.

**A mutation is a mutation, never a query.** Generating recommendations is a
`useMutation`, so simply opening `/recommendations` does not silently burn an
engine run. Getting this backwards is the most expensive client-side mistake
available here.

**Invalidation is per domain.** Creating a project invalidates the profile and the
dashboard, not the whole cache.

## Design system

Tailwind CSS v3 with the tokens in `app/globals.css` and `tailwind.config.ts`,
plus the preserved shadcn/ui component set. `content` globs already include
`./app/**`, so the App Router needs no Tailwind configuration change.

Mock data — `mockRecommendations`, `mockStats`, `mockQuizData`, the hardcoded
`12,847` / `94%` / `500+` figures, and the quiz — has all been removed.
`../scripts/verify_compliance.py` fails if any of it reappears.

## Things that will bite you

| Symptom | Cause |
|---|---|
| Every request 4xx in the browser | `NEXT_PUBLIC_API_URL` wrong, or set after the build. |
| `useSearchParams` build error | Needs a `<Suspense>` boundary. The skills search has one. |
| Proxy redirect loop | A cookie present but invalid; the server layout will 401. Check `/health`. |
| Changes not appearing | Editing a file the build does not watch. |
| A shadcn component fails to build | It needs an explicit `'use client'`; a previous build toolchain tree-shook it away. |

## Documentation

| Document | Where |
|---|---|
| Architecture and the reasoning behind it | [`../docs/architecture.md`](../docs/architecture.md) |
| API reference — generated from the live schema | [`../docs/api.md`](../docs/api.md) |
| User guide, including troubleshooting | [`../docs/user_manual.md`](../docs/user_manual.md) |
| Adding a screen | [`../docs/tutorials.md`](../docs/tutorials.md#8-add-a-frontend-screen) |
| Deployment | [`../docs/deployment.md`](../docs/deployment.md) |
| What the product cannot do | [`../docs/limitations.md`](../docs/limitations.md) |
| What a proficiency number means | [`../docs/proficiency-rubric.md`](../docs/proficiency-rubric.md) |
| What was checked for accessibility, and what was not | [`../docs/accessibility-audit.md`](../docs/accessibility-audit.md) |

## Deploying

Push to the repository and import into Vercel. Root directory `frontend`;
`vercel.json` supplies the build command and `next.config.ts` supplies the
security headers and Content Security Policy, so there is nothing else to
configure beyond the API URL below.

Set one environment variable, before the first build:

```
NEXT_PUBLIC_API_URL=https://<your-api-host>
```

Then set `ALLOWED_ORIGINS` on the API to the Vercel URL and redeploy the API. The
two must agree, and the order matters — an API with no allowed origins is safe, an
API allowing `*` is not. Full sequence in
[`../docs/deployment.md`](../docs/deployment.md#6-deploy-order).

## The AI workspace

| Route | What it does |
|---|---|
| `/mentor` | A conversation with an assistant grounded in your own record |
| `/roadmaps` | Generate a four- or six-week plan, and keep it |
| `/roadmaps/[id]` | The plan, its portfolio project, and your progress on it |
| `/job-analysis` | Paste a job description; see what you meet and what you do not |
| `/interview` | A mock interview, with the rubric behind every score |
| `/resume/advice` | Suggestions for presenting your uploaded CV more clearly |

The API decides whether the AI layer is available (`GET /api/ai/status`) and
the interface says so plainly when it is not. There is no fake assistant
message, no placeholder conversation and no simulated progress: on a
deployment with no provider, the screens explain that and link to the features
that still work.

**Language.** The generated explanations can be in English or Bangla. The
choice is stored on the profile and can be overridden per screen. It changes
the language of an answer and nothing else — a skill name, a role title and
every calculated score stay exactly as the engine produced them.

**The credential never reaches the browser.** The frontend asks the API
whether the provider is configured; it never sees a key.
