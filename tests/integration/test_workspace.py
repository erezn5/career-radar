import asyncio
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from careerradar.api import create_app
from careerradar.auth import ISSUER, digest
from careerradar.domain import JobStatus
from careerradar.intelligence.fixtures import load_fixture, read_fixture
from careerradar.intelligence.projection import rebuild_intelligence
from careerradar.models import IntelligenceDocument, Job, User, UserSession
from pydantic import SecretStr
from sqlalchemy import delete, select, update

pytestmark = pytest.mark.integration
FIXTURE = Path(__file__).parents[1] / "fixtures/intelligence.json"
API = "http://127.0.0.1:8181"
ORIGIN = {"Origin": "http://127.0.0.1:3102"}
BASE = "/api/v1/workspace"
TOKENS = ["a" * 43, "b" * 43, "c" * 43]
DETAILS = {"status": "applied", "applied_on": "2026-12-11", "notes": "Synthetic note"}


@pytest.fixture
async def personal(postgres):
    settings, sessions = postgres
    async with sessions.begin() as session:
        await load_fixture(session, read_fixture(FIXTURE))
        await rebuild_intelligence(session)
        for subject, token in zip(
            ("candidate-a", "candidate-b", "fixture-admin"), TOKENS, strict=True
        ):
            user = User(id=uuid4(), issuer=ISSUER, subject=subject)
            session.add(user)
            await session.flush()
            session.add(
                UserSession(
                    user_id=user.id,
                    token_digest=digest(token),
                    expires_at=datetime.now(UTC) + timedelta(hours=1),
                )
            )
        postings = dict((await session.execute(select(Job.external_id, Job.id))).tuples().all())
    config = settings.model_copy(
        update={
            "personal_workspace_enabled": True,
            "job_intelligence_enabled": True,
            "auth_enabled": True,
            "auth_google_client_id": "fixture",
            "auth_google_client_secret": SecretStr("fixture"),
            "auth_admin_subjects": frozenset({"fixture-admin"}),
        }
    )
    app = create_app(config)
    async with app.router.lifespan_context(app):
        yield app, sessions, postings, config


def client_for(app, token=None, remote=False):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.0.2.1" if remote else "127.0.0.1", 42)),
        base_url=API,
        cookies={"careerradar_session": token} if token else {},
    )


async def test_concurrent_alias_saves_are_idempotent_and_can_be_removed(personal):
    app, _, jobs, _ = personal
    async with client_for(app, TOKENS[0]) as first, client_for(app, TOKENS[0]) as second:
        results = await asyncio.gather(
            first.put(f"{BASE}/saved/{jobs['gh-1']}", headers=ORIGIN),
            second.put(f"{BASE}/saved/{jobs['lv-1']}", headers=ORIGIN),
        )
        assert all(result.status_code == 200 for result in results)
        one, two = [result.json() for result in results]
        assert one == two
        for posting in (jobs["gh-1"], jobs["lv-1"]):
            listing = await first.get(f"{BASE}/saved", params={"posting_id": str(posting)})
            assert listing.json() == {"items": [one], "has_more": False}
        target = f"{BASE}/saved/{one['posting_id']}"
        assert (await second.delete(target, headers=ORIGIN)).status_code == 204
        assert (await second.delete(target, headers=ORIGIN)).status_code == 204
        assert (await first.get(f"{BASE}/saved")).json()["items"] == []


async def test_saves_survive_split_closure_and_projection_loss(personal):
    app, sessions, jobs, _ = personal
    posting = jobs["lv-1"]
    async with client_for(app, TOKENS[0]) as client:
        saved = (await client.put(f"{BASE}/saved/{posting}", headers=ORIGIN)).json()
        fixture = read_fixture(FIXTURE)
        fixture.boards[1].postings[0].requisition = "BE-NEW"
        async with sessions.begin() as session:
            await load_fixture(session, fixture)
            await rebuild_intelligence(session)
        assert (await client.get(f"{BASE}/saved?posting_id={jobs['gh-1']}")).json()["items"] == []
        current = (await client.get(f"{BASE}/saved")).json()["items"][0]
        assert current["posting_id"] == saved["posting_id"] == str(posting)
        assert current["saved_at"] == saved["saved_at"]
        async with sessions.begin() as session:
            await session.execute(
                update(Job).where(Job.id == posting).values(status=JobStatus.CLOSED)
            )
        assert (await client.get(f"{BASE}/saved")).json()["items"][0]["availability"] == "closed"
        async with sessions.begin() as session:
            await session.execute(
                update(Job).where(Job.id == posting).values(status=JobStatus.ACTIVE)
            )
            await session.execute(delete(IntelligenceDocument))
        unavailable = (await client.get(f"{BASE}/saved")).json()["items"][0]
        assert unavailable["availability"] == "unavailable"
        assert unavailable["posting_id"] == str(posting)
        assert (await client.put(f"{BASE}/saved/{uuid4()}", headers=ORIGIN)).status_code == 404


