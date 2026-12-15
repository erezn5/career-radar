from datetime import date

import pytest
from careerradar.candidate_profile import ProfileData
from careerradar.config import MatchingWeights
from careerradar.intelligence.matching import Vacancy, score_match
from careerradar.workspace import Preferences

AS_OF = date(2026, 12, 1)
BACKEND = {"title": "Backend Engineer", "start": "2018", "end": "present"}


def match(
    values,
    description,
    *,
    title="Senior Backend Engineer",
    locations=None,
    preferences=None,
    weights=None,
):
    return score_match(
        ProfileData.model_validate(values),
        Preferences.model_validate(preferences or {}),
        Vacancy(title, locations or [], description),
        as_of=AS_OF,
        weights=weights or MatchingWeights(),
    )


def test_cross_language_strengths_and_required_preferred_evidence_are_reproducible():
    profile = {
        "roles": [{"title": "מהנדסת בקאנד בכירה", "start": "2018-03", "end": "present"}],
        "skills": ["פייתון", "פוסטגרס", "C++"],
        "labels": {"seniority": "senior"},
    }
    description = (
        "<p>Required skills: Python, PostgreSQL</p><p>Preferred skills: C++</p>"
        "<p>Required experience: 4 years</p>"
    )
    result = match(
        profile,
        description,
        locations=["תל אביב־יפו", "Hybrid"],
        preferences={"locality_ids": [5000], "arrangements": ["remote"]},
    )
    assert result == match(
        profile,
        description,
        locations=["תל אביב־יפו", "Hybrid"],
        preferences={"locality_ids": [5000], "arrangements": ["remote"]},
    )
    assert result.score is not None and result.score % 5 == 0
    signals = {(item.kind, item.value): item for item in result.evidence}
    assert signals["skill", "python"].references == ["posting.description.1", "profile.skills.0"]
    assert signals["skill", "cpp"].scope == "preferred"
    assert signals["experience", "4"].status == "match"
    assert signals["location_preference", None].status == "match"
    assert signals["arrangement_preference", None].status == "mismatch"
    assert result.version != match(profile, description, weights=MatchingWeights(role=20)).version


def test_mandatory_constraint_overrides_even_a_strong_professional_fit():
    profile = {"roles": [BACKEND], "skills": ["Python"], "labels": {"seniority": "senior"}}
    description = "<p>Required skills: Python</p><p>Required arrangement: on-site</p>"
    preferred = {"arrangements": ["remote"]}
    no_declaration = match(profile, description, preferences=preferred, locations=["On-site"])
    assert no_declaration.state == "scored" and no_declaration.score <= 75
    assert any(
        item.kind == "availability" and item.status == "unknown" for item in no_declaration.evidence
    )
    prohibited = match(
        {**profile, "work_availability": {"onsite": "unavailable"}},
        description,
        preferences=preferred,
        locations=["On-site"],
    )
    assert prohibited.state == "mandatory_mismatch" and prohibited.score is None
    assert any(
        item.status == "mismatch"
        and item.scope == "required"
        and item.references == ["posting.description.2", "profile.work_availability.onsite"]
        for item in prohibited.evidence
    )


@pytest.mark.parametrize(
    "text",
    [
        "<p>Required arrangement: onsite or remote</p>",
        "<p>Required arrangement: on-site</p><p>Required arrangement: remote</p>",
        "<p>Required arrangement: on-site</p>",
    ],
)
def test_ambiguous_and_contradictory_availability_is_never_a_hard_conflict(text):
    result = match(
        {"roles": [BACKEND], "skills": ["Python"], "work_availability": {"onsite": "unavailable"}},
        "<p>Required skills: Python</p>" + text,
        locations=["Remote"],
    )
    assert result.state == "scored"
    assert result.score is not None and result.score <= 75
    assert any(item.kind == "unclear" and item.status == "uncertain" for item in result.evidence)


def test_absence_of_skills_or_experience_is_not_a_confirmed_failure():
    result = match(
        {"roles": [{**BACKEND, "start": "2025"}], "labels": {"seniority": "senior"}},
        "<p>Required skills: Python</p><p>Required experience: 5 years</p>",
    )
    assert result.state == "scored" and result.score <= 75
    assert [(item.kind, item.status) for item in result.evidence[:2]] == [
        ("skill", "unknown"),
        ("experience", "unknown"),
    ]


def test_tenure_does_not_double_count_concurrent_roles_or_import_unrelated_dates():
    role = {"title": "Backend Engineer", "start": "2022-01", "end": "2025-01"}
    result = match(
        {
            "roles": [role, role, {"title": "Data Analyst", "start": "2000", "end": "present"}],
            "labels": {"seniority": "senior"},
        },
        "<p>Required experience: 4 years</p>",
    )
    assert result.evidence[0].status == "unknown"
    assert result.evidence[0].references == ["posting.description.1"]


def test_preferences_and_irrelevant_profile_fields_do_not_create_professional_evidence():
    result = match(
        {"education": ["Python"], "achievements": ["Team management"], "languages": ["Python"]},
        "<p>Required skills: Python</p><p>Required leadership: team management</p>",
        preferences={"titles": ["Backend Engineer"], "seniority": ["senior"]},
    )
    assert result.state == "insufficient_evidence" and result.score is None
    assert all(item.status == "unknown" for item in result.evidence if item.scope == "required")
    assert any(
        item.kind == "title_preference" and item.status == "match" for item in result.evidence
    )


def test_script_text_alternatives_and_unrecognized_qualifiers_cannot_create_matches():
    result = match(
        {"roles": [BACKEND], "skills": ["Java", "Python"], "leadership": ["Never led a team"]},
        "<script>Required skills: Java</script>"
        "<p>Required skills: Python or Java</p><p>Required leadership: team management</p>"
        "<p>Requirements: unrelated private content</p>",
    )
    assert result.state == "insufficient_evidence"
    assert [item.kind for item in result.evidence[:3]] == ["unclear", "leadership", "unclear"]
    assert result.evidence[1].status == "unknown"
    assert "private content" not in result.model_dump_json()


def test_truncated_requirement_text_cannot_create_a_mandatory_block():
    result = match(
        {"roles": [BACKEND], "work_availability": {"onsite": "unavailable"}},
        "<p>Required arrangement: onsite</p>" + "<p>" + "x" * 25_000 + "</p>",
    )
    assert result.state == "insufficient_evidence"
    assert any(item.kind == "unclear" and item.status == "uncertain" for item in result.evidence)


def test_repeating_requirements_does_not_increase_their_scoring_weight():
    profile = {"roles": [BACKEND], "skills": ["Python"]}
    result = match(
        profile,
        "<p>Required skills: Python, SQL</p><p>Required skills: Python</p><p>Preferred skills: Python</p>",
    )
    clean = match(profile, "<p>Required skills: Python, SQL</p>")
    assert result == clean


def test_development_ranking_outperforms_keyword_baseline_with_exact_explanations():
    from checks.evaluate_job_matching import ROOT, Corpus, evaluate

    corpus = Corpus.model_validate_json((ROOT / "development.json").read_bytes())
    result = evaluate(corpus)
    assert result["pairs"] == 32
    assert result["weighted"]["ndcg_at_3"] > result["keyword"]["ndcg_at_3"]
    assert result["weighted"]["recall_at_3"] > result["keyword"]["recall_at_3"]
    assert result["failed_explanations"] == []
    assert result["scored_mandatory_conflicts"] == 0
