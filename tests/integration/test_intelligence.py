import asyncio
import json
from pathlib import Path

import httpx
import pytest
from careerradar.api import create_app
from careerradar.cli import parser, run
from careerradar.collector import Collector
from careerradar.domain import Provider, Trigger
from careerradar.intelligence.fixtures import load_fixture, read_fixture
from careerradar.intelligence.projection import rebuild_intelligence
from careerradar.intelligence.quality import quality_report
from careerradar.intelligence.query_language import SearchStage
from careerradar.intelligence.search import CursorError, SearchFilters, search_jobs
from careerradar.models import CanonicalJob, CanonicalMembership, CareerSource, Job
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

pytestmark = pytest.mark.integration
FIXTURE = Path(__file__).parents[1] / "fixtures" / "intelligence.json"


async def load(sessions):
    async with sessions.begin() as session:
        assert await load_fixture(session, read_fixture(FIXTURE)) == 10
        return await rebuild_intelligence(session)


async def memberships(sessions):
    async with sessions() as session:
        rows = (
            await session.execute(
                select(Job.external_id, Job.id, CanonicalMembership.canonical_id)
                .join(CanonicalMembership, CanonicalMembership.job_id == Job.id)
                .where(CanonicalMembership.ended_at.is_(None))
            )
        ).all()
        return {row.external_id: (row.id, row.canonical_id) for row in rows}


async def test_merges_verified_identity_and_preserves_distinct_employers_and_urls(postgres):
    _, sessions = postgres
    assert await load(sessions) == {
        "source_postings": 10,
        "canonical_jobs": 8,
        "merged_postings": 2,
        "searchable_jobs": 7,
        "membership_changes": 10,
    }
    mapping = await memberships(sessions)
    assert mapping["gh-1"][0] != mapping["lv-1"][0]
    assert mapping["gh-1"][1] == mapping["lv-1"][1] != mapping["as-1"][1]
    assert mapping["gh-2"][1] == mapping["lv-2"][1] != mapping["lv-3"][1]
    assert (await load(sessions))["membership_changes"] == 0
    assert await memberships(sessions) == mapping
    async with sessions() as session:
        report = await quality_report(session)
        assert report["cross_company_memberships"] == 0
        assert report["by_provider"] == {"greenhouse": 4, "lever": 3, "ashby": 3}
        assert report["coverage"]["ashby/hebrew"]["locality"] == 1


async def test_corrected_evidence_splits_without_replacing_source_posting_ids(postgres):
    _, sessions = postgres
    await load(sessions)
    before = await memberships(sessions)
    fixture = read_fixture(FIXTURE)
    fixture.boards[1].postings[0].requisition = "BE-NEW"
    async with sessions.begin() as session:
        await load_fixture(session, fixture)
        assert (await rebuild_intelligence(session))["canonical_jobs"] == 9
    after = await memberships(sessions)
    assert after["gh-1"][1] != after["lv-1"][1]
    assert {key: value[0] for key, value in after.items()} == {
        key: value[0] for key, value in before.items()
    }
    async with sessions() as session:
        ended = await session.scalar(
            select(func.count())
            .select_from(CanonicalMembership)
            .where(CanonicalMembership.ended_at.is_not(None))
        )
        assert ended in {1, 2}
        assert not await session.scalar(
            select(CanonicalJob.id).where(
                CanonicalJob.id.in_([after["gh-1"][1], after["lv-1"][1]]),
                CanonicalJob.merged_into_id.is_not(None),
            )
        )


async def test_reused_requisition_without_shared_target_cannot_merge(postgres):
    _, sessions = postgres
    fixture = read_fixture(FIXTURE)
    duplicate = fixture.boards[1].postings[0]
    duplicate.url = "https://cedar.example/apply/another-vacancy"
    async with sessions.begin() as session:
        await load_fixture(session, fixture)
        await rebuild_intelligence(session)
    mapping = await memberships(sessions)
    assert mapping["gh-1"][1] != mapping["lv-1"][1]


async def test_verified_target_shared_by_distinct_records_on_one_board_is_ambiguous(postgres):
    _, sessions = postgres
    fixture = read_fixture(FIXTURE)
    postings = fixture.boards[1].postings
    postings[2].url = postings[1].url
    async with sessions.begin() as session:
        await load_fixture(session, fixture)
        await rebuild_intelligence(session)
    mapping = await memberships(sessions)
    assert len({mapping[key][1] for key in ("gh-2", "lv-2", "lv-3")}) == 3


