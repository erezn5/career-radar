import Link from "next/link";
import { ArrowUpRight, CircleHelp, MapPin, Target } from "lucide-react";
import type { CSSProperties } from "react";
import { notFound, redirect } from "next/navigation";
import { JobActions } from "../../../components/job-actions";
import { CompanyMark } from "../../../components/company-mark";
import {
  EvidenceGroup,
  evidenceText,
} from "../../../components/match-evidence";
import {
  PersonalPage,
  WorkspaceFailure,
} from "../../../components/personal-page";
import type { RecommendationPage } from "../../../../lib/contracts";
import { strings } from "../../../../lib/i18n";
import { matchCopy } from "../../../../lib/match-copy";
import { jobsLink, type Locale } from "../../../../lib/search";
import { readLocale, type LocaleParams } from "../../../../lib/server-locale";
import {
  loadRecommendations,
  loadSaved,
  recommendationsEnabled,
} from "../../../../lib/workspace";

const english = {
  best: "Best matches",
  newest: "Recently discovered",
  details: "Why this matches",
  score: "Compatibility",
  unknown: "Check this requirement",
  direct: "Direct role experience",
  transferable: "Transferable experience",
  category: "Related professional area",
  profileNeeded:
    "Tell us about a role and the skills or experience you used to get recommendations.",
  noMatches:
    "No strong matches appeared in the jobs reviewed. You can update your profile or browse all jobs.",
  changed:
    "Your recommendations changed. Start again to see the latest results.",
  edit: "Edit career profile",
  browse: "Browse all jobs",
  more: "Next recommendations",
  basis: "Based on your confirmed career profile",
  hero: "Your next career moves, in focus",
  intro: "Explore roles that align with your confirmed experience and skills.",
  viewJob: "View job details",
};
const hebrew: typeof english = {
  best: "ההתאמות הטובות ביותר",
  newest: "משרות שהתגלו לאחרונה",
  details: "למה המשרה מתאימה",
  score: "התאמה",
  unknown: "דרישה שכדאי לבדוק",
  direct: "ניסיון ישיר בתפקיד דומה",
  transferable: "ניסיון רלוונטי מתפקיד אחר",
  category: "תחום מקצועי קשור",
  profileNeeded:
    "כדי לקבל המלצות, הוסיפו לפרופיל תפקיד ואת הכישורים או הניסיון שרכשתם בו.",
  noMatches:
    "במשרות שנבדקו לא נמצאו התאמות חזקות. אפשר לעדכן את הפרופיל או לעיין בכל המשרות.",
  changed: "ההמלצות השתנו. התחילו מחדש כדי לראות את התוצאות העדכניות.",
  edit: "עריכת הפרופיל המקצועי",
  browse: "לכל המשרות",
  more: "המלצות נוספות",
  basis: "על בסיס הפרופיל המקצועי שאישרתם",
  hero: "המשרות שמתאימות לצעד הבא שלכם",
  intro: "גלו תפקידים שמתאימים לניסיון ולכישורים שאישרתם.",
  viewJob: "לפרטי המשרה",
};

export const dynamic = "force-dynamic";

function EvidenceSummary({
  evidence,
  locale,
}: {
  evidence: RecommendationPage["items"][number]["strengths"][number];
  locale: Locale;
}) {
  const { label, value } = evidenceText(evidence, locale);
  return (
    <>
      {label}
      {value && (
        <>
          {" "}
          <bdi>{value}</bdi>
        </>
      )}
    </>
  );
}

