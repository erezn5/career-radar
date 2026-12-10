"""Reproduce the local PostgreSQL search benchmark with synthetic postings only."""

import argparse
import asyncio
import json
import os
import platform
import resource
import statistics
from math import ceil
from pathlib import Path
from time import perf_counter
from typing import Any
from uuid import uuid4

from alembic import command
from alembic.config import Config
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from careerradar.intelligence.fixtures import local_fixture_settings
from careerradar.intelligence.projection import lock_projection, rebuild_intelligence
from careerradar.intelligence.search import SearchFilters, search_jobs
from pydantic import SecretStr
from sqlalchemy import event, text

JOBS_PER_COMPANY = 250
SEED = (
    """
    INSERT INTO companies (id, slug, name)
    SELECT md5('benchmark-company-' || n)::uuid, 'fixture-bench-' || n,
           'Synthetic Benchmark Company ' || n
    FROM generate_series(0, (:jobs - 1) / 250) AS n
    """,
    """
    INSERT INTO career_sources (id, company_id, provider, region, board_key,
                                permission_reference, enabled, synthetic)
    SELECT md5('benchmark-board-' || n)::uuid, md5('benchmark-company-' || n)::uuid,
           (ARRAY['greenhouse','lever','ashby'])[1 + n % 3], 'global',
           'fixture-bench-' || n, 'local-synthetic-fixture', false, true
    FROM generate_series(0, (:jobs - 1) / 250) AS n
    """,
    """
    INSERT INTO jobs (id, source_id, external_id, title, locations, description_html,
                      posting_url, first_seen_at, last_seen_at, last_verified_at,
                      source_published_at, status)
    SELECT md5('benchmark-job-' || n)::uuid,
           md5('benchmark-board-' || ((n - 1) / 250))::uuid, n::text,
           (ARRAY['Senior Backend Software Engineer', 'מהנדסת נתונים בכירה',
             'Product Manager', 'Platform Engineer', 'Security Analyst', 'Quality Assurance Intern',
             'Frontend Developer', 'Product Designer', 'Junior Data Engineer', 'Staff SRE',
             'Senior C++ Developer', 'מפתחת תוכנה Backend', 'Design Director'])[1 + n % 13]
           || CASE WHEN n % 997 = 0 THEN ' Quasar' ELSE '' END,
           jsonb_build_array((ARRAY['Tel Aviv','חיפה','Jerusalem','Herzliya','Remote, Israel',
                                     'רמת גן','Beer Sheva'])[1 + n % 7]),
           (ARRAY['<p>Python services and event storage.</p>', '<p>ניתוח נתונים ופיתוח תשתיות.</p>',
                   '<p>Research and delivery for mixed Hebrew English teams.</p>'])[1 + n % 3],
           'https://performance.example/jobs/' || n,
           TIMESTAMPTZ '2025-01-01 00:00:00+00' + n * INTERVAL '1 minute',
           TIMESTAMPTZ '2026-01-01 00:00:00+00',
           TIMESTAMPTZ '2026-01-01 00:00:00+00',
           CASE WHEN n % 9 <> 0 THEN
               TIMESTAMPTZ '2024-12-01 00:00:00+00' + n * INTERVAL '1 minute' END,
           CASE WHEN n % 23 = 0 THEN 'closed' ELSE 'active' END
    FROM generate_series(1, :jobs) AS n
    """,
    "INSERT INTO fixture_identities (job_id) SELECT id FROM jobs",
)
WORKLOAD = {
    "broad_english": SearchFilters(q="backend"),
    "filtered_english": SearchFilters(q="engineer", locality_id=5000, seniority="senior"),
    "hebrew": SearchFilters(q="מהנדסת נתונים"),
    "selective": SearchFilters(q="quasar"),
    "provider_text": SearchFilters(q="engineer", provider="lever"),
    "newest": SearchFilters(sort="newest"),
    "company": SearchFilters(company="fixture-bench-1", sort="newest"),
    "historical": SearchFilters(q="backend", status="closed"),
}


