import json
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from careerradar.config import Settings
from careerradar.domain import Completeness, Provider, Region, SourceSpec
from careerradar.providers.ashby import AshbyAdapter
from careerradar.providers.transport import ProviderHttp

FIXTURE = Path(__file__).parents[1] / "fixtures" / "ashby.json"


async def collect(payload):
    def mock(request):
        assert str(request.url) == "https://api.ashbyhq.com/posting-api/job-board/Fixture"
        return httpx.Response(200, json=payload)

    spec = SourceSpec(uuid4(), Provider.ASHBY, "Fixture", Region.GLOBAL)
    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        return await AshbyAdapter().collect(spec, ProviderHttp(client, Settings(), spec.provider))


async def test_ashby_collects_only_listed_jobs_and_normalizes_publication_time():
    result = await collect(json.loads(FIXTURE.read_text()))
    assert result.completeness == Completeness.COMPLETE
    (job,) = result.jobs
    assert job.external_id == "178b5ca3-d81f-4282-8e79-62035bc1c95a"
    assert job.locations == ("Tel Aviv", "Jerusalem")
    assert job.description_html == "<p>Build a platform</p>"
    assert job.source_published_at == datetime(2026, 7, 10, 0, 15, tzinfo=UTC)


@pytest.mark.parametrize(
    "url",
    ["https://jobs.ashbyhq.com/Fixture/no-id", "https://[invalid", "http://other.example/xyz"],
)
async def test_ashby_bad_posting_url_preserves_the_other_rows(url):
    payload = json.loads(FIXTURE.read_text())
    payload["jobs"].append({**payload["jobs"][0], "jobUrl": url})
    result = await collect(payload)
    assert result.completeness == Completeness.PARTIAL
    assert result.diagnostics == ("invalid_job",)
    assert len(result.jobs) == 1


async def test_ashby_schema_version_change_is_failed():
    result = await collect({"apiVersion": "2", "jobs": []})
    assert result.completeness == Completeness.FAILED
    assert result.diagnostics == ("invalid_board_schema",)
