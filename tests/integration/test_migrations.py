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
        }
        assert expected.issubset(await tables())
        await asyncio.to_thread(command.check, config)
        await asyncio.to_thread(command.downgrade, config, "base")
        assert expected.isdisjoint(await tables())
        await asyncio.to_thread(command.upgrade, config, "head")
        assert expected.issubset(await tables())
    finally:
        await engine.dispose()
