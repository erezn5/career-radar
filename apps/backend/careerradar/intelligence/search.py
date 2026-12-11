"""Read the current synthetic search projection and paginate a fixed query."""

import base64
from datetime import UTC, date, datetime, time
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, ValidationError, model_validator
from sqlalchemy import (
    Integer,
    String,
    and_,
    case,
    cast,
    func,
    literal,
    literal_column,
    or_,
    select,
    tuple_,
)
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased, load_only
from sqlalchemy.sql.elements import ColumnElement

from careerradar.domain import JobStatus, Provider
from careerradar.intelligence.normalization import Arrangement, Category, Seniority
from careerradar.intelligence.query_language import (
    SearchStage,
    normalized_query,
    plain_query,
    query_alternatives,
)
from careerradar.models import CanonicalMembership, CareerSource, Company, IntelligenceState, Job
from careerradar.models import IntelligenceDocument as Document

RANKING_VERSION = "2"


class CursorError(ValueError):
    pass


class SearchFilters(BaseModel):
    q: str | None = Field(default=None, max_length=240, pattern=r"^[^\x00]*$")
    locality_id: int | None = Field(default=None, ge=1, le=9999)
    company: str | None = Field(default=None, max_length=100, pattern=r"^[a-z0-9-]+$")
    provider: Provider | None = None
    status: JobStatus | None = None
    discovered_from: date | None = None
    discovered_through: date | None = None
    sort: Literal["relevance", "newest"] = "relevance"
    arrangement: Arrangement | None = None
    seniority: Seniority | None = None
    category: Category | None = None
    location_country: Literal["IL"] | None = None
    eligible_remote_country: Literal["IL"] | None = None
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=512, pattern=r"^[A-Za-z0-9_-]+$")

    @model_validator(mode="after")
    def validate_discovery_range(self) -> "SearchFilters":
        if (
            self.discovered_from
            and self.discovered_through
            and self.discovered_from > self.discovered_through
        ):
            raise ValueError("Invalid discovery date range")
        return self


class SearchResult(BaseModel):
    canonical_id: UUID
    posting_id: UUID
    company_slug: str
    provider: Provider
    status: JobStatus
    first_seen_at: datetime
    source_published_at: datetime | None
    canonical_discovered_at: datetime
    title: str
    posting_url: str
    locations: list[str]
    locality_ids: list[int]
    country: str | None
    eligible_remote_country: str | None
    arrangement: Arrangement | None
    seniority: Seniority | None
    management_track: bool | None
    categories: list[Category]


class SearchPage(BaseModel):
    items: list[SearchResult]
    next_cursor: str | None


class Cursor(BaseModel):
    generation: UUID
    fingerprint: str
    exact: int = Field(ge=0, le=1)
    phrase: int = Field(ge=0, le=1)
    rank: int = Field(ge=0, le=100_000)
    date: AwareDatetime
    canonical_id: UUID


def fingerprint(filters: SearchFilters, stage: SearchStage) -> str:
    query = filters.model_dump_json(exclude={"cursor", "limit"})
    return sha256(f"{RANKING_VERSION}:{stage.value}:{query}".encode()).hexdigest()


def decode_cursor(value: str, generation: UUID, expected: str) -> Cursor:
    try:
        data = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        cursor = Cursor.model_validate_json(data)
    except (ValueError, ValidationError):
        raise CursorError("Invalid search cursor") from None
    if cursor.generation != generation or cursor.fingerprint != expected:
        raise CursorError("Search cursor has expired or belongs to a different query")
    return cursor


