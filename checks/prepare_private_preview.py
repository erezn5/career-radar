"""Release operator command for the dedicated synthetic preview database."""

import asyncio
import json
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from careerradar.config import Settings
from careerradar.db import create_engine
from careerradar.intelligence.fixtures import load_fixture, read_fixture, require_preview_dataset
from careerradar.intelligence.projection import lock_projection, rebuild_intelligence
from sqlalchemy import text
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import AsyncSession


def upgrade(connection: Connection) -> None:
    config = Config("alembic.ini")
    config.attributes["connection"] = connection
    command.upgrade(config, "head")


async def prepare(settings: Settings) -> int:
    settings.validate_preview_database()
    fixture = read_fixture(Path("tests/fixtures/intelligence.json"))
    engine = create_engine(settings)
    try:
        async with engine.begin() as connection, AsyncSession(bind=connection) as session:
            await lock_projection(session)
            if await session.scalar(text("SELECT to_regclass('public.career_sources')")):
                await require_preview_dataset(session)
            await connection.run_sync(upgrade)
            count = await load_fixture(session, fixture)
            await rebuild_intelligence(session)
            await session.flush()
        return count
    finally:
        await engine.dispose()


def main() -> int:
    try:
        count = asyncio.run(prepare(Settings(_env_file=None)))
    except Exception as exc:
        print(f"Preview database preparation failed ({type(exc).__name__})", file=sys.stderr)
        return 1
    print(json.dumps({"synthetic_postings_seeded": count}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
