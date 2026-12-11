import type { Job, Overview, Posting, ResultPage } from "./contracts";
import { companyName, queryString, type Query } from "./search";

type Seed = {
  title: string;
  company: string;
  city: string;
  locality: number;
  category: Job["categories"][number];
  level: Job["seniority"];
  arrangement: Job["arrangement"];
  provider: Job["provider"];
  age: number;
  status?: Job["status"];
};

const seeds: Seed[] = [
  {
    title: "Senior Backend Engineer",
    company: "cedar-systems",
    city: "Tel Aviv-Yafo",
    locality: 5000,
    category: "software",
    level: "senior",
    arrangement: "hybrid",
    provider: "greenhouse",
    age: 1,
    status: "new",
  },
  {
    title: "Data Engineer",
    company: "carmel-labs",
    city: "Haifa",
    locality: 4000,
    category: "data",
    level: "mid",
    arrangement: "remote",
    provider: "ashby",
    age: 2,
  },
  {
    title: "Platform Reliability Engineer",
    company: "negev-cloud",
    city: "Be’er Sheva",
    locality: 9000,
    category: "infrastructure",
    level: "staff",
    arrangement: "hybrid",
    provider: "lever",
    age: 3,
  },
  {
    title: "Product Designer",
    company: "or-studio",
    city: "Ramat Gan",
    locality: 8600,
    category: "design",
    level: "senior",
    arrangement: "hybrid",
    provider: "ashby",
    age: 4,
  },
  {
    title: "Security Analyst",
    company: "galil-security",
    city: "Jerusalem",
    locality: 3000,
    category: "security",
    level: "mid",
    arrangement: "onsite",
    provider: "greenhouse",
    age: 5,
  },
  {
    title: "Product Manager",
    company: "carmel-labs",
    city: "Haifa",
    locality: 4000,
    category: "product",
    level: "manager",
    arrangement: "hybrid",
    provider: "lever",
    age: 7,
  },
  {
    title: "מהנדסת נתונים",
    company: "cedar-systems",
    city: "Tel Aviv-Yafo",
    locality: 5000,
    category: "data",
    level: "senior",
    arrangement: "remote",
    provider: "ashby",
    age: 8,
  },
  {
    title: "QA Automation Intern",
    company: "ramon-software",
    city: "Petah Tikva",
    locality: 7900,
    category: "quality",
    level: "intern",
    arrangement: "onsite",
    provider: "greenhouse",
    age: 9,
  },
  {
    title: "Firmware Engineer (C++)",
    company: "negev-cloud",
    city: "Be’er Sheva",
    locality: 9000,
    category: "software",
    level: "principal",
    arrangement: "onsite",
    provider: "lever",
    age: 10,
  },
  {
    title: "Design Lead",
    company: "or-studio",
    city: "Ramat Gan",
    locality: 8600,
    category: "design",
    level: "director",
    arrangement: "hybrid",
    provider: "ashby",
    age: 11,
  },
  {
    title: "Backend Engineering Manager",
    company: "cedar-systems",
    city: "Tel Aviv-Yafo",
    locality: 5000,
    category: "software",
    level: "manager",
    arrangement: "hybrid",
    provider: "greenhouse",
    age: 15,
    status: "closed",
  },
];

export const pageSize = 6;
const reference = Date.UTC(2026, 11, 10, 12);
const day = 86_400_000;
const jobs: Job[] = seeds.map((seed, index) => ({
  canonical_id: `00000000-0000-4000-8000-${String(index + 1).padStart(12, "0")}`,
  posting_id: `00000000-0000-4000-a000-${String(index + 1).padStart(12, "0")}`,
  company_slug: seed.company,
  provider: seed.provider,
  status: seed.status ?? "active",
  first_seen_at: new Date(reference - seed.age * day).toISOString(),
  canonical_discovered_at: new Date(reference - seed.age * day).toISOString(),
  source_published_at: new Date(reference - (seed.age + 2) * day).toISOString(),
  title: seed.title,
  posting_url: `https://${seed.company}.example/jobs/${index + 1}`,
  locations: [seed.city],
  locality_ids: [seed.locality],
  arrangement: seed.arrangement,
  seniority: seed.level,
  categories: [seed.category],
}));

