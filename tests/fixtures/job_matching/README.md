# Phase 4.1 synthetic evaluation protocol

This protocol and the pair grades were specified before implementing or running
the matcher. Relevance reflects whether a candidate should review the vacancy
based on the fictional responsibilities, confirmed experience and explicit
availability. Grades do not come from the algorithm, its weights, term overlap
or any observed results.

- 3: direct professional alignment and credible evidence for the essential work.
- 2: useful adjacent opportunity or strong functional fit with some open questions.
- 1: weak relevance, largely unconfirmed qualifications or a significant role shift.
- 0: unrelated or explicitly unavailable for a documented mandatory arrangement.

Every vacancy in each split is graded for every candidate in that split.
The splits use different candidates, job records, and responsibilities. The
development set is for feedback. Freeze the matcher before observing holdout
metrics. Any subsequent tuning requires a fresh holdout for quality acceptance.

Use K=3. Relevance for precision and recall means grade ≥2. Average precision
across candidates with at least one relevant vacancy and divide by all three
positions, including empty ones. Recall uses all relevant vacancies for each
candidate. NDCG uses all candidates with a nonzero ideal DCG, with
exponential gain. Report the sparse candidate separately for precision and
recall and include that candidate in false high-confidence checks.

Compare to set overlap of normalized literal title and skill tokens against the
vacancy title and full description. Use Jaccard similarity and vacancy IDs for
stable ties. The baseline has no requirement logic or explanations. Report its
ranking metrics without imposing the weighted matcher's score scale on it.

## Frozen thresholds for engineering evaluation

- Holdout Precision@3 ≥0.50, Recall@3 ≥0.80 and NDCG@3 ≥0.80.
  The labels permit at most 15 relevant hits across 27 positions, so 0.50
  requires at least 14 of those 15 hits in the top three.
- Weighted NDCG@3 should exceed the keyword baseline by ≥0.05. A meaningful
  gain is needed to justify the extra logic on this corpus.
- Zero high-confidence mandatory conflicts. At most 5% of weak/unrelated
  pairs (grades 0 or 1) may have a compatibility score ≥80.
- All independently labeled explanation checks must match their status and
  evidence reference. Any mandatory incompatibility must have no score.
- An incomplete, evidence-free candidate must receive no compatibility scores.

These are synthetic engineering thresholds and do not measure interview
success, fairness on real candidate populations, or production readiness.
