"""Read the current synthetic search projection and paginate a fixed query."""

import base64
from hashlib import sha256
from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, ValidationError
from sqlalchemy import Integer, String, case, cast, func, literal, literal_column, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql.elements import ColumnElement

from careerradar.intelligence.normalization import Arrangement, Category, Seniority, matching_text
from careerradar.models import IntelligenceDocument as Document
from careerradar.models import IntelligenceState

RANKING_VERSION = "1"


class CursorError(ValueError):
    pass


class SearchFilters(BaseModel):
    q: str | None = Field(default=None, max_length=240, pattern=r"^[^\x00]*$")
    locality_id: int | None = Field(default=None, ge=1, le=9999)
    arrangement: Arrangement | None = None
    seniority: Seniority | None = None
    category: Category | None = None
    location_country: Literal["IL"] | None = None
    eligible_remote_country: Literal["IL"] | None = None
    limit: int = Field(default=20, ge=1, le=100)
    cursor: str | None = Field(default=None, max_length=512, pattern=r"^[A-Za-z0-9_-]+$")


class SearchResult(BaseModel):
    canonical_id: UUID
    posting_id: UUID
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
    rank: int = Field(ge=0)
    date: AwareDatetime
    canonical_id: UUID


def fingerprint(filters: SearchFilters) -> str:
    query = filters.model_dump_json(exclude={"cursor", "limit"})
    return sha256(f"{RANKING_VERSION}:{query}".encode()).hexdigest()


def decode_cursor(value: str, generation: UUID, expected: str) -> Cursor:
    try:
        data = base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))
        cursor = Cursor.model_validate_json(data)
    except (ValueError, ValidationError):
        raise CursorError("Invalid search cursor") from None
    if cursor.generation != generation or cursor.fingerprint != expected:
        raise CursorError("Search cursor has expired or belongs to a different query")
    return cursor


async def search_jobs(session: AsyncSession, filters: SearchFilters) -> SearchPage:
    generation = await session.scalar(
        select(IntelligenceState.generation)
        .where(IntelligenceState.id == 1)
        .with_for_update(read=True)
    )
    if generation is None:
        if filters.cursor is not None:
            raise CursorError("Search cursor has expired")
        return SearchPage(items=[], next_cursor=None)
    expected = fingerprint(filters)
    cursor = decode_cursor(filters.cursor, generation, expected) if filters.cursor else None

    query_text = matching_text(filters.q or "")
    exact: ColumnElement[int] = literal(0)
    phrase: ColumnElement[int] = literal(0)
    rank: ColumnElement[int] = literal(0)
    if query_text:
        simple = literal_column("'simple'::regconfig", type_=String)
        english = literal_column("'english'::regconfig", type_=String)
        primary = func.websearch_to_tsquery(simple, query_text)
        stemmed = func.websearch_to_tsquery(english, query_text)
        exact = case((Document.title_tokens == query_text, 1), else_=0)
        phrase = case(
            (
                func.to_tsvector(simple, Document.title_tokens).bool_op("@@")(
                    func.phraseto_tsquery(simple, query_text)
                ),
                1,
            ),
            else_=0,
        )
        rank = cast(
            100_000
            * func.greatest(
                func.ts_rank_cd(Document.simple_vector, primary, 32),
                func.ts_rank_cd(Document.english_vector, stemmed, 32),
            ),
            Integer,
        )
    query = select(Document, exact, phrase, rank)
    if query_text:
        query = query.where(
            func.querytree(primary).not_in(("", "T")),
            Document.simple_vector.bool_op("@@")(primary)
            | (func.numnode(stemmed) > 0) & Document.english_vector.bool_op("@@")(stemmed),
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

    order = (exact, phrase, rank, Document.sort_date, Document.canonical_id)
    if cursor is not None:
        query = query.where(
            tuple_(*order)
            < tuple_(
                literal(cursor.exact),
                literal(cursor.phrase),
                literal(cursor.rank),
                literal(cursor.date),
                literal(cursor.canonical_id),
            )
        )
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
        item, exact_value, phrase_value, rank_value = page[-1]
        data = Cursor(
            generation=generation,
            fingerprint=expected,
            exact=exact_value,
            phrase=phrase_value,
            rank=rank_value,
            date=item.sort_date,
            canonical_id=item.canonical_id,
        )
        next_cursor = base64.urlsafe_b64encode(data.model_dump_json().encode()).decode().rstrip("=")
    return SearchPage(
        items=[
            SearchResult(
                canonical_id=item.canonical_id,
                posting_id=item.representative_job_id,
                title=item.title,
                posting_url=item.posting_url,
                locations=item.locations,
                locality_ids=item.locality_ids,
                country=item.country,
                eligible_remote_country=item.eligible_remote_country,
                arrangement=Arrangement(item.arrangement) if item.arrangement else None,
                seniority=Seniority(item.seniority) if item.seniority else None,
                management_track=item.management_track,
                categories=[Category(code) for code in item.categories],
            )
            for item, *_ in page
        ],
        next_cursor=next_cursor,
    )
