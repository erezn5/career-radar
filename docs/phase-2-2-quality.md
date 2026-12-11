# Phase 2.2 search and identity evaluation

Phase 2.2 runs locally with synthetic data. The Phase 2.1 corpus remains byte-for-byte unchanged as a regression benchmark. The independent acceptance fixtures were frozen before the first evaluation and did not inform alias selection, ranking weights, or thresholds. The fixture source SHA-256 is `69c7b316ce5de6d7191b4d6ba3a2118575454965d1073e5aa88db550d19d3913`.

## Identity

The legacy audit reproduced all 80 Phase 2.1 errors on 360 labeled pairs. Eight distinct vacancies shared an employer-scoped requisition ID. Of the 72 same-vacancy pairs that split, 36 lacked a shared identity key and 36 used different types of evidence or different targets. The evidence archive contains the full list of pairs and causes.

The rule now requires a shared, specific application target within one company and across independent registered sources. It also requires verified URLs or matching scoped requisitions. A generic target, conflicting requisitions in the same namespace, or competing postings on one board prevents the automatic merge. Two independently staffed vacancies with identical titles can remain separate. Stable posting IDs, canonical anchors, and versioned membership history support replay and review when evidence changes.

| Metric | Frozen regression | Acceptance holdout | Target |
| --- | ---: | ---: | ---: |
| False merge rate among distinct pairs | 0/180 | 0/96 | <1% |
| False split rate among same-vacancy pairs | 72/180 (40.00%) | 36/96 (37.50%) | <5% |
| Merge precision | 100.00% | 100.00% | |
| Merge recall | 60.00% | 62.50% | |

Observed false merges meet the threshold in both sets. With zero observed errors in 96 distinct pairs, even a one-sided 95% binomial upper bound would be 3.07% if cases were independent. Recurring templates weaken that assumption. The result supports a conservative policy and leaves the population target unverified. The 36 acceptance splits cover equally sized cases with missing requisitions, generic career URLs, and incompatible requisitions. Scoped cross-provider identity evidence needs provenance before merging these records automatically.

## Retrieval

The archived Phase 2.1 holdout had 51.67% zero-result queries and 45.74% Recall@10. The new lexical control uses the stricter projection and reached 46.21% Recall@10. The lexical run returned zero results for 38 of 96 answerable queries and all 24 intentionally unanswerable queries. Several failures required alternate professional wording or language. For example, `product strategy` uses different words than `Product Manager`, and a title match such as `product designer` can fill the first page before alternative titles appear. Repeated opportunities from split identities also consume result slots.

| Cumulative stage on the frozen 120 queries | Recall@10 | Attainable Recall@10 | NDCG@10 | Answerable zero-result rate |
| --- | ---: | ---: | ---: | ---: |
| Lexical control | 46.21% | 45.73% | 0.541676 | 39.58% |
| Hebrew and English typography normalization | 46.21% | 45.73% | 0.541676 | 39.58% |
| Professional aliases and abbreviations | 78.15% | 83.13% | 0.867828 | 5.21% |
| Bilingual expansion | 92.41% | 99.70% | 0.981603 | 0.00% |
| Title trigram retrieval | 92.41% | 99.70% | 0.981603 | 0.00% |
| Variant title phrase ranking | 92.41% | 99.70% | 0.981603 | 0.00% |

Recall is mathematically attainable at the 80% target when a query has at most 12 distinct relevant opportunities. The frozen corpus had 82 such queries. All 87 answerable acceptance queries qualified. The deployed preview remains opt-in. Expansion retains the other query terms. Explicit quotation, `OR`, and exclusion queries use lexical retrieval, and every stage applies the same typed filters. The integration test for `Platfrm Engineer` confirms trigram recovery with Lever selected and exclusion when an incompatible provider filter is applied.

