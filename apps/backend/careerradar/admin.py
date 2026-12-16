"""Read-only, synthetic-only operations reporting for local development."""

from datetime import UTC, datetime, timedelta
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.domain import EventType, JobStatus, RunStatus
from careerradar.models import (
    CanonicalMembership,
    CareerSource,
    CollectionRun,
    Company,
    Job,
    JobEvent,
    RecoveryApproval,
)


class AdminModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AdminPage[T](BaseModel):
    items: list[T]
    limit: int
    offset: int
    has_more: bool


class RecentRunRow(BaseModel):
    id: UUID
    source_id: UUID
    company_slug: str
    provider: str
    trigger: str
    status: str
    completeness: str | None
    started_at: datetime
    finished_at: datetime | None
    observed_count: int | None
    anomaly: bool


class AdminOverview(BaseModel):
    window_days: int
    registered_companies: int
    registered_sources: int
    enabled_sources: int
    active_jobs: int
    suspected_stale_jobs: int
    closed_jobs: int
    attempts: int
    successful_attempts: int
    unsuccessful_attempts: int
    success_rate: float | None
    failure_rate: float | None
    last_complete_collection_at: datetime | None
    stale_enabled_sources: int
    outstanding_anomalies: int
    window_discoveries: int
    window_closures: int
    recent_runs: list[RecentRunRow]


class CompanyRow(AdminModel):
    id: UUID
    slug: str
    name: str
    providers: list[str]
    source_count: int
    total_jobs: int
    active_jobs: int
    last_successful_collection_at: datetime | None
    authorization_status: Literal["reference_recorded", "missing_reference"]


class SourceRow(AdminModel):
    id: UUID
    provider: str
    company_slug: str
    company_name: str
    enabled: bool
    synthetic: bool
    last_attempt_at: datetime | None
    last_complete_at: datetime | None
    snapshot_status: str | None
    snapshot_completeness: str | None
    revision: int
    authorization_status: Literal["reference_recorded", "missing_reference"]


class RunRow(AdminModel):
    id: UUID
    source_id: UUID
    company_slug: str
    provider: str
    trigger: str
    status: str
    completeness: str | None
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    observed_count: int | None
    discovered_events: int
    updated_events: int
    lifecycle_events: int
    diagnostics: list[str]
    anomaly: bool


class QualityReport(BaseModel):
    missing_title: int
    missing_location: int
    missing_description: int
    missing_posting_url: int
    active_suspected_stale: int
    canonical_jobs: int
    current_source_postings: int
    merged_source_postings: int
    potential_duplicates: int | None
    search_evaluation: Literal["not_recorded"]


class AnomalyRow(AdminModel):
    run_id: UUID
    source_id: UUID
    company_slug: str
    provider: str
    started_at: datetime
    observed_count: int | None
    status: str
    blocked_lifecycle_changes: int | None
    review_status: Literal["pending", "approved", "applied"]
    reviewed_at: datetime | None


class SystemHealth(BaseModel):
    api: Literal["available"]
    database: Literal["ready"]
    last_complete_collection_at: datetime | None
    enabled_sources: int
    stale_enabled_sources: int


TERMINAL_ATTEMPTS = {
    RunStatus.SUCCEEDED,
    RunStatus.PARTIAL,
    RunStatus.FAILED,
    RunStatus.ANOMALOUS,
}


