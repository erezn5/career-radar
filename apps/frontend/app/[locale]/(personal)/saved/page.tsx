import Link from "next/link";
import { CalendarDays, MapPin } from "lucide-react";
import { CompanyMark } from "../../../components/company-mark";
import {
  PersonalPage,
  VacancyHeading,
  WorkspaceFailure,
  WorkspacePager,
} from "../../../components/personal-page";
import { WorkspaceForm } from "../../../components/workspace-form";
import { strings } from "../../../../lib/i18n";
import {
  displayDate,
  type Locale,
  type QueryInput,
} from "../../../../lib/search";
import { readLocale, type LocaleParams } from "../../../../lib/server-locale";
import { loadSaved, readOffset } from "../../../../lib/workspace";
import { changeWorkspace } from "../../../../lib/workspace-actions";

async function SavedList({
  locale,
  offset,
}: {
  locale: Locale;
  offset: number;
}) {
  const t = strings(locale);
  try {
    const saved = await loadSaved(offset);
    return (
      <>
        {saved.items.length ? (
          <ul className="workspace-list saved-list">
            {saved.items.map((job) => (
              <li key={job.posting_id} className="card workspace-card">
                <CompanyMark company={job.company} />
                <div className="saved-role">
                  <VacancyHeading job={job} locale={locale} />
                  <div className="job-row-meta">
                    {job.locations[0] && (
                      <span>
                        <MapPin size={15} aria-hidden="true" />
                        <bdi>{job.locations[0]}</bdi>
                      </span>
                    )}
                    <time dateTime={job.saved_at}>
                      <CalendarDays size={15} aria-hidden="true" />
                      {displayDate(locale, job.saved_at)}
                    </time>
                  </div>
                </div>
                <div className="saved-actions">
                  <WorkspaceForm
                    locale={locale}
                    action={changeWorkspace.bind(
                      null,
                      "remove",
                      job.posting_id,
                    )}
                    label={t.unsaveJob}
                    success={t.savedUpdated}
                    compact
                  />
                  {job.availability === "available" && (
                    <Link
                      className="button secondary"
                      href={`/${locale}/applications?job=${job.posting_id}`}
                    >
                      {t.trackApplication}
                    </Link>
                  )}
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <section className="card state">
            <p>{t.savedEmpty}</p>
            <Link href={`/${locale}/jobs`}>{t.explore}</Link>
          </section>
        )}
        <WorkspacePager
          locale={locale}
          path="saved"
          offset={offset}
          more={saved.has_more}
        />
      </>
    );
  } catch {
    return <WorkspaceFailure locale={locale} href={`/${locale}/saved`} />;
  }
}

export default async function Saved({
  params,
  searchParams,
}: LocaleParams & { searchParams: Promise<QueryInput> }) {
  const [locale, query] = await Promise.all([readLocale(params), searchParams]);
  return (
    <PersonalPage locale={locale} section="saved">
      <SavedList locale={locale} offset={readOffset(query.offset)} />
    </PersonalPage>
  );
}
