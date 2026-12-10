from datetime import datetime
from enum import StrEnum
from typing import ClassVar
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB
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
