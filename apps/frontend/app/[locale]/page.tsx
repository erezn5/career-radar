import {
  ArrowDownRight,
  ArrowUpRight,
  Bookmark,
  CalendarDays,
  ChevronRight,
  Compass,
  Target,
  Trophy,
  MapPin,
  Search,
  Send,
  TrendingUp,
} from "lucide-react";
import Link from "next/link";
import { cache, Suspense } from "react";
import { loadAccount } from "../../lib/account";
import { categories } from "../../lib/contracts";
import { loadOverview } from "../../lib/data";
import { strings } from "../../lib/i18n";
import { applicationStage, pipelineCopy } from "../../lib/pipeline";
import { displayDate, jobsLink, type Locale } from "../../lib/search";
import { readLocale, type LocaleParams } from "../../lib/server-locale";
import {
  loadApplications,
  loadRecommendations,
  loadSaved,
  recommendationsEnabled,
  workspaceEnabled,
} from "../../lib/workspace";
import { CompanyMark } from "../components/company-mark";
import { JobActions } from "../components/job-actions";
import { evidenceText } from "../components/match-evidence";
import { Shell } from "../components/shell";
import { Empty, Failure } from "../components/states";

export const dynamic = "force-dynamic";

function homeCopy(locale: Locale) {
  return locale === "he"
    ? {
        welcome: "המשרה הבאה שלכם מתחילה כאן.",
        intro: "גלו הזדמנויות חדשות ועקבו אחר המועמדויות שלכם במקום אחד.",
        browseAll: "לכל המשרות",
        nextInterview: "להמשך מעקב אחר הראיון",
        review: "לבדיקת ההצעה",
        nextSaved: "לעיון במשרות ששמרתם",
        greeting: "שלום",
        glance: "הקריירה שלכם במבט אחד",
        matches: "משרות שמתאימות לכם",
        matchBasis: "על בסיס הכישורים והניסיון שאישרתם.",
        activeInterview: "מועמדות בשלב ראיון",
      }
    : {
        welcome: "Make your next career move.",
        intro: "Discover new opportunities and keep every application in view.",
        browseAll: "Browse all jobs",
        nextInterview: "Review your interview",
        review: "Review your offer",
        nextSaved: "Review your saved jobs",
        greeting: "Welcome",
        glance: "Your career at a glance",
        matches: "Matching opportunities for you",
        matchBasis:
          "Personalized roles based on your confirmed skills and experience.",
        activeInterview: "In interview",
      };
}

const loadPersonalSignals = cache(() =>
  Promise.all([
    loadSaved().catch(() => null),
    loadApplications(0).catch(() => null),
  ]),
);

