import json
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from careerradar.config import Settings
from careerradar.domain import Completeness, Provider, Region, SourceSpec
from careerradar.providers.lever import LeverAdapter
from careerradar.providers.transport import ProviderHttp

FIXTURE = Path(__file__).parents[1] / "fixtures" / "lever.json"


async def collect(pages, *, page_limit=5):
    calls = []

    def mock(request):
        assert request.url.host == "api.eu.lever.co"
        assert request.url.path == "/v0/postings/fixture"
        assert request.url.params["mode"] == "json"
        assert request.url.params["limit"] == "2"
        calls.append(int(request.url.params["skip"]))
        page = pages[len(calls) - 1]
        if isinstance(page, httpx.Response):
            return page
        return httpx.Response(200, json=page)

    settings = Settings(
        lever_page_size=2,
        lever_max_pages=page_limit,
        provider_requests_per_second={"lever": 100},
        max_attempts=1,
    )
    spec = SourceSpec(uuid4(), Provider.LEVER, "fixture", Region.EU)
    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        result = await LeverAdapter().collect(spec, ProviderHttp(client, settings, spec.provider))
    return result, calls


async def test_lever_collects_to_empty_page_with_an_effective_lower_page_size():
    posting = json.loads(FIXTURE.read_text())
    other = {**posting, "id": str(uuid4())}
    result, offsets = await collect([[posting], [other], []])
    assert offsets == [0, 1, 2]
    assert result.completeness == Completeness.COMPLETE
    assert len(result.jobs) == 2
    assert result.jobs[0].locations == ("Tel Aviv", "Haifa")
    assert "<h3>Skills &amp; tools</h3><ul><li>Python</li></ul>" in result.jobs[0].description_html


@pytest.mark.parametrize(
    ("last_page", "diagnostic"),
    [
        (httpx.Response(503), "http_503"),
        ({"postings": []}, "invalid_page_schema"),
    ],
)
async def test_lever_keeps_verified_rows_when_a_later_page_fails(last_page, diagnostic):
    posting = json.loads(FIXTURE.read_text())
    result, offsets = await collect([[posting], last_page])
    assert offsets == [0, 1]
    assert result.completeness == Completeness.PARTIAL
    assert result.diagnostics == (diagnostic,)
    assert len(result.jobs) == 1


async def test_lever_repeated_posting_ids_make_page_drift_partial():
    posting = json.loads(FIXTURE.read_text())
    result, offsets = await collect([[posting], [posting]])
    assert offsets == [0, 1]
    assert result.completeness == Completeness.PARTIAL
    assert result.diagnostics == ("duplicate_posting_id",)


async def test_lever_page_budget_does_not_verify_absence():
    posting = json.loads(FIXTURE.read_text())
    result, offsets = await collect([[posting]], page_limit=1)
    assert offsets == [0]
    assert result.completeness == Completeness.PARTIAL
    assert result.diagnostics == ("page_limit_reached",)