async def test_concurrent_rebuilds_are_idempotent(postgres):
    _, sessions = postgres
    async with sessions.begin() as session:
        await load_fixture(session, read_fixture(FIXTURE))

    async def rebuild():
        async with sessions.begin() as session:
            return await rebuild_intelligence(session)

    results = await asyncio.gather(rebuild(), rebuild())
    assert sorted(result["membership_changes"] for result in results) == [0, 10]
    assert len(await memberships(sessions)) == 10


async def test_bilingual_search_ranking_unique_results_and_typed_filters(postgres):
    _, sessions = postgres
    await load(sessions)
    source = await memberships(sessions)
    async with sessions() as session:
        english = await search_jobs(session, SearchFilters(q="backend"))
        assert {item.canonical_id for item in english.items[:2]} == {
            source["gh-1"][1],
            source["as-1"][1],
        }
        assert source["gh-4"][1] not in {item.canonical_id for item in english.items}
        assert len({item.canonical_id for item in english.items}) == len(english.items)
        skill = await search_jobs(session, SearchFilters(q="C++"))
        assert [item.canonical_id for item in skill.items] == [source["gh-1"][1]]
        hebrew = await search_jobs(
            session,
            SearchFilters(
                q="מהנדסת נתונים",
                locality_id=4000,
                category="data",
                seniority="senior",
                eligible_remote_country="IL",
            ),
        )
        assert [item.canonical_id for item in hebrew.items] == [source["as-2"][1]]
        assert hebrew.items[0].eligible_remote_country == "IL"
        remote = await search_jobs(session, SearchFilters(arrangement="remote"))
        scopes = {item.canonical_id: item.eligible_remote_country for item in remote.items}
        assert scopes == {source["as-2"][1]: "IL", source["as-3"][1]: None}
        assert (await search_jobs(session, SearchFilters(q="-backend"))).items == []


async def test_expanded_and_fuzzy_search_preserve_filters_and_negation(postgres):
    _, sessions = postgres
    await load(sessions)
    async with sessions() as session:
        typo = SearchFilters(q="Platfrm Engineer", provider="lever")
        assert not (await search_jobs(session, typo, stage=SearchStage.BILINGUAL)).items
        assert len((await search_jobs(session, typo, stage=SearchStage.TRIGRAM)).items) == 2
        assert not (
            await search_jobs(session, typo.model_copy(update={"provider": Provider.ASHBY}))
        ).items
        assert not (
            await search_jobs(session, SearchFilters(q="platform engineer -platform"))
        ).items


async def test_hebrew_typography_normalizes_query_and_indexed_title(postgres):
    _, sessions = postgres
    fixture = read_fixture(FIXTURE)
    title = 'סמנכ"לית־מוצר'
    fixture.boards[2].postings[2].title = title
    async with sessions.begin() as session:
        await load_fixture(session, fixture)
        await rebuild_intelligence(session)
    async with sessions() as session:
        page = await search_jobs(session, SearchFilters(q="סמנכ״לית מוצר"))
        assert [item.title for item in page.items] == [title]


async def test_keyset_cursor_tracks_query_and_projection_generation(postgres):
    _, sessions = postgres
    await load(sessions)
    source = await memberships(sessions)
    async with sessions() as session:
        first = await search_jobs(session, SearchFilters(q="Platform Engineer", limit=1))
        assert first.next_cursor is not None
        second = await search_jobs(
            session, SearchFilters(q="Platform Engineer", limit=1, cursor=first.next_cursor)
        )
        assert {first.items[0].canonical_id, second.items[0].canonical_id} == {
            source["lv-2"][1],
            source["lv-3"][1],
        }
        assert second.next_cursor is None
        with pytest.raises(CursorError):
            await search_jobs(session, SearchFilters(q="qa", cursor=first.next_cursor))
    await load(sessions)
    async with sessions() as session:
        with pytest.raises(CursorError):
            await search_jobs(
                session, SearchFilters(q="Platform Engineer", cursor=first.next_cursor)
            )


