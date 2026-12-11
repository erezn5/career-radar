import { z } from "zod";

const dates = z.iso.datetime({ offset: true });
const publication = dates.nullable();
export const categories = [
  "software",
  "data",
  "infrastructure",
  "security",
  "product",
  "design",
  "quality",
] as const;
export const levels = [
  "intern",
  "junior",
  "mid",
  "senior",
  "staff",
  "principal",
  "manager",
  "director",
  "executive",
] as const;
export const providers = ["greenhouse", "lever", "ashby"] as const;
export const arrangements = ["remote", "hybrid", "onsite"] as const;
const job = z.object({
  canonical_id: z.uuid(),
  posting_id: z.uuid(),
  company_slug: z.string(),
  title: z.string(),
  provider: z.enum(providers),
  status: z.enum(["new", "active", "suspected_stale", "closed"]),
  first_seen_at: dates,
  source_published_at: publication,
  canonical_discovered_at: dates,
  posting_url: z.string(),
  locations: z.array(z.string()),
  locality_ids: z.array(z.number().int()),
  arrangement: z.enum(arrangements).nullable(),
  seniority: z.enum(levels).nullable(),
  categories: z.array(z.enum(categories)),
});
export const resultPage = z.object({
  items: z.array(job),
  next_cursor: z.string().nullable(),
});
export const companyList = z.array(
  z.object({ slug: z.string(), name: z.string() }),
);
export const posting = z.object({
  canonical_id: z.uuid(),
  posting_id: z.uuid(),
  title: z.string(),
  company_name: z.string(),
  locations: z.array(z.string()),
  posting_url: z.string(),
  discovered_at: dates,
  source_published_at: publication,
  description: z.string(),
});
export const overview = z.object({
  companies: companyList,
  open_jobs: z.number().int().nonnegative(),
  categories: z.partialRecord(
    z.enum(categories),
    z.number().int().nonnegative(),
  ),
  discovery_activity: z.array(
    z.object({ date: z.iso.date(), count: z.number().int().nonnegative() }),
  ),
  recent: z.array(job),
});
export type Job = z.infer<typeof job>;
export type Company = z.infer<typeof companyList>[number];
export type Posting = z.infer<typeof posting>;
export type Overview = z.infer<typeof overview>;
export type ResultPage = z.infer<typeof resultPage>;
