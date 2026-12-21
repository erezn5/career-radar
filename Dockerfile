FROM ghcr.io/astral-sh/uv:0.13.14@sha256:c27ad011934a5ce853963fef628d402706dac38f6621bf9ccdae416e8fb225e8 AS uv
FROM python:3.13-slim@sha256:608ead88b4be5e5f73e861b3fc7cc07076c9565a907051140a252e4d7be36534

COPY --from=uv /uv /bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PATH="/app/.venv/bin:${PATH}"
RUN test -s /etc/ssl/certs/ca-certificates.crt

COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY apps/backend/careerradar apps/backend/careerradar
RUN uv sync --locked --no-dev --no-editable
USER 10001:10001
CMD ["sh", "-ec", "test \"$CAREERRADAR_PRIVATE_PREVIEW_ENABLED\" = true; exec uvicorn careerradar.api:app --host 0.0.0.0 --port \"${PORT:-8000}\" --no-access-log --no-proxy-headers"]
