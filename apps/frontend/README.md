# CareerRadar candidate experience

The frontend is an independent Node 24 and npm workspace in the CareerRadar monorepo. Use the committed `package-lock.json` and `npm ci`. The earlier pnpm proposal does not apply to this branch.

## Run the synthetic workspace

From the repository root, install the frontend dependencies and start Next.js on loopback.

```sh
cd apps/frontend
npm ci
CAREERRADAR_DATA_MODE=synthetic npm run dev
```

Visit [English](http://127.0.0.1:3000/en) or [Hebrew](http://127.0.0.1:3000/he). The explorer is at `/en/jobs` or `/he/jobs`. The admin workspace is disabled in this mode and displays an explicit local API unavailable message instead of fictional operational counts. Light and dark themes follow the system preference.

## Run with a local backend

From the repository root, sync the Python lockfile and provide `CAREERRADAR_TEST_DATABASE_URL` for a running, disposable PostgreSQL database on loopback. In one terminal run the API startup script. It migrates the database and loads the repository's synthetic fixture before serving FastAPI at `127.0.0.1:8181`.

```sh
uv sync --locked
sh checks/candidate-api.sh
```

In another terminal run the frontend in explicit backend and local-admin modes. Admin endpoints are disabled by default; opt-in is accepted only with a loopback PostgreSQL URL, loopback API clients and no forwarded proxy headers, and every operational query filters to sources marked synthetic. The Next server also serves the workspace only for loopback hostnames. Never expose this development setup to a public network. Network and response failures produce a retry state rather than switching data sources.

```sh
cd apps/frontend
CAREERRADAR_DATA_MODE=backend CAREERRADAR_API_BASE_URL=http://127.0.0.1:8181 CAREERRADAR_ADMIN_MODE=local npm run dev
```

The Next.js server validates the `/api/v1/intelligence` and `/api/v1/admin` response shapes using `lib/contracts.ts`. Search cards keep the backend canonical IDs. The detail URL carries the selected source posting ID and returns that posting's original link and publication date with the canonical discovery date. The preview API stays behind its existing opt-in setting. Postings and job descriptions remain synthetic. The admin API is read-only and does not return permission references, raw diagnostics, secrets, connection strings or provider responses. Registry edits, collection, and anomaly approvals remain CLI-only. The frontend displays description text and allows HTTPS application links without credentials.

## Quality checks

```sh
cd apps/frontend
npm run typecheck
npm run lint
npm run format:check
npm run test:component
npm run build
npx playwright install chromium
npm run test:e2e
npm audit --audit-level=moderate
```

From the repository root, `sh checks/candidate-stack.sh` creates a disposable PostgreSQL Compose database, then runs the desktop and mobile Playwright suite against the built fixture and real API modes. Install both lockfiles and Chromium first. The wrapper generates an ephemeral credential and removes its own Compose resources on exit. It uses database port 55435 by default. Supply `POSTGRES_PORT` for an unused alternate port. It uses ports 3101–3103 for Next.js and 8181 for FastAPI. Set `CAREERRADAR_SCREENSHOTS_DIR` to write captures to a local directory.

The separate frontend workflow uses `.node-version`, `npm ci`, and the npm lockfile. Backend CI retains the independent Python lockfile. The private demo has no real employers, admin actions or operational data. [The Phase 2.2 evaluation](https://github.com/erezn5/career-radar/blob/189e642a55f2aa6cf8306a6a5542b60d25e46c5e/docs/phase-2-2-quality.md) documents the unresolved relevance and duplicate-identity limitations.

## Account and sign-in

Guests can use the candidate dashboard and job explorer. The local backend
advertises whether sign-in is enabled. Its account API validates the session
and returns the current profile. The operations workspace also requires a
server-assigned administrator role.

Use the full-stack Playwright check for the mocked provider. Its authorization
screen runs on loopback and its token and signing-key responses stay in
memory. See the [Phase 3.3 authentication guide](../../docs/phase-3-3-authentication.md)
for origin settings, cookie behavior, and owner-approved provider setup.

## Personal workspace

The disposable full-stack check enables Saved Jobs, Applications and
Preferences and uses the mock identity provider. Start it from the repository
root with `sh checks/candidate-stack.sh`. To enable the workspace in a
separately configured local synthetic stack, set
`CAREERRADAR_PERSONAL_WORKSPACE_ENABLED=true` on FastAPI and
`CAREERRADAR_WORKSPACE_MODE=local` on Next.js alongside the existing local
authentication and synthetic preview settings.
