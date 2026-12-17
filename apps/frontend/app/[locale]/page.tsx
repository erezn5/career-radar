import {
  ArrowDownRight,
  ArrowUpRight,
  Bookmark,
  CalendarDays,
  ChevronRight,
  Compass,
  Flag,
  Search,
  Send,
  Sparkles,
} from "lucide-react";
import Link from "next/link";
import { Suspense } from "react";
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
      }
    : {
        welcome: "Make your next career move.",
        intro: "Discover new opportunities and keep every application in view.",
        browseAll: "Browse all jobs",
        nextInterview: "Review your interview",
        review: "Review your offer",
        nextSaved: "Review your saved jobs",
      };
}

async function PersonalSignals({ locale }: { locale: Locale }) {
  const copy = pipelineCopy(locale);
  const home = homeCopy(locale);
  const t = strings(locale);
  const [saved, apps] = await Promise.all([
    loadSaved().catch(() => null),
    loadApplications(0).catch(() => null),
  ]);
  if (!saved || !apps)
    return (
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
      icon: Flag,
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
  return (
    <section className="signal-overview" aria-labelledby="dashboard-progress">
      <div className="section-title">
        <h2 id="dashboard-progress">{copy.yourProgress}</h2>
        <Link href={`/${locale}/pipeline`}>
          {copy.openPipeline}
          <ArrowUpRight size={15} aria-hidden="true" />
        </Link>
      </div>
      <div className="signal-grid">
        {metrics.map(({ stage, icon: Icon, label, count, more }) => (
          <Link
            className="signal-tile"
            key={stage}
            data-stage={stage}
            href={`/${locale}/pipeline?stage=${stage}`}
          >
            <Icon size={20} className="signal-icon" aria-hidden="true" />
            <ArrowUpRight
              size={16}
              className="signal-arrow"
              aria-hidden="true"
            />
            <strong>
              <bdi>
                {new Intl.NumberFormat(locale).format(count)}
                {more ? "+" : ""}
              </bdi>
            </strong>
            <span>{label}</span>
          </Link>
        ))}
      </div>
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
          <ChevronRight className="directional" size={18} aria-hidden="true" />
        </Link>
      ) : (
        <p className="dashboard-next muted">{copy.explorePrompt}</p>
      )}
    </section>
  );
}

async function RecommendedSpotlight({ locale }: { locale: Locale }) {
  const copy = pipelineCopy(locale);
  const t = strings(locale);
  const page = await loadRecommendations("best").catch(() => null);
  const first = page && "items" in page ? page.items[0] : undefined;
  const needsProfile = page?.state === "profile_needed";
  const skill = first?.strengths.find((item) => item.kind === "skill");
  return (
    <section className="dashboard-panel match-spotlight">
      <div className="dashboard-panel-heading">
        <span className="spotlight-icon">
          <Sparkles size={18} aria-hidden="true" />
        </span>
        <h2>{t.recommended}</h2>
      </div>
      {first ? (
        <>
          <div className="spotlight-match">
            <div>
              <Link
                className="spotlight-job"
                href={jobsLink(locale, {}, first.posting_id) + "#details"}
              >
                <bdi>{first.title}</bdi>
              </Link>
              <p>
                <bdi>{first.company}</bdi>
              </p>
            </div>
            <div className="spotlight-score">
              <strong>
                <bdi>{first.score}/100</bdi>
              </strong>
              <small>{copy.score}</small>
            </div>
          </div>
          {skill && (
            <p className="spotlight-evidence">
              <Sparkles size={14} aria-hidden="true" />
              {evidenceText(skill, locale).label}{" "}
              <bdi>{evidenceText(skill, locale).value}</bdi>
            </p>
          )}
        </>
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
  if (!data) return <Failure locale={locale} href={`/${locale}`} />;
  const companies = new Map(
    data.companies.map(({ slug, name }) => [slug, name]),
  );
  return (
    <div className="dashboard-lower">
      <section
        className="dashboard-panel discovery-panel"
        aria-labelledby="dashboard-recent"
      >
        <div className="section-title">
          <h2 id="dashboard-recent">{t.recent}</h2>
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
                      href={jobsLink(locale, {}, job.posting_id) + "#details"}
                    >
                      <bdi>{job.title}</bdi>
                    </Link>
                    <p>
                      <bdi>{company}</bdi>
                      {job.locations.length > 0 && (
                        <>
                          {" "}
                          · <bdi>{job.locations[0]}</bdi>
                        </>
                      )}
                    </p>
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
      <div className="dashboard-support">
        {signedIn && recommendationsEnabled() && (
          <Suspense
            fallback={<div className="dashboard-skeleton" aria-hidden="true" />}
          >
            <RecommendedSpotlight locale={locale} />
          </Suspense>
        )}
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
            <h1>{signedIn ? copy.welcome : t.welcome}</h1>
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
        {signedIn && (
          <Suspense
            fallback={<div className="dashboard-skeleton" aria-hidden="true" />}
          >
            <PersonalSignals locale={locale} />
          </Suspense>
        )}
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
