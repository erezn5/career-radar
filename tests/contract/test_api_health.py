import json

from careerradar.api import create_app
from careerradar.config import Settings
from httpx import ASGITransport, AsyncClient


async def test_liveness_and_readiness_are_separate_and_no_trigger_route():
    app = create_app(Settings(_env_file=None, database_url=None))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        assert (await client.get("/health")).json() == {"status": "ok"}
        ready = await client.get("/ready")
        assert ready.status_code == 503
        assert ready.json() == {"status": "not_ready"}
        assert (await client.get("/api/v1/jobs")).status_code == 503
        assert (await client.post("/api/v1/collection-runs")).status_code == 405


async def test_request_validation_does_not_echo_invalid_path_values():
    app = create_app(Settings(_env_file=None, database_url=None))
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        supplied = "private-reference-sentinel"
        response = await client.get(f"/api/v1/jobs/{supplied}")
        assert response.status_code in {422, 503}
        assert supplied not in response.text
        schema = (await client.get("/openapi.json")).json()
        mutations = {
            "/api/v1/auth/sign-in": {"post"},
            "/api/v1/auth/sign-out": {"post"},
            "/api/v1/workspace/saved/{posting_id}": {"put", "delete"},
            "/api/v1/workspace/applications/{posting_id}": {"post", "put", "patch"},
            "/api/v1/workspace/preferences": {"get", "put"},
            "/api/v1/workspace/profile": {"get", "put", "delete"},
            "/api/v1/workspace/profile/cv": {"post"},
        }
        assert mutations.keys() <= schema["paths"].keys()
        for path, operations in schema["paths"].items():
            assert set(operations) == mutations.get(path, {"get"})


async def test_failed_request_diagnostic_is_correlated_and_excludes_query_data(capsys):
    app = create_app(Settings(_env_file=None, database_url=None))
    correlation_id = "4f2f9e80-a157-4a9d-b9ba-a3659519a6c2"
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get(
            "/ready?email=private@example.test",
            headers={"X-Correlation-ID": correlation_id},
        )
    assert response.status_code == 503
    assert response.headers["x-correlation-id"] == correlation_id
    diagnostic = json.loads(capsys.readouterr().err.strip().splitlines()[-1])
    assert diagnostic == {
        "timestamp": diagnostic["timestamp"],
        "level": "WARNING",
        "logger": "careerradar.api",
        "event": "request_diagnostic",
        "request_path": "/ready",
        "http_status": 503,
        "duration_ms": diagnostic["duration_ms"],
        "correlation_id": correlation_id,
        "exception_category": None,
    }
    assert isinstance(diagnostic["duration_ms"], int)
    assert "private@example.test" not in repr(diagnostic)
