# Architecture

CareerRadar is a Python 3.13 monorepo. FastAPI serves read-only queries. A separate CLI or interval worker collects jobs and writes to PostgreSQL. The backend package is under `apps/backend`, with room for a future Next.js and TypeScript application under `apps`. PostgreSQL provides the registry, current job state, and history. Alembic owns schema changes.

## Collection flow

At Checkpoint 5.0.1 the supported execution path for real data is the
default-off manual contract harness with board-specific approval. The regular
collection and scheduler commands fail closed. The harness keeps data in a
dedicated local PostgreSQL database and verifies API readback in-process.
The following flow describes the existing collector and lifecycle logic.
[Pilot readiness and authorization](docs/phase-5-0-1-source-readiness.md)

1. An operator registers a company and a permission-reviewed board. A source stores a provider, board key, region, and permission reference. Each provider constructs its own HTTPS endpoint from a validated board key and a fixed origin.
2. The collector opens a run for each enabled source and captures its current revision. An asyncio semaphore limits concurrent sources. HTTP requests share a per-provider limiter within the process, with bounded timeouts, retries, jitter, and response size.
3. Adapters implement `async collect(source: SourceSpec, http: ProviderHttp) -> CollectionResult`. Results carry normalized postings, a `complete`, `partial`, or `failed` verdict, and diagnostic codes. The result is complete only after all applicable pages and rows have passed validation. A partial result may contain individually verified jobs. An unexpected envelope, inconsistent count, invalid row, or ambiguous page sequence cannot supply absence evidence.
4. Persistence locks the source row and checks its captured revision. Concurrent attempts based on the same revision cannot both advance the lifecycle. Job writes, events, accepted count, revision, and run completion commit together. Runs interrupted before the commit expire and are recorded as abandoned on the next collection.
5. The read API exposes stable job UUIDs and paginated company, job, and run data. The source registry stores authorization references privately. Structured logs include run IDs, error types, and diagnostic codes. The public API derives coarse diagnostic categories from run status and excludes raw diagnostic records, approvals, and permission references.

## PostgreSQL schema

| Table | Identity and integrity | Key data |
| --- | --- | --- |
| `companies` | UUID and unique slug | Name and creation time |
| `career_sources` | UUID and unique provider, region, and board key | Company FK, permission reference, enabled flag, last accepted count, revision |
| `jobs` | Stable UUID and unique source FK plus external posting ID | Title, locations, sanitized description, posting URL, publication date, observation timestamps, lifecycle state, consecutive accepted misses |
| `collection_runs` | UUID and source FK, unique applied revision per source | Trigger, timing, outcome, completeness, observed count, private diagnostic codes, anomaly flag, and posting ID digest for applied complete snapshots |
| `recovery_approvals` | Reviewed run FK and unique applying run FK | Operator identity as entered in the private CLI, review reference, approval time, expiration, and applying run |
| `job_events` | Numeric ID, job and run FKs, unique job/run/event type | Event type, timestamp, and prior field values for updates |

Dates are timezone-aware and stored as PostgreSQL timestamptz. A job UUID identifies a provider posting throughout changes and reopening. Repeated copies of a posting within a source are folded by external ID. Conflicting copies are discarded, and any duplicate disqualifies the snapshot for absence tracking. Distinct source identities are preserved because two listings with the same title or employer can have different applications and lifecycles.

## Lifecycle

A first positive observation creates a `new` job and a discovery event. A subsequent positive observation makes it `active`. Changes write an update event with prior values. Verified appearances reset the miss count, restore stale jobs, and reopen closed jobs under their original ID. `first_seen_at` records discovery, `last_seen_at` and `last_verified_at` reflect individually validated sightings, and `source_published_at` is set only from a publication field.

The first accepted absence marks a job `suspected_stale`. The default second accepted absence closes it. Failures, incomplete results, superseded runs, and anomalous snapshots cannot advance absence counters. The guard compares both the accepted source count and the proportion of open jobs without an accepted miss that disappear in the new snapshot. A nonempty board becoming empty always triggers the guard. The baseline stays in place during anomalies, so repetition alone cannot clear the guard. Persistent bulk changes require operator review.

