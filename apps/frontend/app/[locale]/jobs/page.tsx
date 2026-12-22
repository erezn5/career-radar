import Link from "next/link";
import {
  Briefcase,
  LocateFixed,
  Search,
  SlidersHorizontal,
  Tag,
  Users,
} from "lucide-react";
import { loadAccount } from "../../../lib/account";
import { privatePreviewEnabled } from "../../../lib/private-preview";
import type { Job, SavedVacancy } from "../../../lib/contracts";
import {
  loadSaved,
  matchingPreviewEnabled,
  workspaceEnabled,
} from "../../../lib/workspace";
import { ExplorerSort } from "../../components/explorer-sort";
import { JobMatchPreview } from "../../components/job-match-preview";
import { JobActions } from "../../components/job-actions";
import { Suspense } from "react";
import { readLocale, type LocaleParams } from "../../../lib/server-locale";
import type { Company } from "../../../lib/contracts";
import {
  loadCompanies,
  loadJobs,
  loadPosting,
  PreviewError,
} from "../../../lib/data";
import { providerLabels, strings } from "../../../lib/i18n";
import {
  choices,
  jobsLink,
  parseQuery,
  selectedPosting,
  type Locale,
  type Query,
  type QueryInput,
} from "../../../lib/search";
import { JobDetail, JobRow } from "../../components/job-row";
import { Shell } from "../../components/shell";
import { ProductHeading } from "../../components/product-heading";
import { Empty, Failure, Loading } from "../../components/states";

export const dynamic = "force-dynamic";

type FilterOption = readonly [string, string];
const quickFilterIcons = {
  locality_id: LocateFixed,
  seniority: Users,
  arrangement: Briefcase,
  category: Tag,
} as const;
type QuickFilter = keyof typeof quickFilterIcons;

function Select({
  name,
  label,
  value,
  options,
  any,
  quick,
}: {
  name: string;
  label: string;
  value?: string;
  options: FilterOption[];
  any?: string;
  quick?: QuickFilter;
}) {
  const Icon = quick ? quickFilterIcons[quick] : undefined;
  return (
    <div className={quick ? "field explorer-quick-field" : "field"}>
      <label className={quick ? "sr-only" : undefined} htmlFor={name}>
        {label}
      </label>
      {Icon && <Icon size={16} aria-hidden="true" />}
      <select id={name} name={name} defaultValue={value ?? ""}>
        {any && <option value="">{any}</option>}
        {options.map(([key, label]) => (
          <option value={key} key={key}>
            {label}
          </option>
        ))}
      </select>
    </div>
  );
}

