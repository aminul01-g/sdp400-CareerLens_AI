"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  recommendationsApi,
  type FeedbackAction,
} from "@/lib/api/recommendations";
import { ApiError } from "@/lib/api/config";
import type {
  ProgressResponse, RecommendationResponse, RunDetail, RunSummary,
} from "@/lib/api/types";

export const recommendationKeys = {
  all: ["recommendations"] as const,
  runs: ["recommendations", "runs"] as const,
  run: (id: number) => ["recommendations", "run", id] as const,
  feedback: (id: number) => ["recommendations", "feedback", id] as const,
  progress: (jobRoleId?: number | null) =>
    ["recommendations", "progress", jobRoleId ?? "top"] as const,
};

/** Stored-run trend. A read of history — it never triggers a generation. */
export function useProgress(jobRoleId?: number | null, enabled = true) {
  return useQuery({
    queryKey: recommendationKeys.progress(jobRoleId),
    queryFn: () => recommendationsApi.progress(jobRoleId),
    enabled,
  });
}

export function useRuns(page = 1) {
  return useQuery({
    queryKey: [...recommendationKeys.runs, page],
    queryFn: () => recommendationsApi.runs({ page, page_size: 20 }),
  });
}

/**
 * Generating recommendations is a mutation, never a query.
 *
 * A query would fire on mount, so simply opening the page would burn a full
 * engine run and append a row to the user's run history every time. The plan
 * requires this to be a deliberate, button-triggered action.
 */
export function useGenerateRecommendations() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { limit?: number; role_family?: string | null; min_score?: number | null }) =>
      recommendationsApi.generate(input),
    onSuccess: (data: RecommendationResponse) => {
      void client.setQueryData(recommendationKeys.run(data.run_id), data);
      void client.invalidateQueries({ queryKey: recommendationKeys.runs });
      // The trend reads stored runs too: without this it kept showing the
      // pre-generation series on the same page (found in live testing).
      void client.invalidateQueries({ queryKey: ["recommendations", "progress"] });
      void client.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });
}

/** Reads a *persisted* run. Never recomputes — stored history must not change. */
export function useRun(id: number | null) {
  return useQuery({
    queryKey: recommendationKeys.run(id ?? 0),
    queryFn: () => recommendationsApi.run(id as number),
    enabled: id != null,
  });
}

/** The caller's own feedback for a stored run, keyed by job role id. */
export function useRunFeedback(id: number | null) {
  return useQuery({
    queryKey: recommendationKeys.feedback(id ?? 0),
    queryFn: () => recommendationsApi.feedback(id as number),
    enabled: id != null,
  });
}

/**
 * Record what the user thought of a role.
 *
 * The mutation invalidates the run's feedback so the card reflects the new
 * state after a reload. It does **not** regenerate the recommendations: the
 * prior is applied at generation time, and a regeneration would cost a full
 * engine run and append a row to the history for what is, from the user's
 * point of view, a button press.
 */
export function useRecordFeedback(runId: number | null) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (input: { jobRoleId: number; action: FeedbackAction }) =>
      recommendationsApi.recordFeedback(runId as number, input.jobRoleId, input.action),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: recommendationKeys.feedback(runId ?? 0) });
    },
  });
}

export { ApiError };
export type { ProgressResponse, RunSummary, RunDetail, FeedbackAction };
