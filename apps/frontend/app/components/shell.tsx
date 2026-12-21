import type { ReactNode } from "react";
import { loadAccount } from "../../lib/account";
import { dataMode } from "../../lib/data";
import { pipelineCopy } from "../../lib/pipeline";
import { strings } from "../../lib/i18n";
import { privatePreviewEnabled } from "../../lib/private-preview";
import type { Locale } from "../../lib/search";
import { recommendationsEnabled, workspaceEnabled } from "../../lib/workspace";
import { ProductFrame, type Destination } from "./product-frame";

type Section = Destination["id"] | "profile" | "sign-in" | "applications";

export async function Shell({
  locale,
  section,
  alternate,
  children,
}: {
  locale: Locale;
  section: Section;
  alternate?: string;
  children: ReactNode;
}) {
  const t = strings(locale);
  const other = locale === "en" ? "he" : "en";
  const dashboard = locale === "he" ? "לוח הבית" : "Dashboard";
  const discovery = locale === "he" ? t.jobs : "Discover Jobs";
  const admin = section === "admin";
  const account = await loadAccount();
  const enabled = workspaceEnabled() && account.enabled;
  const adminAccess =
    account.user?.role === "administrator" &&
    process.env.CAREERRADAR_ADMIN_MODE === "local";
  function entry(id: Destination["id"], label: string) {
    return {
      id,
      label,
      href: id === "dashboard" ? `/${locale}` : `/${locale}/${id}`,
      active:
        section === id || (id === "pipeline" && section === "applications"),
    };
  }
  const main = admin
    ? adminAccess
      ? (
          [
            ["overview", t.adminOverview],
            ["sources", t.adminSources],
            ["companies", t.adminCompanies],
            ["runs", t.adminRuns],
            ["quality", t.adminQuality],
            ["anomalies", t.adminAnomalies],
            ["health", t.adminHealth],
          ] as const
        ).map(([key, label]) => ({
          id: `admin-${key}` as const,
          label,
          href: `#${key}`,
          active: false,
        }))
      : [entry("dashboard", t.candidate)]
    : [entry("dashboard", dashboard), entry("jobs", discovery)];
  if (!admin && account.user && recommendationsEnabled())
    main.push(entry("recommended", t.recommended));
  const workspace =
    !admin && enabled ? [entry("pipeline", pipelineCopy(locale).title)] : [];
  if (!admin && enabled && account.user)
    workspace.push(
      entry("saved", t.savedJobs),
      entry("career-profile", t.careerProfile),
      entry("preferences", t.preferences),
    );
  const administration = adminAccess
    ? admin
      ? entry("dashboard", t.candidate)
      : entry("admin", locale === "he" ? t.admin : "Admin Console")
    : undefined;
  const label =
    [...main, ...workspace].find((item) => item.active)?.label ??
    (section === "admin"
      ? t.admin
      : section === "sign-in"
        ? t.signIn
        : section === "profile"
          ? t.profile
          : t.workspace);
  return (
    <ProductFrame
      locale={locale}
      main={main}
      workspace={workspace}
      administration={administration}
      label={label}
      language={
        alternate ?? `/${other}${section === "dashboard" ? "" : `/${section}`}`
      }
      environment={
        admin || privatePreviewEnabled() || dataMode() === "synthetic"
          ? t.demo
          : t.local
      }
      account={{
        enabled: account.enabled,
        signedIn: Boolean(account.user),
        name: account.user?.display_name ?? undefined,
        active: section === "profile",
      }}
      admin={admin}
      pipeline={section === "pipeline"}
    >
      {children}
    </ProductFrame>
  );
}
