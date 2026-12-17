import { z } from "zod";

export const accountSession = z.object({
  enabled: z.boolean(),
  user: z
    .object({
      id: z.uuid(),
      display_name: z.string().nullable(),
      role: z.enum(["candidate", "administrator"]),
    })
    .nullable(),
});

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

const adminPage = <T extends z.ZodType>(item: T) =>
  z.object({
    items: z.array(item),
    limit: z.number().int(),
    offset: z.number().int(),
    has_more: z.boolean(),
  });
const nullableDate = dates.nullable();
export const adminOverview = z.object({
  window_days: z.number().int(),
  registered_companies: z.number().int(),
  registered_sources: z.number().int(),
  enabled_sources: z.number().int(),
  active_jobs: z.number().int(),
  suspected_stale_jobs: z.number().int(),
  closed_jobs: z.number().int(),
  attempts: z.number().int(),
  successful_attempts: z.number().int(),
  unsuccessful_attempts: z.number().int(),
  success_rate: z.number().nullable(),
  failure_rate: z.number().nullable(),
  last_complete_collection_at: nullableDate,
  stale_enabled_sources: z.number().int(),
  outstanding_anomalies: z.number().int(),
  window_discoveries: z.number().int().optional(),
  window_closures: z.number().int().optional(),
  recent_runs: z.array(
    z.object({
      id: z.uuid(),
      source_id: z.uuid(),
      company_slug: z.string(),
      provider: z.string(),
      trigger: z.string(),
      status: z.string(),
      completeness: z.string().nullable(),
      started_at: dates,
      finished_at: nullableDate,
      observed_count: z.number().int().nullable(),
      anomaly: z.boolean(),
    }),
  ),
});
export const adminCompanies = adminPage(
  z.object({
    id: z.uuid(),
    slug: z.string(),
    name: z.string(),
    providers: z.array(z.string()),
    source_count: z.number().int(),
    total_jobs: z.number().int(),
    active_jobs: z.number().int(),
    last_successful_collection_at: nullableDate,
    authorization_status: z.enum(["reference_recorded", "missing_reference"]),
  }),
);
export const adminSources = adminPage(
  z.object({
    id: z.uuid(),
    provider: z.string(),
    company_slug: z.string(),
    company_name: z.string(),
    enabled: z.boolean(),
    synthetic: z.boolean(),
    last_attempt_at: nullableDate,
    last_complete_at: nullableDate,
    snapshot_status: z.string().nullable(),
    snapshot_completeness: z.string().nullable(),
    revision: z.number().int(),
    authorization_status: z.enum(["reference_recorded", "missing_reference"]),
  }),
);
export const adminRuns = adminPage(
  z.object({
    id: z.uuid(),
    source_id: z.uuid(),
    company_slug: z.string(),
    provider: z.string(),
    trigger: z.string(),
    status: z.string(),
    completeness: z.string().nullable(),
    started_at: dates,
    finished_at: nullableDate,
    duration_ms: z.number().int().nullable(),
    observed_count: z.number().int().nullable(),
    discovered_events: z.number().int(),
    updated_events: z.number().int(),
    lifecycle_events: z.number().int(),
    diagnostics: z.array(z.string()),
    anomaly: z.boolean(),
  }),
);
export const adminQuality = z.object({
  missing_title: z.number().int(),
  missing_location: z.number().int(),
  missing_description: z.number().int(),
  missing_posting_url: z.number().int(),
  active_suspected_stale: z.number().int(),
  canonical_jobs: z.number().int(),
  current_source_postings: z.number().int(),
  merged_source_postings: z.number().int(),
  potential_duplicates: z.number().int().nullable(),
  search_evaluation: z.literal("not_recorded"),
});
export const adminAnomalies = adminPage(
  z.object({
    run_id: z.uuid(),
    source_id: z.uuid(),
    company_slug: z.string(),
    provider: z.string(),
    started_at: dates,
    observed_count: z.number().int().nullable(),
    status: z.string(),
    blocked_lifecycle_changes: z.number().int().nullable(),
    review_status: z.enum(["pending", "approved", "applied"]),
    reviewed_at: nullableDate,
  }),
);
export const adminHealth = z.object({
  api: z.literal("available"),
  database: z.literal("ready"),
  last_complete_collection_at: nullableDate,
  enabled_sources: z.number().int(),
  stale_enabled_sources: z.number().int(),
});
export type AdminOverview = z.infer<typeof adminOverview>;
export type AdminCompanyPage = z.infer<typeof adminCompanies>;
export type AdminSourcePage = z.infer<typeof adminSources>;
export type AdminRunPage = z.infer<typeof adminRuns>;
export type AdminQuality = z.infer<typeof adminQuality>;
export type AdminAnomalyPage = z.infer<typeof adminAnomalies>;
export type AdminHealth = z.infer<typeof adminHealth>;

