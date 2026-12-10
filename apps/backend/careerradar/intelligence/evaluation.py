"""Offline precision, recall, relevance, and latency for labeled synthetic fixtures."""

from math import ceil, log2
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.intelligence.search import SearchFilters, search_jobs
from careerradar.models import CanonicalMembership, CareerSource, Job

Grade = Annotated[int, Field(ge=1, le=3)]


class PostingPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    left: str
    right: str
    same: bool


class QueryLabels(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field(min_length=1, max_length=240)
    relevant: dict[str, Grade] = Field(min_length=1)


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pairs: list[PostingPair] = Field(min_length=1)
    queries: list[QueryLabels] = Field(min_length=1)


def read_evaluation(path: Path) -> Evaluation:
    try:
        content = path.read_bytes()
    except OSError:
        raise ValueError("Could not read the synthetic evaluation file") from None
    return Evaluation.model_validate_json(content)


def dcg(grades: list[int]) -> float:
    return sum(((2.0**grade - 1) / log2(rank + 2) for rank, grade in enumerate(grades[:10])), 0.0)


async def evaluate(session: AsyncSession, labels: Evaluation) -> dict[str, object]:
    rows = (
        (
            await session.execute(
                select(
                    CareerSource.provider,
                    CareerSource.board_key,
                    Job.external_id,
                    CanonicalMembership.canonical_id,
                )
                .join(Job, Job.id == CanonicalMembership.job_id)
                .join(CareerSource, CareerSource.id == Job.source_id)
                .where(CareerSource.synthetic, CanonicalMembership.ended_at.is_(None))
            )
        )
        .tuples()
        .all()
    )
    by_posting = {
        f"{provider}/{board.removeprefix('fixture-')}/{external_id}": canonical_id
        for provider, board, external_id, canonical_id in rows
    }
    true_merges = false_merges = false_splits = 0
    scores = []
    timings = []
    zero_results = 0
    try:
        for pair in labels.pairs:
            merged = by_posting[pair.left] == by_posting[pair.right]
            true_merges += int(merged and pair.same)
            false_merges += int(merged and not pair.same)
            false_splits += int(not merged and pair.same)
        for query in labels.queries:
            relevance: dict[UUID, int] = {}
            for key, grade in query.relevant.items():
                job_id = by_posting[key]
                relevance[job_id] = max(relevance.get(job_id, 0), grade)
            start = perf_counter()
            page = await search_jobs(session, SearchFilters(q=query.q, limit=10))
            timings.append((perf_counter() - start) * 1000)
            zero_results += not page.items
            scores.append(
                dcg([relevance.get(item.canonical_id, 0) for item in page.items])
                / dcg(sorted(relevance.values(), reverse=True))
            )
    except KeyError:
        raise ValueError("Evaluation references a posting outside the loaded fixture") from None

    actual_merges = true_merges + false_merges
    expected_merges = true_merges + false_splits
    return {
        "labeled_pairs": len(labels.pairs),
        "merge_precision": true_merges / actual_merges if actual_merges else None,
        "merge_recall": true_merges / expected_merges if expected_merges else None,
        "false_merges": false_merges,
        "false_splits": false_splits,
        "labeled_queries": len(labels.queries),
        "ndcg_at_10": round(mean(scores), 6),
        "zero_result_rate": zero_results / len(scores),
        "query_latency_p50_ms": round(median(timings), 3),
        "query_latency_p95_ms": round(sorted(timings)[ceil(0.95 * len(timings)) - 1], 3),
    }
