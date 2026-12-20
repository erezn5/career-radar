#!/bin/sh
set -eu
cd "$(dirname "$0")/.."

for tool in uv node npm docker openssl curl; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    printf 'Install %s before starting the local preview.\n' "$tool" >&2
    exit 1
  fi
done
if [ "$(node -p 'process.versions.node.split(".")[0]')" != 24 ]; then
  printf 'Use Node.js 24 for the local preview.\n' >&2
  exit 1
fi

frontend_port="${CAREERRADAR_PREVIEW_PORT:-3123}"
export CAREERRADAR_TEST_API_PORT="${CAREERRADAR_TEST_API_PORT:-8184}"
export POSTGRES_PORT="${POSTGRES_PORT:-55445}"
project="careerradar-local-preview-$$"
export NEXT_TELEMETRY_DISABLED=1

uv sync --locked
npm --prefix apps/frontend ci
npm --prefix apps/frontend run build

POSTGRES_PASSWORD=$(openssl rand -hex 24)
export POSTGRES_PASSWORD
export CAREERRADAR_TEST_DATABASE_URL="postgresql+psycopg://careerradar:${POSTGRES_PASSWORD}@127.0.0.1:${POSTGRES_PORT}/careerradar"
export CAREERRADAR_AUTH_FRONTEND_ORIGIN="http://127.0.0.1:${frontend_port}"
export CAREERRADAR_API_BASE_URL="http://127.0.0.1:${CAREERRADAR_TEST_API_PORT}"
export CAREERRADAR_MOCK_OIDC=true
export CAREERRADAR_SEED_REVIEW_CANDIDATE=true
export CAREERRADAR_DATA_MODE=backend
export CAREERRADAR_WORKSPACE_MODE=local
export CAREERRADAR_ADMIN_MODE=local
export CAREERRADAR_MATCHING_PREVIEW_MODE=local
export CAREERRADAR_RECOMMENDATIONS_MODE=local

cleanup() {
  if [ -n "${web_pid:-}" ]; then kill "$web_pid" 2>/dev/null || true; fi
  if [ -n "${api_pid:-}" ]; then kill "$api_pid" 2>/dev/null || true; fi
  docker compose -p "$project" --env-file /dev/null down --volumes
}
trap cleanup EXIT
trap 'exit 0' INT TERM
docker compose -p "$project" --env-file /dev/null up -d --wait postgres
sh checks/candidate-api.sh &
api_pid=$!

attempt=0
until curl --silent --fail --max-time 1 "$CAREERRADAR_API_BASE_URL/ready" >/dev/null; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 45 ] || ! kill -0 "$api_pid" 2>/dev/null; then
    printf 'Preview API failed to start. See the FastAPI output above.\n' >&2
    exit 1
  fi
  sleep 1
done

printf '\nCareerRadar dashboard: %s/en\n' "$CAREERRADAR_AUTH_FRONTEND_ORIGIN"
printf 'Career pipeline: %s/en/pipeline\n' "$CAREERRADAR_AUTH_FRONTEND_ORIGIN"
printf 'Choose Fixture candidate or Fixture administrator on the mock sign-in screen.\n'
printf 'This database contains disposable synthetic data. Press Ctrl+C to stop.\n\n'
(
  cd apps/frontend
  exec ./node_modules/.bin/next start --hostname 127.0.0.1 --port "$frontend_port"
) &
web_pid=$!
wait "$web_pid"
