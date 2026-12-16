"""Offline scoring ablations and acceptance evaluation for Phase 4.1.1."""

import argparse
import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path
from random import Random
from statistics import mean
from typing import TYPE_CHECKING, Literal, TypedDict

from careerradar.config import MatchingWeights
from careerradar.intelligence.matching import (
    CALIBRATED_POLICY,
    Calibration,
    MatchAssessment,
    Vacancy,
    assess_match,
)
from pydantic import BaseModel, Field

# The existing mypy configuration checks scripts as top-level modules.
if TYPE_CHECKING:
    from evaluate_job_matching import ROOT, Case, Corpus, K, dcg, keyword_score
else:
    from checks.evaluate_job_matching import ROOT, Case, Corpus, K, dcg, keyword_score

CALIBRATION_ROOT = (
    Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "matching_calibration"
)


HISTORICAL_POLICY = Calibration()
DEFAULT_WEIGHTS = MatchingWeights()


class CalibrationCase(Case):
    group: str = "historical"
    label_rationale: str = ""


class Study(BaseModel):
    as_of: date
    vacancies: list[tuple[str, str, list[str], list[str]]]
    candidates: list[CalibrationCase]
    explanations: list[tuple[str, str, str, str, str | None, str]]
    mandatory_conflicts: list[tuple[str, str]] = Field(default_factory=list)


class Metrics(TypedDict):
    precision_at_3: float | None
    recall_at_3: float | None
    ndcg_at_3: float | None


@dataclass(frozen=True, slots=True)
class ProfileResult:
    id: str
    group: str
    grades: list[int]
    shortlist: list[tuple[str, int | None, int]]

    def metrics(self) -> Metrics:
        relevant = sum(grade >= 2 for grade in self.grades)
        actual = [grade for _, _, grade in self.shortlist]
        hits = sum(grade >= 2 for grade in actual)
        ideal = dcg(sorted(self.grades, reverse=True))
        return {
            "precision_at_3": hits / K if relevant else None,
            "recall_at_3": hits / relevant if relevant else None,
            "ndcg_at_3": dcg(actual) / ideal if ideal else None,
        }


def load(split: str) -> Study:
    if split == "historical":
        original = Corpus.model_validate_json((ROOT / "holdout.json").read_bytes())
        study = Study.model_validate(original.model_dump(mode="json"))
    else:
        study = Study.model_validate_json((CALIBRATION_ROOT / f"{split}.json").read_bytes())
    vacancy_ids = {id_ for id_, *_ in study.vacancies}
    case_ids = {case.id for case in study.candidates}
    if len(vacancy_ids) != len(study.vacancies) or len(case_ids) != len(study.candidates):
        raise ValueError("Expected unique case and vacancy IDs within each split")
    for case in study.candidates:
        if len(case.grades) != len(vacancy_ids) or any(
            grade not in range(4) for grade in case.grades
        ):
            raise ValueError(f"Invalid grade row for {case.id}")
    for candidate_id, vacancy_id in study.mandatory_conflicts:
        case = next(case for case in study.candidates if case.id == candidate_id)
        index = next(i for i, vacancy in enumerate(study.vacancies) if vacancy[0] == vacancy_id)
        if case.grades[index] != 0:
            raise ValueError("A labeled mandatory conflict must have grade zero")
    return study


def summarize(profiles: list[ProfileResult], *, bootstrap: bool = False) -> dict[str, object]:
    summaries: dict[str, object] = {"profiles": len(profiles)}
    rng = Random(411)
    keys: tuple[Literal["precision_at_3", "recall_at_3", "ndcg_at_3"], ...] = (
        "precision_at_3",
        "recall_at_3",
        "ndcg_at_3",
    )
    measurements = [profile.metrics() for profile in profiles]
    for key in keys:
        values = [value for row in measurements if (value := row[key]) is not None]
        summaries[key] = mean(values) if values else None
        if bootstrap and values:
            estimates = sorted(mean(rng.choices(values, k=len(values))) for _ in range(2_000))
            summaries[f"{key}_interval"] = [estimates[49], estimates[1949]]
    return summaries


