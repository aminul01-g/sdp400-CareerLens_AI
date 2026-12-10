"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  trackerApi,
  type SavedSearchPayload,
  type TrackerEntryPayload,
} from "@/lib/api/tracker";
import type { TrackerEntry, TrackerStage } from "@/lib/api/types";

export const trackerKeys = {
  all: ["tracker"] as const,
  entries: (stage?: TrackerStage) => ["tracker", "entries", stage ?? "all"] as const,
  alerts: ["tracker", "alerts"] as const,
};

function invalidateTracker(client: ReturnType<typeof useQueryClient>) {
  void client.invalidateQueries({ queryKey: trackerKeys.all });
}

export function useTrackerEntries(stage?: TrackerStage, enabled = true) {
  return useQuery({
    queryKey: trackerKeys.entries(stage),
    queryFn: () => trackerApi.list(stage),
    enabled,
  });
}

export function useCreateTrackerEntry() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: TrackerEntryPayload) => trackerApi.create(body),
    onSuccess: () => invalidateTracker(client),
  });
}

export function useUpdateTrackerEntry() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({
      id,
      body,
    }: {
      id: number;
      body: Partial<TrackerEntryPayload>;
    }) => trackerApi.update(id, body),
    onSuccess: () => invalidateTracker(client),
  });
}

export function useDeleteTrackerEntry() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => trackerApi.remove(id),
    onSuccess: () => invalidateTracker(client),
  });
}

export function useSavedSearches(enabled = true) {
  return useQuery({
    queryKey: trackerKeys.alerts,
    queryFn: () => trackerApi.alerts(),
    enabled,
  });
}

export function useCreateSavedSearch() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: SavedSearchPayload) => trackerApi.createAlert(body),
    onSuccess: () => invalidateTracker(client),
  });
}

export function useDeleteSavedSearch() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => trackerApi.removeAlert(id),
    onSuccess: () => invalidateTracker(client),
  });
}

export type { TrackerEntry };
