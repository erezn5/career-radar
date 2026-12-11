"""Generate and evaluate separate synthetic job intelligence corpora."""

import argparse
import asyncio
import json
import os
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from alembic import command
from alembic.config import Config
from careerradar.config import Settings
from careerradar.db import create_engine, create_sessions
from careerradar.intelligence.evaluation import Evaluation, evaluate
from careerradar.intelligence.fixtures import FixtureSet, load_fixture, local_fixture_settings
from careerradar.intelligence.projection import rebuild_intelligence
from pydantic import SecretStr
from sqlalchemy import text

# Titles, descriptions and query intentions are authored per occupation. Search
# judgments come from the occupation and eligibility facts, never token matching.
ROLE_RECIPES = (
    (
        "backend",
        "Senior Backend Software Engineer",
        "מהנדסת תוכנה בכירה Backend",
        "Build Python services and distributed storage.",
        "פיתוח מערכות אחסון ושרתים",
        "backend engineer",
        "distributed storage",
        "מפתחת תוכנה בכירה",
    ),
    (
        "data",
        "Junior Data Engineer",
        "מהנדס נתונים ג׳וניור",  # noqa: RUF001 - intentional Hebrew geresh
        "Maintain ingestion pipelines and transform warehouse tables.",
        "בניית צינורות נתונים למחסן",
        "data engineer",
        "warehouse pipelines",
        "מהנדס נתונים",
    ),
    (
        "security",
        "Staff Security Analyst",
        "אנליסטית אבטחת מידע",
        "Investigate signals and triage security events.",
        "חקירת אירועים וניטור הגנה",
        "security analyst",
        "threat investigation",
        "אנליסטית הגנת מידע",
    ),
    (
        "infra",
        "Platform Reliability Engineer",
        "מהנדס תשתיות DevOps",
        "Operate Kubernetes and deployment automation.",
        "אוטומציה ותשתיות ענן",
        "platform engineer",
        "site reliability",
        "מהנדס תשתיות",
    ),
    (
        "product",
        "Product Manager",
        "מנהלת מוצר",
        "Define roadmaps and synthesize customer research.",
        "ניהול מוצר והגדרת מפת דרכים",
        "product manager",
        "product strategy",
        "מנהלת מוצר",
    ),
    (
        "design",
        "Principal Product Designer",
        "מעצבת מוצר UX",
        "Prototype interfaces and test design hypotheses.",
        "עיצוב ממשק ובדיקת שימושיות",
        "product designer",
        "interaction design",
        "מעצבת מוצר",
    ),
    (
        "qa",
        "Quality Assurance Intern",
        "מתמחה בבדיקות תוכנה",
        "Develop Playwright checks and isolate defects.",
        "בדיקות תוכנה ואוטומציה",
        "quality assurance",
        "test automation",
        "בדיקות תוכנה",
    ),
    (
        "mobile",
        "Mid-level iOS Developer",
        "מפתח iOS",
        "Build mobile products in Swift.",
        "פיתוח אפליקציות מובייל",
        "iOS developer",
        "Apple mobile engineer",
        "פיתוח מובייל",
    ),
    (
        "frontend",
        "Senior Frontend Engineer",
        "מהנדסת פרונטאנד בכירה",
        "Build React interfaces and accessible forms.",
        "פיתוח ממשקי משתמש נגישים",
        "frontend engineer",
        "client-side engineer",
        "מהנדסת פרונטאנד",
    ),
    (
        "embedded",
        "Principal Embedded C++ Engineer",
        "מהנדס אמבדד C++",
        "Write firmware and debug device drivers.",
        "פיתוח קושחה ומנהלי התקנים",
        "C++ engineer",
        "embedded firmware",
        "מהנדס קושחה",
    ),
    (
        "ml",
        "Staff Machine Learning Engineer",
        "מהנדסת למידת מכונה",
        "Evaluate statistical models and maintain training datasets.",
        "הערכת מודלים ולמידת מכונה",
        "machine learning engineer",
        "applied modeling",
        "מהנדסת למידת מכונה",
    ),
    (
        "designlead",
        "Design Lead",
        "מובילת עיצוב",
        "Facilitate design reviews and lead interaction design.",
        "הובלת עיצוב מוצר",
        "design lead",
        "visual design leadership",
        "מובילת עיצוב",
    ),
)
PROVIDERS = ("greenhouse", "lever", "ashby")
LOCATIONS = (
    ("Tel Aviv, Israel", "Hybrid"),
    ("חיפה", "מרחוק, ישראל"),
    ("Jerusalem", "On-site"),
    ("Remote",),
    ("פתח תקווה",),
    ("Ramat Gan", "Hybrid"),
)
LOCALITY_IDS = (5000, 4000, 3000, None, 7900, 8600)
NAMES = ("Synthetic Tamar", "Synthetic Nahal", "Synthetic Yarden", "Synthetic Golan")


