"""Test-only Google stand-in. Every provider HTTP request stays in memory."""

import asyncio
import base64
import hashlib
import os
from datetime import UTC, datetime, timedelta
from html import escape
from time import time
from urllib.parse import parse_qs, urlencode, urlsplit
from uuid import NAMESPACE_URL, uuid4, uuid5

import httpx
import uvicorn
from careerradar.api import create_app
from careerradar.auth import ISSUER
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from careerradar.domain import Completeness, EventType, RunStatus, Trigger
from careerradar.intelligence.fixtures import local_fixture_settings
from careerradar.models import (
    CandidateProfile,
    CareerSource,
    CollectionRun,
    IntelligenceDocument,
    Job,
    JobEvent,
    SavedJob,
    TrackedApplication,
    User,
)
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse
from joserfc import jwt
from joserfc.jwk import RSAKey
from pydantic import SecretStr
from sqlalchemy import select

CLIENT_ID = "fixture-client"
ISSUER_CERTS = "https://www.googleapis.com/oauth2/v3/certs"


def token_transport() -> httpx.MockTransport:
    key = RSAKey.generate_key(parameters={"kid": "fixture-key"})
    other_key = RSAKey.generate_key(parameters={"kid": "fixture-key"})

    def provider(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if request.method == "GET" and url == ISSUER_CERTS:
            return httpx.Response(200, json={"keys": [key.as_dict()]})
        assert request.method == "POST" and url == "https://oauth2.googleapis.com/token"
        form = parse_qs(request.content.decode())
        code = parse_qs(form["code"][0])
        challenge = (
            base64.urlsafe_b64encode(hashlib.sha256(form["code_verifier"][0].encode()).digest())
            .decode()
            .rstrip("=")
        )
        assert form["grant_type"] == ["authorization_code"]
        assert form["client_id"] == [CLIENT_ID]
        assert challenge == code["challenge"][0]
        assert form["redirect_uri"] == code["redirect_uri"]
        case = code.get("case", ["success"])[0]
        if case == "provider_error":
            return httpx.Response(
                400, json={"error": "invalid_grant", "error_description": "secret"}
            )
        if case == "timeout":
            raise httpx.ReadTimeout("secret")
        if case == "malformed":
            return httpx.Response(200, content="not JSON")
        now = int(time())
        subject = code["subject"][0]
        claims = {
            "iss": ISSUER if case != "issuer" else "https://other.example",
            "sub": subject,
            "aud": CLIENT_ID if case != "audience" else "other-client",
            "iat": now,
            "exp": now - 30 if case == "expired" else now + 120,
            "nonce": code["nonce"][0] if case != "nonce" else "different-nonce",
            "name": "Demo Admin" if subject == "fixture-admin" else "Demo Candidate",
            "role": "administrator",
            "email": f"{subject}@example.test",
            "email_verified": case != "unverified_email",
        }
        token = jwt.encode(
            {"alg": "RS256", "kid": "fixture-key"},
            claims,
            other_key if case == "signature" else key,
        )
        return httpx.Response(
            200, json={"id_token": token, "access_token": "unused", "token_type": "Bearer"}
        )

    return httpx.MockTransport(provider)


def mock_callback(authorization: str, subject: str, case: str = "success") -> str:
    query = parse_qs(urlsplit(authorization).query)
    assert query["code_challenge_method"] == ["S256"]
    redirect_uri = query["redirect_uri"][0]
    code = urlencode(
        {
            "nonce": query["nonce"][0],
            "challenge": query["code_challenge"][0],
            "redirect_uri": redirect_uri,
            "subject": subject,
            "case": case,
        }
    )
    return redirect_uri + "?" + urlencode({"state": query["state"][0], "code": code})


async def seed_operations(settings: Settings) -> None:
    """Populate the disposable browser demo with persisted, synthetic operational history."""
    engine = create_engine(settings)
    sessions = create_sessions(engine)
    now = datetime.now(UTC)
    cases = (
        (RunStatus.SUCCEEDED, Completeness.COMPLETE),
        (RunStatus.FAILED, Completeness.FAILED),
        (RunStatus.ANOMALOUS, Completeness.COMPLETE),
    )
    try:
        async with sessions.begin() as session:
            if os.environ.get("CAREERRADAR_SEED_REVIEW_CANDIDATE") == "true":
                owner = await session.scalar(
                    select(User.id).where(
                        User.issuer == ISSUER, User.subject == "fixture-candidate"
                    )
                )
                if owner is None:
                    user = User(
                        issuer=ISSUER, subject="fixture-candidate", display_name="Demo Candidate"
                    )
                    session.add(user)
                    await session.flush()
                    jobs = list(
                        await session.scalars(
                            select(IntelligenceDocument.representative_job_id)
                            .where(IntelligenceDocument.has_open_members)
                            .order_by(
                                IntelligenceDocument.discovered_at.desc(),
                                IntelligenceDocument.canonical_id,
                            )
                            .limit(6)
                        )
                    )
                    session.add_all(
                        [
                            SavedJob(user_id=user.id, posting_id=posting_id)
                            for posting_id in jobs[:2]
                        ]
                    )
                    for posting_id, stage in zip(
                        jobs[2:], ("applied", "interview", "offer", "withdrawn"), strict=False
                    ):
                        session.add(
                            TrackedApplication(
                                user_id=user.id,
                                posting_id=posting_id,
                                status=stage,
                                applied_on=now.date(),
                                notes="Synthetic review fixture",
                            )
                        )
                    session.add(
                        CandidateProfile(
                            user_id=user.id,
                            revision=uuid4(),
                            data={
                                "roles": [
                                    {
                                        "title": "Senior Data Engineer",
                                        "start": "2017",
                                        "end": "present",
                                    }
                                ],
                                "skills": ["Python", "SQL"],
                                "labels": {"seniority": "senior"},
                            },
                        )
                    )
            sources = await session.scalars(
                select(CareerSource)
                .where(CareerSource.synthetic.is_(True))
                .order_by(CareerSource.provider, CareerSource.board_key)
            )
            for index, (source, (status, completeness)) in enumerate(
                zip(sources, cases, strict=False)
            ):
                run_id = uuid5(NAMESPACE_URL, f"careerradar:phase36-demo:{source.id}:{status}")
                if await session.get(CollectionRun, run_id):
                    continue
                started = now - timedelta(minutes=12 - 3 * index)
                session.add(
                    CollectionRun(
                        id=run_id,
                        source_id=source.id,
                        trigger=Trigger.MANUAL,
                        status=status,
                        completeness=completeness,
                        started_at=started,
                        expires_at=started + timedelta(minutes=5),
                        finished_at=started + timedelta(seconds=9),
                        anomaly=status == RunStatus.ANOMALOUS,
                        diagnostics=[],
                    )
                )
                if status == RunStatus.SUCCEEDED:
                    await session.flush()
                    job_ids = await session.scalars(
                        select(Job.id).where(Job.source_id == source.id).order_by(Job.id).limit(2)
                    )
                    for job_id in job_ids:
                        session.add(
                            JobEvent(
                                run_id=run_id,
                                job_id=job_id,
                                event_type=EventType.DISCOVERED,
                                occurred_at=started,
                            )
                        )
    finally:
        await engine.dispose()


def main() -> None:
    port = int(os.environ.get("CAREERRADAR_TEST_API_PORT", "8181"))
    settings = Settings().model_copy(
        update={
            "auth_enabled": True,
            "auth_google_client_id": CLIENT_ID,
            "auth_google_client_secret": SecretStr("fixture-secret"),
            "auth_admin_subjects": frozenset({"fixture-admin"}),
            "auth_api_origin": f"http://127.0.0.1:{port}",
        }
    )
    local_fixture_settings(settings)
    asyncio.run(seed_operations(settings))
    app = create_app(
        Settings.model_validate(settings.model_dump()),
        oidc_transport=token_transport(),
        oidc_authorize_url=f"http://localhost:{port}/test-oidc/authorize",
    )

    @app.get("/test-oidc/authorize", include_in_schema=False)
    async def authorize(request: Request) -> HTMLResponse:
        expected = f"http://127.0.0.1:{port}/api/v1/auth/callback"
        if request.query_params.get("redirect_uri") != expected:
            raise HTTPException(400, "Invalid callback")
        candidate = mock_callback(str(request.url), "fixture-candidate")
        admin = mock_callback(str(request.url), "fixture-admin")
        desktop = mock_callback(str(request.url), "fixture-workspace-desktop")
        mobile = mock_callback(str(request.url), "fixture-workspace-mobile")
        match_desktop = mock_callback(str(request.url), "fixture-matching-desktop")
        match_mobile = mock_callback(str(request.url), "fixture-matching-mobile")
        recommend_desktop = mock_callback(str(request.url), "fixture-recommendations-desktop")
        recommend_mobile = mock_callback(str(request.url), "fixture-recommendations-mobile")
        pipeline_desktop = mock_callback(str(request.url), "fixture-pipeline-desktop")
        pipeline_mobile = mock_callback(str(request.url), "fixture-pipeline-mobile")
        pipeline_observer = mock_callback(str(request.url), "fixture-pipeline-observer")
        denied = (
            expected
            + "?"
            + urlencode({"state": request.query_params["state"], "error": "access_denied"})
        )
        return HTMLResponse(
            '<!doctype html><html lang="en"><title>Mock OIDC</title><h1>Mock identity provider</h1>'
            f'<p><a href="{escape(candidate)}">Fixture candidate</a></p>'
            f'<p><a href="{escape(admin)}">Fixture administrator</a></p>'
            f'<p><a href="{escape(desktop)}">Fixture workspace desktop</a></p>'
            f'<p><a href="{escape(mobile)}">Fixture workspace mobile</a></p>'
            f'<p><a href="{escape(match_desktop)}">Fixture matching desktop</a></p>'
            f'<p><a href="{escape(match_mobile)}">Fixture matching mobile</a></p>'
            f'<p><a href="{escape(recommend_desktop)}">Fixture recommendations desktop</a></p>'
            f'<p><a href="{escape(recommend_mobile)}">Fixture recommendations mobile</a></p>'
            f'<p><a href="{escape(pipeline_desktop)}">Fixture pipeline desktop</a></p>'
            f'<p><a href="{escape(pipeline_mobile)}">Fixture pipeline mobile</a></p>'
            f'<p><a href="{escape(pipeline_observer)}">Fixture pipeline observer</a></p>'
            f'<p><a href="{escape(denied)}">Deny sign-in</a></p></html>',
            headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
        )

    uvicorn.run(app, host="127.0.0.1", port=port, access_log=False)


if __name__ == "__main__":
    main()
