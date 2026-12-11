import Link from "next/link";
import { strings } from "../../lib/i18n";
import type { Locale } from "../../lib/search";

export function Loading({ locale }: { locale: Locale }) {
  return (
    <div className="state card" role="status">
      <span className="spinner" aria-hidden="true" />
      {strings(locale).loading}
    </div>
  );
}

export function Failure({
  locale,
  href,
  reason = "unavailable",
}: {
  locale: Locale;
  href: string;
  reason?: "unavailable" | "expired" | "invalidDates";
}) {
  const t = strings(locale);
  return (
    <div className="state card" role="alert">
      <h2>{t.error}</h2>
      <p>{reason === "unavailable" ? t.errorBody : t[reason]}</p>
      {reason === "unavailable" ? (
        <a className="button secondary" href={href}>
          {t.retry}
        </a>
      ) : (
        <Link className="button secondary" href={href}>
          {t.first}
        </Link>
      )}
    </div>
  );
}

export function Empty({ locale }: { locale: Locale }) {
  const t = strings(locale);
  return (
    <div className="state card">
      <h2>{t.noJobs}</h2>
      <p>{t.noJobsBody}</p>
    </div>
  );
}
