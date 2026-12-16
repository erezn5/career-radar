"""Bounded, owner-scoped recommendations using the individual comparison scorer."""

import asyncio
import re
from dataclasses import dataclass
from datetime import UTC, date, datetime
from hashlib import sha256
from typing import Literal, NamedTuple
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Select, case, func, literal, or_, select, union
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from careerradar.candidate_profile import ProfileData
from careerradar.config import MatchingWeights
from careerradar.domain import JobStatus
from careerradar.intelligence.matching import (
    CALIBRATED_POLICY,
    MAX_DESCRIPTION,
    RELATED_FAMILIES,
    ROLE_PATTERNS,
    SKILL_ALIASES,
    SKILLS,
    Evidence,
    MatchAssessment,
    Vacancy,
    assess_match,
    role_family,
)
from careerradar.intelligence.normalization import matching_text
from careerradar.models import (
    CandidatePreferences,
    CandidateProfile,
    CanonicalMembership,
    CareerSource,
    Company,
    IntelligenceDocument,
    Job,
    User,
)
from careerradar.workspace import Preferences

MATCH_INPUTS = 512
POSTINGS_PER_INPUT = 10
NEW_CANDIDATES = 64
MAX_RECOMMENDATIONS = 256
MIN_SCORE = 65
RecommendationSort = Literal["best", "newest"]


class StaleRecommendations(ValueError):
    """A continuation belongs to another recommendation snapshot."""


class CandidatePosting(NamedTuple):
    posting_id: UUID
    canonical_id: UUID
    title: str
    company: str
    locations: list[str]
    description_html: str
    discovered_at: datetime


class Recommendation(BaseModel):
    posting_id: UUID
    canonical_id: UUID
    title: str
    company: str
    locations: list[str]
    discovered_at: datetime
    score: int
    version: str
    strengths: list[Evidence]
    unknown_requirements: list[Evidence]


class RecommendationPage(BaseModel):
    items: list[Recommendation]
    next_cursor: str | None = None
    state: Literal["ready", "profile_needed", "no_matches"]


@dataclass(frozen=True, slots=True)
class RankedPosting:
    posting: CandidatePosting
    match: MatchAssessment

    def view(self) -> Recommendation:
        score = self.match.result.score
        assert score is not None
        evidence = self.match.result.evidence
        return Recommendation(
            posting_id=self.posting.posting_id,
            canonical_id=self.posting.canonical_id,
            title=self.posting.title,
            company=self.posting.company,
            locations=self.posting.locations,
            discovered_at=self.posting.discovered_at,
            score=score,
            version=self.match.result.version,
            strengths=[
                item
                for item in evidence
                if item.status == "match" and not item.kind.endswith("_preference")
            ],
            unknown_requirements=[
                item
                for item in evidence
                if item.scope == "required" and item.status in {"unknown", "uncertain"}
            ],
        )


PostingSelect = Select[tuple[UUID, UUID, str, str, list[str], str, datetime]]


def eligible_postings() -> PostingSelect:
    document = IntelligenceDocument
    return (
        select(
            Job.id,
            document.canonical_id,
            Job.title,
            Company.name,
            Job.locations,
            func.left(Job.description_html, MAX_DESCRIPTION + 1),
            document.discovered_at,
        )
        .select_from(document)
        .join(Job, Job.id == document.representative_job_id)
        .join(CareerSource, CareerSource.id == Job.source_id)
        .join(Company, Company.id == CareerSource.company_id)
        .join(
            CanonicalMembership,
            (CanonicalMembership.job_id == Job.id)
            & (CanonicalMembership.canonical_id == document.canonical_id)
            & CanonicalMembership.ended_at.is_(None),
        )
        .where(
            document.has_open_members,
            Job.status.in_((JobStatus.NEW, JobStatus.ACTIVE)),
            CareerSource.synthetic.is_(True),
        )
    )


async def retrieve_postings(session: AsyncSession, profile: ProfileData) -> list[CandidatePosting]:
    document = IntelligenceDocument
    # Only curated aliases and role patterns reach the retrieval query.
    families = {family for role in profile.roles if (family := role_family(role.title))}
    adjacent = {
        family for pair in RELATED_FAMILIES if pair & families for family in pair
    } - families
    skill_keys = {key for skill in profile.skills if (key := SKILLS.get(matching_text(skill)))}
    phrases = sorted(
        {
            words
            for key in skill_keys
            for alias in SKILL_ALIASES[key]
            if (words := " ".join(re.findall(r"\w+", matching_text(alias))))
        }
    )
    skill_query = func.websearch_to_tsquery(
        literal("simple", literal_execute=True), " OR ".join(f'"{phrase}"' for phrase in phrases)
    )
    skill_hit = document.simple_vector.bool_op("@@")(skill_query) if phrases else literal(False)

    def title_match(selected: set[str]) -> ColumnElement[bool]:
        pattern = "|".join(ROLE_PATTERNS[family] for family in sorted(selected))
        return (
            document.title_tokens.bool_op("~")(rf"\m(?:{pattern})\M") if pattern else literal(False)
        )

    direct = title_match(families)
    related = title_match(adjacent)
    category = document.categories.overlap(list(profile.labels.categories))
    # The lexical lane reserves room for different scoring inputs, even when
    # many independent vacancies happen to have identical vacancy text.
    lexical_signals = (
        case((direct, 2), (related, 1), else_=0),
        case((skill_hit, func.ts_rank(document.simple_vector, skill_query)), else_=0),
    )
    matching_input = Job.title, Job.locations, func.left(Job.description_html, MAX_DESCRIPTION + 1)
    keys = (
        select(document.canonical_id, Job.id, document.discovered_at)
        .select_from(document)
        .join(Job, Job.id == document.representative_job_id)
        .join(CareerSource, CareerSource.id == Job.source_id)
        .where(
            document.has_open_members,
            Job.status.in_((JobStatus.NEW, JobStatus.ACTIVE)),
            CareerSource.synthetic.is_(True),
        )
    )
    signals = or_(direct, related, category, skill_hit)
    variants = (
        keys.add_columns(
            func.dense_rank()
            .over(
                order_by=(
                    *(signal.desc() for signal in lexical_signals),
                    *matching_input,
                )
            )
            .label("variant"),
            func.row_number()
            .over(
                partition_by=(
                    *lexical_signals,
                    *matching_input,
                ),
                order_by=Job.id,
            )
            .label("variant_posting"),
        )
        .where(signals)
        .subquery()
    )
    lexical = select(variants.c.canonical_id).where(
        variants.c.variant <= MATCH_INPUTS, variants.c.variant_posting <= POSTINGS_PER_INPUT
    )
    newest = (
        keys.where(signals)
        .order_by(document.discovered_at.desc(), document.canonical_id.desc())
        .limit(NEW_CANDIDATES)
        .subquery()
    )
    picked = union(lexical, select(newest.c.canonical_id))
    rows = await session.execute(eligible_postings().where(document.canonical_id.in_(picked)))
    return [CandidatePosting(*row) for row in rows.tuples()]


