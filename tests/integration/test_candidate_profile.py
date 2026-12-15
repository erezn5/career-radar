import asyncio
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import httpx
import pytest
from careerradar.api import create_app
from careerradar.auth import ISSUER, digest
from careerradar.candidate_profile import DOCX_MEDIA_TYPE
from careerradar.models import CandidateProfile, User, UserSession
from pydantic import SecretStr
from sqlalchemy import delete, func, select

from tests.cv_fixtures import CORPUS_DIR

pytestmark = pytest.mark.integration

PROFILE = "/api/v1/workspace/profile"
ORIGIN = {"Origin": "http://127.0.0.1:3102"}
TOKENS = ["a" * 43, "b" * 43, "c" * 43]
MANUAL = {"skills": ["Fixture automation"], "roles": [{"title": "Example Engineer"}]}


@pytest.fixture
async def profile_app(postgres):
    settings, sessions = postgres
    config = settings.model_copy(
        update={
            "auth_enabled": True,
            "auth_google_client_id": "fixture",
            "auth_google_client_secret": SecretStr("fixture"),
            "auth_admin_subjects": frozenset({"fixture-admin"}),
            "personal_workspace_enabled": True,
            "job_intelligence_enabled": True,
            "cv_max_upload_bytes": 2048,
        }
    )
    async with sessions.begin() as session:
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
    app = create_app(config)
    async with app.router.lifespan_context(app):
        yield app, config, sessions


def client(app, token=None, *, remote=False):
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app, client=("192.0.2.1" if remote else "127.0.0.1", 42)),
        base_url="http://127.0.0.1:8181",
        cookies={"careerradar_session": token} if token else {},
    )


async def test_upload_replacement_preview_remains_transient_until_confirmed(profile_app):
    app, _, sessions = profile_app
    async with client(app, TOKENS[0]) as first:
        initial = await first.get(PROFILE)
        assert initial.json()["revision"] is None
        assert initial.json()["max_upload_bytes"] == 2048
        prior = await first.put(PROFILE, headers=ORIGIN, json={"revision": None, "profile": MANUAL})
        assert prior.status_code == 200
        for filename, content_type in [
            ("english-pdf.pdf", "application/pdf"),
            ("hebrew-docx.docx", DOCX_MEDIA_TYPE),
        ]:
            preview = await first.post(
                PROFILE + "/cv",
                headers={**ORIGIN, "Content-Type": content_type},
                content=(CORPUS_DIR / filename).read_bytes(),
            )
            assert preview.status_code == 200, preview.text
            assert preview.headers["cache-control"] == "no-store"
            assert preview.json()["facts"]["roles"]
            assert (await first.get(PROFILE)).json() == prior.json()
        facts = preview.json()["facts"]
        facts["skills"].append("Synthetic manual correction")
        updated = await first.put(
            PROFILE,
            headers=ORIGIN,
            json={"revision": prior.json()["revision"], "profile": facts},
        )
        assert updated.status_code == 200
        assert updated.json()["profile"]["labels"] == {"categories": [], "seniority": None}
    async with client(app, TOKENS[0]) as later_session:
        assert (await later_session.get(PROFILE)).json() == updated.json()
    async with sessions() as session:
        assert await session.scalar(select(func.count()).select_from(CandidateProfile)) == 1
        stored = (await session.scalars(select(CandidateProfile.data))).one()
        assert stored == updated.json()["profile"]
        assert "Synthetic manual correction" in stored["skills"]


