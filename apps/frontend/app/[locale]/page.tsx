import Link from "next/link";
import { Suspense } from "react";
import { loadAccount } from "../../lib/account";
import { categories } from "../../lib/contracts";
import { loadOverview } from "../../lib/data";
import { strings } from "../../lib/i18n";
import { pipelineCopy } from "../../lib/pipeline";
import { jobsLink, type Locale } from "../../lib/search";
import { readLocale, type LocaleParams } from "../../lib/server-locale";
import {
  loadApplications,
  loadRecommendations,
  loadSaved,
  recommendationsEnabled,
  workspaceEnabled,
} from "../../lib/workspace";
import { JobRow } from "../components/job-row";
import { Shell } from "../components/shell";
import { Empty, Failure, Loading } from "../components/states";

export const dynamic = "force-dynamic";

async function PersonalProgress({ locale }: { locale: Locale }) {
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const account = await loadAccount();
  if (!workspaceEnabled()) return null;
  if (!account.user) {
    return account.enabled ? (
      <section className="card home-panel">
        <h2>{copy.title}</h2>
        <p className="muted">{copy.guestPrompt}</p>
        <Link
          className="button secondary"
          href={`/${locale}/sign-in?destination=pipeline`}
        >
          {copy.guestAction}
        </Link>
      </section>
    ) : null;
  }
  const [saved, applications] = await Promise.all([
    loadSaved().catch(() => null),
    loadApplications(0).catch(() => null),
  ]);
  const active = applications?.items.filter(
    (item) => item.status !== "rejected" && item.status !== "withdrawn",
  );
  return (
    <section className="card home-panel">
      <div className="section-title">
        <h2>{copy.yourProgress}</h2>
        <Link href={`/${locale}/pipeline`}>{copy.openPipeline}</Link>
      </div>
      {saved && active && applications ? (
        <>
          <dl className="home-progress">
            <div>
              <dt>{t.savedJobs}</dt>
              <dd>
                {saved.items.length}
                {saved.has_more && "+"}
              </dd>
            </div>
            <div>
              <dt>{t.applicationLabels.interview}</dt>
              <dd>
                {active.filter((entry) => entry.status === "interview").length}
                {applications.has_more && "+"}
              </dd>
            </div>
            <div>
              <dt>{t.applicationLabels.offer}</dt>
              <dd>
                {active.filter((entry) => entry.status === "offer").length}
                {applications.has_more && "+"}
              </dd>
            </div>
          </dl>
          {active.length === 0 && saved.items.length === 0 && (
            <p className="muted">{copy.explorePrompt}</p>
          )}
        </>
      ) : (
        <p className="muted" role="status">
          {t.workspaceFailure}
        </p>
      )}
    </section>
  );
}

async function RecommendedSpotlight({ locale }: { locale: Locale }) {
  if (!recommendationsEnabled() || !(await loadAccount()).user) return null;
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const page = await loadRecommendations("best").catch(() => null);
  const first = page && "items" in page ? page.items[0] : undefined;
  const needsProfile = page?.state === "profile_needed";
  return (
    <section className="card home-panel recommendation-panel">
      <h2>{t.recommended}</h2>
      {first ? (
        <>
          <Link
            className="home-match-title"
            href={jobsLink(locale, {}, first.posting_id) + "#details"}
          >
            <bdi>{first.title}</bdi>
          </Link>
          <span className="tag recommendation-score">
            {copy.score} <bdi>{first.score}/100</bdi>
          </span>
        </>
      ) : (
        <p className="muted">
          {needsProfile ? copy.completeProfile : copy.recommendationPrompt}
        </p>
      )}
      <Link
        href={`/${locale}/${needsProfile ? "career-profile" : "recommended"}`}
      >
        {needsProfile ? t.careerProfile : t.recommended}
      </Link>
    </section>
  );
}

async function Dashboard({ locale }: { locale: Locale }) {
  const t = strings(locale);
  const data = await loadOverview().catch(() => null);
  if (!data) return <Failure locale={locale} href={`/${locale}`} />;
  return (
    <div className="home-content">
      <section className="home-opportunities">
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
      <div className="home-side">
        <Suspense fallback={null}>
          <PersonalProgress locale={locale} />
        </Suspense>
        <Suspense fallback={null}>
          <RecommendedSpotlight locale={locale} />
        </Suspense>
        <section className="card home-panel">
          <h2>{t.categories}</h2>
          <ul className="home-categories">
            {categories
              .filter((category) => data.categories[category])
              .map((category) => (
                <li key={category}>
                  <Link href={jobsLink(locale, { category })}>
                    {t.categoryLabels[category]}
                  </Link>
                </li>
              ))}
          </ul>
        </section>
      </div>
    </div>
  );
}

export default async function Page({ params }: LocaleParams) {
  const locale = await readLocale(params);
  const t = strings(locale);
  return (
    <Shell locale={locale} section="dashboard">
      <section className="home-hero">
        <h1>{t.welcome}</h1>
        <p>{t.intro}</p>
        <form action={jobsLink(locale)} method="get" className="home-search">
          <label className="sr-only" htmlFor="dashboard-search">
            {t.search}
          </label>
          <input
            id="dashboard-search"
            name="q"
            type="search"
            placeholder={t.placeholder}
            maxLength={120}
          />
          <button className="button primary" type="submit">
            {t.explore}
          </button>
        </form>
      </section>
      <p className="dataset-note">{t.syntheticNote}</p>
      <Suspense fallback={<Loading locale={locale} />}>
        <Dashboard locale={locale} />
      </Suspense>
    </Shell>
  );
}