export const applicationStatuses = [
  "applied",
  "interview",
  "offer",
  "rejected",
  "withdrawn",
] as const;
const vacancy = z.object({
  posting_id: z.uuid(),
  canonical_id: z.uuid().nullable(),
  title: z.string().nullable(),
  company: z.string().nullable(),
  locations: z.array(z.string()).default([]),
  availability: z.enum(["available", "closed", "unavailable"]),
});
const savedVacancy = vacancy.extend({ saved_at: dates });
export const savedJobs = z.object({
  items: z.array(savedVacancy),
  has_more: z.boolean(),
});
const applicationDetails = {
  status: z.enum(applicationStatuses),
  applied_on: z.iso.date(),
  notes: z.string().max(2000).nullable(),
};
export const applicationInput = z.object(applicationDetails);
export const trackedApplications = z.object({
  items: z.array(vacancy.extend(applicationDetails)),
  has_more: z.boolean(),
});
export const candidatePreferences = z.object({
  titles: z.array(z.string().trim().min(1).max(100)).max(10),
  categories: z.array(z.enum(categories)).max(7),
  seniority: z.array(z.enum(levels)).max(9),
  locality_ids: z.array(z.number().int()).max(8),
  arrangements: z.array(z.enum(["remote", "hybrid"])).max(2),
});
export type SavedVacancy = z.infer<typeof savedVacancy>;
export type ApplicationInput = z.infer<typeof applicationInput>;
export type ApplicationStatus = ApplicationInput["status"];
export type CandidatePreferences = z.infer<typeof candidatePreferences>;
export type Vacancy = z.infer<typeof vacancy>;

export const profileFields = [
  "skills",
  "leadership",
  "education",
  "certifications",
  "languages",
  "achievements",
] as const;
export const maxProfileRoles = 16;
export const maxProfileItems = 20;
export const maxProfileEntry = 180;

const profileEntry = z.string().trim().min(1).max(maxProfileEntry);
const profilePeriod = z.string().regex(/^(19|20)[0-9]{2}(-(0[1-9]|1[0-2]))?$/);
const profileRole = z.object({
  title: profileEntry,
  employer: profileEntry.nullable(),
  start: profilePeriod.nullable(),
  end: z.union([profilePeriod, z.literal("present")]).nullable(),
});
const profileEntries = z.array(profileEntry).max(maxProfileItems);
const profileFacts = z.object({
  roles: z.array(profileRole).max(maxProfileRoles),
  skills: profileEntries,
  leadership: profileEntries,
  education: profileEntries,
  certifications: profileEntries,
  languages: profileEntries,
  achievements: profileEntries,
});
const profileLabels = z.object({
  categories: z.array(z.enum(categories)).max(categories.length),
  seniority: z.enum(levels).nullable(),
});
export const workArrangements = ["remote", "hybrid", "onsite"] as const;
export const profileData = profileFacts.extend({
  labels: profileLabels,
  work_availability: z
    .partialRecord(
      z.enum(workArrangements),
      z.enum(["available", "unavailable"]),
    )
    .default({}),
});
export const matchEvidence = z.object({
  kind: z.enum([
    "skill",
    "role",
    "seniority",
    "experience",
    "leadership",
    "availability",
    "location_preference",
    "arrangement_preference",
    "title_preference",
    "category_preference",
    "seniority_preference",
    "unclear",
  ]),
  scope: z.enum(["required", "preferred", "context"]),
  status: z.enum(["match", "mismatch", "unknown", "uncertain"]),
  value: z.string().nullable(),
  references: z.array(z.string()),
});
export const matchPreview = z
  .object({
    version: z.string(),
    state: z.enum(["scored", "insufficient_evidence", "mandatory_mismatch"]),
    score: z.number().int().min(0).max(100).nullable(),
    posting_id: z.uuid(),
    canonical_id: z.uuid(),
    evaluated_on: z.iso.date(),
    evidence: z.array(matchEvidence),
  })
  .refine((result) =>
    result.state === "scored" ? result.score !== null : result.score === null,
  );
export type MatchPreview = z.infer<typeof matchPreview>;
export const profileView = z.object({
  revision: z.uuid().nullable(),
  profile: profileData,
  max_upload_bytes: z.number().int().positive(),
});
export const cvDraft = z.object({
  facts: profileFacts,
  suggested: profileLabels,
  incomplete: z.boolean(),
});
export type ProfileData = z.infer<typeof profileData>;
export type ProfileView = z.infer<typeof profileView>;
export type CvDraft = z.infer<typeof cvDraft>;

export const recommendationPage = z.object({
  state: z.enum(["ready", "profile_needed", "no_matches"]),
  next_cursor: z.string().nullable(),
  items: z.array(
    z.object({
      posting_id: z.uuid(),
      canonical_id: z.uuid(),
      title: z.string(),
      company: z.string(),
      locations: z.array(z.string()),
      discovered_at: z.iso.datetime({ offset: true }),
      score: z.number().int().min(0).max(100),
      version: z.string(),
      strengths: z.array(matchEvidence),
      unknown_requirements: z.array(matchEvidence),
    }),
  ),
});
export type RecommendationPage = z.infer<typeof recommendationPage>;