async function PersonalSignals({
  locale,
  summary = false,
}: {
  locale: Locale;
  summary?: boolean;
}) {
  const copy = pipelineCopy(locale);
  const home = homeCopy(locale);
  const t = strings(locale);
  const [saved, apps] = await loadPersonalSignals();
  if (!saved || !apps)
    return summary ? null : (
      <p className="card state" role="status">
        {t.workspaceFailure}
      </p>
    );
  const interview = apps.items.filter(({ status }) => status === "interview");
  const offers = apps.items.filter(({ status }) => status === "offer");
  const applied = apps.items.filter(({ status }) => status === "applied");
  const metrics = [
    {
      stage: "saved",
      icon: Bookmark,
      label: t.savedJobs,
      count: saved.items.length,
      more: saved.has_more,
    },
    {
      stage: "applied",
      icon: Send,
      label: t.applicationLabels.applied,
      count: applied.length,
      more: apps.has_more,
    },
    {
      stage: "interview",
      icon: CalendarDays,
      label: t.applicationLabels.interview,
      count: interview.length,
      more: apps.has_more,
    },
    {
      stage: "offer",
      icon: Trophy,
      label: t.applicationLabels.offer,
      count: offers.length,
      more: apps.has_more,
    },
  ] as const;
  const next = offers[0] ?? interview[0] ?? saved.items[0];
  const title = offers.length
    ? home.review
    : interview.length
      ? home.nextInterview
      : home.nextSaved;
  const stage =
    next && ("status" in next ? applicationStage(next.status) : "saved");
  const activeInterview = interview[0];
  return !summary ? (
    <section className="signal-overview" aria-label={home.glance}>
      <div className="signal-grid">
        {metrics.map(({ stage, icon: Icon, label, count, more }) => (
          <Link
            className="signal-tile"
            key={stage}
            data-stage={stage}
            href={`/${locale}/pipeline?stage=${stage}`}
          >
            <Icon size={23} className="signal-icon" aria-hidden="true" />
            <span>
              {label}
              <strong>
                <bdi>
                  {new Intl.NumberFormat(locale).format(count)}
                  {more ? "+" : ""}
                </bdi>
              </strong>
            </span>
          </Link>
        ))}
      </div>
    </section>
  ) : (
    <>
      <section
        className="dashboard-panel dashboard-progress"
        aria-labelledby="dashboard-progress"
      >
        <div className="dashboard-panel-heading">
          <TrendingUp size={21} aria-hidden="true" />
          <h2 id="dashboard-progress">{copy.yourProgress}</h2>
        </div>
        <ul className="dashboard-progress-stages">
          {metrics.map(
            ({ stage: destination, icon: Icon, label, count, more }) => (
              <li
                key={destination}
                data-stage={destination}
                data-populated={count > 0}
              >
                <Link href={`/${locale}/pipeline?stage=${destination}`}>
                  <span className="progress-stage-icon">
                    <Icon size={16} aria-hidden="true" />
                  </span>
                  {label}
                  <span className="sr-only">
                    <bdi>
                      {": "}
                      {count}
                      {more ? "+" : ""}
                    </bdi>
                  </span>
                </Link>
              </li>
            ),
          )}
        </ul>
        {next ? (
          <Link
            className="dashboard-next"
            href={`/${locale}/pipeline?stage=${stage}`}
          >
            <span className="dashboard-next-icon">
              <ArrowDownRight size={19} aria-hidden="true" />
            </span>
            <span>
              <strong>{title}</strong>
              <small>
                <bdi>{next.title ?? next.company ?? t.vacancyUnavailable}</bdi>
              </small>
            </span>
            <ChevronRight
              className="directional"
              size={18}
              aria-hidden="true"
            />
          </Link>
        ) : (
          <p className="dashboard-next muted">{copy.explorePrompt}</p>
        )}
        <Link className="dashboard-cta" href={`/${locale}/pipeline`}>
          {copy.openPipeline}
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </section>
      {activeInterview && (
        <section className="dashboard-panel dashboard-interview">
          <div className="dashboard-panel-heading">
            <CalendarDays size={21} aria-hidden="true" />
            <h2>{home.activeInterview}</h2>
          </div>
          <div className="dashboard-interview-role">
            <CompanyMark company={activeInterview.company} />
            <div>
              <strong>
                <bdi>{activeInterview.title ?? t.vacancyUnavailable}</bdi>
              </strong>
              {activeInterview.company && (
                <p>
                  <bdi>{activeInterview.company}</bdi>
                </p>
              )}
              <p>
                {t.applicationDate} ·{" "}
                <bdi>{displayDate(locale, activeInterview.applied_on)}</bdi>
              </p>
            </div>
          </div>
          <Link
            className="button primary"
            href={`/${locale}/pipeline?stage=interview`}
          >
            {copy.openPipeline}
            <ArrowUpRight size={16} aria-hidden="true" />
          </Link>
        </section>
      )}
    </>
  );
}