async def test_owner_scope_csrf_and_no_secret_in_validation_response(profile_app, caplog):
    app, _, _ = profile_app
    async with (
        client(app, TOKENS[0]) as owner,
        client(app, TOKENS[1]) as other,
        client(app, TOKENS[2]) as administrator,
        client(app) as guest,
        client(app, TOKENS[0], remote=True) as remote,
    ):
        assert (await guest.get(PROFILE)).status_code == 401
        assert (await guest.post(PROFILE + "/cv", headers=ORIGIN)).status_code == 401
        assert (await remote.get(PROFILE)).status_code == 404
        assert (
            await owner.post(PROFILE + "/cv", headers={"Content-Type": DOCX_MEDIA_TYPE})
        ).status_code == 403
        for headers in ({}, {"Origin": "http://other.example"}):
            assert (await owner.put(PROFILE, headers=headers, json={})).status_code == 403
            assert (await owner.delete(PROFILE, headers=headers)).status_code == 403
        saved = await owner.put(PROFILE, headers=ORIGIN, json={"revision": None, "profile": MANUAL})
        revision = saved.json()["revision"]
        for requester in (other, administrator):
            private = await requester.get(PROFILE)
            assert private.json()["revision"] is None
            assert private.json()["profile"]["skills"] == []
            attempt = await requester.put(
                PROFILE, headers=ORIGIN, json={"revision": revision, "profile": MANUAL}
            )
            assert attempt.status_code == 409
            assert (
                await requester.delete(PROFILE, headers={**ORIGIN, "X-Profile-Revision": revision})
            ).status_code == 204
        secret = "Synthetic private value used to verify redaction"
        invalid = await owner.put(
            PROFILE,
            headers=ORIGIN,
            json={
                "revision": revision,
                "profile": {"user_id": secret, "roles": [{"title": secret, "start": "unknown"}]},
            },
        )
        assert invalid.json() == {"detail": "invalid_profile"}
        assert invalid.headers["cache-control"] == "no-store"
        assert secret not in caplog.text
        assert (await owner.get(PROFILE)).json() == saved.json()


async def test_revision_prevents_competing_edits_and_deleted_profile_resurrection(profile_app):
    app, _, sessions = profile_app
    async with client(app, TOKENS[0]) as first, client(app, TOKENS[0]) as second:
        responses = await asyncio.gather(
            *(
                current.put(PROFILE, headers=ORIGIN, json={"revision": None, "profile": MANUAL})
                for current in (first, second)
            )
        )
        assert sorted(response.status_code for response in responses) == [200, 409]
        revision = (await first.get(PROFILE)).json()["revision"]
        headers = {**ORIGIN, "X-Profile-Revision": revision}
        assert (await first.delete(PROFILE, headers=headers)).status_code == 204
        assert (await first.delete(PROFILE, headers=headers)).status_code == 204
        stale = await second.put(
            PROFILE, headers=ORIGIN, json={"revision": revision, "profile": MANUAL}
        )
        assert stale.status_code == 409
        assert (await first.get(PROFILE)).json()["revision"] is None
        assert (
            await first.put(PROFILE, headers=ORIGIN, json={"revision": None, "profile": MANUAL})
        ).status_code == 200
    async with sessions.begin() as session:
        await session.execute(delete(User).where(User.subject == "candidate-a"))
        assert await session.scalar(select(func.count()).select_from(CandidateProfile)) == 0


async def test_upload_enforces_type_announced_and_streaming_limits(profile_app):
    app, _, _ = profile_app
    async with client(app, TOKENS[0]) as owner:
        unsupported = await owner.post(PROFILE + "/cv", headers=ORIGIN, content=b"some data")
        assert unsupported.status_code == 415
        headers = {**ORIGIN, "Content-Type": DOCX_MEDIA_TYPE}
        announced = await owner.post(PROFILE + "/cv", headers=headers, content=b"x" * 2049)
        assert announced.status_code == 413

        async def without_length():
            yield b"x" * 2048
            yield b"x"

        chunked = await owner.post(PROFILE + "/cv", headers=headers, content=without_length())
        assert chunked.status_code == 413 and chunked.json() == announced.json()
        bad_pdf = await owner.post(PROFILE + "/cv", headers=headers, content=b"bad")
        assert bad_pdf.json() == {"detail": "invalid_document"}


async def test_profile_endpoints_disabled_with_local_workspace_off(profile_app):
    _, config, _ = profile_app
    app = create_app(config.model_copy(update={"personal_workspace_enabled": False}))
    async with app.router.lifespan_context(app), client(app, TOKENS[0]) as owner:
        assert (await owner.get(PROFILE)).status_code == 404
        assert (await owner.post(PROFILE + "/cv", headers=ORIGIN)).status_code == 404
