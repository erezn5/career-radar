import Link from "next/link";
import { redirect } from "next/navigation";
import { loadAccount } from "../../../lib/account";
import { strings } from "../../../lib/i18n";
import { readLocale, type LocaleParams } from "../../../lib/server-locale";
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
  const destination = query.destination === "admin" ? "admin" : "profile";
  const alternate = locale === "en" ? "he" : "en";
  if (account.user) redirect(`/${locale}/${destination}`);
  return (
    <Shell
      locale={locale}
      section="sign-in"
      alternate={`/${alternate}/sign-in?destination=${destination}`}
    >
      <section className="card state account-card">
        <h1>{t.signIn}</h1>
        {query.status === "failed" ? (
          <p role="alert">{t.signInFailed}</p>
        ) : null}
        {account.enabled && account.origin ? (
          <form
            method="post"
            action={`${account.origin}/api/v1/auth/sign-in?locale=${locale}&destination=${destination}`}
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
