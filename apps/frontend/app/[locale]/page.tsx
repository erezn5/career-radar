import Link from "next/link";
import { Suspense } from "react";
import { readLocale, type LocaleParams } from "../../lib/server-locale";
import { JobRow } from "../components/job-row";
import { Shell } from "../components/shell";
import { Empty, Failure, Loading } from "../components/states";
import { loadOverview } from "../../lib/data";
import { strings } from "../../lib/i18n";
import { displayDate, jobsLink, type Locale } from "../../lib/search";
import { categories } from "../../lib/contracts";

export const dynamic = "force-dynamic";
const counts = {
  en: new Intl.NumberFormat("en"),
  he: new Intl.NumberFormat("he"),
};

async function Dashboard({ locale }: { locale: Locale }) {
  const t = strings(locale);
  const data = await loadOverview().catch(() => null);
  if (!data) return <Failure locale={locale} href={`/${locale}`} />;
  const maximum = Math.max(
    1,
    ...data.discovery_activity.map(({ count }) => count),
  );
  const number = counts[locale];
  return (
    <>
      <dl className="metric-grid">
        <div className="card metric">
          <dt>{t.openJobs}</dt>
          <dd>{number.format(data.open_jobs)}</dd>
        </div>
        <div className="card metric">
          <dt>{t.companies}</dt>
          <dd>{number.format(data.companies.length)}</dd>
        </div>
        <div className="card metric">
          <dt>{t.categories}</dt>
          <dd>{number.format(Object.keys(data.categories).length)}</dd>
        </div>
      </dl>
      <div className="dashboard-grid">
        <section className="card panel">
          <h2>{t.categories}</h2>
          <ul className="category-list">
            {categories.map((category) => (
              <li key={category}>
                <Link href={jobsLink(locale, { category })}>
                  <span>{t.categoryLabels[category]}</span>
                  <strong>
                    {number.format(data.categories[category] ?? 0)}
                  </strong>
                </Link>
              </li>
            ))}
          </ul>
        </section>
        <section className="card panel">
          <h2>{t.activity}</h2>
          <p className="muted">{t.activityNote}</p>
          <ul className="chart" aria-label={t.activity}>
            {data.discovery_activity.map(({ date, count }) => (
              <li key={date}>
                <meter
                  value={count}
                  max={maximum}
                  aria-label={displayDate(locale, date)}
                />
                <strong>{number.format(count)}</strong>
                <time dateTime={date}>{displayDate(locale, date, true)}</time>
              </li>
            ))}
          </ul>
        </section>
      </div>
      <section>
        <div className="section-title">
          <h2>{t.recent}</h2>
          <Link href={jobsLink(locale, { sort: "newest" })}>{t.explore}</Link>
        </div>
        {data.recent.length ? (
          <div className="job-list">
            {data.recent.map((job) => (
              <JobRow
                key={job.canonical_id}
                locale={locale}
                job={job}
                company={
                  data.companies.find(({ slug }) => slug === job.company_slug)
                    ?.name
                }
                href={jobsLink(locale, {}, job.posting_id) + "#details"}
              />
            ))}
          </div>
        ) : (
          <Empty locale={locale} />
        )}
      </section>
    </>
  );
}

export default async function Page({ params }: LocaleParams) {
  const locale = await readLocale(params);
  const t = strings(locale);
  return (
    <Shell locale={locale} section="dashboard">
      <section className="hero">
        <div>
          <h1>{t.welcome}</h1>
          <p>{t.intro}</p>
          <Link className="button primary" href={jobsLink(locale)}>
            {t.explore}
          </Link>
        </div>
        <div className="hero-art" aria-hidden="true">
          <i />
          <i />
          <i />
        </div>
      </section>
      <p className="dataset-note">{t.syntheticNote}</p>
      <Suspense fallback={<Loading locale={locale} />}>
        <Dashboard locale={locale} />
      </Suspense>
    </Shell>
  );
}
