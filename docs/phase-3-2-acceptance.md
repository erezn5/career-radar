# Phase 3.2 local acceptance

## Scope

The local admin workspace reads the existing PostgreSQL records and is restricted to opted-in local development with synthetic source records. It adds no schema migration and exposes only GET endpoints. Registry changes, collection, and anomaly decisions remain in the private CLI. This engineering acceptance does not authorize live collection, commercial use, or production deployment.

## Verification

Executed locally against disposable PostgreSQL and synthetic fixtures on 2026-12-11:

| Check | Result |
| --- | --- |
| Backend contract, integration, unit, and migration suite | 99 passed |
| Migration tests | 3 passed; no schema migration added for Phase 3.2 |
| Frontend component tests | 9 passed |
| Full-stack Playwright desktop/mobile scenarios | 16 passed, 0 failed |
| Playwright accessibility assertions | Passed in the full-stack suite |
| TypeScript strict check | Passed |
| ESLint | Passed with zero warnings |
| Prettier check | Passed |
| Next.js production build | Passed |
| Ruff lint | Passed |
| Ruff format check | Passed (69 files) |
| Strict mypy | Passed (42 source files) |
| npm dependency audit | 0 vulnerabilities |

The full-stack run started disposable PostgreSQL, FastAPI, and Next.js, seeded only synthetic records, and removed the disposable stack after the run. The browser suite covered admin overview, registry/source/run filtering, English and Hebrew navigation, desktop and mobile layouts, explicit backend failure without synthetic fallback, and accessibility checks. Screenshots: [English desktop](screenshots/phase-3-2/admin-desktop-en.png) (1440 × 900) and [Hebrew mobile](screenshots/phase-3-2/admin-mobile-he.png) (390 × 844).

The first attempt to run the backend suite used a closed local port; all database-backed tests failed during PostgreSQL fixture setup. The suite was rerun against the healthy disposable Phase 3.2 PostgreSQL container and passed 99/99. No test assertions were skipped or weakened.

## Metric semantics

Admin metrics cover records attached to synthetic sources. Active counts include `new` and `active`; suspected stale and closed are separate. Attempt rates use terminal provider attempts started within the previous seven days (`succeeded`, `partial`, `failed`, or `anomalous`); success requires both `succeeded` and `complete`. Superseded, abandoned, and in-flight runs are excluded. A source is stale when it is enabled and has no successful complete snapshot within 24 hours. Missing-field counts measure blank stored values. Canonical counts use current unended memberships. Duplicate-review counts, search evaluations, and blocked lifecycle-change counts are returned as unavailable because they are not persisted.

Permission status indicates only the presence of a permission reference; its contents are never returned and presence is not proof of authorization. Provider endpoints are not probed for system health.

## Security boundary

Operational routes are disabled by default. Enablement additionally requires a loopback PostgreSQL URL, a direct loopback request, and no forwarding headers. Next.js requires explicit local admin mode and a loopback host. All admin queries filter to synthetic sources. There are no unauthenticated admin write operations, raw exception payloads, credentials, permission-reference contents, or provider response bodies in the admin responses. This is a local-development boundary, not authentication or RBAC.

## Remaining acceptance gates

## Remote integration

- PR [#10](https://github.com/erezn5/career-radar/pull/10) merged as `9894b9f9d9210949c30f97d27beafa787c70d504`.
- Feature commit `b2cf50f528ea21ea317d06bddb1344d9e4c5f0cd`: [Backend CI run 48782689015](https://github.com/erezn5/career-radar/actions/runs/48782689015) passed `verify` and `dependency-audit`; [Frontend CI run 48782689014](https://github.com/erezn5/career-radar/actions/runs/48782689014) passed `frontend` and `full-stack` and uploaded Playwright evidence artifacts.
- Post-merge main: [Backend CI run 48784198525](https://github.com/erezn5/career-radar/actions/runs/48784198525) passed `verify` and `dependency-audit`; [Frontend CI run 48784198589](https://github.com/erezn5/career-radar/actions/runs/48784198589) passed `frontend` and `full-stack` and uploaded Playwright evidence artifacts.
- The fetched `origin/main` SHA is `9894b9f9d9210949c30f97d27beafa787c70d504`.
- GitHub returned 404 for `GET /branches/main/protection`, and the repository rulesets endpoint returned zero rulesets. No branch protection enforcement is configured. No protection setting was changed.

Live provider authorization, search-quality thresholds, commercial data rights, authentication/RBAC, and production readiness remain separate gates. Phase 3.2 engineering acceptance does not authorize live collection or production use.
