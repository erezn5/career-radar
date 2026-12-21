"""Google OIDC and CareerRadar's opaque, database-backed browser sessions."""

import asyncio
import hashlib
import re
import secrets
from datetime import UTC, datetime, timedelta
from typing import Literal, Protocol, cast
from urllib.parse import urlsplit
from uuid import UUID

import httpx
from authlib.common.errors import AuthlibBaseError  # type: ignore[import-untyped]
from authlib.integrations.starlette_client import OAuth  # type: ignore[import-untyped]
from fastapi import HTTPException, Request
from fastapi.responses import RedirectResponse
from joserfc.errors import JoseError
from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.config import Settings
from careerradar.models import SignInAttempt, User, UserSession

ISSUER = "https://accounts.google.com"
GOOGLE_AUTHORIZE_URL = f"{ISSUER}/o/oauth2/v2/auth"
AUTH_PATH = "/api/v1/auth"
ATTEMPT_SECONDS = 600
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{43}")
Role = Literal["candidate", "administrator"]
Locale = Literal["en", "he"]
Destination = Literal[
    "profile",
    "admin",
    "jobs",
    "saved",
    "applications",
    "preferences",
    "career-profile",
    "recommended",
    "pipeline",
]


class Profile(BaseModel):
    id: UUID
    display_name: str | None
    role: Role


class SessionView(BaseModel):
    enabled: bool
    user: Profile | None


class OIDCClient(Protocol):
    async def create_authorization_url(
        self, redirect_uri: str, **kwargs: str
    ) -> dict[str, str]: ...

    async def fetch_access_token(self, **kwargs: str) -> dict[str, object]: ...

    async def parse_id_token(
        self, token: dict[str, object], *, nonce: str, leeway: int
    ) -> dict[str, object] | None: ...


