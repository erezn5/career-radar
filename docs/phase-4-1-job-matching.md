# Phase 4.1 — Explainable job matching

## Architecture and contract

FastAPI evaluates one selected posting on request. A single PostgreSQL
statement reads its current canonical membership, the synthetic source and
the signed-in candidate's saved profile and preferences. The algorithm runs
as a pure function with an explicit evaluation date and weight configuration.
There are no match records, background jobs, shared caches or external
services. Public job search and ordering are independent of this comparison.

`GET /api/v1/workspace/matches/{posting_id}` accepts one posting UUID.
The response includes the posting and canonical IDs, UTC evaluation date,
algorithm/configuration version, result state, nullable compatibility score,
and evidence items. Each evidence item identifies the dimension, required or
preferred scope (or context), match status, normalized value when available,
and source field references. For example, `posting.description.2` references
the second text block and `profile.skills.0` references the first saved
skill. References for profile arrays are zero-based. The response contains
no user ID or copied profile fields. A current canonical record is required,
while the evidence comes from the selected source posting so requirements
from different sources are never silently combined.

States are `scored`, `insufficient_evidence`, and `mandatory_mismatch`.
A guest gets 401. Closed, non-synthetic or unavailable postings, and disabled
workspace access, return 404. Browser access goes through the same-origin
Next.js read route `/api/job-match?posting={posting_id}`. The preview is
independently off by default. Its backend and frontend switches are
`CAREERRADAR_MATCHING_PREVIEW_ENABLED=true` and
`CAREERRADAR_MATCHING_PREVIEW_MODE=local`, in addition to the existing local
synthetic workspace settings. The disposable mock stack enables both.

The existing profile JSON document gains an optional candidate-confirmed
`work_availability` map for remote, hybrid and on-site work. A value must
be explicitly available or unavailable. Omitted values remain unknown.
Existing profile records load with an empty map. CV drafts do not supply
availability. The preference record still describes what the candidate
would like. No Alembic revision is necessary for the optional JSON field.

## Scoring version 1

| Dimension | Default weight | Evidence |
| --- | ---: | --- |
| Technical skills | 30 | Exact matches from the confirmed skill list after English/Hebrew alias normalization. A job title, education or technology mention elsewhere does not establish a skill. |
| Role relevance | 30 | Matching role family from confirmed titles. An explicit matching category supplies partial evidence when a specific title does not establish a different family. Different observed families describe an experience difference. |
| Seniority | 10 | Candidate-confirmed label and posting title. The same individual-contributor level matches, an adjacent level contributes partial evidence, and management levels are compared separately. |
| Employment experience | 10 | For an explicit minimum, count complete confirmed months in the same functional role. Overlapping periods count once. Uncertain dates shorten the proven interval. A verified lower bound below the minimum leaves the requirement unknown. |
| Leadership | 10 | An explicit people-management requirement compared with confirmed, positively worded team leadership entries. A managerial title alone supplies no proof. |
| Preferences | 10 | Average compatibility for entered roles, categories, seniority, Israeli localities and work arrangements. A preference difference never blocks a match. |

The active weights are normalized by their sum. Match evidence contributes
1, partial alignment 2/3, a difference 0 and unknown evidence 1/2. Required
qualifications carry two units in a dimension and preferred qualifications
carry one. Dimensions with no applicable requirement or preference are
omitted. At least two professional dimensions must contain observed
evidence before showing a score. Preferences alone cannot produce a score.
Scores round to five points on a 0–100 compatibility scale, with a ceiling
of 75 for any unresolved mandatory requirement. An explicit mandatory
arrangement that conflicts with saved availability yields a
`mandatory_mismatch` and no score, even with strong technical alignment.
A score does not estimate interviews or hiring outcomes.

Operator overrides use the JSON object `CAREERRADAR_MATCHING_WEIGHTS`.
Each dimension accepts an integer from 1 to 100, and omitted keys retain
their defaults. The result version includes a hash of the exact weight set.
No weight configuration is shown to a candidate.

The parser reads bounded plain text blocks and recognizes narrow, explicit
English/Hebrew labels for required or preferred skills, minimum years, team
leadership, and a required arrangement. Ambiguous alternatives, unknown
qualification phrasing and contradictory or truncated arrangement terms
remain uncertain. Repeated requirement wording does not increase its
weight. Unrecognized descriptions can leave useful opportunities unscored.

## Evaluation

