import Link from "next/link";
import type { SavedVacancy } from "../../lib/contracts";
import { strings } from "../../lib/i18n";
import type { Locale } from "../../lib/search";
import { changeWorkspace } from "../../lib/workspace-actions";
import { WorkspaceForm } from "./workspace-form";

export function JobActions({
  locale,
  postingId,
  saved,
  signedIn,
  detail = false,
}: {
  locale: Locale;
  postingId: string;
  saved?: SavedVacancy;
  signedIn: boolean;
  detail?: boolean;
}) {
  const t = strings(locale);
  return (
    <div className="job-actions">
      {signedIn ? (
        <WorkspaceForm
          locale={locale}
          action={changeWorkspace.bind(
            null,
            saved ? "remove-opportunity" : "save",
            postingId,
          )}
          label={saved ? t.unsaveJob : t.saveJob}
          success={t.savedUpdated}
          compact
        />
      ) : (
        <Link
          className="button secondary"
          href={`/${locale}/sign-in?destination=jobs&job=${postingId}`}
        >
          {t.saveJob}
        </Link>
      )}
      {detail ? (
        <Link
          className="button secondary"
          href={
            signedIn
              ? `/${locale}/applications?job=${postingId}`
              : `/${locale}/sign-in?destination=applications&job=${postingId}`
          }
        >
          {t.trackApplication}
        </Link>
      ) : null}
    </div>
  );
}
