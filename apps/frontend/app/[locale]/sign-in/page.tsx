import Link from "next/link";
import { redirect } from "next/navigation";
import { loadAccount } from "../../../lib/account";
import { strings } from "../../../lib/i18n";
import { readLocale, type LocaleParams } from "../../../lib/server-locale";
import { selectedPosting } from "../../../lib/search";
import {
  recommendationsEnabled,
  workspaceEnabled,
} from "../../../lib/workspace";
import { Shell } from "../../components/shell";

export default async function SignIn({
  params,
  searchParams,
}: LocaleParams & {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const [locale, query, account] = await Promise.all([
    readLocale(params),
    searchParams,
    loadAccount(),
  ]);
  const t = strings(locale);
  const requested = query.destination;
  const personalDestination =
    requested === "jobs" ||
    requested === "saved" ||
    requested === "applications" ||
    requested === "preferences" ||
    requested === "career-profile" ||
    requested === "pipeline" ||
    (requested === "recommended" && recommendationsEnabled());
  const destination =
    requested === "admin" || (personalDestination && workspaceEnabled())
      ? requested
      : "profile";
  const job =
    destination === "jobs" || destination === "applications"
      ? selectedPosting(query.job)
      : undefined;
  const actionQuery = new URLSearchParams({ destination });
  if (job) actionQuery.set("job", job);
  const target = `/${locale}/${destination}${job ? `?job=${job}` : ""}`;
  const alternate = locale === "en" ? "he" : "en";
  if (account.user) redirect(target);
  return (
    <Shell
      locale={locale}
      section="sign-in"
      alternate={`/${alternate}/sign-in?${actionQuery}`}
    >
      <section className="card state account-card">
        <h1>{t.signIn}</h1>
        {query.status === "failed" ? (
          <p role="alert">{t.signInFailed}</p>
        ) : null}
        {account.enabled && account.origin ? (
          <form
            method="post"
            action={`${account.origin}/api/v1/auth/sign-in?locale=${locale}&${actionQuery}`}
          >
            <button className="button primary" type="submit">
              {t.signInGoogle}
            </button>
          </form>
        ) : (
          <p role="alert">
            {account.failed ? t.accountUnavailable : t.signInDisabled}
          </p>
        )}
        <Link href={`/${locale}/jobs`}>{t.browseAsGuest}</Link>
      </section>
    </Shell>
  );
}
