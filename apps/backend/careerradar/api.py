import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time
from typing import Annotated, cast
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, computed_field
from sqlalchemy import Select, exists, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerradar.config import Settings
from careerradar.db import SCHEMA_REVISION, create_engine, create_sessions
from careerradar.domain import Completeness, JobStatus, Provider, RunStatus, Trigger
from careerradar.intelligence.candidate import (
    CandidateCompany,
    CandidateOverview,
    CandidatePosting,
    candidate_companies,
    candidate_overview,
    candidate_posting,
)
from careerradar.intelligence.search import CursorError, SearchFilters, SearchPage, search_jobs
from careerradar.logging import configure_logging
from careerradar.models import CareerSource, CollectionRun, Company, Job

logger = logging.getLogger(__name__)


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CompanyResponse(ReadModel):
    id: UUID
    slug: str
    name: str


class JobSummary(ReadModel):
    id: UUID
    company_id: UUID
    company_slug: str
    provider: Provider
    title: str
    locations: list[str]
    posting_url: str
    status: JobStatus
    first_seen_at: datetime
    last_seen_at: datetime
    last_verified_at: datetime
    source_published_at: datetime | None


class JobResponse(JobSummary):
    description_html: str


class RunResponse(ReadModel):
    id: UUID
    source_id: UUID
    provider: Provider
    trigger: Trigger
    status: RunStatus
    completeness: Completeness | None
    started_at: datetime
    finished_at: datetime | None
    observed_count: int | None
    anomaly: bool

    @computed_field  # type: ignore[prop-decorator]
    @property
    def diagnostics(self) -> list[str]:
        code = {
            RunStatus.PARTIAL: "incomplete_snapshot",
            RunStatus.FAILED: "collection_failed",
            RunStatus.ANOMALOUS: "anomalous_snapshot",
            RunStatus.SUPERSEDED: "collection_superseded",
            RunStatus.ABANDONED: "collection_abandoned",
        }.get(self.status)
        return [code] if code else []


class Page[Item](BaseModel):
    items: list[Item]
    limit: int
    offset: int
    has_more: bool


class Pagination(BaseModel):
    limit: int = Query(default=50, ge=1, le=200)
    offset: int = Query(default=0, ge=0, le=1_000_000)


