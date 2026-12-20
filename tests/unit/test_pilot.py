import json
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from careerradar.api import create_app
from careerradar.config import Settings
from careerradar.domain import Provider, Region, SourceSpec
from careerradar.pilot import PilotAccess, PilotApproval, pilot_database
from careerradar.providers.transport import FetchError
from pydantic import SecretStr

DSN = "postgresql+psycopg://careerradar_pilot_test:fixture@127.0.0.1:5432/careerradar_pilot_test"
SOURCE = SourceSpec(uuid4(), Provider.LEVER, "fixture", Region.EU)


@pytest.fixture
def pilot(tmp_path):
    path = tmp_path / "approval.json"
    now = datetime.now(UTC)
    approval = {
        "scope": "two-get-snapshots-and-temporary-full-board-storage",
        "database": "careerradar_pilot_test",
        "provider": "lever",
        "region": "eu",
        "board_key": "fixture",
        "permission_reference": "fixture-approval",
        "starts_at": (now - timedelta(minutes=1)).isoformat(),
        "expires_at": (now + timedelta(minutes=1)).isoformat(),
        "delete_by": (now + timedelta(minutes=2)).isoformat(),
        "min_interval_seconds": 5,
        "requests_per_second": 1,
        "max_requests": 2,
    }
    path.write_text(json.dumps(approval))
    return Settings(
        _env_file=None,
        database_url=SecretStr(DSN),
        live_pilot_enabled=True,
        live_pilot_approval_file=path,
    ), approval


@pytest.mark.parametrize(
    "change",
    [
        {"live_pilot_enabled": False},
        {"live_pilot_approval_file": None},
        {"database_url": SecretStr(DSN.replace("127.0.0.1", "postgres.example"))},
        {"database_url": SecretStr(DSN.replace("careerradar_pilot_test", "careerradar"))},
        {"database_url": SecretStr(DSN + "?hostaddr=192.0.2.1")},
        {"database_url": SecretStr(DSN.replace("careerradar_pilot_test:fixture", "wrong:fixture"))},
        {"admin_workspace_enabled": True},
    ],
)
def test_pilot_rejects_incomplete_or_unsafe_configuration(pilot, change):
    settings, _ = pilot
    with pytest.raises(ValueError, match=r"(dedicated loopback|explicit opt-in)"):
        PilotAccess(settings.model_copy(update=change))


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider", "ashby"),
        ("region", "global"),
        ("board_key", "another-board"),
        ("permission_reference", "another-reference"),
        ("starts_at", "2099-01-01T00:00:00Z"),
        ("expires_at", "2000-01-01T00:00:00Z"),
        ("delete_by", "2000-01-01T00:00:00Z"),
    ],
)
def test_pilot_approval_is_bound_to_source_and_time(pilot, field, value):
    settings, approval = pilot
    settings.live_pilot_approval_file.write_text(json.dumps({**approval, field: value}))
    access = PilotAccess(settings)
    with pytest.raises(FetchError, match=r"^pilot_authorization_invalid$"):
        access.authorize(SOURCE, "fixture-approval", outbound=True)
    assert access.requests == 0


def test_pilot_rechecks_the_approval_file_and_counts_only_requests(pilot):
    settings, approval = pilot
    access = PilotAccess(settings)
    access.authorize(SOURCE, "fixture-approval", outbound=False)
    access.authorize(SOURCE, "fixture-approval", outbound=True)
    access.authorize(SOURCE, "fixture-approval", outbound=True)
    with pytest.raises(FetchError, match="pilot_request_budget_exhausted"):
        access.authorize(SOURCE, "fixture-approval", outbound=True)
    assert access.requests == 2
    settings.live_pilot_approval_file.write_text(json.dumps({**approval, "max_requests": 3}))
    with pytest.raises(FetchError, match="pilot_authorization_invalid"):
        access.authorize(SOURCE, "fixture-approval", outbound=False)


def test_pilot_approval_requires_the_temporary_storage_scope(pilot):
    settings, approval = pilot
    settings.live_pilot_approval_file.write_text(
        json.dumps({**approval, "scope": "public-browser-view"})
    )
    with pytest.raises(ValueError, match=r"^Pilot approval is unavailable or invalid$"):
        PilotApproval.load(settings.live_pilot_approval_file)


async def test_product_api_refuses_pilot_database_with_live_switch_off(pilot):
    settings, _ = pilot
    settings.live_pilot_enabled = False
    assert pilot_database(settings) == "careerradar_pilot_test"
    app = create_app(settings)
    with pytest.raises(ValueError, match=r"^The product API cannot serve the pilot database$"):
        async with app.router.lifespan_context(app):
            pytest.fail("Server started with the pilot database")
