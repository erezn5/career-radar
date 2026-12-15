import asyncio

import pytest
from alembic import command
from alembic.config import Config
from careerradar.db import create_engine
from sqlalchemy import inspect

pytestmark = pytest.mark.integration


async def test_migration_downgrades_and_restores_clean_schema(postgres):
    settings, _ = postgres
    config = Config("alembic.ini")
    engine = create_engine(settings)

    async def tables():
        async with engine.connect() as connection:
            return await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))

    try:
        expected = {
            "companies",
            "career_sources",
            "jobs",
            "collection_runs",
            "job_events",
            "recovery_approvals",
            "canonical_jobs",
            "canonical_memberships",
            "fixture_identities",
            "intelligence_documents",
            "intelligence_state",
            "users",
            "user_sessions",
            "sign_in_attempts",
            "saved_jobs",
            "tracked_applications",
            "candidate_preferences",
            "candidate_profiles",
        }
        assert expected.issubset(await tables())
        await asyncio.to_thread(command.check, config)
        await asyncio.to_thread(command.downgrade, config, "base")
        assert expected.isdisjoint(await tables())
        await asyncio.to_thread(command.upgrade, config, "head")
        assert expected.issubset(await tables())
    finally:
        await engine.dispose()


async def test_recovery_migration_preserves_existing_source_and_jobs(postgres):
    from uuid import uuid4

    from sqlalchemy import text

    settings, _ = postgres
    config = Config("alembic.ini")
    engine = create_engine(settings)
    source_id = uuid4()
    job_id = uuid4()
    try:
        await asyncio.to_thread(command.downgrade, config, "0001_initial")
        async with engine.begin() as connection:
            await connection.execute(
                text("""
                WITH new_company AS (
                    INSERT INTO companies (id, slug, name) VALUES (:company, 'example', 'Example')
                    RETURNING id
                ), new_source AS (
                    INSERT INTO career_sources (id, company_id, provider, region, board_key, permission_reference, revision)
                    SELECT :source, id, 'greenhouse', 'global', 'example', 'fixture', 12 FROM new_company
                    RETURNING id
                )
                INSERT INTO jobs (
                    id, source_id, external_id, title, locations, description_html, posting_url,
                    first_seen_at, last_seen_at, last_verified_at, status
                )
                SELECT :job, id, '123', 'Engineer', '[]', '', 'https://example.com/job', now(), now(), now(), 'active'
                FROM new_source
            """),
                {"company": uuid4(), "source": source_id, "job": job_id},
            )
        await asyncio.to_thread(command.upgrade, config, "head")
        async with engine.connect() as connection:
            assert (await connection.scalar(text("SELECT id FROM jobs"))) == job_id
            assert (await connection.scalar(text("SELECT revision FROM career_sources"))) == 12
            assert (await connection.scalar(text("SELECT synthetic FROM career_sources"))) is False
    finally:
        await engine.dispose()


async def test_search_migration_backfills_existing_documents(postgres):
    from pathlib import Path

    from careerradar.intelligence.fixtures import load_fixture, read_fixture
    from careerradar.intelligence.projection import rebuild_intelligence
    from sqlalchemy import text

    _, sessions = postgres
    config = Config("alembic.ini")
    async with sessions.begin() as session:
        await load_fixture(
            session, read_fixture(Path(__file__).parents[1] / "fixtures/intelligence.json")
        )
        await rebuild_intelligence(session)
        stored = await session.scalar(text("SELECT min(discovered_at) FROM intelligence_documents"))
    await asyncio.to_thread(command.downgrade, config, "0003_intelligence")
    await asyncio.to_thread(command.upgrade, config, "head")
    async with sessions() as session:
        assert (
            await session.scalar(text("SELECT min(discovered_at) FROM intelligence_documents"))
            == stored
        )
        assert await session.scalar(text("SELECT count(*) FROM intelligence_documents")) == 7


async def test_personal_workspace_migration_preserves_phase_33_accounts(postgres):
    from datetime import UTC, datetime, timedelta
    from uuid import uuid4

    from careerradar.auth import ISSUER
    from careerradar.models import SignInAttempt, User, UserSession
    from sqlalchemy import select

    _, sessions = postgres
    config = Config("alembic.ini")
    owner = uuid4()
    expires = datetime.now(UTC) + timedelta(hours=1)
    async with sessions.begin() as session:
        session.add(User(id=owner, issuer=ISSUER, subject="fixture-migration"))
        await session.flush()
        session.add(UserSession(user_id=owner, token_digest="a" * 64, expires_at=expires))
        for key, path in (("b", "/en/profile"), ("c", f"/en/applications?job={uuid4()}")):
            session.add(
                SignInAttempt(
                    token_digest=key * 64,
                    state="state",
                    nonce="nonce",
                    code_verifier="pkce",
                    destination=path,
                    expires_at=expires,
                )
            )
    await asyncio.to_thread(command.downgrade, config, "0006_auth")
    async with sessions() as session:
        assert await session.scalar(select(UserSession.user_id)) == owner
        assert list(await session.scalars(select(SignInAttempt.destination))) == ["/en/profile"]
    await asyncio.to_thread(command.upgrade, config, "head")
    async with sessions() as session:
        assert await session.scalar(select(User.id)) == owner
        assert await session.scalar(select(UserSession.user_id)) == owner
    await asyncio.to_thread(command.check, config)
