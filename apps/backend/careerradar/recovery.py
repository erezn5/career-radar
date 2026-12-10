import hashlib
import json
from collections.abc import Iterable
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.domain import Completeness, RunStatus
from careerradar.models import CareerSource, CollectionRun, RecoveryApproval

APPROVAL_LIFETIME = timedelta(hours=24)


def snapshot_digest(external_ids: Iterable[str]) -> str:
    payload = json.dumps(sorted(external_ids), separators=(",", ":")).encode()
    return hashlib.sha256(payload).hexdigest()


async def approve_recovery(
    session: AsyncSession,
    run_id: UUID,
    operator: str,
    review_reference: str,
    now: datetime,
) -> RecoveryApproval:
    operator, review_reference = operator.strip(), review_reference.strip()
    if (
        not operator
        or len(operator) > 100
        or not operator.isprintable()
        or not review_reference
        or len(review_reference) > 250
        or not review_reference.isprintable()
    ):
        raise ValueError("Provide an operator and a non-secret review reference")
    run = await session.get(CollectionRun, run_id)
    if run is None:
        raise ValueError("Collection run not found")
    source = (
        await session.scalars(
            select(CareerSource).where(CareerSource.id == run.source_id).with_for_update()
        )
    ).one()
    if (
        not source.enabled
        or run.status is not RunStatus.ANOMALOUS
        or run.completeness is not Completeness.COMPLETE
        or run.applied_revision != source.revision
        or run.snapshot_digest is None
    ):
        raise ValueError(
            "Approval requires the latest complete anomalous run for an enabled source"
        )
    if await session.get(RecoveryApproval, run_id) is not None:
        raise ValueError("This collection run already has a recovery decision")
    approval = RecoveryApproval(
        reviewed_run_id=run_id,
        operator=operator,
        review_reference=review_reference,
        approved_at=now,
        expires_at=now + APPROVAL_LIFETIME,
    )
    session.add(approval)
    return approval


async def match_recovery(
    session: AsyncSession, source: CareerSource, run: CollectionRun, now: datetime
) -> RecoveryApproval | None:
    match = (
        (
            await session.execute(
                select(RecoveryApproval, CollectionRun.snapshot_digest)
                .join(CollectionRun, CollectionRun.id == RecoveryApproval.reviewed_run_id)
                .where(
                    CollectionRun.source_id == source.id,
                    CollectionRun.applied_revision == source.revision,
                    RecoveryApproval.applied_run_id.is_(None),
                )
            )
        )
        .tuples()
        .one_or_none()
    )
    if match is None:
        return None
    approval, digest = match
    if (
        digest != run.snapshot_digest
        or run.started_at < approval.approved_at
        or now >= approval.expires_at
    ):
        run.diagnostics = [*run.diagnostics, "recovery_approval_did_not_match"]
        return None
    return approval