| Final search metric | Frozen regression | New acceptance holdout | Target |
| --- | ---: | ---: | ---: |
| Precision@5 | 53.33% | 28.74% | |
| Precision@10 | 35.21% | 14.37% | |
| Recall@10 | 92.41% | 75.86% | |
| Attainable Recall@10 | 99.70% | 75.86% | ≥80% |
| MRR | 1.000000 | 0.896552 | |
| NDCG@10 | 0.981603 | 0.786143 | >0.85 |
| Zero results among answerable queries | 0/96 | 9/87 (10.34%) | <10% |
| Zero results including intended no-answer queries | 24/120 | 18/96 | |

The acceptance set uses 96 synthetic companies, 288 source postings, 192 pairs, 96 queries, and 12 reusable role templates. The author determined identities from scenario vacancies and relevance from role intent and filters before running retrieval. A separate labeler did not review the templates. The query workload uses explicit company scopes and mostly one or two relevant vacancies, which limits generalization and lowers fixed-denominator precision ceilings. `QA engineer` and `experience designer` illustrate vocabulary and paraphrase gaps. Even a documented alias can fail when the bounded expansion chooses earlier alternatives. Review those mechanics on separate development fixtures before another independently labeled acceptance run.

The ablation gives no aggregate gain from trigram retrieval or variant-title ranking on the regression suite. The targeted typo test demonstrates a specific use for trigram retrieval. The remaining cross-language misses warrant comparison against a more representative independently labeled workload before adding pgvector, model dependencies, or embedding operations.

## PostgreSQL benchmark and verification

PostgreSQL 17.12 ran on a Darwin arm64 host with 128 MB shared buffers. The existing synthetic workload used 50,000 jobs, one client, 240 requests across eight query types, including exact filters, Hebrew, English, historical and date-ordered search. Results are application-side search timings and exclude browser and HTTP round trips.

| Measurement | Result |
| --- | ---: |
| Search p50 / p95 / p99 | 51.900 / 110.290 / 120.317 ms |
| Initial projection / rebuild | 18.537 / 14.282 s |
| Incremental company update | 72.6–114.1 ms |
| Measured relation storage | 135.02 MiB |
| Python peak RSS | 156.28 MiB |

`EXPLAIN ANALYZE` used trigram and full-text GIN indexes for the selective query and the discovery index for newest-first. Broad English and Hebrew queries used sequential scans for the projection. The benchmark establishes the single-client local target of p95 below 500 ms. It does not measure multi-user contention, end-to-end latency, or production distributions.

The locked backend environment passed Ruff lint and format, strict mypy, and 96 deterministic tests in 5.49 seconds. The suite includes 43 unit, 21 contract, and 32 PostgreSQL integration tests. Alembic upgrade, downgrade, metadata drift and preexisting document preservation passed. Revision `0005_title_trigram` installs `pg_trgm` into the `public` schema if needed, so the local migration role requires extension-install privileges or a prepared database. Downgrade drops the index and preserves the shared extension. Run `uv run --locked careerradar rebuild-intelligence` on the migrated disposable database to refresh existing titles and apply the updated deduplication rule. The rebuild retains membership history. The local locked Linux dependency audit reported no known vulnerabilities or adverse project statuses across 40 packages.

Reproduce with the locked environment and a disposable local PostgreSQL URL in `CAREERRADAR_TEST_DATABASE_URL`.

```sh
uv run --locked python checks/phase22_evaluate.py --split regression --output /tmp/careerradar-regression.json
uv run --locked python checks/phase22_evaluate.py --split acceptance --output /tmp/careerradar-acceptance.json
uv run --locked python checks/benchmark_intelligence.py --jobs 50000 --output /tmp/careerradar-50000.json
```

The [evidence archive](phase-2-2-evidence.json.gz) includes the staged metrics, historical pair diagnosis, acceptance failures and query plans. The search quality acceptance gate remains open. Local isolated frontend work can proceed. Production release and employer data collection retain their own approval gates.
