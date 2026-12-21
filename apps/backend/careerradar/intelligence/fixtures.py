"""Load offline, explicitly synthetic source postings through a private command."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit
from uuid import NAMESPACE_URL, uuid5

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    StringConstraints,
    model_validator,
)
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.config import Settings
from careerradar.domain import JobStatus, Provider, Region
from careerradar.intelligence.projection import lock_projection
from careerradar.models import CareerSource, Company, FixtureIdentity, Job
from careerradar.providers.common import normalize
from careerradar.registry import register_company

Slug = Annotated[str, StringConstraints(pattern=r"^[a-z0-9]+(?:-[a-z0-9]+)*$", max_length=60)]
Namespace = Annotated[str, StringConstraints(pattern=r"^[a-z0-9._-]+$", max_length=100)]


class FixturePosting(BaseModel):
    model_config = ConfigDict(extra="forbid")

    external_id: str
    title: str
    url: str
    locations: list[str] = Field(default_factory=list, max_length=20)
    description_html: str = Field(default="", max_length=10_000)
    status: JobStatus = JobStatus.ACTIVE
    published_at: AwareDatetime | None = None
    namespace: Namespace | None = None
    requisition: str | None = Field(default=None, min_length=1, max_length=160)
    verified_apply_url: bool = False

    @model_validator(mode="after")
    def require_scoped_identity(self) -> "FixturePosting":
        host = urlsplit(self.url).hostname or ""
        if not host.endswith(".example") or not self.url.startswith("https://"):
            raise ValueError("Synthetic posting URLs must use an HTTPS .example host")
        if (self.namespace is None) != (self.requisition is None):
            raise ValueError("Requisition identity requires both namespace and value")
        if self.requisition is not None and not self.requisition.isprintable():
            raise ValueError("Invalid requisition value")
        if self.verified_apply_url and urlsplit(self.url).path in {"", "/"}:
            raise ValueError("Verified fixture URLs must identify a specific posting")
        return self


class FixtureBoard(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company: Slug
    name: str
    provider: Provider
    board: Slug
    postings: list[FixturePosting] = Field(min_length=1)

    @model_validator(mode="after")
    def reject_duplicate_postings(self) -> "FixtureBoard":
        if len({item.external_id for item in self.postings}) != len(self.postings):
            raise ValueError("Synthetic board contains duplicate posting IDs")
        return self


class FixtureSet(BaseModel):
    model_config = ConfigDict(extra="forbid")
    boards: list[FixtureBoard] = Field(min_length=1)

    @model_validator(mode="after")
    def reject_duplicate_boards(self) -> "FixtureSet":
        if len({(board.provider, board.board) for board in self.boards}) != len(self.boards):
            raise ValueError("Fixture contains duplicate synthetic boards")
        return self


def read_fixture(path: Path) -> FixtureSet:
    try:
        content = path.read_bytes()
    except OSError:
        raise ValueError("Could not read the synthetic fixture file") from None
    return FixtureSet.model_validate_json(content)


def local_fixture_settings(settings: Settings) -> Settings:
    url = settings.postgres_url()
    addresses = {"localhost": "127.0.0.1", "127.0.0.1": "127.0.0.1", "::1": "::1"}
    if url.host not in addresses or {"host", "hostaddr", "service"} & url.query.keys():
        raise ValueError("Job intelligence commands require a local fixture database")
    target = url.update_query_dict({"hostaddr": addresses[url.host]})
    return settings.model_copy(
        update={"database_url": SecretStr(target.render_as_string(hide_password=False))}
    )


async def require_preview_dataset(session: AsyncSession) -> None:
    unsafe_source = select(CareerSource.id).where(
        ~CareerSource.synthetic
        | CareerSource.enabled
        | ~CareerSource.board_key.startswith("fixture-")
    )
    unsafe_company = select(Company.id).where(~Company.slug.startswith("fixture-"))
    if await session.scalar(unsafe_source.limit(1)) or await session.scalar(
        unsafe_company.limit(1)
    ):
        raise ValueError("Private preview contains non-fixture registry data")


async def load_fixture(
    session: AsyncSession, fixture: FixtureSet, *, observed_at: datetime | None = None
) -> int:
    await lock_projection(session)
    now = observed_at or datetime.now(UTC)
    count = 0
    for board in fixture.boards:
        company = await register_company(session, f"fixture-{board.company}", board.name)
        key = f"fixture-{board.board}"
        source = await session.scalar(
            select(CareerSource).where(
                CareerSource.provider == board.provider,
                CareerSource.region == Region.GLOBAL,
                CareerSource.board_key == key,
            )
        )
        if source is None:
            source = CareerSource(
                company_id=company.id,
                provider=board.provider,
                region=Region.GLOBAL,
                board_key=key,
                permission_reference="local-synthetic-fixture",
                enabled=False,
                synthetic=True,
            )
            session.add(source)
            await session.flush()
        if not source.synthetic or source.company_id != company.id:
            raise ValueError("Fixture source conflicts with an existing board")

        for item in board.postings:
            posting = normalize(
                item.external_id,
                item.title,
                item.locations,
                item.description_html,
                item.url,
                item.published_at,
            )
            values = {
                "title": posting.title,
                "locations": list(posting.locations),
                "description_html": posting.description_html,
                "posting_url": posting.posting_url,
                "source_published_at": posting.source_published_at,
                "last_seen_at": now,
                "last_verified_at": now,
                "status": item.status,
            }
            statement = (
                insert(Job)
                .values(
                    id=uuid5(
                        NAMESPACE_URL,
                        f"careerradar/fixture/{board.provider}/{key}/{posting.external_id}",
                    ),
                    source_id=source.id,
                    external_id=posting.external_id,
                    first_seen_at=now,
                    **values,
                )
                .on_conflict_do_update(constraint="uq_job_source_external", set_=values)
                .returning(Job.id)
            )
            job_id = (await session.scalars(statement)).one()
            identity = {
                "namespace": item.namespace,
                "requisition": item.requisition,
                "verified_apply_url": item.verified_apply_url,
            }
            await session.execute(
                insert(FixtureIdentity)
                .values(job_id=job_id, **identity)
                .on_conflict_do_update(
                    index_elements=[FixtureIdentity.job_id],
                    set_=identity,
                )
            )
            count += 1
    return count
