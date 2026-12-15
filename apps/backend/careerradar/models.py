from datetime import date, datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from careerradar.domain import (
    Completeness,
    EventType,
    JobStatus,
    Provider,
    Region,
    RunStatus,
    Trigger,
)


class Base(DeclarativeBase):
    type_annotation_map: ClassVar[dict[type[datetime], sa.DateTime]] = {
        datetime: sa.DateTime(timezone=True)
    }


def values(members: type[StrEnum]) -> list[str]:
    return [member.value for member in members]


class User(Base):
    __tablename__ = "users"
    __table_args__ = (sa.UniqueConstraint("issuer", "subject", name="uq_user_identity"),)

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    issuer: Mapped[str] = mapped_column(sa.String(250))
    subject: Mapped[str] = mapped_column(sa.String(255))
    display_name: Mapped[str | None] = mapped_column(sa.String(200))


class UserSession(Base):
    __tablename__ = "user_sessions"

    token_digest: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(sa.ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(index=True)


class SignInAttempt(Base):
    __tablename__ = "sign_in_attempts"

    token_digest: Mapped[str] = mapped_column(sa.String(64), primary_key=True)
    state: Mapped[str] = mapped_column(sa.String(128))
    nonce: Mapped[str] = mapped_column(sa.String(128))
    code_verifier: Mapped[str] = mapped_column(sa.String(128))
    destination: Mapped[str] = mapped_column(sa.String(80))
    expires_at: Mapped[datetime] = mapped_column(index=True)


class SavedJob(Base):
    __tablename__ = "saved_jobs"
    __table_args__ = (sa.Index("ix_saved_jobs_owner_date", "user_id", "saved_at", "posting_id"),)

    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # A durable reference survives a posting purge. Display fields come from the existing job.
    posting_id: Mapped[UUID] = mapped_column(primary_key=True)
    saved_at: Mapped[datetime] = mapped_column(server_default=sa.func.now())


class TrackedApplication(Base):
    __tablename__ = "tracked_applications"
    __table_args__ = (
        sa.CheckConstraint(
            "status IN ('applied', 'interview', 'offer', 'rejected', 'withdrawn')",
            name="ck_tracked_application_status",
        ),
        sa.Index("ix_tracked_applications_owner_date", "user_id", "applied_on", "posting_id"),
    )

    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    posting_id: Mapped[UUID] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(sa.String(16))
    applied_on: Mapped[date]
    notes: Mapped[str | None] = mapped_column(sa.String(2000))


class CandidatePreferences(Base):
    __tablename__ = "candidate_preferences"

    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    titles: Mapped[list[str]] = mapped_column(ARRAY(sa.String(100)))
    categories: Mapped[list[str]] = mapped_column(ARRAY(sa.String(16)))
    seniority: Mapped[list[str]] = mapped_column(ARRAY(sa.String(16)))
    locality_ids: Mapped[list[int]] = mapped_column(ARRAY(sa.Integer))
    arrangements: Mapped[list[str]] = mapped_column(ARRAY(sa.String(16)))


class CandidateProfile(Base):
    __tablename__ = "candidate_profiles"

    user_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    revision: Mapped[UUID]
    data: Mapped[dict[str, object]] = mapped_column(JSONB)


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    slug: Mapped[str] = mapped_column(sa.String(100), unique=True)
    name: Mapped[str] = mapped_column(sa.String(250))
    created_at: Mapped[datetime] = mapped_column(server_default=sa.func.now())


class CareerSource(Base):
    __tablename__ = "career_sources"
    __table_args__ = (
        sa.UniqueConstraint("provider", "region", "board_key", name="uq_career_source_board"),
        sa.CheckConstraint("revision >= 0", name="ck_career_source_revision"),
        sa.CheckConstraint("accepted_count >= 0", name="ck_career_source_accepted_count"),
        sa.CheckConstraint("NOT synthetic OR NOT enabled", name="ck_synthetic_source_disabled"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    company_id: Mapped[UUID] = mapped_column(sa.ForeignKey("companies.id"), index=True)
    provider: Mapped[Provider] = mapped_column(
        sa.Enum(
            Provider,
            name="provider",
            native_enum=False,
            create_constraint=True,
            values_callable=values,
        )
    )
    region: Mapped[Region] = mapped_column(
        sa.Enum(
            Region, name="region", native_enum=False, create_constraint=True, values_callable=values
        )
    )
    board_key: Mapped[str] = mapped_column(sa.String(100))
    permission_reference: Mapped[str] = mapped_column(sa.String(500))
    enabled: Mapped[bool] = mapped_column(server_default=sa.true())
    synthetic: Mapped[bool] = mapped_column(server_default=sa.false())
    revision: Mapped[int] = mapped_column(sa.BigInteger, server_default="0")
    accepted_count: Mapped[int | None]


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        sa.UniqueConstraint("source_id", "external_id", name="uq_job_source_external"),
        sa.Index("ix_jobs_discovery_order", "first_seen_at", "id"),
        sa.Index("ix_jobs_source_status", "source_id", "status"),
        sa.CheckConstraint("miss_count >= 0", name="ck_job_miss_count"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(sa.ForeignKey("career_sources.id"))
    external_id: Mapped[str] = mapped_column(sa.String(250))
    title: Mapped[str] = mapped_column(sa.String(500))
    locations: Mapped[list[str]] = mapped_column(JSONB)
    description_html: Mapped[str] = mapped_column(sa.Text)
    posting_url: Mapped[str] = mapped_column(sa.Text)
    first_seen_at: Mapped[datetime]
    last_seen_at: Mapped[datetime]
    last_verified_at: Mapped[datetime]
    source_published_at: Mapped[datetime | None]
    status: Mapped[JobStatus] = mapped_column(
        sa.Enum(
            JobStatus,
            name="job_status",
            native_enum=False,
            create_constraint=True,
            values_callable=values,
        )
    )
    miss_count: Mapped[int] = mapped_column(server_default="0")


class CollectionRun(Base):
    __tablename__ = "collection_runs"
    __table_args__ = (
        sa.Index("ix_runs_source_started", "source_id", "started_at"),
        sa.UniqueConstraint("source_id", "applied_revision", name="uq_run_source_revision"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    source_id: Mapped[UUID] = mapped_column(sa.ForeignKey("career_sources.id"))
    trigger: Mapped[Trigger] = mapped_column(
        sa.Enum(
            Trigger,
            name="run_trigger",
            native_enum=False,
            create_constraint=True,
            values_callable=values,
        )
    )
    status: Mapped[RunStatus] = mapped_column(
        sa.Enum(
            RunStatus,
            name="run_status",
            native_enum=False,
            create_constraint=True,
            values_callable=values,
        )
    )
    completeness: Mapped[Completeness | None] = mapped_column(
        sa.Enum(
            Completeness,
            name="completeness",
            native_enum=False,
            create_constraint=True,
            values_callable=values,
        )
    )
    started_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    finished_at: Mapped[datetime | None]
    observed_count: Mapped[int | None]
    diagnostics: Mapped[list[str]] = mapped_column(JSONB, server_default="[]")
    anomaly: Mapped[bool] = mapped_column(server_default=sa.false())
    applied_revision: Mapped[int | None] = mapped_column(sa.BigInteger)
    snapshot_digest: Mapped[str | None] = mapped_column(sa.String(64))


class RecoveryApproval(Base):
    __tablename__ = "recovery_approvals"

    reviewed_run_id: Mapped[UUID] = mapped_column(
        sa.ForeignKey("collection_runs.id"), primary_key=True
    )
    operator: Mapped[str] = mapped_column(sa.String(100))
    review_reference: Mapped[str] = mapped_column(sa.String(250))
    approved_at: Mapped[datetime]
    expires_at: Mapped[datetime]
    applied_run_id: Mapped[UUID | None] = mapped_column(
        sa.ForeignKey("collection_runs.id"), unique=True
    )


class JobEvent(Base):
    __tablename__ = "job_events"
    __table_args__ = (
        sa.UniqueConstraint("job_id", "run_id", "event_type", name="uq_job_run_event_type"),
        sa.Index("ix_job_events_run_id", "run_id"),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"))
    run_id: Mapped[UUID] = mapped_column(sa.ForeignKey("collection_runs.id"))
    event_type: Mapped[EventType] = mapped_column(
        sa.Enum(
            EventType,
            name="job_event_type",
            native_enum=False,
            create_constraint=True,
            values_callable=values,
        )
    )
    occurred_at: Mapped[datetime]
    previous_values: Mapped[dict[str, object]] = mapped_column(JSONB, server_default="{}")


class FixtureIdentity(Base):
    __tablename__ = "fixture_identities"
    __table_args__ = (
        sa.CheckConstraint(
            "(namespace IS NULL) = (requisition IS NULL)", name="ck_fixture_requisition_pair"
        ),
    )

    job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"), primary_key=True)
    namespace: Mapped[str | None] = mapped_column(sa.String(100))
    requisition: Mapped[str | None] = mapped_column(sa.String(160))
    verified_apply_url: Mapped[bool] = mapped_column(server_default=sa.false())


class CanonicalJob(Base):
    __tablename__ = "canonical_jobs"
    __table_args__ = (
        sa.CheckConstraint("id <> merged_into_id", name="ck_canonical_no_self_alias"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    anchor_job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"), unique=True)
    company_id: Mapped[UUID] = mapped_column(sa.ForeignKey("companies.id"))
    merged_into_id: Mapped[UUID | None] = mapped_column(sa.ForeignKey("canonical_jobs.id"))


class CanonicalMembership(Base):
    __tablename__ = "canonical_memberships"
    __table_args__ = (
        sa.Index(
            "uq_membership_current_job",
            "job_id",
            unique=True,
            postgresql_where=sa.text("ended_at IS NULL"),
        ),
        sa.CheckConstraint("ended_at >= started_at", name="ck_membership_period"),
    )

    id: Mapped[int] = mapped_column(sa.BigInteger, primary_key=True)
    job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"), index=True)
    canonical_id: Mapped[UUID] = mapped_column(sa.ForeignKey("canonical_jobs.id"), index=True)
    started_at: Mapped[datetime]
    ended_at: Mapped[datetime | None]
    method: Mapped[str] = mapped_column(sa.String(32))
    evidence_reference: Mapped[str] = mapped_column(sa.Text)
    rule_version: Mapped[str] = mapped_column(sa.String(16))


class IntelligenceState(Base):
    __tablename__ = "intelligence_state"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    generation: Mapped[UUID]


def search_vector(configuration: str) -> sa.Computed:
    weighted_fields = (("title_tokens", "A"), ("aliases", "B"), ("facets", "C"), ("body", "D"))
    expression = " || ".join(
        f"setweight(to_tsvector('{configuration}'::regconfig, {field}), '{weight}')"
        for field, weight in weighted_fields
    )
    return sa.Computed(expression, persisted=True)


class IntelligenceDocument(Base):
    __tablename__ = "intelligence_documents"
    __table_args__ = (
        sa.Index("ix_intelligence_simple", "simple_vector", postgresql_using="gin"),
        sa.Index("ix_intelligence_english", "english_vector", postgresql_using="gin"),
        sa.Index("ix_intelligence_localities", "locality_ids", postgresql_using="gin"),
        sa.Index("ix_intelligence_categories", "categories", postgresql_using="gin"),
        sa.Index(
            "ix_intelligence_title_trgm",
            "title_tokens",
            postgresql_using="gin",
            postgresql_ops={"title_tokens": "public.gin_trgm_ops"},
        ),
        sa.Index("ix_intelligence_discovery", "has_open_members", "discovered_at", "canonical_id"),
    )

    canonical_id: Mapped[UUID] = mapped_column(sa.ForeignKey("canonical_jobs.id"), primary_key=True)
    representative_job_id: Mapped[UUID] = mapped_column(sa.ForeignKey("jobs.id"))
    title: Mapped[str] = mapped_column(sa.Text)
    title_tokens: Mapped[str] = mapped_column(sa.Text)
    aliases: Mapped[str] = mapped_column(sa.Text)
    facets: Mapped[str] = mapped_column(sa.Text)
    body: Mapped[str] = mapped_column(sa.Text)
    locations: Mapped[list[str]] = mapped_column(JSONB)
    locality_ids: Mapped[list[int]] = mapped_column(ARRAY(sa.Integer))
    country: Mapped[str | None] = mapped_column(sa.String(2))
    eligible_remote_country: Mapped[str | None] = mapped_column(sa.String(2))
    arrangement: Mapped[str | None] = mapped_column(sa.String(16))
    seniority: Mapped[str | None] = mapped_column(sa.String(16))
    management_track: Mapped[bool | None]
    categories: Mapped[list[str]] = mapped_column(ARRAY(sa.String(24)))
    language: Mapped[str] = mapped_column(sa.String(16))
    posting_url: Mapped[str] = mapped_column(sa.Text)
    sort_date: Mapped[datetime]
    discovered_at: Mapped[datetime]
    has_open_members: Mapped[bool] = mapped_column(server_default=sa.true())
    evidence: Mapped[dict[str, object]] = mapped_column(JSONB)
    simple_vector: Mapped[str] = mapped_column(TSVECTOR, search_vector("simple"))
    english_vector: Mapped[str] = mapped_column(TSVECTOR, search_vector("english"))
