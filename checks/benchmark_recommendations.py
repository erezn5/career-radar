"""Benchmark bounded retrieval against exhaustive v2 recommendations in disposable PostgreSQL."""

import argparse
import asyncio
import json
import os
import platform
import resource
import statistics
from collections import Counter
from datetime import UTC, datetime
from math import ceil
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from alembic import command
from alembic.config import Config
from careerradar.candidate_profile import ProfileData
from careerradar.config import MatchingWeights, Settings
from careerradar.db import create_engine, create_sessions
from careerradar.intelligence.fixtures import local_fixture_settings
from careerradar.intelligence.projection import rebuild_intelligence
from careerradar.intelligence.recommendations import (
    CandidatePosting,
    RecommendationSort,
    eligible_postings,
    rank_postings,
    recommendations,
    retrieve_postings,
)
from careerradar.models import CandidatePreferences, CandidateProfile, User
from careerradar.workspace import Preferences
from pydantic import SecretStr
from sqlalchemy import event, text

WORKLOAD = {
    "backend": ("Senior Backend Engineer", ["Python", "PostgreSQL", "SQL"], 5000, "hybrid"),
    "data_hebrew": ("מהנדסת נתונים בכירה", ["פייתון", "SQL", "Airflow"], 4000, "remote"),
    "platform": ("Senior Platform Engineer", ["Kubernetes", "Docker", "Terraform"], 6400, "hybrid"),
    "qa_hybrid": ("Senior QA Automation Engineer", ["Playwright", "TypeScript"], 5000, "hybrid"),
}
WEIGHTS = MatchingWeights()

SEED = (
    """
    INSERT INTO companies (id, slug, name)
    SELECT md5('bench-company-' || n)::uuid, 'fixture-bench-' || n, 'Synthetic Company ' || n
    FROM generate_series(0, (:jobs - 1) / 250) AS n
    """,
    """
    INSERT INTO career_sources (id, company_id, provider, region, board_key,
                                permission_reference, enabled, synthetic)
    SELECT md5('bench-source-' || n)::uuid, md5('bench-company-' || n)::uuid,
           (ARRAY['greenhouse','lever','ashby'])[1 + n % 3], 'global',
           'fixture-bench-' || n, 'local-synthetic-fixture', false, true
    FROM generate_series(0, (:jobs - 1) / 250) AS n
    """,
    """
    WITH templates (ordinal, title, requirements) AS (
        VALUES (0,'Senior Backend Software Engineer','Python, PostgreSQL'),
               (1,'Backend Software Engineer','Go, SQL'),
               (2,'Senior Platform Engineer','Kubernetes, Docker'),
               (3,'Infrastructure Engineer','Terraform, AWS'),
               (4,'Senior Data Engineer','SQL, Airflow'),
               (5,'מהנדסת נתונים בכירה','פייתון, SQL'),
               (6,'Data Analyst','SQL, Power BI'),
               (7,'Senior QA Automation Engineer','Playwright, TypeScript'),
               (8,'בודק תוכנה','Playwright'),
               (9,'Frontend Engineer','TypeScript, React'),
               (10,'Security Engineer','Python, SIEM'),
               (11,'Security Engineer','JavaScript, Linux'),
               (12,'Product Manager','Figma'),
               (13,'Product Designer','Figma, React'),
               (14,'Data Engineering Manager','Apache Airflow, Python'),
               (15,'Senior Backend Software Engineer','Python, SQL, redis')
    )
    INSERT INTO jobs (id, source_id, external_id, title, locations, description_html,
                      posting_url, first_seen_at, last_seen_at, last_verified_at, status)
    SELECT md5('bench-job-' || n)::uuid,
           md5('bench-source-' || ((n - 1) / 250))::uuid, n::text,
           t.title,
           jsonb_build_array((ARRAY['Tel Aviv','חיפה','Herzliya','Jerusalem'])[1 + ((n / 16) % 4)],
               (ARRAY['Hybrid','Remote','On-site'])[1 + ((n / 64) % 3)]),
           '<p>Required skills: ' || t.requirements || '</p>' ||
               CASE WHEN n % 11 = 0 THEN '<p>Required experience: 3 years</p>'
                    WHEN n % 13 = 0 THEN '<p>Requirements: ask the hiring team.</p>'
                    ELSE '' END,
           'https://performance.example/recommendations/' || n,
           now() - (n % 4080) * INTERVAL '1 minute', now(), now(),
           CASE WHEN n % 29 = 0 THEN 'closed'
                WHEN n % 31 = 0 THEN 'suspected_stale' ELSE 'active' END
    FROM generate_series(1, :jobs) AS n JOIN templates t ON t.ordinal = n % 16
    """,
    "INSERT INTO fixture_identities (job_id) SELECT id FROM jobs",
)


def milliseconds(values: list[float]) -> dict[str, float]:
    return {
        "p50": round(statistics.median(values), 2),
        "p95": round(sorted(values)[ceil(len(values) * 0.95) - 1], 2),
        "max": round(max(values), 2),
    }


