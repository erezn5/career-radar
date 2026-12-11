"""Measure sequential retrieval changes and audit the frozen Phase 2.1 corpus."""

import argparse
import asyncio
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from alembic import command
from alembic.config import Config
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from careerradar.intelligence.evaluation import Evaluation, evaluate
from careerradar.intelligence.fixtures import FixtureSet, load_fixture, local_fixture_settings
from careerradar.intelligence.projection import rebuild_intelligence
from careerradar.intelligence.query_language import SearchStage
from evaluate_intelligence_corpus import build
from phase22_acceptance_cases import acceptance_fixture
from pydantic import SecretStr
from sqlalchemy import text

TRACKING = frozenset({"utm_campaign", "utm_content", "utm_medium", "utm_source", "utm_term"})


def legacy_key(
    company: str, namespace: str | None, req: str | None, verified: bool, url: str, key: str
) -> tuple[str, str, str]:
    """Archived Phase 2.1 grouping rule for diagnosis only."""
    if namespace and req:
        return company, "requisition", f"{namespace}:{req}"
    if verified:
        parsed = urlsplit(url)
        query = urlencode(
            sorted(
                (name, value)
                for name, value in parse_qsl(parsed.query, keep_blank_values=True)
                if name not in TRACKING
            )
        )
        return (
            company,
            "application_url",
            urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, parsed.fragment)),
        )
    return company, "source_posting", key


def audit_legacy(fixture: FixtureSet, labels: Evaluation) -> dict[str, object]:
    keys = {}
    for board in fixture.boards:
        for job in board.postings:
            key = f"{board.provider}/{board.board}/{job.external_id}"
            keys[key] = legacy_key(
                board.company, job.namespace, job.requisition, job.verified_apply_url, job.url, key
            )
    causes: Counter[str] = Counter()
    errors = []
    for pair in labels.pairs:
        left, right = keys[pair.left], keys[pair.right]
        if (left == right) == pair.same:
            continue
        if not pair.same:
            reason = (
                "false merge: reused employer-scoped requisition"
                if left[1] == "requisition"
                else "false merge: reused verified URL"
            )
        elif "source_posting" in (left[1], right[1]):
            reason = "false split: a publication lacked a shared identity key"
        elif left[1] == right[1] == "requisition":
            reason = "false split: separate requisition namespaces or values"
        else:
            reason = "false split: strong keys used different evidence types or targets"
        errors.append({"left": pair.left, "right": pair.right, "cause": reason})
        causes[reason] += 1
    return {"causes": dict(causes), "pairs": errors}


async def run(split: str) -> dict[str, object]:
    if split == "regression":
        fixture, reopening, labels, composition = build("holdout")
        audit = audit_legacy(fixture, labels)
    else:
        fixture, labels, composition = acceptance_fixture()
        reopening = None
        audit = None
    base = local_fixture_settings(
        Settings(
            _env_file=None, database_url=SecretStr(os.environ["CAREERRADAR_TEST_DATABASE_URL"])
        )
    )
    admin = create_engine(base)
    schema = f"phase22_eval_{uuid4().hex}"
    url = base.postgres_url().update_query_dict({"options": f"-c search_path={schema}"})
    os.environ["CAREERRADAR_DATABASE_URL"] = url.render_as_string(hide_password=False)
    engine = create_engine(
        base.model_copy(update={"database_url": SecretStr(os.environ["CAREERRADAR_DATABASE_URL"])})
    )
    sessions = create_sessions(engine)
    try:
        async with admin.begin() as connection:
            await connection.execute(text(f"CREATE SCHEMA {schema}"))
        await asyncio.to_thread(command.upgrade, Config("alembic.ini"), "head")
        async with sessions.begin() as session:
            await load_fixture(session, fixture, observed_at=datetime(2025, 1, 1, tzinfo=UTC))
            await rebuild_intelligence(session)
        if reopening is not None:
            async with sessions.begin() as session:
                await load_fixture(session, reopening, observed_at=datetime(2025, 1, 2, tzinfo=UTC))
                await rebuild_intelligence(session)
        stages = list(SearchStage) if split == "regression" else [SearchStage.RANKED]
        outcomes = {}
        for stage in stages:
            async with sessions.begin() as session:
                outcomes[stage.name.lower()] = await evaluate(session, labels, stage=stage)
        return {
            "split": split,
            "composition": composition,
            "legacy_identity_audit": audit,
            "stages": outcomes,
        }
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        await admin.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("regression", "acceptance"), required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = asyncio.run(run(args.split))
    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    print(f"Saved {args.split} evaluation to {args.output}")


if __name__ == "__main__":
    main()