async def test_tracking_is_manual_distinct_and_filterable(personal):
    app, sessions, jobs, _ = personal
    posting = jobs["gh-1"]
    route = f"{BASE}/applications/{posting}"
    async with client_for(app, TOKENS[0]) as client:
        await client.put(f"{BASE}/saved/{posting}", headers=ORIGIN)
        listing = await client.get(f"{BASE}/applications")
        assert listing.json() == {"items": [], "has_more": False}
        assert (await client.post(route, headers=ORIGIN, json=DETAILS)).status_code == 201
        assert (await client.post(route, headers=ORIGIN, json=DETAILS)).status_code == 409
        async with sessions.begin() as session:
            await session.execute(
                update(Job).where(Job.id == posting).values(status=JobStatus.CLOSED)
            )
        interview = {**DETAILS, "status": "interview", "notes": "Synthetic interview note"}
        assert (await client.put(route, headers=ORIGIN, json=interview)).status_code == 204
        assert (await client.get(f"{BASE}/applications?status=applied")).json()["items"] == []
        displayed = (await client.get(f"{BASE}/applications?status=interview")).json()["items"][0]
        assert {key: displayed[key] for key in interview} == interview
        assert displayed["availability"] == "closed"
        assert (await client.delete(f"{BASE}/saved/{posting}", headers=ORIGIN)).status_code == 204
        assert len((await client.get(f"{BASE}/applications")).json()["items"]) == 1


async def test_saves_retained_when_groups_merge_and_removable_in_one_click(personal):
    app, sessions, jobs, _ = personal
    first, second = jobs["gh-1"], jobs["lv-1"]
    split = read_fixture(FIXTURE)
    split.boards[1].postings[0].requisition = "BE-NEW"
    async with sessions.begin() as session:
        await load_fixture(session, split)
        await rebuild_intelligence(session)
    async with client_for(app, TOKENS[0]) as owner, client_for(app, TOKENS[1]) as other:
        for client, posting_id in ((owner, first), (owner, second), (other, first)):
            assert (
                await client.put(f"{BASE}/saved/{posting_id}", headers=ORIGIN)
            ).status_code == 200
        async with sessions.begin() as session:
            await load_fixture(session, read_fixture(FIXTURE))
            await rebuild_intelligence(session)
        items = (await owner.get(f"{BASE}/saved?posting_id={first}")).json()["items"]
        assert {item["posting_id"] for item in items} == {str(first), str(second)}
        assert len({item["canonical_id"] for item in items}) == 1
        pipeline = (await owner.get(f"{BASE}/saved?exclude_tracked=true")).json()["items"]
        assert len(pipeline) == 1 and pipeline[0]["canonical_id"] == items[0]["canonical_id"]
        removed = await owner.delete(f"{BASE}/saved/{first}?opportunity=true", headers=ORIGIN)
        assert removed.status_code == 204
        assert (await owner.get(f"{BASE}/saved")).json()["items"] == []
        assert len((await other.get(f"{BASE}/saved")).json()["items"]) == 1


