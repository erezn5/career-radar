from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from careerradar.config import Settings

SCHEMA_REVISION = "0008_candidate_profiles"


def create_engine(settings: Settings) -> AsyncEngine:
    timeout = settings.database_timeout_seconds
    url = settings.postgres_url()
    options = (*url.normalized_query.get("options", ()), f"-c statement_timeout={timeout * 1000}")
    return create_async_engine(
        url.difference_update_query(["options"]),
        pool_pre_ping=True,
        hide_parameters=True,
        pool_timeout=timeout,
        connect_args={
            "connect_timeout": timeout,
            "options": " ".join(options),
        },
    )


def create_sessions(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)