def text_match(
    query_text: str, stage: SearchStage, relevance: bool
) -> tuple[ColumnElement[bool], ColumnElement[int], ColumnElement[int], ColumnElement[int]]:
    simple = literal_column("'simple'::regconfig", type_=String)
    english = literal_column("'english'::regconfig", type_=String)
    alternatives = query_alternatives(query_text, stage)
    matches: list[ColumnElement[bool]] = []
    scores: list[ColumnElement[float]] = []
    phrases: list[ColumnElement[bool]] = []
    for index, term in enumerate((query_text, *alternatives)):
        primary = func.websearch_to_tsquery(simple, term)
        stemmed = func.websearch_to_tsquery(english, term)
        simple_match = and_(
            func.querytree(primary).not_in(("", "T")), Document.simple_vector.bool_op("@@")(primary)
        )
        english_match = and_(
            func.querytree(stemmed).not_in(("", "T")),
            Document.english_vector.bool_op("@@")(stemmed),
        )
        matches.extend((simple_match, english_match))
        if relevance:
            weight = 1.0 if index == 0 else 0.78
            scores.extend(
                (
                    weight
                    * case(
                        (simple_match, func.ts_rank_cd(Document.simple_vector, primary, 32)),
                        else_=0,
                    ),
                    weight
                    * case(
                        (english_match, func.ts_rank_cd(Document.english_vector, stemmed, 32)),
                        else_=0,
                    ),
                )
            )
            if index == 0 or stage >= SearchStage.RANKED:
                phrases.append(
                    func.to_tsvector(simple, Document.title_tokens).bool_op("@@")(
                        func.phraseto_tsquery(simple, term)
                    )
                )
    if (
        stage >= SearchStage.TRIGRAM
        and plain_query(query_text)
        and 4 <= len(query_text) <= 48
        and len(query_text.split()) <= 3
    ):
        similarity = func.public.word_similarity(query_text, Document.title_tokens)
        fuzzy = and_(
            Document.title_tokens.bool_op("OPERATOR(public.%>)")(query_text),
            similarity >= 0.68,
        )
        matches.append(fuzzy)
        if relevance:
            scores.append(case((fuzzy, 0.10 * similarity), else_=0))
    if not relevance:
        return or_(*matches), literal(0), literal(0), literal(0)
    exact = case((Document.title_tokens == query_text, 1), else_=0)
    phrase = case((or_(*phrases), 1), else_=0)
    rank = cast(100_000 * func.greatest(*scores), Integer)
    return or_(*matches), exact, phrase, rank