async def test_preferences_and_saves_persist_for_new_session(personal):
    app, sessions, jobs, _ = personal
    new_token = "d" * 43
    async with client_for(app, TOKENS[0]) as client:
        values = {
            "titles": [" Backend Engineer ", "backend engineer", "מהנדסת תוכנה"],
            "categories": ["software"],
            "seniority": ["senior"],
            "locality_ids": [5000, 5000],
            "arrangements": ["remote", "hybrid"],
        }
        response = await client.put(f"{BASE}/preferences", headers=ORIGIN, json=values)
        assert response.status_code == 200
        expected = {
            **values,
            "titles": ["Backend Engineer", "מהנדסת תוכנה"],
            "locality_ids": [5000],
        }
        assert response.json() == expected
        assert (await client.put(f"{BASE}/saved/{jobs['gh-1']}", headers=ORIGIN)).status_code == 200
    async with sessions.begin() as session:
        owner = await session.scalar(
            select(UserSession.user_id).where(UserSession.token_digest == digest(TOKENS[0]))
        )
        await session.execute(delete(UserSession).where(UserSession.user_id == owner))
        session.add(
            UserSession(
                user_id=owner,
                token_digest=digest(new_token),
                expires_at=datetime.now(UTC) + timedelta(hours=1),
            )
        )
    async with client_for(app, new_token) as client, client_for(app, TOKENS[0]) as expired:
        assert (await expired.get(f"{BASE}/saved")).status_code == 401
        assert (await client.get(f"{BASE}/preferences")).json() == expected
        assert len((await client.get(f"{BASE}/saved")).json()["items"]) == 1


@pytest.mark.parametrize("other_token", TOKENS[1:])
async def test_other_candidates_and_admins_have_no_access_to_the_owner_records(
    personal, other_token
):
    app, _, jobs, _ = personal
    posting = jobs["gh-1"]
    async with client_for(app, TOKENS[0]) as owner, client_for(app, other_token) as other:
        profile = (await owner.get("/api/v1/auth/session")).json()["user"]
        assert (await owner.put(f"{BASE}/saved/{posting}", headers=ORIGIN)).status_code == 200
        assert (
            await owner.post(f"{BASE}/applications/{posting}", headers=ORIGIN, json=DETAILS)
        ).status_code == 201
        assert (
            await owner.put(
                f"{BASE}/preferences", headers=ORIGIN, json={"titles": ["Private fixture title"]}
            )
        ).status_code == 200
        spoof = {**ORIGIN, "X-User-Id": profile["id"], "X-Role": "administrator"}
        assert (await other.get(f"{BASE}/saved?user_id={profile['id']}", headers=spoof)).json()[
            "items"
        ] == []
        assert (await other.get(f"{BASE}/applications", headers=spoof)).json()["items"] == []
        assert (await other.get(f"{BASE}/preferences", headers=spoof)).json()["titles"] == []
        assert (
            await other.put(f"{BASE}/applications/{posting}", headers=spoof, json=DETAILS)
        ).status_code == 404
        assert (await other.delete(f"{BASE}/saved/{posting}", headers=spoof)).status_code == 204
        assert len((await owner.get(f"{BASE}/saved")).json()["items"]) == 1
        assert (await owner.get(f"{BASE}/applications")).json()["items"][0]["notes"] == DETAILS[
            "notes"
        ]


async def test_guest_csrf_local_gates_and_private_validation(personal):
    app, _, jobs, config = personal
    route = f"{BASE}/saved/{jobs['gh-1']}"
    async with (
        client_for(app) as guest,
        client_for(app, TOKENS[0]) as user,
        client_for(app, TOKENS[0], remote=True) as remote,
    ):
        assert (await guest.get(f"{BASE}/saved")).status_code == 401
        assert (await guest.put(route, headers=ORIGIN)).status_code == 401
        assert (await remote.get(f"{BASE}/saved")).status_code == 404
        assert (
            await user.get(f"{BASE}/saved", headers={"Forwarded": "for=127.0.0.1"})
        ).status_code == 404
        for headers in (
            {},
            {"Origin": "http://127.0.0.1:3103"},
            {**ORIGIN, "Host": "elsewhere.example"},
        ):
            assert (await user.put(route, headers=headers)).status_code == 403
            assert (await user.delete(route, headers=headers)).status_code == 403
            assert (
                await user.put(f"{BASE}/preferences", headers=headers, json={})
            ).status_code == 403
        malformed = await user.put(
            f"{BASE}/preferences",
            headers=ORIGIN,
            json={"sensitive-field": "private", "locality_ids": [99999]},
        )
        assert malformed.status_code == 422
        assert malformed.headers["cache-control"] == "no-store"
        assert malformed.json() == {"detail": "Invalid request value"}
        assert (await user.get(f"{BASE}/preferences")).headers["cache-control"] == "no-store"
    for updates in (
        {"personal_workspace_enabled": False},
        {"job_intelligence_enabled": False},
        {"auth_enabled": False},
        {"database_url": SecretStr("postgresql://db.internal/fixture")},
        {"auth_api_origin": "https://candidate.example"},
    ):
        disabled = create_app(config.model_copy(update=updates))
        async with (
            disabled.router.lifespan_context(disabled),
            client_for(disabled, TOKENS[0]) as client,
        ):
            assert (await client.get(f"{BASE}/saved")).status_code == 404


