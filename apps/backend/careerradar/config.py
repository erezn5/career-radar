import re
from pathlib import Path
from typing import Literal
from urllib.parse import SplitResult, urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

from careerradar.domain import Provider


class MatchingWeights(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    skills: int = Field(default=30, ge=1, le=100)
    role: int = Field(default=30, ge=1, le=100)
    seniority: int = Field(default=10, ge=1, le=100)
    experience: int = Field(default=10, ge=1, le=100)
    leadership: int = Field(default=10, ge=1, le=100)
    preferences: int = Field(default=10, ge=1, le=100)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="CAREERRADAR_",
        env_file=".env",
        secrets_dir=None,
        extra="ignore",
        hide_input_in_errors=True,
    )

    database_url: SecretStr | None = None
    private_preview_enabled: bool = False
    preview_service_token: SecretStr = Field(default_factory=lambda: SecretStr(""))
    preview_google_email: SecretStr = Field(default_factory=lambda: SecretStr(""))
    live_pilot_enabled: bool = False
    live_pilot_approval_file: Path | None = None
    job_intelligence_enabled: bool = False
    admin_workspace_enabled: bool = False
    personal_workspace_enabled: bool = False
    matching_preview_enabled: bool = False
    recommendations_enabled: bool = False
    matching_weights: MatchingWeights = Field(default_factory=MatchingWeights)
    cv_max_upload_bytes: int = Field(default=2 * 1024 * 1024, ge=1024, le=4 * 1024 * 1024)
    auth_enabled: bool = False
    auth_google_client_id: str = ""
    auth_google_client_secret: SecretStr = Field(default_factory=lambda: SecretStr(""))
    auth_frontend_origin: str = "http://127.0.0.1:3102"
    auth_api_origin: str = "http://127.0.0.1:8181"
    auth_admin_subjects: frozenset[str] = frozenset()
    auth_session_seconds: int = Field(default=28800, ge=60, le=86400)
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    concurrency: int = Field(default=4, ge=1, le=50)
    request_timeout_seconds: float = Field(default=10, gt=0, le=60)
    source_timeout_seconds: float = Field(default=120, gt=0, le=3600)
    max_attempts: int = Field(default=3, ge=1, le=10)
    retry_base_seconds: float = Field(default=0.5, gt=0)
    retry_max_seconds: float = Field(default=20, gt=0, le=120)
    provider_requests_per_second: dict[Provider, float] = Field(
        default_factory=lambda: dict.fromkeys(Provider, 2.0)
    )
    max_response_bytes: int = Field(default=16 * 1024 * 1024, ge=1024, le=64 * 1024 * 1024)
    lever_page_size: int = Field(default=100, ge=1, le=100)
    lever_max_pages: int = Field(default=50, ge=1, le=500)
    misses_before_close: int = Field(default=2, ge=2, le=30)
    anomaly_drop_fraction: float = Field(default=0.4, gt=0, le=1)
    schedule_interval_seconds: int = Field(default=3600, ge=60)
    database_timeout_seconds: int = Field(default=10, ge=1, le=60)

    @model_validator(mode="after")
    def validate_limits(self) -> "Settings":
        if self.retry_base_seconds > self.retry_max_seconds:
            raise ValueError("retry_base_seconds must not exceed retry_max_seconds")
        if any(not 0 < rate <= 100 for rate in self.provider_requests_per_second.values()):
            raise ValueError("provider request rates must be above 0 and at most 100")
        if self.auth_enabled:
            if not all(
                (
                    self.database_url,
                    self.auth_google_client_id.strip(),
                    self.auth_google_client_secret.get_secret_value().strip(),
                )
            ):
                raise ValueError("Authentication requires PostgreSQL and Google OIDC credentials")
            frontend, api = (
                self.validate_auth_origin(value)
                for value in (self.auth_frontend_origin, self.auth_api_origin)
            )
            if (frontend.scheme, frontend.hostname) != (api.scheme, api.hostname):
                raise ValueError("Authentication origins must share a scheme and hostname")
        if self.private_preview_enabled:
            self.validate_preview()
        return self

    def validate_preview(self) -> None:
        if (
            not (self.auth_enabled and self.job_intelligence_enabled)
            or self.admin_workspace_enabled
            or self.auth_admin_subjects
            or self.live_pilot_enabled
            or self.live_pilot_approval_file is not None
        ):
            raise ValueError("Private preview requires authentication and synthetic data only")
        if (
            not self.auth_frontend_origin.startswith("https://")
            or self.auth_frontend_origin != self.auth_api_origin
        ):
            raise ValueError("Private preview requires one canonical HTTPS browser origin")
        if not re.fullmatch(
            r"[A-Za-z0-9_-]{43,128}", self.preview_service_token.get_secret_value()
        ):
            raise ValueError("Configure a private preview service token")
        email = self.preview_google_email.get_secret_value()
        if (
            not re.fullmatch(r"[A-Za-z0-9.!_+%-]{1,64}@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", email)
            or len(email) > 254
        ):
            raise ValueError("Configure exactly one private preview Google email")
        self.validate_preview_database()

    def validate_preview_database(self) -> None:
        url = self.postgres_url()
        if url.host in {"127.0.0.1", "::1", "localhost"}:
            if url.database == "careerradar_preview" and not url.query:
                return
        elif (
            url.host
            and url.host.endswith(".neon.tech")
            and "-pooler." not in url.host
            and url.database == "careerradar"
            and url.port in {None, 5432}
            and url.query
            == {"sslmode": "verify-full", "sslrootcert": "system", "channel_binding": "require"}
        ):
            return
        raise ValueError("Private preview requires the dedicated database and verified Neon TLS")

    @staticmethod
    def validate_auth_origin(value: str) -> SplitResult:
        try:
            parsed = urlsplit(value)
            port = parsed.port
            host = parsed.hostname
            authority = f"[{host}]" if host and ":" in host else host
            default_port = 443 if parsed.scheme == "https" else 80
            if port is not None and port != default_port:
                authority = f"{authority}:{port}"
            canonical = f"{parsed.scheme}://{authority}"
            if (
                host
                and value == canonical
                and (
                    parsed.scheme == "https"
                    or (parsed.scheme == "http" and host in {"127.0.0.1", "::1"})
                )
            ):
                return parsed
        except ValueError:
            pass
        raise ValueError("Authentication requires canonical HTTPS or HTTP loopback origins")

    def postgres_url(self) -> URL:
        if self.database_url is None or not self.database_url.get_secret_value():
            raise ValueError("Set CAREERRADAR_DATABASE_URL")
        try:
            url = make_url(self.database_url.get_secret_value())
        except (ArgumentError, TypeError, ValueError):
            raise ValueError("Invalid CAREERRADAR_DATABASE_URL") from None
        if url.drivername not in {"postgresql", "postgresql+psycopg"}:
            raise ValueError("CAREERRADAR_DATABASE_URL must use PostgreSQL with psycopg")
        return url.set(drivername="postgresql+psycopg")
