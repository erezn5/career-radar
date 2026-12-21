import os

import pytest
from careerradar.api import create_app
from careerradar.cli import parser, run
from careerradar.config import Settings
from careerradar.db import create_engine
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import text

from checks.mock_oidc import CLIENT_ID, mock_callback, token_transport
from checks.prepare_private_preview import prepare

WEB = "https://preview.example.test"
UPSTREAM = "https://upstream.example.test"
AUTH = "/api/v1/auth"
SERVICE_TOKEN = "s" * 43
SERVICE = {"X-CareerRadar-Service": SERVICE_TOKEN, "X-CareerRadar-Origin": WEB}


def preview_settings(db_url):
    return Settings(
        _env_file=None,
        database_url=SecretStr(db_url),
        private_preview_enabled=True,
        preview_service_token=SecretStr(SERVICE_TOKEN),
        preview_google_email=SecretStr("owner@example.test"),
        auth_enabled=True,
        auth_google_client_id=CLIENT_ID,
        auth_google_client_secret=SecretStr("fixture-secret"),
        auth_api_origin=WEB,
        auth_frontend_origin=WEB,
        job_intelligence_enabled=True,
        personal_workspace_enabled=True,
    )


@pytest.fixture
async def preview_database():
    url = os.environ.get("CAREERRADAR_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set CAREERRADAR_TEST_DATABASE_URL to disposable PostgreSQL")
    base = Settings(_env_file=None, database_url=SecretStr(url))
    engine = create_engine(base)
    settings = preview_settings(
        base.postgres_url()
        .set(database="careerradar_preview")
        .render_as_string(hide_password=False)
    )
    created = False
    try:
        async with engine.connect() as connection:
            await connection.execution_options(isolation_level="AUTOCOMMIT")
            await connection.execute(text("CREATE DATABASE careerradar_preview"))
            created = True
        yield settings
    finally:
        if created:
            async with engine.connect() as connection:
                await connection.execution_options(isolation_level="AUTOCOMMIT")
                await connection.execute(text("DROP DATABASE careerradar_preview"))
        await engine.dispose()


@pytest.mark.parametrize(
    "updates",
    [
        {"private_preview_enabled": True, "live_pilot_enabled": True},
        {"admin_workspace_enabled": True},
        {"preview_service_token": SecretStr("")},
        {"preview_google_email": SecretStr("one@example.test,two@example.test")},
        {"auth_frontend_origin": "https://other.example.test"},
        {"database_url": SecretStr("postgresql://user@localhost/other_database")},
        {"database_url": SecretStr("postgresql://user@untrusted.example/careerradar_preview")},
        {
            "database_url": SecretStr(
                "postgresql://user@ep-preview.neon.tech/careerradar?sslmode=require"
            )
        },
    ],
)
def test_preview_configuration_fails_closed(updates):
    settings = preview_settings(
        "postgresql://fixture@ep-preview.eu-central-1.aws.neon.tech/careerradar"
        "?sslmode=verify-full&sslrootcert=system&channel_binding=require"
    )
    with pytest.raises(ValidationError):
        Settings.model_validate(settings.model_dump() | updates)


def browser(app):
    return AsyncClient(transport=ASGITransport(app=app), base_url=UPSTREAM, headers=SERVICE)


async def sign_in(client, subject, case="success"):
    start = await client.post(f"{AUTH}/sign-in?locale=he&destination=jobs", headers={"Origin": WEB})
    assert start.status_code == 303
    assert "__Host-careerradar_signin=" in start.headers["set-cookie"]
    callback = mock_callback(start.headers["location"], subject, case).removeprefix(WEB)
    return await client.get(callback)


@pytest.mark.integration
async def test_private_preview_uses_verified_identity_and_persists_only_synthetic_jobs(
    preview_database,
):
    settings = preview_database
    initial = await prepare(settings)
    assert initial > 0
    assert await prepare(settings) == initial
    for command_name in ("collect", "schedule", "add-company"):
        args = (
            ["add-company", "should-be-blocked", "Blocked"]
            if command_name == "add-company"
            else [command_name]
        )
        with pytest.raises(ValueError):
            await run(parser().parse_args(args), settings)

    app = create_app(settings, oidc_transport=token_transport())
    jobs = "/api/v1/intelligence/jobs"
    saved = "/api/v1/workspace/saved"
    async with app.router.lifespan_context(app), browser(app) as client:
        async with AsyncClient(transport=ASGITransport(app=app), base_url=UPSTREAM) as direct:
            assert (await direct.get("/health")).status_code == 200
            assert (await direct.get("/ready")).json() == {"status": "ready"}
            assert (
                await direct.get(
                    jobs, headers={"X-CareerRadar-Origin": WEB, "Host": "preview.example.test"}
                )
            ).status_code == 404
        for endpoint in ("/docs", "/openapi.json", "/api/v1/jobs", "/api/v1/admin/overview"):
            assert (await client.get(endpoint)).status_code == 404
        assert (await client.get(jobs)).status_code == 401
        assert (await client.post(f"{AUTH}/sign-in")).status_code == 403
        assert (
            await client.get(jobs, headers={"X-CareerRadar-Service": "t" * 43})
        ).status_code == 404
        for subject, case in (("other", "success"), ("owner", "unverified_email")):
            rejected = await sign_in(client, subject, case)
            assert rejected.headers["location"].startswith(f"{WEB}/he/sign-in?status=failed")
            assert (await client.get(f"{AUTH}/session")).json()["user"] is None
        accepted = await sign_in(client, "owner")
        assert accepted.headers["location"] == f"{WEB}/he/jobs"
        assert len(accepted.headers.get_list("set-cookie")) == 2
        assert (await client.get(f"{AUTH}/session")).json()["user"]["role"] == "candidate"
        listed = await client.get(jobs)
        assert listed.status_code == 200
        assert listed.headers["cache-control"] == "private, no-store"
        assert listed.headers["x-robots-tag"].startswith("noindex")
        postings = listed.json()["items"]
        assert postings and len({item["posting_id"] for item in postings}) == len(postings)
        posting_id = postings[0]["posting_id"]
        assert (await client.put(f"{saved}/{posting_id}")).status_code == 403
        assert (await client.put(f"{saved}/{posting_id}", headers={"Origin": WEB})).is_success
        assert (
            await client.post("/api/v1/workspace/profile/cv", headers={"Origin": WEB})
        ).status_code == 404
        assert (await client.get("/api/v1/workspace/recommendations")).status_code == 404
        assert (await client.get(f"/api/v1/workspace/matches/{posting_id}")).status_code == 404
        cookie = client.cookies.get("__Host-careerradar_session")
        assert cookie
        client.cookies.clear()

    restarted = create_app(settings, oidc_transport=token_transport())
    async with restarted.router.lifespan_context(restarted), browser(restarted) as client:
        client.cookies.set("__Host-careerradar_session", cookie)
        assert (await client.get(saved)).json()["items"]
        assert (await client.post(f"{AUTH}/sign-out", headers={"Origin": WEB})).status_code == 303
        assert (await client.get(saved)).status_code == 401
        client.cookies.set("__Host-careerradar_session", cookie)
        assert (await client.get(saved)).status_code == 401

    engine = create_engine(settings)
    try:
        async with engine.begin() as connection:
            await connection.execute(text("UPDATE career_sources SET synthetic = false"))
        with pytest.raises(ValueError, match="non-fixture"):
            async with restarted.router.lifespan_context(restarted):
                pytest.fail("Started on non-synthetic data")
        with pytest.raises(ValueError, match="non-fixture"):
            await prepare(settings)
    finally:
        await engine.dispose()
