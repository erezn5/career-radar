from collections.abc import Mapping
from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import String, any_, bindparam, or_, select
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.config import Settings
from careerradar.domain import Completeness, EventType, JobStatus, NormalizedJob, RunStatus
from careerradar.models import CareerSource, CollectionRun, Job, JobEvent
from careerradar.recovery import match_recovery, snapshot_digest


async def apply_jobs(
    session: AsyncSession,
    source: CareerSource,
    run: CollectionRun,
    observed: Mapping[str, NormalizedJob],
    now: datetime,
    settings: Settings,
) -> None:
    jobs = {
        job.external_id: job
        for job in await session.scalars(
            select(Job).where(
                Job.source_id == source.id,
                or_(
                    Job.status != JobStatus.CLOSED,
                    Job.external_id
                    == any_(bindparam("observed_ids", list(observed), type_=ARRAY(String))),
                ),
            )
        )
    }
    open_ids = {key for key, job in jobs.items() if job.status != JobStatus.CLOSED}
    missing = open_ids - observed.keys()
    previously_present = {key for key in open_ids if jobs[key].miss_count == 0}
    events: list[JobEvent] = []

    for external_id, posting in observed.items():
        job = jobs.get(external_id)
        if job is None:
            job = new_job(source.id, posting, now)
            session.add(job)
            events.append(event(job, run, EventType.DISCOVERED, now))
        else:
            events.extend(observe(job, posting, run, now))

    await session.flush()
    if run.completeness is Completeness.COMPLETE:
        run.snapshot_digest = snapshot_digest(observed)
        anomaly = drop_is_anomalous(
            source.accepted_count or 0, len(observed), settings.anomaly_drop_fraction
        ) or drop_is_anomalous(
            len(previously_present),
            len(previously_present & observed.keys()),
            settings.anomaly_drop_fraction,
        )
        recovery = await match_recovery(session, source, run, now) if anomaly else None
        if anomaly and recovery is None:
            run.status = RunStatus.ANOMALOUS
            run.anomaly = True
            run.diagnostics = [*run.diagnostics, "unexpected_job_drop"]
        else:
            source.accepted_count = len(observed)
            if recovery is not None:
                recovery.applied_run_id = run.id
                run.diagnostics = [*run.diagnostics, "approved_baseline_recovery"]
            for external_id in sorted(missing):
                job = jobs[external_id]
                job.miss_count = 1 if recovery is not None else job.miss_count + 1
                if job.miss_count >= settings.misses_before_close:
                    job.status = JobStatus.CLOSED
                    events.append(event(job, run, EventType.CLOSED, now))
                elif job.status is not JobStatus.SUSPECTED_STALE:
                    job.status = JobStatus.SUSPECTED_STALE
                    events.append(event(job, run, EventType.SUSPECTED_STALE, now))
    session.add_all(events)
    source.revision += 1
    run.applied_revision = source.revision


def drop_is_anomalous(previous: int, remaining: int, fraction: float) -> bool:
    return previous > 0 and (previous - remaining) / previous >= fraction


def new_job(source_id: UUID, posting: NormalizedJob, now: datetime) -> Job:
    return Job(
        id=uuid4(),
        source_id=source_id,
        external_id=posting.external_id,
        title=posting.title,
        locations=list(posting.locations),
        description_html=posting.description_html,
        posting_url=posting.posting_url,
        source_published_at=posting.source_published_at,
        first_seen_at=now,
        last_seen_at=now,
        last_verified_at=now,
        status=JobStatus.NEW,
    )


def observe(job: Job, posting: NormalizedJob, run: CollectionRun, now: datetime) -> list[JobEvent]:
    events: list[JobEvent] = []
    changes: dict[str, object] = {}
    for field, value in (
        ("title", posting.title),
        ("locations", list(posting.locations)),
        ("description_html", posting.description_html),
        ("posting_url", posting.posting_url),
        ("source_published_at", posting.source_published_at or job.source_published_at),
    ):
        previous = getattr(job, field)
        if previous != value:
            changes[field] = previous.isoformat() if isinstance(previous, datetime) else previous
            setattr(job, field, value)
    if changes:
        events.append(event(job, run, EventType.UPDATED, now, changes))

    transition = {
        JobStatus.NEW: EventType.ACTIVATED,
        JobStatus.SUSPECTED_STALE: EventType.VERIFIED,
        JobStatus.CLOSED: EventType.REOPENED,
    }.get(job.status)
    if transition is not None:
        events.append(event(job, run, transition, now))
    job.status = JobStatus.ACTIVE
    job.miss_count = 0
    job.last_seen_at = now
    job.last_verified_at = now
    return events


def event(
    job: Job,
    run: CollectionRun,
    event_type: EventType,
    now: datetime,
    previous_values: dict[str, object] | None = None,
) -> JobEvent:
    return JobEvent(
        job_id=job.id,
        run_id=run.id,
        event_type=event_type,
        occurred_at=now,
        previous_values=previous_values or {},
    )
