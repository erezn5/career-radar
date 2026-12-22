import asyncio
import hmac
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime, time
from time import perf_counter
from typing import Annotated, cast
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, ValidationError, computed_field
from sqlalchemy import Select, exists, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerradar import candidate_profile, cv_upload, workspace
from careerradar.admin import (
    AdminOverview,
    AdminPage,
    AnomalyRow,
    CompanyRow,
    QualityReport,
    RunRow,
    SourceRow,
    SystemHealth,
    anomaly_rows,
    diagnostic_codes,
    event_counts,
    quality_report,
    stale_source_count,
)
from careerradar.admin import overview as admin_overview
from careerradar.auth import (
    AUTH_PATH,
    GOOGLE_AUTHORIZE_URL,
    Authentication,
    Destination,
    Locale,
    Profile,
    SessionView,
)
from careerradar.config import MatchingWeights, Settings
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
from careerradar.intelligence.fixtures import local_fixture_settings, require_preview_dataset
from careerradar.intelligence.match_preview import MatchPreview, posting_match
from careerradar.intelligence.recommendations import (
    RecommendationPage,
    RecommendationSort,
    StaleRecommendations,
    recommendations,
)
from careerradar.intelligence.search import CursorError, SearchFilters, SearchPage, search_jobs
from careerradar.logging import configure_logging
from careerradar.models import (
    CareerSource,
    CollectionRun,
    Company,
    Job,
)
from careerradar.pilot import is_pilot_database, pilot_database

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


@asynccontextmanager
async def database_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessions = cast(async_sessionmaker[AsyncSession] | None, request.app.state.sessions)
    if sessions is None:
        raise HTTPException(status_code=503, detail="Database unavailable")
    try:
        async with sessions() as session:
            yield session
    except SQLAlchemyError as exc:
        logger.error("database_query_failed", extra={"fields": {"error_type": type(exc).__name__}})
        raise HTTPException(status_code=503, detail="Database unavailable") from None


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    async with database_session(request) as session:
        yield session


Session = Annotated[AsyncSession, Depends(get_session)]


async def require_job_intelligence(request: Request) -> None:
    if not request.app.state.job_intelligence_enabled:
        raise HTTPException(status_code=404, detail="Not found")
    if getattr(request.state, "preview_service", False):
        async with database_session(request) as session:
            if await require_authentication(request).profile(request, session) is None:
                raise HTTPException(401, "Sign-in required")


def is_direct_loopback(request: Request) -> bool:
    client = request.client
    forwarded = any(
        header in request.headers for header in ("forwarded", "x-forwarded-for", "x-real-ip")
    )
    return client is not None and client.host in {"127.0.0.1", "::1"} and not forwarded


async def require_local_admin(request: Request) -> None:
    if not request.app.state.admin_workspace_enabled or not is_direct_loopback(request):
        raise HTTPException(status_code=404, detail="Not found")


def authentication(request: Request) -> Authentication | None:
    return cast(Authentication | None, request.app.state.authentication)


def require_authentication(request: Request) -> Authentication:
    auth = authentication(request)
    if auth is None:
        raise HTTPException(404, "Not found")
    return auth


async def require_administrator(request: Request, session: Session) -> None:
    auth = authentication(request)
    profile = await auth.profile(request, session) if auth else None
    if profile is None:
        raise HTTPException(401, "Sign-in required")
    if profile.role != "administrator":
        raise HTTPException(403, "Forbidden")


AdminAccess = [Depends(require_local_admin), Depends(require_administrator)]
Auth = Annotated[Authentication, Depends(require_authentication)]


async def require_workspace(request: Request) -> None:
    trusted_request = getattr(request.state, "preview_service", False) or is_direct_loopback(
        request
    )
    if not request.app.state.personal_workspace_enabled or not trusted_request:
        raise HTTPException(404, "Not found")


