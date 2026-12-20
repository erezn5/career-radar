import asyncio
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from careerradar.api import create_app
from careerradar.collector import Collector
from careerradar.domain import EventType, JobStatus, Provider, Region, RunStatus, Trigger
from careerradar.models import CareerSource, CollectionRun, Job, JobEvent, RecoveryApproval
from careerradar.providers.transport import FetchError
from careerradar.recovery import approve_recovery
from careerradar.registry import register_company, register_source
from sqlalchemy import select

pytestmark = pytest.mark.integration


def allow_mock_requests(source, reference, *, outbound):
    assert reference == "Fixture approval"


def mock_collector(sessions, settings, http):
    return Collector(sessions, settings, http, authorize=allow_mock_requests)


def board(*ids, title=None):
    jobs = [
        {
            "id": identifier,
            "title": title if identifier == 1 and title else f"Engineer {identifier}",
            "location": {"name": "Tel Aviv, Israel" if identifier == 1 else "Haifa, Israel"},
            "content": "&lt;p&gt;Description&lt;/p&gt;&lt;img src='https://example.org'&gt;",
            "absolute_url": f"https://job-boards.greenhouse.io/fixture/jobs/{identifier}",
        }
        for identifier in ids
    ]
    return {"jobs": jobs, "meta": {"total": len(jobs)}}


async def setup_source(sessions, key="fixture"):
    async with sessions.begin() as session:
        await register_company(session, "fixture", "Fixture Ltd")
        return await register_source(
            session,
            "fixture",
            Provider.GREENHOUSE,
            key,
            Region.GLOBAL,
            "Fixture approval",
            enabled=True,
        )


async def jobs_and_events(sessions):
    async with sessions() as session:
        jobs = (await session.scalars(select(Job).order_by(Job.external_id))).all()
        events = (await session.scalars(select(JobEvent).order_by(JobEvent.id))).all()
        return {job.external_id: job for job in jobs}, events


async def test_greenhouse_round_trip_and_api_filters(postgres):
    settings, sessions = postgres
    source = await setup_source(sessions)
    await setup_source(sessions, "second-board")
    assert (await setup_source(sessions)).id == source.id

    def mock(request):
        assert "/fixture/jobs" in request.url.path
        return httpx.Response(200, json=board(1, 2, 3))

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        collector = mock_collector(sessions, settings, http)
        (first_run,) = await collector.collect(Trigger.MANUAL, source.id)
        original, _ = await jobs_and_events(sessions)
        assert first_run.status == RunStatus.SUCCEEDED
        assert original["1"].status == JobStatus.NEW
        await collector.collect(Trigger.MANUAL, source.id)
        await collector.collect(Trigger.MANUAL, source.id)

    current, events = await jobs_and_events(sessions)
    assert set(current) == {"1", "2", "3"}
    job = current["1"]
    assert job.id == original["1"].id
    assert job.status == JobStatus.ACTIVE
    assert job.first_seen_at == original["1"].first_seen_at
    assert job.last_seen_at == job.last_verified_at > original["1"].last_seen_at
    assert [event.event_type for event in events if event.job_id == job.id] == [
        EventType.DISCOVERED,
        EventType.ACTIVATED,
    ]

    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        assert (await client.get("/ready")).json() == {"status": "ready"}
        companies = (await client.get("/api/v1/companies")).json()
        assert [row["slug"] for row in companies["items"]] == ["fixture"]
        page1 = (await client.get("/api/v1/jobs", params={"limit": 1})).json()
        page2 = (await client.get("/api/v1/jobs", params={"limit": 1, "offset": 1})).json()
        assert page1["has_more"] and page1["items"][0]["id"] != page2["items"][0]["id"]
        filtered = await client.get(
            "/api/v1/jobs",
            params={
                "company": "fixture",
                "provider": "greenhouse",
                "location": "tel aviv",
                "status": "active",
                "discovered_from": job.first_seen_at.astimezone(UTC).date().isoformat(),
                "discovered_through": job.first_seen_at.astimezone(UTC).date().isoformat(),
            },
        )
        assert filtered.status_code == 200
        assert [row["id"] for row in filtered.json()["items"]] == [str(job.id)]
        assert (await client.get("/api/v1/jobs", params={"location": "%"})).json()["items"] == []
        assert (await client.get("/api/v1/jobs", params={"status": "closed"})).json()["items"] == []
        assert (await client.get("/api/v1/jobs", params={"discovered_from": "2099-01-01"})).json()[
            "items"
        ] == []
        assert (await client.get("/api/v1/jobs", params={"provider": "invalid"})).status_code == 422
        assert (await client.get("/api/v1/jobs?limit=0")).status_code == 422
        detail = await client.get(f"/api/v1/jobs/{job.id}")
        assert detail.json()["description_html"] == "<p>Description</p>"
        assert detail.json()["source_published_at"] is None
        assert (await client.get(f"/api/v1/jobs/{uuid4()}")).status_code == 404
        runs = await client.get(
            "/api/v1/collection-runs?provider=greenhouse&company=fixture&status=succeeded"
        )
        assert len(runs.json()["items"]) == 3
        assert all("permission_reference" not in run for run in runs.json()["items"])


