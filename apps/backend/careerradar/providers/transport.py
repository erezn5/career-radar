import asyncio
import json
import random
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx

from careerradar.config import Settings
from careerradar.domain import Provider

PROVIDER_HOSTS = {
    Provider.GREENHOUSE: frozenset({"boards-api.greenhouse.io"}),
    Provider.LEVER: frozenset({"api.lever.co", "api.eu.lever.co"}),
    Provider.ASHBY: frozenset({"api.ashbyhq.com"}),
}


class FetchError(Exception):
    def __init__(self, code: str, *, retryable: bool = False, retry_after: float = 0) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable
        self.retry_after = retry_after


class RateLimiter:
    def __init__(self, requests_per_second: float) -> None:
        self.spacing = 1 / requests_per_second
        self.next_request = 0.0
        self.lock = asyncio.Lock()

    async def acquire(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            async with self.lock:
                now = loop.time()
                delay = self.next_request - now
                if delay <= 0:
                    self.next_request = now + self.spacing
                    return
            await asyncio.sleep(delay)

    def pause(self, delay: float) -> None:
        self.next_request = max(self.next_request, asyncio.get_running_loop().time() + delay)


def retry_after_seconds(header: str | None, now: datetime) -> float:
    if not header:
        return 0
    if header.isascii() and header.isdecimal():
        # Bound unreasonable values while still declining an immediate retry.
        return float(min(int(header[:10]), 86400))
    try:
        date = parsedate_to_datetime(header)
        if date.tzinfo is None:
            date = date.replace(tzinfo=UTC)
        return max(0, min((date - now).total_seconds(), 86400))
    except (ValueError, TypeError, OverflowError):
        return 0


class ProviderHttp:
    def __init__(
        self,
        client: httpx.AsyncClient,
        settings: Settings,
        provider: Provider,
        *,
        limiter: RateLimiter | None = None,
        before_request: Callable[[], None] | None = None,
    ) -> None:
        self.client = client
        self.settings = settings
        self.provider = provider
        self.limiter = limiter or RateLimiter(
            settings.provider_requests_per_second.get(provider, 2.0)
        )
        self.before_request = before_request

    async def get_json(self, url: str, *, params: dict[str, str | int] | None = None) -> object:
        try:
            target = httpx.URL(url)
        except httpx.InvalidURL:
            raise FetchError("unsafe_endpoint") from None
        if (
            target.scheme != "https"
            or target.host not in PROVIDER_HOSTS[self.provider]
            or target.userinfo
            or target.port not in {None, 443}
            or target.fragment
        ):
            raise FetchError("unsafe_endpoint")
        for attempt in range(self.settings.max_attempts):
            await self.limiter.acquire()
            if self.before_request is not None:
                self.before_request()
            try:
                loop = asyncio.get_running_loop()
                deadline = loop.time() + self.settings.request_timeout_seconds
                async with asyncio.timeout_at(deadline):
                    payload = await self._request(target, params)
                    if loop.time() >= deadline:
                        raise FetchError("request_timeout", retryable=True)
                    return payload
            except (TimeoutError, httpx.TimeoutException):
                error = FetchError("request_timeout", retryable=True)
            except httpx.RequestError:
                error = FetchError("network_error", retryable=True)
            except FetchError as exc:
                error = exc
            if (
                not error.retryable
                or attempt + 1 == self.settings.max_attempts
                or error.retry_after > self.settings.retry_max_seconds
            ):
                raise error
            cap = min(
                self.settings.retry_max_seconds, self.settings.retry_base_seconds * 2**attempt
            )
            await asyncio.sleep(max(error.retry_after, random.uniform(0, cap)))
        raise AssertionError("max_attempts must be positive")

    async def _request(self, target: httpx.URL, params: dict[str, str | int] | None) -> object:
        async with self.client.stream("GET", target, params=params, follow_redirects=False) as res:
            if res.status_code in {429, 503}:
                delay = retry_after_seconds(res.headers.get("Retry-After"), datetime.now(UTC))
                if res.status_code == 429:
                    self.limiter.pause(delay or self.settings.retry_base_seconds)
                elif delay:
                    self.limiter.pause(delay)
                code = "rate_limited" if res.status_code == 429 else "http_503"
                raise FetchError(code, retryable=True, retry_after=delay)
            if res.status_code != 200:
                raise FetchError(
                    f"http_{res.status_code}", retryable=res.status_code in {408, 500, 502, 504}
                )
            media_type = res.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if not (
                media_type == "application/json"
                or (media_type.startswith("application/") and media_type.endswith("+json"))
            ):
                raise FetchError("unexpected_content_type")
            if res.headers.get("Content-Encoding", "identity").strip().lower() != "identity":
                raise FetchError("unsupported_content_encoding")
            declared_size = res.headers.get("Content-Length", "")
            if (
                declared_size.isascii()
                and declared_size.isdecimal()
                and (
                    len(declared_size) > 12 or int(declared_size) > self.settings.max_response_bytes
                )
            ):
                raise FetchError("response_too_large")

            body = bytearray()
            async for chunk in res.aiter_bytes():
                if len(body) + len(chunk) > self.settings.max_response_bytes:
                    raise FetchError("response_too_large")
                body.extend(chunk)
        try:
            return json.loads(
                body.decode("utf-8"),
                object_pairs_hook=unique_json_object,
                parse_constant=reject_json_constant,
            )
        except (ValueError, RecursionError):
            raise FetchError("invalid_json") from None


def unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON property")
        result[key] = value
    return result


def reject_json_constant(value: str) -> object:
    raise ValueError("Nonstandard JSON number")


def create_http_client(settings: Settings) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        timeout=httpx.Timeout(settings.request_timeout_seconds),
        limits=httpx.Limits(max_connections=settings.concurrency),
        follow_redirects=False,
        trust_env=False,
        headers={
            "Accept": "application/json",
            "Accept-Encoding": "identity",
            "User-Agent": "CareerRadar/0.1",
        },
    )
