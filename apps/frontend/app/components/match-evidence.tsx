import { workArrangements, type MatchPreview } from "../../lib/contracts";
import { strings } from "../../lib/i18n";
import { matchCopy } from "../../lib/match-copy";
import type { Locale } from "../../lib/search";

type Item = MatchPreview["evidence"][number];

const displaySkills: Record<string, string> = {
  python: "Python",
  postgresql: "PostgreSQL",
  cpp: "C++",
  csharp: "C#",
  dotnet: ".NET",
  sql: "SQL",
  airflow: "Airflow",
  kubernetes: "Kubernetes",
  docker: "Docker",
  terraform: "Terraform",
  redis: "Redis",
  linux: "Linux",
  java: "Java",
  javascript: "JavaScript",
  typescript: "TypeScript",
  react: "React",
  playwright: "Playwright",
  siem: "SIEM",
  power_bi: "Power BI",
  figma: "Figma",
  go: "Go",
  rust: "Rust",
  aws: "AWS",
};

export function evidenceText(item: Item, locale: Locale) {
  const copy = matchCopy(locale);
  const t = strings(locale);
  const arrangement = workArrangements.find((value) => value === item.value);
  const value =
    item.kind === "availability" && arrangement
      ? t.arrangementLabels[arrangement]
      : item.kind === "experience" && item.value
        ? `${item.value} ${copy.years}`
        : item.value === "related_role"
          ? copy.relatedRole
          : item.value
            ? (displaySkills[item.value] ?? item.value)
            : null;
  return { label: copy[item.kind], value };
}

export function EvidenceGroup({
  title,
  items,
  locale,
}: {
  title: string;
  items: Item[];
  locale: Locale;
}) {
  if (!items.length) return null;
  const copy = matchCopy(locale);
  return (
    <div>
      <h4>{title}</h4>
      <ul>
        {items.map((item, index) => {
          const { label, value } = evidenceText(item, locale);
          const scope =
            item.kind.endsWith("_preference") || item.scope === "context"
              ? ""
              : ` · ${copy[item.scope]}`;
          return (
            <li key={index}>
              {label}
              {value && (
                <>
                  {" "}
                  <bdi>{value}</bdi>
                </>
              )}
              {scope}
              {" · "}
              {copy[item.status]}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