async def test_closure_requires_safe_snapshots_and_reopen_preserves_history(postgres, caplog):
    settings, sessions = postgres
    source = await setup_source(sessions)
    payload = board(1, 2, 3, 4)
    status = 200

    def mock(request):
        return httpx.Response(status, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        collector = mock_collector(sessions, settings, http)

        async def run():
            (result,) = await collector.collect(Trigger.MANUAL, source.id)
            jobs, _ = await jobs_and_events(sessions)
            return result, jobs["1"]

        _, initial = await run()
        payload = board(2, 3, 4)
        _, stale = await run()
        assert stale.status == JobStatus.SUSPECTED_STALE
        assert stale.miss_count == 1

        status = 500
        failed, job = await run()
        assert failed.status == RunStatus.FAILED
        assert job.status == JobStatus.SUSPECTED_STALE and job.miss_count == 1
        status = 200
        payload = {"jobs": []}
        malformed, job = await run()
        assert malformed.status == RunStatus.FAILED and job.miss_count == 1
        payload = board(2, 3, 4)
        payload["meta"]["total"] = 4
        partial, job = await run()
        assert partial.status == RunStatus.PARTIAL and job.miss_count == 1
        assert job.last_verified_at == initial.last_verified_at
        payload = board(4)
        for _ in range(2):
            anomaly, job = await run()
            assert anomaly.status == RunStatus.ANOMALOUS and anomaly.anomaly
            assert job.status == JobStatus.SUSPECTED_STALE and job.miss_count == 1
        assert "source_run_finished" in caplog.text
        async with sessions() as session:
            stored = await session.get(CollectionRun, anomaly.id)
            assert stored.diagnostics == ["unexpected_job_drop"]
            assert (await session.get(CareerSource, source.id)).accepted_count == 3

        payload = board(2, 3, 4)
        _, closed = await run()
        assert closed.status == JobStatus.CLOSED
        payload = board(1, 2, 3, 4, title="Senior Engineer")
        _, reopened = await run()
        assert reopened.status == JobStatus.ACTIVE
        assert reopened.miss_count == 0
        assert reopened.id == initial.id
        assert reopened.first_seen_at == initial.first_seen_at

    _, events = await jobs_and_events(sessions)
    history = [event for event in events if event.job_id == initial.id]
    assert [event.event_type for event in history] == [
        EventType.DISCOVERED,
        EventType.SUSPECTED_STALE,
        EventType.CLOSED,
        EventType.UPDATED,
        EventType.REOPENED,
    ]
    assert history[-2].previous_values == {"title": "Engineer 1"}


async def test_overlapping_snapshots_cannot_both_upsert_or_advance_absence(postgres):
    settings, sessions = postgres
    source = await setup_source(sessions)

    async def overlap(*posting_ids):
        entered = asyncio.Event()
        arrivals = 0

        async def mock(request):
            nonlocal arrivals
            arrivals += 1
            if arrivals == 2:
                entered.set()
            async with asyncio.timeout(5):
                await entered.wait()
            return httpx.Response(200, json=board(*posting_ids))

        async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
            first, second = await asyncio.gather(
                mock_collector(sessions, settings, http).collect(Trigger.MANUAL, source.id),
                mock_collector(sessions, settings, http).collect(Trigger.SCHEDULED, source.id),
            )
        assert {first[0].status, second[0].status} == {RunStatus.SUCCEEDED, RunStatus.SUPERSEDED}

    await overlap(1, 2, 3, 4)
    jobs, events = await jobs_and_events(sessions)
    assert len(jobs) == len(events) == 4
    await overlap(2, 3, 4)
    after, _ = await jobs_and_events(sessions)
    assert after["1"].id == jobs["1"].id
    assert after["1"].miss_count == 1
    assert after["1"].status == JobStatus.SUSPECTED_STALE


async def test_isolates_a_source_error_and_expires_interrupted_work(postgres):
    settings, sessions = postgres
    good = await setup_source(sessions)
    bad = await setup_source(sessions, "bad-board")
    async with sessions.begin() as session:
        stale_run = CollectionRun(
            source_id=bad.id,
            status=RunStatus.RUNNING,
            trigger=Trigger.SCHEDULED,
            started_at=datetime.now(UTC) - timedelta(minutes=5),
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        )
        session.add(stale_run)

    def mock(request):
        if "/bad-board/" in request.url.path:
            raise RuntimeError("simulated unexpected adapter failure")
        return httpx.Response(200, json=board(1))

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        results = await mock_collector(sessions, settings, http).collect(Trigger.SCHEDULED)
    assert {run.source_id: run.status for run in results} == {
        good.id: RunStatus.SUCCEEDED,
        bad.id: RunStatus.FAILED,
    }
    async with sessions() as session:
        expired = await session.get(CollectionRun, stale_run.id)
        assert expired.status == RunStatus.ABANDONED
        assert expired.diagnostics == ["run_expired"]


async def test_registry_dispatches_each_provider_for_one_company(postgres):
    settings, sessions = postgres
    settings = settings.model_copy(
        update={"concurrency": 1, "provider_requests_per_second": dict.fromkeys(Provider, 100)}
    )
    greenhouse = await setup_source(sessions)
    async with sessions.begin() as session:
        lever = await register_source(
            session,
            "fixture",
            Provider.LEVER,
            "fixture",
            Region.EU,
            "Fixture approval",
            enabled=True,
        )
        ashby = await register_source(
            session,
            "fixture",
            Provider.ASHBY,
            "Fixture",
            Region.GLOBAL,
            "Fixture approval",
            enabled=True,
        )

    fixtures = Path(__file__).parents[1] / "fixtures"
    lever_posting = json.loads((fixtures / "lever.json").read_text())
    ashby_board = json.loads((fixtures / "ashby.json").read_text())
    active_requests = 0
    max_requests = 0

    async def mock(request):
        nonlocal active_requests, max_requests
        active_requests += 1
        max_requests = max(max_requests, active_requests)
        try:
            await asyncio.sleep(0)
            match request.url.host:
                case "api.eu.lever.co":
                    return httpx.Response(
                        200, json=[lever_posting] if request.url.params["skip"] == "0" else []
                    )
                case "api.ashbyhq.com":
                    return httpx.Response(200, json=ashby_board)
                case "boards-api.greenhouse.io":
                    return httpx.Response(200, json=board(1))
                case host:
                    pytest.fail(f"Unexpected host {host}")
        finally:
            active_requests -= 1

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        results = await mock_collector(sessions, settings, http).collect(Trigger.MANUAL)
    assert max_requests == 1
    assert {run.source_id for run in results} == {greenhouse.id, lever.id, ashby.id}
    assert all(run.status == RunStatus.SUCCEEDED and run.observed_count == 1 for run in results)
    jobs, _ = await jobs_and_events(sessions)
    assert {job.source_id for job in jobs.values()} == {greenhouse.id, lever.id, ashby.id}


async def test_approved_anomaly_rebaselines_but_requires_another_run_to_close(postgres):
    settings, sessions = postgres
    source = await setup_source(sessions)
    payload = board(1, 2, 3, 4, 5)

    def mock(request):
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        collector = mock_collector(sessions, settings, http)
        await collector.collect(Trigger.MANUAL, source.id)
        payload = board(2, 3, 4, 5)
        await collector.collect(Trigger.MANUAL, source.id)
        payload = board(4, 5)
        (first,) = await collector.collect(Trigger.MANUAL, source.id)
        (repeated,) = await collector.collect(Trigger.MANUAL, source.id)
        assert first.status == repeated.status == RunStatus.ANOMALOUS
        assert first.snapshot_digest == repeated.snapshot_digest
        jobs, _ = await jobs_and_events(sessions)
        assert jobs["1"].miss_count == 1 and jobs["2"].miss_count == 0

        async with sessions.begin() as session:
            with pytest.raises(ValueError, match="latest complete"):
                await approve_recovery(
                    session, first.id, "operator", "review-001", datetime.now(UTC)
                )
            await approve_recovery(
                session, repeated.id, "operator", "review-002", datetime.now(UTC)
            )
        (recovered,) = await collector.collect(Trigger.MANUAL, source.id)
        assert recovered.status == RunStatus.SUCCEEDED
        assert recovered.diagnostics == ["approved_baseline_recovery"]
        jobs, events = await jobs_and_events(sessions)
        assert all(jobs[key].status == JobStatus.SUSPECTED_STALE for key in ["1", "2", "3"])
        assert all(jobs[key].miss_count == 1 for key in ["1", "2", "3"])
        assert not any(event.event_type == EventType.CLOSED for event in events)

        (confirmed,) = await collector.collect(Trigger.MANUAL, source.id)
        assert confirmed.status == RunStatus.SUCCEEDED
        jobs, events = await jobs_and_events(sessions)
        assert all(jobs[key].status == JobStatus.CLOSED for key in ["1", "2", "3"])
        assert {event.run_id for event in events if event.event_type == EventType.CLOSED} == {
            confirmed.id
        }
    async with sessions() as session:
        approval = await session.get(RecoveryApproval, repeated.id)
        assert approval.applied_run_id == recovered.id
        assert approval.operator == "operator" and approval.review_reference == "review-002"


@pytest.mark.parametrize(
    "next_result", ["different_ids", "expired", "partial", "failed", "in_flight"]
)
async def test_recovery_requires_current_approval_and_fresh_complete_matching_ids(
    postgres, next_result
):
    settings, sessions = postgres
    source = await setup_source(sessions)
    payload = board(1, 2, 3, 4)
    started = asyncio.Event()
    resume = asyncio.Event()
    hold = False

    async def mock(request):
        if hold:
            started.set()
            await resume.wait()
        if next_result == "failed" and payload.get("fail"):
            return httpx.Response(404)
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        collector = mock_collector(sessions, settings, http)
        await collector.collect(Trigger.MANUAL, source.id)
        payload = board(4)
        (reviewed,) = await collector.collect(Trigger.MANUAL, source.id)
        assert reviewed.status == RunStatus.ANOMALOUS
        if next_result == "in_flight":
            hold = True
            pending = asyncio.create_task(collector.collect(Trigger.MANUAL, source.id))
            async with asyncio.timeout(3):
                await started.wait()

        now = datetime.now(UTC)
        if next_result == "expired":
            now -= timedelta(hours=25)
        async with sessions.begin() as session:
            await approve_recovery(session, reviewed.id, "operator", "review-003", now)

        if next_result == "different_ids":
            payload = board(3)
        if next_result == "partial":
            payload["meta"]["total"] = 2
        if next_result == "failed":
            payload["fail"] = True

        if next_result == "in_flight":
            resume.set()
            (result,) = await pending
        else:
            (result,) = await collector.collect(Trigger.MANUAL, source.id)

    expected = {"partial": RunStatus.PARTIAL, "failed": RunStatus.FAILED}.get(
        next_result, RunStatus.ANOMALOUS
    )
    assert result.status == expected
    jobs, _ = await jobs_and_events(sessions)
    assert all(job.miss_count == 0 for job in jobs.values())
    async with sessions() as session:
        approval = await session.get(RecoveryApproval, reviewed.id)
        current = await session.get(CareerSource, source.id)
        assert approval.applied_run_id is None
        assert current.accepted_count == 4


async def test_source_deadline_is_recorded_and_public_diagnostics_are_coarse(postgres):
    settings, sessions = postgres
    source = await setup_source(sessions)
    settings = settings.model_copy(update={"source_timeout_seconds": 0.05})

    async def blocked(request):
        await asyncio.Event().wait()

    async with httpx.AsyncClient(transport=httpx.MockTransport(blocked)) as http:
        (run,) = await mock_collector(sessions, settings, http).collect(Trigger.MANUAL, source.id)
    assert run.status == RunStatus.FAILED
    assert run.diagnostics == ["source_timeout"]

    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/api/v1/collection-runs")
        assert response.json()["items"][0]["diagnostics"] == ["collection_failed"]
        assert "source_timeout" not in response.text
        assert "Fixture approval" not in response.text
        bad = await client.get("/api/v1/jobs", params={"location": "\0"})
        assert bad.status_code == 422 and "input" not in bad.text
        bogus = await client.get("/api/v1/jobs/private-reference-sentinel")
        assert bogus.status_code == 422 and "private-reference-sentinel" not in bogus.text


async def test_live_check_records_two_runs_and_provider_changes_without_network(
    postgres, monkeypatch, tmp_path
):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[2] / "checks"))
    from live_ats import live_check

    first = board(1, 2, 3, 4)
    second = board(1, 2, 3, 5, title="Updated Engineer")
    responses = iter([first, second])

    def mock(request):
        return httpx.Response(200, json=next(responses))

    monkeypatch.setattr(
        "live_ats.create_http_client",
        lambda settings: httpx.AsyncClient(transport=httpx.MockTransport(mock)),
    )
    config, _ = postgres
    # The PostgreSQL integration fixture lives in a unique schema. The dedicated
    # DSN and product-startup boundary are exercised separately.
    monkeypatch.setattr(
        "careerradar.pilot.pilot_database", lambda settings: "careerradar_pilot_test"
    )
    monkeypatch.setattr("careerradar.api.pilot_database", lambda settings: "careerradar_pilot_test")
    now = datetime.now(UTC)
    approval = tmp_path / "pilot.json"
    approval.write_text(
        json.dumps(
            {
                "scope": "two-get-snapshots-and-temporary-full-board-storage",
                "database": "careerradar_pilot_test",
                "provider": "greenhouse",
                "region": "global",
                "board_key": "fixture",
                "permission_reference": "authorization-fixture",
                "starts_at": (now - timedelta(seconds=1)).isoformat(),
                "expires_at": (now + timedelta(minutes=2)).isoformat(),
                "delete_by": (now + timedelta(minutes=5)).isoformat(),
                "min_interval_seconds": 1,
                "requests_per_second": 2,
                "max_requests": 2,
            }
        )
    )
    config = config.model_copy(
        update={
            "live_pilot_enabled": True,
            "live_pilot_approval_file": approval,
        }
    )
    result = await live_check(
        config, Provider.GREENHOUSE, "fixture", Region.GLOBAL, "authorization-fixture"
    )
    assert result["result"] == "PASSED"
    assert result["stable_uuid_count"] == 3
    assert result["updated_postings"][0]["fields"] == ["title"]
    assert len(result["missing_posting_ids"]) == len(result["new_posting_ids"]) == 1
    assert len(result["runs"]) == 2
    assert result["runs"][0]["inserted"] == 4
    assert result["runs"][1]["inserted"] == result["runs"][1]["updated"] == 1
    assert all(run["closure_events"] == run["duplicate_groups"] == 0 for run in result["runs"])
    assert "authorization-fixture" not in json.dumps(result)


