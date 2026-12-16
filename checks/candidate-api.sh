#!/bin/sh
set -eu
: "${CAREERRADAR_TEST_DATABASE_URL:?Set it to a disposable local PostgreSQL database}"
export CAREERRADAR_DATABASE_URL="$CAREERRADAR_TEST_DATABASE_URL"
export CAREERRADAR_JOB_INTELLIGENCE_ENABLED=true
export CAREERRADAR_ADMIN_WORKSPACE_ENABLED=true
uv run --locked python -c 'from careerradar.config import Settings; from careerradar.intelligence.fixtures import local_fixture_settings; local_fixture_settings(Settings())'
uv run --locked alembic upgrade head
uv run --locked careerradar load-intelligence-fixture tests/fixtures/intelligence.json
if [ "${CAREERRADAR_MOCK_OIDC:-}" = "true" ]; then
  export CAREERRADAR_PERSONAL_WORKSPACE_ENABLED=true
  export CAREERRADAR_MATCHING_PREVIEW_ENABLED=true
  export CAREERRADAR_RECOMMENDATIONS_ENABLED=true
  exec uv run --locked python -m checks.mock_oidc
fi
exec uv run --locked uvicorn careerradar.api:app --no-access-log --host 127.0.0.1 --port "${CAREERRADAR_TEST_API_PORT:-8181}"
