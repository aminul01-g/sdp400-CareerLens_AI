import { apiFetch } from "./client";
import type {
  SavedSearch,
  SavedSearchWithMatches,
  TrackerEntry,
  TrackerStage,
} from "./types";

export interface TrackerEntryPayload {
  job_posting_id?: number | null;
  title?: string | null;
  company_name?: string | null;
  location?: string | null;
  url?: string | null;
  stage?: TrackerStage;
  notes?: string;
  contact_name?: string | null;
  contact_email?: string | null;
  follow_up_date?: string | null;
  applied_at?: string | null;
}

export interface SavedSearchPayload {
  name: string;
  q?: string;
  category?: string;
  location?: string;
  employment_type?: string | null;
  workplace_type?: string | null;
  seniority?: string | null;
  job_role_id?: number | null;
  min_salary?: number | null;
  featured_only?: boolean;
  email_alerts?: boolean;
}

export const trackerApi = {
  list: (stage?: TrackerStage) =>
    apiFetch.get<TrackerEntry[]>("/tracker", stage ? { stage } : undefined),
  create: (body: TrackerEntryPayload) =>
    apiFetch.post<TrackerEntry>("/tracker", body),
  get: (id: number) => apiFetch.get<TrackerEntry>(`/tracker/${id}`),
  update: (id: number, body: Partial<TrackerEntryPayload>) =>
    apiFetch.patch<TrackerEntry>(`/tracker/${id}`, body),
  remove: (id: number) => apiFetch.delete<void>(`/tracker/${id}`),

  alerts: () => apiFetch.get<SavedSearchWithMatches[]>("/tracker/alerts"),
  createAlert: (body: SavedSearchPayload) =>
    apiFetch.post<SavedSearch>("/tracker/alerts", body),
  removeAlert: (id: number) => apiFetch.delete<void>(`/tracker/alerts/${id}`),
};
