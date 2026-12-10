# Roadmap

| Sequence | Deliverable | Acceptance criteria |
| --- | --- | --- |
| 0 | Repository foundation | Fresh checkout syncs from the lockfile. PostgreSQL Compose service becomes healthy. An empty database upgrades with Alembic. CI runs formatting, lint, types, unit, contract, and PostgreSQL integration tests. Configuration and private CLI operations are documented. |
| 1A | Greenhouse end to end | Mock an official board response, collect twice, persist the same UUIDs without duplicate rows, and retrieve jobs through the API. Verify safe lifecycle transitions against PostgreSQL. Repeat against a verified real board with explicit permission in a disposable local database. |
| 1B | Lever and Ashby | Validate official schemas with deterministic fixtures. Verify bounded pagination and partial-page handling for Lever and listed-job filtering for Ashby. Source isolation, throttling, retries, and scheduling operate through the shared collector. |
| 1C | Comeet research | Identify documented access paths and applicable terms. Record authorization and identity requirements before implementation. |
| Later | Source expansion and application UX | Review official Israeli tech boards for permission, expand coverage with operational evidence, and scope the Next.js and TypeScript frontend independently. |
