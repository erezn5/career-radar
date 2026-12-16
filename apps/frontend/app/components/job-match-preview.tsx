"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import {
  matchPreview,
  workArrangements,
  type MatchPreview,
} from "../../lib/contracts";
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

function EvidenceGroup({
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
  const t = strings(locale);
  return (
    <div>
      <h4>{title}</h4>
      <ul>
        {items.map((item, index) => {
          const arrangement = workArrangements.find(
            (value) => value === item.value,
          );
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
          const scope =
            item.kind.endsWith("_preference") || item.scope === "context"
              ? ""
              : ` · ${copy[item.scope]}`;
          return (
            <li key={index}>
              {copy[item.kind]}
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

export function JobMatchPreview({
  postingId,
  locale,
}: {
  postingId: string;
  locale: Locale;
}) {
  const copy = matchCopy(locale);
  const [result, setResult] = useState<MatchPreview | null>(null);
  const [status, setStatus] = useState<
    "idle" | "pending" | "failed" | "expired"
  >("idle");
  const request = useRef<AbortController | null>(null);

  useEffect(() => {
    // A displayed comparison is a snapshot. Drop it when the tab becomes hidden.
    const clear = () => {
      if (!document.hidden) return;
      request.current?.abort();
      setResult(null);
      setStatus("idle");
    };
    document.addEventListener("visibilitychange", clear);
    return () => {
      request.current?.abort();
      document.removeEventListener("visibilitychange", clear);
    };
  }, []);

  async function compare() {
    request.current?.abort();
    const controller = new AbortController();
    request.current = controller;
    setResult(null);
    setStatus("pending");
    try {
      const response = await fetch(`/api/job-match?posting=${postingId}`, {
        cache: "no-store",
        signal: controller.signal,
      });
      if (!response.ok) {
        if (!controller.signal.aborted)
          setStatus(response.status === 401 ? "expired" : "failed");
        return;
      }
      const match = matchPreview.parse(await response.json());
      if (!controller.signal.aborted && match.posting_id === postingId) {
        setResult(match);
        setStatus("idle");
      } else if (!controller.signal.aborted) {
        setStatus("failed");
      }
    } catch {
      if (!controller.signal.aborted) setStatus("failed");
    }
  }

  const preferences =
    result?.evidence.filter((item) => item.kind.endsWith("_preference")) ?? [];
  const professional =
    result?.evidence.filter((item) => !item.kind.endsWith("_preference")) ?? [];

  return (
    <section
      className="match-preview"
      aria-labelledby={`match-title-${postingId}`}
    >
      <h3 id={`match-title-${postingId}`}>{copy.title}</h3>
      <button
        type="button"
        className="button secondary"
        disabled={status === "pending"}
        onClick={compare}
      >
        {result ? copy.refresh : copy.run}
      </button>
      {status === "pending" && <p role="status">{copy.pending}</p>}
      {(status === "failed" || status === "expired") && (
        <p role="alert">{copy[status]}</p>
      )}
      {result && (
        <>
          <p role="status">
            <strong>
              {result.state === "mandatory_mismatch"
                ? copy.blocked
                : result.score === null
                  ? copy.insufficient
                  : `${copy.score} ${result.score}/100`}
            </strong>
          </p>
          {result.score !== null && <p className="muted">{copy.scoreHelp}</p>}
          <EvidenceGroup
            title={copy.gaps}
            locale={locale}
            items={professional.filter((item) => item.status === "mismatch")}
          />
          <EvidenceGroup
            title={copy.strengths}
            locale={locale}
            items={professional.filter((item) => item.status === "match")}
          />
          <EvidenceGroup
            title={copy.unknowns}
            locale={locale}
            items={professional.filter(
              (item) =>
                item.status === "unknown" || item.status === "uncertain",
            )}
          />
          <EvidenceGroup
            title={copy.preferences}
            locale={locale}
            items={preferences}
          />
          <Link href={`/${locale}/career-profile`}>{copy.profile}</Link>
        </>
      )}
    </section>
  );
}
