from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from careerradar.admin import diagnostic_codes
from careerradar.api import create_app
from careerradar.auth import ISSUER, digest
from careerradar.config import Settings
from careerradar.domain import Completeness, EventType, RunStatus, Trigger
from careerradar.intelligence.fixtures import load_fixture, read_fixture
from careerradar.models import CareerSource, CollectionRun, Job, JobEvent, User, UserSession
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select


async def test_admin_is_local_synthetic_read_only_and_reports_exact_metrics(postgres):
    settings, sessions = postgres
    now = datetime.now(UTC)
    token = "a" * 43
    complete_id, historical_id = uuid4(), uuid4()
    async with sessions.begin() as session:
        user = User(issuer=ISSUER, subject="fixture-admin")
        session.add(user)
        await session.flush()
        session.add(
            UserSession(
                token_digest=digest(token), user_id=user.id, expires_at=now + timedelta(hours=1)
            )
        )
        await load_fixture(session, read_fixture(Path("tests/fixtures/intelligence.json")))
        source = await session.scalar(select(CareerSource).where(CareerSource.synthetic.is_(True)))
        assert source is not None
        session.add_all(
            [
                CollectionRun(
                    id=complete_id,
                    source_id=source.id,
                    trigger=Trigger.MANUAL,
                    status=RunStatus.SUCCEEDED,
                    completeness=Completeness.COMPLETE,
                    started_at=now - timedelta(minutes=3),
                    expires_at=now + timedelta(minutes=5),
                    finished_at=now - timedelta(minutes=2),
                    observed_count=4,
                    diagnostics=[],
                ),
                CollectionRun(
                    source_id=source.id,
                    trigger=Trigger.MANUAL,
                    status=RunStatus.FAILED,
                    completeness=Completeness.FAILED,
                    started_at=now - timedelta(minutes=1),
                    expires_at=now + timedelta(minutes=5),
                    finished_at=now,
                    observed_count=None,
                    diagnostics=["private_permission_reference_sentinel"],
                ),
                CollectionRun(
                    id=historical_id,
                    source_id=source.id,
                    trigger=Trigger.MANUAL,
                    status=RunStatus.SUCCEEDED,
                    completeness=Completeness.COMPLETE,
                    started_at=now - timedelta(days=8),
                    expires_at=now - timedelta(days=7, minutes=55),
                    finished_at=now - timedelta(days=8) + timedelta(minutes=1),
                    observed_count=4,
                    diagnostics=[],
                ),
            ]
        )
        await session.flush()
        job = await session.scalar(select(Job.id).where(Job.source_id == source.id).limit(1))
        assert job is not None
        session.add_all(
            [
                JobEvent(
                    job_id=job,
                    run_id=run_id,
                    event_type=kind,
                    occurred_at=when,
                )
                for run_id, kind, when in [
                    (complete_id, EventType.DISCOVERED, now - timedelta(minutes=2)),
                    (complete_id, EventType.CLOSED, now - timedelta(minutes=2)),
                    (historical_id, EventType.DISCOVERED, now - timedelta(days=8)),
                ]
            ]
        )

    app = create_app(
        settings.model_copy(
            update={
                "admin_workspace_enabled": True,
                "auth_enabled": True,
                "auth_google_client_id": "fixture",
                "auth_google_client_secret": SecretStr("fixture"),
                "auth_admin_subjects": frozenset({"fixture-admin"}),
            }
        )
    )
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url="http://127.0.0.1") as client,
    ):
        client.cookies.set("careerradar_session", token)
        overview = (await client.get("/api/v1/admin/overview")).json()
        assert overview["registered_companies"] == 2
        assert overview["registered_sources"] == 3
        assert overview["attempts"] == 2
        assert overview["successful_attempts"] == 1
        assert overview["unsuccessful_attempts"] == 1
        assert overview["success_rate"] == 0.5
        assert overview["failure_rate"] == 0.5
        assert overview["window_discoveries"] == 1
        assert overview["window_closures"] == 1
        assert datetime.fromisoformat(overview["last_complete_collection_at"]) == now - timedelta(
            minutes=2
        )

        first = (await client.get("/api/v1/admin/companies?limit=1&offset=0")).json()
        second = (await client.get("/api/v1/admin/companies?limit=1&offset=1")).json()
        assert first["has_more"] is True
        assert first["items"][0]["id"] != second["items"][0]["id"]
        assert first["items"][0]["authorization_status"] == "reference_recorded"
        assert "permission_reference" not in str(first)

        sources = (await client.get("/api/v1/admin/sources")).json()
        assert all(source["synthetic"] for source in sources["items"])
        runs = (await client.get("/api/v1/admin/collection-runs")).json()
        failed = next(run for run in runs["items"] if run["status"] == "failed")
        assert failed["diagnostics"] == ["collection_failed"]
        assert "private_permission_reference_sentinel" not in str(runs)
        assert failed["duration_ms"] == 60_000
        health = (await client.get("/api/v1/admin/health")).json()
        assert health["database"] == "ready"

        assert (
            await client.get("/api/v1/admin/overview", headers={"x-forwarded-for": "203.0.113.4"})
        ).status_code == 404
        filtered_runs = (
            await client.get("/api/v1/admin/collection-runs?company=fixture-cedar&status=failed")
        ).json()
        assert len(filtered_runs["items"]) == 1
        assert filtered_runs["items"][0]["status"] == "failed"
        remote = AsyncClient(
            transport=ASGITransport(app=app, client=("203.0.113.4", 8080)),
            base_url="http://admin.test",
        )
        async with remote:
            assert (await remote.get("/api/v1/admin/overview")).status_code == 404
        assert (await client.post("/api/v1/admin/overview")).status_code == 405
        schema = (await client.get("/openapi.json")).json()
        admin_paths = [path for path in schema["paths"] if path.startswith("/api/v1/admin/")]
        assert len(admin_paths) == 7
        assert all(set(schema["paths"][path]) == {"get"} for path in admin_paths)

    disabled_app = create_app(settings)
    async with (
        disabled_app.router.lifespan_context(disabled_app),
        AsyncClient(
            transport=ASGITransport(app=disabled_app), base_url="http://127.0.0.1"
        ) as disabled,
    ):
        assert (await disabled.get("/api/v1/admin/overview")).status_code == 404

    remote_database = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://careerradar:unused@db.internal/careerradar",
        admin_workspace_enabled=True,
    )
    remote_database_app = create_app(remote_database)
    async with (
        remote_database_app.router.lifespan_context(remote_database_app),
        AsyncClient(
            transport=ASGITransport(app=remote_database_app),
            base_url="http://127.0.0.1",
        ) as client,
    ):
        assert remote_database_app.state.admin_workspace_enabled is False
        assert (await client.get("/api/v1/admin/overview")).status_code == 404


def test_collection_diagnostics_are_safe_categories():
    assert diagnostic_codes(RunStatus.FAILED) == ["collection_failed"]
    assert diagnostic_codes(RunStatus.ANOMALOUS) == ["anomalous_snapshot"]
    assert diagnostic_codes(RunStatus.SUCCEEDED) == []
