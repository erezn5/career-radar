from pathlib import Path

import httpx
import pytest
from careerradar.api import create_app
from careerradar.intelligence.fixtures import load_fixture, read_fixture
from careerradar.intelligence.projection import rebuild_intelligence


@pytest.mark.integration
async def test_candidate_reads_keep_synthetic_details_inside_the_opt_in_preview(postgres):
    settings, sessions = postgres
    async with sessions.begin() as session:
        await load_fixture(
            session, read_fixture(Path(__file__).parents[1] / "fixtures" / "intelligence.json")
        )
        await rebuild_intelligence(session)

    for enabled in (False, True):
        app = create_app(settings.model_copy(update={"job_intelligence_enabled": enabled}))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            base = "/api/v1/intelligence"
            overview = await client.get(f"{base}/overview")
            companies = await client.get(f"{base}/companies")
            search = await client.get(f"{base}/jobs", params={"q": "C++"})
            assert {overview.status_code, companies.status_code, search.status_code} == {
                200 if enabled else 404
            }
            if not enabled:
                continue
            assert overview.json()["open_jobs"] == 7
            assert len(overview.json()["discovery_activity"]) == 7
            assert {item["slug"] for item in companies.json()} == {
                "fixture-cedar",
                "fixture-carmel",
            }
            original = search.json()["items"][0]
            posting_id = original["posting_id"]
            reply = await client.get(f"{base}/jobs/{posting_id}")
            assert reply.status_code == 200
            detail = reply.json()
            assert detail["canonical_id"] == original["canonical_id"]
            assert detail["discovered_at"] == original["canonical_discovered_at"]
            assert detail["source_published_at"] == original["source_published_at"]
            assert detail["description"] == "Build a C++ storage engine."
            assert (await client.get(f"/api/v1/jobs/{posting_id}")).status_code == 404
