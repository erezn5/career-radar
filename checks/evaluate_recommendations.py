"""Measure recommendation abstention on the unchanged Phase 4.1.1 synthetic holdout."""

import json
from collections import Counter
from html import escape
from typing import TYPE_CHECKING
from uuid import UUID

from careerradar.config import MatchingWeights
from careerradar.intelligence.recommendations import (
    CandidatePosting,
    confirmed_profile,
    rank_postings,
)

if TYPE_CHECKING:
    from evaluate_job_matching import ranking_metrics
    from matching_calibration import load
else:
    from checks.evaluate_job_matching import ranking_metrics
    from checks.matching_calibration import load


def main() -> None:
    from datetime import UTC, datetime

    study = load("holdout")
    as_of = datetime.combine(study.as_of, datetime.min.time(), tzinfo=UTC)
    postings = [
        CandidatePosting(
            UUID(int=index),
            UUID(int=index + 100),
            title,
            "Holdout fixture",
            locations,
            "".join(f"<p>{escape(line)}</p>" for line in lines),
            as_of,
        )
        for index, (_, title, locations, lines) in enumerate(study.vacancies, start=1)
    ]
    ranks: list[tuple[list[int], list[int]]] = []
    counts: Counter[int] = Counter()
    per_profile: dict[str, object] = {}
    for candidate in study.candidates:
        possible = confirmed_profile(candidate.profile)
        eligible = (
            rank_postings(
                postings,
                candidate.profile,
                candidate.preferences,
                MatchingWeights(),
                study.as_of,
                "best",
            )
            if possible
            else []
        )
        grades = [candidate.grades[item.posting.posting_id.int - 1] for item in eligible]
        ranks.append((candidate.grades, grades))
        counts.update(grades)
        per_profile[candidate.id] = {
            "group": candidate.group,
            "returned": len(grades),
            "relevant_returned": sum(g >= 2 for g in grades),
            "top_three": grades[:3],
        }
    print(
        json.dumps(
            {
                "profiles": len(study.candidates),
                "pairs": len(postings) * len(study.candidates),
                "profiles_with_recommendations": sum(bool(actual) for _, actual in ranks),
                "recommended_pairs": counts.total(),
                "unrelated_recommended_pairs": counts[0],
                "weak_recommended_pairs": counts[1],
                "metrics": ranking_metrics(ranks),
                "per_profile": per_profile,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
