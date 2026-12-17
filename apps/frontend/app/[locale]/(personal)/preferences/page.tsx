import { WorkspaceForm } from "../../../components/workspace-form";
import {
  PersonalPage,
  WorkspaceFailure,
} from "../../../components/personal-page";
import { strings } from "../../../../lib/i18n";
import { choices, type Locale } from "../../../../lib/search";
import { readLocale, type LocaleParams } from "../../../../lib/server-locale";
import { loadPreferences } from "../../../../lib/workspace";
import { changeWorkspace } from "../../../../lib/workspace-actions";

async function PreferenceForm({ locale }: { locale: Locale }) {
  const t = strings(locale);
  try {
    const saved = await loadPreferences();
    const groups = [
      [
        "categories",
        t.category,
        choices.category.map(
          (value) => [value, t.categoryLabels[value]] as const,
        ),
        saved.categories,
      ],
      [
        "seniority",
        t.seniority,
        choices.seniority.map(
          (value) => [value, t.levelLabels[value]] as const,
        ),
        saved.seniority,
      ],
      [
        "localities",
        t.location,
        choices.locality_id.map(
          (value) => [value, t.cityLabels[value]] as const,
        ),
        saved.locality_ids.map(String),
      ],
      [
        "arrangements",
        t.arrangement,
        (["remote", "hybrid"] as const).map(
          (value) => [value, t.arrangementLabels[value]] as const,
        ),
        saved.arrangements,
      ],
    ] as const;
    return (
      <section className="card workspace-card preferences-card">
        <p>{t.preferencesHelp}</p>
        <WorkspaceForm
          locale={locale}
          action={changeWorkspace.bind(null, "preferences", "")}
          label={t.saveChanges}
          success={t.workspaceUpdated}
        >
          <label className="field">
            {t.preferredTitles}
            <textarea
              name="titles"
              rows={2}
              maxLength={1010}
              dir="auto"
              defaultValue={saved.titles.join(", ")}
            />
          </label>
          <div className="preference-groups">
            {groups.map(([name, label, options, selected]) => (
              <fieldset key={name} className="workspace-choices">
                <legend>{label}</legend>
                {options.map(([value, text]) => (
                  <label key={value}>
                    <input
                      type="checkbox"
                      name={name}
                      value={value}
                      defaultChecked={(selected as readonly string[]).includes(
                        value,
                      )}
                    />{" "}
                    {text}
                  </label>
                ))}
              </fieldset>
            ))}
          </div>
        </WorkspaceForm>
      </section>
    );
  } catch {
    return <WorkspaceFailure locale={locale} href={`/${locale}/preferences`} />;
  }
}

export default async function Preferences({ params }: LocaleParams) {
  const locale = await readLocale(params);
  return (
    <PersonalPage locale={locale} section="preferences">
      <PreferenceForm locale={locale} />
    </PersonalPage>
  );
}
