"""Playwright's disposable HTTPS API with an in-memory Google token exchange."""

import asyncio
import os
from typing import TYPE_CHECKING

import uvicorn
from careerradar.api import create_app
from careerradar.config import Settings
from careerradar.db import create_engine
from pydantic import SecretStr
from sqlalchemy import text

if TYPE_CHECKING:
    from mock_oidc import token_transport
    from prepare_private_preview import prepare
else:
    from checks.mock_oidc import token_transport
    from checks.prepare_private_preview import prepare


async def provision() -> Settings:
    base = Settings(
        _env_file=None,
        private_preview_enabled=False,
        database_url=SecretStr(os.environ["CAREERRADAR_TEST_DATABASE_URL"]),
    )
    url = base.postgres_url()
    if url.host not in {"127.0.0.1", "localhost"} or url.database != "careerradar_test":
        raise ValueError("Playwright preview requires disposable loopback PostgreSQL")
    engine = create_engine(base)
    try:
        async with engine.connect() as connection:
            await connection.execution_options(isolation_level="AUTOCOMMIT")
            if not await connection.scalar(
                text("SELECT 1 FROM pg_database WHERE datname = 'careerradar_preview'")
            ):
                await connection.execute(text("CREATE DATABASE careerradar_preview"))
    finally:
        await engine.dispose()
    settings = Settings(
        _env_file=None,
        database_url=SecretStr(
            url.set(database="careerradar_preview").render_as_string(hide_password=False)
        ),
    )
    await prepare(settings)
    return settings


def main() -> None:
    settings = asyncio.run(provision())
    uvicorn.run(
        create_app(settings, oidc_transport=token_transport()),
        host="127.0.0.1",
        port=8186,
        access_log=False,
        ssl_keyfile=os.environ["CAREERRADAR_TEST_TLS_KEY"],
        ssl_certfile=os.environ["CAREERRADAR_TEST_TLS_CERT"],
    )


if __name__ == "__main__":
    main()
