# Roadmap

| Sequence | Deliverable | Acceptance criteria |
| --- | --- | --- |
| 0 | Repository foundation | Fresh checkout syncs from the lockfile. PostgreSQL Compose service becomes healthy. An empty database upgrades with Alembic. CI runs formatting, lint, types, unit, contract, and PostgreSQL integration tests. Configuration and private CLI operations are documented. |
| 1A | Greenhouse end to end | Mock an official board response, collect twice, persist the same UUIDs without duplicate rows, and retrieve jobs through the API. Verify safe lifecycle transitions against PostgreSQL. Repeat against a verified real board with explicit permission in a disposable local database. |
| 1B | Lever and Ashby | Validate official schemas with deterministic fixtures. Verify bounded pagination and partial-page handling for Lever and listed-job filtering for Ashby. Source isolation, throttling, retries, and scheduling operate through the shared collector. |
| 1C | Comeet research | Identify documented access paths and applicable terms. Record authorization and identity requirements before implementation. |
| Later | Source expansion and application UX | Review official Israeli tech boards for permission, expand coverage with operational evidence, and scope the Next.js and TypeScript frontend independently. |

## Phase 1.2 acceptance gates

| Gate | Decision | Evidence or exit criteria |
| --- | --- | --- |
| Engineering readiness | **GO for local work with synthetic fixtures. Provisional.** | The hardening commit `6404819dbd988e0793de30cf55ee5974a63c48c9` passed local engineering verification. Confirm the GitHub Actions `verify` and `dependency-audit` jobs for that exact commit after the owner approves its push. |
| Live provider contract acceptance | **NO-GO. Authorization pending.** | Record the exact provider board and evidence permitting automated public GETs and temporary local storage. A board passes after exactly two successful complete snapshots, stable identity and API checks, and verified cleanup. Demo acceptance is recorded per provider and board. |
| Authorized employer pilot readiness | **NO-GO. Separate approval pending.** | Confirm live contract acceptance for the relevant providers, obtain board-specific approvals for the intended pilot cadence and retention, and register up to 10 approved Israeli high-tech employers. Obtain owner approval for the 24-hour scheduled soak. |
| Commercial data acquisition readiness | **NO-GO. Usage rights unconfirmed.** | Verify terms covering ongoing automated acquisition, retention, delisting, indexing, and intended display or downstream redistribution for each source and use. Document evidence, expiry, and deletion obligations. |
| Production readiness | **NO-GO. Release evidence pending.** | Verify remote CI, the applicable live contracts and authorized pilot, operational monitoring and recovery, data rights for every production source and use, and owner approval to deploy. |

Phase 2 design and local implementation with synthetic fixtures can proceed under the engineering gate. Commercial data and publicly served search depend on their own gates, regardless of whether synthetic development or a demo contract check passes.

## Phase 2 design sequence