def build(split: str) -> tuple[FixtureSet, FixtureSet | None, Evaluation, dict[str, object]]:
    scenarios = 36 if split == "development" else 120
    boards: list[dict[str, Any]] = []
    reopened_boards: list[dict[str, Any]] = []
    pairs: list[dict[str, Any]] = []
    queries: list[dict[str, Any]] = []
    opportunity_ids: dict[str, str] = {}
    catalog: list[dict[str, Any]] = []
    prefix = "dev" if split == "development" else "hold"
    roles = ROLE_RECIPES[:6] if split == "development" else ROLE_RECIPES
    for index in range(scenarios):
        slug = f"{prefix}-{index:03d}"
        role = roles[
            (index * (5 if split == "development" else 7) + (1 if split == "development" else 3))
            % len(roles)
        ]
        occupation, english, hebrew, english_body, hebrew_body, *_ = role
        locale = (index // 3 + (2 if split == "development" else 0)) % len(LOCATIONS)
        same_d = index % 2 == 0
        # Actual opportunities, fixed before emitting noisy requisitions or URLs.
        actual = {
            "a": f"{slug}-one",
            "b": f"{slug}-one",
            "c": f"{slug}-two",
            "d": f"{slug}-{'one' if same_d else 'three'}",
        }
        keys = {}
        for offset, symbol in enumerate("abcd"):
            provider = PROVIDERS[(index + offset) % len(PROVIDERS)]
            board = f"{slug}-{symbol}"
            key = f"{provider}/{board}/{symbol}"
            keys[symbol] = key
            opportunity_ids[key] = actual[symbol]
            # Distinct listings can have identical titles, employer labels and cities.
            # The noise cases corrupt, omit or move evidence independently of actual IDs.
            status = (
                "closed"
                if (index % 9 == 0 and symbol != "b") or (index % 14 == 3 and symbol == "b")
                else "active"
            )
            reopened = index % 13 == 0 and symbol == "b"
            language = (index + offset) % 3
            title = english if language != 1 or symbol == "c" else hebrew
            body = (english_body, hebrew_body, f"{hebrew_body}. {english_body}")[language]
            href = f"https://{slug}.example/jobs/{actual[symbol]}?utm_source={provider}"
            metadata: dict[str, Any] = {}
            evidence_case = index % 5
            if evidence_case == 0:
                metadata = {"namespace": slug, "requisition": actual[symbol]}
            elif evidence_case == 1:
                metadata = {"verified_apply_url": True}
            elif evidence_case == 2:
                # Nothing in this posting metadata establishes that the copies match.
                metadata = (
                    {"namespace": slug, "requisition": actual[symbol]} if symbol == "a" else {}
                )
            elif evidence_case == 3:
                # A faulty provider uses an earlier requisition for a separate vacancy.
                supplied = actual["a"] if symbol == "c" and index % 3 == 0 else actual[symbol]
                metadata = {"namespace": slug, "requisition": supplied}
            else:
                metadata = {"namespace": f"{slug}-{provider}", "requisition": actual[symbol]}
                if symbol in {"b", "d"}:
                    metadata = {"verified_apply_url": True}

            posting = {
                "external_id": symbol,
                "title": title,
                "url": href,
                "status": "closed" if reopened else status,
                "locations": LOCATIONS[locale],
                "description_html": f"<p>{body}</p>",
                **metadata,
            }
            source = {
                "company": slug,
                "name": NAMES[(index // 2) % len(NAMES)],
                "provider": provider,
                "board": board,
                "postings": [posting],
            }
            boards.append(source)
            if reopened:
                reopened_boards.append({**source, "postings": [{**posting, "status": "active"}]})
            catalog.append(
                {
                    "key": key,
                    "opportunity": actual[symbol],
                    "occupation": occupation,
                    "company": f"fixture-{slug}",
                    "provider": provider,
                    "locale": LOCALITY_IDS[locale],
                    "status": "active" if reopened else status,
                    "language": ("english", "hebrew", "mixed")[language],
                }
            )
        pairs.extend(
            (
                {"left": keys["a"], "right": keys["b"], "same": True, "case": "positive"},
                {"left": keys["a"], "right": keys["c"], "same": False, "case": "negative"},
                {"left": keys["a"], "right": keys["d"], "same": same_d, "case": "ambiguous"},
            )
        )

    for index in range(scenarios):
        subset = catalog[index * 4 : index * 4 + 4]
        occupation = subset[0]["occupation"]
        role = next(item for item in roles if item[0] == occupation)
        mode = index % 10
        filters: dict[str, Any] = {}
        q = role[5] if mode in {0, 1, 2, 5} else role[6] if mode in {3, 7} else role[7]
        if mode in {0, 1, 3, 4, 5, 6, 7}:
            filters["company"] = subset[0]["company"]
        if mode == 1:
            filters["provider"] = subset[1]["provider"]
        if mode == 5:
            filters["status"] = "closed"
        if mode == 8 and subset[0]["locale"] is not None:
            filters["locality_id"] = subset[0]["locale"]
        if mode == 9:
            q = ("medieval numismatics", "שימור כתבי יד", "deep sea ceramics")[index % 3]

        judgments = {
            row["key"]: 3
            for row in catalog
            if mode != 9
            and row["occupation"] == occupation
            and row["status"] == filters.get("status", "active")
            and row["company"] == filters.get("company", row["company"])
            and row["provider"] == filters.get("provider", row["provider"])
            and row["locale"] == filters.get("locality_id", row["locale"])
        }
        queries.append({"q": q, "relevant": judgments, "filters": filters})

    summary = {
        "split": split,
        "companies": scenarios,
        "postings": len(boards),
        "pair_cases": dict(Counter(pair["case"] for pair in pairs)),
        "same_pairs": sum(pair["same"] for pair in pairs),
        "distinct_pairs": sum(not pair["same"] for pair in pairs),
        "description_languages": dict(Counter(row["language"] for row in catalog)),
        "final_statuses": dict(Counter(row["status"] for row in catalog)),
        "reopened_postings": len(reopened_boards),
        "queries": len(queries),
        "no_answer_queries": sum(not query["relevant"] for query in queries),
        "occupations": sorted({row["occupation"] for row in catalog}),
    }
    return (
        FixtureSet.model_validate({"boards": boards}),
        FixtureSet.model_validate({"boards": reopened_boards}) if reopened_boards else None,
        Evaluation.model_validate({"pairs": pairs, "queries": queries, "truth": opportunity_ids}),
        summary,
    )


async def run_corpus(split: str) -> dict[str, object]:
    fixture, reopening, labels, composition = build(split)
    base = local_fixture_settings(
        Settings(
            _env_file=None, database_url=SecretStr(os.environ["CAREERRADAR_TEST_DATABASE_URL"])
        )
    )
    admin = create_engine(base)
    schema = f"intelligence_eval_{uuid4().hex}"
    url = base.postgres_url().update_query_dict({"options": f"-c search_path={schema}"})
    os.environ["CAREERRADAR_DATABASE_URL"] = url.render_as_string(hide_password=False)
    scoped = base.model_copy(
        update={"database_url": SecretStr(os.environ["CAREERRADAR_DATABASE_URL"])}
    )
    engine = create_engine(scoped)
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
        async with sessions.begin() as session:
            return {"composition": composition, "results": await evaluate(session, labels)}
    finally:
        await engine.dispose()
        async with admin.begin() as connection:
            await connection.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        await admin.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("development", "holdout"), required=True)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = json.dumps(asyncio.run(run_corpus(args.split)), indent=2, ensure_ascii=False)
    if args.output is not None:
        args.output.write_text(result + "\n")
    print(result)


if __name__ == "__main__":
    main()
