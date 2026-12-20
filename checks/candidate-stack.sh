#!/bin/sh
set -eu
project="careerradar-candidate-$$"
export POSTGRES_PORT="${POSTGRES_PORT:-55435}"
# The temporary Compose database and the test connection always use the same generated secret.
POSTGRES_PASSWORD=$(openssl rand -hex 24)
export POSTGRES_PASSWORD
export CAREERRADAR_TEST_DATABASE_URL="postgresql+psycopg://careerradar:${POSTGRES_PASSWORD}@127.0.0.1:${POSTGRES_PORT}/careerradar"
cleanup() { docker compose -p "$project" --env-file /dev/null down --volumes; }
trap cleanup EXIT
trap 'exit 1' INT TERM
docker compose -p "$project" --env-file /dev/null up -d --wait postgres
npm --prefix apps/frontend run build
npm --prefix apps/frontend run test:e2e -- "$@"
