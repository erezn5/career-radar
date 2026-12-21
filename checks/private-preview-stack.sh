#!/bin/sh
set -eu
: "${CAREERRADAR_TEST_DATABASE_URL:?Use disposable local PostgreSQL}"
cd "$(dirname "$0")/.."

test_dir=$(mktemp -d)
export CAREERRADAR_TEST_TLS_KEY="$test_dir/key.pem"
export CAREERRADAR_TEST_TLS_CERT="$test_dir/cert.pem"
export NODE_EXTRA_CA_CERTS="$CAREERRADAR_TEST_TLS_CERT"
export CAREERRADAR_PRIVATE_PREVIEW_ENABLED=true
export CAREERRADAR_AUTH_ENABLED=true
export CAREERRADAR_JOB_INTELLIGENCE_ENABLED=true
export CAREERRADAR_PERSONAL_WORKSPACE_ENABLED=true
export CAREERRADAR_PREVIEW_GOOGLE_EMAIL=owner@example.test
export CAREERRADAR_AUTH_GOOGLE_CLIENT_ID=fixture-client
export CAREERRADAR_AUTH_GOOGLE_CLIENT_SECRET=fixture-secret
export CAREERRADAR_PREVIEW_SERVICE_TOKEN=playwright-preview-fixture-token-not-a-secret
export CAREERRADAR_AUTH_API_ORIGIN=https://127.0.0.1:3112
export CAREERRADAR_AUTH_FRONTEND_ORIGIN="$CAREERRADAR_AUTH_API_ORIGIN"
export CAREERRADAR_PREVIEW_ORIGIN="$CAREERRADAR_AUTH_API_ORIGIN"
export CAREERRADAR_API_BASE_URL=https://127.0.0.1:8186
export CAREERRADAR_WORKSPACE_MODE=private-preview

cat > "$test_dir/openssl.cnf" <<'SSL'
[req]
distinguished_name=subject
x509_extensions=extensions
prompt=no
[subject]
CN=127.0.0.1
[extensions]
subjectAltName=IP:127.0.0.1
SSL
openssl req -newkey rsa:2048 -nodes -x509 -days 1 -config "$test_dir/openssl.cnf" \
  -keyout "$CAREERRADAR_TEST_TLS_KEY" -out "$CAREERRADAR_TEST_TLS_CERT" >/dev/null 2>&1

uv run --locked python -m checks.private_preview_test_api &
api_pid=$!
web_pid=
trap 'kill "$api_pid" ${web_pid:+"$web_pid"} 2>/dev/null || true' EXIT INT TERM
cd apps/frontend
node tests/https-preview-server.mjs &
web_pid=$!
wait "$web_pid"
