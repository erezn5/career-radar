import asyncio
import os
from uuid import uuid4

import pytest
from alembic import command
from alembic.config import Config
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from pydantic import SecretStr
from sqlalchemy import text


@pytest.fixture
async def postgres(monkeypatch):
    test_url = os.environ.get("CAREERRADAR_TEST_DATABASE_URL")
    if not test_url:
        pytest.skip("Set CAREERRADAR_TEST_DATABASE_URL to a disposable PostgreSQL database")
    base = Settings(_env_file=None, database_url=SecretStr(test_url))
    schema = f"test_{uuid4().hex}"
    admin = create_engine(base)
    url = base.postgres_url().update_query_dict({"options": f"-c search_path={schema}"})
    scoped_url = url.render_as_string(hide_password=False)
    monkeypatch.setenv("CAREERRADAR_DATABASE_URL", scoped_url)
    settings = Settings(
        _env_file=None,
        database_url=SecretStr(scoped_url),
        provider_requests_per_second={"greenhouse": 100},
        retry_base_seconds=0.001,
        retry_max_seconds=0.01,
    )
    engine = create_engine(settings)
    try:
        async with admin.begin() as connection:
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
        await asyncio.to_thread(command.upgrade, Config("alembic.ini"), "head")
        yield settings, create_sessions(engine)
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        await admin.dispose()
