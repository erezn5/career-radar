import type { Metadata } from "next";
import type { ReactNode } from "react";
import { strings } from "../../lib/i18n";
import { privatePreviewEnabled } from "../../lib/private-preview";
import { readLocale, type LocaleParams } from "../../lib/server-locale";
import "../styles.css";
import "../product.css";
import "../workspace-design.css";

export async function generateMetadata({
  params,
}: LocaleParams): Promise<Metadata> {
  const locale = await readLocale(params);
  return {
    title: `CareerRadar · ${strings(locale).candidate}`,
    description: strings(locale).syntheticNote,
  };
}

export default async function Layout({
  params,
  children,
}: LocaleParams & { children: ReactNode }) {
  const locale = await readLocale(params);
  return (
    <html lang={locale} dir={locale === "he" ? "rtl" : "ltr"}>
      <body>
        {privatePreviewEnabled() && (
          <p className="private-preview-notice">
            {locale === "he"
              ? "תצוגה מקדימה פרטית עם נתונים לדוגמה. אין להזין מידע אישי."
              : "Private preview with synthetic data. Use fictional information only."}
          </p>
        )}
        {children}
      </body>
    </html>
  );
}
