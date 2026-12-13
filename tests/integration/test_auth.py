from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlencode, urlsplit

import pytest
from careerradar.api import create_app
from careerradar.auth import digest
from careerradar.config import Settings
from careerradar.models import SignInAttempt, UserSession
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError
from sqlalchemy import select, update

from checks.mock_oidc import CLIENT_ID, mock_callback, token_transport

API = "https://127.0.0.1:8181"
WEB = "https://127.0.0.1:3102"
AUTH = "/api/v1/auth"
COOKIE = "__Host-careerradar_session"


@pytest.fixture
async def authenticated_api(postgres):
    config, sessions = postgres
    settings = Settings(
        _env_file=None,
        database_url=config.database_url,
        admin_workspace_enabled=True,
        auth_enabled=True,
        auth_google_client_id=CLIENT_ID,
        auth_google_client_secret=SecretStr("fixture-secret"),
        auth_api_origin=API,
        auth_frontend_origin=WEB,
        auth_admin_subjects=frozenset({"fixture-admin"}),
    )
    app = create_app(settings, oidc_transport=token_transport())
    async with app.router.lifespan_context(app):
        yield app, sessions


def client_for(app):
    return AsyncClient(transport=ASGITransport(app=app), base_url=API)


async def begin(client, suffix="?locale=he&destination=admin"):
    result = await client.post(f"{AUTH}/sign-in{suffix}", headers={"Origin": WEB})
    assert result.status_code == 303
    assert result.headers["referrer-policy"] == "no-referrer"
    cookie = result.headers["set-cookie"]
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=lax", "Path=/"))
    assert "Domain=" not in cookie
    assert "__Host-careerradar_signin=" in cookie
    return result.headers["location"]


async def login(client, subject):
    callback = mock_callback(await begin(client), subject)
    response = await client.get(callback)
    assert response.status_code == 303
    assert response.headers["location"] == f"{WEB}/he/admin"
    cookie = next(
        value for value in response.headers.get_list("set-cookie") if value.startswith(COOKIE)
    )
    assert all(flag in cookie for flag in ("HttpOnly", "Secure", "SameSite=lax", "Max-Age=28800"))
    return (await client.get(f"{AUTH}/session")).json()["user"]


async def test_guest_candidates_and_admin_are_authorized_by_the_server(authenticated_api):
    app, _ = authenticated_api
    async with client_for(app) as alice, client_for(app) as bob:
        route = "/api/v1/admin/overview"
        assert (await alice.get("/health")).status_code == 200
        assert (await alice.get("/api/v1/jobs")).status_code == 200
        assert (await alice.get(route, headers={"X-Role": "administrator"})).status_code == 401
        alice_profile = await login(alice, "fixture-candidate")
        assert alice_profile["role"] == "candidate"
        assert (await alice.get(route, headers={"X-Role": "administrator"})).status_code == 403
        bob_profile = await login(bob, "fixture-admin")
        assert bob_profile["role"] == "administrator"
        assert (await bob.get(route)).status_code == 200
        assert (await bob.get(route, headers={"Forwarded": "for=203.0.113.1"})).status_code == 404
        query = urlencode({"user_id": bob_profile["id"], "role": "administrator"})
        alice_view = await alice.get(
            f"{AUTH}/session?{query}", headers={"X-User-ID": bob_profile["id"]}
        )
        assert alice_view.json()["user"] == alice_profile
        assert alice_view.headers["cache-control"] == "no-store"
        assert alice_profile["id"] != bob_profile["id"]
        old = alice.cookies.get(COOKIE)
        assert (await login(alice, "fixture-candidate"))["id"] == alice_profile["id"]
        assert old != alice.cookies.get(COOKIE)
        async with client_for(app) as replay:
            replay.cookies.set(COOKIE, old)
            assert (await replay.get(f"{AUTH}/session")).json()["user"] is None


