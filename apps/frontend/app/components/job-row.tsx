import Link from "next/link";
import {
  ArrowUpRight,
  Briefcase,
  CalendarDays,
  FileText,
  MapPin,
} from "lucide-react";
import type { ReactNode } from "react";
import type { Job, Posting } from "../../lib/contracts";
import { providerLabels, strings } from "../../lib/i18n";
import { CompanyMark } from "./company-mark";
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
      <CompanyMark company={employer} />
      <div className="job-info">
        <h3>
          <Link href={href} aria-current={selected ? "true" : undefined}>
            <bdi>{job.title}</bdi>
          </Link>
        </h3>
        <p>
          <bdi>{employer}</bdi>
        </p>
        <div className="job-row-meta">
          <span>
            <MapPin size={14} aria-hidden="true" />
            <bdi>{job.locations[0] ?? t.unavailable}</bdi>
          </span>
          <time
            aria-label={`${t.firstSeen} ${displayDate(locale, job.canonical_discovered_at)}`}
            dateTime={job.canonical_discovered_at}
          >
            <CalendarDays size={14} aria-hidden="true" />
            {displayDate(locale, job.canonical_discovered_at, true)}
          </time>
        </div>
      </div>
      {actions}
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
    </article>
  );
}

export function JobDetail({
  posting,
  locale,
  actions,
  metadata,
}: {
  posting: Posting;
  locale: Locale;
  actions?: ReactNode;
  metadata?: Pick<Job, "arrangement" | "provider">;
}) {
  const t = strings(locale);
  const url = safeApplicationUrl(posting.posting_url);
  return (
    <div className="detail-content">
      <header className="detail-heading">
        <CompanyMark company={posting.company_name} />
        <div>
          <h2>
            <bdi>{posting.title}</bdi>
          </h2>
          <p>
            <bdi>{posting.company_name}</bdi>
          </p>
          <div className="job-row-meta">
            <span>
              <MapPin size={16} aria-hidden="true" />
              <bdi>{posting.locations.join(" · ") || t.unavailable}</bdi>
            </span>
            {metadata?.arrangement && (
              <span>
                <Briefcase size={16} aria-hidden="true" />
                {t.arrangementLabels[metadata.arrangement]}
              </span>
            )}
          </div>
        </div>
      </header>
      <div className="detail-actions">
        {url && (
          <a
            className="button primary"
            href={url}
            target="_blank"
            rel="noopener noreferrer"
          >
            {t.original}{" "}
            <ArrowUpRight
              className="directional"
              size={16}
              aria-hidden="true"
            />
          </a>
        )}
        {actions}
      </div>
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
        {metadata && (
          <div>
            <dt>{t.provider}</dt>
            <dd>{providerLabels[metadata.provider]}</dd>
          </div>
        )}
      </dl>
      <h3 className="detail-description-title">
        <FileText size={20} aria-hidden="true" />
        {t.description}
      </h3>
      <p className="description" dir="auto">
        {posting.description || t.noDescription}
      </p>
    </div>
  );
}
