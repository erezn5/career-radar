import { companyName, labelFor, type Job } from "../../lib/search";

const dateFormat = new Intl.DateTimeFormat("en", { month: "short", day: "numeric", year: "numeric", timeZone: "UTC" });

export function JobRow({ job }: { job: Job }) {
  const company = companyName(job.company_slug);
  const category = labelFor("category", job.categories[0] ?? null);
  const level = labelFor("seniority", job.seniority);
  const arrangement = labelFor("arrangement", job.arrangement);
  const date = dateFormat.format(new Date(job.first_seen_at));
  const initials = company.split(" ").slice(0, 2).map((word) => word[0]).join("");
  return (
    <article className="job-row">
      <div className={`company-mark tone-${job.provider}`} aria-hidden="true">{initials}</div>
      <div className="job-info">
        <div className="job-heading">
          <h3 dir="auto">{job.title}</h3>
          {job.status === "new" ? <span className="job-status new">New</span> : job.status === "closed" ? <span className="job-status">Closed</span> : null}
        </div>
        <p className="byline"><strong>{company}</strong><span aria-hidden="true">·</span><span dir="auto">{job.locations[0] ?? "Location unspecified"}</span></p>
        <div className="tags">
          {[category, level, arrangement].filter(Boolean).map((label) => <span className="tag" key={label}>{label}</span>)}
        </div>
      </div>
      <div className="job-date">
        <time dateTime={job.first_seen_at}>{date}</time>
        <span>First discovered</span>
      </div>
    </article>
  );
}
