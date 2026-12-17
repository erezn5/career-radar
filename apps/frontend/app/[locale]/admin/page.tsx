import { readLocale, type LocaleParams } from "../../../lib/server-locale";
import { Shell } from "../../components/shell";
import { providerLabels, strings } from "../../../lib/i18n";
import {
  AdminAccessError,
  loadAdminWorkspace,
  PreviewError,
} from "../../../lib/data";
import type { Locale } from "../../../lib/search";
import {
  providers,
  type AdminHealth,
  type AdminOverview,
} from "../../../lib/contracts";
import { headers } from "next/headers";
import Link from "next/link";
import {
  Activity,
  Briefcase,
  Check,
  Layers,
  ShieldCheck,
  TrendingUp,
  TriangleAlert,
} from "lucide-react";
import type { CSSProperties } from "react";
import { CompanyMark } from "../../components/company-mark";
import { ProductHeading } from "../../components/product-heading";

export const dynamic = "force-dynamic";
const pageSize = 25;
type SearchParams = Promise<Record<string, string | string[] | undefined>>;
const runStatuses = [
  "running",
  "succeeded",
  "partial",
  "failed",
  "anomalous",
  "superseded",
  "abandoned",
] as const;
type AdminFilters = {
  company: string;
  provider: string;
  status: string;
  enabled: string;
};