async def overview(session: AsyncSession, now: datetime | None = None) -> AdminOverview:
    now = now or datetime.now(UTC)
    since = now - timedelta(days=7)
    companies = await session.scalar(
        select(func.count(func.distinct(CareerSource.company_id))).where(
            CareerSource.synthetic.is_(True)
        )
    )
    sources = await session.scalar(
        select(func.count(CareerSource.id)).where(CareerSource.synthetic.is_(True))
    )
    enabled = await session.scalar(
        select(func.count(CareerSource.id)).where(
            CareerSource.synthetic.is_(True), CareerSource.enabled.is_(True)
        )
    )
    job_counts = dict(
        (
            await session.execute(
                select(Job.status, func.count(Job.id))
                .join(CareerSource, CareerSource.id == Job.source_id)
                .where(CareerSource.synthetic.is_(True))
                .group_by(Job.status)
            )
        )
        .tuples()
        .all()
    )
    runs = list(
        (
            await session.execute(
                select(CollectionRun.status, CollectionRun.completeness)
                .join(CareerSource, CareerSource.id == CollectionRun.source_id)
                .where(
                    CareerSource.synthetic.is_(True),
                    CollectionRun.started_at >= since,
                    CollectionRun.status.in_(TERMINAL_ATTEMPTS),
                )
            )
        ).tuples()
    )
    successful = sum(
        status == RunStatus.SUCCEEDED and completeness == "complete"
        for status, completeness in runs
    )
    unsuccessful = len(runs) - successful
    last_complete = await session.scalar(
        select(func.max(CollectionRun.finished_at))
        .join(CareerSource, CareerSource.id == CollectionRun.source_id)
        .where(
            CareerSource.synthetic.is_(True),
            CollectionRun.status == RunStatus.SUCCEEDED,
            CollectionRun.completeness == "complete",
        )
    )
    stale_sources = await stale_source_count(session, now)
    anomalies = await session.scalar(
        select(func.count(CollectionRun.id))
        .join(CareerSource, CareerSource.id == CollectionRun.source_id)
        .where(
            CareerSource.synthetic.is_(True),
            CollectionRun.anomaly.is_(True),
            CollectionRun.id.not_in(select(RecoveryApproval.reviewed_run_id)),
        )
    )
    recent = await recent_run_rows(session, limit=10)
    activity = dict(
        (
            await session.execute(
                select(JobEvent.event_type, func.count(JobEvent.id))
                .join(Job, Job.id == JobEvent.job_id)
                .join(CareerSource, CareerSource.id == Job.source_id)
                .where(
                    CareerSource.synthetic.is_(True),
                    JobEvent.occurred_at >= since,
                    JobEvent.occurred_at <= now,
                    JobEvent.event_type.in_((EventType.DISCOVERED, EventType.CLOSED)),
                )
                .group_by(JobEvent.event_type)
            )
        )
        .tuples()
        .all()
    )
    attempts = len(runs)
    return AdminOverview(
        window_days=7,
        registered_companies=companies or 0,
        registered_sources=sources or 0,
        enabled_sources=enabled or 0,
        active_jobs=job_counts.get(JobStatus.ACTIVE, 0) + job_counts.get(JobStatus.NEW, 0),
        suspected_stale_jobs=job_counts.get(JobStatus.SUSPECTED_STALE, 0),
        closed_jobs=job_counts.get(JobStatus.CLOSED, 0),
        attempts=attempts,
        successful_attempts=successful,
        unsuccessful_attempts=unsuccessful,
        success_rate=successful / attempts if attempts else None,
        failure_rate=unsuccessful / attempts if attempts else None,
        last_complete_collection_at=last_complete,
        stale_enabled_sources=stale_sources,
        outstanding_anomalies=anomalies or 0,
        window_discoveries=activity.get(EventType.DISCOVERED, 0),
        window_closures=activity.get(EventType.CLOSED, 0),
        recent_runs=recent,
    )


async def stale_source_count(session: AsyncSession, now: datetime) -> int:
    freshness = now - timedelta(hours=24)
    last_success = (
        select(
            CollectionRun.source_id.label("source_id"),
            func.max(CollectionRun.finished_at).label("finished_at"),
        )
        .where(
            CollectionRun.status == RunStatus.SUCCEEDED,
            CollectionRun.completeness == "complete",
        )
        .group_by(CollectionRun.source_id)
        .subquery()
    )
    return (
        await session.scalar(
            select(func.count(CareerSource.id))
            .outerjoin(last_success, last_success.c.source_id == CareerSource.id)
            .where(
                CareerSource.synthetic.is_(True),
                CareerSource.enabled.is_(True),
                (last_success.c.finished_at.is_(None)) | (last_success.c.finished_at < freshness),
            )
        )
        or 0
    )


async def recent_run_rows(session: AsyncSession, limit: int = 50) -> list[RecentRunRow]:
    rows = (
        await session.execute(
            select(
                CollectionRun.id,
                CollectionRun.source_id,
                Company.slug.label("company_slug"),
                CareerSource.provider,
                CollectionRun.trigger,
                CollectionRun.status,
                CollectionRun.completeness,
                CollectionRun.started_at,
                CollectionRun.finished_at,
                CollectionRun.observed_count,
                CollectionRun.anomaly,
            )
            .join(CareerSource, CareerSource.id == CollectionRun.source_id)
            .join(Company, Company.id == CareerSource.company_id)
            .where(CareerSource.synthetic.is_(True))
            .order_by(CollectionRun.started_at.desc(), CollectionRun.id.desc())
            .limit(limit)
        )
    ).mappings()
    return [
        RecentRunRow(
            id=row["id"],
            source_id=row["source_id"],
            company_slug=row["company_slug"],
            provider=row["provider"],
            trigger=row["trigger"],
            status=row["status"],
            completeness=row["completeness"],
            started_at=row["started_at"],
            finished_at=row["finished_at"],
            observed_count=row["observed_count"],
            anomaly=row["anomaly"],
        )
        for row in rows
    ]