### Approved anomaly recovery

The private CLI can record an approval for the latest applied, complete anomalous run. The operator records their identity and a non-secret reference to independent evidence, such as confirmation from the employer. An approval is valid for 24 hours, and is tied to the source revision and SHA-256 digest of the sorted posting IDs. The next matching complete snapshot must have started after approval. If an intervening partial run applies its verified positives, the source revision advances and the approval becomes stale. A failed run cannot establish a baseline or advance the revision.

The matching run replaces the accepted count and restarts missing jobs at one accepted miss, including jobs previously suspected stale. It cannot close jobs. A later complete, non-anomalous snapshot supplies the next absence. Previously accepted misses are excluded from the inventory-drop comparison so a verified new baseline can advance them. A new disproportionate loss is still guarded. The approval, applying run, job events, count and revision changes are linked in PostgreSQL. The operator identity is recorded by the CLI, which runs under local OS and database access controls.

## Provider contracts and risks

- Greenhouse lists all board posts in one response. Compare the raw row count to `meta.total`, exclude explicitly identified prospect posts, and use the post ID. The list does not guarantee a publication time. [Greenhouse Job Board API](https://docs.greenhouse.io/job-board)
- Lever lists postings by offset and limit on separate global and EU origins. Fetch through an empty page, advancing by the returned page size to accommodate server-side limits. The public API offers no snapshot cursor, so repeated IDs and bounded pagination protect against visible drift, with absence confirmation mitigating quiet drift. [Lever Postings API](https://github.com/lever/postings-api)
- Ashby exposes a single versioned board response. Include only listed jobs and derive stable IDs from the hosted job URL when the response provides no dedicated posting ID. A changed URL shape is an adapter contract issue. [Ashby Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api)
- Comeet is under investigation. Spark Hire Recruit documents a Careers API with organization-configured UID and token and a separate Job Board partner API. Verify written authorization and the applicable agreement for third-party collection before implementing an adapter. [Careers API](https://developers.comeet.com/reference/careers-api-overview), [API terms](https://recruit-support.sparkhire.com/hc/en-us/articles/40045047401371-Terms-of-Use-for-Comeet-API)

The core risks are source permission and terms, silent truncation, provider throttling, and false closures. Review permission per board. Use exact HTTPS origins, disable redirects and environment proxies, and never fetch a job link or URL supplied in a response. Sanitize HTML before storage with an allowlist that excludes images, scripts, styles, and embedded content. Serve the API bound to localhost by default. Readiness checks database connectivity and the expected migration revision. Operate one scheduler per installation to keep provider rate limits predictable. Overlapping manual runs remain safe for persistence, with independent per-process HTTP budgets.

## Source authorization evidence

Board registration requires an approval reference specific to the employer, board, and intended use. Record collection cadence, data fields, retention and deletion conditions, and any separate publication rights. Public listing access alone supplies no evidence of commercial redistribution rights.

| Provider | Access and automated collection | Storage and redistribution | Rate guidance and open questions |
| --- | --- | --- | --- |
| Greenhouse | Public Job Board API GET uses a board key without API credentials. The documentation describes an organization's own careers integration. Greenhouse's published customer agreement places restrictions on the use of its services. | The public API documentation supplies no general independent retention or redistribution grant. Confirm board-specific permission, intended usage, and the applicable agreement. | GET requests may be rate limited for security or traffic. A numeric Job Board GET quota is unconfirmed. [Job Board API](https://docs.greenhouse.io/job-board#authentication), [customer agreement](https://www.greenhouse.com/master-subscription-agreement) |
| Lever | Public Global and EU Postings API GET uses a site key. The provider's documentation expressly allows third-party scraping of published jobs. Its separate customer service terms restrict direct-competitor access and benchmarking. | The published-post scraping statement supplies no express archival or commercial republication grant. Confirm employer permission and any applicable terms covering retention, display, and delisting. | The public docs' explicit 429 warning concerns application POST. A numeric public GET quota is unconfirmed. [Postings API](https://github.com/lever/postings-api), [customer terms](https://www.lever.co/legal/terms-of-service) |
| Ashby | Public board GET uses the employer's board name. Its public documentation is for the employer's own careers page and distinguishes listed posts from link-only posts. A dedicated, provisioned partner feed supports automated ingestion for employer opt-ins. | The public board guide supplies no general retention or commercial redistribution grant. The approved partner and employer terms determine retention and display scope. | A numeric public GET quota is unconfirmed. Dedicated feeds are refreshed hourly, which describes freshness. [Public API](https://developers.ashbyhq.com/docs/public-job-posting-api), [partner feeds](https://developers.ashbyhq.com/docs/dedicated-partner-job-feeds), [customer terms](https://www.ashbyhq.com/resources/terms) |
| Comeet / Spark Hire Recruit | The Careers API uses an organization UID and token. The separate Job Board API uses a provisioned partner feed for employer-selected postings. The API and customer terms limit use to the authorized integration and compatible documented purposes. | Retention and transfers require applicable agreements and organization permissions. The Job Board partner flow covers approved publishing of selected positions. Review retention, removal, deletion, and display terms for CareerRadar. | Careers API uses IP throttling. Job Board partners are expected to reconcile up to every 24 hours. Confirm quotas and partner terms before adding a provider. [Careers API](https://developers.comeet.com/reference/careers-api-overview), [Job Board API](https://developers.comeet.com/reference/job-board-api-overview), [API terms](https://recruit-support.sparkhire.com/hc/en-us/articles/40045047401371-Terms-of-Use-for-Comeet-API), [customer terms](https://recruit-support.sparkhire.com/hc/en-us/articles/40045111716123-Terms-of-Service) |

## Live provider contract policy

Official demo documentation can establish a published route or intended SDK use. Record evidence for automated reads and temporary database storage separately. Keep research reference labels out of the approval field until the documented authorization covers the exact board and scope.

| Research reference | Verified from official documentation | Open question |
| --- | --- | --- |
| `LEVER-OFFICIAL-DEMO-DOCS` | Lever names `leverdemo` in the global public list API examples and explicitly permits third-party scraping of published postings. | The documentation reviewed does not expressly cover temporarily saving demo posting data in a local PostgreSQL database for integration testing. Confirm that narrow scope and any applicable cadence conditions. [Lever Postings API](https://github.com/lever/postings-api#get-a-list-of-job-postings) · [Lever terms](https://www.lever.co/legal/terms-of-service) |
| `ASHBY-OFFICIAL-EMBED-DEMO-DOCS` | Ashby names `ashby-embed-demo-org` in its public embedding example. Its public Job Postings API documentation gives the board-name route used to derive the candidate endpoint. | Confirm that the named embed-demo board is enabled for that exact public GET route and that automated reads and temporary local persistence are permitted. A GET response from the demo board remains unverified. [Embedding example](https://www.ashbyhq.com/job-board-embed-examples/application-form-only) · [Public Job Postings API](https://developers.ashbyhq.com/docs/public-job-posting-api) |
| Greenhouse sandbox research | Greenhouse documents a sandbox provisioned to qualifying customers, initially empty and populated with synthetic data. Its integration partner program also describes development sandbox access. | Obtain an authorized sandbox owner and a documented test board key. Verify that it can expose synthetic postings through the official Job Board API and that the sandbox terms allow temporary local persistence. A shared anonymous demo board was not identified. [Greenhouse sandbox guide](https://support.greenhouse.io/hc/en-us/articles/17053185557787-Use-a-sandbox) · [Integration partner program](https://www.greenhouse.com/integration-partner) · [Job Board API](https://docs.greenhouse.io/job-board) |

When authorization is recorded, use a fresh disposable local PostgreSQL database for each board. Perform exactly two collection runs for acceptance, using public GET endpoints only and respecting the board's agreed cadence, documented limits, and `Retry-After`. Acceptance requires two successful complete snapshots. A rejected or incomplete run is a failed acceptance attempt. If authorization is withdrawn or access is restricted, stop and record the outcome.

Compare source-scoped identity, job UUIDs, duplicates, API readback, collection state, and lifecycle events. The acceptance scope excludes application submission, candidate data, description publication, and scheduled collection. Export only board-level technical evidence such as timestamps, results, observed and stored counts, stable UUID counts, insert/update/close counts, aggregate duplicate counts, duration, and allowlisted diagnostic codes. Drop the temporary database, verify its removal, and remove any raw responses or extracts created during the test. The retained evidence records the cleanup result.

## Phase 2 design for synthetic development

### Canonical identity and cross-source deduplication

Keep `jobs.id` and `(source_id, external_id)` as the identity of each observed posting. Add a stable canonical UUID for each distinct hiring opportunity and versioned posting memberships with method, rule version, decision time, and evidence reference. Each posting belongs to at most one current canonical job. Assign and change memberships in an idempotent, transactionally safe projection with deterministic conflict handling. A merge keeps one canonical UUID and records the retired UUID alias. A split preserves posting URLs and histories and records the changed membership decision.

Start by backfilling one canonical job per posting. Automatically group only within a verified company identity and only on strong evidence, such as a trusted employer requisition ID in a shared namespace or the same verified application target with a posting-specific identifier. Strip only known tracking parameters when comparing URLs. Provider posting IDs stay source-scoped. Title, location, text similarity, and dates can generate review candidates. An ambiguous match retains separate canonical jobs. Active and stale status remain source-level observations. The default search projection selects a currently verified application target from eligible `new` or `active` members. Membership changes preserve source lifecycle history. Eligibility for indexing and display follows the permission on each member, including when several sources describe the same job.

### Normalization and taxonomy

| Dimension | Proposed behavior |
| --- | --- |
| Job title | Keep the original title for display. Generate a Unicode-normalized matching form with collapsed whitespace, versioned bilingual aliases, and explicit token forms for `C++`, `C#`, and `.NET`. Preserve role-changing qualifiers such as security domain and management scope. |
| Israeli geography | Retain all source locations and map confident Hebrew, English, and transliterated aliases to official locality identifiers. Version the mapping by reference year. Keep city, district, and metro area separate, and store work arrangement and geographic eligibility independently. An ambiguous alias or unspecified `Remote` stays unresolved. [Israel CBS locality dictionary](https://www.cbs.gov.il/en/Pages/API-Dictionary.aspx) |
| Seniority | Classify intern, junior, mid, senior, staff, principal, and management levels using explicit title or description evidence. Keep management track separate and represent unknown or conflicting values. A title such as `Lead` alone leaves the level or track unresolved. |
| Professional category | Start with stable codes for software, data, infrastructure, security, product, design, and quality. Support a primary category and optional secondary categories. Version rules and taxonomy, and retain evidence for classification decisions. |

Each derived value includes the rule or mapping version and evidence needed for review. Rebuild projections from source postings without rewriting source facts. Exercise ambiguous names, multiple locations, mixed scripts, conflicting levels, and superficially similar jobs at different employers in synthetic tests.

## Phase 3.2 local read-only operations workspace

The operations workspace reads the existing `companies`, `career_sources`, `jobs`, `collection_runs`, `job_events`, `canonical_memberships`, and `recovery_approvals` tables. It adds no parallel operational store, lifecycle writes, or schema migration. All new collection routes are GET-only:

| Route | Purpose |
| --- | --- |
| `GET /api/v1/admin/overview` | Registry/job totals, seven-day run rates, last complete run, 24-hour source freshness, pending anomalies, and ten newest runs |
| `GET /api/v1/admin/companies` | Provider, source/job counts, latest complete run, and presence-only permission reference status; stable slug order and offset pagination |
| `GET /api/v1/admin/sources` | Provider/employer, enabled flag, latest attempt, last complete snapshot, snapshot status/completeness, source revision, and presence-only permission reference status; optional employer/provider/enabled filters |
| `GET /api/v1/admin/collection-runs` | Run outcomes, duration, observed count, lifecycle event counts, and allowlisted diagnostic category; optional company/provider/status filters and stable time/UUID ordering |
| `GET /api/v1/admin/data-quality` | Blank required display values, suspected-stale jobs, current canonical identity memberships, and whether a duplicate/search-evaluation result is recorded |
| `GET /api/v1/admin/anomalies` | Anomalous snapshots and linked review decisions; does not offer approval actions |
| `GET /api/v1/admin/health` | API/database response status and collection freshness. Provider endpoints are not probed. |

Every query is restricted to `career_sources.synthetic = true`. The API opt-in is `CAREERRADAR_ADMIN_WORKSPACE_ENABLED=true`; it remains disabled by default and is rejected unless its configured PostgreSQL URL is loopback, the request comes directly from a loopback client, and no proxy-forwarding headers are present. The Next.js page separately requires an explicitly local admin mode and a loopback `Host`. These controls provide a local synthetic development boundary, not user authentication; do not expose this mode on a public interface. Authentication and RBAC remain Phase 3.3 scope. Registry writes, collection triggers, and recovery approval remain private CLI operations.

### Metric semantics

- Counts cover synthetic-source records only. “Active jobs” includes `new` and `active`; suspected-stale and closed are separate statuses.
- Success/failure rates use collection runs started in the prior seven days whose statuses are terminal provider attempts (`succeeded`, `partial`, `failed`, or `anomalous`). Running, superseded, and abandoned runs are excluded. Success requires both `succeeded` and `complete`; unsuccessful attempts are the remainder. With no eligible attempts the rates are null rather than zero.
- Source freshness is the age of the latest `finished_at` for a `succeeded` and `complete` run. An enabled source is stale after 24 hours without one, including a source with no complete run.
- A pending anomaly is a run marked anomalous without a linked recovery approval. Approval/application state comes from `recovery_approvals`; the workspace never performs those decisions.
- Missing title, location, description, or original URL means the stored field is blank. Canonical statistics count unended memberships and canonical IDs. The schema has no persisted duplicate-review queue or stored search-evaluation result; those values are explicitly unavailable. Blocked lifecycle-change counts are also unavailable because the schema does not persist them.
- Permission status means only that a permission reference string exists. Its contents are hidden, and this is not a verification that the referenced material authorizes collection or use.

### PostgreSQL full-text search and ranking

Build a one-row-per-canonical-job read projection with typed filters, weighted `tsvector` fields, and GIN indexes. Refresh affected canonical jobs after membership or posting changes. Rebuild into a new projection generation and switch readers after validation. Evaluate the `simple` configuration with normalized Hebrew and mixed-language terms and a separate `english` vector for stemming. Give title and role aliases the highest weight, categories and location lower weight, and descriptions the lowest weight. Use bounded `websearch_to_tsquery` inputs and filter by eligibility and selected facets before ranking. Use published time when trustworthy and first-seen time otherwise. [PostgreSQL text search controls](https://www.postgresql.org/docs/17/textsearch-controls.html) · [Preferred index types](https://www.postgresql.org/docs/17/textsearch-indexes.html)

Order first by match quality, with boosts for exact or phrase title matches. Use recency as a bounded secondary signal. Break ties with the canonical UUID and use a keyset cursor tied to the query and ranking version. Test Hebrew and English title-first searches, punctuation-sensitive skills, remote eligibility, closed posting exclusion, and stable pagination against a frozen projection.

### Data quality and rollout checks

| Area | Evidence to collect |
| --- | --- |
| Deduplication | Precision and recall on labeled pairs, false-merge and false-split counts, per-provider match rate, unresolved candidates, and canonical UUID churn after a re-run. Treat a cross-employer false merge as a release-blocking regression. |
| Normalization | Title, locality, seniority, and category coverage plus accuracy among classified records. Record unknowns separately and break results down by provider and language. |
| Search | Relevance on a fixed Hebrew, English, and mixed-language query set using `NDCG@10` and zero-result rate. Measure p50 and p95 latency on the same synthetic corpus and inspect GIN use for representative queries. |
| Integrity | Deterministic rebuilds, no orphaned current memberships, no loss of source history, traceable merge/split decisions, and safe rollback to the prior projection. |

Sequence implementation as identity and backfill, versioned normalization, then search and evaluation. Validate migrations and rollbacks against fixtures. Demo-board approval grants only the contract-check scope established for that board. Employer pilot, commercial use, and production publishing keep their separate gates.
