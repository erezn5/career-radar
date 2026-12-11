"""Evaluate search and identity against independently labeled synthetic opportunities."""

from math import ceil, log2
from pathlib import Path
from statistics import mean, median
from time import perf_counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from careerradar.intelligence.query_language import SearchStage
from careerradar.intelligence.search import SearchFilters, search_jobs
from careerradar.models import CanonicalMembership, CareerSource, Job

Grade = Annotated[int, Field(ge=1, le=3)]


class PostingPair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    left: str
    right: str
    same: bool
    case: Literal["positive", "negative", "ambiguous", "unspecified"] = "unspecified"


class QueryLabels(BaseModel):
    model_config = ConfigDict(extra="forbid")
    q: str = Field(min_length=1, max_length=240)
    relevant: dict[str, Grade]
    filters: SearchFilters = Field(default_factory=SearchFilters)


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pairs: list[PostingPair] = Field(min_length=1)
    queries: list[QueryLabels] = Field(min_length=1)
    # Opportunity IDs supplied by the fixture author, independent of projection output.
    truth: dict[str, str] | None = None


def read_evaluation(path: Path) -> Evaluation:
    try:
        content = path.read_bytes()
    except OSError:
        raise ValueError("Could not read the synthetic evaluation file") from None
    return Evaluation.model_validate_json(content)


def dcg(grades: list[int]) -> float:
    return sum(((2.0**grade - 1) / log2(rank + 2) for rank, grade in enumerate(grades[:10])), 0.0)


def ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None


async def evaluate(
    session: AsyncSession, labels: Evaluation, *, stage: SearchStage = SearchStage.RANKED
) -> dict[str, object]:
    rows = (
        (
            await session.execute(
                select(
                    CareerSource.provider,
                    CareerSource.board_key,
                    Job.external_id,
                    Job.id,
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
        f"{provider}/{board.removeprefix('fixture-')}/{external_id}": (posting_id, canonical_id)
        for provider, board, external_id, posting_id, canonical_id in rows
    }
    true_merges = true_distinct = false_merges = false_splits = 0
    pair_failures: list[dict[str, object]] = []
    query_failures: list[dict[str, object]] = []
    precision5, precision10, recall, reciprocal, scores = [], [], [], [], []
    timings = []
    attainable_recall: list[float] = []
    zero_results = 0
    answerable_zero = 0
    try:
        truth_by_id = (
            {posting_id: labels.truth[key] for key, (posting_id, _) in by_posting.items()}
            if labels.truth is not None
            else {posting_id: str(canonical_id) for posting_id, canonical_id in by_posting.values()}
        )
        for pair in labels.pairs:
            left, right = by_posting[pair.left], by_posting[pair.right]
            if labels.truth is not None and pair.same != (
                labels.truth[pair.left] == labels.truth[pair.right]
            ):
                raise ValueError("Deduplication label conflicts with the fixture's opportunity IDs")
            merged = left[1] == right[1]
            true_merges += int(merged and pair.same)
            true_distinct += int(not merged and not pair.same)
            false_merges += int(merged and not pair.same)
            false_splits += int(not merged and pair.same)
            if merged != pair.same and len(pair_failures) < 12:
                pair_failures.append(
                    {
                        "left": pair.left,
                        "right": pair.right,
                        "case": pair.case,
                        "error": "false_split" if pair.same else "false_merge",
                    }
                )

        for query in labels.queries:
            relevance: dict[str, int] = {}
            for key, grade in query.relevant.items():
                opportunity = truth_by_id[by_posting[key][0]]
                relevance[opportunity] = max(relevance.get(opportunity, 0), grade)
            started = perf_counter()
            filters = query.filters.model_copy(update={"q": query.q, "limit": 10, "cursor": None})
            page = await search_jobs(session, filters, stage=stage)
            timings.append((perf_counter() - started) * 1000)
            zero_results += not page.items
            seen: set[str] = set()
            grades = []
            for item in page.items:
                opportunity = truth_by_id[item.posting_id]
                grades.append(0 if opportunity in seen else relevance.get(opportunity, 0))
                seen.add(opportunity)
            if relevance:
                answerable_zero += not page.items
                precision5.append(sum(grade > 0 for grade in grades[:5]) / 5)
                precision10.append(sum(grade > 0 for grade in grades) / 10)
                recall.append(sum(grade > 0 for grade in grades) / len(relevance))
                if len(relevance) <= 12:
                    attainable_recall.append(recall[-1])
                reciprocal.append(
                    next((1 / rank for rank, grade in enumerate(grades, 1) if grade), 0)
                )
                scores.append(dcg(grades) / dcg(sorted(relevance.values(), reverse=True)))
            missing = sorted(relevance.keys() - seen)
            if (missing or (not relevance and page.items)) and len(query_failures) < 16:
                query_failures.append(
                    {
                        "q": query.q,
                        "missing": missing,
                        "hits": len(page.items),
                        "top_opportunities": [
                            truth_by_id[item.posting_id] for item in page.items[:3]
                        ],
                    }
                )
    except KeyError:
        raise ValueError(
            "Evaluation references a posting outside the loaded or labeled fixture"
        ) from None

    return {
        "labeled_pairs": len(labels.pairs),
        "independent_opportunity_labels": labels.truth is not None,
        "merge_precision": ratio(true_merges, true_merges + false_merges),
        "merge_recall": ratio(true_merges, true_merges + false_splits),
        "false_merge_rate": ratio(false_merges, false_merges + true_distinct),
        "false_split_rate": ratio(false_splits, false_splits + true_merges),
        "false_merges": false_merges,
        "false_splits": false_splits,
        "labeled_queries": len(labels.queries),
        "answered_query_labels": len(scores),
        "precision_at_5": mean(precision5) if scores else None,
        "precision_at_10": mean(precision10) if scores else None,
        "recall_at_10": mean(recall) if scores else None,
        "attainable_recall_at_10": mean(attainable_recall) if attainable_recall else None,
        "attainable_queries": len(attainable_recall),
        "mrr": mean(reciprocal) if scores else None,
        "ndcg_at_10": round(mean(scores), 6) if scores else None,
        "zero_result_rate": zero_results / len(timings),
        "answerable_zero_result_rate": ratio(answerable_zero, len(scores)),
        "query_latency_p50_ms": round(median(timings), 3),
        "query_latency_p95_ms": round(sorted(timings)[ceil(0.95 * len(timings)) - 1], 3),
        "pair_failures": pair_failures,
        "query_failures": query_failures,
    }
