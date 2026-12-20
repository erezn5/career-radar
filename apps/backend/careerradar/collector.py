import asyncio
import logging
from collections import Counter
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import UUID

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from careerradar.config import Settings
from careerradar.domain import (
    CollectionResult,
    Completeness,
    Provider,
    RunStatus,
    SourceSpec,
    Trigger,
)
from careerradar.lifecycle import apply_jobs
from careerradar.models import CareerSource, CollectionRun
from careerradar.providers.common import Adapter
from careerradar.providers.registry import ADAPTERS
from careerradar.providers.transport import FetchError, ProviderHttp

logger = logging.getLogger(__name__)


class CollectionAuthorization(Protocol):
    def __call__(self, source: SourceSpec, reference: str, *, outbound: bool) -> None: ...


class Collector:
    def __init__(
        self,
        sessions: async_sessionmaker[AsyncSession],
        settings: Settings,
        client: httpx.AsyncClient,
        adapters: Mapping[Provider, Adapter] = ADAPTERS,
        *,
        authorize: CollectionAuthorization | None = None,
    ) -> None:
        self.sessions = sessions
        self.settings = settings
        self.adapters = adapters
        self.authorize = authorize
        self.http = {provider: ProviderHttp(client, settings, provider) for provider in adapters}
        self.concurrency = asyncio.Semaphore(settings.concurrency)

    async def collect(self, trigger: Trigger, source_id: UUID | None = None) -> list[CollectionRun]:
        now = datetime.now(UTC)
        async with self.sessions.begin() as session:
            await session.execute(
                update(CollectionRun)
                .where(CollectionRun.status == RunStatus.RUNNING, CollectionRun.expires_at < now)
                .values(
                    status=RunStatus.ABANDONED,
                    finished_at=now,
                    diagnostics=["run_expired"],
                )
            )
            query = select(CareerSource.id).where(CareerSource.enabled.is_(True))
            if source_id is not None:
                query = query.where(CareerSource.id == source_id)
            source_ids = list(await session.scalars(query.order_by(CareerSource.id)))
        if source_id is not None and not source_ids:
            raise ValueError("Enabled source not found")
        attempts = await asyncio.gather(*(self._collect_source(key, trigger) for key in source_ids))
        if any(run is None for run in attempts):
            raise RuntimeError("One or more source runs could not be recorded")
        return [run for run in attempts if run is not None]

    async def _collect_source(self, source_id: UUID, trigger: Trigger) -> CollectionRun | None:
        async with self.concurrency:
            try:
                return await self._run(source_id, trigger)
            except Exception as exc:
                logger.error(
                    "source_run_record_failed",
                    extra={
                        "fields": {"source_id": str(source_id), "error_type": type(exc).__name__}
                    },
                )
                return None

    async def _run(self, source_id: UUID, trigger: Trigger) -> CollectionRun:
        started_at = datetime.now(UTC)
        async with self.sessions.begin() as session:
            source = await session.get(CareerSource, source_id)
            if source is None:
                raise ValueError("Source no longer exists")
            spec = SourceSpec(source.id, source.provider, source.board_key, source.region)
            revision = source.revision
            reference = source.permission_reference
            run = CollectionRun(
                source_id=source.id,
                trigger=trigger,
                status=RunStatus.RUNNING if source.enabled else RunStatus.SUPERSEDED,
                finished_at=None if source.enabled else started_at,
                diagnostics=[] if source.enabled else ["source_disabled"],
                started_at=started_at,
                expires_at=started_at
                + timedelta(seconds=self.settings.source_timeout_seconds + 60),
            )
            session.add(run)

        if not source.enabled:
            return run

        result = await self._fetch(spec, reference)
        try:
            run = await self._finish(run.id, source_id, revision, result)
        except Exception as exc:
            logger.error(
                "snapshot_persistence_failed",
                extra={"fields": {"run_id": str(run.id), "error_type": type(exc).__name__}},
            )
            run = await self._finish(
                run.id, source_id, revision, CollectionResult.failed("persistence_error")
            )
        level = {
            RunStatus.FAILED: logging.ERROR,
            RunStatus.PARTIAL: logging.WARNING,
            RunStatus.ANOMALOUS: logging.WARNING,
        }.get(run.status, logging.INFO)
        logger.log(
            level,
            "source_run_finished",
            extra={
                "fields": {
                    "run_id": str(run.id),
                    "source_id": str(source_id),
                    "provider": spec.provider,
                    "status": run.status,
                    "completeness": run.completeness,
                    "observed_count": run.observed_count,
                    "diagnostics": run.diagnostics,
                }
            },
        )
        return run

    def _authorize(self, spec: SourceSpec, reference: str, *, outbound: bool = False) -> None:
        if self.authorize is None:
            raise FetchError("pilot_authorization_required")
        self.authorize(spec, reference, outbound=outbound)

    async def _fetch(self, spec: SourceSpec, reference: str) -> CollectionResult:
        adapter = self.adapters.get(spec.provider)
        if adapter is None or spec.region not in adapter.regions:
            return CollectionResult.failed("unsupported_source")
        try:
            self._authorize(spec, reference)
            shared = self.http[spec.provider]
            scoped = ProviderHttp(
                shared.client,
                self.settings,
                spec.provider,
                limiter=shared.limiter,
                before_request=lambda: self._authorize(spec, reference, outbound=True),
            )
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self.settings.source_timeout_seconds
            async with asyncio.timeout_at(deadline):
                result = await adapter.collect(spec, scoped)
                if loop.time() >= deadline:
                    return CollectionResult.failed("source_timeout")
                for code in result.diagnostics:
                    if code.startswith("pilot_") or code in {"http_401", "http_403"}:
                        return CollectionResult.failed(code)
                return result
        except TimeoutError:
            return CollectionResult.failed("source_timeout")
        except FetchError as exc:
            return CollectionResult.failed(exc.code)
        except Exception as exc:
            logger.error(
                "adapter_error",
                extra={"fields": {"source_id": str(spec.id), "error_type": type(exc).__name__}},
            )
            return CollectionResult.failed("unexpected_adapter_error")

    async def _finish(
        self, run_id: UUID, source_id: UUID, revision: int, result: CollectionResult
    ) -> CollectionRun:
        async with self.sessions.begin() as session:
            source = (
                await session.scalars(
                    select(CareerSource).where(CareerSource.id == source_id).with_for_update()
                )
            ).one()
            run = (
                await session.scalars(
                    select(CollectionRun).where(CollectionRun.id == run_id).with_for_update()
                )
            ).one()
            if run.status is not RunStatus.RUNNING:
                return run

            now = datetime.now(UTC)
            if now >= run.expires_at:
                run.finished_at = now
                run.status = RunStatus.ABANDONED
                run.diagnostics = ["run_expired"]
                return run

            posting_counts = Counter(job.external_id for job in result.jobs)
            observed = {
                job.external_id: job for job in result.jobs if posting_counts[job.external_id] == 1
            }
            run.finished_at = now
            run.observed_count = len(observed)
            run.completeness = result.completeness
            run.diagnostics = list(result.diagnostics)

            if result.completeness is Completeness.FAILED:
                run.status = RunStatus.FAILED
                return run
            if not source.enabled or source.revision != revision:
                run.status = RunStatus.SUPERSEDED
                run.diagnostics.append("source_changed")
                return run
            try:
                self._authorize(
                    SourceSpec(source.id, source.provider, source.board_key, source.region),
                    source.permission_reference,
                )
            except FetchError as exc:
                run.status = RunStatus.FAILED
                run.completeness = Completeness.FAILED
                run.observed_count = 0
                run.diagnostics = [exc.code]
                return run
            if len(observed) != len(result.jobs):
                run.completeness = Completeness.PARTIAL
                run.diagnostics.append("duplicate_posting_id")
            run.status = (
                RunStatus.SUCCEEDED
                if run.completeness is Completeness.COMPLETE
                else RunStatus.PARTIAL
            )
            await apply_jobs(session, source, run, observed, now, self.settings)
            return run
