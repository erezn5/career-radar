"""Run explicitly against an approved Greenhouse board and a disposable local database."""

import argparse
import asyncio
import json
from uuid import UUID

import httpx
from careerradar.api import create_app
from careerradar.collector import Collector
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from careerradar.domain import JobStatus, Provider, Region, RunStatus, Trigger
from careerradar.logging import configure_logging
from careerradar.models import Company, Job
from careerradar.providers.transport import create_http_client
from careerradar.registry import register_company, register_source
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


async def stored_jobs(
    sessions: async_sessionmaker[AsyncSession], source_id: UUID
) -> dict[str, tuple[UUID, JobStatus]]:
    async with sessions() as session:
        rows = await session.execute(
            select(Job.external_id, Job.id, Job.status).where(Job.source_id == source_id)
        )
        return {row.external_id: (row.id, row.status) for row in rows}


async def smoke(settings: Settings, board: str, permission_reference: str) -> None:
    url = settings.postgres_url()
    if url.host not in {"127.0.0.1", "::1", "localhost"} or "host" in url.query:
        raise ValueError("Use a disposable PostgreSQL database on loopback")
    engine = create_engine(settings)
    sessions = create_sessions(engine)
    try:
        async with sessions.begin() as session:
            if await session.scalar(select(Company.id).limit(1)) is not None:
                raise ValueError("Use an empty, migrated smoke-test database")
            await register_company(session, "live-smoke", "Greenhouse Smoke Test")
            source = await register_source(
                session,
                "live-smoke",
                Provider.GREENHOUSE,
                board,
                Region.GLOBAL,
                permission_reference,
            )

        async with create_http_client(settings) as http:
            collector = Collector(sessions, settings, http)
            runs = []
            observations = []
            for _ in range(2):
                (run,) = await collector.collect(Trigger.MANUAL, source.id)
                if run.status is not RunStatus.SUCCEEDED or not run.observed_count:
                    raise ValueError(f"Expected a nonempty complete result, got {run.status}")
                runs.append(run)
                observations.append(await stored_jobs(sessions, source.id))

        first, second = observations
        stable = {
            external_id: job_id
            for external_id, (job_id, _) in first.items()
            if second.get(external_id) == (job_id, JobStatus.ACTIVE)
        }
        current_count = sum(
            status in {JobStatus.NEW, JobStatus.ACTIVE} for _, status in second.values()
        )
        if (
            not stable
            or len(first) != runs[0].observed_count
            or current_count != runs[1].observed_count
        ):
            raise ValueError("Could not verify stable job identity across collections")
        if any(
            second.get(external_id, (None, None))[0] != job_id
            for external_id, (job_id, _) in first.items()
        ):
            raise ValueError("An existing posting lost its job UUID")

        app = create_app(settings)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://local"
            ) as api,
        ):
            (await api.get("/ready")).raise_for_status()
            listing = await api.get(
                "/api/v1/jobs", params={"company": "live-smoke", "provider": "greenhouse"}
            )
            listing.raise_for_status()
            detail = await api.get(f"/api/v1/jobs/{next(iter(stable.values()))}")
            detail.raise_for_status()
            if not listing.json()["items"] or detail.json()["status"] != "active":
                raise ValueError("Could not retrieve the collected job data through the API")
        print(
            json.dumps(
                {
                    "first_observed": runs[0].observed_count,
                    "second_observed": runs[1].observed_count,
                    "stored_postings": len(second),
                    "stable_active_jobs": len(stable),
                    "api": "verified",
                }
            )
        )
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", help="Explicitly approved Greenhouse board token")
    parser.add_argument(
        "--permission-reference", required=True, help="Non-secret authorization record"
    )
    args = parser.parse_args()
    settings = Settings()
    configure_logging(settings.log_level)
    asyncio.run(smoke(settings, args.board, args.permission_reference))


if __name__ == "__main__":
    main()