The [frozen protocol](../tests/fixtures/job_matching/README.md) and all
pairwise grades were recorded in `0d04c75` before implementation or scoring.
The holdout was first scored after the matching implementation was committed
in `1a71d1a`. The scoring rules were kept frozen after seeing the holdout.
The development split has 32 pairs (4 profiles × 8 vacancies). The holdout
has 120 pairs (10 × 12), including one empty profile. The cases cover distinct
English and Hebrew roles and skills, near-title distractors, technical and
management tracks, missing evidence, weak overlap, and explicit incompatible
arrangements. Labels are independent synthetic relevance judgments, not
outcome data or independent human ratings.

| Split and algorithm | Precision@3 | Recall@3 | NDCG@3 |
| --- | ---: | ---: | ---: |
| Development keyword | 0.4167 | 0.6250 | 0.6770 |
| Development weighted | 0.5000 | 0.7917 | 0.9186 |
| Holdout keyword | 0.3333 | 0.6852 | 0.6792 |
| Holdout weighted | **0.4815** | **0.9074** | **0.9567** |
| Frozen holdout threshold | 0.5000 | 0.8000 | 0.8000 |

Holdout NDCG improved by 0.2775, against a 0.05 target. There were zero high
scores among 105 weak or unrelated pairs and no scores for any of the six
confirmed mandatory conflicts. The sparse profile received no scores.
All 11 holdout and four development explanation checks matched the labeled
status and source reference.

**Precision@3 missed by one relevant placement.** Thirteen of 27 positions
were relevant, with 14 needed to meet the floor. The two missed relevant
pairs were both adjacent data analyst opportunities: a data engineering
manager and a product manager. The rule gives more weight to a direct
functional role and records a role difference for their distinct histories.
Both analyst vacancies tied with a weak match at the third-place cutoff.
The stable ID tie-break placed the weaker examples first.
Known limits include the narrow vocabularies, coarse scoring ties, and
limited coverage of real job descriptions. The sample shows behavior under
controlled conditions and cannot establish real-world ranking quality.

Reproduce with `uv run --locked python -m checks.evaluate_job_matching dev`
and `uv run --locked python -m checks.evaluate_job_matching holdout`.

## Engineering and security review

The separate review checked session-derived ownership, both opt-in switches,
synthetic-only sources, stale-profile behavior, metadata conflicts, cache
headers and untrusted text handling. Neither protected characteristics nor
identity, education dates, name, employer, languages or unrelated personal
fields contribute to the score. Work-history dates are used only for
proven role tenure. The profile and job are read together, and each compare
makes a fresh request. Comparisons already displayed describe the snapshot
at request time. The UI clears the comparison when the tab is hidden and
allows a fresh request. Profile mutations retain the existing CSRF and
revision checks. Matching is read-only. Raw profile text and weight
configuration do not enter the preview, logs or browser artifacts.
No critical or high findings remained for the isolated synthetic preview.

The technical integration gate and the ranking-quality gate are separate.
The experimental preview can be integrated with both opt-in switches off.
Phase 4.2 may use it for local synthetic engineering and evaluation. The
missed Precision@3 floor blocks using Phase 4.1 as an accepted ranking
baseline for candidate recommendations. A new holdout is required after
ranking changes.

## Verification and screenshots

- **159 backend tests** passed with disposable PostgreSQL, including owner
  isolation, mandatory conflict and default-off/read-only checks. The existing
  Alembic schema check and downgrade/upgrade cycle passed. No schema revision
  or dependency change was introduced.
- **18 component and contract tests** and **32 Playwright tests** passed.
  The browser suite contains 16 full-stack and 16 preview/outage scenarios,
  with zero retries. The first pass exposed a mobile test that read the URL
  before client navigation committed. The test now waits for the selected
  job in the URL before changing locale.
- Ruff, strict mypy, TypeScript, ESLint, Prettier and the production build
  passed. No known Python vulnerabilities or adverse statuses in 47
  packages. npm reported zero vulnerabilities. One pre-existing Authlib
  HTTPX deprecation warning remains.

| Browser evidence | Desktop (1440 × 900) | Mobile (390 × 844) |
| --- | --- | --- |
| English mandatory conflict | [Capture](screenshots/phase-4-1/desktop-matching-blocked-en.png) | [Capture](screenshots/phase-4-1/mobile-matching-blocked-en.png) |
| Hebrew score and open questions | [Capture](screenshots/phase-4-1/desktop-matching-evidence-he.png) | [Capture](screenshots/phase-4-1/mobile-matching-evidence-he.png) |
