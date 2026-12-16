# Phase 4.2 — Personalized recommendations

## Architecture and API

The Next.js Recommended for You page uses the existing FastAPI workspace
boundary and PostgreSQL search projection. The service reads the session owner's
current confirmed profile and optional preferences together, then retrieves a
bounded set of vacancy inputs in one query. It computes results on demand with
the same calibrated v2 scorer and evidence-based tie-breaks used for individual
comparisons. This phase requires no schema change, ranking table, background
worker, or additional dependency.

`GET /api/v1/workspace/recommendations` accepts `sort=best|newest` (default
`best`), `limit=1..20` (default 10), and an optional `cursor`. The response
contains `state` (`ready`, `profile_needed`, or `no_matches`), `next_cursor`,
and `items`. Each item contains the posting and canonical IDs, title, company,
locations, discovery timestamp, integer compatibility score, matching version,
confirmed strengths, and unknown mandatory requirements. Evidence preserves its
source reference. Scores express the same compatibility assessment as the
individual comparison.

Best match uses the v2 rank key, including its stable posting-ID tie-break.
Newest uses canonical discovery time with that same rank key for tied dates.
A cursor is bound to the owner, profile revision, preferences, sort, scoring
configuration, scoring date, and ordered results. A changed snapshot returns
409 so the user can restart. Guest requests return 401, disabled or non-local
requests return 404, and invalid query input returns 422. Responses carry
`Cache-Control: no-store`.

The local workspace and matching settings must both be enabled. Set
`CAREERRADAR_RECOMMENDATIONS_ENABLED=true` in FastAPI and
`CAREERRADAR_RECOMMENDATIONS_MODE=local` in Next.js to opt in. The authenticated
route is `/en/recommended` or `/he/recommended`. The existing synthetic test
stack enables these flags, uses a loopback identity provider, and starts
Next.js on port 3102.

## Eligibility, retrieval, and ranking

Eligibility requires a current canonical representative with open members,
a new or active posting status, and a synthetic source. Canonical IDs are
unique in the result. Retrieval uses known role families, adjacent title
families, professional categories, and recognized bilingual skill terms as
candidate signals. The lexical lane takes up to 512 distinct inputs (title,
locations, and bounded description, within each SQL relevance tier), keeping the
first 10 stable posting IDs per input. A recent lane adds up to 64 recent
signal-matching candidates. The service evaluates identical scoring inputs once
per request and keeps up to 256 ranked results for pagination. Distinct
vacancies with shared descriptions retain their own canonical identities.

The preview returns only scored v2 results of at least 65, with role alignment
and at least one confirmed skill, experience, or leadership match. Confirmed
mandatory conflicts and insufficient evidence abstain. A missing or sparse
profile produces a prompt to edit the profile. The service applies the same
eligibility rule in both sort orders. Retrieval breadth and the result cap
limit how many valid matches a candidate can browse.

## Synthetic evaluation

The Phase 4.1.1 scorer and frozen corpora were preserved. Applying the
recommendation policy across all 504 historical pairs (21 candidates × 24
vacancies) produced results for 20 candidates and abstained for the sparse
profile. Of 67 returned pairs, 43 were labeled relevant, 20 weak, and 4
unrelated. This audit evaluates the recommendation filter and ordering over
the entire small corpus. The PostgreSQL benchmark below measures retrieval
recall separately.

| Historical holdout metric | Matching v2 | Recommendation shortlist |
| --- | ---: | ---: |
| Precision@3 | .7333 | .7167 |
| Recall@3 | .9333 | .9167 |
| NDCG@3 | .8821 | .8619 |

Diagnostics cover Hebrew QA titles, SDET, Automation Tech Lead, QA Automation
Architect, Test Infrastructure, manual QA, Quality Engineering leadership,
adjacent roles, incomplete profiles, unrelated jobs, closed jobs, and duplicate
canonical opportunities. In the fixed QA diagnostic, `מהנדסת בדיקות תוכנה`
and QA Automation Architect were recommended with confirmed skills.
`בודק תוכנה`, SDET, Automation Tech Lead, Test Infrastructure, and Quality
Engineering Manager abstained. The manual QA fixture with exploratory-testing
requirements also abstained. The existing QA cohort recall of .7222 and NDCG
of .6824 remain open. The Phase 4.1.1 95% profile-bootstrap NDCG interval
[.7596, .9729] crosses the .80 target. This is historical synthetic evidence
for a default-off preview. A broader recommendation release needs fresh
evaluation of false positives, QA gaps, and retrieval diversity.

