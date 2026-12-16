from datetime import date

from careerradar.candidate_profile import ProfileData
from careerradar.config import MatchingWeights
from careerradar.intelligence.matching import (
    CALIBRATED_POLICY,
    Calibration,
    Evidence,
    MatchAssessment,
    MatchResult,
    Vacancy,
    assess_match,
)
from careerradar.workspace import Preferences

from checks.evaluate_job_matching import ROOT, Corpus, evaluate
from checks.matching_calibration import load, run

AS_OF = date(2026, 12, 16)


def case(profile, description, title="Data Analyst", policy=CALIBRATED_POLICY):
    return assess_match(
        ProfileData.model_validate(profile),
        Preferences(),
        Vacancy(title, [], description),
        as_of=AS_OF,
        weights=MatchingWeights(),
        policy=policy,
    )


def test_related_role_needs_skills_and_cannot_supply_direct_tenure():
    role = {"title": "Data Engineer", "start": "2014", "end": "present"}
    description = "<p>Required skills: SQL</p><p>Required experience: 4 years</p>"
    result = case({"roles": [role], "skills": ["SQL"]}, description).result
    role_signal = next(item for item in result.evidence if item.kind == "role")
    assert (role_signal.status, role_signal.value) == ("match", "related_role")
    assert role_signal.references == [
        "posting.title",
        "profile.roles.0",
        "posting.description.1",
        "profile.skills.0",
    ]
    experience = next(item for item in result.evidence if item.kind == "experience")
    assert experience.status == "unknown" and experience.references == ["posting.description.2"]
    assert result.score is not None and result.score <= 75

    without_skill = case({"roles": [role]}, description).result
    role_signal = next(item for item in without_skill.evidence if item.kind == "role")
    assert (role_signal.status, role_signal.value) == ("mismatch", None)


def test_transfer_cap_applies_even_when_all_named_skills_are_confirmed():
    profile = {
        "roles": [{"title": "Data Engineer"}],
        "skills": ["SQL", "Power BI"],
        "labels": {"seniority": "senior"},
    }
    result = case(
        profile,
        "<p>Required skills: SQL, Power BI</p>",
        "Senior Data Analyst",
    )
    assert result.result.state == "scored"
    assert not result.direct_role
    assert result.result.score == 75


def test_required_evidence_breaks_a_rounded_score_tie_before_id():
    from fractions import Fraction

    def row(status):
        return MatchAssessment(
            MatchResult(
                version="test",
                state="scored",
                score=55,
                evidence=[Evidence(kind="skill", scope="required", status=status)],
            ),
            Fraction(11, 20),
            False,
        )

    stronger = row("match")
    weaker = row("unknown")
    assert stronger.rank_key("z", CALIBRATED_POLICY) < weaker.rank_key("a", CALIBRATED_POLICY)
    assert stronger.rank_key("z", Calibration()) > weaker.rank_key("a", Calibration())
    assert stronger.rank_key("a", CALIBRATED_POLICY) < stronger.rank_key("z", CALIBRATED_POLICY)


def test_unknown_evidence_reduces_score_without_becoming_a_confirmed_mismatch():
    description = "<p>Required skills: Python, SQL, Go, Terraform, C++, Java</p>"
    profile = {
        "roles": [{"title": "Backend Engineer"}],
        "skills": ["SQL"],
        "labels": {"seniority": "senior"},
    }
    legacy = case(profile, description, "Senior Backend Engineer", Calibration())
    calibrated = case(profile, description, "Senior Backend Engineer")
    assert calibrated.result.state == "scored"
    assert calibrated.internal_score < legacy.internal_score
    assert any(
        item.kind == "skill" and item.value == "python" and item.status == "unknown"
        for item in calibrated.result.evidence
    )


def test_phase_41_frozen_report_reproduces_with_version_1():
    corpus = Corpus.model_validate_json((ROOT / "holdout.json").read_bytes())
    report = evaluate(corpus)
    assert report["weighted"] == {
        "precision_at_3": 0.4815,
        "recall_at_3": 0.9074,
        "ndcg_at_3": 0.9567,
    }
    assert report["failed_explanations"] == []
    assert report["mandatory_conflicts"] == 6 and report["scored_mandatory_conflicts"] == 0
    assert report["false_high"] == [] and report["weak_pairs"] == 105


def test_calibrated_ranking_improves_development_with_no_safety_regression():
    study = load("development")
    baseline = run(study)
    calibrated = run(study, CALIBRATED_POLICY)
    assert baseline["pairs"] == calibrated["pairs"] == 504
    for key in ("precision_at_3", "recall_at_3", "ndcg_at_3"):
        assert calibrated["weighted"]["aggregate"][key] > baseline["weighted"]["aggregate"][key]
    safety = calibrated["safety"]
    assert safety["labeled_mandatory_conflicts"] == 5
    assert safety["explanation_checks"] == 8
    for key in (
        "failed_explanations",
        "false_high",
        "unrecognized_mandatory_conflicts",
        "unlabeled_mandatory_conflicts",
        "scored_mandatory_conflicts",
    ):
        assert safety[key] == []
