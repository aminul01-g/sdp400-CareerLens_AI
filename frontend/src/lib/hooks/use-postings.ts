"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  adminPostingsApi,
  adminReportsApi,
  employerApi,
  postingsApi,
  type JobPostingPayload,
  type PostingListQuery,
} from "@/lib/api/postings";
import { useAuth } from "@/components/providers/AuthProvider";

export const postingKeys = {
  all: ["postings"] as const,
  list: (query: PostingListQuery) => ["postings", "list", JSON.stringify(query)] as const,
  facets: ["postings", "facets"] as const,
  detail: (id: number) => ["postings", "detail", id] as const,
  similar: (id: number) => ["postings", "similar", id] as const,
  saved: ["postings", "saved"] as const,
  recent: ["postings", "recent"] as const,
  applications: ["postings", "applications"] as const,
  adminList: (query: Record<string, unknown>) => ["admin", "postings", JSON.stringify(query)] as const,
  adminApplications: (id: number) => ["admin", "postings", id, "applications"] as const,
  employerList: (query: Record<string, unknown>) => ["employer", "postings", "list", JSON.stringify(query)] as const,
  employerDetail: (id: number) => ["employer", "postings", "detail", id] as const,
  employerApplications: (id: number) => ["employer", "postings", id, "applications"] as const,
  adminReports: (query: Record<string, unknown>) => ["admin", "reports", JSON.stringify(query)] as const,
};

/** Public board. Personalises (match/saved/applied) when signed in. */
export function usePostings(query: PostingListQuery = {}) {
  const { isAuthenticated } = useAuth();
  return useQuery({
    queryKey: [...postingKeys.list(query), isAuthenticated ? "auth" : "anon"],
    queryFn: () => postingsApi.list(query),
    staleTime: 60_000,
  });
}

export function usePostingFacets() {
  return useQuery({
    queryKey: postingKeys.facets,
    queryFn: () => postingsApi.facets(),
    staleTime: 5 * 60_000,
  });
}

export function useJobPosting(id: number | null) {
  const { isAuthenticated, isLoading } = useAuth();
  return useQuery({
    queryKey: [...postingKeys.detail(id ?? 0), isAuthenticated ? "auth" : "anon"],
    queryFn: () => postingsApi.get(id as number),
    enabled: id != null && !isLoading,
  });
}

export function useSimilarPostings(id: number | null) {
  return useQuery({
    queryKey: postingKeys.similar(id ?? 0),
    queryFn: () => postingsApi.similar(id as number),
    enabled: id != null,
    staleTime: 60_000,
  });
}

export function useSavedPostings(enabled = true) {
  return useQuery({
    queryKey: postingKeys.saved,
    queryFn: () => postingsApi.saved({ page_size: 50 }),
    enabled,
  });
}

export function useRecentPostings(enabled = true) {
  return useQuery({
    queryKey: postingKeys.recent,
    queryFn: () => postingsApi.recent(),
    enabled,
  });
}

export function useMyApplications(enabled = true) {
  return useQuery({
    queryKey: postingKeys.applications,
    queryFn: () => postingsApi.applications({ page_size: 50 }),
    enabled,
  });
}

function invalidatePostings(client: ReturnType<typeof useQueryClient>) {
  void client.invalidateQueries({ queryKey: ["postings"] });
  void client.invalidateQueries({ queryKey: ["admin", "postings"] });
}

export function useRecordPostingView() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => postingsApi.recordView(id),
    onSuccess: () => void client.invalidateQueries({ queryKey: postingKeys.recent }),
  });
}

export function useToggleSavePosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => postingsApi.toggleSave(id),
    onSuccess: () => invalidatePostings(client),
  });
}

export function useApplyToPosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, cover_message, method }: { id: number; cover_message?: string | null; method?: string }) =>
      postingsApi.apply(id, { cover_message: cover_message ?? null, method }),
    onSuccess: () => invalidatePostings(client),
  });
}

export function useTrackPosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => postingsApi.track(id),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["tracker"] }),
  });
}

export function useGenerateResumePack() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => postingsApi.resumePack(id),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["tracker"] });
      invalidatePostings(client);
    },
  });
}

export function useGeneratePostingCoverLetter() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => postingsApi.coverLetter(id),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["tracker"] });
      invalidatePostings(client);
    },
  });
}

export function useReportPosting() {
  return useMutation({
    mutationFn: ({
      id,
      reason,
      details,
    }: {
      id: number;
      reason: import("@/lib/api/types").ReportReason;
      details?: string | null;
    }) => postingsApi.report(id, { reason, details: details ?? null }),
  });
}

