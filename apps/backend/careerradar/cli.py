import argparse
import asyncio
import json
import logging
from datetime import UTC, datetime
from pathlib import Path
from uuid import UUID

import uvicorn
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError

from careerradar.collector import Collector
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from careerradar.domain import Provider, Region, RunStatus, Trigger
from careerradar.intelligence.evaluation import evaluate, read_evaluation
from careerradar.intelligence.fixtures import load_fixture, local_fixture_settings, read_fixture
from careerradar.intelligence.projection import rebuild_intelligence
from careerradar.intelligence.quality import quality_report
from careerradar.logging import configure_logging
from careerradar.models import Company
from careerradar.providers.transport import create_http_client
from careerradar.recovery import approve_recovery
from careerradar.registry import register_company, register_source

logger = logging.getLogger(__name__)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="careerradar")
    commands = root.add_subparsers(dest="command", required=True)
    company = commands.add_parser("add-company", help="Register an employer")
    company.add_argument("slug")
    company.add_argument("name")
    source = commands.add_parser("add-source", help="Register an approved career board")
    source.add_argument("company")
    source.add_argument("provider", type=Provider, choices=list(Provider))
    source.add_argument("board_key")
    source.add_argument("--region", type=Region, choices=list(Region), default=Region.GLOBAL)
    source.add_argument("--permission-reference", required=True)
    collect = commands.add_parser("collect", help="Collect from enabled career boards")
    collect.add_argument("--source-id", type=UUID)
    approve = commands.add_parser("approve-recovery", help="Approve a reviewed anomalous snapshot")
    approve.add_argument("run_id", type=UUID)
    approve.add_argument("--operator", required=True)
    approve.add_argument("--review-reference", required=True)
    load = commands.add_parser(
        "load-intelligence-fixture", help="Load and index a local synthetic fixture"
    )
    load.add_argument("path", type=Path)
    rebuild = commands.add_parser(
        "rebuild-intelligence", help="Rebuild the local synthetic search projection"
    )
    rebuild.add_argument("--company", help="Optional fixture company slug")
    commands.add_parser(
        "intelligence-quality", help="Report synthetic coverage and membership integrity"
    )
    evaluate_command = commands.add_parser(
        "evaluate-intelligence", help="Evaluate labeled synthetic jobs and queries"
    )
    evaluate_command.add_argument("path", type=Path)
    commands.add_parser("schedule", help="Run collection on a fixed delay")
    serve = commands.add_parser("serve", help="Run the local read API")
    serve.add_argument("--port", type=int, default=8000)
    return root


async def run_scheduler(collector: Collector, interval: int) -> None:
    while True:
        try:
            await collector.collect(Trigger.SCHEDULED)
        except (SQLAlchemyError, RuntimeError) as exc:
            logger.error(
                "scheduled_collection_failed", extra={"fields": {"error_type": type(exc).__name__}}
            )
        await asyncio.sleep(interval)


async def run(args: argparse.Namespace, settings: Settings) -> int:
    intelligence_commands = {
        "load-intelligence-fixture",
        "rebuild-intelligence",
        "intelligence-quality",
        "evaluate-intelligence",
    }
    if args.command in intelligence_commands:
        settings = local_fixture_settings(settings)
    engine = create_engine(settings)
    sessions = create_sessions(engine)
    try:
        if args.command == "add-company":
            async with sessions.begin() as session:
                company = await register_company(session, args.slug, args.name)
            print(str(company.id))
        elif args.command == "add-source":
            async with sessions.begin() as session:
                source = await register_source(
                    session,
                    args.company,
                    args.provider,
                    args.board_key,
                    args.region,
                    args.permission_reference,
                )
            print(str(source.id))
        elif args.command == "approve-recovery":
            async with sessions.begin() as session:
                approval = await approve_recovery(
                    session, args.run_id, args.operator, args.review_reference, datetime.now(UTC)
                )
            print(str(approval.reviewed_run_id))
        elif args.command in intelligence_commands:
            async with sessions.begin() as session:
                if args.command == "intelligence-quality":
                    summary = await quality_report(session)
                elif args.command == "evaluate-intelligence":
                    summary = await evaluate(session, read_evaluation(args.path))
                else:
                    company_slugs = None
                    if args.command == "load-intelligence-fixture":
                        fixture = read_fixture(args.path)
                        await load_fixture(session, fixture)
                        company_slugs = {f"fixture-{board.company}" for board in fixture.boards}
                    elif args.company is not None:
                        company_slugs = {args.company}
                    companies = None
                    if company_slugs is not None:
                        companies = list(
                            await session.scalars(
                                select(Company.id).where(Company.slug.in_(company_slugs))
                            )
                        )
                        if not companies:
                            raise ValueError("Fixture company not found")
                    summary = dict(await rebuild_intelligence(session, companies))
            print(json.dumps(summary))
        elif args.command in {"collect", "schedule"}:
            async with create_http_client(settings) as client:
                collector = Collector(sessions, settings, client)
                if args.command == "schedule":
                    await run_scheduler(collector, settings.schedule_interval_seconds)
                else:
                    runs = await collector.collect(Trigger.MANUAL, args.source_id)
                    print(
                        json.dumps(
                            [
                                {
                                    "id": str(run.id),
                                    "source_id": str(run.source_id),
                                    "status": run.status,
                                    "observed_count": run.observed_count,
                                    "diagnostics": run.diagnostics,
                                }
                                for run in runs
                            ]
                        )
                    )
                    return int(any(run.status is not RunStatus.SUCCEEDED for run in runs))
        else:
            raise ValueError("Unsupported CLI command")
    finally:
        await engine.dispose()
    return 0


def main() -> int:
    args = parser().parse_args()
    try:
        settings = Settings()
        configure_logging(settings.log_level)
        if args.command == "serve":
            uvicorn.run(
                "careerradar.api:app",
                host="127.0.0.1",
                port=args.port,
                log_config=None,
                access_log=False,
            )
            return 0
        return asyncio.run(run(args, settings))
    except ValidationError as exc:
        logger.error(
            "invalid_configuration",
            extra={
                "fields": {
                    "settings": [".".join(map(str, error["loc"])) for error in exc.errors()],
                }
            },
        )
        return 1
    except ValueError as exc:
        logger.error("invalid_command", extra={"fields": {"reason": str(exc)}})
        return 1
    except (SQLAlchemyError, RuntimeError) as exc:
        logger.error("command_failed", extra={"fields": {"error_type": type(exc).__name__}})
        return 1
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
