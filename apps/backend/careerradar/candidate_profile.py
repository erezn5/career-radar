"""Owner-scoped, candidate-confirmed profile data and the temporary CV draft contract."""

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.intelligence.normalization import Arrangement, Category, Seniority
from careerradar.models import CandidateProfile, User

DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MAX_CV_UPLOAD_BYTES = 4 * 1024 * 1024
MAX_PROFILE_BYTES = 128 * 1024
MAX_ROLES = 16
MAX_ITEMS = 20
MAX_ITEM_LENGTH = 180


def printable(value: str) -> str:
    if not value.isprintable():
        raise ValueError("Invalid profile text")
    return value


Entry = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_ITEM_LENGTH),
    AfterValidator(printable),
]
Period = Annotated[str, StringConstraints(pattern=r"^(19|20)[0-9]{2}(-(0[1-9]|1[0-2]))?$")]
Entries = Annotated[list[Entry], Field(max_length=MAX_ITEMS)]


class ProfileModel(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class Role(ProfileModel):
    title: Entry
    employer: Entry | None = None
    start: Period | None = None
    end: Period | Literal["present"] | None = None


class ProfileFacts(ProfileModel):
    roles: list[Role] = Field(default_factory=list, max_length=MAX_ROLES)
    skills: Entries = Field(default_factory=list)
    leadership: Entries = Field(default_factory=list)
    education: Entries = Field(default_factory=list)
    certifications: Entries = Field(default_factory=list)
    languages: Entries = Field(default_factory=list)
    achievements: Entries = Field(default_factory=list)


class ProfileLabels(ProfileModel):
    categories: list[Category] = Field(default_factory=list, max_length=len(Category))
    seniority: Seniority | None = None


class ProfileData(ProfileFacts):
    labels: ProfileLabels = Field(default_factory=ProfileLabels)
    work_availability: dict[Arrangement, Literal["available", "unavailable"]] = Field(
        default_factory=dict, max_length=len(Arrangement)
    )


class ProfileWrite(ProfileModel):
    revision: UUID | None
    profile: ProfileData


class ProfileView(ProfileModel):
    revision: UUID | None
    profile: ProfileData
    max_upload_bytes: int


class CvDraft(ProfileModel):
    facts: ProfileFacts
    suggested: ProfileLabels
    incomplete: bool


async def profile_view(session: AsyncSession, owner: UUID, limit: int) -> ProfileView:
    row = await session.get(CandidateProfile, owner)
    return ProfileView(
        revision=row.revision if row else None,
        profile=ProfileData.model_validate(row.data) if row else ProfileData(),
        max_upload_bytes=limit,
    )


async def lock_profile(session: AsyncSession, owner: UUID) -> CandidateProfile | None:
    # Lock the owner even when no profile exists, serializing create, edit and delete.
    await session.execute(select(User.id).where(User.id == owner).with_for_update())
    return await session.get(CandidateProfile, owner)


async def save_profile(
    session: AsyncSession, owner: UUID, values: ProfileWrite, limit: int
) -> ProfileView:
    row = await lock_profile(session, owner)
    if (row.revision if row else None) != values.revision:
        raise HTTPException(409, "profile_changed")
    revision = uuid4()
    data = values.profile.model_dump(mode="json")
    if row:
        row.revision, row.data = revision, data
    else:
        session.add(CandidateProfile(user_id=owner, revision=revision, data=data))
    await session.commit()
    return ProfileView(revision=revision, profile=values.profile, max_upload_bytes=limit)


async def delete_profile(session: AsyncSession, owner: UUID, revision: UUID) -> None:
    row = await lock_profile(session, owner)
    if row and row.revision != revision:
        raise HTTPException(409, "profile_changed")
    if row:
        await session.execute(delete(CandidateProfile).where(CandidateProfile.user_id == owner))
    await session.commit()
