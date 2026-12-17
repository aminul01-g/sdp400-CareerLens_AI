/**
 * Shared API types.
 *
 * These are hand-maintained mirrors of the Pydantic response models. They are not
 * generated, so when the API changes a type can drift — which is why the UI never
 * trusts a type it has not actually received: every screen renders explicit
 * loading, empty, and error states, and every mutation surfaces the server's own
 * field errors rather than a client-side guess.
 */

export type UserRole = "user" | "employer" | "admin" | "guest";

export interface Page<T> {
  total: number;
  page: number;
  page_size: number;
  items: T[];
}

export interface User {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at?: string | null;
}

export interface TokenResponse {
  user: User;
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface Profile {
  id: number;
  user_id: number;
  headline: string | null;
  career_goal: string | null;
  bio: string | null;
  location: string | null;
  education_level: string | null;
  years_experience: number | null;
  /** One of Entry / Junior / Mid / Senior / Lead / Principal, or null. */
  seniority: string | null;
  industry: string | null;
  preferred_role_family: string | null;
  links: Record<string, string>;
  /** The language the generated AI guidance is written in. */
  preferred_language: "en" | "bn";
  created_at?: string | null;
  updated_at?: string | null;
  skills_count: number;
  projects_count: number;
  education_count: number;
  certifications_count: number;
}

export type Proficiency = 1 | 2 | 3 | 4 | 5;

export interface Skill {
  id: number;
  name: string;
  slug: string;
  category: string;
  description: string | null;
  aliases: string[];
}

export interface UserSkill {
  skill_id: number;
  name: string;
  slug: string;
  category: string;
  proficiency: number;
  years_used: number | null;
  /** When the skill was last used. Null means "not stated", which is neutral. */
  last_used_at: string | null;
  source: "manual" | "cv_extracted";
  confirmed: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface WorkHistoryEntry {
  id: number;
  employer: string;
  title: string | null;
  start_date: string | null;
  end_date: string | null;
  /** "manual" or "cv_extracted". */
  source: string;
  /** False for a proposal the user has not accepted yet. */
  confirmed: boolean;
  raw_text: string | null;
}

export interface TaxonomySearchResponse {
  total: number;
  query: string | null;
  category: string | null;
  items: Skill[];
}

export interface ConfirmResult {
  added: number;
  updated: number;
  skipped: number;
  declined: number;
  accepted: number;
  rejected: number[];
  details: { skill_id: number; name: string; accepted: boolean }[];
}

export interface Project {
  id: number;
  user_id: number;
  title: string;
  description: string;
  tech_stack: string[];
  role: string | null;
  start_date: string | null;
  end_date: string | null;
  repo_url: string | null;
  is_public: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  unrecognised_tech: string[];
}

export interface EducationRecord {
  id: number;
  user_id: number;
  institution: string;
  degree: string;
  field_of_study: string | null;
  start_year: number | null;
  end_year: number | null;
  grade: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface Certification {
  id: number;
  user_id: number;
  name: string;
  issuer: string;
  issued_on: string | null;
  expires_on: string | null;
  credential_url: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface SkillWeight {
  skill_id: number;
  name: string;
  slug: string;
  category: string;
  weight: number;
}

export interface JobRole {
  id: number;
  title: string;
  slug: string;
  family: string;
  seniority: string | null;
  description: string;
  responsibilities: string[];
  is_active: boolean;
  created_at?: string | null;
  updated_at?: string | null;
  skills: SkillWeight[];
}

export interface JobRoleSummary {
  id: number;
  title: string;
  slug: string;
  family: string;
  seniority: string | null;
  description: string;
  is_active: boolean;
  required_skills_count: number;
}

export interface JobRoleAdminSummary extends JobRoleSummary {
  total_weight: number;
  updated_at?: string | null;
}

export interface FamilyCount {
  family: string;
  count: number;
}

export interface DetectedSkill {
  skill_id: number;
  canonical_name: string;
  slug: string;
  category: string;
  surface_form: string;
  occurrence_count: number;
  match_start: number | null;
  match_end: number | null;
  accepted: boolean;
  already_confirmed: boolean;
  /** The section of the CV the match was found in. */
  section: string | null;
  /** True when it was found in a section where the person declares their skills. */
  is_declared: boolean;
}

export interface Achievement {
  /** The sentence the claim was read from. */
  text: string;
  /** The quantity as it was written: "80%", "3x", "$2M", "400,000 rows". */
  metric: string;
  /** The numeric part of the quantity, when there is one. */
  value: number | null;
  /** What the quantity measures. */
  unit: "percent" | "multiple" | "currency" | "count" | "duration" | string;
  /** Whether the number went up, went down, or neither. */
  direction: "increase" | "decrease" | "neutral" | string;
  /**
   * Whether the sentence reads as the candidate's own work, the team's, or
   * does not say. A first-person pronoun, not a judgement.
   */
  attribution: "individual" | "team" | "unattributed" | string;
}

/** The narrative profile fields read out of a CV. Blank fields are autofilled on upload. */
export interface ProfileProposal {
  name: string | null;
  headline: string | null;
  bio: string | null;
  location: string | null;
  seniority: string | null;
  education_level: string | null;
  years_experience: number | null;
  links: Record<string, string>;
}

export interface EducationProposal {
  institution: string;
  degree: string;
  field_of_study: string | null;
  start_year: number | null;
  end_year: number | null;
  grade: string | null;
}

export interface CertificationProposal {
  name: string;
  issuer: string;
  issued_on: string | null;
  credential_url: string | null;
}

export interface ProjectProposal {
  title: string;
  description: string;
  tech_stack: string[];
  repo_url: string | null;
  start_date: string | null;
  end_date: string | null;
}

export interface AtsCheck {
  key: string;
  label: string;
  category: string;
  status: "pass" | "warn" | "fail" | string;
  detail: string;
}

export interface AtsCategory {
  name: string;
  score_pct: number;
}

/** Deterministic readability report over the extracted CV text. */
export interface AtsReport {
  score_pct: number;
  band: string;
  word_count: number;
  quantified_results: number;
  categories: AtsCategory[];
  checks: AtsCheck[];
}

export interface ResumeUpload {
  id: number;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  status: "uploaded" | "extracted" | "confirmed" | "failed";
  error_message: string | null;
  created_at?: string | null;
  text_length: number | null;
  detected_skills: DetectedSkill[];
  /** The quantified claims the document makes. */
  achievements: Achievement[];
  profile_proposal?: ProfileProposal | null;
  profile_autofilled?: string[];
  education_proposals?: EducationProposal[];
  certification_proposals?: CertificationProposal[];
  project_proposals?: ProjectProposal[];
  work_history?: WorkHistoryEntry[];
  ats_report?: AtsReport | null;
}

export interface UploadResponse {
  resume_upload_id: number;
  status: string;
  filename: string;
  size_bytes: number;
  text_length: number;
  page_count: number | null;
  detected_skills: DetectedSkill[];
  already_confirmed: string[];
  /** The jobs the experience section proposed. Proposals, not facts. */
  work_history: WorkHistoryEntry[];
  /** The quantified claims the document makes. Proposals, not facts. */
  achievements: Achievement[];
  /** Everything else the document stated — profile, education, certifications, projects. */
  profile_proposal: ProfileProposal | null;
  /** Profile fields filled automatically because they were blank. */
  profile_autofilled: string[];
  education_proposals: EducationProposal[];
  certification_proposals: CertificationProposal[];
  project_proposals: ProjectProposal[];
  ats_report?: AtsReport | null;
  message: string;
}

export interface CvApplyPayload {
  profile_mode?: "fill_empty" | "overwrite" | "skip";
  education_indexes?: number[] | null;
  certification_indexes?: number[] | null;
  project_indexes?: number[] | null;
  work_history_ids?: number[] | null;
  skills?: { skill_id: number; accepted: boolean; proficiency?: number }[];
}

export interface CvApplyResult {
  profile_fields_applied: string[];
  education_added: number;
  education_skipped: number;
  certifications_added: number;
  certifications_skipped: number;
  projects_added: number;
  projects_skipped: number;
  work_history_confirmed: number;
  work_history_skipped: number;
  skills_added: number;
  skills_updated: number;
  skills_skipped: number;
  skills_declined: number;
  skills_rejected: number[];
  total_applied: number;
}

export interface SkillContribution {
  skill_id: number;
  name: string;
  weight: number;
  proficiency: number | null;
  category: string | null;
  contribution: number;
}

export interface RoleRecommendation {
  rank: number;
  job_role_id: number;
  title: string;
  slug: string;
  family: string;
  seniority: string | null;
  compatibility_pct: number;
  skill_coverage: number;
  tfidf_similarity: number;
  matched_skills: SkillContribution[];
  missing_skills: SkillContribution[];
  coverage_contribution: number;
  tfidf_contribution: number;
  /** The coverage the user declared, before recency and depth were applied. */
  declared_coverage: number;
  /** That coverage after the recency and depth adjustments. */
  signal_coverage: number;
  /** The multiplier for the distance between the user's level and the role's. */
  level_fit: number;
  /** The community signal for this role, in [-1, 1]. 0 when there is no evidence. */
  role_prior: number;
  /** How many observations the prior is based on. */
  feedback_samples: number;
}

export interface AuditEntry {
  id: number;
  actor_id: number | null;
  actor_email: string | null;
  /** A stable identifier: "job_role.updated", "auth.login_failed". */
  action: string;
  entity_type: string;
  entity_id: string | null;
  /** Prose for a human. Do not filter on it. */
  summary: string;
  changes: Record<string, unknown>;
  client_ip: string | null;
  peer_ip: string | null;
  request_id: string | null;
  created_at: string;
}

export interface RecommendationResponse {
  run_id: number;
  engine_version: string;
  weights: { skill_coverage: number; tfidf_similarity: number };
  generated_at: string;
  total_candidates: number;
  results: RoleRecommendation[];
}

export interface RunSummary {
  id: number;
  created_at: string;
  engine_version: string;
  total_candidates: number;
  top_role_id: number | null;
  top_role_title: string | null;
  top_compatibility: number | null;
  coverage_weight: number;
  tfidf_weight: number;
}

export interface RunDetail {
  id: number;
  created_at: string;
  engine_version: string;
  weights: { skill_coverage: number; tfidf_similarity: number };
  total_candidates: number;
  duration_ms: number | null;
  profile_snapshot: Record<string, unknown>;
  results: RoleRecommendation[];
}

export type Tier = "critical" | "important" | "desirable";

export interface GapMatchedSkill {
  skill_id: number;
  name: string;
  category: string | null;
  weight: number;
  proficiency: number;
  contribution: number;
}

export interface GapMissingSkill {
  skill_id: number;
  name: string;
  category: string | null;
  weight: number;
  tier: Tier;
}

export interface SkillGapResponse {
  job_role: {
    job_role_id: number;
    title: string;
    family: string;
    seniority: string | null;
    required_skills_count: number;
  };
  coverage: number;
  coverage_pct: number;
  required_count: number;
  matched_count: number;
  missing_count: number;
  matched: GapMatchedSkill[];
  missing: GapMissingSkill[];
  tiers: { critical: number; important: number; desirable: number };
  learning_path_available: boolean;
}

export interface LearningPath {
  job_role_id: number;
  job_role_title: string;
  generated_by: string;
  steps: {
    order: number;
    skill_id: number;
    skill_name: string;
    weight: number;
    tier: Tier;
    guidance: string;
  }[];
}

export interface DashboardSummary {
  skills_count: number;
  projects_count: number;
  education_count: number;
  certifications_count: number;
  resume_uploads_count: number;
  total_recommendation_runs: number;
  latest_run_at: string | null;
  top_role_id: number | null;
  top_role_title: string | null;
  top_compatibility_pct: number | null;
  member_since: string | null;
}

export interface OnboardingStep {
  key: string;
  label: string;
  completed: boolean;
  href: string;
  hint: string;
}

export interface ProfileCompleteness {
  score: number;
  completed_fields: number;
  total_fields: number;
  steps: OnboardingStep[];
  next_action: OnboardingStep | null;
}

export interface AdminOverview {
  role_count: number;
  active_role_count: number;
  skill_count: number;
  alias_count: number;
  user_count: number;
  recommendation_run_count: number;
  latest_run_at: string | null;
  families: { family: string; count: number }[];
  top_skills: { skill_id: number; name: string; category: string; role_count: number }[];
  published_postings?: number;
  draft_postings?: number;
  pending_review_postings?: number;
  applications_total?: number;
  saves_total?: number;
  views_total?: number;
  open_reports?: number;
}

// ---------------------------------------------------------------------------
// Job postings (0015): real vacancies layered over the role knowledge base.
// ---------------------------------------------------------------------------

export type PostingStatus = "draft" | "pending_review" | "published" | "closed" | "archived";
export type EmploymentType = "full_time" | "part_time" | "contract" | "internship" | "freelance";
export type WorkplaceType = "on_site" | "hybrid" | "remote";
export type SalaryPeriod = "monthly" | "annual" | "hourly";
export type ApplicationMethod = "external" | "internal";
export type ApplicationStatus =
  | "applied"
  | "shortlisted"
  | "interview"
  | "offer"
  | "rejected"
  | "withdrawn";

export interface MatchInfo {
  score_pct: number;
  /** "recommendation_run" = the engine's stored compatibility for the
   *  linked role; "skill_coverage" = weighted confirmed-skill coverage. */
  source: "recommendation_run" | "skill_coverage" | string;
  matched_skills: string[];
  missing_skills: string[];
}

export interface JobPostingSummary {
  id: number;
  title: string;
  slug: string;
  company_name: string;
  company_logo_url: string | null;
  category: string;
  location: string;
  workplace_type: WorkplaceType;
  employment_type: EmploymentType;
  seniority: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_currency: string;
  salary_period: SalaryPeriod;
  application_deadline: string | null;
  status: PostingStatus;
  is_featured: boolean;
  is_expired: boolean;
  has_external_apply: boolean;
  job_role_id: number | null;
  job_role_title: string | null;
  published_at: string | null;
  created_at: string | null;
  match: MatchInfo | null;
  is_saved: boolean;
  has_applied: boolean;
}

export interface TrustCheck {
  key: string;
  label: string;
  status: "pass" | "warn" | "unknown";
  detail: string;
}

export interface PostingTrust {
  checks: TrustCheck[];
  passed: number;
  warnings: number;
  unknown: number;
  summary: string;
}

export type ReportReason = "scam" | "misleading" | "discriminatory" | "expired" | "other";
export type ReportStatus = "open" | "reviewing" | "resolved" | "dismissed";

export interface PostingReport {
  id: number;
  job_posting_id: number;
  posting_title: string;
  company_name: string;
  posting_slug: string;
  reporter_id: number | null;
  reporter_name: string;
  reporter_email: string;
  reason: ReportReason;
  details: string | null;
  status: ReportStatus;
  resolution_note: string | null;
  reviewed_by_id: number | null;
  reviewed_at: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface JobPosting extends JobPostingSummary {
  company_website: string | null;
  description: string;
  responsibilities: string[];
  requirements: string[];
  skills: string[];
  external_apply_url: string | null;
  updated_at: string | null;
  trust: PostingTrust | null;
}

export interface JobPostingAdminSummary extends JobPostingSummary {
  views_count: number;
  saves_count: number;
  applications_count: number;
  updated_at: string | null;
  employer_id: number | null;
  employer_email: string | null;
}

export interface JobApplication {
  id: number;
  job_posting_id: number;
  posting_title: string;
  company_name: string;
  posting_slug: string;
  applicant_name: string;
  applicant_email: string;
  method: ApplicationMethod;
  status: ApplicationStatus;
  cover_message: string | null;
  external_url: string | null;
  application_deadline: string | null;
  created_at: string | null;
  updated_at: string | null;
}

export interface ApplyResponse {
  application: JobApplication;
  external_url: string | null;
  method: ApplicationMethod;
}

export interface FacetCount {
  value: string;
  count: number;
}

export interface PostingFacets {
  categories: FacetCount[];
  locations: FacetCount[];
  employment_types: FacetCount[];
  workplace_types: FacetCount[];
  companies: FacetCount[];
}

export interface ProgressPoint {
  run_id: number;
  created_at: string;
  job_role_id: number;
  job_role_title: string;
  rank: number;
  compatibility_pct: number;
}

export interface ProgressResponse {
  job_role_id: number | null;
  points: ProgressPoint[];
  first_pct: number | null;
  latest_pct: number | null;
  delta_pct: number | null;
}

export type TrackerStage =
  | "bookmarked"
  | "applying"
  | "applied"
  | "interviewing"
  | "offer"
  | "accepted"
  | "rejected"
  | "withdrawn";

export interface TrackerEntry {
  id: number;
  job_posting_id: number | null;
  title: string;
  company_name: string;
  location: string | null;
  url: string | null;
  stage: TrackerStage;
  notes: string;
  contact_name: string | null;
  contact_email: string | null;
  follow_up_date: string | null;
  applied_at: string | null;
  has_tailored_resume: boolean;
  has_cover_letter: boolean;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface SavedSearch {
  id: number;
  name: string;
  q: string;
  category: string;
  location: string;
  employment_type: EmploymentType | null;
  workplace_type: WorkplaceType | null;
  seniority: string | null;
  job_role_id: number | null;
  job_role_title: string | null;
  min_salary: number | null;
  featured_only: boolean;
  email_alerts: boolean;
  last_notified_at: string | null;
  created_at?: string | null;
}

export interface SavedSearchWithMatches extends SavedSearch {
  matching_count: number;
  matches: JobPostingSummary[];
}

export interface ResumePack {
  filename: string;
  markdown: string;
  tracker_entry_id: number | null;
  matched_skills: string[];
  missing_skills: string[];
}

export interface CoverLetter {
  filename: string;
  markdown: string;
  tracker_entry_id: number | null;
}

export interface StageCount {
  stage: TrackerStage;
  count: number;
}

export interface RateMetric {
  key: string;
  label: string;
  numerator: number;
  denominator: number;
  rate_pct: number | null;
  definition: string;
}

export interface TrackerFollowUp {
  id: number;
  title: string;
  company_name: string;
  stage: TrackerStage;
  follow_up_date: string;
  days_overdue: number;
}

export interface TrackerStaleEntry {
  id: number;
  title: string;
  company_name: string;
  stage: TrackerStage;
  applied_at: string | null;
  updated_at: string | null;
  days_stale: number;
}

export interface TrackerAnalytics {
  total_entries: number;
  active_entries: number;
  stages: StageCount[];
  rates: RateMetric[];
  overdue_follow_ups: TrackerFollowUp[];
  stale_applications: TrackerStaleEntry[];
  stale_threshold_days: number;
}

export interface AdminUser {
  id: number;
  name: string;
  email: string;
  role: UserRole;
  is_active: boolean;
  created_at?: string | null;
  last_login_at?: string | null;
  skills_count: number;
  projects_count: number;
}

/**
 * A stored feedback entry, as `GET /api/admin/feedback` returns it.
 *
 * There is deliberately no `user_id` here: the backend's read model omits it
 * ("an admin listing has no need for it"), so an admin sees what was said but
 * not who said it. Do not add the field to the type without adding it to
 * `FeedbackRead` first.
 */
export interface AdminFeedback {
  id: number;
  category: string;
  message: string;
  rating: number | null;
  created_at: string;
}

/**
 * One hand-labelled profile's measured result.
 *
 * `expected_role`, `top1_role` and the entries of `top3_roles` / `ranked_roles`
 * are **role slugs**, not titles — the harness records what it compared, and the
 * slug is the stable identity. `expected_rank` is null when the expected role
 * fell outside the ranked list.
 */
export interface EvaluationOutcome {
  id: string;
  name: string;
  expected_role: string;
  expected_family: string;
  top1_role: string;
  top3_roles: string[];
  ranked_roles: string[];
  expected_rank: number | null;
  top1_compatibility: number;
  expected_compatibility: number;
  coverage: number;
  tfidf_similarity: number;
  rationale: string;
  note: string;
}

/** One row of the coverage/TF-IDF weight sweep. */
export interface EvaluationSweepPoint {
  coverage_weight: number;
  tfidf_weight: number;
  top1_accuracy: number;
  top3_hit_rate: number;
  mean_reciprocal_rank: number;
  mean_compatibility_of_expected: number;
}

/**
 * The committed evaluation report, exactly as `GET /api/admin/evaluation`
 * returns it.
 *
 * This mirrors the payload built in `app/ml/evaluation/harness.py`, which is the
 * artefact of record. Two earlier assumptions were wrong and are corrected here:
 *
 * - The target is **flat** (`target_top3_hit_rate` / `meets_target`), not nested
 *   under a `target` object.
 * - `per_family` is a **dict keyed by family name**, not an array, so a chart
 *   has to flatten it first.
 *
 * There is no `top5_hit_rate` and no `environment` block: the harness does not
 * compute either. Top-5 is deliberately not derived in the UI — this page's
 * contract is that it never recomputes a metric, so that it cannot disagree with
 * `docs/evaluation_report.md`.
 */
export interface EvaluationReport {
  schema_version: string;
  /** ISO date the harness ran, e.g. `2026-09-30`. */
  generated_at: string;
  target_top3_hit_rate: number;
  weights: { coverage: number; tfidf: number };
  metrics: {
    n_profiles: number;
    top1_accuracy: number;
    top3_hit_rate: number;
    mean_reciprocal_rank: number;
    mean_compatibility_of_expected: number;
    component_means: {
      compatibility: number;
      skill_coverage: number;
      tfidf_similarity: number;
    };
  };
  meets_target: boolean;
  per_family: Record<
    string,
    {
      n: number;
      top1_accuracy: number;
      top3_hit_rate: number;
      mean_reciprocal_rank: number;
    }
  >;
  sweep: EvaluationSweepPoint[];
  /** The weighting the harness recommends, with the metrics it produced. */
  recommendation: EvaluationSweepPoint;
  /** Compatibility a meaningless ranking would score, for scale. */
  noise_floor: number;
  outcomes: EvaluationOutcome[];
}

/* ------------------------------------------------------------------ *
 * The AI layer.
 *
 * These mirror the Pydantic models in `backend/app/schemas/ai.py`. Two
 * conventions carry over from the backend and are worth stating here:
 *
 * - `language` chooses the language of a *generated explanation*. It never
 *   changes a skill name, a role title or a calculated score, so none of
 *   those fields has a language-specific variant.
 * - Every generated answer says which provider produced it (`generated_by`)
 *   and, where a number is shown, what that number measures.
 * ------------------------------------------------------------------ */

export type AiLanguage = "en" | "bn";

export interface AiStatus {
  enabled: boolean;
  model: string;
  features: string[];
  languages: AiLanguage[];
  /** The preset key answering for this user, e.g. "groq". Empty when off. */
  provider_key?: string;
  /** "user" (saved default), "environment" (deployment GROQ_*), or "none". */
  source?: string;
}

/** A provider the user can connect, with the defaults the form starts from. */
export interface LlmProviderPreset {
  key: string;
  label: string;
  base_url: string;
  requires_api_key: boolean;
  default_model: string;
  suggested_models: string[];
}

/**
 * One saved provider connection. There is deliberately no key field here:
 * the API reports only whether a key is stored, so no client code path can
 * accidentally display, log or persist the credential.
 */
export interface LlmProviderConfig {
  id: number;
  provider_key: string;
  label: string;
  base_url: string;
  model: string;
  has_api_key: boolean;
  api_key_masked: string;
  is_default: boolean;
  last_test_status: string | null;
  last_test_message: string | null;
  last_tested_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface LlmProviderInput {
  provider_key: string;
  label?: string;
  base_url?: string | null;
  model: string;
  api_key?: string;
  is_default?: boolean;
}

export interface LlmProviderTestResult {
  ok: boolean;
  status: string;
  message: string;
  provider_key: string;
  model: string;
  latency_ms: number | null;
  models_available: number | null;
  model_listed: boolean | null;
}

export interface LlmModelListResult {
  ok: boolean;
  status: string;
  message: string;
  provider_key: string;
  models: string[];
}

export interface MentorTurn {
  role: "user" | "assistant";
  content: string;
}

export interface MentorAnswer {
  answer: string;
  generated_by: string;
  language: AiLanguage;
  /** The verified records the answer was grounded in, by name. */
  context_used: string[];
  /** What the answer could not do because the record does not contain it. */
  limitations: string[];
}

export interface LearningResource {
  id: string;
  title: string;
  url: string;
  kind: string;
  summary: string;
}

export interface RoadmapTask {
  task_key: string;
  week: number;
  position: number;
  title: string;
  objective: string;
  activities: string[];
  deliverable: string;
  completion_criteria: string[];
  estimated_hours: number;
  skill_slug: string;
  resources: LearningResource[];
  portfolio_hint: string;
  is_complete: boolean;
  notes: string;
  portfolio_url: string;
  completed_at: string | null;
}

export interface PortfolioProject {
  title: string;
  problem_statement: string;
  required_technologies: string[];
  milestones: string[];
  expected_outputs: string[];
  evaluation_criteria: string[];
  demonstrates_skills: string[];
}

export interface Roadmap {
  id: number;
  job_role_id: number | null;
  job_role_title: string;
  title: string;
  duration_weeks: number;
  language: AiLanguage;
  generated_by: string;
  created_at: string;
  target_role: string;
  starting_profile: string;
  strengths: string[];
  skill_gaps: string[];
  learning_objectives: string[];
  tasks: RoadmapTask[];
  portfolio_project: PortfolioProject | null;
  portfolio_presentation: string[];
  total_estimated_hours: number;
  notes: string;
  gap_skills: string[];
  completed_tasks: number;
  total_tasks: number;
  progress_pct: number;
}

export interface RoadmapSummary {
  id: number;
  job_role_id: number | null;
  job_role_title: string;
  title: string;
  duration_weeks: number;
  language: AiLanguage;
  created_at: string;
  completed_tasks: number;
  total_tasks: number;
  progress_pct: number;
}

/**
 * How a requirement from a job description stands against the profile.
 *
 * Three states, not two. `no_evidence` means the profile does not record the
 * skill either way — which is *not* the same as the person not having it.
 */
export type RequirementStatus = "met" | "gap" | "no_evidence";

export interface AnalyzedRequirement {
  skill: string;
  importance: "required" | "preferred";
  evidence: string;
  normalized_skill: string;
  normalized_slug: string;
  status: RequirementStatus;
  proficiency: number | null;
  note: string;
}

export interface JobAnalysis {
  role_title: string;
  summary: string;
  generated_by: string;
  language: AiLanguage;
  /**
   * The coverage the *application* computed over the skills extracted from
   * this description. Not the official score for a knowledge-base role —
   * that is `official_compatibility_pct` below, and it is only present when
   * the request named a role.
   */
  coverage: number;
  coverage_pct: number;
  official_compatibility_pct: number | null;
  matched_count: number;
  gap_count: number;
  no_evidence_count: number;
  requirements: AnalyzedRequirement[];
  tools_and_technologies: string[];
  experience_requirement: string;
  education_requirement: string;
  responsibilities: string[];
  deliverables: string[];
  checklist: string[];
  limitations: string[];
  unrecognised_skills: string[];
}

export interface CvAdvice {
  generated_by: string;
  language: AiLanguage;
  effective_summary: string[];
  emphasise: string[];
  clarity_suggestions: string[];
  wording_suggestions: string[];
  project_suggestions: string[];
  job_specific_recommendations: string[];
  professional_summary: string;
  bullet_points: string[];
  cover_letter: string;
  /** What the user must supply before a stronger draft is possible. */
  needs_information: string[];
  disclaimer: string;
}

export type InterviewCategory =
  | "technical"
  | "problem_solving"
  | "project"
  | "behavioral"
  | "scenario"
  | "follow_up";

export interface InterviewQuestion {
  question: string;
  category: InterviewCategory;
  focus: string;
  difficulty: "basic" | "intermediate" | "advanced";
  skill_slugs: string[];
}

export interface RubricDimension {
  key: string;
  label: string;
  description: string;
  score: number;
  max_score: number;
  note: string;
}

export interface InterviewFeedback {
  strengths: string[];
  missed_points: string[];
  technical_inaccuracies: string[];
  clarity_improvements: string[];
  example_answer: string;
  further_practice: string[];
  dimensions: RubricDimension[];
  /**
   * An informal practice score out of the rubric's maximum. It measures how
   * the answer performed against the five dimensions listed and nothing else.
   */
  practice_score: number;
  max_practice_score: number;
  score_note: string;
}

export interface InterviewExchange {
  position: number;
  question: InterviewQuestion;
  answer: string;
  feedback: InterviewFeedback | null;
}

export interface InterviewSession {
  id: number;
  job_role_id: number | null;
  job_label: string;
  language: AiLanguage;
  created_at: string;
  rubric: RubricDimension[];
  exchanges: InterviewExchange[];
}

export interface InterviewSessionSummary {
  id: number;
  job_role_id: number | null;
  job_label: string;
  language: AiLanguage;
  created_at: string;
  answered_count: number;
  question_count: number;
  average_practice_score: number | null;
}
