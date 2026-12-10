import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from careerradar.config import Settings
from careerradar.domain import Completeness, Provider, Region, SourceSpec
from careerradar.providers.greenhouse import GreenhouseAdapter
from careerradar.providers.transport import ProviderHttp

FIXTURE = Path(__file__).parents[1] / "fixtures" / "greenhouse.json"


async def scrape(payload: object):
    def mock(request):
        assert (
            str(request.url)
            == "https://boards-api.greenhouse.io/v1/boards/fixture/jobs?content=true"
        )
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        spec = SourceSpec(uuid4(), Provider.GREENHOUSE, "fixture", Region.GLOBAL)
        return await GreenhouseAdapter().collect(
            spec, ProviderHttp(client, Settings(), spec.provider)
        )


async def test_greenhouse_normalizes_fields_and_sanitizes():
    result = await scrape(json.loads(FIXTURE.read_text()))
    assert result.completeness == Completeness.COMPLETE
    (job,) = result.jobs
    assert job.title == "Software Engineer"
    assert job.external_id == "101"
    assert job.locations == ("Tel Aviv, Israel",)
    assert job.source_published_at is None
    assert (
        job.description_html
        == '<p>Build platforms</p><a rel="noopener noreferrer nofollow">unsafe</a>'
    )


@pytest.mark.parametrize("payload", [{}, {"jobs": []}, {"jobs": {}, "meta": {"total": 0}}])
async def test_bad_greenhouse_envelopes_are_failed(payload):
    result = await scrape(payload)
    assert result.completeness == Completeness.FAILED
    assert result.diagnostics == ("invalid_board_schema",)


async def test_greenhouse_marks_malformed_rows_and_truncated_totals_partial():
    payload = json.loads(FIXTURE.read_text())
    payload["jobs"].append({"id": True})
    payload["meta"]["total"] = 3
    result = await scrape(payload)
    assert result.completeness == Completeness.PARTIAL
    assert len(result.jobs) == 1
    assert result.diagnostics == ("count_mismatch", "invalid_job")


async def test_greenhouse_deduplicates_a_snapshot_without_inferring_absence():
    payload = json.loads(FIXTURE.read_text())
    payload["jobs"] *= 2
    payload["meta"]["total"] = 2
    result = await scrape(payload)
    assert result.completeness == Completeness.PARTIAL
    assert result.diagnostics == ("duplicate_posting_id",)
    assert len(result.jobs) == 1


async def test_greenhouse_accepts_a_verified_empty_board():
    result = await scrape({"jobs": [], "meta": {"total": 0}})
    assert result.completeness == Completeness.COMPLETE
    assert not result.jobs


async def test_greenhouse_does_not_publish_documented_prospect_posts():
    payload = json.loads(FIXTURE.read_text())
    payload["jobs"].append({**payload["jobs"][0], "id": 102, "internal_job_id": None})
    payload["meta"]["total"] = 2
    result = await scrape(payload)
    assert result.completeness == Completeness.COMPLETE
    assert [job.external_id for job in result.jobs] == ["101"]


async def test_greenhouse_does_not_publish_conflicting_copies_of_a_posting():
    payload = json.loads(FIXTURE.read_text())
    original = payload["jobs"][0]
    payload["jobs"] += [{**original, "title": "Conflicting"}, original, {**original, "id": 102}]
    payload["meta"]["total"] = 4
    result = await scrape(payload)
    assert result.completeness == Completeness.PARTIAL
    assert result.diagnostics == ("duplicate_posting_id",)
    assert [job.external_id for job in result.jobs] == ["102"]
