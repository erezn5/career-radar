from datetime import UTC, date, datetime
from uuid import UUID

import pytest
from careerradar.candidate_profile import ProfileData
from careerradar.config import MatchingWeights
from careerradar.intelligence.recommendations import (
    CandidatePosting,
    StaleRecommendations,
    page_recommendations,
    rank_postings,
)
from careerradar.workspace import Preferences

TODAY = date(2026, 12, 16)
WEIGHTS = MatchingWeights()
QA = ProfileData.model_validate(
    {
        "roles": [{"title": "QA Engineer"}],
        "skills": ["Playwright", "TypeScript"],
        "labels": {"seniority": "senior"},
        "work_availability": {"onsite": "unavailable"},
    }
)


def posting(title, body="<p>Required skills: Playwright</p>", number=1, *, day=1, locations=None):
    return CandidatePosting(
        UUID(int=number),
        UUID(int=number + 100),
        title,
        "Fixture Company",
        locations or [],
        body,
        datetime(2026, 12, day, tzinfo=UTC),
    )


@pytest.mark.parametrize(
    ("title", "description", "recommended"),
    [
        ("בודק תוכנה", "Required skills: Playwright", False),
        ("מהנדסת בדיקות תוכנה", "Required skills: Playwright", True),
        ("SDET", "Required skills: Playwright, TypeScript", False),
        ("Automation Tech Lead", "Required skills: Playwright", False),
        ("QA Automation Architect", "Required skills: Playwright", True),
        ("Test Infrastructure", "Required skills: Playwright", False),
        ("Manual QA", "Required skills: exploratory testing, Jira", False),
        ("Quality Engineering Manager", "Required leadership: team management", False),
        ("Frontend Engineer", "Required skills: Playwright, TypeScript", True),
        ("Recruiting Coordinator", "Preferred skills: Playwright", False),
    ],
)
def test_v2_recommendation_diagnostics_for_qa_and_adjacent_roles(title, description, recommended):
    items = rank_postings(
        [posting(title, f"<p>{description}</p>")], QA, Preferences(), WEIGHTS, TODAY, "best"
    )
    assert bool(items) is recommended


def test_recommendations_do_not_pad_weak_or_mandatory_conflicts():
    rows = [
        posting("QA Engineer"),
        posting(
            "QA Engineer",
            "<p>Required skills: Playwright</p><p>Required arrangement: on-site</p>",
            2,
            locations=["On-site"],
        ),
        posting("QA Engineer", "<p>Required skills: Java</p>", 3),
    ]
    result = rank_postings(rows, QA, Preferences(), WEIGHTS, TODAY, "best")
    assert [row.posting.posting_id.int for row in result] == [1]


def test_pagination_binds_owner_preferences_revision_sort_and_current_results():
    rows = [
        posting("QA Engineer", number=2, day=3),
        posting("QA Engineer", number=1, day=1),
    ]
    preferences = Preferences()
    results = rank_postings(rows, QA, preferences, WEIGHTS, TODAY, "best")
    newest = rank_postings(rows, QA, preferences, WEIGHTS, TODAY, "newest")
    assert [item.posting.posting_id.int for item in results] == [1, 2]
    assert [item.posting.posting_id.int for item in newest] == [2, 1]
    owner = UUID(int=20)
    revision = UUID(int=21)
    first = page_recommendations(
        owner,
        revision,
        preferences,
        TODAY,
        WEIGHTS,
        "best",
        results,
        1,
        None,
        incomplete=False,
    )
    assert first.next_cursor and first.items[0].posting_id.int == 1
    second = page_recommendations(
        owner,
        revision,
        preferences,
        TODAY,
        WEIGHTS,
        "best",
        results,
        1,
        first.next_cursor,
        incomplete=False,
    )
    assert second.next_cursor is None and second.items[0].posting_id.int == 2
    for key in ("owner", "revision", "preferences", "sort", "items"):
        params = dict(
            owner=owner,
            revision=revision,
            preferences=preferences,
            today=TODAY,
            weights=WEIGHTS,
            sort="best",
            items=results,
            limit=1,
            cursor=first.next_cursor,
            incomplete=False,
        )
        params[key] = {
            "owner": UUID(int=30),
            "revision": UUID(int=31),
            "preferences": Preferences(locality_ids=[5000]),
            "sort": "newest",
            "items": results[:1],
        }[key]
        with pytest.raises(StaleRecommendations):
            page_recommendations(**params)