def digest(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def cookie_token(request: Request, name: str) -> str | None:
    value = request.cookies.get(name, "")
    return value if TOKEN_PATTERN.fullmatch(value) else None


class Authentication:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
        *,
        authorize_url: str = GOOGLE_AUTHORIZE_URL,
    ):
        self.settings = settings
        self.secure = settings.auth_api_origin.startswith("https://")
        prefix = "__Host-" if self.secure else ""
        self.session_cookie = f"{prefix}careerradar_session"
        self.attempt_cookie = f"{prefix}careerradar_signin"
        options: dict[str, object] = {
            "scope": "openid profile email"
            if settings.private_preview_enabled
            else "openid profile",
            "code_challenge_method": "S256",
            "token_endpoint_auth_method": "client_secret_post",
            "timeout": 5.0,
            "trust_env": False,
        }
        if transport is not None:
            options["transport"] = transport
        self.client = cast(
            OIDCClient,
            OAuth().register(
                name="google",
                client_id=settings.auth_google_client_id,
                client_secret=settings.auth_google_client_secret.get_secret_value(),
                authorize_url=authorize_url,
                access_token_url="https://oauth2.googleapis.com/token",
                issuer=ISSUER,
                jwks_uri="https://www.googleapis.com/oauth2/v3/certs",
                id_token_signing_alg_values_supported=["RS256"],
                client_kwargs=options,
            ),
        )
        self.callback_url = f"{settings.auth_api_origin}{AUTH_PATH}/callback"

    def check_browser_request(self, request: Request, *, post: bool = False) -> None:
        valid_host = (
            getattr(request.state, "preview_service", False)
            if self.settings.private_preview_enabled
            else request.headers.get("host") == urlsplit(self.settings.auth_api_origin).netloc
        )
        if not valid_host:
            raise HTTPException(403, "Forbidden")
        if post and request.headers.getlist("origin") != [self.settings.auth_frontend_origin]:
            raise HTTPException(403, "Forbidden")

    def set_cookie(self, response: RedirectResponse, name: str, value: str, max_age: int) -> None:
        response.set_cookie(
            name, value, max_age=max_age, httponly=True, secure=self.secure, samesite="lax"
        )

    def clear_cookie(self, response: RedirectResponse, name: str) -> None:
        response.delete_cookie(name, httponly=True, secure=self.secure, samesite="lax")

    def page(self, path: str) -> RedirectResponse:
        return RedirectResponse(self.settings.auth_frontend_origin + path, status_code=303)

    def session_digest(self, token: str) -> str:
        if self.settings.private_preview_enabled:
            email = self.settings.preview_google_email.get_secret_value().lower()
            return digest(f"private-preview:{email}:{token}")
        return digest(token)

    async def profile(self, request: Request, session: AsyncSession) -> Profile | None:
        token = cookie_token(request, self.session_cookie)
        if token is None:
            return None
        user = await session.scalar(
            select(User)
            .join(UserSession, UserSession.user_id == User.id)
            .where(
                UserSession.token_digest == self.session_digest(token),
                UserSession.expires_at > datetime.now(UTC),
                User.issuer == ISSUER,
            )
        )
        if user is None:
            return None
        role: Role = (
            "administrator" if user.subject in self.settings.auth_admin_subjects else "candidate"
        )
        return Profile(id=user.id, display_name=user.display_name, role=role)

    async def sign_in(
        self,
        request: Request,
        session: AsyncSession,
        locale: Locale,
        destination: Destination,
        posting_id: UUID | None = None,
    ) -> RedirectResponse:
        self.check_browser_request(request, post=True)
        now = datetime.now(UTC)
        token, state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(4))
        authorization = await self.client.create_authorization_url(
            self.callback_url, state=state, nonce=nonce, code_verifier=verifier
        )
        target = f"/{locale}/{destination}"
        if posting_id and destination in {"jobs", "applications"}:
            target += f"?job={posting_id}"
        await session.execute(delete(SignInAttempt).where(SignInAttempt.expires_at <= now))
        previous = cookie_token(request, self.attempt_cookie)
        if previous:
            await session.execute(
                delete(SignInAttempt).where(SignInAttempt.token_digest == digest(previous))
            )
        session.add(
            SignInAttempt(
                token_digest=digest(token),
                state=digest(state),
                nonce=nonce,
                code_verifier=verifier,
                destination=target,
                expires_at=now + timedelta(seconds=ATTEMPT_SECONDS),
            )
        )
        await session.commit()
        response = RedirectResponse(authorization["url"], status_code=303)
        self.set_cookie(response, self.attempt_cookie, token, ATTEMPT_SECONDS)
        return response

    async def callback(self, request: Request, session: AsyncSession) -> RedirectResponse:
        self.check_browser_request(request)
        token = cookie_token(request, self.attempt_cookie)
        state = request.query_params.get("state", "")
        if not token or not TOKEN_PATTERN.fullmatch(state):
            return self.page("/en/sign-in?status=failed")
        # Consume the matching attempt before any provider request, even if that request fails.
        attempt = await session.scalar(
            delete(SignInAttempt)
            .where(
                SignInAttempt.token_digest == digest(token),
                SignInAttempt.state == digest(state),
                SignInAttempt.expires_at > datetime.now(UTC),
            )
            .returning(SignInAttempt)
        )
        await session.commit()
        if attempt is None:
            return self.page("/en/sign-in?status=failed")
        path, _, query = attempt.destination.partition("?")
        _, locale, destination = path.split("/")
        retry = f"/{locale}/sign-in?status=failed&destination={destination}"
        if query:
            retry += "&" + query
        failure = self.page(retry)
        self.clear_cookie(failure, self.attempt_cookie)
        code = request.query_params.get("code", "")
        if "error" in request.query_params or not code or len(code) > 4096:
            return failure

        try:
            async with asyncio.timeout(12):
                tokens = await self.client.fetch_access_token(
                    redirect_uri=self.callback_url,
                    code=code,
                    code_verifier=attempt.code_verifier,
                )
                claims = await self.client.parse_id_token(tokens, nonce=attempt.nonce, leeway=0)
        except (AuthlibBaseError, JoseError, httpx.HTTPError, TimeoutError, ValueError, TypeError):
            return failure
        if (
            not claims
            or claims.get("iss") != ISSUER
            or claims.get("azp", self.settings.auth_google_client_id)
            != self.settings.auth_google_client_id
        ):
            return failure
        if self.settings.private_preview_enabled:
            email = claims.get("email")
            approved = self.settings.preview_google_email.get_secret_value()
            if (
                not isinstance(email, str)
                or not email.isascii()
                or email.lower() != approved.lower()
                or claims.get("email_verified") is not True
            ):
                return failure
        subject = claims.get("sub")
        if not isinstance(subject, str) or not re.fullmatch(r"[!-~]{1,255}", subject):
            return failure
        name = claims.get("name")
        display_name = (
            "".join(char for char in name[:200] if char.isprintable()).strip()
            if isinstance(name, str)
            else None
        )
        identity = insert(User).values(issuer=ISSUER, subject=subject, display_name=display_name)
        user_id = await session.scalar(
            identity.on_conflict_do_update(
                constraint="uq_user_identity", set_={"display_name": display_name}
            ).returning(User.id)
        )
        assert user_id is not None
        now = datetime.now(UTC)
        await session.execute(delete(UserSession).where(UserSession.expires_at <= now))
        await self.invalidate(request, session)
        new_token = secrets.token_urlsafe(32)
        session.add(
            UserSession(
                token_digest=self.session_digest(new_token),
                user_id=user_id,
                expires_at=now + timedelta(seconds=self.settings.auth_session_seconds),
            )
        )
        await session.commit()
        response = self.page(attempt.destination)
        self.clear_cookie(response, self.attempt_cookie)
        self.set_cookie(
            response, self.session_cookie, new_token, self.settings.auth_session_seconds
        )
        return response

    async def invalidate(self, request: Request, session: AsyncSession) -> None:
        token = cookie_token(request, self.session_cookie)
        if token:
            await session.execute(
                delete(UserSession).where(UserSession.token_digest == self.session_digest(token))
            )

    async def sign_out(
        self, request: Request, session: AsyncSession, locale: Locale
    ) -> RedirectResponse:
        self.check_browser_request(request, post=True)
        await self.invalidate(request, session)
        attempt = cookie_token(request, self.attempt_cookie)
        if attempt:
            await session.execute(
                delete(SignInAttempt).where(SignInAttempt.token_digest == digest(attempt))
            )
        await session.commit()
        response = self.page(f"/{locale}")
        self.clear_cookie(response, self.session_cookie)
        self.clear_cookie(response, self.attempt_cookie)
        return response
