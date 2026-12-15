import Link from "next/link";
import type { ReactNode } from "react";
import type { Job, Posting } from "../../lib/contracts";
import { strings } from "../../lib/i18n";
import {
  companyName,
  displayDate,
  safeApplicationUrl,
  type Locale,
} from "../../lib/search";

export function JobRow({
  job,
  locale,
  href,
  selected = false,
  company,
  actions,
}: {
  job: Job;
  locale: Locale;
  href: string;
  selected?: boolean;
  company?: string;
  actions?: ReactNode;
}) {
  const t = strings(locale);
  const employer = company ?? companyName(job.company_slug);
  return (
    <article className={`job-row${selected ? " selected" : ""}`}>
      <div className={`monogram ${job.provider}`} aria-hidden="true">
        {employer
          .split(" ")
          .filter(Boolean)
          .slice(0, 2)
          .map((word) => word[0])
          .join("")}
      </div>
      <div className="job-info">
        <h3>
          <Link href={href} aria-current={selected ? "true" : undefined}>
            <bdi>{job.title}</bdi>
          </Link>
        </h3>
        <p>
          <bdi>{employer}</bdi> <span aria-hidden="true">·</span>{" "}
          <bdi>{job.locations[0] ?? t.unavailable}</bdi>
        </p>
        <div className="tags">
          {job.categories.map((category) => (
            <span className="tag" key={category}>
              {t.categoryLabels[category]}
            </span>
          ))}
          {job.seniority && (
            <span className="tag">{t.levelLabels[job.seniority]}</span>
          )}
          {job.arrangement && (
            <span className="tag">{t.arrangementLabels[job.arrangement]}</span>
          )}
        </div>
      </div>
      <time
        aria-label={`${t.firstSeen} ${displayDate(locale, job.canonical_discovered_at)}`}
        dateTime={job.canonical_discovered_at}
      >
        {displayDate(locale, job.canonical_discovered_at, true)}
      </time>
      {actions}
    </article>
  );
}

export function JobDetail({
  posting,
  locale,
  actions,
}: {
  posting: Posting;
  locale: Locale;
  actions?: ReactNode;
}) {
  const t = strings(locale);
  const url = safeApplicationUrl(posting.posting_url);
  return (
    <div className="detail-content">
      <h2>
        <bdi>{posting.title}</bdi>
      </h2>
      <p>
        <bdi>{posting.company_name}</bdi> <span aria-hidden="true">·</span>{" "}
        <bdi>{posting.locations.join(" · ") || t.unavailable}</bdi>
      </p>
      {url && (
        <a
          className="button primary"
          href={url}
          target="_blank"
          rel="noopener noreferrer"
        >
          {t.original} <span aria-hidden="true">↗</span>
        </a>
      )}
      {actions}
      <dl className="posting-dates">
        <div>
          <dt>{t.firstSeen}</dt>
          <dd>
            <time dateTime={posting.discovered_at}>
              {displayDate(locale, posting.discovered_at)}
            </time>
          </dd>
        </div>
        <div>
          <dt>{t.publish}</dt>
          <dd>
            {posting.source_published_at ? (
              <time dateTime={posting.source_published_at}>
                {displayDate(locale, posting.source_published_at)}
              </time>
            ) : (
              t.unknown
            )}
          </dd>
        </div>
      </dl>
      <h3>{t.description}</h3>
      <p className="description" dir="auto">
        {posting.description || t.noDescription}
      </p>
    </div>
  );
}
