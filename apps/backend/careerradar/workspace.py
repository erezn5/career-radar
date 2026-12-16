"""Personal records and read-only resolution of synthetic vacancies."""

from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator
from sqlalchemy import Select, Text, case, cast, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.domain import JobStatus
from careerradar.intelligence.normalization import LOCALITIES, Category, Seniority, matching_text
from careerradar.intelligence.projection import PROJECTION_LOCK
from careerradar.models import (
    CandidatePreferences,
    CanonicalMembership,
    CareerSource,
    Company,
    IntelligenceDocument,
    Job,
    SavedJob,
    TrackedApplication,
    User,
)

WORKSPACE_PATH = "/api/v1/workspace"
ApplicationStatus = Literal["applied", "interview", "offer", "rejected", "withdrawn"]
ApplicationFilter = ApplicationStatus | Literal["closed"]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000)]


class Vacancy(BaseModel):
    posting_id: UUID
    canonical_id: UUID | None = None
    title: str | None = None
    company: str | None = None
    locations: list[str] = Field(default_factory=list)
    availability: Literal["available", "closed", "unavailable"] = "unavailable"


class SavedVacancy(Vacancy):
    saved_at: datetime


class ApplicationInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ApplicationStatus = "applied"
    applied_on: date
    notes: Note | None = None

    @field_validator("notes")
    @classmethod
    def validate_notes(cls, value: str | None) -> str | None:
        if value and any(not char.isprintable() and char not in "\n\r\t" for char in value):
            raise ValueError("Invalid note")
        return value or None


class Application(Vacancy, ApplicationInput):
    pass


class ApplicationStage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: ApplicationStatus
    previous_status: ApplicationStatus


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    titles: list[Title] = Field(default_factory=list, max_length=10)
    categories: list[Category] = Field(default_factory=list, max_length=7)
    seniority: list[Seniority] = Field(default_factory=list, max_length=9)
    locality_ids: list[int] = Field(default_factory=list, max_length=8)
    arrangements: list[Literal["remote", "hybrid"]] = Field(default_factory=list, max_length=2)

    @field_validator("titles")
    @classmethod
    def unique_titles(cls, values: list[str]) -> list[str]:
        titles: dict[str, str] = {}
        for value in values:
            if not value.isprintable() or not (key := matching_text(value).strip()):
                raise ValueError("Invalid title")
            titles.setdefault(key, value)
        return list(titles.values())

    @field_validator("locality_ids")
    @classmethod
    def known_locality_ids(cls, values: list[int]) -> list[int]:
        if any(value not in LOCALITIES for value in values):
            raise ValueError("Unknown locality")
        return list(dict.fromkeys(values))

    @field_validator("categories", "seniority", "arrangements")
    @classmethod
    def unique_values[T](cls, values: list[T]) -> list[T]:
        return list(dict.fromkeys(values))


async def vacancies(session: AsyncSession, ids: list[UUID]) -> dict[UUID, Vacancy]:
    if not ids:
        return {}
    rows = await session.execute(
        select(
            Job.id,
            Job.title,
            Company.name,
            Job.locations,
            Job.status,
            IntelligenceDocument.canonical_id,
        )
        .join(CareerSource, CareerSource.id == Job.source_id)
        .join(Company, Company.id == CareerSource.company_id)
        .outerjoin(
            CanonicalMembership,
            (CanonicalMembership.job_id == Job.id) & CanonicalMembership.ended_at.is_(None),
        )
        .outerjoin(
            IntelligenceDocument,
            IntelligenceDocument.canonical_id == CanonicalMembership.canonical_id,
        )
        .where(Job.id.in_(ids), CareerSource.synthetic.is_(True))
    )
    return {
        posting_id: Vacancy(
            posting_id=posting_id,
            title=title,
            company=company,
            locations=locations,
            canonical_id=canonical,
            availability=(
                "closed"
                if status == JobStatus.CLOSED
                else "available"
                if canonical
                else "unavailable"
            ),
        )
        for posting_id, title, company, locations, status, canonical in rows.tuples()
    }


def current_canonical(posting_ids: list[UUID]) -> Select[tuple[UUID]]:
    return select(CanonicalMembership.canonical_id).where(
        CanonicalMembership.job_id.in_(posting_ids), CanonicalMembership.ended_at.is_(None)
    )


