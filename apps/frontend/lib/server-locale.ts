import { notFound } from "next/navigation";
import { isLocale, type Locale } from "./search";

export type LocaleParams = { params: Promise<{ locale: string }> };
export async function readLocale(
  params: LocaleParams["params"],
): Promise<Locale> {
  const { locale } = await params;
  if (!isLocale(locale)) notFound();
  return locale;
}
