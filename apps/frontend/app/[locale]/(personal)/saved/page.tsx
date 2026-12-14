import Link from "next/link";
import {
  PersonalPage,
  VacancyHeading,
  WorkspaceFailure,
  WorkspacePager,
} from "../../../components/personal-page";
import { WorkspaceForm } from "../../../components/workspace-form";
import { strings } from "../../../../lib/i18n";
import type { Locale, QueryInput } from "../../../../lib/search";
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
          <ul className="workspace-list">
            {saved.items.map((job) => (
              <li key={job.posting_id} className="card workspace-card">
                <VacancyHeading job={job} locale={locale} />
                <WorkspaceForm
                  locale={locale}
                  action={changeWorkspace.bind(null, "remove", job.posting_id)}
                  label={t.unsaveJob}
                  success={t.savedUpdated}
                  compact
                />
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
