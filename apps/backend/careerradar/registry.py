import re

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.domain import Provider, Region
from careerradar.models import CareerSource, Company
from careerradar.providers.common import checked_board_key
from careerradar.providers.registry import ADAPTERS

SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


async def register_company(session: AsyncSession, slug: str, name: str) -> Company:
    name = " ".join(name.split())
    if not SLUG.fullmatch(slug) or len(slug) > 100 or not name or len(name) > 250:
        raise ValueError("Provide a valid company slug and name")
    await session.execute(
        insert(Company).values(slug=slug, name=name).on_conflict_do_nothing(index_elements=["slug"])
    )
    company = (await session.scalars(select(Company).where(Company.slug == slug))).one()
    if company.name != name:
        raise ValueError("The company slug is already registered with a different name")
    return company


async def register_source(
    session: AsyncSession,
    company_slug: str,
    provider: Provider,
    board_key: str,
    region: Region,
    permission_reference: str,
    *,
    enabled: bool = False,
) -> CareerSource:
    key = checked_board_key(board_key)
    permission_reference = permission_reference.strip()
    if not permission_reference or len(permission_reference) > 500:
        raise ValueError("Provide a nonempty source permission reference of at most 500 characters")
    adapter = ADAPTERS.get(provider)
    if adapter is None or region not in adapter.regions:
        raise ValueError("Unsupported provider or region")
    company = await session.scalar(select(Company).where(Company.slug == company_slug))
    if company is None:
        raise ValueError("Company must be registered first")

    await session.execute(
        insert(CareerSource)
        .values(
            provider=provider,
            board_key=key,
            region=region,
            company_id=company.id,
            permission_reference=permission_reference,
            enabled=enabled,
        )
        .on_conflict_do_nothing(constraint="uq_career_source_board")
    )
    source = (
        await session.scalars(
            select(CareerSource).where(
                CareerSource.provider == provider,
                CareerSource.region == region,
                CareerSource.board_key == key,
            )
        )
    ).one()
    if source.company_id != company.id or source.permission_reference != permission_reference:
        raise ValueError("The board is already registered with different source details")
    return source
