# CareerRadar development

- Keep backend code in `apps/backend/careerradar`. Use `uv sync --locked` from the repository root.
- Run `uv run --locked ruff check .`, `uv run --locked ruff format --check .`, `uv run --locked mypy`, and `uv run --locked pytest`. Set `CAREERRADAR_TEST_DATABASE_URL` to a disposable PostgreSQL database for integration tests.
- Use Alembic for every schema change. Keep lifecycle writes and events in the same transaction. Test concurrent, partial, and anomalous collections when changing snapshot handling.
- Mock provider HTTP in CI. Only run live smoke against an explicitly permitted board, using a disposable PostgreSQL database.
- Use provider-owned endpoint origins. Do not fetch provider-supplied URLs, log credentials or response bodies, or store unsanitized description HTML.
- Keep registry writes and collection triggers in the private CLI. Never check in live credentials or local database state.

## Autonomous integration policy

- Use trunk-based development: synchronize with `main`, use short-lived feature branches, and integrate each accepted milestone before starting dependent work.
- Never push implementation commits directly to `main`, force-push, bypass branch protection, or weaken required safeguards.
- For every change, run applicable local checks, open a pull request to `main`, conduct a separate review pass, and verify all required remote checks and the exact merge result against current `main`.
- Merge a pull request only when requirements are met, backend/frontend contracts and migrations are verified where applicable, security/dependency checks pass, no critical/high findings remain, acceptance limits are documented, and CI is green. A green pipeline alone is insufficient.
- After merging, verify the resulting `main` SHA and post-merge CI. Stop dependent development if `main` is unhealthy and prepare a corrective or revert pull request.
- Preserve synthetic-only or experimental functionality behind explicit opt-in. Engineering integration does not grant live-source, commercial-use, or production approval.
- Owner approval remains required before public production deployments, live ATS collection or employer onboarding, commercial acquisition or redistribution, destructive database operations, credential/external-account changes, paid services, or changes to branch protection.

## Independent acceptance gates

- **Engineering readiness:** deterministic implementation, migration, security, API contract, and CI checks pass.
- **Search quality:** separate evaluation acceptance with documented corpus, metrics, and limitations.
- **Live data:** board-specific authorization for automated requests, storage, cadence, and retention, followed by scoped live acceptance.
- **Commercial use:** documented rights for acquisition, retention, display, and redistribution for every source and intended use.
- **Production readiness:** operational/security review, accepted data rights and live-source evidence, healthy CI, and explicit owner deployment approval.

Passing one gate does not imply passing another. Synthetic-data engineering may continue while live, commercial, search-quality, or production gates remain open.

## Engineering and product principles

- Keep it simple (KISS) and build for current needs (YAGNI). Apply SOLID and DRY where they make code easier to change and understand. Reuse existing components and avoid abstractions and dependencies without a clear purpose.
- Deliver working functionality and immediate user value first, then refine the visuals. A user should understand the feature and its next action without consulting documentation.
- Keep navigation intuitive and interactions few. Choose useful defaults and disclose advanced controls when they are relevant.
- Build accessibility, responsive layouts, and English LTR and Hebrew RTL support into each user-facing feature.