function Filters({
  locale,
  query,
  companies,
}: {
  locale: Locale;
  query: Query;
  companies: Company[];
}) {
  const t = strings(locale);
  const groups = [
    [
      "category",
      t.category,
      choices.category.map((key) => [key, t.categoryLabels[key]] as const),
    ],
    [
      "seniority",
      t.seniority,
      choices.seniority.map((key) => [key, t.levelLabels[key]] as const),
    ],
    [
      "company",
      t.company,
      companies.map(({ slug, name }) => [slug, name] as const),
    ],
    [
      "locality_id",
      t.location,
      choices.locality_id.map((key) => [key, t.cityLabels[key]] as const),
    ],
    [
      "arrangement",
      t.arrangement,
      choices.arrangement.map(
        (key) => [key, t.arrangementLabels[key]] as const,
      ),
    ],
    [
      "provider",
      t.provider,
      choices.provider.map((key) => [key, providerLabels[key]] as const),
    ],
  ] as const;
  const quickNames = [
    "locality_id",
    "seniority",
    "arrangement",
    "category",
  ] as const;
  const selected =
    groups.filter(([name]) => Boolean(query[name])).length +
    Number(Boolean(query.discovered_from)) +
    Number(Boolean(query.discovered_through));
  const filter = (
    [name, label, options]: (typeof groups)[number],
    quick?: QuickFilter,
  ) => (
    <Select
      key={name}
      name={name}
      label={label}
      options={options}
      value={query[name]}
      any={quick ? label : t.all}
      quick={quick}
    />
  );
  return (
    <form
      id="job-search-filters"
      action={jobsLink(locale)}
      method="get"
      className="explorer-toolbar"
      key={jobsLink(locale, { ...query, cursor: undefined })}
    >
      <div className="search-field">
        <label className="sr-only" htmlFor="query">
          {t.query}
        </label>
        <Search size={18} className="explorer-search-icon" aria-hidden="true" />
        <input
          id="query"
          type="search"
          name="q"
          defaultValue={query.q}
          placeholder={t.placeholder}
          maxLength={240}
          dir="auto"
        />
        <button className="button primary" type="submit">
          {t.search}
        </button>
      </div>
      <div className="explorer-quick-filters">
        {quickNames.map((name) => {
          const entry = groups.find(([key]) => key === name);
          return entry && filter(entry, name);
        })}
      </div>
      <details className="explorer-filters">
        <summary>
          <SlidersHorizontal size={16} aria-hidden="true" />
          {locale === "he" ? "כל המסננים" : "All filters"}{" "}
          {selected > 0 && <span className="tag">{selected}</span>}
        </summary>
        <div className="filter-grid explorer-advanced-filters">
          {groups
            .filter(([name]) => name === "company" || name === "provider")
            .map((group) => filter(group))}
          <label className="field">
            <span>{t.from}</span>
            <input
              type="date"
              name="discovered_from"
              defaultValue={query.discovered_from}
            />
          </label>
          <label className="field">
            <span>{t.through}</span>
            <input
              type="date"
              name="discovered_through"
              defaultValue={query.discovered_through}
            />
          </label>
          <div className="filter-actions">
            <button type="submit" className="button secondary">
              {t.applyFilters}
            </button>
            <Link href={jobsLink(locale)}>{t.clear}</Link>
          </div>
        </div>
      </details>
    </form>
  );
}

async function Details({
  id,
  locale,
  back,
  personal,
  metadata,
}: {
  id: string;
  locale: Locale;
  back: string;
  personal?: PersonalSearch;
  metadata?: Pick<Job, "arrangement" | "provider">;
}) {
  const t = strings(locale);
  try {
    const posting = await loadPosting(id);
    return posting ? (
      <>
        <JobDetail
          posting={posting}
          metadata={metadata}
          locale={locale}
          actions={
            personal && (
              <JobActions
                locale={locale}
                postingId={id}
                saved={findSave(personal.saved, id, posting.canonical_id)}
                signedIn={personal.signedIn}
                detail
              />
            )
          }
        />
        {personal?.signedIn && matchingPreviewEnabled() && (
          <JobMatchPreview key={id} postingId={id} locale={locale} />
        )}
      </>
    ) : (
      <p role="status">{t.missingJob}</p>
    );
  } catch {
    return <Failure locale={locale} href={back} />;
  }
}

type PersonalSearch = { signedIn: boolean; saved: SavedVacancy[] };

function findSave(saves: SavedVacancy[], id: string, canonical: string) {
  return (
    saves.find((job) => job.posting_id === id) ??
    saves.find((job) => job.canonical_id === canonical)
  );
}

async function personalSearch(
  ids: string[],
): Promise<{ data?: PersonalSearch; failed?: boolean }> {
  if (!workspaceEnabled()) return {};
  const account = await loadAccount();
  if (account.failed) return { failed: true };
  if (!account.enabled) return {};
  if (!account.user) return { data: { signedIn: false, saved: [] } };
  try {
    return {
      data: {
        signedIn: true,
        saved: ids.length ? (await loadSaved(0, ids)).items : [],
      },
    };
  } catch {
    return { failed: true };
  }
}

