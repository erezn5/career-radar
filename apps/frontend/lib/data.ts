import { fixtures } from "./fixtures";
import { queryString, type Query, type ResultPage } from "./search";

function isResultPage(value: unknown): value is ResultPage {
  if (!value || typeof value !== "object" || !("items" in value) || !("next_cursor" in value)) return false;
  return Array.isArray(value.items) && value.items.every((item: unknown) => {
    if (!item || typeof item !== "object") return false;
    const row = item as Record<string, unknown>;
    return ["canonical_id", "posting_id", "company_slug", "title", "posting_url", "status",
      "provider", "first_seen_at", "canonical_discovered_at"].every((key) => typeof row[key] === "string")
      && [row.locations, row.categories].every((list) => Array.isArray(list) && list.every((entry) => typeof entry === "string"))
      && [row.source_published_at, row.arrangement, row.seniority].every((value) => value === null || typeof value === "string")
      && Array.isArray(row.locality_ids) && row.locality_ids.every((entry) => typeof entry === "number");
  }) && (value.next_cursor === null || typeof value.next_cursor === "string");
}

export async function loadJobs(query: Query): Promise<{ mode: "fixtures" | "api"; page: ResultPage }> {
  const configured = process.env.CAREERRADAR_API_BASE_URL;
  if (!configured) return { mode: "fixtures", page: fixtures(query) };
  const base = URL.parse(configured);
  if (!base || !["http:", "https:"].includes(base.protocol) || !["localhost", "127.0.0.1", "[::1]"].includes(base.hostname) || base.username || base.password) {
    throw new Error("The preview API must run on loopback.");
  }
  const target = new URL("/api/v1/intelligence/jobs", base.origin);
  target.search = queryString({ ...query }).toString();
  target.searchParams.set("limit", "6");
  const response = await fetch(target, { cache: "no-store", redirect: "error", signal: AbortSignal.timeout(4000) });
  if (!response.ok) throw new Error("The preview API did not return a result.");
  const value: unknown = await response.json();
  if (!isResultPage(value)) throw new Error("The preview API response was invalid.");
  return { mode: "api", page: value };
}