@pytest.mark.parametrize(
    "case",
    [
        "signature",
        "audience",
        "issuer",
        "expired",
        "nonce",
        "malformed",
        "provider_error",
        "timeout",
    ],
)
async def test_oidc_tampering_and_provider_failures_are_safe(authenticated_api, case):
    app, _ = authenticated_api
    async with client_for(app) as client:
        callback = mock_callback(await begin(client), "fixture-admin", case)
        response = await client.get(callback)
        assert response.status_code == 303
        assert response.headers["location"] == f"{WEB}/he/sign-in?status=failed&destination=admin"
        assert "secret" not in response.text
        assert (await client.get(f"{AUTH}/session")).json()["user"] is None


async def test_sign_in_requires_origin_and_one_time_browser_bound_state(authenticated_api):
    app, sessions = authenticated_api
    async with client_for(app) as source, client_for(app) as other:
        sign_in = f"{AUTH}/sign-in"
        assert (await source.post(sign_in)).status_code == 403
        assert (
            await source.post(sign_in, headers={"Origin": "https://elsewhere.example"})
        ).status_code == 403
        assert (await source.get(sign_in)).status_code == 405
        assert (
            await source.post(f"{sign_in}?destination=//example.org", headers={"Origin": WEB})
        ).status_code == 422
        authorization = await begin(source)
        callback = mock_callback(authorization, "fixture-admin")
        assert "status=failed" in (await other.get(callback)).headers["location"]
        wrong_state = callback.replace(parse_qs(urlsplit(callback).query)["state"][0], "z" * 43, 1)
        assert "status=failed" in (await source.get(wrong_state)).headers["location"]
        attempt = source.cookies.get("__Host-careerradar_signin")
        assert (await source.get(callback)).headers["location"] == f"{WEB}/he/admin"
        source.cookies.set("__Host-careerradar_signin", attempt)
        assert "status=failed" in (await source.get(callback)).headers["location"]
        expired_callback = mock_callback(await begin(source), "fixture-admin")
        async with sessions.begin() as session:
            await session.execute(update(SignInAttempt).values(expires_at=datetime.now(UTC)))
        assert "status=failed" in (await source.get(expired_callback)).headers["location"]


async def test_expired_and_signed_out_sessions_cannot_be_reused(authenticated_api):
    app, sessions = authenticated_api
    async with client_for(app) as client, client_for(app) as other:
        await login(client, "fixture-candidate")
        token = client.cookies.get(COOKIE)
        async with sessions.begin() as session:
            stored = await session.scalar(select(UserSession))
            assert stored.token_digest == digest(token)
            stored.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        assert (await client.get(f"{AUTH}/session")).json()["user"] is None
        await login(client, "fixture-admin")
        token = client.cookies.get(COOKIE)
        assert (await client.post(f"{AUTH}/sign-out")).status_code == 403
        assert (await client.get(f"{AUTH}/sign-out")).status_code == 405
        assert (await client.get("/api/v1/admin/overview")).status_code == 200
        result = await client.post(f"{AUTH}/sign-out?locale=he", headers={"Origin": WEB})
        assert result.headers["location"] == f"{WEB}/he"
        assert "Max-Age=0" in result.headers["set-cookie"]
        other.cookies.set(COOKIE, token)
        assert (await other.get(f"{AUTH}/session")).json()["user"] is None
        assert (await other.get("/api/v1/admin/overview")).status_code == 401


@pytest.mark.parametrize(
    "origin",
    [
        "http://remote.example",
        "http://127.0.0.1:3102/",
        "https://user@127.0.0.1",
        "http://127.0.0.1?x=1",
    ],
)
def test_auth_origin_rejects_unsafe_or_ambiguous_values(origin):
    with pytest.raises(ValidationError):
        Settings(
            _env_file=None,
            auth_enabled=True,
            database_url=SecretStr("postgresql://localhost/db"),
            auth_google_client_id=CLIENT_ID,
            auth_google_client_secret=SecretStr("fixture-secret"),
            auth_frontend_origin=origin,
        )


async def test_auth_disabled_is_guest_without_database():
    app = create_app(Settings(_env_file=None))
    async with app.router.lifespan_context(app), client_for(app) as client:
        assert (await client.get(f"{AUTH}/session")).json() == {"enabled": False, "user": None}
        assert (await client.post(f"{AUTH}/sign-in", headers={"Origin": WEB})).status_code == 404
        assert (await client.get("/api/v1/admin/overview")).status_code == 404
