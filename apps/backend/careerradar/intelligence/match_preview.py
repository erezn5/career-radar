"""One authenticated, on-demand read of a local synthetic posting and owner profile."""

from datetime import UTC, date, datetime
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.candidate_profile import ProfileData
from careerradar.config import MatchingWeights
from careerradar.domain import JobStatus
from careerradar.intelligence.matching import (
    CALIBRATED_POLICY,
    MAX_DESCRIPTION,
    MatchResult,
    Vacancy,
    assess_match,
)
from careerradar.models import (
    CandidatePreferences,
    CandidateProfile,
    CanonicalMembership,
    CareerSource,
    IntelligenceDocument,
    Job,
)
from careerradar.workspace import Preferences


class MatchPreview(MatchResult):
    posting_id: UUID
    canonical_id: UUID
    evaluated_on: date


async def posting_match(
    session: AsyncSession, owner: UUID, posting_id: UUID, weights: MatchingWeights
) -> MatchPreview | None:
    # A single statement reads both current personal records and the posting.
    query = (
        select(
            Job.title,
            Job.locations,
            func.left(Job.description_html, MAX_DESCRIPTION + 1),
            CanonicalMembership.canonical_id,
            CandidateProfile.data,
            CandidatePreferences,
        )
        .select_from(Job)
        .join(CareerSource, CareerSource.id == Job.source_id)
        .join(CanonicalMembership, CanonicalMembership.job_id == Job.id)
        .join(
            IntelligenceDocument,
            IntelligenceDocument.canonical_id == CanonicalMembership.canonical_id,
        )
        .outerjoin(CandidateProfile, CandidateProfile.user_id == owner)
        .outerjoin(CandidatePreferences, CandidatePreferences.user_id == owner)
        .where(
            Job.id == posting_id,
            Job.status != JobStatus.CLOSED,
            CareerSource.synthetic.is_(True),
            CanonicalMembership.ended_at.is_(None),
        )
    )
    row = (await session.execute(query)).tuples().one_or_none()
    if row is None:
        return None
    title, locations, description, canonical, data, preferences = row
    today = datetime.now(UTC).date()
    result = assess_match(
        ProfileData.model_validate(data) if data is not None else ProfileData(),
        Preferences.model_validate(preferences) if preferences else Preferences(),
        Vacancy(title, locations, description),
        weights=weights,
        as_of=today,
        policy=CALIBRATED_POLICY,
    ).result
    return MatchPreview(
        **result.model_dump(), posting_id=posting_id, canonical_id=canonical, evaluated_on=today
    )
