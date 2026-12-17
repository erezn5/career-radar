import Link from "next/link";
import { CircleUserRound, Settings2 } from "lucide-react";
import { redirect } from "next/navigation";
import { loadAccount } from "../../../lib/account";
import { strings } from "../../../lib/i18n";
import { readLocale, type LocaleParams } from "../../../lib/server-locale";
import { workspaceEnabled } from "../../../lib/workspace";
import { Shell } from "../../components/shell";

export default async function Profile({ params }: LocaleParams) {
  const [locale, account] = await Promise.all([
    readLocale(params),
    loadAccount(),
  ]);
  const t = strings(locale);
  if (!account.user && !account.failed) redirect(`/${locale}/sign-in`);
  return (
    <Shell locale={locale} section="profile">
      <section className="card account-card auth-form">
        <span className="product-heading-icon" aria-hidden="true">
          <CircleUserRound size={24} />
        </span>
        <h1>{t.profile}</h1>
        {account.user ? (
          <>
            {account.user.display_name ? (
              <p>
                <bdi>{account.user.display_name}</bdi>
              </p>
            ) : null}
            <p>
              {account.user.role === "administrator"
                ? t.administrator
                : t.candidateRole}
            </p>
            {workspaceEnabled() && (
              <Link className="auth-link" href={`/${locale}/preferences`}>
                <Settings2 size={16} aria-hidden="true" />
                {t.preferences}
              </Link>
            )}
            {account.user.role === "administrator" &&
            process.env.CAREERRADAR_ADMIN_MODE === "local" ? (
              <Link href={`/${locale}/admin`}>{t.admin}</Link>
            ) : null}
            <form
              method="post"
              action={`${account.origin}/api/v1/auth/sign-out?locale=${locale}`}
            >
              <button className="button secondary" type="submit">
                {t.signOut}
              </button>
            </form>
          </>
        ) : (
          <p role="alert">{t.accountUnavailable}</p>
        )}
      </section>
    </Shell>
  );
}
