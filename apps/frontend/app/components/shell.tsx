import Link from "next/link";
import type { ReactNode } from "react";
import { loadAccount } from "../../lib/account";
import { dataMode } from "../../lib/data";
import { workspaceEnabled } from "../../lib/workspace";
import { pipelineCopy } from "../../lib/pipeline";
import { strings } from "../../lib/i18n";
import type { Locale } from "../../lib/search";

export async function Shell({
  locale,
  section,
  alternate,
  children,
}: {
  locale: Locale;
  section:
    | "dashboard"
    | "jobs"
    | "admin"
    | "profile"
    | "sign-in"
    | "saved"
    | "applications"
    | "pipeline"
    | "preferences"
    | "career-profile"
    | "recommended";
  alternate?: string;
  children: ReactNode;
}) {
  const t = strings(locale);
  const other = locale === "en" ? "he" : "en";
  const suffix = section === "dashboard" ? "" : `/${section}`;
  const admin = section === "admin";
  const account = await loadAccount();
  const pipeline = ["pipeline", "saved", "applications"].includes(section);
  return (
    <div className={admin ? "workspace admin-workspace" : "workspace"}>
      <a className="skip" href="#content">
        {t.skip}
      </a>
      <header className="masthead">
        <div className="masthead-inner">
          <Link className="brand" href={`/${locale}`} aria-label="CareerRadar">
            <span className="radar" aria-hidden="true" />
            <bdi>CareerRadar</bdi>
          </Link>
          <nav className="main-nav" aria-label={t.nav}>
            {admin ? (
              <Link href={`/${locale}`}>{t.candidate}</Link>
            ) : (
              <>
                <Link
                  aria-current={section === "dashboard" ? "page" : undefined}
                  href={`/${locale}`}
                >
                  {t.dashboard}
                </Link>
                <Link
                  aria-current={section === "jobs" ? "page" : undefined}
                  href={`/${locale}/jobs`}
                >
                  {t.jobs}
                </Link>
              </>
            )}
            {!admin && account.user && workspaceEnabled() ? (
              <Link
                href={`/${locale}/pipeline`}
                aria-current={pipeline ? "page" : undefined}
              >
                {pipelineCopy(locale).title}
              </Link>
            ) : null}
            {account.enabled ? (
              <Link
                href={`/${locale}/${account.user ? "profile" : "sign-in"}`}
                aria-current={
                  section === (account.user ? "profile" : "sign-in")
                    ? "page"
                    : undefined
                }
              >
                {account.user ? t.profile : t.signIn}
              </Link>
            ) : null}
          </nav>
          <div className="masthead-side">
            <span className="environment">
              <i aria-hidden="true" />
              {admin || dataMode() === "synthetic" ? t.demo : t.local}
            </span>
            <Link
              className="language"
              href={alternate ?? `/${other}${suffix}`}
              hrefLang={other}
              lang={other}
            >
              {t.language}
            </Link>
          </div>
        </div>
      </header>
      <main className="canvas" id="content" tabIndex={-1}>
        {children}
      </main>
      <footer className="footer">
        <bdi>CareerRadar</bdi>
        {(admin || account.user?.role === "administrator") && (
          <Link href={`/${locale}/${admin ? "jobs" : "admin"}`}>
            {admin ? t.jobs : t.admin}
          </Link>
        )}
      </footer>
    </div>
  );
}
