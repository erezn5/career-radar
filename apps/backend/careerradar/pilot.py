"""Local, single-board authorization for the manual contract check."""

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from careerradar.config import Settings
from careerradar.domain import Provider, Region, SourceSpec
from careerradar.providers.common import checked_board_key
from careerradar.providers.transport import FetchError

PILOT_PREFIX = "careerradar_pilot_"


def is_pilot_database(settings: Settings) -> bool:
    if not settings.database_url:
        return False
    url = settings.postgres_url()
    databases = (url.database or "", *url.normalized_query.get("dbname", ()))
    return any(name.startswith(PILOT_PREFIX) for name in databases)


def pilot_database(settings: Settings) -> str:
    url = settings.postgres_url()
    name = url.database or ""
    if (
        not re.fullmatch(r"careerradar_pilot_[a-z0-9_]{1,45}", name)
        or url.host not in {"127.0.0.1", "::1"}
        or url.query
        or url.port is None
        or url.username != name
        or not url.password
        or any(
            (
                settings.auth_enabled,
                settings.admin_workspace_enabled,
                settings.job_intelligence_enabled,
                settings.personal_workspace_enabled,
                settings.matching_preview_enabled,
                settings.recommendations_enabled,
            )
        )
    ):
        raise ValueError("Use the dedicated loopback pilot database and role with previews off")
    return name


class PilotApproval(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)

    scope: Literal["two-get-snapshots-and-temporary-full-board-storage"]
    database: str
    provider: Provider
    region: Region
    board_key: str
    permission_reference: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
    starts_at: AwareDatetime
    expires_at: AwareDatetime
    delete_by: AwareDatetime
    min_interval_seconds: int = Field(ge=1, le=86400, strict=True)
    requests_per_second: float = Field(gt=0, le=2, strict=True)
    max_requests: int = Field(ge=2, le=500, strict=True)

    @classmethod
    def load(cls, path: Path) -> "PilotApproval":
        try:
            with path.open("rb") as stream:
                contents = stream.read(8193)
            if len(contents) <= 8192:
                approval = cls.model_validate_json(contents)
                checked_board_key(approval.board_key)
                return approval
        except (OSError, ValueError):
            pass
        raise ValueError("Pilot approval is unavailable or invalid")

    def active(self, now: datetime) -> bool:
        return self.starts_at <= now < self.expires_at <= self.delete_by


class PilotAccess:
    def __init__(self, settings: Settings) -> None:
        path = settings.live_pilot_approval_file
        if not settings.live_pilot_enabled or path is None:
            raise ValueError("Manual pilot requires an explicit opt-in and a private approval file")
        database = pilot_database(settings)
        self.path = path
        self.approval = PilotApproval.load(path)
        if self.approval.database != database:
            raise ValueError("Pilot approval does not match the dedicated database")
        self.requests = 0

    def check(self, provider: Provider, region: Region, board: str, reference: str) -> None:
        approval = self.approval
        try:
            unchanged = PilotApproval.load(self.path) == approval
        except ValueError:
            unchanged = False
        if (
            not unchanged
            or not approval.active(datetime.now(UTC))
            or (provider, region, board, reference)
            != (
                approval.provider,
                approval.region,
                approval.board_key,
                approval.permission_reference,
            )
        ):
            raise FetchError("pilot_authorization_invalid")

    def authorize(self, source: SourceSpec, reference: str, *, outbound: bool) -> None:
        self.check(source.provider, source.region, source.board_key, reference)
        if outbound:
            if self.requests >= self.approval.max_requests:
                raise FetchError("pilot_request_budget_exhausted")
            self.requests += 1
