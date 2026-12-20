import Link from "next/link";
import {
  Bookmark,
  Briefcase,
  SlidersHorizontal,
  UserRound,
} from "lucide-react";
import { notFound, redirect } from "next/navigation";
import { Suspense, type ReactNode } from "react";
import { loadAccount } from "../../lib/account";
import type { Vacancy } from "../../lib/contracts";
import { strings } from "../../lib/i18n";
import { jobsLink, type Locale } from "../../lib/search";
import { workspaceEnabled } from "../../lib/workspace";
import { ProductHeading } from "./product-heading";
import { Shell } from "./shell";
import { Loading } from "./states";

type Section =
  "saved" | "applications" | "preferences" | "career-profile" | "recommended";
const sectionIcons = {
  saved: Bookmark,
  applications: Briefcase,
  preferences: SlidersHorizontal,
  "career-profile": UserRound,
  recommended: null,
};

export async function PersonalPage({
  locale,
  section,
  job,
  children,
}: {
  locale: Locale;
  section: Section;
  job?: string;
  children: ReactNode;
}) {
  if (!workspaceEnabled()) notFound();
  const account = await loadAccount();
  const t = strings(locale);
  if (!account.user && !account.failed) {
    redirect(
      `/${locale}/sign-in?destination=${section}${job ? `&job=${job}` : ""}`,
    );
  }
  const sections = [
    ["saved", t.savedJobs],
    ["applications", t.applications],
    ["preferences", t.preferences],
    ["career-profile", t.careerProfile],
    ["recommended", t.recommended],
  ] as const;
  const heading = sections.find(([route]) => route === section)?.[1];
  if (!heading) notFound();
  const Icon = sectionIcons[section];
  const descriptions =
    locale === "he"
      ? {
          saved: "המשרות ששמרתם לעיון ולהמשך מעקב.",
          applications: "עדכנו פרטים על מועמדויות שכבר הגשתם.",
          preferences: "בחרו את סוגי המשרות ומקומות העבודה שמעניינים אתכם.",
          "career-profile":
            "נהלו את הניסיון והכישורים שאתם רוצים להביא לתפקיד הבא.",
          recommended: undefined,
        }
      : {
          saved:
            "Revisit the opportunities you bookmarked and decide what to track.",
          applications: "Manage the details of applications you’ve submitted.",
          preferences:
            "Choose the roles, locations, and working arrangements that suit you.",
          "career-profile":
            "Manage the experience and skills you want to bring to your next role.",
          recommended: undefined,
        };
  return (
    <Shell locale={locale} section={section}>
      <div className="personal-workspace" data-personal-section={section}>
        <ProductHeading
          title={heading}
          description={descriptions[section]}
          icon={Icon && <Icon size={24} />}
        />
        {account.failed ? (
          <WorkspaceFailure locale={locale} href={`/${locale}/${section}`} />
        ) : (
          <Suspense fallback={<Loading locale={locale} />}>{children}</Suspense>
        )}
      </div>
    </Shell>
  );
}

export function WorkspaceFailure({
  locale,
  href,
}: {
  locale: Locale;
  href: string;
}) {
  const t = strings(locale);
  return (
    <section className="card state" role="alert">
      <p>{t.workspaceFailure}</p>
      <a href={href}>{t.retry}</a>
    </section>
  );
}

export function VacancyHeading({
  job,
  locale,
}: {
  job: Vacancy;
  locale: Locale;
}) {
  const t = strings(locale);
  return (
    <>
      <h2>
        {job.availability === "available" ? (
          <Link href={jobsLink(locale, {}, job.posting_id)}>
            <bdi>{job.title}</bdi>
          </Link>
        ) : (
          <bdi>{job.title ?? t.vacancyUnavailable}</bdi>
        )}
      </h2>
      {job.company && (
        <p>
          <bdi>{job.company}</bdi>
        </p>
      )}
      {job.availability !== "available" && job.title && (
        <p className="tag" data-stage="closed">
          {job.availability === "closed"
            ? t.vacancyClosed
            : t.vacancyUnavailable}
        </p>
      )}
    </>
  );
}

export function WorkspacePager({
  locale,
  path,
  offset,
  more,
  status,
}: {
  locale: Locale;
  path: "saved" | "applications";
  offset: number;
  more: boolean;
  status?: string;
}) {
  if (offset === 0 && !more) return null;
  const t = strings(locale);
  const url = (index: number) =>
    `/${locale}/${path}?offset=${index}${status ? `&status=${status}` : ""}`;
  return (
    <nav className="pagination" aria-label={t.pagination}>
      {offset > 0 && (
        <Link className="button secondary" href={url(Math.max(0, offset - 50))}>
          {t.previousPage}
        </Link>
      )}
      {more && (
        <Link className="button secondary" href={url(offset + 50)}>
          {t.next}
        </Link>
      )}
    </nav>
  );
}