def confirmed_profile(profile: ProfileData) -> bool:
    return bool(
        (profile.roles or profile.labels.categories)
        and (
            profile.skills
            or profile.leadership
            or any(role.start and role.end for role in profile.roles)
        )
    )


def rank_postings(
    postings: list[CandidatePosting],
    profile: ProfileData,
    preferences: Preferences,
    weights: MatchingWeights,
    today: date,
    sort: RecommendationSort,
) -> list[RankedPosting]:
    matches: list[RankedPosting] = []
    assessments: dict[tuple[str, tuple[str, ...], str], MatchAssessment] = {}
    for posting in postings:
        key = posting.title, tuple(posting.locations), posting.description_html
        match = assessments.get(key)
        if match is None:
            match = assess_match(
                profile,
                preferences,
                Vacancy(posting.title, posting.locations, posting.description_html),
                as_of=today,
                weights=weights,
                policy=CALIBRATED_POLICY,
            )
            assessments[key] = match
        result = match.result
        if result.state != "scored" or result.score is None or result.score < MIN_SCORE:
            continue
        strengths = {item.kind for item in result.evidence if item.status == "match"}
        if "role" in strengths and strengths & {"skill", "experience", "leadership"}:
            matches.append(RankedPosting(posting, match))
    matches.sort(
        key=lambda item: item.match.rank_key(str(item.posting.posting_id), CALIBRATED_POLICY)
    )
    if sort == "newest":
        matches.sort(key=lambda item: item.posting.discovered_at, reverse=True)
    return matches


def page_recommendations(
    owner: UUID,
    revision: UUID | None,
    preferences: Preferences,
    today: date,
    weights: MatchingWeights,
    sort: RecommendationSort,
    items: list[RankedPosting],
    limit: int,
    cursor: str | None,
    *,
    incomplete: bool,
) -> RecommendationPage:
    # This is a snapshot fingerprint, not authorization. Every page re-reads the owner.
    identity = sha256(
        f"{owner}:{revision}:{today}:{sort}:{weights.model_dump_json()}:{preferences.model_dump_json()}".encode()
    )
    for item in items:
        identity.update(item.posting.posting_id.bytes)
        identity.update(item.posting.canonical_id.bytes)
        identity.update(item.match.result.model_dump_json().encode())
    fingerprint = identity.hexdigest()[:32]
    offset = 0
    if cursor is not None:
        prefix, _, expected = cursor.partition(".")
        if expected != fingerprint or not prefix.isascii() or not prefix.isdecimal():
            raise StaleRecommendations
        offset = int(prefix)
        if not 0 < offset < len(items):
            raise StaleRecommendations
    following = offset + limit
    return RecommendationPage(
        items=[item.view() for item in items[offset:following]],
        next_cursor=f"{following}.{fingerprint}" if following < len(items) else None,
        state="profile_needed" if incomplete else "ready" if items else "no_matches",
    )


async def recommendations(
    session: AsyncSession,
    owner: UUID,
    weights: MatchingWeights,
    sort: RecommendationSort,
    limit: int,
    cursor: str | None,
) -> RecommendationPage:
    record = (
        (
            await session.execute(
                select(CandidateProfile.revision, CandidateProfile.data, CandidatePreferences)
                .select_from(User)
                .outerjoin(CandidateProfile, CandidateProfile.user_id == User.id)
                .outerjoin(CandidatePreferences, CandidatePreferences.user_id == User.id)
                .where(User.id == owner)
            )
        )
        .tuples()
        .one_or_none()
    )
    revision, data, stored = record if record else (None, None, None)
    profile = ProfileData.model_validate(data) if data else ProfileData()
    preferences = Preferences.model_validate(stored) if stored else Preferences()
    today = datetime.now(UTC).date()
    incomplete = not confirmed_profile(profile)
    items: list[RankedPosting] = []
    if not incomplete:
        postings = await retrieve_postings(session, profile)
        # The CPU scorer is bounded and does not occupy the request event loop.
        items = await asyncio.to_thread(
            rank_postings, postings, profile, preferences, weights, today, sort
        )
        items = items[:MAX_RECOMMENDATIONS]
    return page_recommendations(
        owner,
        revision,
        preferences,
        today,
        weights,
        sort,
        items,
        limit,
        cursor,
        incomplete=incomplete,
    )
