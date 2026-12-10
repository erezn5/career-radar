# CareerRadar

CareerRadar collects public postings from approved Greenhouse, Lever, and Ashby career boards. It stores posting history in PostgreSQL and serves a read-only FastAPI API.

## Set up Python

Install [Python 3.13](https://www.python.org/downloads/) and Docker Compose. On macOS or Linux, run these commands from the repository root.

```sh
python3.13 --version
python3.13 -m venv .venv
source .venv/bin/activate
python --version
python -m pip install -r requirements.txt
python -m pip install --no-deps -e .
```

Point your editor at `.venv/bin/python` and use `deactivate` to leave the environment. On Windows PowerShell, use `py -3.13 -m venv .venv`, activate with `.\.venv\Scripts\Activate.ps1`. The interpreter is `.venv\Scripts\python.exe`.

You can also use [uv](https://docs.astral.sh/uv/) to create the environment and install dependencies in one command.

```sh
uv sync --locked
```

The pip workflow installs the backend and its direct runtime requirements. Use the uv workflow for development tools and the fully locked dependency graph. Keep the runtime pins in `requirements.txt` aligned with `uv.lock` when updating dependencies.

## Start PostgreSQL and the API

```sh
cp .env.example .env
```

Set `POSTGRES_PASSWORD` to a random URL-safe value in `.env`. Set `CAREERRADAR_DATABASE_URL` to `postgresql+psycopg://careerradar:<password>@127.0.0.1:5432/careerradar` using the same password and port. In managed environments, inject the database URL as a secret environment variable. For a separate Postgres installation, set the URL directly and skip the Compose command.

```sh
docker compose up -d --wait postgres
alembic upgrade head
careerradar serve
```

Run these commands from the activated environment or prefix Python commands with `uv run --locked`. The API listens on `127.0.0.1:8000`, with OpenAPI documentation at `/docs`.

| Endpoint | Parameters |
| --- | --- |
| `GET /health` | Process liveness |
| `GET /ready` | Database connectivity and migration revision |
| `GET /api/v1/companies` | `limit`, `offset` |
| `GET /api/v1/jobs` | `company` slug, `location` substring, `provider`, `status`, `discovered_from` and `discovered_through` as inclusive UTC dates, `limit`, `offset` |
| `GET /api/v1/jobs/{job_id}` | Job UUID. Returns sanitized description HTML. |
| `GET /api/v1/collection-runs` | `company` slug, `provider`, `status`, `limit`, `offset` |

List responses expose `items`, `limit`, `offset`, and `has_more`. Job status values are `new`, `active`, `suspected_stale`, and `closed`.

## Register and collect

Use a company-owned board approved for this use. Record a non-secret permission reference for the board. Job URLs are returned to clients and are never used as collection destinations.

```sh
careerradar add-company employer 'Employer Name'
careerradar add-source employer greenhouse BOARD_TOKEN --permission-reference APPROVAL_ID
careerradar collect --source-id SOURCE_UUID
```

The source command prints `SOURCE_UUID`. Omit that filter to collect from every enabled source. For a European Lever board pass `--region eu`. Run `careerradar schedule` in a separate process to collect at startup and then at the configured interval after each batch. Configuration defaults and rate limits are in [.env.example](.env.example). Use one scheduled worker per installation. Review `unexpected_job_drop` warnings against the source when a count drop persists.

## Verify

Install the development tools with `uv sync --locked` before running these checks.

```sh
ruff check .
ruff format --check .
mypy
pytest
```

Set `CAREERRADAR_TEST_DATABASE_URL` to a disposable PostgreSQL database to include integration tests. The tests use a temporary schema per case and mock every provider request. See [architecture](ARCHITECTURE.md), [product requirements](PRD.md), and [roadmap](ROADMAP.md).

### Optional live Greenhouse smoke test

Use an explicitly permitted official board and an empty, disposable local database. Set `CAREERRADAR_DATABASE_URL` to that database, then run the migration and smoke check.

```sh
alembic upgrade head
python checks/live_greenhouse.py BOARD_TOKEN --permission-reference APPROVAL_ID
```

The check performs two live collections and verifies stable job UUIDs, storage, and API retrieval. Its output contains counts only. The test database retains postings for local inspection until you discard it.
