"""Rebuild canonical memberships and the search projection from offline fixtures."""

from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from itertools import batched
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.domain import JobStatus
from careerradar.intelligence.normalization import LOCALITIES, classify, plain_text
from careerradar.intelligence.query_language import normalized_search_text
from careerradar.models import (
    CanonicalJob,
    CanonicalMembership,
    CareerSource,
    FixtureIdentity,
    IntelligenceDocument,
    IntelligenceState,
    Job,
)

PROJECTION_LOCK = 6174126937100201
DEDUPE_RULE_VERSION = "3"
TRACKING_PARAMETERS = frozenset(
    {"utm_campaign", "utm_content", "utm_medium", "utm_source", "utm_term"}
)


@dataclass(frozen=True, slots=True)
class Candidate:
    job: Job
    company_id: UUID
    identity: FixtureIdentity

    @property
    def requisition(self) -> tuple[str, str] | None:
        if self.identity.namespace and self.identity.requisition:
            return self.identity.namespace, self.identity.requisition
        return None

    def posting_target(self) -> str | None:
        target = urlsplit(self.job.posting_url)
        parts = target.path.strip("/").split("/")
        if target.scheme != "https" or not target.hostname or len(parts) < 2:
            return None
        if parts[-1].casefold() in {"apply", "careers", "job", "jobs", "openings", "search"}:
            return None
        # A synthetic employer can expose the same slug under its job and apply routes.
        path = target.path
        if (
            target.hostname.endswith(".example")
            and len(parts) == 2
            and parts[0] in {"jobs", "apply"}
            and not path.endswith("/")
        ):
            path = f"/jobs/{parts[1]}"
        params: dict[str, list[str]] = defaultdict(list)
        for key, value in parse_qsl(target.query, keep_blank_values=True):
            if key not in TRACKING_PARAMETERS:
                params[key].append(value)
        return urlunsplit(
            (
                target.scheme,
                target.netloc,
                path,
                urlencode(sorted(params.items()), doseq=True),
                target.fragment,
            )
        )


def corroborated_groups(
    candidates: list[Candidate],
) -> list[tuple[str, str, list[Candidate]]]:
    targets: dict[tuple[UUID, str], list[Candidate]] = defaultdict(list)
    groups = []
    for candidate in candidates:
        target = candidate.posting_target()
        if target is None:
            groups.append(("source_posting", str(candidate.job.id), [candidate]))
        else:
            targets[candidate.company_id, target].append(candidate)

    for (_, target), members in targets.items():
        by_requisition: dict[tuple[str, str], list[Candidate]] = defaultdict(list)
        namespaces: dict[str, set[str]] = defaultdict(set)
        for member in members:
            if member.requisition is not None:
                namespace, requisition = member.requisition
                by_requisition[namespace, requisition].append(member)
                namespaces[namespace].add(requisition)

        # Shared targets cannot resolve competing records from the same board or namespace.
        if len({member.job.source_id for member in members}) != len(members) or any(
            len(values) > 1 for values in namespaces.values()
        ):
            groups.extend(("source_posting", str(member.job.id), [member]) for member in members)
            continue

        assigned: set[UUID] = set()
        verified = [member for member in members if member.identity.verified_apply_url]
        if len(verified) > 1:
            groups.append(("verified_application_url", target, verified))
            assigned.update(member.job.id for member in verified)
        for (namespace, requisition), postings in by_requisition.items():
            remaining = [member for member in postings if member.job.id not in assigned]
            if len(remaining) > 1:
                groups.append(
                    ("requisition_and_target", f"{namespace}:{requisition} {target}", remaining)
                )
                assigned.update(member.job.id for member in remaining)
        groups.extend(
            ("source_posting", str(member.job.id), [member])
            for member in members
            if member.job.id not in assigned
        )
    return groups


async def lock_projection(session: AsyncSession) -> None:
    await session.execute(select(func.pg_advisory_xact_lock(PROJECTION_LOCK)))


def canonical_id(job_id: UUID) -> UUID:
    return uuid5(NAMESPACE_URL, f"careerradar/canonical/{job_id}")


def build_document(root_id: UUID, members: list[Candidate], now: datetime) -> IntelligenceDocument:
    available = [
        candidate.job
        for candidate in members
        if candidate.job.status in {JobStatus.NEW, JobStatus.ACTIVE}
    ]
    eligible = available or [candidate.job for candidate in members]
    job = max(eligible, key=lambda item: (item.last_verified_at, item.id))
    description = plain_text(job.description_html)
    signals = classify(job.title, job.locations, description)
    alternate_titles = sorted(
        {normalized_search_text(item.title) for item in eligible if item.id != job.id}
    )
    locations = sorted({location for item in eligible for location in item.locations})
    location_signals = (
        classify(job.title, locations, description)
        if set(locations) != set(job.locations)
        else signals
    )
    facets = " ".join(
        (
            *locations,
            *(name for code in location_signals.locality_ids for name in LOCALITIES[code]),
            *signals.categories,
        )
    )
    published = job.source_published_at
    recent = min(job.first_seen_at, now)
    if published is not None and published <= now + timedelta(minutes=5):
        recent = min(published, now)
    return IntelligenceDocument(
        canonical_id=root_id,
        representative_job_id=job.id,
        title=job.title,
        title_tokens=normalized_search_text(job.title),
        aliases=" ".join((normalized_search_text(signals.aliases), *alternate_titles)),
        facets=normalized_search_text(facets),
        body=normalized_search_text(description),
        locations=locations,
        locality_ids=list(location_signals.locality_ids),
        country=location_signals.country,
        eligible_remote_country=signals.eligible_remote_country,
        arrangement=signals.arrangement,
        seniority=signals.seniority,
        management_track=signals.management_track,
        categories=list(signals.categories),
        language=signals.language,
        posting_url=job.posting_url,
        sort_date=recent,
        discovered_at=min(candidate.job.first_seen_at for candidate in members),
        has_open_members=bool(available),
        evidence={**signals.evidence, "localities": location_signals.evidence["localities"]},
    )