async def test_registration_is_disabled_and_enabled_sources_need_authorization(postgres):
    settings, sessions = postgres
    async with sessions.begin() as session:
        await register_company(session, "fixture", "Fixture Ltd")
        source = await register_source(
            session, "fixture", Provider.GREENHOUSE, "fixture", Region.GLOBAL, "Fixture approval"
        )
        assert not source.enabled

    def mock(request):
        pytest.fail("Unauthorized collector made an HTTP request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        collector = Collector(sessions, settings, http)
        assert await collector.collect(Trigger.MANUAL) == []
        async with sessions.begin() as session:
            registered = await session.get(CareerSource, source.id)
            registered.enabled = True
        (run,) = await collector.collect(Trigger.MANUAL, source.id)
        assert run.status == RunStatus.FAILED
        assert run.diagnostics == ["pilot_authorization_required"]
    assert await jobs_and_events(sessions) == ({}, [])


@pytest.mark.parametrize(
    ("provider", "denied"),
    [(Provider.GREENHOUSE, False), (Provider.LEVER, False), (Provider.LEVER, True)],
)
async def test_revocation_or_access_denial_prevents_partial_writes(postgres, provider, denied):
    settings, sessions = postgres
    async with sessions.begin() as session:
        await register_company(session, "fixture", "Fixture Ltd")
        source = await register_source(
            session, "fixture", provider, "fixture", Region.GLOBAL, "Fixture approval", enabled=True
        )
    calls = 0
    lever = json.loads((Path(__file__).parents[1] / "fixtures" / "lever.json").read_text())

    def authorize(spec, reference, *, outbound):
        if calls and not denied:
            raise FetchError("pilot_authorization_invalid")

    def mock(request):
        nonlocal calls
        calls += 1
        if calls == 2 and denied:
            return httpx.Response(403)
        return httpx.Response(200, json=board(1) if provider is Provider.GREENHOUSE else [lever])

    async with httpx.AsyncClient(transport=httpx.MockTransport(mock)) as http:
        collector = Collector(sessions, settings, http, authorize=authorize)
        (run,) = await collector.collect(Trigger.MANUAL, source.id)
    assert calls == (2 if denied else 1)
    assert run.status == RunStatus.FAILED
    assert run.diagnostics == (["http_403"] if denied else ["pilot_authorization_invalid"])
    assert await jobs_and_events(sessions) == ({}, [])
