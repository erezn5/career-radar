import { z } from "zod";
import { companyList, overview, posting, resultPage } from "./contracts";
import {
  fixtureCompanies,
  fixtureOverview,
  fixturePosting,
  fixtures,
  pageSize,
} from "./fixtures";
import { queryString, type Query } from "./search";

export const dataMode = () => process.env.CAREERRADAR_DATA_MODE ?? "synthetic";
export class PreviewError extends Error {
  constructor(readonly reason: "unavailable" | "expired" | "invalidDates") {
    super(reason);
  }
}

async function request<T>(
  path: string,
  schema: z.ZodType<T>,
  parameters?: URLSearchParams,
) {
  const base = URL.parse(
    process.env.CAREERRADAR_API_BASE_URL ?? "http://127.0.0.1:8000",
  );
  if (
    dataMode() !== "backend" ||
    !base ||
    !["http:", "https:"].includes(base.protocol) ||
    !["localhost", "127.0.0.1", "[::1]"].includes(base.hostname) ||
    base.username ||
    base.password
  ) {
    throw new PreviewError("unavailable");
  }
  const url = new URL(`/api/v1/intelligence/${path}`, base.origin);
  if (parameters) url.search = parameters.toString();
  const response = await fetch(url, {
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(4000),
  });
  if (!response.ok) return { status: response.status, data: null };
  return { status: response.status, data: schema.parse(await response.json()) };
}

export async function loadJobs(query: Query) {
  if (
    query.discovered_from &&
    query.discovered_through &&
    query.discovered_from > query.discovered_through
  ) {
    throw new PreviewError("invalidDates");
  }
  if (dataMode() === "synthetic") {
    const page = fixtures(query);
    if (!page) throw new PreviewError("expired");
    return page;
  }
  const parameters = queryString(query);
  parameters.set("limit", String(pageSize));
  const result = await request("jobs", resultPage, parameters);
  if (result.status === 422 && query.cursor) throw new PreviewError("expired");
  if (!result.data) throw new PreviewError("unavailable");
  return result.data;
}

export async function loadPosting(id: string) {
  if (dataMode() === "synthetic") return fixturePosting(id);
  const result = await request(`jobs/${encodeURIComponent(id)}`, posting);
  if (result.status === 404) return null;
  if (!result.data) throw new PreviewError("unavailable");
  return result.data;
}

export async function loadCompanies() {
  if (dataMode() === "synthetic") return fixtureCompanies;
  const result = await request("companies", companyList);
  if (!result.data) throw new PreviewError("unavailable");
  return result.data;
}

export async function loadOverview() {
  if (dataMode() === "synthetic") return fixtureOverview();
  const result = await request("overview", overview);
  if (!result.data) throw new PreviewError("unavailable");
  return result.data;
}