class JobFilters(BaseModel):
    limit: int = Query(default=50, ge=1, le=200)
    offset: int = Query(default=0, ge=0, le=1_000_000)
    company: str | None = Query(default=None, min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")
    location: str | None = Query(default=None, min_length=1, max_length=150, pattern=r"^[^\x00]+$")
    provider: Provider | None = None
    status: JobStatus | None = None
    discovered_from: date | None = None
    discovered_through: date | None = None


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessions = cast(async_sessionmaker[AsyncSession] | None, request.app.state.sessions)
    if sessions is None:
        raise HTTPException(status_code=503, detail="Database unavailable")
    try:
        async with sessions() as session:
            yield session
    except SQLAlchemyError as exc:
        logger.error("database_query_failed", extra={"fields": {"error_type": type(exc).__name__}})
        raise HTTPException(status_code=503, detail="Database unavailable") from None


Session = Annotated[AsyncSession, Depends(get_session)]


async def require_job_intelligence(request: Request) -> None:
    if not request.app.state.job_intelligence_enabled:
        raise HTTPException(status_code=404, detail="Not found")


async def paginate[Item: ReadModel, Row: tuple[object, ...]](
    session: AsyncSession,
    query: Select[Row],
    model: type[Item],
    *,
    limit: int,
    offset: int,
) -> Page[Item]:
    rows = (await session.execute(query.limit(limit + 1).offset(offset))).mappings().all()
    return Page[Item](
        items=[model.model_validate(row) for row in rows[:limit]],
        limit=limit,
        offset=offset,
        has_more=len(rows) > limit,
    )


def job_query(*, detail: bool = False) -> Select[tuple[object, ...]]:
    query = (
        select(
            Job.id,
            Company.id.label("company_id"),
            Company.slug.label("company_slug"),
            CareerSource.provider,
            Job.title,
            Job.locations,
            Job.posting_url,
            Job.status,
            Job.first_seen_at,
            Job.last_seen_at,
            Job.last_verified_at,
            Job.source_published_at,
        )
        .join(CareerSource, Job.source_id == CareerSource.id)
        .join(Company, CareerSource.company_id == Company.id)
        .where(CareerSource.synthetic.is_(False))
    )
    return query.add_columns(Job.description_html) if detail else query


def create_app(settings: Settings | None = None) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        config = settings or Settings()
        configure_logging(config.log_level)
        engine = create_engine(config) if config.database_url else None
        application.state.sessions = create_sessions(engine) if engine else None
        application.state.job_intelligence_enabled = config.job_intelligence_enabled
        application.state.database_timeout_seconds = config.database_timeout_seconds
        try:
            yield
        finally:
            if engine is not None:
                await engine.dispose()

    application = FastAPI(title="CareerRadar", version="0.1.0", lifespan=lifespan)

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": [
                    {"type": error["type"], "loc": error["loc"], "msg": "Invalid request value"}
                    for error in exc.errors()
                ]
            },
        )

    @application.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/ready")
    async def ready(request: Request, response: Response) -> dict[str, str]:
        sessions = cast(async_sessionmaker[AsyncSession] | None, request.app.state.sessions)
        if sessions is not None:
            try:
                async with asyncio.timeout(request.app.state.database_timeout_seconds):
                    async with sessions() as session:
                        revisions = list(
                            await session.scalars(text("SELECT version_num FROM alembic_version"))
                        )
                        if revisions == [SCHEMA_REVISION]:
                            return {"status": "ready"}
            except (SQLAlchemyError, TimeoutError):
                pass
        response.status_code = 503
        return {"status": "not_ready"}

    @application.get("/api/v1/companies")
    async def companies(
        session: Session, pagination: Annotated[Pagination, Query()]
    ) -> Page[CompanyResponse]:
        return await paginate(
            session,
            select(Company.id, Company.slug, Company.name)
            .where(
                ~exists(
                    select(1).where(
                        CareerSource.company_id == Company.id, CareerSource.synthetic.is_(True)
                    )
                )
                | exists(
                    select(1).where(
                        CareerSource.company_id == Company.id, CareerSource.synthetic.is_(False)
                    )
                )
            )
            .order_by(Company.slug),
            CompanyResponse,
            limit=pagination.limit,
            offset=pagination.offset,
        )

    @application.get("/api/v1/jobs")
    async def jobs(session: Session, filters: Annotated[JobFilters, Query()]) -> Page[JobSummary]:
        query = job_query()
        if filters.company is not None:
            query = query.where(Company.slug == filters.company)
        if filters.provider is not None:
            query = query.where(CareerSource.provider == filters.provider)
        if filters.status is not None:
            query = query.where(Job.status == filters.status)
        if filters.location is not None:
            location = func.jsonb_array_elements_text(Job.locations).column_valued(
                joins_implicitly=True
            )
            query = query.where(
                exists(select(1).where(location.icontains(filters.location, autoescape=True)))
            )
        if filters.discovered_from is not None:
            query = query.where(
                Job.first_seen_at >= datetime.combine(filters.discovered_from, time.min, UTC)
            )
        if filters.discovered_through is not None:
            query = query.where(
                Job.first_seen_at <= datetime.combine(filters.discovered_through, time.max, UTC)
            )
        return await paginate(
            session,
            query.order_by(Job.first_seen_at.desc(), Job.id.desc()),
            JobSummary,
            limit=filters.limit,
            offset=filters.offset,
        )

    @application.get("/api/v1/jobs/{job_id}")
    async def job_detail(job_id: UUID, session: Session) -> JobResponse:
        row = (
            (await session.execute(job_query(detail=True).where(Job.id == job_id)))
            .mappings()
            .one_or_none()
        )
        if row is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return JobResponse.model_validate(row)

    @application.get("/api/v1/intelligence/jobs", dependencies=[Depends(require_job_intelligence)])
    async def intelligence_jobs(
        session: Session, filters: Annotated[SearchFilters, Query()]
    ) -> SearchPage:
        try:
            return await search_jobs(session, filters)
        except CursorError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from None

    @application.get(
        "/api/v1/intelligence/jobs/{posting_id}", dependencies=[Depends(require_job_intelligence)]
    )
    async def intelligence_posting(posting_id: UUID, session: Session) -> CandidatePosting:
        posting = await candidate_posting(session, posting_id)
        if posting is None:
            raise HTTPException(status_code=404, detail="Job not found")
        return posting

    @application.get(
        "/api/v1/intelligence/companies", dependencies=[Depends(require_job_intelligence)]
    )
    async def intelligence_companies(session: Session) -> list[CandidateCompany]:
        return await candidate_companies(session)

    @application.get(
        "/api/v1/intelligence/overview", dependencies=[Depends(require_job_intelligence)]
    )
    async def intelligence_overview(session: Session) -> CandidateOverview:
        return await candidate_overview(session)

    @application.get("/api/v1/collection-runs")
    async def runs(
        session: Session,
        company: Annotated[
            str | None, Query(min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")
        ] = None,
        provider: Provider | None = None,
        status: RunStatus | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> Page[RunResponse]:
        query = select(
            CollectionRun.id,
            CollectionRun.source_id,
            CareerSource.provider,
            CollectionRun.trigger,
            CollectionRun.status,
            CollectionRun.completeness,
            CollectionRun.started_at,
            CollectionRun.finished_at,
            CollectionRun.observed_count,
            CollectionRun.anomaly,
        ).join(CareerSource, CollectionRun.source_id == CareerSource.id)
        if company is not None:
            query = query.join(Company, CareerSource.company_id == Company.id).where(
                Company.slug == company
            )
        if provider is not None:
            query = query.where(CareerSource.provider == provider)
        if status is not None:
            query = query.where(CollectionRun.status == status)
        return await paginate(
            session,
            query.order_by(CollectionRun.started_at.desc(), CollectionRun.id.desc()),
            RunResponse,
            limit=limit,
            offset=offset,
        )

    return application


app = create_app()
