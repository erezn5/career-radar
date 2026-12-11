"""Read-only candidate experience data for the opt-in synthetic preview."""

from datetime import UTC, date, datetime, timedelta
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import Date, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.intelligence.normalization import Category, plain_text
from careerradar.intelligence.search import SearchFilters, SearchResult, search_jobs
from careerradar.models import CanonicalMembership, CareerSource, Company, IntelligenceDocument, Job


class CandidateCompany(BaseModel):
    slug: str
    name: str


class DiscoveryDay(BaseModel):
    date: date
    count: int


class CandidateOverview(BaseModel):
    companies: list[CandidateCompany]
    open_jobs: int
    categories: dict[Category, int]
    discovery_activity: list[DiscoveryDay]
    recent: list[SearchResult]


class CandidatePosting(BaseModel):
    posting_id: UUID
    canonical_id: UUID
    title: str
    company_name: str
    locations: list[str]
    posting_url: str
    discovered_at: datetime
    source_published_at: datetime | None
    description: str


async def candidate_posting(session: AsyncSession, posting_id: UUID) -> CandidatePosting | None:
    query = (
        select(
            Job.id.label("posting_id"),
            CanonicalMembership.canonical_id,
            Job.title,
            Company.name.label("company_name"),
            Job.locations,
            Job.posting_url,
            IntelligenceDocument.discovered_at,
            Job.source_published_at,
            Job.description_html,
        )
        .join(CareerSource, CareerSource.id == Job.source_id)
        .join(Company, Company.id == CareerSource.company_id)
        .join(CanonicalMembership, CanonicalMembership.job_id == Job.id)
        .join(
            IntelligenceDocument,
            IntelligenceDocument.canonical_id == CanonicalMembership.canonical_id,
        )
        .where(Job.id == posting_id, CareerSource.synthetic, CanonicalMembership.ended_at.is_(None))
    )
    row = (await session.execute(query)).mappings().one_or_none()
    if row is None:
        return None
    return CandidatePosting.model_validate({**row, "description": plain_text(row.description_html)})


async def candidate_companies(session: AsyncSession) -> list[CandidateCompany]:
    companies = (
        (
            await session.execute(
                select(Company.slug, Company.name)
                .where(
                    select(CareerSource.id)
                    .where(CareerSource.company_id == Company.id, CareerSource.synthetic)
                    .exists()
                )
                .order_by(Company.name, Company.slug)
            )
        )
        .mappings()
        .all()
    )
    return [CandidateCompany.model_validate(row) for row in companies]


async def candidate_overview(session: AsyncSession) -> CandidateOverview:
    document = IntelligenceDocument
    # The search read lock keeps generation and overview data on the same projection.
    recent = await search_jobs(session, SearchFilters(sort="newest", limit=5))
    open_count = await session.scalar(
        select(func.count()).select_from(document).where(document.has_open_members)
    )
    open_categories = (
        select(func.unnest(document.categories).label("category"))
        .where(document.has_open_members)
        .subquery()
    )
    categories = (
        await session.execute(
            select(open_categories.c.category, func.count()).group_by(open_categories.c.category)
        )
    ).all()
    today = datetime.now(UTC).date()
    week = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    day = cast(func.timezone("UTC", document.discovered_at), Date)
    activity = dict(
        (await session.execute(select(day, func.count()).where(day.in_(week)).group_by(day)))
        .tuples()
        .all()
    )
    return CandidateOverview(
        companies=await candidate_companies(session),
        open_jobs=open_count or 0,
        categories={Category(category): count for category, count in categories},
        discovery_activity=[
            DiscoveryDay(date=value, count=activity.get(value, 0)) for value in week
        ],
        recent=recent.items,
    )