async def rebuild_company_batch(
    session: AsyncSession, company_ids: tuple[UUID, ...], now: datetime
) -> dict[str, int]:
    postings = (
        await session.execute(
            select(Job, CareerSource.company_id, FixtureIdentity)
            .join(CareerSource, CareerSource.id == Job.source_id)
            .join(FixtureIdentity, FixtureIdentity.job_id == Job.id)
            .where(CareerSource.synthetic.is_(True), CareerSource.company_id.in_(company_ids))
        )
    ).tuples()
    groups = corroborated_groups(
        [Candidate(job, company_id, identity) for job, company_id, identity in postings]
    )

    canonical_query = select(CanonicalJob).where(CanonicalJob.company_id.in_(company_ids))
    canonicals = {row.anchor_job_id: row for row in await session.scalars(canonical_query)}
    existing = {row.id for row in canonicals.values() if row.merged_into_id is None}
    current = {
        row.job_id: row
        for row in await session.scalars(
            select(CanonicalMembership)
            .join(CanonicalJob, CanonicalJob.id == CanonicalMembership.canonical_id)
            .where(CanonicalMembership.ended_at.is_(None), CanonicalJob.company_id.in_(company_ids))
        )
    }
    for _, _, members in groups:
        for candidate in members:
            job_id = candidate.job.id
            if job_id not in canonicals:
                row = CanonicalJob(
                    id=canonical_id(job_id), anchor_job_id=job_id, company_id=candidate.company_id
                )
                session.add(row)
                canonicals[job_id] = row
    await session.flush()

    documents = []
    additions = []
    for method, evidence, members in groups:
        anchor = min(
            members,
            key=lambda item: (
                canonicals[item.job.id].id not in existing,
                item.job.first_seen_at,
                item.job.id,
            ),
        )
        root = canonicals[anchor.job.id]
        for candidate in members:
            seed = canonicals[candidate.job.id]
            seed.merged_into_id = root.id if seed.id != root.id else None
            prior = current.pop(candidate.job.id, None)
            if prior is not None:
                if (
                    prior.canonical_id,
                    prior.method,
                    prior.evidence_reference,
                    prior.rule_version,
                ) == (
                    root.id,
                    method,
                    evidence,
                    DEDUPE_RULE_VERSION,
                ):
                    continue
                prior.ended_at = now
            additions.append(
                CanonicalMembership(
                    job_id=candidate.job.id,
                    canonical_id=root.id,
                    started_at=now,
                    method=method,
                    evidence_reference=evidence,
                    rule_version=DEDUPE_RULE_VERSION,
                )
            )
        documents.append(build_document(root.id, members, now))
    for prior in current.values():
        prior.ended_at = now
    await session.flush()
    session.add_all(additions)

    await session.execute(
        delete(IntelligenceDocument).where(
            IntelligenceDocument.canonical_id.in_(
                canonical_query.with_only_columns(CanonicalJob.id)
            )
        )
    )
    session.add_all(documents)
    await session.flush()
    count = sum(len(members) for _, _, members in groups)
    return {
        "source_postings": count,
        "canonical_jobs": len(groups),
        "merged_postings": count - len(groups),
        "searchable_jobs": sum(doc.has_open_members for doc in documents),
        "membership_changes": len(additions) + len(current),
    }


async def rebuild_intelligence(
    session: AsyncSession, company_ids: Collection[UUID] | None = None
) -> dict[str, int]:
    await lock_projection(session)
    # Own the same transaction as the caller's source update. Batch the rebuild
    # so large fixture catalogs do not accumulate every ORM object at once.
    if company_ids is None:
        company_ids = set(
            await session.scalars(
                select(CareerSource.company_id).where(CareerSource.synthetic.is_(True)).distinct()
            )
        )
        company_ids.update(await session.scalars(select(CanonicalJob.company_id).distinct()))
    totals = dict.fromkeys(
        (
            "source_postings",
            "canonical_jobs",
            "merged_postings",
            "searchable_jobs",
            "membership_changes",
        ),
        0,
    )
    now = datetime.now(UTC)
    for companies in batched(sorted(set(company_ids)), 12, strict=False):
        result = await rebuild_company_batch(session, companies, now)
        for field, value in result.items():
            totals[field] += value
    state = await session.get(IntelligenceState, 1)
    if state is None:
        session.add(IntelligenceState(id=1, generation=uuid4()))
    else:
        state.generation = uuid4()
    return totals