async def test_cli_preview_and_offline_collection_boundary(postgres, capsys, monkeypatch):
    monkeypatch.setattr("careerradar.api.configure_logging", lambda level: None)
    settings, sessions = postgres
    assert (
        await run(parser().parse_args(["load-intelligence-fixture", str(FIXTURE)]), settings) == 0
    )
    assert '"searchable_jobs": 7' in capsys.readouterr().out
    assert await run(parser().parse_args(["intelligence-quality"]), settings) == 0
    assert '"cross_company_memberships": 0' in capsys.readouterr().out

    def no_network(request):
        pytest.fail("Synthetic sources must never be collected over HTTP")

    async with httpx.AsyncClient(transport=httpx.MockTransport(no_network)) as client:
        assert await Collector(sessions, settings, client).collect(Trigger.MANUAL) == []
    with pytest.raises(IntegrityError):
        async with sessions.begin() as session:
            await session.execute(
                update(CareerSource).where(CareerSource.synthetic).values(enabled=True)
            )

    for enabled in (False, True):
        app = create_app(settings.model_copy(update={"job_intelligence_enabled": enabled}))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://test"
            ) as client,
        ):
            assert (await client.get("/api/v1/jobs")).json()["items"] == []
            assert (await client.get("/api/v1/companies")).json()["items"] == []
            response = await client.get("/api/v1/intelligence/jobs", params={"q": "C++"})
            assert response.status_code == (200 if enabled else 404)
            if enabled:
                assert len(response.json()["items"]) == 1
                assert (await client.get("/api/v1/intelligence/jobs?cursor=bad")).status_code == 422


async def test_labeled_fixture_evaluation_via_cli(postgres, capsys):
    settings, sessions = postgres
    await load(sessions)
    evaluation = FIXTURE.with_name("intelligence_evaluation.json")
    assert await run(parser().parse_args(["evaluate-intelligence", str(evaluation)]), settings) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["labeled_pairs"] == 6 and result["labeled_queries"] == 5
    assert result["merge_precision"] == result["merge_recall"] == 1
    assert result["false_merges"] == result["false_splits"] == 0
    assert result["ndcg_at_10"] == 1
    assert result["zero_result_rate"] == 0
    assert 0 < result["query_latency_p50_ms"] <= result["query_latency_p95_ms"]


async def test_downgrade_retains_fixture_boundary(postgres):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.exc import DBAPIError

    _, sessions = postgres
    await load(sessions)
    initial = await memberships(sessions)
    with pytest.raises(DBAPIError, match="clean database when downgrading"):
        await asyncio.to_thread(command.downgrade, Config("alembic.ini"), "0002_recovery")
    assert await memberships(sessions) == initial


async def test_preview_filters_and_discovery_sort_preserve_source_publication(postgres):
    from datetime import UTC, datetime

    settings, sessions = postgres
    await load(sessions)
    async with sessions.begin() as session:
        await session.execute(update(Job).values(first_seen_at=datetime(2025, 8, 1, tzinfo=UTC)))
        await session.execute(
            update(Job)
            .where(Job.external_id.in_(("gh-1", "lv-1")))
            .values(first_seen_at=datetime(2025, 9, 1, tzinfo=UTC))
        )
        await rebuild_intelligence(session)
    app = create_app(settings.model_copy(update={"job_intelligence_enabled": True}))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        endpoint = "/api/v1/intelligence/jobs"
        filters = {
            "q": "backend",
            "company": "fixture-cedar",
            "provider": "lever",
            "status": "active",
            "seniority": "senior",
            "locality_id": 5000,
            "category": "software",
            "discovered_from": "2025-09-01",
            "discovered_through": "2025-09-01",
            "sort": "newest",
        }
        response = await client.get(endpoint, params=filters)
        assert response.status_code == 200
        (job,) = response.json()["items"]
        assert job["company_slug"] == "fixture-cedar"
        assert job["provider"] == "lever"
        assert job["status"] == "active"
        assert job["first_seen_at"].startswith("2025-09-01")
        assert job["canonical_discovered_at"].startswith("2025-09-01")
        assert job["source_published_at"].startswith("2025-03-01")

        historical = await client.get(
            endpoint,
            params={
                "status": "closed",
                "provider": "greenhouse",
                "company": "fixture-cedar",
                "q": "expired",
            },
        )
        (archived,) = historical.json()["items"]
        assert archived["status"] == "closed"
        wrong_provider = await client.get(
            endpoint, params={"status": "closed", "provider": "lever"}
        )
        assert wrong_provider.json()["items"] == []
        dates = {"discovered_from": "2025-09-02", "discovered_through": "2025-09-01"}
        assert (await client.get(endpoint, params=dates)).status_code == 422
        assert (await client.get(endpoint, params={"q": "a" * 241})).status_code == 422
        odd_input = await client.get(endpoint, params={"q": "Zanzibar's porcelain"})
        assert odd_input.status_code == 200 and odd_input.json()["items"] == []
        assert (await client.get("/api/v1/jobs")).json()["items"] == []


