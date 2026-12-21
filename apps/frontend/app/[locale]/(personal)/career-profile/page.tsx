import { CareerProfileForm } from "../../../components/career-profile-form";
import {
  PersonalPage,
  WorkspaceFailure,
} from "../../../components/personal-page";
import type { Locale } from "../../../../lib/search";
import { privatePreviewEnabled } from "../../../../lib/private-preview";
import { readLocale, type LocaleParams } from "../../../../lib/server-locale";
import { loadCareerProfile } from "../../../../lib/workspace";

async function CareerProfileContent({ locale }: { locale: Locale }) {
  try {
    const initial = await loadCareerProfile();
    return (
      <CareerProfileForm
        locale={locale}
        initial={initial}
        canUpload={!privatePreviewEnabled()}
      />
    );
  } catch {
    return (
      <WorkspaceFailure locale={locale} href={`/${locale}/career-profile`} />
    );
  }
}

export default async function CareerProfilePage({ params }: LocaleParams) {
  const locale = await readLocale(params);
  return (
    <PersonalPage locale={locale} section="career-profile">
      <CareerProfileContent locale={locale} />
    </PersonalPage>
  );
}
