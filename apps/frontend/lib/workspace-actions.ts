"use server";

import { refresh } from "next/cache";
import { headers } from "next/headers";
import { z } from "zod";
import {
  applicationInput,
  applicationStatuses,
  candidatePreferences,
} from "./contracts";
import { workspaceRequest } from "./workspace";

type Mutation =
  "save" | "remove" | "remove-opportunity" | "apply" | "edit" | "preferences";
export type WorkspaceActionState =
  "idle" | "success" | "failed" | "invalid" | "expired" | "duplicate";

export async function moveApplication(
  postingId: string,
  previousStatus: unknown,
  status: unknown,
): Promise<WorkspaceActionState> {
  const origin = (await headers()).get("origin");
  const payload = z
    .object({
      status: z.enum(applicationStatuses),
      previous_status: z.enum(applicationStatuses),
    })
    .safeParse({ status, previous_status: previousStatus });
  if (!origin || !payload.success || !z.uuid().safeParse(postingId).success)
    return "invalid";
  try {
    const response = await workspaceRequest(`applications/${postingId}`, {
      method: "PATCH",
      headers: { Origin: origin, "Content-Type": "application/json" },
      body: JSON.stringify(payload.data),
    });
    if (response.status === 401) return "expired";
    if (response.status === 409) return "duplicate";
    if (!response.ok) return "failed";
  } catch {
    return "failed";
  }
  refresh();
  return "success";
}

export async function changeWorkspace(
  mutation: Mutation,
  postingId: string,
  _previous: WorkspaceActionState,
  form: FormData,
): Promise<WorkspaceActionState> {
  const requestOrigin = (await headers()).get("origin");
  if (!requestOrigin) return "failed";
  const id = z.uuid().safeParse(postingId);
  if (!id.success && mutation !== "preferences") return "invalid";
  const requestHeaders = {
    Origin: requestOrigin,
    "Content-Type": "application/json",
  };
  try {
    let response: Response;
    switch (mutation) {
      case "save":
      case "remove":
      case "remove-opportunity":
        response = await workspaceRequest(
          `saved/${id.data}${mutation === "remove-opportunity" ? "?opportunity=true" : ""}`,
          {
            method: mutation === "save" ? "PUT" : "DELETE",
            headers: requestHeaders,
          },
        );
        break;
      case "apply":
      case "edit": {
        const values = applicationInput.safeParse({
          status: form.get("status"),
          applied_on: form.get("applied_on"),
          notes: form.get("notes"),
        });
        if (!values.success) return "invalid";
        response = await workspaceRequest(`applications/${id.data}`, {
          method: mutation === "apply" ? "POST" : "PUT",
          headers: requestHeaders,
          body: JSON.stringify(values.data),
        });
        break;
      }
      case "preferences": {
        const values = candidatePreferences.safeParse({
          titles: String(form.get("titles") ?? "")
            .split(/[,\n]/)
            .map((value) => value.trim())
            .filter(Boolean),
          categories: form.getAll("categories"),
          seniority: form.getAll("seniority"),
          locality_ids: form.getAll("localities").map(Number),
          arrangements: form.getAll("arrangements"),
        });
        if (!values.success) return "invalid";
        response = await workspaceRequest("preferences", {
          method: "PUT",
          headers: requestHeaders,
          body: JSON.stringify(values.data),
        });
        break;
      }
    }
    if (response.status === 401) return "expired";
    if (response.status === 409) return "duplicate";
    if (response.status === 422) return "invalid";
    if (!response.ok) return "failed";
  } catch {
    return "failed";
  }
  refresh();
  return "success";
}
