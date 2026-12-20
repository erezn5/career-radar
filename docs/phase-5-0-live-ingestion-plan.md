# Phase 5.0 — Israeli technology job source discovery and authorized ingestion

**Decision requested** — Approve the proposed scope and acceptance criteria for
synthetic engineering. Each live board check, employer onboarding, and the
scheduled pilot requires separate owner approval. Production remains **NO-GO**.

**Baseline** — Phase 3.6 is integrated at
`10af869c12e21501cce613c3562352751ef9e53f`, with backend and frontend main CI
passing. This plan is based on the merged code and a review of official provider
documentation on 20 December 2026. No employer board or job data endpoint was
queried during planning.

## 1. Current system and gaps

| Area | Reuse | Gap to close before live collection |
| --- | --- | --- |
| Provider adapters | Greenhouse compares the listing count with `meta.total` and excludes explicit prospect posts. Lever uses bounded offset pagination on Global or EU origins. Ashby requires its known response version and ignores link-only jobs. The shared adapter contract labels results complete, partial, or failed. [Adapters](../apps/backend/careerradar/providers/) | Verify one authorized contract per participating provider. Test Lever page drift, Ashby hosted UUID shape and compression, and Greenhouse count and date semantics using official examples and deterministic fixtures. Provider-specific behavior requires evidence before changing the parser. |
| Source authorization | The private CLI registers the employer, verified provider and region, board key, and an evidence reference. The database has a unique provider/region/board key. [Registry](../apps/backend/careerradar/registry.py) · [Models](../apps/backend/careerradar/models.py) | A nonempty reference can accompany a source that defaults to enabled. Collection selects enabled sources without validating scope, expiry, or cadence. A research lead must never enter this execution path. |
| Collection and history | The collector shares a per-provider limiter, bounds GETs and retries, records outcomes, and applies job writes and events under the source lock and revision check. [Collector](../apps/backend/careerradar/collector.py) · [Transport](../apps/backend/careerradar/providers/transport.py) · [Lifecycle](../apps/backend/careerradar/lifecycle.py) | The scheduler runs all enabled sources at a common fixed delay. Rate limits are per process and revision checks prevent conflicting writes, while separate processes can still issue requests. The pilot needs a single worker, cadence enforcement, a stop control, and source eligibility checks before network access and persistence. |
| Read paths and isolation | The original endpoints, local synthetic search, and admin diagnostics already exist. [API](../apps/backend/careerradar/api.py) · [Admin](../apps/backend/careerradar/admin.py) | The legacy jobs API selects non-synthetic rows, and its detail response can contain descriptions. The operations UI and search projection deliberately scope their data to synthetic records. Keep the live pilot database isolated from every running product API, worker, and frontend. |
| Deduplication and search | Source posting UUIDs and lifecycle events are stable. The synthetic projection groups within a verified employer using corroborated targets and retains membership history. [Projection](../apps/backend/careerradar/intelligence/projection.py) | The projection reads synthetic sources and fixture identity evidence. For live records, start with exact source identity and measure cross-source candidates offline. Live canonical grouping would need real provenance and a separate labeled review before exposure. |

## 2. Israeli market source discovery

