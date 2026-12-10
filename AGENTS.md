# CareerRadar development

- Keep backend code in `apps/backend/careerradar`. Use `uv sync --locked` from the repository root.
- Run `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy`, and `uv run --locked pytest`. Set `CAREERRADAR_TEST_DATABASE_URL` to a disposable PostgreSQL database for integration tests.
- Use Alembic for every schema change. Keep lifecycle writes and events in the same transaction. Test concurrent, partial, and anomalous collections when changing snapshot handling.
- Mock provider HTTP in CI. Only run live smoke against an explicitly permitted board, using a disposable PostgreSQL database.
- Use provider-owned endpoint origins. Do not fetch provider-supplied URLs, log credentials or response bodies, or store unsanitized description HTML.
- Keep registry writes and collection triggers in the private CLI. Never check in live credentials or local database state.
