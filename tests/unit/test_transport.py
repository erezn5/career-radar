import asyncio
from datetime import UTC, datetime

import httpx
import pytest
from careerradar.config import Settings
from careerradar.domain import Provider
from careerradar.providers.transport import FetchError, ProviderHttp, retry_after_seconds

URL = "https://boards-api.greenhouse.io/v1/boards/fixture/jobs"


def settings(**overrides):
    return Settings(
        provider_requests_per_second={Provider.GREENHOUSE: 100},
        retry_base_seconds=0.001,
        retry_max_seconds=0.05,
        **overrides,
    )


async def test_retry_timeout_then_server_error_then_success():
    attempts = 0

    async def mock(request):
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise httpx.ReadTimeout("simulated", request=request)
        if attempts == 2:
            return httpx.Response(500)
        return httpx.Response(200, json={"jobs": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        assert await ProviderHttp(client, settings(), Provider.GREENHOUSE).get_json(URL) == {
            "jobs": []
        }
    assert attempts == 3


async def test_wall_clock_timeout_is_bounded():
    async def blocked(request):
        await asyncio.Event().wait()

    async with httpx.AsyncClient(transport=httpx.MockTransport(blocked)) as client:
        provider = ProviderHttp(
            client, settings(max_attempts=1, request_timeout_seconds=0.01), Provider.GREENHOUSE
        )
        with pytest.raises(FetchError, match="request_timeout"):
            await provider.get_json(URL)


async def test_rate_limit_retries_and_applies_shared_provider_cooldown():
    sends = []

    def mock(request):
        sends.append(asyncio.get_running_loop().time())
        if len(sends) == 1:
            return httpx.Response(429)
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        provider = ProviderHttp(client, settings(), Provider.GREENHOUSE)
        assert await provider.get_json(URL) == []
    assert len(sends) == 2
    assert sends[1] - sends[0] >= 0.009


async def test_long_retry_after_does_not_retry_immediately():
    calls = 0

    def mock(request):
        nonlocal calls
        calls += 1
        return httpx.Response(429, headers={"Retry-After": "60"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        provider = ProviderHttp(client, settings(), Provider.GREENHOUSE)
        with pytest.raises(FetchError, match="rate_limited"):
            await provider.get_json(URL)
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.02):
                await provider.get_json(URL)
    assert calls == 1


def test_retry_after_date_and_invalid_value():
    now = datetime(2026, 1, 1, tzinfo=UTC)
    assert retry_after_seconds("Thu, 01 Jan 2026 00:00:30 GMT", now) == 30
    assert retry_after_seconds("invalid", now) == 0
    assert retry_after_seconds("3", now) == 3


@pytest.mark.parametrize(
    "target",
    [
        "https://127.0.0.1/v1/boards/fixture/jobs",
        "https://boards-api.greenhouse.io.evil.example/v1/boards/fixture/jobs",
        "http://boards-api.greenhouse.io/v1/boards/fixture/jobs",
        "https://user@boards-api.greenhouse.io/v1/boards/fixture/jobs",
        "https://boards-api.greenhouse.io:9443/v1/boards/fixture/jobs",
    ],
)
async def test_nonallowlisted_endpoints_fail_before_network(target):
    def mock(request):
        pytest.fail("unexpected outbound HTTP")

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        with pytest.raises(FetchError, match="unsafe_endpoint"):
            await ProviderHttp(client, settings(), Provider.GREENHOUSE).get_json(target)


@pytest.mark.parametrize(
    ("response", "code"),
    [
        (httpx.Response(302, headers={"Location": "https://example.com"}), "http_302"),
        (httpx.Response(200, text="<html>"), "unexpected_content_type"),
        (
            httpx.Response(200, content="{", headers={"Content-Type": "application/json"}),
            "invalid_json",
        ),
        (httpx.Response(200, json={"data": "x" * 1100}), "response_too_large"),
    ],
)
async def test_unusable_responses_do_not_follow_redirects_or_retry(response, code):
    calls = 0

    def mock(request):
        nonlocal calls
        calls += 1
        return response

    async with httpx.AsyncClient(
        transport=httpx.MockTransport(mock), follow_redirects=True
    ) as client:
        with pytest.raises(FetchError, match=code):
            await ProviderHttp(
                client, settings(max_response_bytes=1024), Provider.GREENHOUSE
            ).get_json(URL)
    assert calls == 1


@pytest.mark.parametrize(
    "body",
    [
        b'{"jobs":[1],"jobs":[]}',
        b'{"jobs":[NaN]}',
        b'{"jobs":[Infinity]}',
        b'{"invalid":"\xff"}',
    ],
)
async def test_invalid_or_ambiguous_json_is_rejected(body):
    def mock(request):
        return httpx.Response(200, content=body, headers={"Content-Type": "application/json"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        with pytest.raises(FetchError, match="invalid_json"):
            await ProviderHttp(client, settings(), Provider.GREENHOUSE).get_json(URL)


@pytest.mark.parametrize(
    ("headers", "code"),
    [
        ({"Content-Encoding": "gzip"}, "unsupported_content_encoding"),
        ({"Content-Length": "1025"}, "response_too_large"),
        ({"Content-Type": "text/unexpected+json"}, "unexpected_content_type"),
    ],
)
async def test_rejects_unsupported_or_oversized_response_before_read(headers, code):
    class Unreadable(httpx.AsyncByteStream):
        async def __aiter__(self):
            pytest.fail("response stream should stay unread")
            yield b""

    def mock(request):
        return httpx.Response(
            200, stream=Unreadable(), headers={"Content-Type": "application/json"} | headers
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        with pytest.raises(FetchError, match=code):
            await ProviderHttp(
                client, settings(max_response_bytes=1024), Provider.GREENHOUSE
            ).get_json(URL)


async def test_chunked_body_limit_without_content_length():
    class Chunks(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b"a" * 600
            yield b"b" * 600
            pytest.fail("client read past its size budget")

    def mock(request):
        return httpx.Response(200, stream=Chunks(), headers={"Content-Type": "application/json"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as client:
        with pytest.raises(FetchError, match="response_too_large"):
            await ProviderHttp(
                client, settings(max_response_bytes=1024), Provider.GREENHOUSE
            ).get_json(URL)