1. Specify canonical identities, membership history, and conservative cross-source deduplication. Prove that stable posting IDs and lifecycle events survive rebuilds and corrections.
2. Version title, Israeli locality, seniority, and professional-category normalization. Evaluate Hebrew, English, and mixed-language fixtures, including ambiguous and unknown values.
3. Build and evaluate a PostgreSQL search projection in synthetic data. Verify filtering, ranking, deterministic pagination, and projection rebuilds.
4. Record quality baselines before considering authorized employer data. Keep separate evidence for grouping precision, normalization coverage, ranking quality, and latency. See [Phase 2 design](ARCHITECTURE.md#phase-2-design-for-synthetic-development).

For the authorized pilot, derive success, completeness, per-source latency, discoveries, updates, closures, and anomalies from run and event records. Measure duplicate groups from source-scoped posting keys. Sample worker RSS and CPU during scheduled batches and record restarts, abandoned runs, and missed cycles. Retain pilot evidence according to each source approval.

## Engineering baseline through Phase 3.1.1

| Milestone | Trunk status | Evidence |
| --- | --- | --- |
| Phase 2.1 synthetic job intelligence | Integrated | [PR #1](https://github.com/erezn5/career-radar/pull/1) and [acceptance report](docs/phase-2-1-acceptance.md) |
| Phase 2.2 search and Phase 3.0 frontend foundation | Integrated | [PR #7](https://github.com/erezn5/career-radar/pull/7), [post-merge CI](https://github.com/erezn5/career-radar/actions/runs/48750626061) and [search evaluation](docs/phase-2-2-quality.md) |
| Phase 3.1 candidate workspace and Phase 3.1.1 stabilization | Integrated for local synthetic use | [PR #8](https://github.com/erezn5/career-radar/pull/8) and [stabilization evidence](docs/phase-3-1-1-stabilization.md) |

Maintain `main` as the tested engineering baseline for subsequent work. Phase 3.2 is integrated for local synthetic-data development. Search quality thresholds, live ATS authorization, commercial data rights, and production readiness remain separate open gates.

## Phase 3.2 — Local read-only admin control plane

The approved scope replaces the fictional operations page with a read-only workspace over existing PostgreSQL records. Operational API routes are disabled by default, require explicit local development enablement and loopback callers, and return synthetic-source records only. Registry changes, collection, and anomaly approvals remain in the private CLI. No migration or operational write endpoint is planned.

Acceptance gates remain independent: engineering readiness covers API/UI, security boundary, migration status and CI; search quality remains governed by its separate evaluation thresholds; live data requires source-specific permission; commercial use requires explicit rights; production requires a separate operational and deployment approval. A Phase 3.2 engineering merge does not pass those other gates.

Acceptance: [Phase 3.2 report](docs/phase-3-2-acceptance.md), [PR #10](https://github.com/erezn5/career-radar/pull/10), and post-merge [Backend CI](https://github.com/erezn5/career-radar/actions/runs/48784198525) and [Frontend CI](https://github.com/erezn5/career-radar/actions/runs/48784198589) are green. Local verification passed 99 backend tests, 9 component tests, and 16 full-stack Playwright scenarios. Main has no configured branch protection or repository rulesets; this is recorded for owner follow-up.

## Phase 3.3 — Authentication and authorization

Candidate scope for a later approved milestone: authenticate users and define role-based access for operational views and any future write workflows. Keep Phase 3.2 read-only until that work is separately reviewed. Do not expose administrative routes publicly based on navigation visibility or server-rendered UI alone. Engineering design work may proceed; production access remains NO-GO until authentication, authorization, and branch protection are addressed.

Phase 3.3 adds opt-in Google OIDC, browser sessions stored in PostgreSQL, and
guest, candidate, and administrator access. The administrative data boundary
remains local and synthetic. See [the authentication decision and security review](docs/phase-3-3-authentication.md).
Private engineering work can use the local mock identity provider. External
identity configuration and release require separate authorization.

## Phase 3.4 — Personal career workspace

The local synthetic preview includes saved jobs, manual application tracking
and optional candidate preferences. Saved records follow stable source posting
identities, while the application tracker records actions taken by the
candidate. Preferences are stored for future approved features.
[Architecture and acceptance](docs/phase-3-4-personal-workspace.md).

## Phase 3.5 — Premium UI/UX and product experience

Candidate, personal-workspace, account, and read-only operations views receive
a shared green design system, responsive navigation and card hierarchy, and
English/Hebrew visual and accessibility regression coverage. The app remains a
private local synthetic-data experience. Live data, commercial rights, search
quality, and production release continue as separate acceptance gates. See
[the design audit and screenshot evidence](docs/phase-3-5-premium-ui.md).

## Phase 4.0 — CV intelligence and candidate profiles

The local candidate workspace supports optional PDF and DOCX import,
deterministic bilingual profile drafts, and manual profile review, editing
and deletion. Only candidate-confirmed fields are stored. Phase 4.1 can use
confirmed synthetic profiles after engineering acceptance. Real CV
processing, external model use, production release and data acquisition
remain separately gated. [Architecture and evaluation](docs/phase-4-0-candidate-profiles.md).

## Phase 4.1 — Explainable job matching

The optional local preview compares a selected synthetic vacancy with the
candidate's confirmed profile. It shows strengths, open questions, preferences
and confirmed mandatory conflicts. The preview has separate, default-off
backend and frontend switches. The frozen holdout improved on keyword ranking
but missed its Precision@3 floor. Engineering and ranking quality remain
separate gates. [Scoring and evaluation](docs/phase-4-1-job-matching.md).

## Phase 3.6 — Visual Identity and My Career Pipeline

The owner approved final visuals, and [PR #19](https://github.com/erezn5/career-radar/pull/19)
merged as `10af869c12e21501cce613c3562352751ef9e53f`. Phase 3.6 is accepted for
local synthetic use. It delivers the redesigned candidate and operations
experience, persistent board and list views for the career pipeline, and the
final radar logo, localized CV picker, and Hebrew mobile text fixes.
Post-merge CI passed 182 backend, 18 component and contract, 18 browser,
and 20 full-stack tests. [Backend CI](https://github.com/erezn5/career-radar/actions/runs/50641640707)
· [Frontend CI](https://github.com/erezn5/career-radar/actions/runs/50641640741)
· [Design and acceptance report](docs/phase-3-6-visual-identity.md)
· [Screenshot gallery](docs/screenshots/phase-3-6/checkpoint-b/).

## Phase 4.1.1 — Matching quality calibration

Version 2 improves the default-off comparison preview with evidence-based
ranking ties and conservative related-role scoring. The fresh synthetic
holdout met the aggregate quality gates. QA remains a weaker cohort.
Phase 4.2 may proceed using synthetic data. See the
[calibration report](docs/phase-4-1-1-matching-calibration.md).

## Phase 4.2 — Personalized recommendations

The owner-scoped recommendation preview ranks eligible synthetic vacancies
using the existing v2 scorer. It supports best-match and recently discovered
ordering, concise explanations, and existing workspace actions. It is off by
default. Bounded retrieval preserved the exhaustive top ten on the measured
50,000-posting workloads. QA gaps and weak or unrelated results in the
historical label audit remain open. See the
[engineering and quality report](docs/phase-4-2-recommendations.md).

## Phase 5.0 — Israeli technology job source discovery and ingestion

The [implementation plan](docs/phase-5-0-live-ingestion-plan.md) is approved
through source discovery and pilot readiness. [Checkpoint 5.0.1](docs/phase-5-0-1-source-readiness.md)
records 28 employer leads and owner-approved synthetic authorization and
isolation controls. The [acquisition review](docs/phase-5-source-authorization-acquisition.md)
recommends Lendbuzz as the first Lever permission request and Bluevine Israel
as the parallel Greenhouse fallback. Ashby leads require the partner route.
Source acquisition and employer outreach are paused. [PR #20](https://github.com/erezn5/career-radar/pull/20)
merged at `f48e2f2fdf8b49435f672a0711344f2e9e7b6e9f`.
[Backend CI](https://github.com/erezn5/career-radar/actions/runs/50654810212) and
[frontend CI](https://github.com/erezn5/career-radar/actions/runs/50654810251)
passed on the merge commit.

## Next priority — Cloud Deployment & Private Preview

The [deployment runbook](docs/private-cloud-preview-runbook.md) targets the
provisioned Vercel, Render and Neon Free resources. The hosted workspace requires
one approved Google identity and uses labeled synthetic data. Cloud deployment
awaits draft PR review. Board acceptance, a scheduled pilot, commercial data rights,
and production each require separate evidence and approval. Production readiness
remains **NO-GO**.