async function RecommendedSpotlight({ locale }: { locale: Locale }) {
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const home = homeCopy(locale);
  const page = await loadRecommendations("best").catch(() => null);
  const matches = page && "items" in page ? page.items.slice(0, 3) : [];
  const saved = matches.length
    ? await loadSaved(
        0,
        matches.map((job) => job.posting_id),
      ).catch(() => null)
    : null;
  const needsProfile = page?.state === "profile_needed";
  return (
    <section className="dashboard-panel match-spotlight">
      <div className="dashboard-panel-heading">
        <Target size={24} aria-hidden="true" />
        <div>
          <h2>{home.matches}</h2>
          {matches.length > 0 && <p className="muted">{home.matchBasis}</p>}
        </div>
      </div>
      {matches.length > 0 ? (
        <ul className="dashboard-matches">
          {matches.map((job) => (
            <li className="spotlight-match" key={job.canonical_id}>
              <CompanyMark company={job.company} />
              <div className="spotlight-identity">
                <Link
                  className="spotlight-job"
                  href={jobsLink(locale, {}, job.posting_id) + "#details"}
                >
                  <bdi>{job.title}</bdi>
                </Link>
                <p>
                  <bdi>{job.company}</bdi>
                </p>
                {job.locations[0] && (
                  <p className="dashboard-location">
                    <MapPin size={14} aria-hidden="true" />
                    <bdi>{job.locations[0]}</bdi>
                  </p>
                )}
              </div>
              <div className="spotlight-evidence">
                <span className="spotlight-score product-badge">
                  <Target size={15} aria-hidden="true" />
                  <bdi>{job.score}/100</bdi> {copy.score}
                </span>
                <ul>
                  {job.strengths
                    .filter((item) => item.kind === "skill")
                    .slice(0, 3)
                    .map((item) => {
                      const skill = evidenceText(item, locale);
                      return (
                        <li key={skill.value}>
                          <bdi>{skill.value}</bdi>
                        </li>
                      );
                    })}
                </ul>
              </div>
              {saved && (
                <JobActions
                  locale={locale}
                  postingId={job.posting_id}
                  saved={saved.items.find(
                    (item) => item.canonical_id === job.canonical_id,
                  )}
                  signedIn
                />
              )}
            </li>
          ))}
        </ul>
      ) : (
        <p className="muted">
          {needsProfile ? copy.completeProfile : copy.recommendationPrompt}
        </p>
      )}
      <Link
        className="dashboard-cta"
        href={`/${locale}/${needsProfile ? "career-profile" : "recommended"}`}
      >
        {needsProfile ? t.careerProfile : t.recommended}
        <ChevronRight className="directional" size={15} aria-hidden="true" />
      </Link>
    </section>
  );
}