async def test_newest_cursor_and_negative_only_english_candidate(postgres):
    _, sessions = postgres
    await load(sessions)
    async with sessions() as session:
        assert (await search_jobs(session, SearchFilters(q="the -backend"))).items == []
        cursor = None
        ids = []
        for _ in range(4):
            result = await search_jobs(
                session, SearchFilters(sort="newest", limit=2, cursor=cursor)
            )
            ids.extend(item.canonical_id for item in result.items)
            cursor = result.next_cursor
        assert len(ids) == len(set(ids)) == 7
        assert cursor is None


async def test_company_refresh_keeps_unrelated_documents_and_rollback_restores_projection(postgres):
    from sqlalchemy import text

    _, sessions = postgres
    await load(sessions)

    async def unrelated_revisions(session):
        return (
            await session.execute(
                text("""
            SELECT doc.canonical_id, doc.xmin::text FROM intelligence_documents AS doc
            JOIN canonical_jobs AS canonical ON canonical.id = doc.canonical_id
            JOIN companies AS company ON company.id = canonical.company_id
            WHERE company.slug = 'fixture-carmel' ORDER BY doc.canonical_id
        """)
            )
        ).all()

    async with sessions.begin() as session:
        before = await unrelated_revisions(session)
        company_id = await session.scalar(
            text("SELECT id FROM companies WHERE slug = 'fixture-cedar'")
        )
        snapshot = (await search_jobs(session, SearchFilters(company="fixture-cedar"))).model_dump()
    with pytest.raises(RuntimeError, match="abort synthetic transaction"):
        async with sessions.begin() as session:
            await session.execute(
                update(Job).where(Job.external_id == "gh-2").values(title="Draft change")
            )
            stats = await rebuild_intelligence(session, [company_id])
            assert stats["source_postings"] == 7
            assert stats["membership_changes"] == 0
            assert await unrelated_revisions(session) == before
            raise RuntimeError("abort synthetic transaction")
    async with sessions() as session:
        assert (
            await search_jobs(session, SearchFilters(company="fixture-cedar"))
        ).model_dump() == snapshot
        assert await unrelated_revisions(session) == before


async def test_older_backfill_keeps_established_root_and_repeated_url_keys_stay_distinct(postgres):
    from datetime import UTC, datetime

    _, sessions = postgres
    await load(sessions)
    root = (await memberships(sessions))["gh-1"][1]
    fixture = read_fixture(FIXTURE)
    first_board = fixture.boards[0]
    older = first_board.postings[0].model_copy(update={"external_id": "older-copy"})
    fixture.boards.append(
        first_board.model_copy(
            update={"board": "cedar-archive", "provider": Provider.ASHBY, "postings": [older]}
        )
    )
    left = fixture.boards[0].postings[1]
    right = fixture.boards[1].postings[1]
    left.url = "https://cedar.example/jobs/platform?posting=12&posting=13"
    right.url = "https://cedar.example/jobs/platform?posting=13&posting=12"
    async with sessions.begin() as session:
        await load_fixture(session, fixture)
        await session.execute(
            update(Job)
            .where(Job.external_id == "older-copy")
            .values(first_seen_at=datetime(2024, 1, 1, tzinfo=UTC))
        )
        await rebuild_intelligence(session)
    mapping = await memberships(sessions)
    assert mapping["older-copy"][1] == mapping["gh-1"][1] == root
    assert mapping["gh-2"][1] != mapping["lv-2"][1]
