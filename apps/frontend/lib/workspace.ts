import { z } from "zod";
import { apiHeaders, apiOrigin } from "./account";
import {
  candidatePreferences,
  profileView,
  recommendationPage,
  savedJobs,
  trackedApplications,
  type ApplicationStatus,
} from "./contracts";
import { privatePreviewEnabled } from "./private-preview";

function workspaceMode() {
  return privatePreviewEnabled() ? "private-preview" : "local";
}

export function workspaceEnabled() {
  return (
    process.env.CAREERRADAR_WORKSPACE_MODE === workspaceMode() &&
    Boolean(apiOrigin())
  );
}

export function matchingPreviewEnabled() {
  return (
    workspaceEnabled() &&
    process.env.CAREERRADAR_MATCHING_PREVIEW_MODE === workspaceMode()
  );
}

export function recommendationsEnabled() {
  return (
    matchingPreviewEnabled() &&
    process.env.CAREERRADAR_RECOMMENDATIONS_MODE === workspaceMode()
  );
}

export async function workspaceRequest(
  path: string,
  init: RequestInit = {},
  timeout = 4000,
) {
  const origin = apiOrigin();
  if (!origin || !workspaceEnabled()) throw new Error("Workspace unavailable");
  const requestHeaders = new Headers(init.headers);
  new Headers(await apiHeaders(origin)).forEach((value, key) =>
    requestHeaders.set(key, value),
  );
  return fetch(`${origin}/api/v1/workspace/${path}`, {
    ...init,
    headers: requestHeaders,
    cache: "no-store",
    redirect: "error",
    signal: init.signal
      ? AbortSignal.any([init.signal, AbortSignal.timeout(timeout)])
      : AbortSignal.timeout(timeout),
  });
}

async function load<T>(path: string, schema: z.ZodType<T>) {
  const response = await workspaceRequest(path);
  if (!response.ok) throw new Error("Workspace unavailable");
  return schema.parse(await response.json());
}

export function loadSaved(
  offset = 0,
  postingIds?: string[],
  pipeline?: { term: string },
) {
  const query = new URLSearchParams({ offset: String(offset) });
  postingIds?.forEach((id) => query.append("posting_id", id));
  if (pipeline) {
    query.set("q", pipeline.term);
    query.set("exclude_tracked", "true");
  }
  return load(`saved?${query}`, savedJobs);
}

export function loadApplications(
  offset: number,
  status?: ApplicationStatus | "closed",
  term?: string,
  posting?: string,
) {
  const query = new URLSearchParams({ offset: String(offset) });
  if (status) query.set("status", status);
  if (term) query.set("q", term);
  if (posting) query.set("posting_id", posting);
  return load(`applications?${query}`, trackedApplications);
}

export function loadCareerProfile() {
  return load("profile", profileView);
}

export function loadPreferences() {
  return load("preferences", candidatePreferences);
}

export function readOffset(value: unknown) {
  return typeof value === "string" && /^\d{1,7}$/.test(value)
    ? Math.min(Number(value), 1_000_000)
    : 0;
}

export async function loadRecommendations(
  sort: "best" | "newest",
  cursor?: string,
) {
  const query = new URLSearchParams({ sort });
  if (cursor) query.set("cursor", cursor);
  const response = await workspaceRequest(`recommendations?${query}`);
  if (response.status === 409) return { state: "changed" } as const;
  if (response.status === 401) return { state: "expired" } as const;
  if (!response.ok) throw new Error("Recommendations unavailable");
  return recommendationPage.parse(await response.json());
}
