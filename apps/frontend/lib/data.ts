import { z } from "zod";
import { apiHeaders, apiOrigin } from "./account";
import {
  adminAnomalies,
  adminCompanies,
  adminHealth,
  adminOverview,
  adminQuality,
  adminRuns,
  adminSources,
  companyList,
  overview,
  posting,
  resultPage,
} from "./contracts";
import {
  fixtureCompanies,
  fixtureOverview,
  fixturePosting,
  fixtures,
  pageSize,
} from "./fixtures";
import { queryString, type Query } from "./search";
import { privatePreviewEnabled } from "./private-preview";
import { backendFetch } from "./request-diagnostics";

export const dataMode = () =>
  privatePreviewEnabled()
    ? "backend"
    : (process.env.CAREERRADAR_DATA_MODE ?? "synthetic");
export class PreviewError extends Error {
  constructor(readonly reason: "unavailable" | "expired" | "invalidDates") {
    super(reason);
  }
}

export class AdminAccessError extends Error {
  constructor(readonly reason: "unauthorized" | "forbidden") {
    super(reason);
  }
}

async function request<T>(
  path: string,
  schema: z.ZodType<T>,
  parameters?: URLSearchParams,
  apiGroup = "intelligence",
) {
  const origin = apiOrigin();
  if (!origin) throw new PreviewError("unavailable");
  const url = new URL(`/api/v1/${apiGroup}/${path}`, origin);
  if (parameters) url.search = parameters.toString();
  const response = await backendFetch(
    url,
    {
      headers: await apiHeaders(
        origin,
        apiGroup === "admin" || privatePreviewEnabled(),
      ),
      cache: "no-store",
      redirect: "error",
    },
    privatePreviewEnabled() ? 5000 : 4000,
  );
  if (!response.ok) return { status: response.status, data: null };
  return { status: response.status, data: schema.parse(await response.json()) };
}

async function requestAdmin<T>(
  path: string,
  schema: z.ZodType<T>,
  parameters?: URLSearchParams,
) {
  if (
    privatePreviewEnabled() ||
    process.env.CAREERRADAR_ADMIN_MODE !== "local"
  ) {
    throw new PreviewError("unavailable");
  }
  const result = await request(path, schema, parameters, "admin");
  if (result.status === 401) throw new AdminAccessError("unauthorized");
  if (result.status === 403) throw new AdminAccessError("forbidden");
  return result;
}

export async function loadAdminWorkspace(
  offset = 0,
  company = "",
  provider = "",
  status = "",
  enabled = "",
) {
  const paging = new URLSearchParams({ limit: "25", offset: String(offset) });
  const companyFilter = new URLSearchParams(paging);
  const sourceFilter = new URLSearchParams(paging);
  const runFilter = new URLSearchParams(paging);
  if (company) {
    companyFilter.set("company", company);
    sourceFilter.set("company", company);
    runFilter.set("company", company);
  }
  if (provider) {
    sourceFilter.set("provider", provider);
    runFilter.set("provider", provider);
  }
  if (status) runFilter.set("status", status);
  if (enabled) sourceFilter.set("enabled", enabled);
  const [
    overviewResult,
    companiesResult,
    sourcesResult,
    runsResult,
    qualityResult,
    anomalyResult,
    healthResult,
  ] = await Promise.all([
    requestAdmin("overview", adminOverview),
    requestAdmin("companies", adminCompanies, companyFilter),
    requestAdmin("sources", adminSources, sourceFilter),
    requestAdmin("collection-runs", adminRuns, runFilter),
    requestAdmin("data-quality", adminQuality),
    requestAdmin("anomalies", adminAnomalies, paging),
    requestAdmin("health", adminHealth),
  ]);
  const results = [
    overviewResult,
    companiesResult,
    sourcesResult,
    runsResult,
    qualityResult,
    anomalyResult,
    healthResult,
  ];
  if (results.some(({ data }) => data === null))
    throw new PreviewError("unavailable");
  return {
    overview: overviewResult.data!,
    companies: companiesResult.data!,
    sources: sourcesResult.data!,
    runs: runsResult.data!,
    quality: qualityResult.data!,
    anomalies: anomalyResult.data!,
    health: healthResult.data!,
  };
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