def saved_for_postings(posting_ids: list[UUID]) -> Select[tuple[UUID]]:
    return select(CanonicalMembership.job_id).where(
        CanonicalMembership.ended_at.is_(None),
        CanonicalMembership.canonical_id.in_(current_canonical(posting_ids)),
    )


def vacancy_search(term: str) -> Select[tuple[UUID]]:
    return (
        select(Job.id)
        .join(CareerSource, CareerSource.id == Job.source_id)
        .join(Company, Company.id == CareerSource.company_id)
        .where(
            CareerSource.synthetic.is_(True),
            or_(
                Job.title.icontains(term, autoescape=True),
                Company.name.icontains(term, autoescape=True),
                cast(Job.locations, Text).icontains(term, autoescape=True),
            ),
        )
    )


async def list_saves(
    session: AsyncSession,
    user_id: UUID,
    posting_ids: list[UUID],
    offset: int = 0,
    *,
    term: str = "",
    exclude_tracked: bool = False,
) -> list[SavedVacancy]:
    query = select(SavedJob).where(SavedJob.user_id == user_id)
    if term:
        query = query.where(SavedJob.posting_id.in_(vacancy_search(term)))
    if exclude_tracked:
        tracked = select(TrackedApplication.posting_id).where(TrackedApplication.user_id == user_id)
        tracked_canonicals = select(CanonicalMembership.canonical_id).where(
            CanonicalMembership.ended_at.is_(None), CanonicalMembership.job_id.in_(tracked)
        )
        tracked_members = select(CanonicalMembership.job_id).where(
            CanonicalMembership.ended_at.is_(None),
            CanonicalMembership.canonical_id.in_(tracked_canonicals),
        )
        query = query.where(
            SavedJob.posting_id.not_in(tracked), SavedJob.posting_id.not_in(tracked_members)
        )
        # Historical bookmarks can become aliases when the projection merges openings.
        # Group the pipeline view alone so neither bookmark is deleted.
        member = CanonicalMembership
        ranked = (
            query.with_only_columns(
                SavedJob.posting_id,
                func.row_number()
                .over(
                    partition_by=(
                        member.canonical_id,
                        case((member.canonical_id.is_(None), SavedJob.posting_id)),
                    ),
                    order_by=(SavedJob.saved_at.desc(), SavedJob.posting_id),
                )
                .label("position"),
            )
            .outerjoin(member, (member.job_id == SavedJob.posting_id) & member.ended_at.is_(None))
            .subquery()
        )
        query = select(SavedJob).where(
            SavedJob.user_id == user_id,
            SavedJob.posting_id.in_(select(ranked.c.posting_id).where(ranked.c.position == 1)),
        )
    if posting_ids:
        query = query.where(
            or_(
                SavedJob.posting_id.in_(posting_ids),
                SavedJob.posting_id.in_(saved_for_postings(posting_ids)),
            )
        )
    records = (
        await session.scalars(
            query.order_by(SavedJob.saved_at.desc(), SavedJob.posting_id).offset(offset).limit(51)
        )
    ).all()
    jobs = await vacancies(session, [row.posting_id for row in records])
    return [
        SavedVacancy(
            **jobs.get(row.posting_id, Vacancy(posting_id=row.posting_id)).model_dump(),
            saved_at=row.saved_at,
        )
        for row in records
    ]


async def save(session: AsyncSession, user_id: UUID, posting_id: UUID) -> SavedVacancy:
    # The per-owner lock serializes competing saves through different postings in one group.
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())
    await session.execute(select(func.pg_advisory_xact_lock_shared(PROJECTION_LOCK)))
    existing = await list_saves(session, user_id, [posting_id])
    if existing:
        return next((row for row in existing if row.posting_id == posting_id), existing[0])
    job = (await vacancies(session, [posting_id])).get(posting_id)
    if not job or job.availability != "available":
        raise HTTPException(404, "Vacancy unavailable")
    record = SavedJob(user_id=user_id, posting_id=posting_id)
    session.add(record)
    await session.flush()
    await session.commit()
    return SavedVacancy(**job.model_dump(), saved_at=record.saved_at)


async def unsave(
    session: AsyncSession, user_id: UUID, posting_id: UUID, *, opportunity: bool
) -> None:
    target = SavedJob.posting_id == posting_id
    if opportunity:
        await session.execute(select(User.id).where(User.id == user_id).with_for_update())
        await session.execute(select(func.pg_advisory_xact_lock_shared(PROJECTION_LOCK)))
        target = or_(target, SavedJob.posting_id.in_(saved_for_postings([posting_id])))
    await session.execute(delete(SavedJob).where(SavedJob.user_id == user_id, target))
    await session.commit()


