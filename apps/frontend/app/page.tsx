import Link from "next/link";
import type { ReactNode } from "react";
import { JobRow } from "./components/job-row";
import { loadJobs } from "../lib/data";
import { filterOptions, parseQuery, resultLink, type Query, type ResultPage } from "../lib/search";

const filters = [
  { name: "category", label: "Professional category" },
  { name: "locality_id", label: "Location" },
  { name: "seniority", label: "Seniority" },
  { name: "arrangement", label: "Work arrangement" },
  { name: "provider", label: "Source" },
] as const;

const statuses: { value: Query["status"]; label: string }[] = [
  { value: undefined, label: "Open jobs" },
  { value: "new", label: "New" },
  { value: "closed", label: "Closed" },
];

export const dynamic = "force-dynamic";

function Shell({ mode, children }: { mode: string; children: ReactNode }) {
  return (
    <>
      <a className="skip" href="#results">Skip to results</a>
      <header className="site-header">
        <div className="header-inner">
          <Link className="brand" href="/" aria-label="CareerRadar home"><span className="brand-mark" aria-hidden="true" />CareerRadar</Link>
          <div className="mode"><span aria-hidden="true" />{mode}</div>
        </div>
      </header>
      {children}
    </>
  );
}

function Filters({ query }: { query: Query }) {
  const active = filters.filter(({ name }) => Boolean(query[name])).length;
  return (
    <aside className="filters" aria-label="Job filters">
      <div className="filters-heading">
        <h2>Filters{active ? <span className="filter-count">{active}</span> : null}</h2>
        {active ? <Link href={resultLink({ q: query.q, status: query.status, sort: query.sort })}>Clear</Link> : null}
      </div>
      {filters.map(({ name, label }) => (
        <div className="field" key={name}>
          <label htmlFor={name}>{label}</label>
          <select id={name} name={name} defaultValue={query[name] ?? ""}>
            <option value="">Any</option>
            {filterOptions[name].map(([id, text]) => <option key={id} value={id}>{text}</option>)}
          </select>
        </div>
      ))}
      <button className="filter-button" type="submit">Apply filters</button>
    </aside>
  );
}

function Results({ page, query }: { page: ResultPage | undefined; query: Query }) {
  if (!page) {
    return <div className="empty" role="alert"><h3>Couldn’t load jobs</h3><p>Check that the local preview API is available.</p><a href={resultLink(query, { cursor: query.cursor })}>Retry</a></div>;
  }
  if (page.items.length === 0) {
    return <div className="empty"><h3>No matching jobs</h3><p>Try a different search term or clear some filters.</p></div>;
  }
  return <div className="job-list">{page.items.map((job) => <JobRow key={job.canonical_id} job={job} />)}</div>;
}

function Pagination({ query, next }: { query: Query; next: string | null | undefined }) {
  if (!query.cursor && !next) return null;
  return (
    <nav className="pagination" aria-label="Results pages">
      {query.cursor ? <Link href={resultLink(query)}>← First page</Link> : <span />}
      {next ? <Link href={resultLink(query, { cursor: next })}>Next page →</Link> : null}
    </nav>
  );
}

function SearchResults({ query, page }: { query: Query; page: ResultPage | undefined }) {
  const resultCount = page?.items.length;
  const newest = query.sort === "newest";
  return (
    <section className="results" id="results" aria-label="Search results">
      <div className="results-heading">
        <div>
          <h2>{query.q ? "Search results" : "Job listings"}</h2>
          {resultCount !== undefined && <p>{resultCount} {resultCount === 1 ? "listing" : "listings"} on this page</p>}
        </div>
        <Link className="sort-link" href={resultLink(query, { sort: newest ? undefined : "newest" })} aria-label={newest ? "Sort by relevance" : "Sort newest first"}>
          <span aria-hidden="true">↕</span>{newest ? "Newest first" : "Relevance"}
        </Link>
      </div>
      <nav className="tabs" aria-label="Posting status">
        {statuses.map(({ value, label }) => <Link key={label} href={resultLink(query, { status: value })} aria-current={query.status === value ? "page" : undefined}>{label}</Link>)}
      </nav>
      <Results page={page} query={query} />
      <Pagination query={query} next={page?.next_cursor} />
    </section>
  );
}

export default async function Page({ searchParams }: { searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  const query = parseQuery(await searchParams);
  const data = await loadJobs(query).catch(() => undefined);
  return (
    <Shell mode={data?.mode === "fixtures" ? "Synthetic preview" : "Local API"}>
      <main className="page">
        <form key={resultLink(query)} action="/" method="get">
          {query.status && <input type="hidden" name="status" value={query.status} />}
          {query.sort && <input type="hidden" name="sort" value={query.sort} />}
          <div className="hero">
            <div className="radar-art" aria-hidden="true" />
            <div className="hero-content">
              <h1>Explore jobs</h1>
              <p>Find roles by title, team, or skill.</p>
              <div className="search-box">
                <span className="search-icon" aria-hidden="true" />
                <label className="sr-only" htmlFor="query">Search jobs</label>
                <input id="query" name="q" defaultValue={query.q} maxLength={200} placeholder="Try “backend engineer”" autoComplete="off" />
                <button type="submit">Search</button>
              </div>
            </div>
          </div>
          <div className="workspace">
            <Filters query={query} />
            <SearchResults page={data?.page} query={query} />
          </div>
        </form>
      </main>
    </Shell>
  );
}