function date(locale: Locale, value: string | null | undefined) {
  return value
    ? new Intl.DateTimeFormat(locale, {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(value))
    : "—";
}

function integer(locale: Locale, value: number) {
  return new Intl.NumberFormat(locale).format(value);
}

function rate(locale: Locale, value: number | null) {
  return value === null
    ? "—"
    : new Intl.NumberFormat(locale, {
        style: "percent",
        maximumFractionDigits: 1,
      }).format(value);
}

function Pager({
  locale,
  offset,
  hasMore,
  filters,
  anchor,
}: {
  locale: Locale;
  offset: number;
  hasMore: boolean;
  filters: AdminFilters;
  anchor: string;
}) {
  const t = strings(locale);
  const url = (next: number) => {
    const params = new URLSearchParams({ offset: String(next) });
    for (const [key, value] of Object.entries(filters)) {
      if (value) params.set(key, value);
    }
    return `/${locale}/admin?${params.toString()}#${anchor}`;
  };
  return (
    <nav className="admin-pager" aria-label={t.adminNavigation}>
      {offset > 0 ? (
        <a
          className="button secondary"
          href={url(Math.max(0, offset - pageSize))}
        >
          {t.previousPage}
        </a>
      ) : (
        <span />
      )}
      {hasMore ? (
        <a className="button secondary" href={url(offset + pageSize)}>
          {t.nextPage}
        </a>
      ) : (
        <span />
      )}
    </nav>
  );
}

const operationsCopy = {
  en: {
    readiness: "System readiness",
    sourceHealth: "Source health",
    fresh: "Enabled · within freshness window",
    stale: "Enabled · stale",
    paused: "Disabled",
    noSources: "No sources are registered.",
    history: "View run history",
    scope: "Latest completed attempt per source in the recent runs shown.",
    activity: "Job activity · last 7 days",
    latestSources: "Recent source issues",
    noSourceIssues:
      "No failed, partial, or anomalous outcomes among the latest source attempts shown.",
    discoveries: "Discoveries",
    closures: "Closures",
    detail: "Metric details",
    outcomes: {
      failed: "Failed",
      partial: "Partial snapshot",
      anomalous: "Anomaly",
    },
  },
  he: {
    readiness: "כשירות המערכת",
    sourceHealth: "מצב המקורות",
    fresh: "פעילים · בטווח העדכניות",
    stale: "פעילים · לא עדכניים",
    paused: "מושבתים",
    noSources: "לא נרשמו מקורות.",
    history: "להיסטוריית האיסוף",
    scope: "הניסיון האחרון שהסתיים לכל מקור ברשימת ההרצות האחרונות.",
    activity: "פעילות משרות · 7 ימים אחרונים",
    latestSources: "בעיות אחרונות במקורות",
    noSourceIssues:
      "בין ניסיונות האיסוף האחרונים המוצגים לא נמצאו כשל, איסוף חלקי או חריגה.",
    discoveries: "משרות שהתגלו",
    closures: "משרות שנסגרו",
    detail: "הגדרות מדדים",
    outcomes: { failed: "נכשל", partial: "איסוף חלקי", anomalous: "חריגה" },
  },
};

function OperationsBrief({
  locale,
  overview,
  health,
  companyNames,
}: {
  locale: Locale;
  overview: AdminOverview;
  health: AdminHealth;
  companyNames: ReadonlyMap<string, string>;
}) {
  const copy = operationsCopy[locale];
  const t = strings(locale);
  const latest = new Map<string, AdminOverview["recent_runs"][number]>();
  for (const run of overview.recent_runs) {
    if (!latest.has(run.source_id) && run.status !== "running")
      latest.set(run.source_id, run);
  }
  const issues = [...latest.values()].filter(
    ({ status }) =>
      status === "failed" || status === "partial" || status === "anomalous",
  );
  const root = `/${locale}/admin`;
  const stats = [
    {
      label: t.enabledSources,
      value: integer(locale, overview.enabled_sources),
      icon: Layers,
      tone: "blue",
      href: `${root}?enabled=true#sources`,
    },
    {
      label: t.activeJobs,
      value: integer(locale, overview.active_jobs),
      icon: Briefcase,
      tone: "violet",
      href: "#metrics",
    },
    {
      label: t.sevenDaySuccess,
      value: rate(locale, overview.success_rate),
      icon: TrendingUp,
      tone: "cyan",
      href: "#runs",
    },
    {
      label: t.anomaliesCount,
      value: integer(locale, overview.outstanding_anomalies),
      icon: TriangleAlert,
      tone: "amber",
      href: "#anomalies",
    },
  ] as const;
  const activity = [
    {
      label: copy.discoveries,
      value: overview.window_discoveries,
      tone: "blue",
    },
    { label: copy.closures, value: overview.window_closures, tone: "violet" },
  ];
  const activityMax = Math.max(1, ...activity.map(({ value }) => value ?? 0));
  const fresh = overview.enabled_sources - overview.stale_enabled_sources;
  const total = overview.registered_sources;
  const sourceHealth = [
    { label: copy.fresh, value: fresh, tone: "emerald" },
    { label: copy.stale, value: overview.stale_enabled_sources, tone: "amber" },
    {
      label: copy.paused,
      value: total - overview.enabled_sources,
      tone: "cyan",
    },
  ];
  return (
    <div className="operations-summary">
      <section
        className="card operations-readiness"
        aria-labelledby="readiness-title"
      >
        <h2 id="readiness-title">
          <Activity size={22} aria-hidden="true" />
          {copy.readiness}
        </h2>
        <span className="operational-tag" data-tone="emerald">
          <Check size={14} aria-hidden="true" />
          {t.apiHealth} · {t.available}
        </span>
        <span className="operational-tag" data-tone="emerald">
          <Check size={14} aria-hidden="true" />
          {t.databaseHealth} · {t.ready}
        </span>
        <a href="#health">
          {t.freshness} ·{" "}
          <bdi>{date(locale, health.last_complete_collection_at)}</bdi>
        </a>
      </section>
      <div className="operations-kpis">
        {stats.map(({ label, value, icon: Icon, tone, href }) => (
          <a
            key={label}
            href={href}
            className="card operations-kpi"
            data-tone={tone}
          >
            <span className="operations-icon">
              <Icon size={21} aria-hidden="true" />
            </span>
            <span>
              {label}
              <strong>
                <bdi>{value}</bdi>
              </strong>
            </span>
          </a>
        ))}
      </div>
      <div className="operations-summaries">
        <section
          className="card operations-panel"
          aria-labelledby="activity-title"
        >
          <h2 id="activity-title">
            <TrendingUp size={21} aria-hidden="true" />
            {copy.activity}
          </h2>
          <dl className="operations-activity">
            {activity.map(({ label, value, tone }) => (
              <div key={label} data-tone={tone}>
                <dt>{label}</dt>
                <dd>
                  <bdi>
                    {value === undefined ? "—" : integer(locale, value)}
                  </bdi>
                </dd>
                {value !== undefined && (
                  <div aria-hidden="true" className="operations-bar">
                    <i style={{ width: `${(100 * value) / activityMax}%` }} />
                  </div>
                )}
              </div>
            ))}
          </dl>
        </section>
        <section
          className="card operations-panel"
          aria-labelledby="source-health-title"
        >
          <h2 id="source-health-title">
            <ShieldCheck size={21} aria-hidden="true" />
            {copy.sourceHealth}
          </h2>
          {total > 0 ? (
            <div className="operations-health-layout">
              <div
                className="operations-health-ring"
                style={
                  {
                    "--fresh-stop": `${(100 * fresh) / total}%`,
                    "--enabled-stop": `${(100 * overview.enabled_sources) / total}%`,
                  } as CSSProperties
                }
              >
                <strong>
                  <bdi>{integer(locale, total)}</bdi>
                </strong>
                <span>{t.registeredSources}</span>
              </div>
              <dl className="operations-health-legend">
                {sourceHealth.map(({ label, value, tone }) => (
                  <div key={tone} data-tone={tone}>
                    <dt>
                      <i aria-hidden="true" />
                      {label}
                    </dt>
                    <dd>
                      <bdi>{integer(locale, value)}</bdi>
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ) : (
            <p className="muted">{copy.noSources}</p>
          )}
        </section>
      </div>
      <section
        className="card operations-panel"
        aria-labelledby="source-issues-title"
      >
        <h2 id="source-issues-title">
          <TriangleAlert size={21} aria-hidden="true" />
          {copy.latestSources}
        </h2>
        <p className="muted">{copy.scope}</p>
        {issues.length ? (
          <div
            className="table-scroll operations-issues"
            tabIndex={0}
            role="region"
            aria-labelledby="source-issues-title"
          >
            <table>
              <thead>
                <tr>
                  <th scope="col">{t.company}</th>
                  <th scope="col">{t.runStatus}</th>
                  <th scope="col">{t.lastAttempt}</th>
                  <th scope="col">{t.adminRuns}</th>
                </tr>
              </thead>
              <tbody>
                {issues.map((run) => {
                  const params = new URLSearchParams({
                    company: run.company_slug,
                    provider: run.provider,
                    status: run.status,
                  });
                  const outcome = run.status as keyof typeof copy.outcomes;
                  const name =
                    companyNames.get(run.company_slug) ?? run.company_slug;
                  return (
                    <tr key={run.id}>
                      <th scope="row">
                        <div className="operations-company">
                          <CompanyMark company={name} />
                          <span>
                            <bdi>{name}</bdi>
                            <small>
                              <bdi>{run.provider}</bdi>
                            </small>
                          </span>
                        </div>
                      </th>
                      <td>
                        <span
                          className="operational-tag"
                          data-tone={outcome === "failed" ? "danger" : "amber"}
                        >
                          {copy.outcomes[outcome]}
                        </span>
                      </td>
                      <td>
                        <time dateTime={run.started_at}>
                          <bdi>{date(locale, run.started_at)}</bdi>
                        </time>
                      </td>
                      <td>
                        <Link href={`${root}?${params}#runs`}>
                          {copy.history}
                        </Link>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">{copy.noSourceIssues}</p>
        )}
      </section>
    </div>
  );
}

async function AdminContent({
  locale,
  offset,
  filters,
  localRequest,
}: {
  locale: Locale;
  offset: number;
  filters: AdminFilters;
  localRequest: boolean;
}) {
  const t = strings(locale);
  let data;
  try {
    if (!localRequest) throw new PreviewError("unavailable");
    data = await loadAdminWorkspace(
      offset,
      filters.company,
      filters.provider,
      filters.status,
      filters.enabled,
    );
  } catch (error) {
    if (error instanceof AdminAccessError) {
      const guest = error.reason === "unauthorized";
      return (
        <section className="state card" role="alert">
          <p>{guest ? t.adminSignIn : t.adminForbidden}</p>
          {guest ? (
            <Link href={`/${locale}/sign-in?destination=admin`}>
              {t.signIn}
            </Link>
          ) : null}
        </section>
      );
    }
    const unavailable = error instanceof PreviewError;
    return (
      <section className="state card" role="alert">
        <h2>{t.adminErrorTitle}</h2>
        <p>{unavailable ? t.adminUnavailable : t.errorBody}</p>
        <a className="button secondary" href={`/${locale}/admin`}>
          {t.retry}
        </a>
      </section>
    );
  }

  const { overview, companies, sources, runs, quality, anomalies, health } =
    data;
  const metrics = [
    [t.registeredCompanies, overview.registered_companies],
    [t.registeredSources, overview.registered_sources],
    [t.enabledSources, overview.enabled_sources],
    [t.activeJobs, overview.active_jobs],
    [t.staleJobs, overview.suspected_stale_jobs],
    [t.closedJobs, overview.closed_jobs],
    [t.sevenDaySuccess, rate(locale, overview.success_rate)],
    [t.sevenDayFailure, rate(locale, overview.failure_rate)],
    [t.staleSources, overview.stale_enabled_sources],
    [t.anomaliesCount, overview.outstanding_anomalies],
  ] as const;

  return (
    <>
      <OperationsBrief
        locale={locale}
        overview={overview}
        health={health}
        companyNames={
          new Map(companies.items.map(({ slug, name }) => [slug, name]))
        }
      />

      <section
        id="metrics"
        className="admin-section"
        aria-labelledby="admin-overview-title"
      >
        <div className="section-title">
          <h2 id="admin-overview-title">{t.adminOverview}</h2>
          <span>
            {t.attempts}: {integer(locale, overview.attempts)}
          </span>
        </div>
        <details className="card ops-metric-details">
          <summary>{operationsCopy[locale].detail}</summary>
          <dl className="ops-detail-values">
            {metrics.map(([label, value]) => (
              <div key={label}>
                <dt>{label}</dt>
                <dd>
                  {typeof value === "number" ? integer(locale, value) : value}
                </dd>
              </div>
            ))}
          </dl>
          <p className="muted">{t.adminMetricDefinitions}</p>
        </details>
      </section>

      <section
        id="companies"
        className="admin-section"
        aria-labelledby="admin-companies-title"
      >
        <h2 id="admin-companies-title">{t.adminCompanies}</h2>
        <form className="admin-filter" action={`/${locale}/admin#companies`}>
          <label htmlFor="company-filter">{t.filterCompany}</label>
          <input
            id="company-filter"
            name="company"
            maxLength={100}
            defaultValue={filters.company}
          />
          <button className="button secondary" type="submit">
            {t.applyFilter}
          </button>
          {filters.company ? (
            <a href={`/${locale}/admin#companies`}>{t.clearFilter}</a>
          ) : null}
        </form>
        {companies.items.length ? (
          <div
            className="table-scroll"
            role="region"
            tabIndex={0}
            aria-labelledby="admin-companies-title"
          >
            <table>
              <thead>
                <tr>
                  <th>{t.company}</th>
                  <th>{t.providers}</th>
                  <th>{t.sourceCount}</th>
                  <th>{t.jobCount}</th>
                  <th>{t.activeCount}</th>
                  <th>{t.freshness}</th>
                  <th>{t.authorization}</th>
                </tr>
              </thead>
              <tbody>
                {companies.items.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">
                      <bdi>{row.name}</bdi>
                      <small>
                        <bdi>{row.slug}</bdi>
                      </small>
                    </th>
                    <td>
                      <bdi>{row.providers.join(", ") || "—"}</bdi>
                    </td>
                    <td>{integer(locale, row.source_count)}</td>
                    <td>{integer(locale, row.total_jobs)}</td>
                    <td>{integer(locale, row.active_jobs)}</td>
                    <td>{date(locale, row.last_successful_collection_at)}</td>
                    <td>
                      {row.authorization_status === "reference_recorded"
                        ? t.referenceRecorded
                        : t.missing}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="state card">{t.noRows}</p>
        )}
        <Pager
          locale={locale}
          offset={offset}
          hasMore={companies.has_more}
          filters={filters}
          anchor="companies"
        />
      </section>

      <section
        id="sources"
        className="admin-section"
        aria-labelledby="admin-sources-title"
      >
        <h2 id="admin-sources-title">{t.adminSources}</h2>
        <form className="admin-filter" action={`/${locale}/admin#sources`}>
          <label htmlFor="source-company-filter">{t.filterCompany}</label>
          <input
            id="source-company-filter"
            name="company"
            maxLength={100}
            defaultValue={filters.company}
          />
          <label htmlFor="source-provider-filter">{t.filterProvider}</label>
          <select
            id="source-provider-filter"
            name="provider"
            defaultValue={filters.provider}
          >
            <option value="">{t.all}</option>
            {providers.map((value) => (
              <option key={value} value={value}>
                {providerLabels[value]}
              </option>
            ))}
          </select>
          <label htmlFor="source-enabled-filter">{t.filterEnabled}</label>
          <select
            id="source-enabled-filter"
            name="enabled"
            defaultValue={filters.enabled}
          >
            <option value="">{t.all}</option>
            <option value="true">{t.yes}</option>
            <option value="false">{t.no}</option>
          </select>
          <button className="button secondary" type="submit">
            {t.applyFilter}
          </button>
        </form>
        {sources.items.length ? (
          <div
            className="table-scroll"
            role="region"
            tabIndex={0}
            aria-labelledby="admin-sources-title"
          >
            <table>
              <thead>
                <tr>
                  <th>{t.source}</th>
                  <th>{t.company}</th>
                  <th>{t.enabled}</th>
                  <th>{t.lastAttempt}</th>
                  <th>{t.lastComplete}</th>
                  <th>{t.snapshot}</th>
                  <th>{t.revision}</th>
                  <th>{t.authorization}</th>
                </tr>
              </thead>
              <tbody>
                {sources.items.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">
                      <bdi>{row.provider}</bdi>
                      <small>{row.synthetic ? t.demo : t.local}</small>
                    </th>
                    <td>
                      <bdi>{row.company_name}</bdi>
                    </td>
                    <td>{row.enabled ? t.yes : t.no}</td>
                    <td>{date(locale, row.last_attempt_at)}</td>
                    <td>{date(locale, row.last_complete_at)}</td>
                    <td>
                      <bdi>
                        {row.snapshot_status
                          ? `${row.snapshot_status}${row.snapshot_completeness ? ` · ${row.snapshot_completeness}` : ""}`
                          : "—"}
                      </bdi>
                    </td>
                    <td>{integer(locale, row.revision)}</td>
                    <td>
                      {row.authorization_status === "reference_recorded"
                        ? t.referenceRecorded
                        : t.missing}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="state card">{t.noRows}</p>
        )}
        <Pager
          locale={locale}
          offset={offset}
          hasMore={sources.has_more}
          filters={filters}
          anchor="sources"
        />
      </section>

      <section
        id="runs"
        className="admin-section"
        aria-labelledby="admin-runs-title"
      >
        <h2 id="admin-runs-title">{t.adminRuns}</h2>
        <form className="admin-filter" action={`/${locale}/admin#runs`}>
          <label htmlFor="run-company-filter">{t.filterCompany}</label>
          <input
            id="run-company-filter"
            name="company"
            maxLength={100}
            defaultValue={filters.company}
          />
          <label htmlFor="run-provider-filter">{t.filterProvider}</label>
          <select
            id="run-provider-filter"
            name="provider"
            defaultValue={filters.provider}
          >
            <option value="">{t.all}</option>
            {providers.map((value) => (
              <option key={value} value={value}>
                {providerLabels[value]}
              </option>
            ))}
          </select>
          <label htmlFor="run-status-filter">{t.filterStatus}</label>
          <select
            id="run-status-filter"
            name="status"
            defaultValue={filters.status}
          >
            <option value="">{t.all}</option>
            {runStatuses.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
          <button className="button secondary" type="submit">
            {t.applyFilter}
          </button>
        </form>
        {runs.items.length ? (
          <div
            className="table-scroll"
            role="region"
            tabIndex={0}
            aria-labelledby="admin-runs-title"
          >
            <table>
              <thead>
                <tr>
                  <th>{t.company}</th>
                  <th>{t.source}</th>
                  <th>{t.runStatus}</th>
                  <th>{t.started}</th>
                  <th>{t.duration}</th>
                  <th>{t.observed}</th>
                  <th>{t.discovered}</th>
                  <th>{t.updated}</th>
                  <th>{t.lifecycle}</th>
                  <th>{t.diagnostics}</th>
                </tr>
              </thead>
              <tbody>
                {runs.items.map((row) => (
                  <tr key={row.id}>
                    <th scope="row">
                      <bdi>{row.company_slug}</bdi>
                    </th>
                    <td>
                      <bdi>{row.provider}</bdi>
                    </td>
                    <td>
                      <span className="status-pill">
                        {row.status}
                        {row.completeness ? ` · ${row.completeness}` : ""}
                      </span>
                    </td>
                    <td>{date(locale, row.started_at)}</td>
                    <td>
                      {row.duration_ms === null
                        ? "—"
                        : `${integer(locale, row.duration_ms)} ${t.milliseconds}`}
                    </td>
                    <td>
                      {row.observed_count === null
                        ? "—"
                        : integer(locale, row.observed_count)}
                    </td>
                    <td>{integer(locale, row.discovered_events)}</td>
                    <td>{integer(locale, row.updated_events)}</td>
                    <td>{integer(locale, row.lifecycle_events)}</td>
                    <td>
                      <bdi>{row.diagnostics.join(", ") || "—"}</bdi>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="state card">{t.noRows}</p>
        )}
        {overview.recent_runs.length === 0 ? (
          <p className="dataset-note">{t.noAttempts}</p>
        ) : null}
        <Pager
          locale={locale}
          offset={offset}
          hasMore={runs.has_more}
          filters={filters}
          anchor="runs"
        />
      </section>

      <section
        id="quality"
        className="admin-section"
        aria-labelledby="admin-quality-title"
      >
        <h2 id="admin-quality-title">{t.adminQuality}</h2>
        <dl className="metric-grid admin-metrics">
          {[
            [t.missingTitle, quality.missing_title],
            [t.missingLocation, quality.missing_location],
            [t.missingDescription, quality.missing_description],
            [t.missingPostingUrl, quality.missing_posting_url],
            [t.staleJobs, quality.active_suspected_stale],
            [t.canonicalJobs, quality.canonical_jobs],
            [t.sourcePostings, quality.current_source_postings],
            [t.mergedPostings, quality.merged_source_postings],
            [
              t.potentialDuplicates,
              quality.potential_duplicates === null
                ? t.notMeasured
                : quality.potential_duplicates,
            ],
            [
              t.searchEvidence,
              quality.search_evaluation === "not_recorded"
                ? t.notMeasured
                : quality.search_evaluation,
            ],
          ].map(([label, value]) => (
            <div className="card metric" key={label}>
              <dt>{label}</dt>
              <dd>
                {typeof value === "number" ? integer(locale, value) : value}
              </dd>
            </div>
          ))}
        </dl>
      </section>

      <section
        id="anomalies"
        className="admin-section"
        aria-labelledby="admin-anomalies-title"
      >
        <h2 id="admin-anomalies-title">{t.adminAnomalies}</h2>
        {anomalies.items.length ? (
          <div
            className="table-scroll"
            role="region"
            tabIndex={0}
            aria-labelledby="admin-anomalies-title"
          >
            <table>
              <thead>
                <tr>
                  <th>{t.company}</th>
                  <th>{t.source}</th>
                  <th>{t.started}</th>
                  <th>{t.observed}</th>
                  <th>{t.runStatus}</th>
                  <th>{t.blockedClosures}</th>
                  <th>{t.anomalyReview}</th>
                  <th>{t.reviewTime}</th>
                </tr>
              </thead>
              <tbody>
                {anomalies.items.map((row) => (
                  <tr key={row.run_id}>
                    <th scope="row">
                      <bdi>{row.company_slug}</bdi>
                    </th>
                    <td>
                      <bdi>{row.provider}</bdi>
                    </td>
                    <td>{date(locale, row.started_at)}</td>
                    <td>
                      {row.observed_count === null
                        ? "—"
                        : integer(locale, row.observed_count)}
                    </td>
                    <td>
                      <span className="status-pill">{row.status}</span>
                    </td>
                    <td>
                      {row.blocked_lifecycle_changes === null
                        ? t.notMeasured
                        : integer(locale, row.blocked_lifecycle_changes)}
                    </td>
                    <td>{t[row.review_status]}</td>
                    <td>{date(locale, row.reviewed_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="state card">{t.noRows}</p>
        )}
        <Pager
          locale={locale}
          offset={offset}
          hasMore={anomalies.has_more}
          filters={filters}
          anchor="anomalies"
        />
      </section>

      <section
        id="health"
        className="admin-section"
        aria-labelledby="admin-health-title"
      >
        <h2 id="admin-health-title">{t.adminHealth}</h2>
        <dl className="health-grid">
          <div className="card metric">
            <dt>{t.apiHealth}</dt>
            <dd>{t.available}</dd>
          </div>
          <div className="card metric">
            <dt>{t.databaseHealth}</dt>
            <dd>{t.ready}</dd>
          </div>
          <div className="card metric">
            <dt>{t.enabledSources}</dt>
            <dd>{integer(locale, health.enabled_sources)}</dd>
          </div>
          <div className="card metric">
            <dt>{t.staleSources}</dt>
            <dd>{integer(locale, health.stale_enabled_sources)}</dd>
          </div>
          <div className="card metric">
            <dt>{t.freshness}</dt>
            <dd className="health-date">
              {date(locale, health.last_complete_collection_at)}
            </dd>
          </div>
        </dl>
        <p className="dataset-note">{t.providerHealthNote}</p>
      </section>
    </>
  );
}

export default async function Page({
  params,
  searchParams,
}: LocaleParams & { searchParams: SearchParams }) {
  const locale = await readLocale(params);
  const t = strings(locale);
  const search = await searchParams;
  const requestedOffset = Number(
    Array.isArray(search.offset) ? search.offset[0] : (search.offset ?? 0),
  );
  const offset = Number.isSafeInteger(requestedOffset)
    ? Math.max(0, Math.min(1_000_000, requestedOffset))
    : 0;
  const parameter = (name: string) => {
    const value = search[name];
    return (Array.isArray(value) ? value[0] : value) ?? "";
  };
  const providerValue = parameter("provider");
  const provider = providers.includes(
    providerValue as (typeof providers)[number],
  )
    ? providerValue
    : "";
  const statusValue = parameter("status");
  const status = runStatuses.includes(
    statusValue as (typeof runStatuses)[number],
  )
    ? statusValue
    : "";
  const enabledValue = parameter("enabled");
  const enabled =
    enabledValue === "true" || enabledValue === "false" ? enabledValue : "";
  const filters = {
    company: parameter("company").slice(0, 100),
    provider,
    status,
    enabled,
  };
  const hostHeader = (await headers()).get("host") ?? "";
  let localRequest = false;
  try {
    const hostname = new URL(`http://${hostHeader}`).hostname;
    localRequest = ["localhost", "127.0.0.1", "[::1]", "::1"].includes(
      hostname,
    );
  } catch {
    localRequest = false;
  }
  return (
    <Shell locale={locale} section="admin">
      <div className="operations-page" id="overview">
        <ProductHeading title={t.adminTitle} description={t.syntheticAdmin} />
        <AdminContent
          locale={locale}
          offset={offset}
          filters={filters}
          localRequest={localRequest}
        />
      </div>
    </Shell>
  );
}
