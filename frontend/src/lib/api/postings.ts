import { apiFetch, downloadFile, saveBlob } from "./client";
import type {
  ApplyResponse,
  CoverLetter,
  JobApplication,
  JobPosting,
  JobPostingAdminSummary,
  JobPostingSummary,
  Page,
  PostingFacets,
  PostingReport,
  PostingStatus,
  ReportReason,
  ReportStatus,
  ResumePack,
  TrackerEntry,
} from "./types";

export interface PostingListQuery {
  q?: string;
  category?: string;
  location?: string;
  company?: string;
  employment_type?: string;
  workplace_type?: string;
  seniority?: string;
  job_role_id?: number;
  min_salary?: number;
  featured_only?: boolean;
  posted_within_days?: number;
  sort?: "newest" | "deadline" | "salary_high" | "match";
  page?: number;
  page_size?: number;
}

export interface JobPostingPayload {
  title: string;
  company_name: string;
  company_logo_url?: string | null;
  company_website?: string | null;
  job_role_id?: number | null;
  category?: string;
  location: string;
  workplace_type: string;
  employment_type: string;
  seniority?: string | null;
  description: string;
  responsibilities?: string[];
  requirements?: string[];
  skills?: string[];
  salary_min?: number | null;
  salary_max?: number | null;
  salary_currency?: string;
  salary_period?: string;
  external_apply_url?: string | null;
  application_deadline?: string | null;
  is_featured?: boolean;
}

export const postingsApi = {
  // Public board — works signed out; personalised when a token is present.
  list: (query?: PostingListQuery) =>
    apiFetch.get<Page<JobPostingSummary>>("/postings", query as Record<string, string | number | boolean | undefined>),
  facets: () => apiFetch.get<PostingFacets>("/postings/facets"),
  get: (id: number) => apiFetch.get<JobPosting>(`/postings/${id}`),
  similar: (id: number) => apiFetch.get<JobPostingSummary[]>(`/postings/${id}/similar`),

  // Signed-in member actions.
  recordView: (id: number) => apiFetch.post<void>(`/postings/${id}/view`),
  toggleSave: (id: number) =>
    apiFetch.post<{ job_posting_id: number; is_saved: boolean }>(`/postings/${id}/save`),
  saved: (query?: { page?: number; page_size?: number }) =>
    apiFetch.get<Page<JobPostingSummary>>("/postings/saved", query),
  recent: () => apiFetch.get<JobPostingSummary[]>("/postings/recent"),
  apply: (id: number, body: { method?: string; cover_message?: string | null }) =>
    apiFetch.post<ApplyResponse>(`/postings/${id}/apply`, body),
  applications: (query?: { page?: number; page_size?: number }) =>
    apiFetch.get<Page<JobApplication>>("/postings/applications", query),
  withdraw: (applicationId: number) =>
    apiFetch.post<JobApplication>(`/postings/applications/${applicationId}/withdraw`),
  /** Snapshot this posting into the caller's personal tracker. */
  track: (id: number) => apiFetch.post<TrackerEntry>(`/postings/${id}/track`),
  /** Generate (and store) the tailored resume pack for this posting. */
  resumePack: (id: number) => apiFetch.post<ResumePack>(`/postings/${id}/resume-pack`),
  /** Generate and store a truth-bounded cover letter on the tracker entry. */
  coverLetter: (id: number) =>
    apiFetch.post<CoverLetter>(`/postings/${id}/cover-letter`),
  downloadResumePack: async (id: number, format: "md" | "docx"): Promise<Blob> => {
    const result = await downloadFile(`/postings/${id}/resume-pack/download`, { format });
    return result.blob;
  },
  downloadCoverLetter: async (id: number, format: "md" | "docx"): Promise<void> => {
    const result = await downloadFile(`/postings/${id}/cover-letter/download`, { format });
    saveBlob(result.blob, result.filename ?? `cover-letter.${format}`);
  },
  report: (id: number, body: { reason: ReportReason; details?: string | null }) =>
    apiFetch.post<PostingReport>(`/postings/${id}/report`, body),
};

export const employerApi = {
  list: (query?: {
    status?: PostingStatus;
    page?: number;
    page_size?: number;
  }) => apiFetch.get<Page<JobPostingAdminSummary>>("/employer/postings", query),
  get: (id: number) => apiFetch.get<JobPosting>(`/employer/postings/${id}`),
  create: (body: JobPostingPayload) => apiFetch.post<JobPosting>("/employer/postings", body),
  update: (id: number, body: Partial<JobPostingPayload>) =>
    apiFetch.patch<JobPosting>(`/employer/postings/${id}`, body),
  close: (id: number) => apiFetch.post<JobPosting>(`/employer/postings/${id}/close`),
  remove: (id: number) => apiFetch.delete<void>(`/employer/postings/${id}`),
  applications: (id: number, query?: { page?: number; page_size?: number }) =>
    apiFetch.get<Page<JobApplication>>(`/employer/postings/${id}/applications`, query),
  setApplicationStatus: (applicationId: number, status: string) =>
    apiFetch.patch<JobApplication>(`/employer/applications/${applicationId}`, { status }),
};

export const adminPostingsApi = {
  list: (query?: {
    q?: string;
    status?: PostingStatus;
    category?: string;
    company?: string;
    featured_only?: boolean;
    page?: number;
    page_size?: number;
  }) => apiFetch.get<Page<JobPostingAdminSummary>>("/admin/postings", query),
  get: (id: number) => apiFetch.get<JobPosting>(`/admin/postings/${id}`),
  create: (body: JobPostingPayload) => apiFetch.post<JobPosting>("/admin/postings", body),
  update: (id: number, body: Partial<JobPostingPayload>) =>
    apiFetch.patch<JobPosting>(`/admin/postings/${id}`, body),
  publish: (id: number) => apiFetch.post<JobPosting>(`/admin/postings/${id}/publish`),
  unpublish: (id: number) => apiFetch.post<JobPosting>(`/admin/postings/${id}/unpublish`),
  close: (id: number) => apiFetch.post<JobPosting>(`/admin/postings/${id}/close`),
  archive: (id: number) => apiFetch.post<JobPosting>(`/admin/postings/${id}/archive`),
  remove: (id: number) => apiFetch.delete<void>(`/admin/postings/${id}`),
  applications: (id: number, query?: { page?: number; page_size?: number }) =>
    apiFetch.get<Page<JobApplication>>(`/admin/postings/${id}/applications`, query),
  setApplicationStatus: (applicationId: number, status: string) =>
    apiFetch.patch<JobApplication>(`/admin/postings/applications/${applicationId}`, { status }),
};

export const adminReportsApi = {
  list: (query?: {
    status?: ReportStatus;
    posting_id?: number;
    page?: number;
    page_size?: number;
  }) => apiFetch.get<Page<PostingReport>>("/admin/posting-reports", query),
  update: (
    reportId: number,
    body: { status: ReportStatus; resolution_note?: string | null },
  ) => apiFetch.patch<PostingReport>(`/admin/posting-reports/${reportId}`, body),
};