def cohort(profiles: list[ProfileResult], *, bootstrap: bool) -> dict[str, object]:
    groups: dict[str, list[ProfileResult]] = defaultdict(list)
    for profile in profiles:
        groups[profile.group].append(profile)
    return {
        "aggregate": summarize(profiles, bootstrap=bootstrap),
        "per_role": {group: summarize(members) for group, members in sorted(groups.items())},
        "per_profile": {
            profile.id: {
                "group": profile.group,
                "relevant": sum(grade >= 2 for grade in profile.grades),
                **profile.metrics(),
                "shortlist": profile.shortlist,
            }
            for profile in profiles
        },
    }


def run(
    study: Study,
    policy: Calibration = HISTORICAL_POLICY,
    *,
    weights: MatchingWeights = DEFAULT_WEIGHTS,
    reverse_ids: bool = False,
    bootstrap: bool = False,
) -> dict[str, object]:
    today = study.as_of
    labels = {
        (case.id, id_): grade
        for case in study.candidates
        for (id_, *_), grade in zip(study.vacancies, case.grades, strict=True)
    }
    vacancies = {
        id_: Vacancy(title, locations, "".join(f"<p>{escape(line)}</p>" for line in lines))
        for id_, title, locations, lines in study.vacancies
    }
    id_keys = {
        id_: f"{index:04}" for index, id_ in enumerate(sorted(vacancies, reverse=reverse_ids))
    }
    assessments: dict[tuple[str, str], MatchAssessment] = {}
    weighted: list[ProfileResult] = []
    keyword: list[ProfileResult] = []
    cutoff_ties: list[str] = []
    mixed_cutoff_ties: list[str] = []
    for case in study.candidates:
        scored: list[tuple[str, MatchAssessment]] = []
        keywords: list[tuple[str, float]] = []
        for id_, title, _, lines in study.vacancies:
            result = assess_match(
                case.profile,
                case.preferences,
                vacancies[id_],
                as_of=today,
                weights=weights,
                policy=policy,
            )
            assessments[case.id, id_] = result
            if result.result.score is not None:
                scored.append((id_, result))
            if overlap := keyword_score(case, title, lines):
                keywords.append((id_, overlap))
        scored.sort(key=lambda row: row[1].rank_key(id_keys[row[0]], policy))
        keywords.sort(key=lambda row: (-row[1], row[0]))
        weighted.append(
            ProfileResult(
                case.id,
                case.group,
                case.grades,
                [(id_, result.result.score, labels[case.id, id_]) for id_, result in scored[:K]],
            )
        )
        keyword.append(
            ProfileResult(
                case.id,
                case.group,
                case.grades,
                [(id_, None, labels[case.id, id_]) for id_, _ in keywords[:K]],
            )
        )
        if len(scored) > K and scored[K - 1][1].result.score == scored[K][1].result.score:
            cutoff_ties.append(case.id)
            center = scored[K][1].result.score
            grades = {
                labels[case.id, id_] >= 2 for id_, match in scored if match.result.score == center
            }
            if len(grades) == 2:
                mixed_cutoff_ties.append(case.id)

    failed_explanations = [
        [person, vacancy, kind, status, value, reference]
        for person, vacancy, kind, status, value, reference in study.explanations
        if not any(
            item.kind == kind
            and item.status == status
            and item.value == value
            and reference in item.references
            for item in assessments[person, vacancy].result.evidence
        )
    ]
    false_high = [
        (person, id_, result.result.score)
        for (person, id_), result in assessments.items()
        if labels[person, id_] < 2 and result.result.score is not None and result.result.score >= 80
    ]
    blocked = {
        pair
        for pair, assessment in assessments.items()
        if assessment.result.state == "mandatory_mismatch"
    }
    expected = set(study.mandatory_conflicts)
    sparse = {
        case.id
        for case in study.candidates
        if not (case.profile.roles or case.profile.skills or case.profile.leadership)
    }
    return {
        "pairs": len(assessments),
        "vacancies": len(vacancies),
        "weighted": cohort(weighted, bootstrap=bootstrap),
        "keyword": cohort(keyword, bootstrap=bootstrap),
        "diagnostics": {
            "anonymous_id_ties_at_cutoff": cutoff_ties,
            "mixed_relevance_ties_at_cutoff": mixed_cutoff_ties,
            "score_with_unclear_mandatory": sum(
                result.result.score is not None
                and any(
                    item.kind == "unclear" and item.scope == "required"
                    for item in result.result.evidence
                )
                for result in assessments.values()
            ),
            "pairs_with_unresolved_mandatory": sum(
                any(
                    item.scope == "required" and item.status in {"unknown", "uncertain"}
                    for item in result.result.evidence
                )
                for result in assessments.values()
            ),
            "unscored_pairs": sum(
                assessment.result.score is None for assessment in assessments.values()
            ),
            "related_role_pairs": sum(
                any(item.value == "related_role" for item in assessment.result.evidence)
                for assessment in assessments.values()
            ),
        },
        "safety": {
            "weak_pairs": sum(grade < 2 for grade in labels.values()),
            "false_high": false_high,
            "labeled_mandatory_conflicts": len(expected),
            "mandatory_conflicts": len(blocked),
            "unrecognized_mandatory_conflicts": sorted(expected - blocked),
            "unlabeled_mandatory_conflicts": sorted(blocked - expected) if expected else [],
            "scored_mandatory_conflicts": sorted(
                pair for pair in blocked | expected if assessments[pair].result.score is not None
            ),
            "scores_for_empty_profiles": sum(
                person in sparse and assessment.result.score is not None
                for (person, _), assessment in assessments.items()
            ),
            "explanation_checks": len(study.explanations),
            "failed_explanations": failed_explanations,
        },
    }


