import Link from "next/link";
import { z } from "zod";
import {
  PersonalPage,
  VacancyHeading,
  WorkspaceFailure,
  WorkspacePager,
} from "../../../components/personal-page";
import { WorkspaceForm } from "../../../components/workspace-form";
import {
  applicationStatuses,
  type ApplicationInput,
  type ApplicationStatus,
} from "../../../../lib/contracts";
import { loadPosting } from "../../../../lib/data";
import { strings } from "../../../../lib/i18n";
import { applicationStage, pipelineCopy } from "../../../../lib/pipeline";
import {
  displayDate,
  selectedPosting,
  type Locale,
  type QueryInput,
} from "../../../../lib/search";
import { readLocale, type LocaleParams } from "../../../../lib/server-locale";
import { loadApplications, readOffset } from "../../../../lib/workspace";
import { changeWorkspace } from "../../../../lib/workspace-actions";

function ApplicationForm({
  locale,
  postingId,
  values,
}: {
  locale: Locale;
  postingId: string;
  values?: ApplicationInput;
}) {
  const t = strings(locale);
  return (
    <WorkspaceForm
      locale={locale}
      action={changeWorkspace.bind(null, values ? "edit" : "apply", postingId)}
      label={values ? t.saveChanges : t.trackApplication}
      success={t.workspaceUpdated}
    >
      <label className="field">
        {t.applicationStatus}
        <select name="status" defaultValue={values?.status ?? "applied"}>
          {applicationStatuses.map((status) => (
            <option key={status} value={status}>
              {t.applicationLabels[status]}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        {t.applicationDate}
        <input
          name="applied_on"
          type="date"
          required
          defaultValue={
            values?.applied_on ?? new Date().toISOString().slice(0, 10)
          }
        />
      </label>
      <label className="field">
        {t.applicationNotes}
        <textarea
          name="notes"
          dir="auto"
          rows={3}
          maxLength={2000}
          defaultValue={values?.notes ?? ""}
        />
      </label>
    </WorkspaceForm>
  );
}

async function ApplicationList({
  locale,
  offset,
  status,
  job,
  edit,
}: {
  locale: Locale;
  offset: number;
  status?: ApplicationStatus;
  job?: string;
  edit?: string;
}) {
  const t = strings(locale);
  try {
    const [list, posting] = await Promise.all([
      loadApplications(
        edit ? 0 : offset,
        edit ? undefined : status,
        undefined,
        edit,
      ),
      job && !edit ? loadPosting(job) : null,
    ]);
    return (
      <>
        {job && !list.items.some((item) => item.posting_id === job) && (
          <section className="card workspace-card">
            {posting ? (
              <>
                <h2>
                  <bdi>{posting.title}</bdi>
                </h2>
                <p>
                  <bdi>{posting.company_name}</bdi>
                </p>
                <ApplicationForm locale={locale} postingId={job} />
              </>
            ) : (
              <p role="status">{t.vacancyUnavailable}</p>
            )}
          </section>
        )}
        {edit ? (
          <Link href={`/${locale}/pipeline`}>
            {pipelineCopy(locale).openPipeline}
          </Link>
        ) : (
          <form
            className="workspace-filters"
            method="get"
            action={`/${locale}/applications`}
          >
            <label className="field">
              {t.applicationStatus}
              <select name="status" defaultValue={status ?? ""}>
                <option value="">{t.all}</option>
                {applicationStatuses.map((value) => (
                  <option key={value} value={value}>
                    {t.applicationLabels[value]}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" className="button secondary">
              {t.applyFilters}
            </button>
          </form>
        )}
        {list.items.length ? (
          <ul className="workspace-list">
            {list.items.map((item) => (
              <li key={item.posting_id} className="card workspace-card">
                <VacancyHeading job={item} locale={locale} />
                <p>
                  <span
                    className="tag stage-chip"
                    data-stage={applicationStage(item.status)}
                  >
                    {t.applicationLabels[item.status]}
                  </span>{" "}
                  <time dateTime={item.applied_on}>
                    {displayDate(locale, item.applied_on)}
                  </time>
                </p>
                {item.notes && (
                  <p className="application-note" dir="auto">
                    {item.notes}
                  </p>
                )}
                <details open={edit ? true : undefined}>
                  <summary>{t.applicationEdit}</summary>
                  <ApplicationForm
                    locale={locale}
                    postingId={item.posting_id}
                    values={item}
                  />
                </details>
              </li>
            ))}
          </ul>
        ) : (
          <section className="card state">
            <p>{t.applicationEmpty}</p>
          </section>
        )}
        <WorkspacePager
          locale={locale}
          path="applications"
          offset={offset}
          more={list.has_more}
          status={status}
        />
      </>
    );
  } catch {
    return (
      <WorkspaceFailure
        locale={locale}
        href={`/${locale}/applications${edit ? `?edit=${edit}` : job ? `?job=${job}` : ""}`}
      />
    );
  }
}

export default async function Applications({
  params,
  searchParams,
}: LocaleParams & { searchParams: Promise<QueryInput> }) {
  const [locale, query] = await Promise.all([readLocale(params), searchParams]);
  const job = selectedPosting(query.job);
  const edit = selectedPosting(query.edit);
  const status = z.enum(applicationStatuses).safeParse(query.status).data;
  return (
    <PersonalPage locale={locale} section="applications" job={job}>
      <ApplicationList
        locale={locale}
        job={job}
        offset={readOffset(query.offset)}
        status={status}
        edit={edit}
      />
    </PersonalPage>
  );
}