async def search_jobs(
    session: AsyncSession, filters: SearchFilters, *, stage: SearchStage = SearchStage.RANKED
) -> SearchPage:
    generation = await session.scalar(
        select(IntelligenceState.generation)
        .where(IntelligenceState.id == 1)
        .with_for_update(read=True)
    )
    if generation is None:
        if filters.cursor is not None:
            raise CursorError("Search cursor has expired")
        return SearchPage(items=[], next_cursor=None)
    expected = fingerprint(filters, stage)
    cursor = decode_cursor(filters.cursor, generation, expected) if filters.cursor else None

    query_text = normalized_query(filters.q or "", stage)
    lexical = bool(query_text)
    relevance = lexical and filters.sort == "relevance"
    exact: ColumnElement[int] = literal(0)
    phrase: ColumnElement[int] = literal(0)
    rank: ColumnElement[int] = literal(0)
    if lexical:
        match, exact, phrase, rank = text_match(query_text, stage, relevance)

    posting_id: ColumnElement[UUID] = Document.representative_job_id.expression
    if filters.provider is not None or filters.status is not None:
        member_job = aliased(Job)
        member_source = aliased(CareerSource)
        member = (
            select(member_job.id)
            .select_from(member_job)
            .correlate(Document)
            .join(CanonicalMembership, CanonicalMembership.job_id == member_job.id)
            .join(member_source, member_source.id == member_job.source_id)
            .where(
                CanonicalMembership.canonical_id == Document.canonical_id,
                CanonicalMembership.ended_at.is_(None),
                member_source.synthetic.is_(True),
            )
        )
        if filters.provider is not None:
            member = member.where(member_source.provider == filters.provider)
        if filters.status is None:
            member = member.where(member_job.status.in_((JobStatus.NEW, JobStatus.ACTIVE)))
        else:
            member = member.where(member_job.status == filters.status)
        posting_id = (
            member.order_by(member_job.last_verified_at.desc(), member_job.id.desc())
            .limit(1)
            .scalar_subquery()
        )

    ordering_date = Document.sort_date if relevance else Document.discovered_at
    query = (
        select(
            Document,
            Job.id,
            Job.title,
            Job.posting_url,
            Job.status,
            Job.first_seen_at,
            Job.source_published_at,
            CareerSource.provider,
            Company.slug,
            exact,
            phrase,
            rank,
            ordering_date,
        )
        .select_from(Document)
        .join(Job, Job.id == posting_id)
        .join(CareerSource, CareerSource.id == Job.source_id)
        .join(Company, Company.id == CareerSource.company_id)
        .options(
            load_only(
                Document.canonical_id,
                Document.locations,
                Document.locality_ids,
                Document.country,
                Document.eligible_remote_country,
                Document.arrangement,
                Document.seniority,
                Document.management_track,
                Document.categories,
                Document.discovered_at,
            )
        )
    )
    if filters.status is None or filters.status in {JobStatus.NEW, JobStatus.ACTIVE}:
        query = query.where(Document.has_open_members.is_(True))
    if lexical:
        query = query.where(match)
    if filters.company is not None:
        query = query.where(Company.slug == filters.company)
    if filters.discovered_from is not None:
        query = query.where(
            Document.discovered_at >= datetime.combine(filters.discovered_from, time.min, UTC)
        )
    if filters.discovered_through is not None:
        query = query.where(
            Document.discovered_at <= datetime.combine(filters.discovered_through, time.max, UTC)
        )
    if filters.locality_id is not None:
        query = query.where(Document.locality_ids.contains([filters.locality_id]))
    if filters.arrangement is not None:
        query = query.where(Document.arrangement == filters.arrangement)
    if filters.seniority is not None:
        query = query.where(Document.seniority == filters.seniority)
    if filters.category is not None:
        query = query.where(Document.categories.contains([filters.category]))
    if filters.location_country is not None:
        query = query.where(Document.country == filters.location_country)
    if filters.eligible_remote_country is not None:
        query = query.where(Document.eligible_remote_country == filters.eligible_remote_country)

    base_order = (ordering_date, Document.canonical_id)
    order = (exact, phrase, rank, *base_order) if relevance else base_order
    if cursor is not None:
        boundary = (literal(cursor.date), literal(cursor.canonical_id))
        if relevance:
            search_boundary = (
                literal(cursor.exact),
                literal(cursor.phrase),
                literal(cursor.rank),
                *boundary,
            )
            query = query.where(tuple_(*order) < tuple_(*search_boundary))
        else:
            query = query.where(tuple_(*order) < tuple_(*boundary))
    rows = (
        (
            await session.execute(
                query.order_by(*(field.desc() for field in order)).limit(filters.limit + 1)
            )
        )
        .tuples()
        .all()
    )
    page = rows[: filters.limit]
    next_cursor = None
    if len(rows) > filters.limit:
        item, *_, exact_value, phrase_value, rank_value, date_value = page[-1]
        data = Cursor(
            generation=generation,
            fingerprint=expected,
            exact=exact_value,
            phrase=phrase_value,
            rank=rank_value,
            date=date_value,
            canonical_id=item.canonical_id,
        )
        next_cursor = base64.urlsafe_b64encode(data.model_dump_json().encode()).decode().rstrip("=")
    return SearchPage(
        items=[
            SearchResult(
                canonical_id=item.canonical_id,
                posting_id=job_id,
                company_slug=slug,
                provider=provider,
                status=state,
                first_seen_at=first_seen,
                source_published_at=published,
                canonical_discovered_at=item.discovered_at,
                title=title,
                posting_url=url,
                locations=item.locations,
                locality_ids=item.locality_ids,
                country=item.country,
                eligible_remote_country=item.eligible_remote_country,
                arrangement=Arrangement(item.arrangement) if item.arrangement else None,
                seniority=Seniority(item.seniority) if item.seniority else None,
                management_track=item.management_track,
                categories=[Category(code) for code in item.categories],
            )
            for item, job_id, title, url, state, first_seen, published, provider, slug, *_ in page
        ],
        next_cursor=next_cursor,
    )