async def workspace_owner(request: Request, auth: Auth, session: Session) -> UUID:
    if request.method != "GET":
        auth.check_browser_request(request, post=True)
    profile: Profile | None = await auth.profile(request, session)
    if profile is None:
        raise HTTPException(401, "Sign-in required")
    return profile.id


WorkspaceOwner = Annotated[UUID, Depends(workspace_owner)]


class WorkspacePage[T](BaseModel):
    items: list[T]
    has_more: bool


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


def create_app(
    settings: Settings | None = None,
    *,
    oidc_transport: httpx.AsyncBaseTransport | None = None,
    oidc_authorize_url: str = GOOGLE_AUTHORIZE_URL,
    pilot_readback: bool = False,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        config = settings or Settings()
        if pilot_readback:
            pilot_database(config)
            if not config.live_pilot_enabled:
                raise ValueError("Pilot readback requires the manual pilot opt-in")
        elif config.live_pilot_enabled or is_pilot_database(config):
            raise ValueError("The product API cannot serve the pilot database")
        configure_logging(config.log_level)
        admin_enabled = config.admin_workspace_enabled
        workspace_enabled = (
            config.personal_workspace_enabled
            and config.job_intelligence_enabled
            and config.auth_enabled
            and all(
                urlsplit(origin).hostname in {"127.0.0.1", "::1"}
                for origin in (config.auth_frontend_origin, config.auth_api_origin)
            )
        )
        if config.private_preview_enabled:
            workspace_enabled = config.personal_workspace_enabled
        elif admin_enabled or workspace_enabled:
            try:
                config = local_fixture_settings(config)
            except ValueError:
                admin_enabled = False
                workspace_enabled = False
                logger.warning("local_workspaces_require_loopback_database")
        engine = create_engine(config) if config.database_url else None
        sessions = create_sessions(engine) if engine else None
        application.state.sessions = sessions
        application.state.preview = config if config.private_preview_enabled else None
        application.state.job_intelligence_enabled = config.job_intelligence_enabled
        application.state.admin_workspace_enabled = admin_enabled
        application.state.personal_workspace_enabled = workspace_enabled
        application.state.matching_preview_enabled = config.matching_preview_enabled
        application.state.recommendations_enabled = config.recommendations_enabled
        application.state.matching_weights = config.matching_weights
        application.state.cv_max_upload_bytes = config.cv_max_upload_bytes
        application.state.cv_upload_slots = asyncio.Semaphore(2)
        application.state.authentication = (
            Authentication(config, oidc_transport, authorize_url=oidc_authorize_url)
            if config.auth_enabled
            else None
        )
        application.state.database_timeout_seconds = config.database_timeout_seconds
        try:
            if config.private_preview_enabled:
                assert sessions is not None
                async with asyncio.timeout(config.database_timeout_seconds), sessions() as session:
                    await require_preview_dataset(session)
            yield
        finally:
            if engine is not None:
                await engine.dispose()

    application = FastAPI(title="CareerRadar", version="0.1.0", lifespan=lifespan)

    @application.middleware("http")
    async def protect_private_responses(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        preview = cast(Settings | None, request.app.state.preview)
        path = request.url.path
        if preview is not None and not (request.method == "GET" and path in {"/health", "/ready"}):
            tokens = request.headers.getlist("x-careerradar-service")
            allowed = (
                path
                in {
                    f"{AUTH_PATH}/{name}" for name in ("session", "sign-in", "callback", "sign-out")
                }
                or path.startswith("/api/v1/intelligence/")
                or (
                    path.startswith(workspace.WORKSPACE_PATH + "/")
                    and path.rstrip("/") != workspace.WORKSPACE_PATH + "/profile/cv"
                )
            )
            if (
                not allowed
                or len(tokens) != 1
                or not hmac.compare_digest(
                    tokens[0].encode(), preview.preview_service_token.get_secret_value().encode()
                )
                or request.headers.getlist("x-careerradar-origin") != [preview.auth_frontend_origin]
            ):
                return Response(
                    status_code=404,
                    headers={"Cache-Control": "private, no-store", "X-Robots-Tag": "noindex"},
                )
            request.state.preview_service = True
        response = await call_next(request)
        if preview is not None:
            response.headers["Cache-Control"] = "private, no-store"
            response.headers["X-Robots-Tag"] = "noindex, nofollow, noarchive"
            response.headers["Referrer-Policy"] = "no-referrer"
        elif path.startswith((AUTH_PATH + "/", "/api/v1/admin/", workspace.WORKSPACE_PATH + "/")):
            response.headers["Cache-Control"] = "no-store"
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @application.middleware("http")
    async def request_diagnostics(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming_id = request.headers.get("x-correlation-id", "")
        try:
            correlation_id = str(UUID(incoming_id))
        except (ValueError, AttributeError):
            correlation_id = str(uuid4())
        started = perf_counter()
        status = 500
        exception_category: str | None = None
        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        except asyncio.CancelledError:
            exception_category = "cancelled"
            raise
        except TimeoutError:
            exception_category = "timeout"
            raise
        except Exception:
            exception_category = "internal_error"
            raise
        finally:
            if status >= 400 or exception_category is not None:
                logger.warning(
                    "request_diagnostic",
                    extra={
                        "fields": {
                            "request_path": request.url.path,
                            "http_status": status,
                            "duration_ms": round((perf_counter() - started) * 1000),
                            "correlation_id": correlation_id,
                            "exception_category": exception_category,
                        }
                    },
                )

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        if request.url.path.startswith(workspace.WORKSPACE_PATH + "/"):
            return JSONResponse(status_code=422, content={"detail": "Invalid request value"})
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

    @application.get(AUTH_PATH + "/session")
    async def auth_session(request: Request) -> SessionView:
        auth = authentication(request)
        if auth is None:
            return SessionView(enabled=False, user=None)
        async with database_session(request) as session:
            return SessionView(enabled=True, user=await auth.profile(request, session))

    @application.post(AUTH_PATH + "/sign-in")
    async def auth_sign_in(
        request: Request,
        auth: Auth,
        session: Session,
        locale: Locale = "en",
        destination: Destination = "profile",
        job: UUID | None = None,
    ) -> RedirectResponse:
        return await auth.sign_in(request, session, locale, destination, job)

    @application.get(AUTH_PATH + "/callback")
    async def auth_callback(request: Request, auth: Auth, session: Session) -> RedirectResponse:
        return await auth.callback(request, session)

    @application.post(AUTH_PATH + "/sign-out")
    async def auth_sign_out(
        request: Request, auth: Auth, session: Session, locale: Locale = "en"
    ) -> RedirectResponse:
        return await auth.sign_out(request, session, locale)

    personal = APIRouter(prefix=workspace.WORKSPACE_PATH, dependencies=[Depends(require_workspace)])

    @personal.get("/saved")
    async def saved_jobs(
        session: Session,
        owner: WorkspaceOwner,
        posting_id: Annotated[list[UUID] | None, Query(max_length=50)] = None,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
        q: Annotated[str, Query(max_length=120)] = "",
        exclude_tracked: bool = False,
    ) -> WorkspacePage[workspace.SavedVacancy]:
        rows = await workspace.list_saves(
            session,
            owner,
            posting_id or [],
            offset,
            term=q.strip(),
            exclude_tracked=exclude_tracked,
        )
        return WorkspacePage(items=rows[:50], has_more=len(rows) > 50)

    @personal.put("/saved/{posting_id}")
    async def save_job(
        session: Session, owner: WorkspaceOwner, posting_id: UUID
    ) -> workspace.SavedVacancy:
        return await workspace.save(session, owner, posting_id)

    @personal.delete("/saved/{posting_id}", status_code=204)
    async def unsave_job(
        session: Session, owner: WorkspaceOwner, posting_id: UUID, opportunity: bool = False
    ) -> Response:
        await workspace.unsave(session, owner, posting_id, opportunity=opportunity)
        return Response(status_code=204)

    @personal.get("/applications")
    async def applications(
        session: Session,
        owner: WorkspaceOwner,
        status: workspace.ApplicationFilter | None = None,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
        q: Annotated[str, Query(max_length=120)] = "",
        posting_id: UUID | None = None,
    ) -> WorkspacePage[workspace.Application]:
        rows = await workspace.list_applications(
            session, owner, status, offset, term=q.strip(), posting_id=posting_id
        )
        return WorkspacePage(items=rows[:50], has_more=len(rows) > 50)

    @personal.post("/applications/{posting_id}", status_code=201)
    async def add_application(
        session: Session,
        owner: WorkspaceOwner,
        posting_id: UUID,
        values: workspace.ApplicationInput,
    ) -> Response:
        await workspace.add_application(session, owner, posting_id, values)
        return Response(status_code=201)

    @personal.put("/applications/{posting_id}", status_code=204)
    async def edit_application(
        session: Session,
        owner: WorkspaceOwner,
        posting_id: UUID,
        values: workspace.ApplicationInput,
    ) -> Response:
        await workspace.edit_application(session, owner, posting_id, values)
        return Response(status_code=204)

    @personal.patch("/applications/{posting_id}", status_code=204)
    async def move_application(
        session: Session,
        owner: WorkspaceOwner,
        posting_id: UUID,
        values: workspace.ApplicationStage,
    ) -> Response:
        await workspace.move_application(session, owner, posting_id, values)
        return Response(status_code=204)

    @personal.get("/preferences")
    async def preferences(session: Session, owner: WorkspaceOwner) -> workspace.Preferences:
        return await workspace.get_preferences(session, owner)

    @personal.put("/preferences")
    async def update_preferences(
        session: Session, owner: WorkspaceOwner, values: workspace.Preferences
    ) -> workspace.Preferences:
        return await workspace.set_preferences(session, owner, values)

    @personal.get("/profile")
    async def career_profile(
        request: Request, session: Session, owner: WorkspaceOwner
    ) -> candidate_profile.ProfileView:
        limit = cast(int, request.app.state.cv_max_upload_bytes)
        return await candidate_profile.profile_view(session, owner, limit)

    @personal.put(
        "/profile",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {"type": "object", "required": ["revision", "profile"]}
                    }
                },
            },
        },
    )
    async def update_career_profile(
        request: Request, session: Session, owner: WorkspaceOwner
    ) -> candidate_profile.ProfileView:
        if request.headers.get("content-type") != "application/json":
            raise HTTPException(415, "unsupported_type")
        body = await cv_upload.read_private_body(request, candidate_profile.MAX_PROFILE_BYTES)
        try:
            values = candidate_profile.ProfileWrite.model_validate_json(body)
        except ValidationError:
            raise HTTPException(422, "invalid_profile") from None
        limit = cast(int, request.app.state.cv_max_upload_bytes)
        return await candidate_profile.save_profile(session, owner, values, limit)

    @personal.delete("/profile", status_code=204)
    async def remove_career_profile(
        session: Session,
        owner: WorkspaceOwner,
        revision: Annotated[UUID, Header(alias="X-Profile-Revision")],
    ) -> Response:
        await candidate_profile.delete_profile(session, owner, revision)
        return Response(status_code=204)

    @personal.post(
        "/profile/cv",
        openapi_extra={
            "requestBody": {
                "required": True,
                "content": {
                    kind: {"schema": {"type": "string", "format": "binary"}}
                    for kind in sorted(cv_upload.CV_TYPES)
                },
            },
        },
    )
    async def parse_cv(
        request: Request, session: Session, owner: WorkspaceOwner
    ) -> candidate_profile.CvDraft:
        if request.app.state.preview is not None:
            raise HTTPException(404, "Not found")
        content_type = request.headers.get("content-type", "")
        if content_type not in cv_upload.CV_TYPES:
            raise HTTPException(415, "unsupported_type")
        slots = cast(asyncio.Semaphore, request.app.state.cv_upload_slots)
        # The request is authenticated. Release the DB connection while reading and parsing.
        await session.rollback()
        if slots.locked():
            raise HTTPException(429, "parser_busy")
        async with slots:
            limit = cast(int, request.app.state.cv_max_upload_bytes)
            data = await cv_upload.read_private_body(request, limit)
            return await cv_upload.extract_draft(data, content_type)

    async def require_matching_preview(request: Request) -> None:
        if not request.app.state.matching_preview_enabled:
            raise HTTPException(404, "Not found")

    @personal.get("/matches/{posting_id}", dependencies=[Depends(require_matching_preview)])
    async def match_preview(
        request: Request, session: Session, owner: WorkspaceOwner, posting_id: UUID
    ) -> MatchPreview:
        weights = cast(MatchingWeights, request.app.state.matching_weights)
        preview = await posting_match(session, owner, posting_id, weights)
        if preview is None:
            raise HTTPException(404, "Vacancy unavailable")
        return preview

    async def require_recommendations(request: Request) -> None:
        if not request.app.state.recommendations_enabled:
            raise HTTPException(404, "Not found")

    @personal.get(
        "/recommendations",
        dependencies=[Depends(require_matching_preview), Depends(require_recommendations)],
    )
    async def recommended_jobs(
        request: Request,
        session: Session,
        owner: WorkspaceOwner,
        sort: RecommendationSort = "best",
        limit: Annotated[int, Query(ge=1, le=20)] = 10,
        cursor: Annotated[str | None, Query(pattern=r"^[0-9]{1,3}\.[a-f0-9]{32}$")] = None,
    ) -> RecommendationPage:
        weights = cast(MatchingWeights, request.app.state.matching_weights)
        try:
            return await recommendations(session, owner, weights, sort, limit, cursor)
        except StaleRecommendations:
            raise HTTPException(409, "Recommendations changed. Start again.") from None

    application.include_router(personal)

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

    @application.get("/api/v1/admin/overview", dependencies=AdminAccess)
    async def admin_overview_route(session: Session) -> AdminOverview:
        return await admin_overview(session)

    @application.get("/api/v1/admin/companies", dependencies=AdminAccess)
    async def admin_companies(
        session: Session,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
        company: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    ) -> AdminPage[CompanyRow]:
        latest = (
            select(
                CollectionRun.source_id.label("source_id"),
                func.max(CollectionRun.finished_at).label("finished_at"),
            )
            .where(
                CollectionRun.status == RunStatus.SUCCEEDED,
                CollectionRun.completeness == Completeness.COMPLETE,
            )
            .group_by(CollectionRun.source_id)
            .subquery()
        )
        query = (
            select(
                Company.id,
                Company.slug,
                Company.name,
                func.array_agg(func.distinct(CareerSource.provider)).label("providers"),
                func.count(func.distinct(CareerSource.id)).label("source_count"),
                func.count(Job.id).label("total_jobs"),
                func.count(Job.id)
                .filter(Job.status.in_([JobStatus.NEW, JobStatus.ACTIVE]))
                .label("active_jobs"),
                func.max(latest.c.finished_at).label("last_successful_collection_at"),
                func.bool_and(func.length(func.trim(CareerSource.permission_reference)) > 0).label(
                    "authorization_recorded"
                ),
            )
            .join(CareerSource, CareerSource.company_id == Company.id)
            .outerjoin(Job, Job.source_id == CareerSource.id)
            .outerjoin(latest, latest.c.source_id == CareerSource.id)
            .where(CareerSource.synthetic.is_(True))
            .group_by(Company.id, Company.slug, Company.name)
        )
        if company:
            escaped_company = company.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            query = query.where(Company.slug.ilike(f"%{escaped_company}%", escape="\\"))
        rows = list(
            (
                await session.execute(query.order_by(Company.slug).limit(limit + 1).offset(offset))
            ).mappings()
        )
        items = [
            CompanyRow(
                id=row["id"],
                slug=row["slug"],
                name=row["name"],
                providers=sorted(str(provider) for provider in row["providers"] if provider),
                source_count=row["source_count"],
                total_jobs=row["total_jobs"],
                active_jobs=row["active_jobs"],
                last_successful_collection_at=row["last_successful_collection_at"],
                authorization_status="reference_recorded"
                if row["authorization_recorded"]
                else "missing_reference",
            ).model_dump(mode="json")
            for row in rows[:limit]
        ]
        return AdminPage(items=items, limit=limit, offset=offset, has_more=len(rows) > limit)

    @application.get("/api/v1/admin/sources", dependencies=AdminAccess)
    async def admin_sources(
        session: Session,
        company: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
        provider: Provider | None = None,
        enabled: bool | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> AdminPage[SourceRow]:
        latest_attempt = (
            select(CollectionRun.source_id, func.max(CollectionRun.started_at).label("started_at"))
            .group_by(CollectionRun.source_id)
            .subquery()
        )
        latest_complete = (
            select(
                CollectionRun.source_id, func.max(CollectionRun.finished_at).label("finished_at")
            )
            .where(
                CollectionRun.status == RunStatus.SUCCEEDED,
                CollectionRun.completeness == Completeness.COMPLETE,
            )
            .group_by(CollectionRun.source_id)
            .subquery()
        )
        latest_status = select(
            CollectionRun.source_id,
            CollectionRun.status,
            CollectionRun.completeness,
            func.row_number()
            .over(
                partition_by=CollectionRun.source_id,
                order_by=(CollectionRun.started_at.desc(), CollectionRun.id.desc()),
            )
            .label("rank"),
        ).subquery()
        query = select(
            CareerSource.id,
            CareerSource.provider,
            Company.slug.label("company_slug"),
            Company.name.label("company_name"),
            CareerSource.enabled,
            CareerSource.synthetic,
            latest_attempt.c.started_at.label("last_attempt_at"),
            latest_complete.c.finished_at.label("last_complete_at"),
            latest_status.c.status.label("snapshot_status"),
            latest_status.c.completeness.label("snapshot_completeness"),
            CareerSource.revision,
            (func.length(func.trim(CareerSource.permission_reference)) > 0).label(
                "authorization_recorded"
            ),
        ).join(Company, Company.id == CareerSource.company_id)
        query = query.outerjoin(latest_attempt, latest_attempt.c.source_id == CareerSource.id)
        query = query.outerjoin(latest_complete, latest_complete.c.source_id == CareerSource.id)
        query = query.outerjoin(
            latest_status,
            (latest_status.c.source_id == CareerSource.id) & (latest_status.c.rank == 1),
        )
        query = query.where(CareerSource.synthetic.is_(True))
        if company is not None:
            query = query.where(Company.slug == company)
        if provider is not None:
            query = query.where(CareerSource.provider == provider)
        if enabled is not None:
            query = query.where(CareerSource.enabled.is_(enabled))
        rows = list(
            (
                await session.execute(
                    query.order_by(Company.slug, CareerSource.provider, CareerSource.id)
                    .limit(limit + 1)
                    .offset(offset)
                )
            ).mappings()
        )
        items = [
            SourceRow(
                id=row["id"],
                provider=row["provider"],
                company_slug=row["company_slug"],
                company_name=row["company_name"],
                enabled=row["enabled"],
                synthetic=row["synthetic"],
                last_attempt_at=row["last_attempt_at"],
                last_complete_at=row["last_complete_at"],
                snapshot_status=row["snapshot_status"],
                snapshot_completeness=row["snapshot_completeness"],
                revision=row["revision"],
                authorization_status="reference_recorded"
                if row["authorization_recorded"]
                else "missing_reference",
            ).model_dump(mode="json")
            for row in rows[:limit]
        ]
        return AdminPage(items=items, limit=limit, offset=offset, has_more=len(rows) > limit)

    @application.get("/api/v1/admin/collection-runs", dependencies=AdminAccess)
    async def admin_runs(
        session: Session,
        company: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
        provider: Provider | None = None,
        status: RunStatus | None = None,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> AdminPage[RunRow]:
        query = (
            select(
                CollectionRun.id,
                CollectionRun.source_id,
                Company.slug.label("company_slug"),
                CareerSource.provider,
                CollectionRun.trigger,
                CollectionRun.status,
                CollectionRun.completeness,
                CollectionRun.started_at,
                CollectionRun.finished_at,
                CollectionRun.observed_count,
                CollectionRun.anomaly,
            )
            .join(CareerSource, CareerSource.id == CollectionRun.source_id)
            .join(Company, Company.id == CareerSource.company_id)
        )
        query = query.where(CareerSource.synthetic.is_(True))
        if company:
            query = query.where(Company.slug == company)
        if provider:
            query = query.where(CareerSource.provider == provider)
        if status:
            query = query.where(CollectionRun.status == status)
        rows = list(
            (
                await session.execute(
                    query.order_by(CollectionRun.started_at.desc(), CollectionRun.id.desc())
                    .limit(limit + 1)
                    .offset(offset)
                )
            ).mappings()
        )
        counts = await event_counts(session, [row["id"] for row in rows[:limit]])
        items = []
        for row in rows[:limit]:
            by_type = counts.get(row["id"], {})
            finished = row["finished_at"]
            items.append(
                RunRow(
                    id=row["id"],
                    source_id=row["source_id"],
                    company_slug=row["company_slug"],
                    provider=row["provider"],
                    trigger=row["trigger"],
                    status=row["status"],
                    completeness=row["completeness"],
                    started_at=row["started_at"],
                    finished_at=finished,
                    duration_ms=max(0, int((finished - row["started_at"]).total_seconds() * 1000))
                    if finished
                    else None,
                    observed_count=row["observed_count"],
                    discovered_events=by_type.get("discovered", 0),
                    updated_events=by_type.get("updated", 0),
                    lifecycle_events=sum(
                        by_type.get(key, 0)
                        for key in (
                            "activated",
                            "suspected_stale",
                            "verified",
                            "closed",
                            "reopened",
                        )
                    ),
                    diagnostics=diagnostic_codes(row["status"]),
                    anomaly=row["anomaly"],
                ).model_dump(mode="json")
            )
        return AdminPage(items=items, limit=limit, offset=offset, has_more=len(rows) > limit)

    @application.get("/api/v1/admin/data-quality", dependencies=AdminAccess)
    async def admin_quality(session: Session) -> QualityReport:
        return await quality_report(session)

    @application.get("/api/v1/admin/anomalies", dependencies=AdminAccess)
    async def admin_anomalies(
        session: Session,
        limit: Annotated[int, Query(ge=1, le=200)] = 50,
        offset: Annotated[int, Query(ge=0, le=1_000_000)] = 0,
    ) -> AdminPage[AnomalyRow]:
        items, has_more = await anomaly_rows(session, limit, offset)
        return AdminPage(
            items=[item.model_dump(mode="json") for item in items],
            limit=limit,
            offset=offset,
            has_more=has_more,
        )

    @application.get("/api/v1/admin/health", dependencies=AdminAccess)
    async def admin_health(session: Session) -> SystemHealth:
        await session.execute(select(1))
        now = datetime.now(UTC)
        current = await admin_overview(session, now)
        return SystemHealth(
            api="available",
            database="ready",
            last_complete_collection_at=current.last_complete_collection_at,
            enabled_sources=current.enabled_sources,
            stale_enabled_sources=await stale_source_count(session, now),
        )

    return application


app = create_app()