def compact(result: dict[str, object]) -> dict[str, object]:
    weighted = result["weighted"]
    assert isinstance(weighted, dict)
    return {
        "ranking": weighted["aggregate"],
        "safety": result["safety"],
        "diagnostics": result["diagnostics"],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["development", "holdout", "historical"])
    parser.add_argument("--ablations", action="store_true")
    args = parser.parse_args()
    if args.split == "holdout" and args.ablations:
        parser.error("Use the development or historical split for ablations")
    study = load(args.split)
    if args.ablations:
        experiments = {
            "baseline": Calibration(),
            "exact_precision": Calibration(precise=True),
            "evidence_ties": Calibration(evidence_ties=True),
            "adjacent_roles": Calibration(adjacent_roles=True),
            "transfer_cap": Calibration(transfer_cap=True),
            "conservative_unknown": Calibration(conservative_unknown=True),
            "adjacency_and_cap": Calibration(adjacent_roles=True, transfer_cap=True),
            "all_changes": Calibration(True, True, True, True, True),
            "without_precision": Calibration(False, True, True, True, True),
            "without_evidence_ties": Calibration(True, False, True, True, True),
            "without_adjacent_roles": Calibration(True, True, False, True, True),
            "without_transfer_cap": Calibration(True, True, True, False, True),
            "without_conservative_unknown": Calibration(True, True, True, True, False),
            "adjacency_cap_and_ties": Calibration(False, True, True, True, False),
            "adjacency_cap_and_unknown": Calibration(False, False, True, True, True),
        }
        report = {name: compact(run(study, policy)) for name, policy in experiments.items()}
        report["reverse_ids"] = compact(run(study, reverse_ids=True))
        for dimension in ("skills", "role", "preferences"):
            report[f"low_{dimension}_weight"] = compact(
                run(study, weights=MatchingWeights.model_validate({dimension: 1}))
            )
    else:
        # The final policy is frozen here before evaluating the new holdout.
        report = {
            "version_1": run(study, bootstrap=True),
            "version_2": run(study, CALIBRATED_POLICY, bootstrap=True),
        }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