async def benchmark(size: int, repeats: int) -> dict[str, object]:
    base = local_fixture_settings(
        Settings(
            _env_file=None,
            database_url=SecretStr(os.environ["CAREERRADAR_TEST_DATABASE_URL"]),
        )
    )
    schema = f"recommendation_bench_{uuid4().hex}"
    scoped_url = base.postgres_url().update_query_dict({"options": f"-c search_path={schema}"})
    scoped = base.model_copy(
        update={
            "database_url": SecretStr(scoped_url.render_as_string(hide_password=False)),
            "database_timeout_seconds": 60,
        }
    )
    admin = create_engine(base)
    engine = create_engine(scoped)
    sessions = create_sessions(engine)
    os.environ["CAREERRADAR_DATABASE_URL"] = scoped_url.render_as_string(hide_password=False)
    calls = 0

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def count(*args: object) -> None:
        nonlocal calls
        calls += 1

    try:
        async with admin.begin() as connection:
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
        await asyncio.to_thread(command.upgrade, Config("alembic.ini"), "head")
        async with engine.begin() as connection:
            db_version = await connection.scalar(text("SHOW server_version"))
            for seed in SEED:
                await connection.execute(text(seed), {"jobs": size})
        async with sessions.begin() as session:
            await rebuild_intelligence(session)
        async with engine.begin() as connection:
            await connection.execute(text("ANALYZE"))
        async with sessions() as session:
            all_rows = await session.execute(eligible_postings())
            catalog = [CandidatePosting(*row) for row in all_rows.tuples()]
        report: dict[str, object] = {}
        total: list[float] = []
        query_counts: Counter[int] = Counter()
        today = datetime.now(UTC).date()
        for name, (role, skills, location, arrangement) in WORKLOAD.items():
            owner = uuid4()
            profile = ProfileData.model_validate(
                {
                    "roles": [{"title": role, "start": "2017", "end": "present"}],
                    "skills": skills,
                    "labels": {"seniority": "senior"},
                }
            )
            preferences = Preferences.model_validate(
                {"locality_ids": [location], "arrangements": [arrangement]}
            )
            async with sessions.begin() as session:
                session.add(User(id=owner, issuer="fixture", subject=name))
                await session.flush()
                session.add(
                    CandidateProfile(
                        user_id=owner, revision=uuid4(), data=profile.model_dump(mode="json")
                    )
                )
                session.add(
                    CandidatePreferences(user_id=owner, **preferences.model_dump(mode="json"))
                )
            started = perf_counter()
            exhaustive = rank_postings(catalog, profile, preferences, WEIGHTS, today, "best")
            reference_ms = (perf_counter() - started) * 1000
            async with sessions() as session:
                started = perf_counter()
                candidates = await retrieve_postings(session, profile)
                retrieval_ms = (perf_counter() - started) * 1000
            ids = {row.posting_id for row in candidates}
            eligible = {item.posting.posting_id for item in exhaustive}
            for sort in ("best", "newest"):
                ordering: RecommendationSort = sort
                reference = (
                    exhaustive
                    if sort == "best"
                    else sorted(
                        exhaustive,
                        key=lambda item: item.posting.discovered_at,
                        reverse=True,
                    )
                )
                expected = [item.posting.posting_id for item in reference[:10]]
                samples = []
                async with sessions() as session:
                    page = await recommendations(session, owner, WEIGHTS, ordering, 10, None)
                for _ in range(repeats):
                    before = calls
                    started = perf_counter()
                    async with sessions() as session:
                        page = await recommendations(session, owner, WEIGHTS, ordering, 10, None)
                    samples.append((perf_counter() - started) * 1000)
                    query_counts[calls - before] += 1
                actual = [item.posting_id for item in page.items]
                total.extend(samples)
                report[f"{name}/{sort}"] = {
                    "candidate_pool": len(ids),
                    "eligible_exhaustive": len(eligible),
                    "candidate_recall_at_10": len(ids.intersection(expected)) / len(expected)
                    if expected
                    else None,
                    "qualified_pool_recall": len(ids.intersection(eligible)) / len(eligible)
                    if eligible
                    else None,
                    "top_10_overlap": len(set(actual).intersection(expected)) / len(expected)
                    if expected
                    else None,
                    "same_order": actual == expected,
                    "returned": len(actual),
                    "retrieval_ms_single": round(retrieval_ms, 2),
                    "exhaustive_rank_ms": round(reference_ms, 2),
                    "service_ms": milliseconds(samples),
                }
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return {
            "postings": size,
            "open_canonical": len(catalog),
            "db_version": db_version,
            "platform": f"{platform.system()} {platform.machine()}",
            "cpu_count": os.cpu_count(),
            "clients": 1,
            "samples": len(total),
            "service_ms": milliseconds(total),
            "recommendation_service_query_counts": dict(query_counts),
            "process_peak_rss_bytes": rss if platform.system() == "Darwin" else rss * 1024,
            "workloads": report,
        }
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        await admin.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=(1000, 10000, 50000), required=True)
    parser.add_argument("--repetitions", type=int, default=6)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("at least one repetition is required")
    args.output.write_text(
        json.dumps(asyncio.run(benchmark(args.jobs, args.repetitions)), indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
