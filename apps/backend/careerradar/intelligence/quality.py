"""Report fixture projection coverage and integrity without exposing source content."""

from collections import Counter, defaultdict

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.models import (
    CanonicalJob,
    CanonicalMembership,
    CareerSource,
    IntelligenceDocument,
    Job,
)


async def quality_report(session: AsyncSession) -> dict[str, object]:
    memberships = (
        (
            await session.execute(
                select(
                    CareerSource.provider,
                    CareerSource.company_id,
                    CanonicalJob.company_id,
                    CanonicalMembership.method,
                )
                .join(Job, Job.id == CanonicalMembership.job_id)
                .join(CareerSource, CareerSource.id == Job.source_id)
                .join(CanonicalJob, CanonicalJob.id == CanonicalMembership.canonical_id)
                .where(CanonicalMembership.ended_at.is_(None))
            )
        )
        .tuples()
        .all()
    )
    documents = (
        (
            await session.execute(
                select(
                    CareerSource.provider,
                    IntelligenceDocument.language,
                    IntelligenceDocument.locality_ids,
                    IntelligenceDocument.seniority,
                    IntelligenceDocument.categories,
                    IntelligenceDocument.title_tokens,
                )
                .join(Job, Job.id == IntelligenceDocument.representative_job_id)
                .join(CareerSource, CareerSource.id == Job.source_id)
                .where(IntelligenceDocument.has_open_members.is_(True))
            )
        )
        .tuples()
        .all()
    )
    canonical_count = await session.scalar(
        select(func.count(func.distinct(CanonicalMembership.canonical_id))).where(
            CanonicalMembership.ended_at.is_(None)
        )
    )
    coverage: dict[str, Counter[str]] = defaultdict(Counter)
    for provider, language, locations, seniority, categories, title in documents:
        bucket = coverage[f"{provider}/{language}"]
        bucket["searchable"] += 1
        bucket["title"] += bool(title)
        bucket["locality"] += bool(locations)
        bucket["seniority"] += seniority is not None
        bucket["category"] += bool(categories)
    return {
        "source_postings": len(memberships),
        "canonical_jobs": canonical_count or 0,
        "merged_postings": len(memberships) - (canonical_count or 0),
        "cross_company_memberships": sum(
            company != canonical for _, company, canonical, _ in memberships
        ),
        "by_provider": dict(Counter(provider for provider, *_ in memberships)),
        "membership_methods": dict(Counter(method for *_, method in memberships)),
        "coverage": {key: dict(counts) for key, counts in coverage.items()},
    }