1. Build a private worksheet of roughly 20–30 employer leads from owner
   referrals, employer submissions, permitted directories, and official
   sources such as the Israel Innovation Authority's company lists. Sample
   Israeli-founded companies and multinationals with Israeli engineering teams,
   with coverage across software, cyber, data, QA, semiconductors, and other
   technical roles. Use company lists as leads and omit their contact records.
   [Israel Innovation Authority company list](https://innovationisrael.org.il/en/invested-companies-2026/)
2. Review the employer's official careers link manually once research is
   approved. Capture its official domain, company identity, published
   careers-link evidence, provider, region, board key, and evidence date.
   Verify the mapping through the employer or a documented employer-to-board
   link. Flag separate subsidiaries, duplicate brands, and vendor-hosted
   global boards. Skip guessed board keys and unsupported sources.
3. Rank verified leads by clarity of authorization, availability of explicitly
   Israel-based or Israel-eligible roles, provider fit, and expected update
   quality. Start with one board with a nonempty sample and clear written
   rights, then aim for 3–5 approved employers. Cap the pilot at 10 and
   expand to another supported provider only when its contract passes.
4. Include explicitly Israeli office locations and roles explicitly open to
   remote workers in Israel. Keep unknown work eligibility separate.
   Marketing headquarters, ATS region, and a generic remote tag do not
   establish a job's location. A global board requires permission for the
   board-wide response even if the pilot stores only its Israeli roles.

## 3. Authorization record and provider decisions

Keep the evidence in a private register. Store a short, opaque reference in
the application database. The reviewer records the employer or provider
authority, applicable terms and their version or review date, exact board and
region, permitted read paths and fields, internal audience, collection cadence
and request budget, storage and indexing rights, retention and deletion
deadlines, and a revocation contact. Record display and redistribution rights
as distinct scopes. A changed board, expired record, or ambiguous term goes
back to review. A successful HTTP response establishes reachability.

| Provider | Phase 5.0 decision and outstanding evidence |
| --- | --- |
| Greenhouse | Reuse the public Job Board GET adapter for a source with documented written scope. An authorized customer sandbox or employer-controlled board is a candidate. Confirm permission for requests that include descriptions, temporary storage, and cadence. The documentation mentions possible rate limiting without a numeric allowance for this board. [Job Board API](https://docs.greenhouse.io/job-board) · [Sandbox guide](https://support.greenhouse.io/hc/en-us/articles/17053185557787-Use-a-sandbox) · [Customer agreement](https://www.greenhouse.com/master-subscription-agreement) |
| Lever | The documentation permits third-party collection of published postings and names a Global example board. Temporary persistence, ongoing retention, and display remain separate review items. Confirm the exact board's region and request budget. [Postings API](https://github.com/lever/postings-api) · [Customer terms](https://www.lever.co/legal/terms-of-service) |
| Ashby | The documented public board API is for a careers integration. Confirm the embed demo's API availability and temporary storage scope before any live check. The provisioned partner feed has employer opt-in and merits separate consideration for later scale, subject to agreement. [Public board API](https://developers.ashbyhq.com/docs/public-job-posting-api) · [Embed example](https://www.ashbyhq.com/job-board-embed-examples/application-form-only) · [Partner feeds](https://developers.ashbyhq.com/docs/dedicated-partner-job-feeds) · [Customer terms](https://www.ashbyhq.com/resources/terms) |
| Comeet / Spark Hire Recruit | Research only. The Careers API documents an organization credential flow and sample sandbox identifiers. Its partner Job Board API provides a dedicated feed after onboarding. Confirm the appropriate agreement and authorized storage, delisting, and cadence before considering an adapter. [Careers API](https://developers.comeet.com/reference/careers-api-overview) · [Job Board API](https://developers.comeet.com/reference/job-board-api-overview) · [API terms](https://recruit-support.sparkhire.com/hc/en-us/articles/40045047401371-Terms-of-Use-for-Comeet-API) |

Greenhouse sandbox availability, the Lever demo documentation, and the Ashby
embed example are research evidence. Existing board-specific authorization
and live contract gates remain open. [Detailed Phase 1 policy](../ARCHITECTURE.md#live-provider-contract-policy)

## 4. Implementation sequence after approval

### 5.0a — Permission enforcement and pilot isolation

- Extend the existing registry and private CLI. Start with a small, reviewed,
  private approval manifest keyed by exact provider, region, and board. Put
  machine-checkable scope, validity dates, approved field set, and collection
  limits in it and reference the underlying evidence by opaque ID. Require the
  manifest and a default-off live switch for both manual and scheduled
  commands. New live sources start disabled. Existing references require
  re-review before use. Use Alembic if persisted fields or defaults change.
- Check approval at scheduling, immediately before every outbound attempt,
  and before applying a snapshot. Stop on expiry, revocation, or a source
  revision change. Discard an in-flight result once its approval is invalid.
  Disabling a source freezes collection and triggers a private suppression
  and retention workflow, distinct from marking its vacancies closed.
- Use a separate loopback PostgreSQL database, a scoped role, and one
  collector process. Disable candidate, recommendation, and operations
  previews against that database. Keep verification API readback in-process,
  as the existing live harness does. A global stop must take effect before
  the next request. Rehearse disable, quarantine, backup/retention limits,
  and verified deletion on synthetic fixtures. Require authority for any
  destructive cleanup of actual pilot data as part of its approval.
- Use the current locked dependency stack and phase-specific synthetic tests.
  Cover a blank, stale, wrong-board, wrong-region, missing-scope, and revoked
  approval, including between pagination calls and during persistence. Prove
  zero outbound calls when blocked and that pilot rows reach no shared read
  path. Keep CI deterministic with mocked provider HTTP.

### 5.0b — Authorized board contract acceptance

- After the exact board, fields, dates, and disposable storage are approved,
  use `checks/live_ats.py` in an empty migrated database. Plan exactly two
  GET-only snapshots at the agreed interval. Stop if the provider denies
  access or the first snapshot fails safety checks. Any new attempt requires
  an approved scope consistent with the contract policy. [Live harness](../checks/live_ats.py)
- Require two successful, complete snapshots with postings to exercise the
  contract. Verify stable posting UUIDs, zero source-scoped duplicate groups,
  no unsupported closures, sanitized API readback, and auditable lifecycle
  events. Compare observations between snapshots and document legitimate
  changes. Retain only authorized technical evidence and verify disposal of
  the temporary database and raw material. An empty, partial, or anomalous
  result cannot pass. Mark missing authorization **BLOCKED**.

### 5.0c — Authorized employer pilot and 24-hour soak

- After owner approval of the exact roster and window, start one registered
  board manually, review the baseline, then enable the small roster. Choose
  the longest practical common polling interval within the approved scopes or
  add a simple per-source due check if approved cadences differ. Never poll
  faster than agreed. Set concurrency to one initially and respect each
  provider's request budget and `Retry-After`. Record late and missed cycles
  separately from provider failures. Keep manual and scheduled runs mutually
  exclusive during the pilot.
- Keep the existing distinction between first discovered, last verified, and
  provider publication time. Validate the whole approved snapshot before
  filtering storage to its agreed fields and geographic scope. Keep source
  identity as `(source_id, external_posting_id)`. Sample employer mapping,
  bilingual titles, mixed location strings, multiple locations, and explicit
  workplace/remote evidence. Reuse the versioned locality alias rules and
  consult CBS for coverage gaps. Preserve source text where permitted and
  leave unrecognized locations unresolved. [CBS locality dictionary](https://www.cbs.gov.il/en/Pages/API-Dictionary.aspx)
- Report cross-source duplicate candidates without merging ambiguous rows.
  Only consider grouping verified same-employer postings with the same
  job-specific application target and corroborating evidence. Keep separate
  requisitions and regional variants distinct. Record confirmed duplicates,
  ambiguous pairs, and known misses in a reviewed sample. Equal titles or
  requisition IDs alone supply no merge decision.
- Reuse `collection_runs`, `job_events`, existing diagnostics, and structured
  logs for a private CLI summary. Report expected vs. actual runs, complete
  successes per board, last verified age, outcome categories, p50/p95 duration
  with sample count, 429s and backoff, discoveries, updates, reopens, closures,
  suspected stale, anomalies, duplicate groups, and unresolved location rates.
  Record RSS, CPU, restarts, and abandoned runs during the soak. Keep permission
  evidence, URLs containing credentials, payloads, and applicant data out of
  telemetry. Existing admin pages remain synthetic.

## 5. Acceptance and stop rules

| Gate | Proposed evidence |
| --- | --- |
| Synthetic engineering | CI, security and migration review, disabled-by-default behavior, blocked requests and persistence for invalid approvals, repeatable replay, synthetic isolation, and a tested stop procedure. Exercise throttling, pagination drift, incomplete/malformed snapshots, expiry, revocation, duplicate prevention, and shutdown recovery. |
| Per-board live contract | Approved source and evidence reference, two complete snapshots, stable UUIDs, zero source duplicate groups and unexpected closures, safe readback, verified cleanup. Keep receipts scoped to the board and test purpose. |
| Pilot reliability and quality | Over 24 approved hours, target at least 95% complete attempts overall and report per-board counts and missed cycles. Every board must have at least two successful scheduled observations to judge stability, or remain inconclusive. Review up to 10 postings per board for title/company/URL fidelity and location eligibility. Require zero out-of-scope writes, confirmed false canonical merges, unsafe closures, credential leaks, and unapproved requests. Report review sample size and unresolved cases. |
| Stop and recover | Stop a board immediately on expiry, withdrawal, 401/403, or signs of restricted access. Back off on 429; pause a board after repeated throttling or two consecutive incomplete/failed attempts pending review. Freeze absence accounting on partial or failed snapshots and anomalous drops. Investigate anomalies with independent evidence and use the existing digest/revision-bound CLI recovery only when authorized. Stop the entire pilot for permission or isolation incidents. |
| Commercial and production | Require separate rights for ongoing acquisition, retention, indexing, display and redistribution, operational and security review, healthy CI, and explicit deployment approval. **NO-GO** until those gates pass. |

The pilot uses the existing CLI, PostgreSQL, adapters, and scheduler. Add an
adapter, ingestion service, crawler, queue, or broader product surface only
after a measured gap and separate scope approval. The approval decision now is
whether to start 5.0a and the research worksheet. Board-level authorization
and a separate owner decision are prerequisites for live requests.
