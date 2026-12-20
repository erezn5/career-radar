"""Collect twice from an explicitly approved provider board and report local evidence."""

import argparse
import asyncio
import json
from collections import Counter
from datetime import UTC, datetime
from uuid import UUID

import httpx
from careerradar.api import create_app
from careerradar.collector import Collector
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from careerradar.domain import (
    Completeness,
    EventType,
    JobStatus,
    Provider,
    Region,
    RunStatus,
    Trigger,
)
from careerradar.logging import configure_logging
from careerradar.models import CollectionRun, Company, Job, JobEvent
from careerradar.pilot import PilotAccess
from careerradar.providers.transport import FetchError, create_http_client
from careerradar.registry import register_company, register_source
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

POSTING_FIELDS = ("title", "locations", "description_html", "posting_url", "source_published_at")
PILOT_START_LOCK = 5_001_001


def timestamp(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def get_run_evidence(
    sessions: async_sessionmaker[AsyncSession], run: CollectionRun
) -> tuple[dict[str, Job], dict[UUID, list[EventType]], dict[str, object]]:
    async with sessions() as session:
        jobs = {
            job.external_id: job
            for job in await session.scalars(select(Job).where(Job.source_id == run.source_id))
        }
        event_types: dict[UUID, list[EventType]] = {}
        for event in await session.scalars(select(JobEvent).where(JobEvent.run_id == run.id)):
            event_types.setdefault(event.job_id, []).append(event.event_type)
        duplicates = (
            await session.scalars(
                select(Job.external_id)
                .where(Job.source_id == run.source_id)
                .group_by(Job.external_id)
                .having(func.count() > 1)
            )
        ).all()
    counts = Counter(kind for kinds in event_types.values() for kind in kinds)
    return (
        jobs,
        event_types,
        {
            "run_id": str(run.id),
            "started_at": timestamp(run.started_at),
            "finished_at": timestamp(run.finished_at),
            "duration_seconds": (
                (run.finished_at - run.started_at).total_seconds() if run.finished_at else None
            ),
            "status": run.status,
            "completeness": run.completeness,
            "observed_count": run.observed_count,
            "stored_count": len(jobs),
            "inserted": counts[EventType.DISCOVERED],
            "updated": counts[EventType.UPDATED],
            "duplicate_groups": len(duplicates),
            "closure_events": counts[EventType.CLOSED],
            "events": dict(counts),
            "diagnostics": run.diagnostics,
        },
    )


async def verify_api(
    api: httpx.AsyncClient, runs: list[CollectionRun], jobs: dict[str, Job]
) -> None:
    (await api.get("/ready")).raise_for_status()
    expected = {str(job.id): job for job in jobs.values()}
    seen: set[str] = set()
    offset = 0
    while True:
        response = await api.get(
            "/api/v1/jobs", params={"company": "live-check", "limit": 200, "offset": offset}
        )
        response.raise_for_status()
        page = response.json()
        for item in page["items"]:
            job_id = item["id"]
            job = expected.get(job_id)
            if (
                job_id in seen
                or job is None
                or (item["title"], item["locations"], item["posting_url"], item["status"])
                != (job.title, job.locations, job.posting_url, job.status)
            ):
                raise ValueError("API job listing does not match the persisted job data")
            seen.add(job_id)
        if not page["has_more"]:
            break
        offset += len(page["items"])
        if not page["items"] or offset >= len(expected):
            raise ValueError("API pagination did not advance through the expected rows")
    if seen != expected.keys():
        raise ValueError("API job rows are missing")
    if expected:
        sample = next(iter(expected.values()))
        detail = await api.get(f"/api/v1/jobs/{sample.id}")
        detail.raise_for_status()
        if detail.json()["description_html"] != sample.description_html:
            raise ValueError("API detail does not match stored sanitized HTML")
    history = await api.get("/api/v1/collection-runs", params={"company": "live-check"})
    history.raise_for_status()
    recorded = {
        row["id"]: (row["status"], row["completeness"], row["observed_count"])
        for row in history.json()["items"]
    }
    if recorded != {
        str(run.id): (run.status, run.completeness, run.observed_count) for run in runs
    }:
        raise ValueError("API run history does not match stored run records")


async def live_check(
    config: Settings, provider: Provider, board: str, region: Region, permission_reference: str
) -> dict[str, object]:
    access = PilotAccess(config)
    access.check(provider, region, board, permission_reference)
    settings = config.model_copy(
        update={
            "concurrency": 1,
            "provider_requests_per_second": {
                provider: min(
                    config.provider_requests_per_second.get(provider, 2.0),
                    access.approval.requests_per_second,
                )
            },
        }
    )
    engine = create_engine(settings)
    sessions = create_sessions(engine)
    try:
        async with sessions.begin() as session:
            if not await session.scalar(select(func.pg_try_advisory_xact_lock(PILOT_START_LOCK))):
                raise ValueError("Another contract check is claiming this pilot database")
            if await session.scalar(select(Company.id).limit(1)) is not None:
                raise ValueError("Use an empty, migrated smoke-test database")
            await register_company(session, "live-check", "Live ATS Acceptance Check")
            source = await register_source(
                session, "live-check", provider, board, region, permission_reference, enabled=True
            )

        evidence: list[dict[str, object]] = []
        reports: dict[str, object] = {
            "provider": provider,
            "board": board,
            "region": region,
            "source_id": str(source.id),
            "runs": evidence,
            "result": "FAILED",
        }
        app = create_app(settings, pilot_readback=True)
        async with (
            create_http_client(settings) as http,
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://local"
            ) as api,
        ):
            collector = Collector(sessions, settings, http, authorize=access.authorize)
            runs: list[CollectionRun] = []
            first: dict[str, Job] = {}
            loop = asyncio.get_running_loop()
            next_run = loop.time()
            for index in range(2):
                while (remaining := next_run - loop.time()) > 0:
                    access.check(provider, region, board, permission_reference)
                    if (
                        access.approval.expires_at - datetime.now(UTC)
                    ).total_seconds() <= remaining:
                        reports["failure"] = "Approval expires before the second snapshot"
                        return reports
                    await asyncio.sleep(min(remaining, 1))
                access.check(provider, region, board, permission_reference)
                next_run = loop.time() + access.approval.min_interval_seconds
                (run,) = await collector.collect(Trigger.MANUAL, source.id)
                runs.append(run)
                jobs, events, report = await get_run_evidence(sessions, run)
                evidence.append(report)
                if (
                    run.status is not RunStatus.SUCCEEDED
                    or run.completeness is not Completeness.COMPLETE
                ):
                    reports["failure"] = "Expected a successful complete snapshot"
                    return reports
                try:
                    await verify_api(api, runs, jobs)
                except (httpx.HTTPError, ValueError):
                    reports["failure"] = "API verification failed"
                    return reports
                visible = {
                    key for key, job in jobs.items() if job.last_verified_at == run.finished_at
                }
                if (
                    not visible
                    or len(visible) != run.observed_count
                    or report["duplicate_groups"]
                    or report["closure_events"]
                    or not first.keys() <= jobs.keys()
                ):
                    reports["failure"] = (
                        "Observed count, duplicate, closure, or job identity check failed"
                    )
                    return reports
                changes: list[dict[str, object]] = []
                for key, job in jobs.items():
                    previous = first.get(key)
                    expected_events = {EventType.DISCOVERED}
                    expected_status = JobStatus.NEW
                    if previous is not None:
                        if (job.id, job.first_seen_at) != (previous.id, previous.first_seen_at):
                            reports["failure"] = "Existing posting lost its identity"
                            return reports
                        if key not in visible:
                            expected_events, expected_status = (
                                {EventType.SUSPECTED_STALE},
                                JobStatus.SUSPECTED_STALE,
                            )
                        else:
                            expected_events, expected_status = (
                                {EventType.ACTIVATED},
                                JobStatus.ACTIVE,
                            )
                            fields = [
                                field
                                for field in POSTING_FIELDS
                                if getattr(job, field) != getattr(previous, field)
                            ]
                            if fields:
                                expected_events.add(EventType.UPDATED)
                                changes.append({"job_id": str(job.id), "fields": fields})
                    if (
                        job.status != expected_status
                        or set(events.get(job.id, [])) != expected_events
                    ):
                        reports["failure"] = "Unexpected lifecycle state or events"
                        return reports
                if index == 0:
                    first = jobs
                else:
                    overlap = visible & first.keys()
                    if not overlap:
                        reports["failure"] = "Snapshots did not share any posting IDs"
                        return reports
                    reports["stable_uuid_count"] = len(overlap)
                    reports["updated_postings"] = changes
                    reports["new_posting_ids"] = sorted(
                        str(jobs[key].id) for key in visible - first.keys()
                    )
                    reports["missing_posting_ids"] = sorted(
                        str(first[key].id) for key in first.keys() - visible
                    )
            reports["result"] = "PASSED"
        return reports
    finally:
        await engine.dispose()


def main(default_provider: Provider | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    if default_provider is None:
        parser.add_argument("provider", type=Provider, choices=list(Provider))
    parser.add_argument("board", help="Explicitly approved board key")
    parser.add_argument("--region", type=Region, choices=list(Region), default=Region.GLOBAL)
    parser.add_argument(
        "--permission-reference", required=True, help="Non-secret authorization record"
    )
    args = parser.parse_args()
    try:
        settings = Settings()
        configure_logging(settings.log_level)
        report = asyncio.run(
            live_check(
                settings,
                default_provider or args.provider,
                args.board,
                args.region,
                args.permission_reference,
            )
        )
    except (FetchError, SQLAlchemyError, ValueError, RuntimeError) as exc:
        report = {"result": "FAILED", "error_type": type(exc).__name__}
    print(json.dumps(report, indent=2))
    return int(report["result"] != "PASSED")


if __name__ == "__main__":
    raise SystemExit(main())
