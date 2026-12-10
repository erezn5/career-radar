from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class Provider(StrEnum):
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ASHBY = "ashby"


class Region(StrEnum):
    GLOBAL = "global"
    EU = "eu"


class Completeness(StrEnum):
    COMPLETE = "complete"
    PARTIAL = "partial"
    FAILED = "failed"


class RunStatus(StrEnum):
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    PARTIAL = "partial"
    FAILED = "failed"
    ANOMALOUS = "anomalous"
    SUPERSEDED = "superseded"
    ABANDONED = "abandoned"


class Trigger(StrEnum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"


class JobStatus(StrEnum):
    NEW = "new"
    ACTIVE = "active"
    SUSPECTED_STALE = "suspected_stale"
    CLOSED = "closed"


class EventType(StrEnum):
    DISCOVERED = "discovered"
    ACTIVATED = "activated"
    UPDATED = "updated"
    SUSPECTED_STALE = "suspected_stale"
    VERIFIED = "verified"
    CLOSED = "closed"
    REOPENED = "reopened"


@dataclass(frozen=True, slots=True)
class SourceSpec:
    id: UUID
    provider: Provider
    board_key: str
    region: Region


@dataclass(frozen=True, slots=True)
class NormalizedJob:
    external_id: str
    title: str
    locations: tuple[str, ...]
    description_html: str
    posting_url: str
    source_published_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class CollectionResult:
    jobs: tuple[NormalizedJob, ...]
    completeness: Completeness
    diagnostics: tuple[str, ...] = ()

    @classmethod
    def failed(cls, code: str) -> "CollectionResult":
        return cls((), Completeness.FAILED, (code,))
