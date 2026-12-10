# Architecture

CareerRadar is a Python 3.13 monorepo. FastAPI serves read-only queries. A separate CLI or interval worker collects jobs and writes to PostgreSQL. The backend package is under `apps/backend`, with room for a future Next.js and TypeScript application under `apps`. PostgreSQL provides the registry, current job state, and history. Alembic owns schema changes.

## Collection flow

1. An operator registers a company and a permission-reviewed board. A source stores a provider, board key, region, and permission reference. Each provider constructs its own HTTPS endpoint from a validated board key and a fixed origin.
2. The collector opens a run for each enabled source and captures its current revision. An asyncio semaphore limits concurrent sources. HTTP requests share a per-provider limiter within the process, with bounded timeouts, retries, jitter, and response size.
3. Adapters implement `async collect(source: SourceSpec, http: ProviderHttp) -> CollectionResult`. Results carry normalized postings, a `complete`, `partial`, or `failed` verdict, and diagnostic codes. The result is complete only after all applicable pages and rows have passed validation. A partial result may contain individually verified jobs. An unexpected envelope, inconsistent count, invalid row, or ambiguous page sequence cannot supply absence evidence.
4. Persistence locks the source row and checks its captured revision. Concurrent attempts based on the same revision cannot both advance the lifecycle. Job writes, events, accepted count, revision, and run completion commit together. Runs interrupted before the commit expire and are recorded as abandoned on the next collection.
5. The read API exposes stable job UUIDs and paginated company, job, and run data. The source registry stores authorization references privately. Structured logs include run IDs, error types, and diagnostic codes.

## PostgreSQL schema

| Table | Identity and integrity | Key data |
| --- | --- | --- |
| `companies` | UUID and unique slug | Name and creation time |
| `career_sources` | UUID and unique provider, region, and board key | Company FK, permission reference, enabled flag, last accepted count, revision |
| `jobs` | Stable UUID and unique source FK plus external posting ID | Title, locations, sanitized description, posting URL, publication date, observation timestamps, lifecycle state, consecutive accepted misses |
| `collection_runs` | UUID and source FK | Trigger, start and expiration times, finish time, outcome, completeness, observed count, anomaly flag, diagnostic codes |
| `job_events` | Numeric ID, job and run FKs, unique job/run/event type | Event type, timestamp, and prior field values for updates |

Dates are timezone-aware and stored as PostgreSQL timestamptz. A job UUID identifies a provider posting throughout changes and reopening. Repeated copies of a posting within a source are folded by external ID. Conflicting copies disqualify the snapshot for absence tracking. Distinct source identities are preserved because two listings with the same title or employer can have different applications and lifecycles.

## Lifecycle

A first positive observation creates a `new` job and a discovery event. A subsequent positive observation makes it `active`. Changes write an update event with prior values. Verified appearances reset the miss count, restore stale jobs, and reopen closed jobs under their original ID. `first_seen_at` records discovery, `last_seen_at` and `last_verified_at` reflect individually validated sightings, and `source_published_at` is set only from a publication field.

The first accepted absence marks a job `suspected_stale`. The default second accepted absence closes it. Failures, incomplete results, superseded runs, and anomalous snapshots cannot advance absence counters. The guard compares both the accepted source count and the proportion of currently open jobs missing in the new snapshot. A nonempty board becoming empty always triggers the guard. The baseline stays in place during anomalies, so repetition alone cannot clear the guard. Persistent bulk changes require operator review.

## Provider contracts and risks

- Greenhouse lists all board posts in one response. Compare the row count to `meta.total` and use the post ID. The list does not guarantee a publication time. [Greenhouse Job Board API](https://docs.greenhouse.io/job-board)
- Lever lists postings by offset and limit on separate global and EU origins. Fetch through an empty page, advancing by the returned page size to accommodate server-side limits. The public API offers no snapshot cursor, so repeated IDs and bounded pagination protect against visible drift, with absence confirmation mitigating quiet drift. [Lever Postings API](https://github.com/lever/postings-api)
- Ashby exposes a single versioned board response. Include only listed jobs and derive stable IDs from the hosted job URL when the response provides no dedicated posting ID. A changed URL shape is an adapter contract issue. [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api)
- Comeet is under investigation. Spark Hire Recruit documents a Careers API with organization-configured UID and token and a separate Job Board partner API. Verify written authorization and the applicable agreement for third-party collection before implementing an adapter. [Careers API](https://developers.comeet.com/reference/careers-api-overview), [API terms](https://recruit-support.sparkhire.com/hc/en-us/articles/40045047401371-Terms-of-Use-for-Comeet-API)

The core risks are source permission and terms, silent truncation, provider throttling, and false closures. Review permission per board. Use exact HTTPS origins, disable redirects and environment proxies, and never fetch a job link or URL supplied in a response. Sanitize HTML before storage with an allowlist that excludes images, scripts, styles, and embedded content. Serve the API bound to localhost by default. Readiness checks database connectivity and the expected migration revision. Operate one scheduler per installation to keep provider rate limits predictable. Overlapping manual runs remain safe for persistence, with independent per-process HTTP budgets.
