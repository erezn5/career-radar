import { z } from "zod";
import { arrangements, categories, levels, providers } from "./contracts";

export const cities = [
  "5000",
  "4000",
  "3000",
  "7900",
  "8600",
  "9000",
  "6400",
  "8700",
] as const;
export const choices = {
  category: categories,
  seniority: levels,
  locality_id: cities,
  arrangement: arrangements,
  provider: providers,
};
export type SelectFilter = keyof typeof choices;
export type Query = Partial<
  Record<
    | SelectFilter
    | "q"
    | "cursor"
    | "company"
    | "discovered_from"
    | "discovered_through",
    string
  >
> & {
  status?: "new" | "active" | "closed";
  sort?: "newest" | "relevance";
};
export type QueryInput = Record<string, string | string[] | undefined>;
export type Locale = "en" | "he";
export const isLocale = (value: string): value is Locale =>
  value === "en" || value === "he";

export function parseQuery(input: QueryInput): Query {
  const get = (key: string) => {
    const value = input[key];
    return Array.isArray(value) ? value[0] : value;
  };
  const result: Query = {};
  const q = get("q")?.trim().slice(0, 240);
  if (q && !q.includes("\0")) result.q = q;
  const status = get("status");
  if (status === "new" || status === "active" || status === "closed")
    result.status = status;
  if (get("sort") === "newest") result.sort = "newest";
  const cursor = get("cursor");
  if (cursor && /^[A-Za-z0-9_-]{1,512}$/.test(cursor)) result.cursor = cursor;
  const company = get("company");
  if (company && /^[a-z0-9-]{1,100}$/.test(company)) result.company = company;
  for (const key of ["discovered_from", "discovered_through"] as const) {
    const parsed = z.iso.date().safeParse(get(key));
    if (parsed.success) result[key] = parsed.data;
  }
  for (const key of Object.keys(choices) as SelectFilter[]) {
    const value = get(key);
    if (value && (choices[key] as readonly string[]).includes(value))
      result[key] = value;
  }
  return result;
}

export function selectedPosting(value: QueryInput[string]) {
  return z.uuid().safeParse(value).data;
}

export function queryString(query: Query) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query).sort(([a], [b]) =>
    a.localeCompare(b),
  )) {
    if (value) params.set(key, value);
  }
  return params;
}

export function jobsLink(locale: Locale, query: Query = {}, posting?: string) {
  const params = queryString(query);
  if (posting) params.set("job", posting);
  return params.size ? `/${locale}/jobs?${params}` : `/${locale}/jobs`;
}

export function companyName(slug: string) {
  return slug
    .replace(/^fixture-/, "")
    .split("-")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

export function safeApplicationUrl(value: string) {
  const url = URL.parse(value);
  return url?.protocol === "https:" && !url.username && !url.password
    ? url.href
    : null;
}

export function displayDate(locale: Locale, date: string, compact = false) {
  return new Intl.DateTimeFormat(locale, {
    month: "short",
    day: "numeric",
    ...(compact ? {} : { year: "numeric" }),
    timeZone: "UTC",
  }).format(new Date(date));
}
