import pytest
from careerradar.intelligence.fixtures import FixturePosting
from careerradar.intelligence.normalization import (
    Arrangement,
    Category,
    Seniority,
    classify,
    matching_text,
)


def test_preserves_mixed_language_skills():
    assert matching_text("מְפַתֵּחַ  C++ / C# and .NET") == "מפתח cpp / csharp and dotnet"
    signals = classify("Senior Backend מפתח תוכנה", ["תל אביב־יפו", "Hybrid"], "")
    assert signals.locality_ids == (5000,)
    assert signals.country == "IL"
    assert signals.arrangement is Arrangement.HYBRID
    assert signals.seniority is Seniority.SENIOR
    assert signals.management_track is False
    assert signals.language == "mixed"
    assert signals.categories == (Category.SOFTWARE,)


def test_geography_preserves_unknown_remote_and_resolves_multiple_cities():
    remote = classify("Platform Engineer", ["Remote"], "")
    assert remote.arrangement is Arrangement.REMOTE
    assert remote.country is None
    assert remote.locality_ids == ()
    local = classify("Engineer", ["Haifa, Israel", "ירושלים", "Central"], "")
    assert local.locality_ids == (3000, 4000)
    assert local.country == "IL"


def test_ambiguous_seniority_and_explicit_description_evidence():
    design_lead = classify("Design Lead", [], "")
    assert design_lead.seniority is None
    assert design_lead.categories == (Category.DESIGN,)
    assert classify("Junior/Senior Engineer", [], "").seniority is None
    assert classify("Engineer", [], "Works with senior engineers.").seniority is None
    assert classify("Engineer", [], "Seniority: staff.").seniority is Seniority.STAFF
    manager = classify("Product Manager", [], "")
    assert manager.categories == (Category.PRODUCT,)
    assert manager.management_track is True


@pytest.mark.parametrize(
    "values",
    [
        {"url": "https://company.com/jobs/1"},
        {"url": "http://company.example/jobs/1"},
        {"url": "https://company.example/", "verified_apply_url": True},
        {"url": "https://company.example/jobs/1", "namespace": "shared"},
    ],
)
def test_fixture_rejects_live_or_ambiguous_identity(values):
    with pytest.raises(ValueError):
        FixturePosting(title="Engineer", external_id="fixture", **values)


def test_hebrew_geresh_matches_seniority_alias():
    signals = classify("מפתח תוכנה ג׳וניור", [], "")  # noqa: RUF001 - intentional Hebrew geresh
    assert signals.seniority is Seniority.JUNIOR