def diagnostic_codes(status: RunStatus) -> list[str]:
    return {
        RunStatus.PARTIAL: ["incomplete_snapshot"],
        RunStatus.FAILED: ["collection_failed"],
        RunStatus.ANOMALOUS: ["anomalous_snapshot"],
        RunStatus.SUPERSEDED: ["collection_superseded"],
        RunStatus.ABANDONED: ["collection_abandoned"],
    }.get(status, [])


async def event_counts(session: AsyncSession, run_ids: list[UUID]) -> dict[UUID, dict[str, int]]:
    if not run_ids:
        return {}
    rows = (
        await session.execute(
            select(JobEvent.run_id, JobEvent.event_type, func.count(JobEvent.id))
            .join(Job, Job.id == JobEvent.job_id)
            .join(CareerSource, CareerSource.id == Job.source_id)
            .where(JobEvent.run_id.in_(run_ids), CareerSource.synthetic.is_(True))
            .group_by(JobEvent.run_id, JobEvent.event_type)
        )
    ).tuples()
    result: dict[UUID, dict[str, int]] = {}
    for run_id, event_type, count in rows:
        result.setdefault(run_id, {})[str(event_type)] = count
    return result


async def quality_report(session: AsyncSession) -> QualityReport:
    jobs = (
        select(Job)
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(CareerSource.synthetic.is_(True))
    )
    missing_title = await session.scalar(
        select(func.count(Job.id))
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(CareerSource.synthetic.is_(True), func.trim(Job.title) == "")
    )
    missing_location = await session.scalar(
        select(func.count(Job.id))
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(CareerSource.synthetic.is_(True), func.jsonb_array_length(Job.locations) == 0)
    )
    missing_description = await session.scalar(
        select(func.count(Job.id))
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(CareerSource.synthetic.is_(True), func.trim(Job.description_html) == "")
    )
    missing_posting_url = await session.scalar(
        select(func.count(Job.id))
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(CareerSource.synthetic.is_(True), func.trim(Job.posting_url) == "")
    )
    stale = await session.scalar(
        select(func.count(Job.id))
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(
            CareerSource.synthetic.is_(True),
            Job.status == JobStatus.SUSPECTED_STALE,
        )
    )
    current_memberships = (
        select(CanonicalMembership.canonical_id, CanonicalMembership.job_id)
        .join(Job, Job.id == CanonicalMembership.job_id)
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(CanonicalMembership.ended_at.is_(None), CareerSource.synthetic.is_(True))
        .subquery()
    )
    canonical_count = await session.scalar(
        select(func.count(func.distinct(current_memberships.c.canonical_id)))
    )
    posting_count = await session.scalar(select(func.count()).select_from(current_memberships))
    # A potential duplicate count needs a reviewed identity queue, which is not persisted yet.
    del jobs
    return QualityReport(
        missing_title=missing_title or 0,
        missing_location=missing_location or 0,
        missing_description=missing_description or 0,
        missing_posting_url=missing_posting_url or 0,
        active_suspected_stale=stale or 0,
        canonical_jobs=canonical_count or 0,
        current_source_postings=posting_count or 0,
        merged_source_postings=max(0, (posting_count or 0) - (canonical_count or 0)),
        potential_duplicates=None,
        search_evaluation="not_recorded",
    )


async def anomaly_rows(
    session: AsyncSession, limit: int, offset: int
) -> tuple[list[AnomalyRow], bool]:
    query = (
        select(
            CollectionRun.id.label("run_id"),
            CareerSource.id.label("source_id"),
            Company.slug.label("company_slug"),
            CareerSource.provider,
            CollectionRun.started_at,
            CollectionRun.observed_count,
            CollectionRun.status,
            CollectionRun.anomaly,
            RecoveryApproval.approved_at,
            RecoveryApproval.applied_run_id,
        )
        .join(CareerSource, CareerSource.id == CollectionRun.source_id)
        .join(Company, Company.id == CareerSource.company_id)
        .outerjoin(RecoveryApproval, RecoveryApproval.reviewed_run_id == CollectionRun.id)
        .where(CareerSource.synthetic.is_(True), CollectionRun.anomaly.is_(True))
        .order_by(CollectionRun.started_at.desc(), CollectionRun.id.desc())
    )
    rows = list((await session.execute(query.limit(limit + 1).offset(offset))).mappings())
    items: list[AnomalyRow] = []
    for row in rows[:limit]:
        items.append(
            AnomalyRow(
                run_id=row["run_id"],
                source_id=row["source_id"],
                company_slug=row["company_slug"],
                provider=row["provider"],
                started_at=row["started_at"],
                observed_count=row["observed_count"],
                status=row["status"],
                blocked_lifecycle_changes=None,
                review_status=(
                    "applied"
                    if row["applied_run_id"]
                    else "approved"
                    if row["approved_at"]
                    else "pending"
                ),
                reviewed_at=row["approved_at"],
            )
        )
    return items, len(rows) > limit