async function Explorer({
  locale,
  query,
  requested,
}: {
  locale: Locale;
  query: Query;
  requested?: string;
}) {
  const t = strings(locale);
  const [jobs, companies] = await Promise.allSettled([
    loadJobs(query),
    loadCompanies(),
  ]);
  const employers = companies.status === "fulfilled" ? companies.value : [];
  const filterForm = (
    <Filters locale={locale} query={query} companies={employers} />
  );
  if (jobs.status === "rejected" || companies.status === "rejected") {
    const reason =
      jobs.status === "rejected" && jobs.reason instanceof PreviewError
        ? jobs.reason.reason
        : "unavailable";
    return (
      <>
        {filterForm}
        {query.sort && (
          <input
            name="sort"
            type="hidden"
            form="job-search-filters"
            value={query.sort}
          />
        )}
        <Failure
          locale={locale}
          href={jobsLink(locale, { ...query, cursor: undefined }, requested)}
          reason={reason}
          recoverBackend={privatePreviewEnabled()}
        />
      </>
    );
  }
  const { items, next_cursor } = jobs.value;
  const selected = requested ?? items[0]?.posting_id;
  const back = jobsLink(locale, query);
  const personal = await personalSearch([
    ...new Set([
      ...items.map((job) => job.posting_id),
      ...(selected ? [selected] : []),
    ]),
  ]);
  return (
    <div className={requested ? "explorer explicit-detail" : "explorer"}>
      <div className="explorer-controls">
        {filterForm}
        {personal.failed && (
          <p className="workspace-warning" role="alert">
            {t.workspaceFailure}
          </p>
        )}
      </div>
      <div className="explorer-grid">
        <section className="results" aria-label={t.matches}>
          <div className="results-summary">
            <div>
              <h2>{t.matches}</h2>
              <span>{items.length}</span>
            </div>
            <ExplorerSort
              label={t.sort}
              relevance={t.relevance}
              newest={t.newest}
              selected={query.sort ?? "relevance"}
            />
          </div>
          {items.length ? (
            <div className="job-list">
              {items.map((job) => (
                <JobRow
                  key={job.canonical_id}
                  job={job}
                  locale={locale}
                  href={jobsLink(locale, query, job.posting_id) + "#details"}
                  company={
                    employers.find(({ slug }) => slug === job.company_slug)
                      ?.name
                  }
                  selected={job.posting_id === selected}
                  actions={
                    personal.data && (
                      <JobActions
                        locale={locale}
                        postingId={job.posting_id}
                        saved={findSave(
                          personal.data.saved,
                          job.posting_id,
                          job.canonical_id,
                        )}
                        signedIn={personal.data.signedIn}
                        iconOnly
                      />
                    )
                  }
                />
              ))}
            </div>
          ) : (
            <Empty locale={locale} />
          )}
          {(query.cursor || next_cursor) && (
            <nav className="pagination" aria-label={t.pagination}>
              {query.cursor && (
                <Link
                  className="button secondary"
                  href={jobsLink(locale, { ...query, cursor: undefined })}
                >
                  {t.first}
                </Link>
              )}
              {next_cursor && (
                <Link
                  className="button secondary"
                  href={jobsLink(locale, { ...query, cursor: next_cursor })}
                >
                  {t.next}
                </Link>
              )}
            </nav>
          )}
        </section>
        <aside
          className="details card"
          id="details"
          aria-label={t.details}
          tabIndex={-1}
        >
          <Link className="back button secondary" href={back}>
            {t.back}
          </Link>
          {selected ? (
            <Suspense key={selected} fallback={<Loading locale={locale} />}>
              <Details
                id={selected}
                personal={personal.data}
                metadata={items.find((job) => job.posting_id === selected)}
                locale={locale}
                back={jobsLink(locale, query, selected)}
              />
            </Suspense>
          ) : (
            <p>{t.select}</p>
          )}
        </aside>
      </div>
    </div>
  );
}

export default async function Page({
  params,
  searchParams,
}: LocaleParams & { searchParams: Promise<QueryInput> }) {
  const [locale, raw] = await Promise.all([readLocale(params), searchParams]);
  const t = strings(locale);
  const query = parseQuery(raw);
  const requested = selectedPosting(raw.job);
  const alternate = jobsLink(locale === "he" ? "en" : "he", query, requested);
  return (
    <Shell locale={locale} section="jobs" alternate={alternate}>
      <div className="explorer-page">
        <ProductHeading
          title={t.jobs}
          description={
            locale === "he"
              ? "חפשו משרות טכנולוגיה לפי תפקיד, מיקום או תחום עיסוק."
              : "Find tech opportunities by role, location, or field."
          }
          banner
        />
        <Suspense fallback={<Loading locale={locale} />}>
          <Explorer locale={locale} query={query} requested={requested} />
        </Suspense>
      </div>
    </Shell>
  );
}