async function Opportunities({
  locale,
  signedIn,
  canSignIn,
}: {
  locale: Locale;
  signedIn: boolean;
  canSignIn: boolean;
}) {
  const t = strings(locale);
  const copy = pipelineCopy(locale);
  const home = homeCopy(locale);
  const data = await loadOverview().catch(() => null);
  const companies = new Map(
    (data?.companies ?? []).map(({ slug, name }) => [slug, name]),
  );
  return (
    <div className="dashboard-lower">
      <div className="dashboard-primary">
        {signedIn && <PersonalSignals locale={locale} />}
        {signedIn && recommendationsEnabled() && (
          <Suspense
            fallback={<div className="dashboard-skeleton" aria-hidden="true" />}
          >
            <RecommendedSpotlight locale={locale} />
          </Suspense>
        )}
        {!data ? (
          <Failure locale={locale} href={`/${locale}`} />
        ) : (
          <section
            className="dashboard-panel discovery-panel"
            aria-labelledby="dashboard-recent"
          >
            <div className="section-title">
              <h2 id="dashboard-recent">
                <Compass size={20} aria-hidden="true" />
                {t.recent}
              </h2>
              <Link href={jobsLink(locale, { sort: "newest" })}>
                {home.browseAll}
                <ArrowUpRight size={15} aria-hidden="true" />
              </Link>
            </div>
            {data.recent.length > 0 ? (
              <ul className="dashboard-jobs">
                {data.recent.slice(0, 5).map((job) => {
                  const company =
                    companies.get(job.company_slug) ?? job.company_slug;
                  return (
                    <li key={job.canonical_id}>
                      <CompanyMark company={company} />
                      <div>
                        <Link
                          href={
                            jobsLink(locale, {}, job.posting_id) + "#details"
                          }
                        >
                          <bdi>{job.title}</bdi>
                        </Link>
                        <p>
                          <bdi>{company}</bdi>
                        </p>
                        {job.locations[0] && (
                          <p className="dashboard-location">
                            <MapPin size={13} aria-hidden="true" />
                            <bdi>{job.locations[0]}</bdi>
                          </p>
                        )}
                      </div>
                      <time dateTime={job.canonical_discovered_at}>
                        {displayDate(locale, job.canonical_discovered_at, true)}
                      </time>
                    </li>
                  );
                })}
              </ul>
            ) : (
              <Empty locale={locale} />
            )}
          </section>
        )}
      </div>
      <div className="dashboard-support">
        {signedIn && <PersonalSignals locale={locale} summary />}
        {!signedIn && canSignIn && (
          <section className="dashboard-panel pipeline-invite">
            <h2>{copy.title}</h2>
            <p className="muted">{copy.guestPrompt}</p>
            <Link
              className="dashboard-cta"
              href={`/${locale}/sign-in?destination=pipeline`}
            >
              {copy.guestAction}
              <ArrowUpRight size={15} aria-hidden="true" />
            </Link>
          </section>
        )}
        {data && (
          <section className="dashboard-panel category-panel">
            <div className="dashboard-panel-heading">
              <Compass size={19} aria-hidden="true" />
              <h2>{t.categories}</h2>
            </div>
            <ul>
              {categories
                .filter((category) => data.categories[category])
                .map((category) => (
                  <li key={category}>
                    <Link href={jobsLink(locale, { category })}>
                      {t.categoryLabels[category]}
                      <ChevronRight
                        className="directional"
                        size={14}
                        aria-hidden="true"
                      />
                    </Link>
                  </li>
                ))}
            </ul>
          </section>
        )}
      </div>
    </div>
  );
}

export default async function Page({ params }: LocaleParams) {
  const [locale, account] = await Promise.all([
    readLocale(params),
    loadAccount(),
  ]);
  const t = strings(locale);
  const copy = homeCopy(locale);
  const signedIn = Boolean(account.user) && workspaceEnabled();
  return (
    <Shell locale={locale} section="dashboard">
      <div className="discovery-dashboard">
        <section className="dashboard-hero">
          <div className="hero-copy">
            <h1>
              {signedIn && account.user?.display_name ? (
                <>
                  {copy.greeting}, <bdi>{account.user.display_name}</bdi>
                </>
              ) : signedIn ? (
                copy.welcome
              ) : (
                t.welcome
              )}
            </h1>
            <p>{signedIn ? copy.intro : t.intro}</p>
            <form
              action={jobsLink(locale)}
              method="get"
              className="dashboard-search"
            >
              <label className="sr-only" htmlFor="dashboard-search">
                {t.search}
              </label>
              <Search size={19} aria-hidden="true" />
              <input
                id="dashboard-search"
                name="q"
                type="search"
                placeholder={t.placeholder}
                maxLength={120}
              />
              <button className="button" type="submit">
                {t.explore}
                <ArrowUpRight size={16} aria-hidden="true" />
              </button>
            </form>
          </div>
        </section>
        {signedIn && <h2 className="dashboard-section-title">{copy.glance}</h2>}
        <Suspense
          fallback={<div className="dashboard-skeleton" aria-hidden="true" />}
        >
          <Opportunities
            locale={locale}
            signedIn={signedIn}
            canSignIn={account.enabled && workspaceEnabled()}
          />
        </Suspense>
      </div>
    </Shell>
  );
}
