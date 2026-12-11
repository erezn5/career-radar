import { readLocale, type LocaleParams } from "../../../lib/server-locale";
import { Shell } from "../../components/shell";
import { providerLabels, strings } from "../../../lib/i18n";

const sources = [
  { name: "greenhouse", runs: 15, complete: true },
  { name: "lever", runs: 13, complete: true },
  { name: "ashby", runs: 12, complete: false },
] as const;

export default async function Page({ params }: LocaleParams) {
  const locale = await readLocale(params);
  const t = strings(locale);
  return (
    <Shell locale={locale} section="admin">
      <header className="page-heading">
        <h1>{t.adminTitle}</h1>
        <p>{t.adminIntro}</p>
      </header>
      <p className="dataset-note">{t.syntheticAdmin}</p>
      <dl className="metric-grid">
        <div className="card metric">
          <dt>{t.completed}</dt>
          <dd>39</dd>
        </div>
        <div className="card metric">
          <dt>{t.warnings}</dt>
          <dd>1</dd>
        </div>
        <div className="card metric">
          <dt>{t.coverage}</dt>
          <dd>3</dd>
        </div>
      </dl>
      <section className="card panel">
        <h2>{t.sourcesTitle}</h2>
        <table>
          <thead>
            <tr>
              <th scope="col">{t.sourceName}</th>
              <th scope="col">{t.runCount}</th>
              <th scope="col">{t.outcomes}</th>
            </tr>
          </thead>
          <tbody>
            {sources.map(({ name, runs, complete }) => (
              <tr key={name}>
                <th scope="row">
                  <bdi>{providerLabels[name]}</bdi>
                </th>
                <td>{runs}</td>
                <td>{complete ? t.healthy : t.attention}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </Shell>
  );
}
