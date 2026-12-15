"""Run the frozen local matching evaluation: python -m checks.evaluate_job_matching dev|holdout."""

import argparse
import json
import math
import re
from datetime import date
from html import escape
from pathlib import Path

from careerradar.candidate_profile import ProfileData
from careerradar.config import MatchingWeights
from careerradar.intelligence.matching import MatchResult, Vacancy, score_match
from careerradar.intelligence.normalization import matching_text
from careerradar.workspace import Preferences
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "job_matching"
K = 3


class Case(BaseModel):
    id: str
    profile: ProfileData
    preferences: Preferences
    grades: list[int]


class Corpus(BaseModel):
    as_of: date
    vacancies: list[tuple[str, str, list[str], list[str]]]
    candidates: list[Case]
    explanations: list[tuple[str, str, str, str, str | None, str]]


def tokens(text: str) -> set[str]:
    return set(re.findall(r"\w+", matching_text(text)))


def keyword_score(case: Case, title: str, lines: list[str]) -> float:
    candidate = tokens(
        " ".join([*(role.title for role in case.profile.roles), *case.profile.skills])
    )
    vacancy = tokens(" ".join([title, *lines]))
    return len(candidate & vacancy) / len(candidate | vacancy) if candidate else 0


def dcg(grades: list[int]) -> float:
    return sum(
        float((1 << grade) - 1) / math.log2(index + 2) for index, grade in enumerate(grades[:K])
    )


def ranking_metrics(ranks: list[tuple[list[int], list[int]]]) -> dict[str, float]:
    precision: list[float] = []
    recall: list[float] = []
    ndcg: list[float] = []
    for grades, actual in ranks:
        relevant = sum(label >= 2 for label in grades)
        hits = sum(label >= 2 for label in actual[:K])
        if relevant:
            precision.append(hits / K)
            recall.append(hits / relevant)
        if ideal := dcg(sorted(grades, reverse=True)):
            ndcg.append(dcg(actual) / ideal)
    return {
        "precision_at_3": round(sum(precision) / len(precision), 4),
        "recall_at_3": round(sum(recall) / len(recall), 4),
        "ndcg_at_3": round(sum(ndcg) / len(ndcg), 4),
    }


def evaluate(corpus: Corpus) -> dict[str, object]:
    weighted: list[tuple[list[int], list[int]]] = []
    baseline: list[tuple[list[int], list[int]]] = []
    results: dict[tuple[str, str], MatchResult] = {}
    shortlists: dict[str, list[tuple[str, int, int]]] = {}
    false_high: list[tuple[str, str, int]] = []
    mandatory_conflicts = 0
    high_conflicts = 0
    low_grade_count = 0
    sparse_scores = 0
    for candidate in corpus.candidates:
        scored: list[tuple[str, int, int]] = []
        overlap: list[tuple[str, float, int]] = []
        for (id_, title, locations, lines), grade in zip(
            corpus.vacancies, candidate.grades, strict=True
        ):
            vacancy = Vacancy(title, locations, "".join(f"<p>{escape(line)}</p>" for line in lines))
            result = score_match(
                candidate.profile,
                candidate.preferences,
                vacancy,
                as_of=corpus.as_of,
                weights=MatchingWeights(),
            )
            results[candidate.id, id_] = result
            if grade < 2:
                low_grade_count += 1
            if result.state == "mandatory_mismatch":
                mandatory_conflicts += 1
                high_conflicts += result.score is not None
            if result.score is not None:
                scored.append((id_, result.score, grade))
                if not (
                    candidate.profile.roles
                    or candidate.profile.skills
                    or candidate.profile.leadership
                ):
                    sparse_scores += 1
                if result.score >= 80 and grade < 2:
                    false_high.append((candidate.id, id_, result.score))
            if (keyword := keyword_score(candidate, title, lines)) > 0:
                overlap.append((id_, keyword, grade))
        scored.sort(key=lambda item: (-item[1], item[0]))
        overlap.sort(key=lambda item: (-item[1], item[0]))
        weighted.append((candidate.grades, [item[2] for item in scored]))
        baseline.append((candidate.grades, [item[2] for item in overlap]))
        shortlists[candidate.id] = scored[:K]

    failed_explanations = [
        [candidate, vacancy, kind, status, value, reference]
        for candidate, vacancy, kind, status, value, reference in corpus.explanations
        if not any(
            item.kind == kind
            and item.status == status
            and item.value == value
            and reference in item.references
            for item in results[candidate, vacancy].evidence
        )
    ]
    return {
        "candidates": len(corpus.candidates),
        "vacancies": len(corpus.vacancies),
        "pairs": len(results),
        "weighted": ranking_metrics(weighted),
        "keyword": ranking_metrics(baseline),
        "weak_pairs": low_grade_count,
        "false_high": false_high,
        "mandatory_conflicts": mandatory_conflicts,
        "scored_mandatory_conflicts": high_conflicts,
        "scores_for_empty_profiles": sparse_scores,
        "explanations": len(corpus.explanations),
        "failed_explanations": failed_explanations,
        "shortlists": shortlists,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["dev", "holdout"])
    requested = parser.parse_args()
    filename = "development.json" if requested.split == "dev" else "holdout.json"
    corpus = Corpus.model_validate_json((ROOT / filename).read_bytes())
    print(json.dumps(evaluate(corpus), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
