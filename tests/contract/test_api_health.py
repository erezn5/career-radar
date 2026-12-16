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