def latency(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    return {
        "p50": round(statistics.median(values), 3),
        "p95": round(ordered[ceil(0.95 * len(ordered)) - 1], 3),
        "p99": round(ordered[ceil(0.99 * len(ordered)) - 1], 3),
    }


async def benchmark(size: int, repetitions: int) -> dict[str, Any]:
    test_url = os.environ["CAREERRADAR_TEST_DATABASE_URL"]
    base = local_fixture_settings(Settings(_env_file=None, database_url=SecretStr(test_url)))
    admin = create_engine(base)
    schema = f"intelligence_bench_{uuid4().hex}"
    scoped_url = base.postgres_url().update_query_dict({"options": f"-c search_path={schema}"})
    scoped = base.model_copy(
        update={"database_url": SecretStr(scoped_url.render_as_string(hide_password=False))}
    )
    engine = create_engine(scoped)
    os.environ["CAREERRADAR_DATABASE_URL"] = scoped.postgres_url().render_as_string(
        hide_password=False
    )
    sessions = create_sessions(engine)
    statements: list[tuple[str, Any]] = []

    @event.listens_for(engine.sync_engine, "before_cursor_execute")
    def capture(
        connection: object,
        cursor: object,
        statement: str,
        parameters: Any,
        context: object,
        executemany: bool,
    ) -> None:
        if statement.startswith("SELECT intelligence_documents") and "LIMIT" in statement:
            statements[:] = [(statement, parameters)]

    try:
        async with admin.begin() as connection:
            # Identifier is generated locally from UUID.hex.
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
        await asyncio.to_thread(command.upgrade, Config("alembic.ini"), "head")
        async with engine.begin() as connection:
            version = await connection.scalar(text("SHOW server_version"))
            shared_buffers = await connection.scalar(text("SHOW shared_buffers"))
            for seed in SEED:
                await connection.execute(text(seed), {"jobs": size})
            await connection.execute(text("ANALYZE"))
        started = perf_counter()
        async with sessions.begin() as session:
            projection = await rebuild_intelligence(session)
        build_s = perf_counter() - started
        assert projection["canonical_jobs"] == size
        async with engine.begin() as connection:
            await connection.execute(text("ANALYZE"))
            sizes = {
                name: await connection.scalar(
                    text("SELECT pg_total_relation_size(CAST(:name AS regclass))"), {"name": name}
                )
                for name in (
                    "jobs",
                    "fixture_identities",
                    "canonical_jobs",
                    "canonical_memberships",
                    "intelligence_documents",
                )
            }
            total = await connection.scalar(
                text("""
                SELECT sum(pg_total_relation_size(oid)) FROM pg_class
                WHERE relnamespace = (SELECT oid FROM pg_namespace WHERE nspname = current_schema())
                  AND relkind = 'r'
            """)
            )
        plans: dict[str, Any] = {}
        for name, filters in WORKLOAD.items():
            async with sessions() as session:
                page = await search_jobs(session, filters)
                assert page.items, name
            statement, parameters = statements[0]
            async with engine.connect() as connection:
                result = await connection.exec_driver_sql(
                    "EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON) " + statement,
                    parameters,
                )
                plans[name] = result.scalar_one()[0]
        timings: dict[str, list[float]] = {name: [] for name in WORKLOAD}
        for _ in range(repetitions):
            for name, filters in WORKLOAD.items():
                started = perf_counter()
                async with sessions() as session:
                    await search_jobs(session, filters)
                timings[name].append(1000 * (perf_counter() - started))

        incremental = []
        company = None
        for suffix in (" first", " second", " third"):
            started = perf_counter()
            async with sessions.begin() as session:
                await lock_projection(session)
                company = await session.scalar(
                    text("SELECT id FROM companies WHERE slug = 'fixture-bench-0'")
                )
                await session.execute(
                    text(
                        "UPDATE jobs SET title = title || :suffix WHERE id = md5('benchmark-job-1')::uuid"
                    ),
                    {"suffix": suffix},
                )
                if company is None:
                    raise RuntimeError("Synthetic benchmark company missing")
                counts = await rebuild_intelligence(session, [company])
                assert counts["source_postings"] == min(JOBS_PER_COMPANY, size)
                assert counts["membership_changes"] == 0
            incremental.append(round(perf_counter() - started, 4))
        started = perf_counter()
        async with sessions.begin() as session:
            refreshed = await rebuild_intelligence(session)
            assert refreshed["canonical_jobs"] == size and refreshed["membership_changes"] == 0
        rebuild_s = perf_counter() - started
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return {
            "jobs": size,
            "database": version,
            "shared_buffers": shared_buffers,
            "host": f"{platform.system()} {platform.machine()}",
            "reported_cpus": os.cpu_count(),
            "clients": 1,
            "queries": len(WORKLOAD) * repetitions,
            "projection": projection,
            "initial_build_seconds": round(build_s, 3),
            "rebuild_seconds": round(rebuild_s, 3),
            "incremental_seconds": incremental,
            "storage_bytes": int(total or 0),
            "relation_bytes": sizes,
            "python_peak_rss_bytes": rss if platform.system() == "Darwin" else rss * 1024,
            "search_ms": latency([value for values in timings.values() for value in values]),
            "per_query_ms": {name: latency(values) for name, values in timings.items()},
            "plans": plans,
        }
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        await admin.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, choices=(10_000, 50_000, 100_000), required=True)
    parser.add_argument("--repetitions", type=int, default=30)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions must be positive")
    result = asyncio.run(benchmark(args.jobs, args.repetitions))
    args.output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print(json.dumps({key: value for key, value in result.items() if key != "plans"}))


if __name__ == "__main__":
    main()