async def list_applications(
    session: AsyncSession,
    user_id: UUID,
    status: ApplicationFilter | None,
    offset: int,
    *,
    term: str = "",
    posting_id: UUID | None = None,
) -> list[Application]:
    query = select(TrackedApplication).where(TrackedApplication.user_id == user_id)
    if posting_id is not None:
        query = query.where(TrackedApplication.posting_id == posting_id)
    if status == "closed":
        query = query.where(TrackedApplication.status.in_(("rejected", "withdrawn")))
    elif status:
        query = query.where(TrackedApplication.status == status)
    if term:
        query = query.where(TrackedApplication.posting_id.in_(vacancy_search(term)))
    records = (
        await session.scalars(
            query.order_by(TrackedApplication.applied_on.desc(), TrackedApplication.posting_id)
            .offset(offset)
            .limit(51)
        )
    ).all()
    jobs = await vacancies(session, [row.posting_id for row in records])
    return [
        Application.model_validate(
            {
                **jobs.get(row.posting_id, Vacancy(posting_id=row.posting_id)).model_dump(),
                "applied_on": row.applied_on,
                "notes": row.notes,
                "status": row.status,
            }
        )
        for row in records
    ]


async def add_application(
    session: AsyncSession, user_id: UUID, posting_id: UUID, values: ApplicationInput
) -> None:
    await session.execute(select(User.id).where(User.id == user_id).with_for_update())
    await session.execute(select(func.pg_advisory_xact_lock_shared(PROJECTION_LOCK)))
    job = (await vacancies(session, [posting_id])).get(posting_id)
    if not job or job.canonical_id is None:
        raise HTTPException(404, "Vacancy unavailable")
    duplicate = await session.scalar(
        select(TrackedApplication.posting_id)
        .where(
            TrackedApplication.user_id == user_id,
            TrackedApplication.posting_id.in_(saved_for_postings([posting_id])),
        )
        .limit(1)
    )
    if duplicate is not None:
        raise HTTPException(409, "Application already tracked")
    created = await session.scalar(
        insert(TrackedApplication)
        .values(user_id=user_id, posting_id=posting_id, **values.model_dump())
        .on_conflict_do_nothing(index_elements=["user_id", "posting_id"])
        .returning(TrackedApplication.posting_id)
    )
    if created is None:
        raise HTTPException(409, "Application already tracked")
    await session.commit()


async def edit_application(
    session: AsyncSession, user_id: UUID, posting_id: UUID, values: ApplicationInput
) -> None:
    updated = await session.scalar(
        update(TrackedApplication)
        .where(TrackedApplication.user_id == user_id, TrackedApplication.posting_id == posting_id)
        .values(**values.model_dump())
        .returning(TrackedApplication.posting_id)
    )
    if updated is None:
        raise HTTPException(404, "Application unavailable")
    await session.commit()


async def move_application(
    session: AsyncSession, user_id: UUID, posting_id: UUID, values: ApplicationStage
) -> None:
    target = (
        TrackedApplication.user_id == user_id,
        TrackedApplication.posting_id == posting_id,
    )
    updated = await session.scalar(
        update(TrackedApplication)
        .where(*target, TrackedApplication.status == values.previous_status)
        .values(status=values.status)
        .returning(TrackedApplication.posting_id)
    )
    if updated is None:
        current = await session.scalar(select(TrackedApplication.status).where(*target))
        if current is None:
            raise HTTPException(404, "Application unavailable")
        if current != values.status:
            raise HTTPException(409, "Application status changed")
    await session.commit()


async def get_preferences(session: AsyncSession, user_id: UUID) -> Preferences:
    record = await session.get(CandidatePreferences, user_id)
    return Preferences.model_validate(record) if record else Preferences()


async def set_preferences(session: AsyncSession, user_id: UUID, values: Preferences) -> Preferences:
    data = values.model_dump(mode="json")
    await session.execute(
        insert(CandidatePreferences)
        .values(user_id=user_id, **data)
        .on_conflict_do_update(index_elements=["user_id"], set_=data)
    )
    await session.commit()
    return values
