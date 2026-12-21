# CareerRadar

CareerRadar supports importing postings from approved Greenhouse, Lever, and Ashby career boards. The local app lets candidates discover jobs, manage a career pipeline, and review synthetic recommendations.

## Run the complete app locally

Install Python 3.13, [uv](https://docs.astral.sh/uv/), Node.js 24, and Docker
with Compose. Start Docker, then run this from the repository root on macOS,
Linux, or WSL.

```sh
sh checks/local-preview.sh
```

Open [CareerRadar](http://127.0.0.1:3123/en) or go straight to
[My Career Pipeline](http://127.0.0.1:3123/en/pipeline). Browse as a guest,
or choose “Continue with Google” followed by **Fixture candidate** on the
local mock identity screen. The fixture candidate has a populated pipeline
and career profile. Choose **Fixture administrator** to inspect the read-only
[operations dashboard](http://127.0.0.1:3123/en/admin).

The launcher installs locked dependencies, builds Next.js, applies the
PostgreSQL migrations, and loads synthetic fixtures. It binds to loopback
and uses mocked identity-provider requests. Recommendations are explicitly
enabled for this preview. Ctrl+C stops the services and removes the preview's
disposable database. Use fixture data only. If the default ports are in use,
set `CAREERRADAR_PREVIEW_PORT`, `CAREERRADAR_TEST_API_PORT`, or
`POSTGRES_PORT` before running the launcher.

For the invite-only Vercel, Render and Neon environment, see the
[private preview deployment runbook](docs/private-cloud-preview-runbook.md).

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
```

The source command prints `SOURCE_UUID` and registers the source disabled.
For a European Lever board pass `--region eu`. During Phase 5.0.1, the generic
`collect` and `schedule` commands fail closed. The approval process below is
the manual path for a board contract check. Review `unexpected_job_drop`
warnings with the employer before authorizing a lower baseline. Use the
private CLI with the latest complete anomalous run and independently
verified, non-secret review evidence.

```sh
careerradar approve-recovery REVIEWED_RUN_UUID --operator OPERATOR_ID --review-reference REVIEW_ID
```

The approval expires after 24 hours. A fresh complete snapshot must match the reviewed posting IDs. The recovery run marks missing jobs stale and restarts their missed observations. A later reliable run can then close them.

## Verify

Install the development tools with `uv sync --locked` before running these checks.

```sh
ruff check .
ruff format --check .
mypy
pytest
uv audit --locked --python-version 3.13 --python-platform x86_64-unknown-linux-gnu
```

Set `CAREERRADAR_TEST_DATABASE_URL` to a disposable PostgreSQL database to include integration tests. The tests use a temporary schema per case and mock every provider request. See [architecture](ARCHITECTURE.md), [product requirements](PRD.md), and [roadmap](ROADMAP.md).

### Explicitly approved live acceptance

After board-specific owner approval, provision an empty, disposable local
database and separate restricted login role with the same name beginning
`careerradar_pilot_`. Use a dedicated loopback PostgreSQL instance or restrict
database access for the pilot role to its own database. Set
`CAREERRADAR_DATABASE_URL` to its explicit loopback address, port, credentials,
and database name with no query options. Keep product previews off. The
product API refuses a reserved pilot database, and the harness verifies
readback in-process without a listener.

In a private directory, create the approval JSON described in the
[pilot runbook](docs/phase-5-0-1-source-readiness.md#manual-contract-runbook).
Set `CAREERRADAR_LIVE_PILOT_APPROVAL_FILE` to that path and
`CAREERRADAR_LIVE_PILOT_ENABLED=true` for the isolated process. The destination,
board, region, request budget, interval, and dates must match the agreed
scope for two automated GET snapshots and temporary full-board storage.

```sh
alembic upgrade head
python checks/live_ats.py greenhouse BOARD_KEY --permission-reference APPROVAL_ID
```

Use `lever --region eu` for a European Lever board. The check reports timing,
observed and stored counts, inserts, updates, duplicate groups, lifecycle
events, and diagnostic codes. Retain only approved, sanitized technical
evidence in the ignored `live-results/` directory. Verify the approved cleanup
before its deadline. See the [live contract policy](ARCHITECTURE.md#live-provider-contract-policy).
