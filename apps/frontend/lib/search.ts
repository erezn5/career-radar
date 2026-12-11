type QueryInput = Record<string, string | string[] | undefined>;

export const filterOptions = {
  category: [
    ["software", "Software engineering"],
    ["data", "Data"],
    ["infrastructure", "Infrastructure"],
    ["security", "Security"],
    ["product", "Product"],
    ["design", "Design"],
    ["quality", "Quality assurance"],
  ],
  locality_id: [
    ["5000", "Tel Aviv-Yafo"],
    ["4000", "Haifa"],
    ["3000", "Jerusalem"],
    ["7900", "Petah Tikva"],
    ["8600", "Ramat Gan"],
    ["9000", "Be’er Sheva"],
  ],
  seniority: [
    ["intern", "Internship"],
    ["junior", "Junior"],
    ["mid", "Mid-level"],
    ["senior", "Senior"],
    ["staff", "Staff"],
    ["principal", "Principal"],
    ["manager", "Manager"],
    ["director", "Director"],
    ["executive", "Executive"],
  ],
  arrangement: [["remote", "Remote"], ["hybrid", "Hybrid"], ["onsite", "On-site"]],
  provider: [["greenhouse", "Greenhouse"], ["lever", "Lever"], ["ashby", "Ashby"]],
} as const;

const statuses = ["new", "active", "closed"] as const;
type Status = (typeof statuses)[number];
type Filter = keyof typeof filterOptions;

export type Query = Partial<Record<Filter | "q" | "cursor", string>> & {
  status?: Status;
  sort?: "relevance" | "newest";
};

export type Job = {
  canonical_id: string;
  posting_id: string;
  company_slug: string;
  provider: string;
  status: string;
  first_seen_at: string;
  source_published_at: string | null;
  canonical_discovered_at: string;
  title: string;
  posting_url: string;
  locations: string[];
  locality_ids: number[];
  arrangement: string | null;
  seniority: string | null;
  categories: string[];
};

export type ResultPage = { items: Job[]; next_cursor: string | null };

export function parseQuery(input: QueryInput): Query {
  const result: Query = {};
  const first = (value: string | string[] | undefined) => Array.isArray(value) ? value[0] : value;
  const q = first(input.q)?.trim().slice(0, 200);
  if (q && !q.includes("\0")) result.q = q;
  const rawStatus = first(input.status);
  const status = statuses.find((value) => value === rawStatus);
  if (status) result.status = status;
  if (first(input.sort) === "newest") result.sort = "newest";
  const cursor = first(input.cursor);
  if (cursor && /^[A-Za-z0-9_-]{1,512}$/.test(cursor)) result.cursor = cursor;
  for (const key of Object.keys(filterOptions) as Filter[]) {
    const value = first(input[key]);
    if (value && filterOptions[key].some(([id]) => id === value)) result[key] = value;
  }
  return result;
}

export function queryString(query: Query) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) {
    if (value) params.set(key, value);
  }
  return params;
}

export function resultLink(current: Query, changes: Partial<Query> = {}) {
  const params = queryString({ ...current, cursor: undefined, ...changes });
  return params.size === 0 ? "/" : `/?${params.toString()}`;
}

export function labelFor(filter: Filter, value: string | null) {
  return filterOptions[filter].find(([id]) => id === value)?.[1];
}

export function companyName(slug: string) {
  return slug.replace(/^fixture-/, "").split("-").map(
    (part) => part.charAt(0).toUpperCase() + part.slice(1),
  ).join(" ");
}