export function fixtures(query: Query): ResultPage | null {
  const normalize = (value: string) => value.normalize("NFKC").toLowerCase();
  const terms = query.q ? normalize(query.q).split(/\s+/) : [];
  const rank = (job: Job) => {
    const title = normalize(job.title);
    return terms.filter((term) => title.includes(term)).length;
  };
  const matches = jobs
    .filter((job) => {
      const text = normalize(
        [
          job.title,
          companyName(job.company_slug),
          ...job.locations,
          ...job.categories,
        ].join(" "),
      );
      return (
        terms.every((term) => text.includes(term)) &&
        (query.status
          ? job.status === query.status
          : job.status !== "closed") &&
        (!query.category ||
          job.categories.some((category) => category === query.category)) &&
        (!query.locality_id ||
          job.locality_ids.includes(Number(query.locality_id))) &&
        (!query.seniority || query.seniority === job.seniority) &&
        (!query.arrangement || query.arrangement === job.arrangement) &&
        (!query.provider || query.provider === job.provider) &&
        (!query.company || query.company === job.company_slug) &&
        (!query.discovered_from ||
          job.canonical_discovered_at.slice(0, 10) >= query.discovered_from) &&
        (!query.discovered_through ||
          job.canonical_discovered_at.slice(0, 10) <= query.discovered_through)
      );
    })
    .toSorted(
      (a, b) =>
        (query.sort === "newest" ? 0 : rank(b) - rank(a)) ||
        b.canonical_discovered_at.localeCompare(a.canonical_discovered_at) ||
        a.canonical_id.localeCompare(b.canonical_id),
    );
  const identity = queryString({ ...query, cursor: undefined }).toString();
  let offset = 0;
  if (query.cursor) {
    const [cursorIdentity, cursorOffset] = Buffer.from(
      query.cursor,
      "base64url",
    )
      .toString()
      .split("\n");
    const candidate = Number(cursorOffset);
    if (
      cursorIdentity !== identity ||
      !Number.isSafeInteger(candidate) ||
      candidate <= 0 ||
      candidate >= matches.length
    )
      return null;
    offset = candidate;
  }
  const nextOffset = offset + pageSize;
  return {
    items: matches.slice(offset, nextOffset),
    next_cursor:
      nextOffset < matches.length
        ? Buffer.from(`${identity}\n${nextOffset}`).toString("base64url")
        : null,
  };
}

export const fixtureCompanies = [
  ...new Set(jobs.map((job) => job.company_slug)),
]
  .sort()
  .map((slug) => ({ slug, name: companyName(slug) }));

export function fixtureOverview(): Overview {
  const active = jobs.filter((job) => job.status !== "closed");
  const categories: Overview["categories"] = {};
  for (const job of active) {
    for (const category of job.categories)
      categories[category] = (categories[category] ?? 0) + 1;
  }
  return {
    recent: active.slice(0, 5),
    open_jobs: active.length,
    categories,
    companies: fixtureCompanies,
    discovery_activity: Array.from({ length: 7 }, (_, i) => {
      const date = new Date(reference - (7 - i) * day)
        .toISOString()
        .slice(0, 10);
      return {
        date,
        count: jobs.filter((job) =>
          job.canonical_discovered_at.startsWith(date),
        ).length,
      };
    }),
  };
}

export function fixturePosting(postingId: string): Posting | null {
  const job = jobs.find((item) => item.posting_id === postingId);
  if (!job) return null;
  const descriptions: Record<string, string> = {
    "Senior Backend Engineer":
      "Build data-intensive services with Python and PostgreSQL. The team owns its APIs, deployment and operational tooling, with a focus on reliable delivery.",
    "Data Engineer":
      "Maintain warehouse pipelines, model operational data and improve the reliability of analytics workflows.",
    "מהנדסת נתונים":
      "בניית תהליכי נתונים אמינים עם Python ו-SQL. התפקיד כולל שיתוף פעולה עם צוותי מוצר ותשתיות.",
  };
  return {
    posting_id: job.posting_id,
    canonical_id: job.canonical_id,
    title: job.title,
    company_name: companyName(job.company_slug),
    locations: job.locations,
    posting_url: job.posting_url,
    discovered_at: job.canonical_discovered_at,
    source_published_at: job.source_published_at,
    description: descriptions[job.title] ?? "",
  };
}
