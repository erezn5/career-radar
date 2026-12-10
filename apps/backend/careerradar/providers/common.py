import re
from collections.abc import Callable, Iterable
from datetime import datetime
from ipaddress import ip_address
from typing import Protocol

import nh3
from pydantic import AnyHttpUrl, TypeAdapter, ValidationError

from careerradar.domain import CollectionResult, Completeness, NormalizedJob, Region, SourceSpec
from careerradar.providers.transport import ProviderHttp

BOARD_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}")
HTTP_URL = TypeAdapter(AnyHttpUrl)

DESCRIPTION_CLEANER = nh3.Cleaner(
    tags={
        "a",
        "b",
        "blockquote",
        "br",
        "code",
        "div",
        "em",
        "h2",
        "h3",
        "h4",
        "hr",
        "i",
        "li",
        "ol",
        "p",
        "pre",
        "span",
        "strong",
        "ul",
    },
    attributes={"a": {"href", "title"}},
    url_schemes={"http", "https", "mailto"},
    url_relative="deny",
    clean_content_tags={"script", "style", "iframe", "object", "svg", "template"},
    link_rel="noopener noreferrer nofollow",
)


class Adapter(Protocol):
    regions: frozenset[Region]

    async def collect(self, source: SourceSpec, http: ProviderHttp) -> CollectionResult: ...


def checked_board_key(value: str) -> str:
    if not BOARD_KEY.fullmatch(value):
        raise ValueError("Board key must be 1-100 ASCII letters, digits, dashes, or underscores")
    return value


def normalize(
    external_id: str,
    title: str,
    locations: Iterable[str | None],
    description_html: str,
    posting_url: str,
    published_at: datetime | None = None,
) -> NormalizedJob:
    title = " ".join(title.split())
    if not title or len(title) > 500 or "\0" in title:
        raise ValueError("Invalid title")
    if not external_id or len(external_id) > 250 or not external_id.isprintable():
        raise ValueError("Invalid posting ID")
    clean_locations = dict.fromkeys(
        " ".join(location.split()) for location in locations if location
    )
    clean_locations.pop("", None)
    if any(len(location) > 500 or "\0" in location for location in clean_locations):
        raise ValueError("Invalid location")
    if published_at is not None and published_at.utcoffset() is None:
        raise ValueError("Publication timestamp has no timezone")
    # Reject ambiguous inputs before WHATWG-style URL normalization.
    if (
        len(posting_url) > 4096
        or not posting_url.lower().startswith(("https://", "http://"))
        or "\\" in posting_url
        or any(character.isspace() or ord(character) < 32 for character in posting_url)
    ):
        raise ValueError("Unsafe posting URL")
    url = HTTP_URL.validate_python(posting_url)
    host = (url.host or "").strip("[]").rstrip(".")
    if (
        not host
        or "." not in host
        or host.endswith((".localhost", ".local", ".internal"))
        or url.username is not None
        or url.password is not None
        or (url.scheme, url.port) not in {("https", 443), ("http", 80)}
    ):
        raise ValueError("Unsafe posting URL")
    try:
        address = ip_address(host)
    except ValueError:
        pass
    else:
        if not address.is_global:
            raise ValueError("Unsafe posting address")
    for field in (external_id, title, description_html, *clean_locations):
        field.encode("utf-8")
    return NormalizedJob(
        external_id,
        title,
        tuple(clean_locations),
        DESCRIPTION_CLEANER.clean(description_html.replace("\0", "")),
        str(url),
        published_at,
    )


class Snapshot:
    def __init__(self) -> None:
        self.jobs: dict[str, NormalizedJob] = {}
        self.diagnostics: set[str] = set()
        self.conflicting_ids: set[str] = set()

    def add_rows(
        self, rows: Iterable[object], convert: Callable[[object], NormalizedJob | None]
    ) -> None:
        for row in rows:
            try:
                job = convert(row)
            except (ValidationError, ValueError):
                self.diagnostics.add("invalid_job")
                continue
            if job is None or job.external_id in self.conflicting_ids:
                continue
            previous = self.jobs.get(job.external_id)
            if previous is None:
                self.jobs[job.external_id] = job
            else:
                self.diagnostics.add("duplicate_posting_id")
                if previous != job:
                    self.conflicting_ids.add(job.external_id)
                    del self.jobs[job.external_id]

    def result(self, failure: str | None = None) -> CollectionResult:
        if failure:
            self.diagnostics.add(failure)
        if self.diagnostics:
            completeness = Completeness.PARTIAL if self.jobs else Completeness.FAILED
        else:
            completeness = Completeness.COMPLETE
        return CollectionResult(
            tuple(self.jobs.values()), completeness, tuple(sorted(self.diagnostics))
        )