async def test_pipeline_creation_deduplicates_current_canonical_opportunities(personal):
    app, _, jobs, _ = personal
    first, alias = jobs["gh-1"], jobs["lv-1"]
    async with client_for(app, TOKENS[0]) as owner, client_for(app, TOKENS[0]) as concurrent:
        saved = await owner.put(f"{BASE}/saved/{first}", headers=ORIGIN)
        assert saved.status_code == 200
        responses = await asyncio.gather(
            owner.post(f"{BASE}/applications/{first}", headers=ORIGIN, json=DETAILS),
            concurrent.post(f"{BASE}/applications/{alias}", headers=ORIGIN, json=DETAILS),
        )
        assert sorted(response.status_code for response in responses) == [201, 409]
        rows = (await owner.get(f"{BASE}/applications")).json()["items"]
        assert len(rows) == 1
        assert rows[0]["posting_id"] in {str(first), str(alias)}
        assert rows[0]["locations"]
        assert (await owner.get(f"{BASE}/saved?exclude_tracked=true")).json()["items"] == []
        assert len((await owner.get(f"{BASE}/saved")).json()["items"]) == 1


async def test_pipeline_move_is_private_and_preserves_dates_and_notes(personal):
    app, _, jobs, _ = personal
    posting = jobs["gh-1"]
    url = f"{BASE}/applications/{posting}"
    move = {"previous_status": "applied", "status": "withdrawn"}
    async with (
        client_for(app, TOKENS[0]) as owner,
        client_for(app, TOKENS[1]) as other,
        client_for(app, TOKENS[2]) as admin,
        client_for(app) as guest,
    ):
        assert (await owner.post(url, headers=ORIGIN, json=DETAILS)).status_code == 201
        assert (await guest.patch(url, headers=ORIGIN, json=move)).status_code == 401
        assert (await other.patch(url, headers=ORIGIN, json=move)).status_code == 404
        assert (await admin.patch(url, headers=ORIGIN, json=move)).status_code == 404
        assert (await owner.patch(url, json=move)).status_code == 403
        assert (
            await owner.patch(url, headers=ORIGIN, json={**move, "user_id": str(posting)})
        ).status_code == 422
        result = await owner.patch(url, headers=ORIGIN, json=move)
        assert result.status_code == 204
        assert result.headers["cache-control"] == "no-store"
        assert (await owner.patch(url, headers=ORIGIN, json=move)).status_code == 204
        assert (
            await owner.patch(url, headers=ORIGIN, json={**move, "status": "offer"})
        ).status_code == 409
        rows = (
            await owner.get(
                f"{BASE}/applications", params={"status": "closed", "posting_id": str(posting)}
            )
        ).json()["items"]
        assert len(rows) == 1
        assert rows[0]["applied_on"] == DETAILS["applied_on"]
        assert rows[0]["notes"] == DETAILS["notes"]
        assert rows[0]["status"] == "withdrawn"
        assert (await other.get(f"{BASE}/applications?posting_id={posting}")).json()["items"] == []


async def test_pipeline_search_filters_names_locations_and_literal_wildcards(personal):
    app, _, jobs, _ = personal
    posting = jobs["gh-1"]
    async with client_for(app, TOKENS[0]) as owner:
        saved = await owner.put(f"{BASE}/saved/{posting}", headers=ORIGIN)
        assert saved.status_code == 200
        assert (
            await owner.post(f"{BASE}/applications/{posting}", headers=ORIGIN, json=DETAILS)
        ).status_code == 201
        row = saved.json()
        for term in (row["company"], row["locations"][0], "Backend"):
            for path in ("saved", "applications"):
                filtered = await owner.get(f"{BASE}/{path}", params={"q": term})
                assert filtered.status_code == 200
                assert [item["posting_id"] for item in filtered.json()["items"]] == [str(posting)]
        for term in ("_%", "Synthetic note", "' OR true"):
            response = await owner.get(f"{BASE}/applications", params={"q": term})
            assert response.status_code == 200
            assert response.json()["items"] == []
