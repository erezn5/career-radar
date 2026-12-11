# Phase 3.1 candidate experience acceptance

**GO for a private synthetic-data demonstration.** This decision covers the local workspace and its read-only candidate experience. Search quality acceptance, employer data approval, and production readiness remain separate gates.

## Remote review

| Phase | Requested head | Review | Backend tests |
| --- | --- | --- | ---: |
| 2.1 | `01840b16fe3e1013145f6863ed0c392f1f209896` | [Merged PR #1](https://github.com/erezn5/career-radar/pull/1) · [Actions](https://github.com/erezn5/career-radar/actions/runs/48738020301) | 92 in 6.73 s |
| 2.2 | `189e642a55f2aa6cf8306a6a5542b60d25e46c5e` | [Draft #4](https://github.com/erezn5/career-radar/pull/4) · [Actions](https://github.com/erezn5/career-radar/actions/runs/48741005019) | 96 in 6.75 s |
| 3.0 | `02473a9268f861cc3a3072fc5a5442dbcb30eac2` | [Draft #5](https://github.com/erezn5/career-radar/pull/5) · [Actions](https://github.com/erezn5/career-radar/actions/runs/48741008446) | 92 in 8.97 s |

The requested Phase 2.1 commit is already an ancestor of remote `main` at `b573fbd1ece0ee2e7b3a81d7c1daa5ab92eaffc8`. Its remote feature branch now ends at `2036ff9a089a667b7cf8691ce88dd6065e428fbd` after the stacked merges. A new draft for the original 2.1 head against `main` would have no diff. Drafts #4 and #5 compare the two exact authorized tips against `main` and isolate the backend quality and frontend changes. GitHub's `verify` and `dependency-audit` jobs succeeded for each listed run. Every audit covered 40 packages and reported no known vulnerabilities or adverse project statuses. These published revisions run backend CI. Phase 3.1 adds a separate frontend workflow locally.

## Local verification

| Check | Result |
| --- | --- |
| Phase 3.0 Playwright | 2 viewport scenarios passed at 1440 × 900 and 390 × 844 |
| Phase 3.1 component and contract suite | 9 passed |
| Phase 3.1 Playwright | 14 passed in 9.1 s across 7 desktop and 7 mobile runs |
| Browser tests using the real stack | 4 of the 14 passed against local PostgreSQL 17, FastAPI, and Next.js |
| Backend pytest with PostgreSQL | 93 passed in 10.12 s |
| Static checks | Strict TypeScript, ESLint, Prettier, Ruff and mypy passed. React Doctor reported 100/100 with no issues. |
| Build and dependency audit | Next.js production build passed. npm audit reported zero vulnerabilities. |

The full-stack runner created a disposable PostgreSQL database, migrated it, loaded synthetic fixtures, started FastAPI and Next.js, and removed the database on exit. The browser suite tested search, filtered results, cursor pagination, selected posting details, canonical identity across pages, and the explicit unavailable-backend state. Axe checks passed on the pages and states included in the suite. Happy-path browser monitoring found no console or hydration errors, failed requests, or horizontal overflow. These results cover Chromium and automated accessibility checks. Manual screen-reader and cross-browser verification remain outstanding.

Phase 3.0 has an English interface with naturally directed Hebrew posting titles. Full RTL navigation, dark styling, and job details were verified in Phase 3.1. The 24 browser screenshots include both viewport sizes, dashboard, results, detail, empty, failure, and operations states.

## Decisions and limitations

- Phase 3.1 starts from the exact Phase 3.0 foundation. It leaves ranking and canonical projection writes alone. Its read-only endpoints return the canonical discovery date and the selected posting's publication date and URL. The frontend validates response shapes and displays plain text descriptions.
- Synthesized dashboard numbers show fixture discoveries and monitored fixture companies. The operations workspace uses hardcoded examples and has no privileged actions or live metrics. Any real operations workspace requires authentication and authorization.
- Next.js uses the existing npm ecosystem under Node 24. The new workflow installs both lockfiles independently and runs frontend checks separately from the existing backend workflow. Remote execution for the Phase 3.1 workflow awaits publication authorization.
- The [Phase 2.2 report](https://github.com/erezn5/career-radar/blob/189e642a55f2aa6cf8306a6a5542b60d25e46c5e/docs/phase-2-2-quality.md) records the open false-split and relevance targets. Duplicate opportunities that already have distinct backend identities remain visible. Synthetic application links use reserved `.example` hosts.

[Startup and test instructions](../apps/frontend/README.md)
