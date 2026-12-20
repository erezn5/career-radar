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
        return self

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