## Performance and retrieval evidence

The benchmark seeded disposable PostgreSQL 17.12 and rebuilt the existing
canonical projection for each dataset. Four synthetic profiles (backend,
Hebrew data engineering, platform, and hybrid QA) exercised both sort orders,
six warm samples each with one sequential client. The host was macOS arm64
with 10 logical CPUs. Latency includes query execution, scoring, sorting, and
page creation, measured at the service boundary. HTTP, session authentication,
and Next.js requests are outside those timings. RSS is the Python process high
water mark across seeding, projection, the exhaustive reference, and the
service. It excludes PostgreSQL and Next.js.

| Source postings | Eligible canonical | p50 / p95 / max | Candidate retrieval range | Full benchmark peak RSS | Service SQL | Ordered top ten vs. exhaustive |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 935 | 29.36 / 40.20 / 56.25 ms | 9.59–14.18 ms | 129.2 MiB | 2 | 8/8 |
| 10,000 | 9,345 | 92.73 / 139.33 / 149.79 ms | 50.03–75.94 ms | 163.5 MiB | 2 | 8/8 |
| 50,000 | 46,719 | 347.71 / 463.27 / 545.39 ms | 255.71–399.48 ms | 179.9 MiB | 2 | 8/8 |

Candidate recall@10 and final top-ten overlap were 100% for all 24
profile-size-sort cases. At 50,000 postings, the pool contained 2,218–4,014
canonical vacancies and retained 11.87–12.66% of all exhaustive eligible
recommendations. The initial single lexical cutoff had only 0–10% best-match
recall@10 at the largest size, with newer results already at 100%. Repeated
descriptions crowded other inputs out of the lexical pool. The revised query
diversifies the pool without adjusting the v2 scorer. Workloads with more
distinct or longer descriptions, different distributions, and concurrent
clients remain unmeasured. The preview makes no exhaustive-recall guarantee.

Run the historical evaluation and disposable database benchmarks from the
repository root. The benchmark creates and removes its own temporary schema.

```bash
uv run --locked python -m checks.evaluate_recommendations
for size in 1000 10000 50000; do
  uv run --locked python -m checks.benchmark_recommendations \
    --jobs "$size" --output "/tmp/careerradar-recommendations-$size.json"
done
```

Raw evidence is under [Phase 4.2 evidence](evidence/phase-4-2/).

## Security and verification

- FastAPI independently checks the existing local workspace boundary, session,
  and both preview flags. Profile, preferences, and recommendations are read
  using the authenticated owner ID. Cursor tokens grant no access.
- SQL uses bound filter expressions, known aliases, and curated role patterns.
  The scorer reads bounded description text. The typed response contains
  evidence and display metadata. Existing save and apply-tracking writes use
  the owner-scoped CSRF-protected workspace.
- The route is read-only, uses private non-cacheable responses, and sends no
  profile data to external services. Profile edits, deletion, preferences, and
  session expiry take effect on the next request. No database migration is
  required. The disposable integration suite runs the migration chain.
- Browser coverage includes the signed-in and missing-profile experiences,
  recommendations with scores and evidence, recently discovered sorting,
  saving, application tracking navigation, job details, desktop and mobile
  overflow checks, and accessibility checks in English and Hebrew.
- Local verification passed 179 pytest tests, 18 Vitest tests, and 34
  Playwright cases, including 18 PostgreSQL/FastAPI/Next.js cases. Ruff,
  mypy, TypeScript, ESLint, formatting, and the Next.js production build
  passed. The Python audit found no known vulnerabilities or adverse project
  statuses across 47 packages. The npm audit reported zero vulnerabilities.
  One local browser invocation stopped before running tests because `uv`
  was absent from the launcher PATH. The corrected invocation ran with no
  Playwright retries.

[Desktop English](screenshots/phase-4-2/desktop-recommendations-en.png) ·
[Desktop Hebrew](screenshots/phase-4-2/desktop-recommendations-he.png) ·
[Mobile English](screenshots/phase-4-2/mobile-recommendations-en.png) ·
[Mobile Hebrew](screenshots/phase-4-2/mobile-recommendations-he.png)
