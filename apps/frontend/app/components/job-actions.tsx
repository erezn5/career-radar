import Link from "next/link";
import { Bookmark, BookmarkCheck } from "lucide-react";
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
  iconOnly = false,
}: {
  locale: Locale;
  postingId: string;
  saved?: SavedVacancy;
  signedIn: boolean;
  detail?: boolean;
  iconOnly?: boolean;
}) {
  const t = strings(locale);
  const Icon = saved ? BookmarkCheck : Bookmark;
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
          icon={
            iconOnly || detail ? (
              <Icon size={17} aria-hidden="true" />
            ) : undefined
          }
          iconOnly={iconOnly}
        />
      ) : (
        <Link
          className={`button secondary${iconOnly ? " bookmark-action" : ""}`}
          href={`/${locale}/sign-in?destination=jobs&job=${postingId}`}
        >
          {(iconOnly || detail) && <Bookmark size={17} aria-hidden="true" />}
          <span className={iconOnly ? "sr-only" : undefined}>{t.saveJob}</span>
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
