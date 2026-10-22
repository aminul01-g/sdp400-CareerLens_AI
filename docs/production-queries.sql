-- Production database — inspection queries
--
-- The database is not reachable from a laptop. Render's internal Postgres URL
-- only resolves on Render's private network, and the instance's IP allow-list
-- holds one entry: the API service's own egress address. So there is no
-- psql that can connect from outside Render.
--
-- The way in is the dashboard's Shell tab, which opens psql *inside* the
-- Postgres container:
--
--   https://dashboard.render.com/d/dpg-dbbqdbrrjlhs73es8ulg-a  ->  Shell
--
-- From there this file can be pasted whole, or a single query copied out of
-- it. Every statement here is a SELECT. Nothing in this file writes.
--
-- If the session opens on the wrong database:
--
--   \c careerlens_db_ij5x
--
-- A note on the Shell's privileges: it is a superuser session on a live
-- production database. It is the right tool for looking and the wrong tool
-- for touching. In particular, do not run `select *` from the "user" table:
-- the password hashes land in the terminal scrollback and in Render's log.
-- The queries below name their columns instead.


-- ---------------------------------------------------------------------------
-- 1. What is in here
-- ---------------------------------------------------------------------------
-- Row counts for every table, taken from PostgreSQL's own statistics rather
-- than from a COUNT(*), so this is instant on a database of any size. The
-- numbers are approximate: the statistics are only as fresh as the last
-- write. Run query 2 for exact counts on anything that matters.

\echo '--- row counts per table (approximate) ---'
select relname as table, n_live_tup as rows
from pg_stat_user_tables
where schemaname = 'public'
order by n_live_tup desc, relname;


-- ---------------------------------------------------------------------------
-- 2. Accounts
-- ---------------------------------------------------------------------------
-- Every account, newest first. The administrator is the row with
-- role = 'admin'; there is one, and its address is whatever ADMIN_EMAIL was
-- set to on the deployment.

\echo '--- every account ---'
select id, email, role, is_active, is_verified, created_at, last_login_at
from "user"
order by created_at desc;


-- ---------------------------------------------------------------------------
-- 3. Profiles, and how much each user has filled in
-- ---------------------------------------------------------------------------
-- The counts of skills and resumes are per-user activity totals. A user
-- with skills but no resume got their skills by hand.

\echo '--- profiles and per-user data volume ---'
select u.email,
       p.headline,
       p.years_experience,
       p.location,
       (select count(*) from user_skill us where us.user_id = u.id) as skills,
       (select count(*) from resume_upload ru where ru.user_id = u.id) as resumes
from "user" u
left join profile p on p.user_id = u.id
order by u.created_at desc;


-- ---------------------------------------------------------------------------
-- 4. What the recommender actually recommended
-- ---------------------------------------------------------------------------
-- The most-recommended roles across all runs, with the mean compatibility
-- score. A role that is recommended often but scores poorly is a role the
-- engine is offering to people it should not.

\echo '--- most-recommended job roles ---'
select jr.title,
       count(*) as times_recommended,
       round(avg(rr.compatibility_score)::numeric, 3) as avg_score
from recommendation_result rr
join job_role jr on jr.id = rr.job_role_id
group by jr.title
order by times_recommended desc, avg_score desc
limit 15;


-- ---------------------------------------------------------------------------
-- 5. Skill gaps
-- ---------------------------------------------------------------------------
-- The engine stores the missing and matched skills of every recommendation as
-- JSONB arrays of skill ids, so the length of the array is the size of the
-- gap. These are the two queries that answer "what is this user actually
-- short of" and "which skills are short across the whole user base" — the
-- two things the product is built on.

\echo '--- skill gaps per user, per role ---'
select u.email,
       jr.title,
       jsonb_array_length(rr.missing_skill_ids) as missing_skills,
       jsonb_array_length(rr.matched_skill_ids) as matched_skills
from recommendation_result rr
join recommendation_run r on r.id = rr.run_id
join "user" u on u.id = r.user_id
join job_role jr on jr.id = rr.job_role_id
where jsonb_array_length(rr.missing_skill_ids) > 0
order by missing_skills desc, jr.title;

\echo '--- the skills that are missing most often, across everyone ---'
select s.name, count(*) as times_missing
from recommendation_result rr
left join skill s
       on s.id in (select jsonb_array_elements_text(rr.missing_skill_ids)::int)
group by s.name
order by times_missing desc
limit 15;


-- ---------------------------------------------------------------------------
-- 6. The audit trail
-- ---------------------------------------------------------------------------
-- Every security-relevant event, with the actor and the client address. This
-- is the table to read when asking "who did what".

\echo '--- audit trail ---'
select created_at, action, actor_email, summary
from audit_log
order by created_at desc
limit 25;


-- ---------------------------------------------------------------------------
-- 7. The engine's own runs
-- ---------------------------------------------------------------------------
-- Each recommendation run and the weights it ran with. The weights are
-- written into the row, so a run can be reproduced exactly: the same
-- profile, the same weights, the same engine version, the same result.

\echo '--- recommendation runs ---'
select created_at,
       engine_version,
       candidate_count,
       duration_ms,
       round((coverage_weight)::numeric, 2) as coverage_weight,
       round((tfidf_weight)::numeric, 2) as tfidf_weight
from recommendation_run
order by created_at desc
limit 15;


-- ---------------------------------------------------------------------------
-- 8. Resumes
-- ---------------------------------------------------------------------------
-- Processing status of every uploaded CV. A resume stuck in a failed state
-- means the extraction failed, and the error message says why.

\echo '--- resume processing status ---'
select status,
       count(*) as uploads,
       round(avg(size_bytes) / 1024.0, 1) as avg_kb
from resume_upload
group by status
order by uploads desc;


-- ---------------------------------------------------------------------------
-- 9. Roadmaps and interviews
-- ---------------------------------------------------------------------------
-- The generated learning roadmaps, and the mock interview sessions with the
-- number of question-and-answer exchanges in each.

\echo '--- learning roadmaps ---'
select u.email,
       lr.title,
       lr.duration_weeks,
       lr.generated_by,
       lr.created_at
from learning_roadmap lr
join "user" u on u.id = lr.user_id
order by lr.created_at desc;

\echo '--- interview sessions ---'
select u.email,
       s.job_label,
       s.language,
       count(e.id) as exchanges
from interview_session s
join "user" u on u.id = s.user_id
left join interview_exchange e on e.session_id = s.id
group by u.email, s.job_label, s.language
order by exchanges desc;


-- ---------------------------------------------------------------------------
-- 10. Community feedback
-- ---------------------------------------------------------------------------

\echo '--- community feedback ---'
select created_at, category, rating, left(message, 80) as message
from feedback
order by created_at desc;


-- ---------------------------------------------------------------------------
-- 11. Taking a copy of the data out
-- ---------------------------------------------------------------------------
-- The free-tier instance is deleted on its expiry date, taking the data with
-- it. A copy is worth taking before then.
--
-- \copy writes to the client, so the file lands on the machine running
-- psql — inside the container, for a Shell session. Get it out with the
-- dashboard's file download, or by piping through the shell.

\echo '--- administrators ---'
select id, email, name, role, is_active, is_verified, created_at, last_login_at
from "user"
where role = 'admin'
order by created_at;

-- \copy (select email, name, role, is_active, created_at from "user" order by created_at) to '/tmp/users.csv' with csv header
-- \copy (select * from profile) to '/tmp/profile.csv' with csv header
-- \copy (select * from audit_log order by created_at desc) to '/tmp/audit_log.csv' with csv header