export function useWithdrawApplication() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (applicationId: number) => postingsApi.withdraw(applicationId),
    onSuccess: () => invalidatePostings(client),
  });
}

// ------------------------------------------------------------------ admin

export function useAdminPostings(query: {
  q?: string;
  status?: import("@/lib/api/types").PostingStatus;
  category?: string;
  company?: string;
  featured_only?: boolean;
} = {}) {
  return useQuery({
    queryKey: postingKeys.adminList(query),
    queryFn: () => adminPostingsApi.list({ ...query, page_size: 50 }),
  });
}

export function useAdminPosting(id: number | null) {
  return useQuery({
    queryKey: ["admin", "postings", "detail", id ?? 0],
    queryFn: () => adminPostingsApi.get(id as number),
    enabled: id != null,
  });
}

export function useAdminPostingApplications(id: number | null) {
  return useQuery({
    queryKey: postingKeys.adminApplications(id ?? 0),
    queryFn: () => adminPostingsApi.applications(id as number, { page_size: 100 }),
    enabled: id != null,
  });
}

export function useCreatePosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: import("@/lib/api/postings").JobPostingPayload) => adminPostingsApi.create(body),
    onSuccess: () => invalidatePostings(client),
  });
}

export function useUpdatePosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<import("@/lib/api/postings").JobPostingPayload> }) =>
      adminPostingsApi.update(id, body),
    onSuccess: () => invalidatePostings(client),
  });
}

export function usePostingTransition() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, action }: { id: number; action: "publish" | "unpublish" | "close" | "archive" }) =>
      adminPostingsApi[action](id),
    onSuccess: () => invalidatePostings(client),
  });
}

export function useDeletePosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => adminPostingsApi.remove(id),
    onSuccess: () => invalidatePostings(client),
  });
}

export function useSetApplicationStatus() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ applicationId, status }: { applicationId: number; status: string }) =>
      adminPostingsApi.setApplicationStatus(applicationId, status),
    onSuccess: () => invalidatePostings(client),
  });
}


// ---------------------------------------------------------------- employer

function invalidateEmployer(client: ReturnType<typeof useQueryClient>) {
  void client.invalidateQueries({ queryKey: ["employer"] });
}

export function useEmployerPostings(query: {
  status?: import("@/lib/api/types").PostingStatus;
} = {}) {
  return useQuery({
    queryKey: postingKeys.employerList(query),
    queryFn: () => employerApi.list({ ...query, page_size: 50 }),
  });
}

export function useEmployerPosting(id: number | null) {
  return useQuery({
    queryKey: postingKeys.employerDetail(id ?? 0),
    queryFn: () => employerApi.get(id as number),
    enabled: id != null,
  });
}

export function useEmployerPostingApplications(id: number | null) {
  return useQuery({
    queryKey: postingKeys.employerApplications(id ?? 0),
    queryFn: () => employerApi.applications(id as number, { page_size: 100 }),
    enabled: id != null,
  });
}

export function useCreateEmployerPosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: JobPostingPayload) => employerApi.create(body),
    onSuccess: () => invalidateEmployer(client),
  });
}

export function useUpdateEmployerPosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<JobPostingPayload> }) =>
      employerApi.update(id, body),
    onSuccess: () => invalidateEmployer(client),
  });
}

export function useCloseEmployerPosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => employerApi.close(id),
    onSuccess: () => invalidateEmployer(client),
  });
}

export function useDeleteEmployerPosting() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => employerApi.remove(id),
    onSuccess: () => invalidateEmployer(client),
  });
}

export function useSetEmployerApplicationStatus() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ applicationId, status }: { applicationId: number; status: string }) =>
      employerApi.setApplicationStatus(applicationId, status),
    onSuccess: () => invalidateEmployer(client),
  });
}

// ------------------------------------------------------------ admin reports

export function useAdminReports(query: {
  status?: import("@/lib/api/types").ReportStatus;
  posting_id?: number;
} = {}) {
  return useQuery({
    queryKey: postingKeys.adminReports(query),
    queryFn: () => adminReportsApi.list({ ...query, page_size: 100 }),
  });
}

export function useUpdatePostingReport() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      reportId,
      status,
      resolution_note,
    }: {
      reportId: number;
      status: import("@/lib/api/types").ReportStatus;
      resolution_note?: string | null;
    }) => adminReportsApi.update(reportId, { status, resolution_note: resolution_note ?? null }),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["admin"] });
    },
  });
}
