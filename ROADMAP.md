# Roadmap

| Sequence | Deliverable | Acceptance criteria |
| --- | --- | --- |
| 0 | Repository foundation | Fresh checkout syncs from the lockfile. PostgreSQL Compose service becomes healthy. An empty database upgrades with Alembic. CI runs formatting, lint, types, unit, contract, and PostgreSQL integration tests. Configuration and private CLI operations are documented. |
| 1A | Greenhouse end to end | Mock an official board response, collect twice, persist the same UUIDs without duplicate rows, and retrieve jobs through the API. Verify safe lifecycle transitions against PostgreSQL. Repeat against a verified real board with explicit permission in a disposable local database. |
| 1B | Lever and Ashby | Validate official schemas with deterministic fixtures. Verify bounded pagination and partial-page handling for Lever and listed-job filtering for Ashby. Source isolation, throttling, retries, and scheduling operate through the shared collector. |
| 1C | Comeet research | Identify documented access paths and applicable terms. Record authorization and identity requirements before implementation. |
| Later | Source expansion and application UX | Review official Israeli tech boards for permission, expand coverage with operational evidence, and scope the Next.js and TypeScript frontend independently. |

## Phase 1.1 acceptance gates

| Gate | Status | Exit criteria |
| --- | --- | --- |
| Engineering and database hardening | Verified locally | Independent review, deterministic transport and recovery tests, migration verification, and the Linux dependency advisory scan pass. |
| Remote CI | Pending publication approval | Owner approves publication of the hardening commit to the configured remote. GitHub runs the deterministic checks and advisory scan for the initial commit. |
| Live ATS acceptance | Blocked on approved sources | Record the provider, exact board, automated-read authorization, and temporary retention conditions. Complete two successful snapshots and verify PostgreSQL identity, API rows, run history, and lifecycle events for each approved Greenhouse, Lever, or Ashby source. |
| Controlled Israeli pilot | Blocked on individual acceptance and owner approval | Register up to 10 approved employers after live checks pass. Run a 24-hour scheduled soak after separate owner approval. |
| Phase 2 | No-go | Review live acceptance and pilot evidence before opening product-development work. |

For the pilot, derive success, completeness, per-source latency, discoveries, updates, closures, and anomalies from run and event records. Measure duplicate groups from source-scoped posting keys. Sample worker RSS and CPU during scheduled batches and record restarts, abandoned runs, and missed cycles. Retain pilot evidence according to each source approval.
