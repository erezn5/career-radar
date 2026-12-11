# Phase 2.1 search intelligence acceptance

**Phase 3 recommendation — NO-GO.** The synthetic API, transactional projection, and local performance target passed verification. The independent holdout exposes unresolved false merges and low search recall. Live-provider and commercial gates retain their separate authorization requirements.

## Independent audit

Baseline for the review is local commit `5c5c03f7f30ad04ce5d80fef7930e9bec4a12a18`. Baseline references below identify where each defect existed. Links lead to the hardening changes.

| Confirmed defect | Baseline location | Correction |
| --- | --- | --- |
| An older posting backfilled into an existing group could become the anchor and replace an established canonical UUID. | `projection.py:160` | Prefer a surviving established root before comparing discovery times. Where groups split, each resulting group can recover a prior anchor. [Projection](../apps/backend/careerradar/intelligence/projection.py#L144) |
| Sorting whole query pairs could merge verified URLs with different repeated-key order, which can change first-value selection at the target site. | `projection.py:53` | Sort keys while preserving the order of values for each key. [URL identity](../apps/backend/careerradar/intelligence/projection.py#L50) |
| The preview lacked company, provider, status, discovery dates, and newest-first search. It also omitted distinct discovery and publication times from its response. | `search.py:24`, `search.py:36` | Add typed filters and sorting, bind provider and status to the same posting, and return posting discovery, canonical discovery, and source publication separately. [Search](../apps/backend/careerradar/intelligence/search.py#L39) |
| The English text-search branch could reduce a query to negative-only after excluding stop words, broadening results to unrelated postings. | `search.py:124` | Require a searchable positive expression for each language branch independently. [Ranking](../apps/backend/careerradar/intelligence/search.py#L139) |
| Every fixture change rewrote the full projection and held the whole catalog in the worker. Alternate copies' locations were omitted from canonical locality filters. | `projection.py:86`, `projection.py:123`, `projection.py:198` | Scope imports to affected companies, batch full rebuilds within one transaction, and collect localities from eligible members. [Rebuild](../apps/backend/careerradar/intelligence/projection.py#L126) · [Fixture command](../apps/backend/careerradar/cli.py#L112) |
| The original evaluator resolved relevance through the predicted canonical ID, which could give a wrong merge credit for a relevant result. Timestamps and fixture UUIDs made some ties unstable between fresh databases. | `evaluation.py:73`, `fixtures.py:105`, `fixtures.py:154` | Score returned postings against authored opportunity IDs, credit an opportunity once, and use stable fixture IDs and fixed observation times in the corpus. [Evaluator](../apps/backend/careerradar/intelligence/evaluation.py#L58) · [Fixture import](../apps/backend/careerradar/intelligence/fixtures.py#L105) |
| Hebrew geresh in a seniority alias could prevent recognition. | `normalization.py:113` | Normalize geresh and smart apostrophes before classification. [Normalization](../apps/backend/careerradar/intelligence/normalization.py#L114) |

**Potential risks and limitations**

- Corrupted or reused provider requisition IDs can still merge distinct vacancies. Missing evidence, provider-only namespaces, and inconsistent linking can cause false splits. The holdout demonstrates both cases. The projection retains posting IDs and membership history for review and correction.
- The current alias and classification rules cover a useful subset of English and Hebrew terms. Unsupported paraphrases, transliterations, and title variants can yield no results or weak ranking. The preview still uses lexical ranking.
- Projection writes serialize locally under a database advisory lock. A generation change invalidates outstanding cursors, including an unrelated company refresh. The benchmark measures one client and does not establish concurrent throughput.
- Broad queries may use sequential scans. Synthetic benchmarks do not establish latency for production data distributions. Fixture lifecycle tests exercise open, closed, and reopened records without exercising live provider contracts.
- Request values are bound through SQLAlchemy, query and cursor lengths are bounded, and sort choices and facets are typed. The audit found no path that interpolates user-provided text into SQL. Cursors scope pagination to a query and generation. They confer no access rights.

## Evaluation methodology

Run `uv run --locked python checks/evaluate_intelligence_corpus.py --split development` or `--split holdout` with `CAREERRADAR_TEST_DATABASE_URL` set to a disposable local PostgreSQL database. Each run creates its own schema and drops it on exit. [Corpus and label recipes](../checks/evaluate_intelligence_corpus.py)

The generator assigns true opportunity IDs before emitting provider identifiers, titles, or application URLs. Positive and negative labels follow those authored IDs. Ambiguous examples have adjudicated labels, such as an opportunity copied without corroborating metadata or a separate vacancy with an identically displayed employer and title. Query judgments come from authored occupation and eligibility facts, not lexical matching or projected canonical IDs. The scorer credits each relevant opportunity once, even when deduplication returns it more than once.

Development and holdout have disjoint fixture IDs, separate database schemas, and different occupation distributions. They share authored scenario families, so results are correlated by template. Scores describe these synthetic cases. A second holdout run in a fresh schema reproduced the labels, quality metrics, and failure examples exactly. Precision uses fixed denominators of 5 and 10. Precision, recall, MRR, and NDCG are averaged over queries with at least one judged relevant opportunity. Zero-result rate uses all queries. False merge and split rates use the number of true distinct and true same pairs respectively.


| Composition | Development | Holdout |
| --- | ---: | ---: |
| Companies | 36 | 120 |
| Postings | 144 | 480 |
| Search queries | 36 | 120 |
| Queries with no judged relevant result | 8 | 24 |
| Reopened postings | 3 | 10 |
| Positive / negative / ambiguous pair cases | 36 / 36 / 36 | 120 / 120 / 120 |
| English / Hebrew / mixed descriptions | 48 / 48 / 48 | 160 / 160 / 160 |
| Active / closed postings at evaluation | 129 / 15 | 429 / 51 |

## Measured quality

| Metric | Development | Holdout |
| --- | ---: | ---: |
| Labeled deduplication pairs | 108 | 360 |
| Deduplication precision | 91.43% | 93.10% |
| Deduplication recall | 59.26% | 60.00% |
| False merge rate (count below) | 5.56% | 4.44% |
| False split rate (count below) | 40.74% | 40.00% |
| False merges | 3 | 8 |
| False splits | 22 | 72 |
| Precision@5 | 30.00% | 30.42% |
| Precision@10 | 21.79% | 21.56% |
| Recall@10 | 58.81% | 45.74% |
| MRR | 0.71429 | 0.60417 |
| NDCG@10 | 0.62875 | 0.53784 |
| Zero-result rate | 44.44% | 51.67% |

Holdout false merges were 8 of 180 distinct pairs, and false splits were 72 of 180 same-opportunity pairs. The corpus includes 12 occupations, three ATS formats, repeated display names, and multiple vacancies with identical titles. Reopened postings are seeded closed and updated to active with the same fixture identity before scoring.

| Holdout failure | Cause |
| --- | --- |
| `hold-003-a/a` and `hold-003-c/c` merged | The synthetic ATS supplied the same employer-scoped requisition for distinct openings. This corrupted key currently wins over weaker evidence. |
| `hold-002-a/a` and `hold-002-b/b` split | One source lacks corroborating identity metadata. Title and locality similarity are insufficient for an automatic merge. |
| `hold-004-a/a` and `hold-004-b/b` split | Platform-specific requisition namespaces do not establish shared identity. One-sided URL verification cannot override this. |
| `מובילת עיצוב` missed eight judged opportunities in one query | Hebrew paraphrases do not reliably align with the English titles or the current index aliases. |
| `product strategy` returned zero results for three judged Product Manager opportunities at `fixture-hold-007` | The product-management job descriptions do not include the query's strategy phrasing, and lexical matching does not infer the intended role. |
| `product designer` missed several judged opportunities despite returning ten results | Competing relevant and duplicate listings filled the result window. Scoring credits each true opportunity once, so false splits do not inflate recall. |

## PostgreSQL performance

The workload used macOS arm64 with 10 reported CPUs, Docker PostgreSQL 17.12 with 128 MB shared buffers, and a single warmed client. Each size ran 240 timed searches: 30 rounds of eight query shapes covering broad and selective English, Hebrew, typed filters, provider filtering, historical status, and newest-first browsing. Timings include local database, ORM, and result construction, with the HTTP layer excluded. No forced planner settings were used.

| Jobs | p50 ms | p95 ms | p99 ms | First build s | Full refresh s | Scoped update median ms | Schema MiB | Python peak RSS MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10,000 | 11.401 | 19.194 | 21.184 | 3.155 | 2.261 | 72.3 | 29.79 | 152.77 |
| 50,000 | 29.777 | 46.330 | 50.150 | 16.261 | 11.596 | 66.9 | 128.30 | 174.39 |
| 100,000 | 51.298 | 83.342 | 90.980 | 32.682 | 24.576 | 72.0 | 245.21 | 167.39 |

The 50,000-job p95 of **46.330 ms** meets the local **500 ms** target. A scoped update changes one posting and refreshes its 250-posting company. Three update timings per size are retained in the evidence. Schema storage includes tables and indexes after initial build. Python peak RSS is per fresh benchmark process. PostgreSQL's container cgroup peak reached **1,670,508,544 bytes (1,593.12 MiB)** across the session, including database cache and setup. It is a cumulative bound, not a per-dataset attribution.

At 50,000 jobs, the selective text query used `BitmapOr` over both full-text GIN indexes in **1.683 ms** of PostgreSQL execution time. Newest-first browsing used `ix_intelligence_discovery` in **0.043 ms**. Broad English used a sequential scan and parallel sort in **19.407 ms**. Provider-filtered text used the membership index inside member selection, with a broad scan in **35.865 ms**. The 10,000-job selective plan chose a sequential search. Complete `EXPLAIN (ANALYZE, BUFFERS, FORMAT JSON)` output for all shapes and sizes is in the [run evidence](phase-2-1-evidence.json.gz). [PostgreSQL EXPLAIN guide](https://www.postgresql.org/docs/17/using-explain.html)

Reproduce each size with `uv run --locked python checks/benchmark_intelligence.py --jobs 50000 --output /tmp/careerradar-benchmark.json`, substituting 10000 and 100000. The script uses the disposable local database and drops its schema after each run. These benchmarks stay outside CI.

## API and migration verification

- The preview remains off by default. With it enabled, PostgreSQL tests verify free text, category, seniority, company, location, provider, status, inclusive discovery dates, relevance and newest-first sorting, and cursor pagination. Provider and status must match the same posting. A closed-only canonical is excluded by default and retrievable with an explicit status filter.
- Responses distinguish the selected posting's first discovery and source publication from the canonical opportunity's discovery. Newest-first sorts by canonical discovery. Existing company, job, and collection endpoints retain their response shapes.
- Migration `0004_search_acceptance` was verified on fresh schema and an existing projected catalog. The backfill reads discovery from current memberships, and downgrade restores the earlier open-only projection. Regression tests cover repeated rebuilds, concurrent writes, company isolation, rollback, established IDs, and reopenings in the existing lifecycle suite.
- **92 tests passed in 4.75 seconds** against PostgreSQL 17. There were 43 unit, 21 contract, and 28 integration tests. Locked install, Ruff lint and formatting, strict mypy, and Alembic drift checks passed. The Linux dependency audit found no known vulnerabilities or adverse project statuses across 40 packages.

Release review should address conflicting source identity evidence and improve multilingual retrieval against a fresh holdout. The [draft PR description](phase-2-1-pr.md) is ready for review.