async function RecommendedJobs({
  locale,
  sort,
  cursor,
}: {
  locale: Locale;
  sort: "best" | "newest";
  cursor?: string;
}) {
  const copy = locale === "he" ? hebrew : english;
  const match = matchCopy(locale);
  const t = strings(locale);
  const date = new Intl.DateTimeFormat(locale, {
    dateStyle: "medium",
    timeZone: "UTC",
  });
  const root = `/${locale}/recommended`;
  const list = (order: string, next?: string) =>
    `${root}?${new URLSearchParams({ sort: order, ...(next ? { cursor: next } : {}) })}`;

  const page = await loadRecommendations(sort, cursor).catch(() => null);
  if (page?.state === "expired")
    redirect(`/${locale}/sign-in?destination=recommended`);
  if (!page) return <WorkspaceFailure locale={locale} href={list(sort)} />;
  if (page.state === "changed") {
    return (
      <div className="card state" role="status">
        <p>{copy.changed}</p>
        <Link href={list(sort)} prefetch={false}>
          {t.first}
        </Link>
      </div>
    );
  }
  const saves = page.items.length
    ? await loadSaved(
        0,
        page.items.map((item) => item.posting_id),
      ).catch(() => null)
    : { items: [] };
  if (!saves)
    return <WorkspaceFailure locale={locale} href={list(sort, cursor)} />;

  return (
    <>
      {page.items.length > 0 && (
        <>
          <p className="recommendation-basis">
            <Target size={20} aria-hidden="true" />
            {copy.basis}
          </p>
          <section className="recommendation-hero">
            <h2>{copy.hero}</h2>
            <p>{copy.intro}</p>
          </section>
        </>
      )}
      <nav className="segmented recommendation-sort" aria-label={t.sort}>
        {(["best", "newest"] as const).map((value) => (
          <Link
            key={value}
            href={list(value)}
            prefetch={false}
            aria-current={sort === value ? "page" : undefined}
          >
            {copy[value]}
          </Link>
        ))}
      </nav>
      {page.items.length === 0 ? (
        <div className="card state">
          <p>
            {page.state === "profile_needed"
              ? copy.profileNeeded
              : copy.noMatches}
          </p>
          <div className="job-actions">
            <Link
              className="button secondary"
              href={`/${locale}/career-profile`}
            >
              {copy.edit}
            </Link>
            <Link href={`/${locale}/jobs`}>{copy.browse}</Link>
          </div>
        </div>
      ) : (
        <ul className="workspace-list recommendation-grid">
          {page.items.map((item) => {
            const summary =
              item.strengths.find((evidence) => evidence.kind === "skill") ??
              item.strengths[0];
            const role = item.strengths.find(
              (evidence) => evidence.kind === "role",
            );
            const roleLabel =
              role?.value === "related_role"
                ? copy.transferable
                : role?.references.includes("profile.labels.categories")
                  ? copy.category
                  : role?.references.some((reference) =>
                        reference.startsWith("profile.roles."),
                      )
                    ? copy.direct
                    : undefined;
            const url = jobsLink(locale, {}, item.posting_id) + "#details";
            const skills = [
              ...new Set(
                item.strengths
                  .filter(({ kind }) => kind === "skill")
                  .map((skill) => evidenceText(skill, locale).value),
              ),
            ]
              .filter(Boolean)
              .slice(0, 3);
            return (
              <li
                key={item.canonical_id}
                className="card workspace-card recommendation-card"
              >
                <header className="recommendation-heading">
                  <CompanyMark company={item.company} />
                  <div>
                    <p>
                      <bdi>{item.company}</bdi>
                    </p>
                    <h2>
                      <Link href={url}>
                        <bdi>{item.title}</bdi>
                      </Link>
                    </h2>
                    {item.locations.length > 0 && (
                      <div className="job-row-meta">
                        <span>
                          <MapPin size={15} aria-hidden="true" />
                          <bdi>{item.locations.join(" · ")}</bdi>
                        </span>
                      </div>
                    )}
                  </div>
                  <div
                    className="recommendation-ring"
                    style={{ "--score": `${item.score}%` } as CSSProperties}
                  >
                    <span>{copy.score}</span>{" "}
                    <strong>
                      <bdi>{item.score}/100</bdi>
                    </strong>
                  </div>
                </header>
                {skills.length > 0 && (
                  <ul className="recommendation-skills">
                    {skills.map((skill) => (
                      <li key={skill}>
                        <bdi>{skill}</bdi>
                      </li>
                    ))}
                  </ul>
                )}
                {roleLabel && (
                  <p className="recommendation-role">{roleLabel}</p>
                )}
                {summary && (
                  <p>
                    {match.strengths}
                    {" · "}
                    <EvidenceSummary evidence={summary} locale={locale} />
                  </p>
                )}
                {item.unknown_requirements[0] && (
                  <p className="recommendation-unknown">
                    <CircleHelp size={17} aria-hidden="true" />
                    <span>
                      {copy.unknown}
                      {" · "}
                      <EvidenceSummary
                        evidence={item.unknown_requirements[0]}
                        locale={locale}
                      />
                    </span>
                  </p>
                )}
                <details className="recommendation-evidence">
                  <summary>{copy.details}</summary>
                  <p className="muted">
                    {t.firstSeen} ·{" "}
                    <time dateTime={item.discovered_at}>
                      {date.format(new Date(item.discovered_at))}
                    </time>
                  </p>
                  <EvidenceGroup
                    title={match.strengths}
                    locale={locale}
                    items={item.strengths}
                  />
                  <EvidenceGroup
                    title={match.unknowns}
                    locale={locale}
                    items={item.unknown_requirements}
                  />
                </details>
                <div className="recommendation-actions">
                  <JobActions
                    locale={locale}
                    postingId={item.posting_id}
                    saved={saves.items.find(
                      (saved) => saved.canonical_id === item.canonical_id,
                    )}
                    signedIn
                    detail
                  />
                  <Link className="button primary" href={url}>
                    {copy.viewJob}
                    <ArrowUpRight
                      className="directional"
                      size={16}
                      aria-hidden="true"
                    />
                  </Link>
                </div>
              </li>
            );
          })}
        </ul>
      )}
      {(cursor || page.next_cursor) && (
        <nav className="pagination" aria-label={t.pagination}>
          {cursor && (
            <Link href={list(sort)} prefetch={false}>
              {t.first}
            </Link>
          )}
          {page.next_cursor && (
            <Link
              className="button secondary"
              href={list(sort, page.next_cursor)}
              prefetch={false}
            >
              {copy.more}
            </Link>
          )}
        </nav>
      )}
    </>
  );
}

export default async function Recommended({
  params,
  searchParams,
}: LocaleParams & {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  if (!recommendationsEnabled()) notFound();
  const [locale, query] = await Promise.all([readLocale(params), searchParams]);
  const sort = query.sort === "newest" ? "newest" : "best";
  const cursor =
    typeof query.cursor === "string" &&
    /^\d{1,3}\.[a-f0-9]{32}$/.test(query.cursor)
      ? query.cursor
      : undefined;
  return (
    <PersonalPage locale={locale} section="recommended">
      <RecommendedJobs locale={locale} sort={sort} cursor={cursor} />
    </PersonalPage>
  );
}
